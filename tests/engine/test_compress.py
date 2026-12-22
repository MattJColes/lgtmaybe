"""Tests for compress.py — token-aware patch fitting."""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager

import pytest
import tiktoken

from lgtmaybe.core.diffparse import HunkHeader, parse_hunk_header, walk_diff
from lgtmaybe.engine import compress
from lgtmaybe.engine.compress import (
    _counter_for,
    _enclosing_boundary,
    batch_files,
    count_tokens,
    expand_hunks,
    split_hunk_by_budget,
    split_patch_into_hunks,
    take_lines,
    trailing_context_lines,
)

# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

_REAL_LOADER = compress.load_tiktoken_counter


@contextmanager
def _fallback_counter(monkeypatch, loader: Callable[[], object]) -> Iterator[None]:
    """Make the token counter resolve through *loader*, then put the real one back.

    Both memos are cleared on the way in, so *loader* is actually consulted,
    and on the way out, so the fallback never leaks into a later test.
    """
    with monkeypatch.context() as patch:
        patch.setattr(compress, "load_tiktoken_counter", loader)
        compress._counter_for.cache_clear()
        compress.count_tokens.cache_clear()
        try:
            yield
        finally:
            compress._counter_for.cache_clear()
            compress.count_tokens.cache_clear()


_SMALL_DIFF = "@@ -1,3 +1,4 @@\n context\n+added line\n context\n"
_FILE_BLOCK = "diff --git a/{name} b/{name}\n{diff}"


def test_the_token_counter_is_cached() -> None:
    """The encoder is built once and reused across count_tokens calls — it is
    resolved once per file during batching, and per LINE inside take_lines, so
    building it each time is slow."""
    assert _counter_for() is _counter_for()


def test_count_tokens_is_stable_and_positive() -> None:
    assert count_tokens("hello world") == count_tokens("hello world")
    assert count_tokens("x") >= 1


def _make_diff(n_files: int, lines_per_file: int = 5) -> list[tuple[str, str]]:
    """Return list of (path, patch) pairs."""
    result = []
    for i in range(n_files):
        lines = "\n".join(f"+line {j}" for j in range(lines_per_file))
        patch = f"@@ -0,0 +1,{lines_per_file} @@\n{lines}\n"
        result.append((f"file_{i}.py", patch))
    return result


# ---------------------------------------------------------------------------
# count_tokens
# ---------------------------------------------------------------------------


def test_count_tokens_returns_int() -> None:
    assert isinstance(count_tokens("hello world"), int)


def test_count_tokens_treats_literal_markers_as_ordinary_text() -> None:
    for name in ("endoftext", "fim_prefix"):
        assert count_tokens(f"<|{name}|>") > 1


def test_count_tokens_scales_with_length() -> None:
    short = count_tokens("x")
    long = count_tokens("x " * 1000)
    assert long > short


# ---------------------------------------------------------------------------
# take_lines
# ---------------------------------------------------------------------------


def test_take_lines_keeps_a_prefix_within_budget() -> None:
    lines = ["alpha beta gamma"] * 10
    kept = take_lines(lines, 20)
    assert kept == lines[: len(kept)]
    assert 0 < len(kept) < len(lines)
    assert sum(count_tokens(line) + 1 for line in kept) <= 20


def test_take_lines_keeps_everything_when_the_budget_is_ample() -> None:
    lines = ["a", "b", "c"]
    assert take_lines(lines, 10_000) == lines


def test_take_lines_returns_nothing_when_even_one_line_overflows() -> None:
    assert take_lines(["a much longer line than the budget allows"], 1) == []


def test_take_lines_consumes_any_iterable_so_the_tail_can_be_reversed() -> None:
    lines = ["a", "b", "c", "d"]
    tail = take_lines(reversed(lines), 4)[::-1]
    assert tail == lines[len(lines) - len(tail) :]


# ---------------------------------------------------------------------------
# batch_files: single-call path
# ---------------------------------------------------------------------------


def test_small_pr_fits_one_batch() -> None:
    files = _make_diff(3)
    batches = batch_files(files, max_tokens=10_000)
    assert len(batches) == 1


def test_large_pr_stays_under_token_budget_per_batch() -> None:
    # 50 files × 200 lines each — well over a 2 000-token budget per batch
    files = _make_diff(50, lines_per_file=200)
    budget = 2_000
    batches = batch_files(files, max_tokens=budget)
    assert len(batches) > 1
    for batch in batches:
        combined = "\n".join(patch for _, patch in batch)
        assert count_tokens(combined) <= budget


def test_oversize_pr_is_bounded() -> None:
    files = _make_diff(100, lines_per_file=200)
    budget = 3_000
    batches = batch_files(files, max_tokens=budget)
    # number of batches must be bounded (≤ number of files in worst case)
    assert len(batches) <= len(files)


# ---------------------------------------------------------------------------
# split_patch_into_hunks: the RLM-style per-hunk decomposition
# ---------------------------------------------------------------------------


