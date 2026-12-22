"""Excerpts of a file around the lines findings sit on, plus an outline of the rest.

The reflection auditor (``engine/reflect.py``) verifies each finding against
the head text of the file it sits on. A large file used to be sent whole and
cut at both ends when it did not fit, which could drop the very function a
mid-file finding is about. This module builds the smaller, targeted view
instead:

- the file's **prologue** (its opening lines, up to the first definition and
  at most :data:`PROLOGUE_LINES`), where imports live, so a "missing import"
  claim can still be checked;
- the **enclosing definition** of each finding's line (the innermost
  function, method or class span ast-grep reports), clipped around the line
  when it is huge, or a fixed window when the line sits at module level or no
  spans are known;
- an **outline**: the first line of every other definition, so the auditor can
  see that a validator or guard exists elsewhere in the file and defer for it
  rather than prune or keep on a guess.

Every rendered line keeps its original line number, and each elided region is
marked with the lines it hides. The helpers are pure: the caller supplies the
definitions (``boundaries.named_definitions``), so tests inject fakes and a
future outline of signatures and docstrings can reuse :func:`outline`.

The text passed in must already be redacted. Redaction runs over the whole
file before anything here slices it, because a cut can split a PEM block or a
quoted secret so that the pattern no longer matches what is shown.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

# (text, path) -> [(name, start, end)], 1-based and inclusive, as
# ``boundaries.named_definitions`` returns them. [] when nothing is known.
DefinitionFinder = Callable[[str, str], list[tuple[str, int, int]]]

# Opening lines always shown with an excerpt: imports and top-level constants
# usually live here, and rule (b) of the audit checks "missing import" claims
# against them. Bounded so a long constants block cannot crowd out the spans.
PROLOGUE_LINES = 40

# An enclosing definition longer than this is clipped to a window of this many
# lines around the finding. A method inside a 2,000-line class should show the
# method, and a giant function should show the code near the line, not cost
# the whole budget. 200 lines is a long function's worth of context.
MAX_SPAN_LINES = 200

# Ranges closer than this many hidden lines are joined: a one-line gap costs
# about what the elision marker replacing it would.
_MERGE_GAP = 1

# The tail of every elision marker. Shared, so a caller that tells an excerpt
# from a whole file by its markers (``reflect``) follows any change in wording.
ELIDED_MARK = " not shown]"

# Outline entries rendered before the rest are summarised as a count. Each is
# one line, so this bounds the outline near a couple of thousand tokens.
OUTLINE_LIMIT = 150


@dataclass(frozen=True)
class Excerpt:
    """A numbered excerpt of a file and the outline of what it leaves out."""

    body: str
    outline: list[str]


def enclosing_definition(
    definitions: Iterable[tuple[str, int, int]], line: int
) -> tuple[int, int] | None:
    """The innermost ``(start, end)`` definition span containing *line*, or None.

    A method sits inside its class, so the smallest containing span is the one
    that explains the line; the class still appears through the outline.
    """
    best: tuple[int, int] | None = None
    for _name, start, end in definitions:
        if start <= line <= end and (best is None or end - start < best[1] - best[0]):
            best = (start, end)
    return best


def merge_ranges(ranges: Iterable[tuple[int, int]]) -> list[tuple[int, int]]:
    """Sort inclusive line ranges and join those that overlap or nearly touch."""
    merged: list[tuple[int, int]] = []
    for start, end in sorted(ranges):
        if merged and start <= merged[-1][1] + 1 + _MERGE_GAP:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def excerpt_ranges(
    lines_of_interest: Iterable[int],
    definitions: Sequence[tuple[str, int, int]],
    *,
    total: int,
    window: int,
) -> list[tuple[int, int]]:
    """The merged, in-order line ranges to show for *lines_of_interest*.

    The prologue, then per line its enclosing definition (clipped to
    :data:`MAX_SPAN_LINES` around the line) or, at module level or with no
    definitions known, ``line ± window``. Every range is clamped to the file.
    """
    first = min((start for _name, start, _end in definitions), default=None)
    prologue_end = PROLOGUE_LINES if first is None else min(PROLOGUE_LINES, first - 1)
    ranges: list[tuple[int, int]] = []
    if prologue_end >= 1:
        ranges.append((1, min(total, prologue_end)))
    for line in lines_of_interest:
        span = enclosing_definition(definitions, line)
        if span is None:
            start, end = line - window, line + window
        else:
            start, end = span
            if end - start + 1 > MAX_SPAN_LINES:
                half = MAX_SPAN_LINES // 2
                start, end = max(start, line - half), min(end, line + half)
        ranges.append((max(1, start), min(total, end)))
    return merge_ranges(r for r in ranges if r[0] <= r[1])


def window_ranges(
    lines_of_interest: Iterable[int], radius: int, *, total: int
) -> list[tuple[int, int]]:
    """``line ± radius`` for each line of interest, clamped and merged.

    The shrinking fallback for an excerpt that does not fit: narrowing the
    radius towards the lines keeps every one of them and their nearest
    neighbours, where cutting the excerpt at both ends would drop the middle,
    which is exactly where a finding sits.
    """
    return merge_ranges(
        (max(1, line - radius), min(total, line + radius))
        for line in lines_of_interest
        if 1 <= line <= total
    )


def shrinking_radii(start: int) -> list[int]:
    """Radii from *start* down to 0, halving each step."""
    radii: list[int] = []
    radius = max(0, start)
    while radius > 0:
        radii.append(radius)
        radius //= 2
    return [*radii, 0]


def _number(n: int, text: str, width: int) -> str:
    return f"{n:>{width}} | {text}"


def _elided(first: int, last: int) -> str:
    if first == last:
        return f"... [line {first}{ELIDED_MARK}"
    return f"... [lines {first}-{last}{ELIDED_MARK}"


def render_excerpts(lines: Sequence[str], ranges: Sequence[tuple[int, int]]) -> str:
    """*ranges* of *lines* under their 1-based numbers, each gap marked."""
    width = len(str(len(lines)))
    out: list[str] = []
    cursor = 1
    for start, end in ranges:
        if start > cursor:
            out.append(_elided(cursor, start - 1))
        out.extend(_number(n, lines[n - 1], width) for n in range(start, end + 1))
        cursor = end + 1
    if cursor <= len(lines):
        out.append(_elided(cursor, len(lines)))
    return "\n".join(out)


def outline(
    lines: Sequence[str],
    definitions: Iterable[tuple[str, int, int]],
    *,
    shown: Sequence[tuple[int, int]] = (),
    limit: int = OUTLINE_LIMIT,
) -> list[str]:
    """The numbered first line of each definition that starts outside *shown*.

    A light outline: the signature's opening line only, which is enough for an
    auditor to see that a function exists and where. Past *limit* entries the
    rest are counted, not listed.
    """
    width = len(str(len(lines)))
    starts = sorted(
        {
            start
            for _name, start, _end in definitions
            if 1 <= start <= len(lines) and not any(a <= start <= b for a, b in shown)
        }
    )
    entries = [_number(start, lines[start - 1].rstrip(), width) for start in starts[:limit]]
    if len(starts) > limit:
        entries.append(f"... and {len(starts) - limit} more definitions")
    return entries


def file_lines(text: str) -> list[str]:
    """*text* split on ``\\n`` alone, as the diff parser counts lines."""
    return text.removesuffix("\n").split("\n")


def excerpt(
    text: str,
    lines_of_interest: Iterable[int],
    definitions: Sequence[tuple[str, int, int]],
    *,
    window: int,
) -> Excerpt:
    """The excerpt of already-redacted *text* around *lines_of_interest*."""
    lines = file_lines(text)
    ranges = excerpt_ranges(lines_of_interest, definitions, total=len(lines), window=window)
    return Excerpt(
        body=render_excerpts(lines, ranges),
        outline=outline(lines, definitions, shown=ranges),
    )
