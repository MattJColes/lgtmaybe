"""Unified-diff parsing primitives.

One home for the regexes and helpers that read a ``git diff``: splitting a diff
into per-file patches and parsing hunk headers. Shared by the engine (batching,
hunk expansion) and the github adapter (commentable-line index) so the patterns and their
off-by-one rules live in exactly one place.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

# ``diff --git`` is only a patch boundary: its old/new separator is ambiguous
# when a valid path itself contains `` b/``. The following metadata lines carry
# an unambiguous side prefix and optional tab-delimited timestamp.
FILE_HEADER_RE = re.compile(r"^diff --git .+$", re.MULTILINE)
_FIRST_HUNK_RE = re.compile(r"^@@", re.MULTILINE)

# git C-quotes a name it cannot print literally: one holding a double quote, a
# backslash or a control character, and (unless ``core.quotePath`` is off) one
# with non-ASCII bytes, written as octal escapes: ``"b/caf\303\251.py"``.
_QUOTED_RE = re.compile(r'"((?:\\.|[^"\\])*)"')
_QUOTED_GIT_LINE_RE = re.compile(r' "b/((?:\\.|[^"\\])*)"$')
# Both sides alike: the only split that reads a name holding `` b/`` correctly.
_SAME_GIT_LINE_RE = re.compile(r"^diff --git a/(.+) b/\1$")
_PLAIN_GIT_LINE_RE = re.compile(r'^diff --git (?:a/.+|"a/(?:\\.|[^"\\])*") b/(.+)$')
_ESCAPE_RE = re.compile(r"\\([0-3][0-7]{2}|.)")
_ESCAPES = {
    "a": "\a",
    "b": "\b",
    "f": "\f",
    "n": "\n",
    "r": "\r",
    "t": "\t",
    "v": "\v",
    '"': '"',
    "\\": "\\",
}

# "@@ -old_start[,old_len] +new_start[,new_len] @@[ section]"
HUNK_HEADER_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(.*)$")


@dataclass(frozen=True)
class HunkHeader:
    """The parsed numbers from a unified-diff hunk header.

    Lengths default to 1 when omitted (``@@ -3 +4 @@``), matching the diff spec.
    """

    old_start: int
    old_len: int
    new_start: int
    new_len: int
    section: str


def parse_hunk_header(line: str) -> HunkHeader | None:
    """Parse a hunk-header *line* into a HunkHeader, or None if it isn't one."""
    m = HUNK_HEADER_RE.match(line)
    if m is None:
        return None
    return HunkHeader(
        old_start=int(m.group(1)),
        old_len=int(m.group(2)) if m.group(2) is not None else 1,
        new_start=int(m.group(3)),
        new_len=int(m.group(4)) if m.group(4) is not None else 1,
        section=m.group(5),
    )


def _decode_quoted(body: str) -> str:
    """The name inside git's C-quotes, with its octal bytes read as UTF-8."""
    raw = bytearray()
    # Splitting on a one-group pattern alternates literal text and escape bodies.
    for index, part in enumerate(_ESCAPE_RE.split(body)):
        if index % 2 == 0:
            raw += part.encode("utf-8")
        elif len(part) == 3:
            raw.append(int(part, 8))
        else:
            raw += _ESCAPES.get(part, "\\" + part).encode("utf-8")
    return raw.decode("utf-8", errors="replace")


def _side_path(value: str, prefix: str) -> str | None:
    """The path on a ``---``/``+++`` line, or None (``/dev/null``, another prefix)."""
    quoted = _QUOTED_RE.match(value)
    # git ends a name that holds a space with a tab, outside any quotes.
    name = _decode_quoted(quoted.group(1)) if quoted else value.split("\t", 1)[0]
    return (name.removeprefix(prefix) or None) if name.startswith(prefix) else None


def patch_header(patch: str) -> str:
    """The lines of one file's *patch* before its first hunk.

    Only these describe the file. Every later line carries content written by
    the change's author, which can be made to look like any header line: an
    added line ``++ b/x`` renders as ``+++ b/x``.
    """
    hunk = _FIRST_HUNK_RE.search(patch)
    return patch if hunk is None else patch[: hunk.start()]