def _multi_hunk_file(path: str, n_hunks: int, lines_per_hunk: int) -> str:
    """A single-file patch with ``n_hunks`` hunks, each adding ``lines_per_hunk`` lines."""
    header = f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n"
    body = ""
    for h in range(n_hunks):
        start = h * 100 + 1
        body += f"@@ -{start},1 +{start},{lines_per_hunk} @@\n"
        body += "".join(f"+line {h}-{j}\n" for j in range(lines_per_hunk))
    return header + body


def test_split_patch_into_hunks_yields_one_unit_per_hunk() -> None:
    patch = _multi_hunk_file("big.py", n_hunks=3, lines_per_hunk=2)
    units = split_patch_into_hunks(patch)
    assert len(units) == 3
    # Each unit is a standalone mini-diff: it carries the file header and exactly
    # one @@ hunk, so it can be reviewed on its own.
    for unit in units:
        assert unit.startswith("diff --git a/big.py b/big.py\n")
        assert "+++ b/big.py\n" in unit
        assert unit.count("@@ -") == 1


def test_split_patch_into_hunks_single_hunk_is_unchanged() -> None:
    patch = "diff --git a/f.py b/f.py\n@@ -1,1 +1,2 @@\n a\n+b\n"
    (unit,) = split_patch_into_hunks(patch)
    assert unit is patch  # A new file is one hunk. Avoid copying the entire file.


def test_split_patch_preserves_crlf_and_missing_final_newline() -> None:
    header = "diff --git a/f.py b/f.py\r\n"
    first = "@@ -1 +1 @@\r\n-a\r\n+b\r\n"
    second = "@@ -9 +9 @@\n-c\n+d"

    assert split_patch_into_hunks(header + first + second) == [header + first, header + second]
    assert split_patch_into_hunks(first + second) == [first, second]


def test_split_patch_into_hunks_no_hunk_returns_whole() -> None:
    # A pure rename/mode change with no @@ hunk is returned intact.
    patch = "diff --git a/old.py b/new.py\nrename from old.py\nrename to new.py\n"
    assert split_patch_into_hunks(patch) == [patch]


# ---------------------------------------------------------------------------
# batch_files recursive=True: walk an over-budget file hunk-by-hunk (RLM)
# ---------------------------------------------------------------------------


def test_recursive_splits_oversize_file_into_hunk_batches() -> None:
    patch = _multi_hunk_file("big.py", n_hunks=6, lines_per_hunk=100)
    files = [("big.py", patch)]
    budget = count_tokens(patch) // 3  # the whole file is ~3× the budget

    # Default (non-recursive): the oversize file is sent WHOLE in its own batch —
    # over budget, so the model's context truncates the tail.
    whole = batch_files(files, max_tokens=budget)
    assert len(whole) == 1
    assert count_tokens(whole[0][0][1]) > budget

    # Recursive: split into per-hunk units so every batch fits the budget and
    # nothing is dropped. Each unit still carries the file's path.
    walked = batch_files(files, max_tokens=budget, recursive=True)
    assert len(walked) > 1
    for batch in walked:
        combined = "\n".join(p for _, p in batch)
        assert count_tokens(combined) <= budget
    assert all(path == "big.py" for batch in walked for path, _ in batch)


def test_recursive_batching_counts_each_hunk_once_even_when_the_cache_fills() -> None:
    patch = _multi_hunk_file("big.py", n_hunks=300, lines_per_hunk=2)
    hunks = split_patch_into_hunks(patch)
    count_tokens.cache_clear()

    batches = batch_files([("big.py", patch)], max_tokens=500, recursive=True)

    assert [unit for batch in batches for _, unit in batch] == hunks
    assert count_tokens.cache_info().misses == 1 + len(hunks)  # Whole patch, then its hunks.


def test_recursive_leaves_within_budget_file_whole() -> None:
    # A file that already fits the budget is not split, even with recursive on —
    # the whole-file context is preserved when it costs nothing to keep.
    files = _make_diff(1, lines_per_file=3)
    batches = batch_files(files, max_tokens=10_000, recursive=True)
    assert len(batches) == 1
    assert len(batches[0]) == 1


# ---------------------------------------------------------------------------
# dynamic context: small PR gets more context lines than a big PR
# ---------------------------------------------------------------------------


def test_dynamic_context_more_for_small_pr() -> None:
    from lgtmaybe.engine.compress import context_lines_for_budget

    small_pr_tokens_used = 500
    large_pr_tokens_used = 90_000
    budget = 100_000

    ctx_small = context_lines_for_budget(budget - small_pr_tokens_used)
    ctx_large = context_lines_for_budget(budget - large_pr_tokens_used)

    assert ctx_small > ctx_large
    assert ctx_small >= 0
    assert ctx_large >= 0


# ---------------------------------------------------------------------------
# expand_hunks: pad hunks with surrounding lines from head file content
# ---------------------------------------------------------------------------

_CONTENT = "\n".join("abcdefghij")  # lines 1..10: a, b, c, ... j


