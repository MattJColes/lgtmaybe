"""Symbol slices: send a deferred symbol's definition, not its whole file.

When a lens or the reflection auditor defers on a SYMBOL, ``retrieve.resolve_needs``
maps it to the file(s) that define it. Sending each whole file spends most of
the retrieval budget on code nobody asked about. This module cuts the file down
to what the deferral needs, using one ast-grep outline scan
(``boundaries.definition_outline``: parse-only, never executed, fork-safe).

A bare definition span loses context the body depends on, and the codebase
humility rule says the model must never guess what an unshown constant holds.
So a slice keeps:

- the definition itself, with the decorators or attributes stacked on it;
- every module-level line, which is every line no function, method or class body
  covers: the import block, constants, assignments and type declarations;
- for a nested definition (a method), each enclosing definition's own lines: the
  class header, its fields and attributes, and its closing line, but not its
  other methods' bodies.

Every kept piece is headed with the file's real line numbers and every gap is
marked, so the auditor can still compare findings by line. The text given here
must already be redacted (``resolve_needs`` redacts the whole file first), so a
span boundary can never split a secret into pieces the patterns miss.

Anything that cannot be sliced safely gives None and the caller sends the whole
file, as before: an unsupported language, no binary, a failed scan, or a
requested name with no definition in the file.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from .astgrep import _find_binary, symbol_name
from .boundaries import BoundaryRunner, DefinitionOutline, definition_outline
from .compress import count_tokens

# Send the whole file instead once a slice costs this share of it or more. At
# that size the elided code saves little, the markers eat into the saving, and
# the whole file removes any chance that the dropped lines held what the model
# needed. Measured in tokens, the unit the retrieval budget is charged in.
SLICE_MAX_RATIO = 0.7


def slice_symbols(
    text: str,
    path: str,
    names: Sequence[str],
    *,
    runner: BoundaryRunner | None = None,
    find_binary: Callable[[], str | None] = _find_binary,
) -> str | None:
    """A rendered slice of *text* holding the definitions of *names*, or None.

    *names* may be dotted references (``self.size``, ``mod.func``); each is
    matched by its last segment, as symbol resolution does. Several names in
    one file give one slice, so the shared imports appear once. None when the
    file cannot be sliced, including when any one name has no definition here:
    a slice that silently lost a requested definition would be worse than the
    whole file.
    """
    wanted: list[str] = []
    for raw in names:
        name = symbol_name(raw)
        if name is None:
            return None
        wanted.append(name)
    wanted = list(dict.fromkeys(wanted))
    if not wanted:
        return None
    outline = definition_outline(text, path, runner=runner, find_binary=find_binary)
    if outline is None:
        return None
    return render_slice(text, outline, wanted)


def symbol_context(
    text: str,
    path: str,
    names: Sequence[str],
    *,
    runner: BoundaryRunner | None = None,
    find_binary: Callable[[], str | None] = _find_binary,
) -> str:
    """The text to send for *names* in *path*: their slice when it pays, else *text*.

    The whole file when :func:`slice_symbols` gives None or the slice would cost
    :data:`SLICE_MAX_RATIO` of the file or more.
    """
    sliced = slice_symbols(text, path, names, runner=runner, find_binary=find_binary)
    if sliced is None or count_tokens(sliced) >= SLICE_MAX_RATIO * count_tokens(text):
        return text
    return sliced


def render_slice(text: str, outline: DefinitionOutline, names: Sequence[str]) -> str | None:
    """Render the slice of *text* for bare *names* from a ready *outline*.

    Pure: no scan, so a caller holding an outline can cut several slices from
    it. None when any of *names* has no definition in *outline*.
    """
    lines = _lines(text)
    total = len(lines)
    targets = [(name, start, end) for name, start, end in outline.named if name in names]
    if {name for name, _, _ in targets} != set(names):
        return None

    def span(start: int, end: int) -> set[int]:
        return set(range(max(1, start), min(total, end) + 1))

    def elidable(block: tuple[int, int]) -> set[int]:
        """*block*'s lines, less any it shares with code outside it."""
        return span(*block) - outline.shared

    keep: set[int] = set()
    # Module level: every line no body-opening definition covers.
    covered: set[int] = set()
    for block in outline.blocks:
        covered |= elidable(block)
    keep |= span(1, total) - covered
    labels: dict[int, list[str]] = {}
    for name, start, end in targets:
        keep |= span(start, end)
        labels.setdefault(start, []).append(name)
        # Each enclosing definition's own lines: its header, fields and closing
        # line, minus the bodies of the definitions nested inside it.
        for outer in outline.blocks:
            if outer == (start, end) or not _contains(outer, (start, end)):
                continue
            own = span(*outer)
            for inner in outline.blocks:
                if inner != outer and _contains(outer, inner):
                    own -= elidable(inner)
            keep |= own
    return _render(lines, keep, labels, names)


def _lines(text: str) -> list[str]:
    """*text*'s lines, numbered as ast-grep numbers them: split on newlines only.

    ``str.splitlines`` also breaks on a form feed, U+2028 and other separators
    ast-grep does not count, which would shift every number after one. A
    trailing carriage return is dropped so CRLF files render cleanly.
    """
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return [line.removesuffix("\r") for line in lines]


def _contains(outer: tuple[int, int], inner: tuple[int, int]) -> bool:
    """Whether the line span *outer* holds all of *inner*."""
    return outer[0] <= inner[0] and inner[1] <= outer[1]


def _render(
    lines: list[str], keep: set[int], labels: dict[int, list[str]], names: Sequence[str]
) -> str:
    """Kept lines as numbered pieces, blank edges trimmed, gaps marked."""
    total = len(lines)
    pieces: list[tuple[int, int]] = []
    for number in sorted(keep):
        if pieces and pieces[-1][1] == number - 1:
            pieces[-1] = (pieces[-1][0], number)
        else:
            pieces.append((number, number))
    trimmed: list[tuple[int, int]] = []
    for start, end in pieces:
        while start <= end and not lines[start - 1].strip():
            start += 1
        while end >= start and not lines[end - 1].strip():
            end -= 1
        if start <= end:
            trimmed.append((start, end))

    out = [
        f"[Symbol slice: the definition of {', '.join(names)} with this file's imports, "
        "module-level lines and enclosing class lines. Other lines are not shown, so do "
        "not assume what they contain. Line numbers are the file's own.]"
    ]
    shown_to = 0
    for start, end in trimmed:
        if start > shown_to + 1:
            out.append(f"[... lines {shown_to + 1}-{start - 1} not shown ...]")
        named = list(
            dict.fromkeys(
                name
                for line, found in sorted(labels.items())
                if start <= line <= end
                for name in found
            )
        )
        header = f"[lines {start}-{end}: {', '.join(named)}]" if named else f"[lines {start}-{end}]"
        out.append(header)
        out.extend(lines[start - 1 : end])
        shown_to = end
    if shown_to < total:
        out.append(f"[... lines {shown_to + 1}-{total} not shown ...]")
    return "\n".join(out) + "\n"