def _header_path(header: str) -> str | None:
    """The path one file's header lines name, or None when they name none.

    *header* must hold no hunk content (see :func:`patch_header`). The new side
    wins, then a rename's target, then the old side (a deletion). A patch with
    none of those lines (binary, mode-only) is named by its ``diff --git`` line.
    """
    new = renamed = old = git_line = None
    git_quoted = False
    for raw_line in header.split("\n"):
        line = raw_line.removesuffix("\r")
        if line.startswith("+++ "):
            new = new or _side_path(line.removeprefix("+++ "), "b/")
        elif line.startswith("--- "):
            old = old or _side_path(line.removeprefix("--- "), "a/")
        elif line.startswith("rename to "):
            value = line.removeprefix("rename to ")
            # Only git quotes a name, and then on its ``diff --git`` line as well.
            quoted = _QUOTED_RE.fullmatch(value) if git_quoted else None
            renamed = _decode_quoted(quoted.group(1)) if quoted else value
        elif line.startswith("diff --git "):
            if same := _SAME_GIT_LINE_RE.match(line):
                git_line = same.group(1)
            elif c_quoted := _QUOTED_GIT_LINE_RE.search(line):
                git_line = _decode_quoted(c_quoted.group(1))
                git_quoted = True
            elif plain := _PLAIN_GIT_LINE_RE.match(line):
                git_line = plain.group(1)
    return new or renamed or old or git_line


def walk_diff(diff: str) -> Iterator[tuple[str, str, int, int, str]]:
    """Yield ``(path, kind, old_line, new_line, text)`` per in-hunk line.

    The one home for the diff walk's off-by-one rules, so every consumer counts
    lines identically. ``kind`` is the line's marker — ``"-"`` deleted, ``"+"``
    added, ``" "`` context — and ``text`` is the line with that marker stripped.
    ``old_line`` / ``new_line`` are the line's number in the old / new file at
    the point it is yielded; only the sides the line exists on are meaningful
    (a deleted line has no new-file line, an added line no old-file line), and
    the counters advance only for the sides the line occupies.

    Lines outside a hunk (file/index headers, ``---``/``+++`` preamble) and the
    ``\\ No newline at end of file`` marker are not diff content and are skipped.
    """
    current_file: str | None = None
    header: list[str] = []
    new_line = 0
    old_line = 0
    in_hunk = False

    for raw_line in diff.removesuffix("\n").split("\n"):
        if FILE_HEADER_RE.match(raw_line):
            header = [raw_line]
            in_hunk = False
            continue
        hunk = parse_hunk_header(raw_line)
        if hunk is not None:
            # The path is settled once, from the lines above the first hunk.
            if not in_hunk:
                current_file = _header_path("\n".join(header))
            # Hunk header resets both counters to the hunk's starts. No position
            # arithmetic — line/side bind directly to file lines.
            new_line = hunk.new_start
            old_line = hunk.old_start
            in_hunk = True
            continue
        if not in_hunk:
            header.append(raw_line)
            continue
        if current_file is None:
            continue
        if raw_line.startswith("\\"):
            # "\ No newline at end of file" — a diff marker, not a real line. It
            # must not advance either counter or every later line shifts by one.
            continue
        if raw_line.startswith("-"):
            yield current_file, "-", old_line, new_line, raw_line[1:]
            old_line += 1
        elif raw_line.startswith("+"):
            yield current_file, "+", old_line, new_line, raw_line[1:]
            new_line += 1
        else:  # context line (leading " " or empty): advances both sides
            yield current_file, " ", old_line, new_line, raw_line[1:]
            new_line += 1
            old_line += 1


def changed_line_index(diff: str) -> dict[tuple[str, str], list[tuple[int, str]]]:
    """Map ``(path, side)`` → ordered ``(line_number, text)`` for each changed line.

    ``side`` is ``"RIGHT"`` for added (``+``) lines at their new-file line number
    and ``"LEFT"`` for deleted (``-``) lines at their old-file line number — the
    same coordinates GitHub anchors a review comment by. ``text`` is the line
    content with the ``+``/``-`` marker stripped (surrounding whitespace kept).

    Used to re-anchor a finding whose model-counted ``line`` drifted: the model
    returns the verbatim flagged line, which is matched back to the real changed
    line here. Context (unchanged) lines are skipped — a finding always anchors
    on a changed line.
    """
    index: dict[tuple[str, str], list[tuple[int, str]]] = {}
    for path, kind, old_line, new_line, text in walk_diff(diff):
        if kind == "-":
            index.setdefault((path, "LEFT"), []).append((old_line, text))
        elif kind == "+":
            index.setdefault((path, "RIGHT"), []).append((new_line, text))
        # context lines advance both counters but anchor nothing
    return index