def test_expand_hunks_adds_surrounding_lines() -> None:
    # Hunk covers new-file lines 5..6 (e, E2); ask for 2 lines either side.
    patch = "diff --git a/f.py b/f.py\n@@ -5,1 +5,2 @@\n e\n+E2\n"

    expanded = expand_hunks(patch, _CONTENT, 2, after=2)

    # Two leading lines (c, d) and two trailing lines (g, h) are added as context.
    assert "\n c\n d\n" in expanded
    assert "\n g\n h\n" in expanded
    # Header line/length counts are widened by the added context on both sides:
    # one old line + 4 pads, two new lines + 4 pads, both starting two lines up.
    assert "@@ -3,5 +3,6 @@" in expanded


def test_expand_hunks_noop_when_n_zero() -> None:
    patch = "diff --git a/f.py b/f.py\n@@ -5,2 +5,2 @@\n e\n+E2\n"
    assert expand_hunks(patch, _CONTENT, 0, after=0) == patch


def test_expand_hunks_noop_when_no_content() -> None:
    patch = "diff --git a/f.py b/f.py\n@@ -5,2 +5,2 @@\n e\n+E2\n"
    assert expand_hunks(patch, None, 5, after=1) == patch


def test_expand_hunks_clamps_at_file_edges() -> None:
    # Hunk at the very top of the file: no leading context possible, and a huge
    # n must not read past either end.
    patch = "diff --git a/f.py b/f.py\n@@ -1,1 +1,1 @@\n a\n"
    expanded = expand_hunks(patch, _CONTENT, 100, after=100)

    # No phantom lines before line 1.
    assert "@@ -1," in expanded
    # Trailing context is clamped to the last real line (j) — no over-read.
    assert expanded.rstrip().endswith(" j")


def test_expand_hunks_asymmetric_pads_fewer_after() -> None:
    # The code BEFORE a change (signature, setup) explains it better than the
    # code after, so an explicit `after` pads the two sides differently.
    patch = "diff --git a/f.py b/f.py\n@@ -5,1 +5,2 @@\n e\n+E2\n"

    expanded = expand_hunks(patch, _CONTENT, 3, after=1)

    # Three leading lines (b, c, d) and exactly one trailing line (g).
    assert "\n b\n c\n d\n" in expanded
    assert "\n g\n" in expanded
    assert " h\n" not in expanded
    # Header widened by 3 leading + 1 trailing = 4 on each side.
    assert "@@ -2,5 +2,6 @@" in expanded


def test_expand_hunks_handles_zero_length_sides() -> None:
    content = "\n".join(f"line {n}" for n in range(1, 9))

    insertion = expand_hunks("@@ -4,0 +5,2 @@\n+line 5\n+line 6\n", content, 3, after=1)
    deletion = expand_hunks("@@ -5,3 +4,0 @@\n-old 5\n-old 6\n-old 7\n", content, 3, after=1)

    assert insertion == ("@@ -2,4 +2,6 @@\n line 2\n line 3\n line 4\n+line 5\n+line 6\n line 7\n")
    assert deletion == (
        "@@ -2,7 +2,4 @@\n line 2\n line 3\n line 4\n-old 5\n-old 6\n-old 7\n line 5\n"
    )


def test_trailing_context_lines_ratio() -> None:
    # PR-Agent-style asymmetry: roughly a quarter of the leading budget,
    # floored at one line so the model still sees what follows the change.
    assert trailing_context_lines(20) == 5
    assert trailing_context_lines(4) == 1
    assert trailing_context_lines(1) == 1
    assert trailing_context_lines(0) == 0


def test_expand_hunks_header_old_start_never_below_one() -> None:
    """When earlier hunks net-add lines, a later hunk's old_start sits far below
    its new_start; the leading pad must be clamped so the rewritten old start
    stays >= 1 — a negative old start yields a header parse_hunk_header rejects,
    which mis-numbers every line downstream in _snap_findings."""
    from lgtmaybe.core.diffparse import parse_hunk_header

    added = "\n".join(f"+line{i}" for i in range(1, 101))
    patch = (
        "diff --git a/f.py b/f.py\n"
        "@@ -1,1 +1,101 @@\n old_first\n" + added + "\n"
        "@@ -5,2 +105,2 @@\n ctx\n+added\n"
    )
    content = "\n".join(f"c{i}" for i in range(1, 200))  # 199 lines

    expanded = expand_hunks(patch, content, 20, after=5)

    # The second hunk sits within the first one's trailing pad, so the two are
    # emitted as one merged hunk — the clamp still has to hold for its header.
    headers = [ln for ln in expanded.splitlines() if ln.startswith("@@")]
    assert headers
    for line in headers:
        header = parse_hunk_header(line)
        assert header is not None, f"unparseable rewritten header: {line!r}"
        assert header.old_start >= 1
        assert header.new_start >= 1