def changed_line_count(diff: str) -> int:
    """Added/removed lines in *diff*, counting only inside hunks.

    The one home for "how big is this change". Every per-file patch out of
    :func:`split_by_file` carries a ``---``/``+++`` pair, so a naive
    ``startswith(("+", "-"))`` inflates each file's count by two. Excluding by
    ``+++``/``---`` prefix instead would undercount: an added line whose own
    content starts with ``++`` renders as ``+++ ...`` and is not a header.
    Headers only ever appear before a hunk opens, so tracking that is both
    shorter than special-casing them and exactly right.
    """
    count = 0
    in_hunk = False
    for line in diff.removesuffix("\n").split("\n"):
        if HUNK_HEADER_RE.match(line):
            in_hunk = True
        elif FILE_HEADER_RE.match(line):
            in_hunk = False
        elif in_hunk and line[:1] in ("+", "-"):
            count += 1
    return count


def hunk_for_line(diff: str, path: str, line: int, side: str = "RIGHT") -> str | None:
    """Return the single hunk (with its file header) covering ``(path, line, side)``.

    ``line`` is the new-file line for side ``"RIGHT"`` and the old-file line for
    ``"LEFT"`` — the same coordinates a review comment anchors by. Coverage uses
    the hunk header's ranges (``new_start..new_start+new_len-1`` on the right,
    the old counterpart on the left), so the first hunk whose range contains
    ``line`` is returned verbatim, prefixed with the file's diff header.

    Returns ``None`` when *path* is not in the diff or no hunk covers the line
    (e.g. a comment on a line outside the current diff). Used to give a
    finding-thread reply the surrounding changed code as grounding context.
    """
    for patch_path, patch in split_by_file(diff, [path]):
        if patch_path != path:
            continue
        lines = patch.removesuffix("\n").split("\n")
        hunk_starts = [i for i, raw in enumerate(lines) if parse_hunk_header(raw) is not None]
        if not hunk_starts:
            return None
        header = lines[: hunk_starts[0]]
        for idx, start in enumerate(hunk_starts):
            end = hunk_starts[idx + 1] if idx + 1 < len(hunk_starts) else len(lines)
            hunk = parse_hunk_header(lines[start])
            assert hunk is not None  # guaranteed by hunk_starts membership
            if side == "LEFT":
                lo, hi = hunk.old_start, hunk.old_start + hunk.old_len - 1
            else:
                lo, hi = hunk.new_start, hunk.new_start + hunk.new_len - 1
            if lo <= line <= hi:
                return "\n".join(header + lines[start:end])
        return None
    return None


def split_by_file(diff: str, changed_files: list[str] | None) -> list[tuple[str, str]]:
    """Split a unified diff into per-file ``(path, patch)`` pairs.

    Each patch runs from its ``diff --git`` header to the next one. When there
    are no headers the whole diff is treated as one patch, associated with the
    first changed file (or ``"unknown"`` when none is given).

    A patch's path comes from its header lines alone. When they name none, the
    changed file at the same position stands in. Pass None when this diff
    is itself the authoritative file list: missing headers then fail loudly.
    """
    matches = list(FILE_HEADER_RE.finditer(diff))
    if changed_files is None and not diff:
        return []
    if changed_files is None and not diff.startswith("diff --git "):
        raise ValueError("Missing file header in comparison diff")
    if not matches and changed_files is not None:
        return [(changed_files[0] if changed_files else "unknown", diff)]

    result: list[tuple[str, str]] = []
    for i, match in enumerate(matches):
        start = match.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(diff)
        patch = diff[start:end]
        path = _header_path(patch_header(patch))
        if not path:
            if changed_files is None:
                raise ValueError("Unreadable file header in comparison diff")
            path = changed_files[i] if i < len(changed_files) else "unknown"
        result.append((path, patch))
    return result