def test_expand_hunks_never_raises_when_content_shorter_than_hunk() -> None:
    """Redaction (or stale head text) can leave the file shorter than the hunk
    positions; reads must be clamped to the file's bounds — degrade to less
    padding, never an IndexError that fails the whole review."""
    content = "\n".join(f"l{i}" for i in range(1, 101))  # 100 lines
    patch = "diff --git a/f.py b/f.py\n@@ -125,2 +125,2 @@\n ctx\n+added\n"

    expanded = expand_hunks(patch, content, 20, after=5)  # must not raise

    assert "@@" in expanded
    assert "+added" in expanded


# ---------------------------------------------------------------------------
# expand_hunks: boundary-aware leading pad (P4 remainder)
# ---------------------------------------------------------------------------

# 30 lines: a def on line 3, hunk will sit far below it.
_FN_CONTENT = "\n".join(
    ["import os", "", "def handler(req):"]
    + [f"    step_{i}()" for i in range(1, 26)]
    + ["    return done"]
)


def test_boundary_extends_the_leading_pad_to_the_enclosing_def() -> None:
    # Hunk at new-file line 20 with a 2-line fixed pad; the enclosing def is on
    # line 3 — well above the fixed window, within reach.
    patch = "diff --git a/f.py b/f.py\n@@ -20,1 +20,1 @@\n step_17()\n"

    expanded = expand_hunks(patch, _FN_CONTENT, 2, after=1, boundaries=[(3, 29)])

    assert "\ndef handler(req):\n" in expanded or "\n def handler(req):\n" in expanded
    # Header start moved up to the boundary line.
    assert "@@ -3," in expanded


def test_boundary_inside_the_fixed_window_changes_nothing() -> None:
    patch = "diff --git a/f.py b/f.py\n@@ -4,1 +4,1 @@\n step_1()\n"

    with_boundary = expand_hunks(patch, _FN_CONTENT, 5, after=1, boundaries=[(3, 29)])
    without = expand_hunks(patch, _FN_CONTENT, 5, after=1)

    # The def on line 3 is already inside the 5-line fixed pad — the boundary
    # must never SHRINK the window.
    assert with_boundary == without


def test_boundary_beyond_reach_is_ignored() -> None:
    lines = ["def far_away():"] + [f"    l{i}" for i in range(1, 400)]
    content = "\n".join(lines)
    patch = "diff --git a/f.py b/f.py\n@@ -300,1 +300,1 @@\n l299\n"

    expanded = expand_hunks(patch, content, 2, after=1, boundaries=[(1, 400)])

    assert "def far_away" not in expanded  # 299 lines up: past the reach cap


def test_no_boundaries_keeps_the_fixed_pad() -> None:
    patch = "diff --git a/f.py b/f.py\n@@ -20,1 +20,1 @@\n step_17()\n"
    assert expand_hunks(patch, _FN_CONTENT, 2, after=1, boundaries=[]) == expand_hunks(
        patch, _FN_CONTENT, 2, after=1
    )


def test_count_tokens_memoizes_repeated_text() -> None:
    """The same text is token-counted many times per review (batching, the
    reflection reserve on every deferral hop) — repeats must hit a cache, not
    re-encode the whole string."""
    count_tokens.cache_clear()
    text = "some diff text " * 200
    first = count_tokens(text)
    assert count_tokens(text) == first
    info = count_tokens.cache_info()
    assert info.hits >= 1
    assert info.misses == 1


# ---------------------------------------------------------------------------
# split_hunk_by_budget: the tail of the RLM walk — one hunk bigger than the budget
# ---------------------------------------------------------------------------


def _new_file_patch(path: str, lines: int) -> str:
    """A brand-new file: one file header, ONE hunk covering every line."""
    header = f"diff --git a/{path} b/{path}\nnew file mode 100644\n--- /dev/null\n+++ b/{path}\n"
    body = f"@@ -0,0 +1,{lines} @@\n" + "".join(f"+line_{i} = {i}\n" for i in range(lines))
    return header + body


def _added_line_numbers(unit: str) -> list[int]:
    """(line number, text) of every added line in *unit*, per its own @@ header."""
    out: list[int] = []
    new_line = 0
    for raw in unit.splitlines():
        if raw.startswith("@@"):
            new_line = int(raw.split("+")[1].split(",")[0].split(" ")[0])
            continue
        if raw.startswith("---") or raw.startswith("+++") or raw.startswith("diff --git"):
            continue
        if raw.startswith("-"):
            continue
        if raw.startswith("+"):
            out.append(new_line)
        new_line += 1
    return out


def test_split_hunk_by_budget_fits_every_piece() -> None:
    patch = _new_file_patch("new.py", 400)
    budget = count_tokens(patch) // 4

    pieces = split_hunk_by_budget(patch, budget)

    assert len(pieces) > 1
    for piece in pieces:
        assert count_tokens(piece) <= budget


def test_split_hunk_by_budget_preserves_line_numbers() -> None:
    """A finding's line must still bind to the real file, so each piece's @@
    header has to say where in the file its slice starts."""
    patch = _new_file_patch("new.py", 200)
    pieces = split_hunk_by_budget(patch, count_tokens(patch) // 5)

    seen = [n for piece in pieces for n in _added_line_numbers(piece)]
    assert seen == list(range(1, 201))


def test_split_hunk_by_budget_keeps_the_file_header() -> None:
    patch = _new_file_patch("pkg/new.py", 200)
    for piece in split_hunk_by_budget(patch, count_tokens(patch) // 4):
        assert "+++ b/pkg/new.py" in piece
        assert piece.count("@@ -") == 1


def test_split_hunk_by_budget_loses_no_content() -> None:
    patch = _new_file_patch("new.py", 150)
    pieces = split_hunk_by_budget(patch, count_tokens(patch) // 3)

    body = [ln for p in pieces for ln in p.splitlines() if ln.startswith("+line_")]
    original = [ln for ln in patch.splitlines() if ln.startswith("+line_")]
    assert body == original


def test_split_hunk_by_budget_counts_both_sides() -> None:
    """A mixed hunk moves the old-side and new-side counters independently."""
    header = "diff --git a/m.py b/m.py\n--- a/m.py\n+++ b/m.py\n"
    body = "@@ -10,60 +20,60 @@\n" + "".join(f" ctx_{i}\n-old_{i}\n+new_{i}\n" for i in range(30))
    pieces = split_hunk_by_budget(header + body, 60)

    assert len(pieces) > 1
    spans = []
    for piece in pieces:
        text = piece.split("@@ ")[1].split(" @@")[0]
        old, new = text.split(" ")
        spans.append(tuple(int(v) for v in old[1:].split(",") + new[1:].split(",")))
    # Each side is counted independently and every piece resumes exactly where
    # the previous one stopped — no gap, no overlap, on either side.
    assert spans[0][0] == 10 and spans[0][2] == 20
    for (o_start, o_count, n_start, n_count), nxt in zip(spans, spans[1:], strict=False):
        assert nxt[0] == o_start + o_count
        assert nxt[2] == n_start + n_count
    # A hunk of ctx/-/+ triples moves the old side and the new side by the same
    # amount overall, but neither counter is derived from the other.
    assert sum(s[1] for s in spans) == 60
    assert sum(s[3] for s in spans) == 60


def test_split_hunk_by_budget_returns_whole_when_it_cannot_split() -> None:
    """One line bigger than the whole budget can't be divided any further —
    return it rather than loop forever or drop it."""
    header = "diff --git a/m.py b/m.py\n--- a/m.py\n+++ b/m.py\n"
    patch = header + "@@ -0,0 +1,1 @@\n+" + "x " * 5000 + "\n"

    pieces = split_hunk_by_budget(patch, 10)

    assert len(pieces) == 1
    assert pieces[0] == patch


def test_split_hunk_by_budget_no_hunk_returns_whole() -> None:
    patch = "diff --git a/old.py b/new.py\nrename from old.py\nrename to new.py\n"
    assert split_hunk_by_budget(patch, 10) == [patch]


def test_recursive_splits_a_single_oversize_hunk() -> None:
    """A brand-new file is ONE hunk, so hunk-splitting alone left it whole and
    the token budget was silently ignored."""
    patch = _new_file_patch("new.py", 600)
    budget = count_tokens(patch) // 5

    walked = batch_files([("new.py", patch)], max_tokens=budget, recursive=True)

    assert len(walked) > 1
    for batch in walked:
        assert count_tokens("\n".join(p for _, p in batch)) <= budget


# overlapping expansion
# ---------------------------------------------------------------------------

_LONG_CONTENT = "\n".join(f"line{i}" for i in range(1, 61))

# Two hunks ten lines apart. A 15-line leading pad on the second reaches back
# past the first hunk's own body, so unmerged expansion emits the span twice.
_NEARBY_HUNKS = (
    "diff --git a/f.py b/f.py\n"
    "@@ -20,2 +20,2 @@\n line20\n-line21\n+CHANGED21\n"
    "@@ -30,2 +30,2 @@\n line30\n-line31\n+CHANGED31\n"
)


def _hunk_ranges(expanded: str) -> list[tuple[int, int]]:
    """(start, end) new-file line range of every hunk in *expanded*."""
    ranges = []
    for line in expanded.splitlines():
        header = parse_hunk_header(line)
        if header is not None:
            ranges.append((header.new_start, header.new_start + header.new_len - 1))
    return ranges


def test_expanded_hunks_never_overlap() -> None:
    """Expansion must not emit hunks whose line ranges overlap.

    Each hunk is padded independently, so two nearby hunks can each reach into
    the other's span. That yields a non-monotonic patch — a later hunk header
    pointing *above* where the previous one ended — which breaks the line
    arithmetic the model is asked to do, on top of paying for the span twice.
    """
    expanded = expand_hunks(_NEARBY_HUNKS, _LONG_CONTENT, 15, after=3)

    ranges = _hunk_ranges(expanded)
    for (_, prev_end), (next_start, _) in zip(ranges, ranges[1:], strict=False):
        assert next_start > prev_end, f"hunks overlap: {ranges}"


def test_expanded_hunks_do_not_repeat_context_lines() -> None:
    """No source line may appear twice in the expanded patch.

    Beyond the wasted tokens, a changed line repeated as unmerged context shows
    the model the same position with two different contents.
    """
    expanded = expand_hunks(_NEARBY_HUNKS, _LONG_CONTENT, 15, after=3)

    body = [ln[1:] for ln in expanded.splitlines() if ln[:1] in {" ", "+", "-"}]
    assert len(body) == len(set(body)), f"duplicated lines: {expanded}"


def test_merged_hunk_keeps_every_change() -> None:
    """Merging two overlapping hunks keeps both changes, in file order."""
    expanded = expand_hunks(_NEARBY_HUNKS, _LONG_CONTENT, 15, after=3)

    assert expanded.count("+CHANGED21") == 1
    assert expanded.count("+CHANGED31") == 1
    assert expanded.index("CHANGED21") < expanded.index("CHANGED31")
    assert expanded.count("-line21") == 1
    assert expanded.count("-line31") == 1


def _hunks_with_bodies(expanded: str) -> list[tuple[HunkHeader, list[str]]]:
    """Every hunk in *expanded* paired with the body lines that follow it."""
    hunks: list[tuple[HunkHeader, list[str]]] = []
    for line in expanded.splitlines():
        header = parse_hunk_header(line)
        if header is not None:
            hunks.append((header, []))
        elif hunks:
            hunks[-1][1].append(line)
    return hunks


def test_merged_hunk_header_counts_match_its_body() -> None:
    """A merged hunk's header lengths must describe the lines it really holds."""
    expanded = expand_hunks(_NEARBY_HUNKS, _LONG_CONTENT, 15, after=3)

    hunks = _hunks_with_bodies(expanded)
    assert hunks
    for header, body in hunks:
        assert header.old_len == sum(1 for ln in body if ln[:1] in {" ", "-"})
        assert header.new_len == sum(1 for ln in body if ln[:1] in {" ", "+"})


def test_distant_hunks_stay_separate() -> None:
    """Hunks whose padded windows do not meet keep their own headers."""
    patch = (
        "diff --git a/f.py b/f.py\n"
        "@@ -5,1 +5,1 @@\n-line5\n+CHANGED5\n"
        "@@ -50,1 +50,1 @@\n-line50\n+CHANGED50\n"
    )
    expanded = expand_hunks(patch, _LONG_CONTENT, 2, after=1)

    assert len(_hunk_ranges(expanded)) == 2


def test_module_level_hunk_is_not_padded_into_a_closed_definition() -> None:
    """A definition that has already ended does not enclose a later hunk.

    Matching on the nearest start alone pulled module-level code — constants,
    config tables, registries — back into the body of whatever function happened
    to sit above it: wrong context for the model, and paid for on every lens.
    """
    content = "\n".join(
        # 1: import os   2: (blank)   3: def helper(a)   4..23: step_1..step_20
        ["import os", ""]
        + ["def helper(a):"]
        + [f"    step_{i}()" for i in range(1, 21)]
        # 24: return a   25,26: (blank)   27: CONFIG = {   28: alpha  29: beta  30: }
        + ["    return a", "", "", "CONFIG = {", '    "alpha": 1,', '    "beta": 2,', "}"]
    )
    # helper() spans lines 3..24; the change is on line 29, inside CONFIG.
    patch = 'diff --git a/f.py b/f.py\n@@ -29,1 +29,1 @@\n     "beta": 2,\n'

    expanded = expand_hunks(patch, content, 2, after=1, boundaries=[(3, 24)])

    assert "def helper" not in expanded
    assert "step_20()" not in expanded
    # The pad is still doing its job — the two lines above the change and the
    # one below are there, so an expansion that broke entirely (or returned an
    # empty string) could not pass on the absences alone.
    assert "CONFIG = {" in expanded
    assert '"alpha": 1,' in expanded
    assert expanded.rstrip().endswith("}")


def test_innermost_enclosing_definition_wins() -> None:
    """A method inside a class resolves to the method, not the class."""
    spans = [(1, 40), (10, 20)]  # class 1..40, method 10..20

    assert _enclosing_boundary(spans, 15) == 10
    # Above the method but still inside the class body.
    assert _enclosing_boundary(spans, 5) == 1


def test_no_overlap_when_head_text_is_shorter_than_the_hunks() -> None:
    """The non-overlap invariant must hold on truncated/stale head text too.

    When two hunks' pads reach each other but the gap cannot be filled — the
    file is shorter than the hunk positions — they cannot be merged without
    dropping lines the merged header would claim. The later hunk's leading pad
    is trimmed to clear the previous one instead. Found by fuzzing.
    """
    content = "\n".join(f"c{i}" for i in range(1, 42))  # 41 lines
    patch = "diff --git a/f.py b/f.py\n@@ -45,1 +45,1 @@\n x45\n@@ -47,1 +47,1 @@\n x47\n"

    expanded = expand_hunks(patch, content, 16, after=4)

    ranges = _hunk_ranges(expanded)
    for (_, prev_end), (next_start, _) in zip(ranges, ranges[1:], strict=False):
        assert next_start > prev_end, f"hunks overlap: {ranges}"
    # Both changes survive the trim.
    assert "x45" in expanded and "x47" in expanded


def test_boundary_reach_is_proportionate_to_the_fixed_pad() -> None:
    """The enclosing-definition pad may not dwarf the pad it widens.

    The reach exists so a hunk deep in a function still sees the signature. But
    it pads with every intervening line, not just the signature, so a reach many
    times `_MAX_CONTEXT_LINES` stops adding context and starts replacing the
    diff with an unrelated function body — the very thing the cap exists to
    prevent. Keep it a small multiple of the largest fixed pad.
    """
    from lgtmaybe.engine.compress import _MAX_BOUNDARY_REACH, _MAX_CONTEXT_LINES

    assert _MAX_BOUNDARY_REACH <= 2 * _MAX_CONTEXT_LINES


def test_a_definition_far_above_the_hunk_is_out_of_reach() -> None:
    """A hunk 60 lines into a long function keeps the fixed pad."""
    content = "\n".join(["def long_one():"] + [f"    l{i}" for i in range(1, 100)])

    expanded = expand_hunks(
        "diff --git a/f.py b/f.py\n@@ -61,1 +61,1 @@\n     l60\n",
        content,
        2,
        after=1,
        boundaries=[(1, 100)],
    )

    assert "def long_one" not in expanded


class TestTokenCountingIsVisible:
    """Batching decisions are only as good as the count behind them.

    One silent failure made the budget meaningless: `tiktoken.get_encoding`
    needs a network fetch on first use, and any failure was swallowed into a
    `len // 4` character estimate with nothing logged.

    There is deliberately no per-model tokenizer. litellm's registry was tried
    and resolves to the same OpenAI encoding for every provider it knows
    (anthropic, vertex, bedrock, ollama alike), so "count in the model's own
    tokenizer" bought a heavy import and nothing else. One encoder, resolved
    once.
    """

    @staticmethod
    def _warnings_while(action) -> list[str]:
        """Run *action*, returning what compress logged at WARNING.

        Through a handler on the module's own logger: lgtmaybe's loggers carry
        their own handler and do not propagate, so caplog does not see them.
        """
        captured: list[logging.LogRecord] = []
        handler = logging.Handler(level=logging.WARNING)
        handler.emit = captured.append  # type: ignore[method-assign]
        compress._log.addHandler(handler)
        try:
            action()
        finally:
            compress._log.removeHandler(handler)
        return [record.getMessage() for record in captured]

    def test_counting_never_imports_litellm(self) -> None:
        """The engine must not pay a multi-second import to count characters —
        and a per-model lookup that resolves to the same encoding for every
        model is not worth one either."""
        import inspect

        assert "import litellm" not in inspect.getsource(compress)

    def test_a_fallback_counter_does_not_outlive_its_test(self, monkeypatch) -> None:
        """The fallback tests cache the character estimate in two memos. Left
        there, every later test in the run counts with ``len // 4`` instead of
        cl100k, so a token threshold elsewhere passes or fails by test order."""
        with _fallback_counter(monkeypatch, lambda: None):
            compress.count_tokens("some diff text")
            assert compress._counter_for() is None, "the fallback really was memoised"

        assert compress.load_tiktoken_counter is _REAL_LOADER

        # The next resolution must reach the loader again, not the memoised
        # fallback: a spy loader answers only if nothing stale is cached.
        def spy(text: str) -> int:
            return 7

        monkeypatch.setattr(compress, "load_tiktoken_counter", lambda: spy)
        try:
            assert compress._counter_for() is spy
            assert compress.count_tokens("some diff text") == 7
        finally:
            # The spy is memoised now; clear it so this test leaks nothing either.
            compress._counter_for.cache_clear()
            compress.count_tokens.cache_clear()

    def test_the_character_fallback_says_so_instead_of_failing_silently(self, monkeypatch) -> None:
        def refused() -> None:
            raise OSError("403")

        with _fallback_counter(monkeypatch, refused):
            messages = self._warnings_while(lambda: compress.count_tokens("some diff text"))

        assert any("character estimate" in message for message in messages), (
            "a degraded token count must be visible — every batching decision rests on it"
        )

    def test_the_character_fallback_does_not_under_count_code(self, monkeypatch) -> None:
        """Under-counting is the dangerous direction: it produces batches larger
        than the configured budget, which is what collapsed recall."""
        code = 'def handler(request):\n    return {"ok": True, "id": request.id}\n' * 20

        with _fallback_counter(monkeypatch, lambda: None):
            estimate = compress.count_tokens(code)

        assert estimate >= len(code) / 4, "a 4-chars-per-token estimate under-counts code"


class TestLinesEndAtNewlineOnly:
    """compress splits on ``\\n`` alone, exactly as ``core/diffparse`` does.

    ``str.splitlines`` also breaks on form feed, ``\\x1c``-``\\x1e``, ``\\x85``
    and the Unicode line/paragraph separators. A form feed is ordinary in real
    source (GNU and CPython files carry ``^L`` page breaks), and each one made
    compress count one more line than the authoritative parser — every context
    line below it mislabelled, or a forged hunk header parsed out of one line.
    """

    def test_a_form_feed_in_the_head_text_does_not_shift_the_context(self) -> None:
        content_lines = [f"line{i}" for i in range(1, 11)]
        content_lines[2] = "\x0c"
        patch = "diff --git a/f.py b/f.py\n--- a/f.py\n+++ b/f.py\n@@ -8,1 +8,1 @@\n-old8\n+new8\n"

        out = expand_hunks(patch, "\n".join(content_lines) + "\n", 3, 1)

        context = [(new, text) for _, kind, _, new, text in walk_diff(out) if kind == " "]
        assert context == [(5, "line5"), (6, "line6"), (7, "line7"), (9, "line9")]

    def test_an_added_form_feed_line_stays_one_added_line(self) -> None:
        patch = "diff --git a/g.py b/g.py\n--- a/g.py\n+++ b/g.py\n@@ -1,0 +1,3 @@\n+a\n+\x0c\n+b\n"

        out = expand_hunks(patch, "a\n\x0c\nb\n", 3, 1)

        walked = [(kind, new, text) for _, kind, _, new, text in walk_diff(out)]
        assert walked == [("+", 1, "a"), ("+", 2, "\x0c"), ("+", 3, "b")]

    def test_a_separator_cannot_forge_a_hunk_header(self) -> None:
        forged = "+x = 1\x0c@@ -1,1 +900,1 @@\n"
        patch = f"diff --git a/h.py b/h.py\n--- a/h.py\n+++ b/h.py\n@@ -1,0 +1,2 @@\n{forged}+y\n"

        assert split_patch_into_hunks(patch) == [patch]
        for piece in split_hunk_by_budget(patch, 1):
            assert {new for _, _, _, new, _ in walk_diff(piece)} <= {1, 2}
        out = expand_hunks(patch, "x = 1\x0c@@ -1,1 +900,1 @@\ny\n", 3, 1)
        assert [new for _, _, _, new, _ in walk_diff(out)] == [1, 2]

    def test_a_crlf_file_keeps_its_carriage_returns_like_the_parser(self) -> None:
        """``core/diffparse`` keeps a ``\\r`` on its line, so the padded patch must
        too: added and context lines read the same text the real diff binds to."""
        content = "a\r\nb\r\nC\r\nd\r\n"
        patch = (
            "diff --git a/w.txt b/w.txt\n--- a/w.txt\n+++ b/w.txt\n@@ -3,1 +3,1 @@\n-c\r\n+C\r\n"
        )

        out = expand_hunks(patch, content, 3, 1)

        new_side = [(new, text) for _, kind, _, new, text in walk_diff(out) if kind != "-"]
        assert new_side == [(1, "a\r"), (2, "b\r"), (3, "C\r"), (4, "d\r")]


def test_per_line_counting_does_not_evict_whole_text_counts() -> None:
    """A whole patch is counted, split line by line, then counted again. The
    line counts must not push the patch out of the memo: each line would take a
    slot, so one large hunk used to flush every whole-text count."""
    patch = "whole patch text " * 50
    count_tokens.cache_clear()
    count_tokens(patch)

    take_lines([f"line {n}" for n in range(1000)], budget=10**9)
    count_tokens(patch)

    assert count_tokens.cache_info().hits == 1


class TestLongRunsAreCountedInPieces:
    """tiktoken panics on a whitespace run of about a million characters.

    The panic is not an ``Exception``, so it escapes the handler that posts
    "review failed".
    """

    @pytest.mark.parametrize("space", [" ", "\t"], ids=["spaces", "tabs"])
    def test_a_very_long_whitespace_run_is_counted(self, space: str) -> None:
        text = "+" + space * 1_000_000 + "x\n"

        # Far fewer tokens than characters, but never a token-free run.
        assert 1_000 < count_tokens(text) < len(text) // 4

    def test_a_short_text_is_counted_as_one_piece(self) -> None:
        encoder = tiktoken.get_encoding("cl100k_base")
        text = ("def handler(request):\n    return request.id\n" * 3_000)[:100_000]

        assert count_tokens(text) == len(encoder.encode_ordinary(text))

    def test_a_long_text_is_counted_whole(self) -> None:
        """No piece is dropped or counted twice; a cut can only shift a few tokens."""
        encoder = tiktoken.get_encoding("cl100k_base")
        text = "def handler(request):\n    return request.id\n" * 10_000

        assert abs(count_tokens(text) - len(encoder.encode_ordinary(text))) <= 10
