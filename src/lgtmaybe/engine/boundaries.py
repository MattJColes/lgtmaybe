"""Function/class boundary detection for context expansion (P4 remainder).

PR-Agent expands hunk context to the enclosing function rather than a fixed
line count; this module supplies the boundaries. ast-grep (already a core
dependency — the same binary symbol resolution uses, never a second AST
stack) parses the head file text and reports where function/class definitions
START, so ``compress.expand_hunks`` can pad the leading context up to the
enclosing signature when it sits above the fixed window.

The language table is astgrep.py's single one: this module asks it for the
``block`` kinds — the ones that OPEN a body worth padding to (functions, methods,
classes), never a ``variable_declarator`` — and an extension it doesn't list
simply keeps the fixed-line pad.

Parsing, not executing: the text is written to a throwaway temp file and
structurally scanned, the same fork-safety posture as symbol resolution and
static analysis. Best-effort throughout — an unsupported language, a missing
binary, or any ast-grep failure returns ``[]`` and the caller keeps the plain
fixed-line pad.
"""

from __future__ import annotations

import json
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

from lgtmaybe.core.logging import get_logger

from .astgrep import (
    _default_runner,
    _find_binary,
    block_kinds_for_path,
    definition_names_rule,
    iter_matches,
    outline_rule,
    rule_yaml,
)

_log = get_logger(__name__)

# Abstracts the ast-grep subprocess: (binary, rule_yaml, file) -> stdout ("" on
# failure). Injected so tests don't have to shell out.
BoundaryRunner = Callable[[str, str, Path], str]


def definition_spans(
    text: str,
    path: str,
    *,
    runner: BoundaryRunner | None = None,
    find_binary: Callable[[], str | None] = _find_binary,
) -> list[tuple[int, int]]:
    """Sorted 1-based ``(start, end)`` lines of definitions in *text*, inclusive.

    The END matters as much as the start: a definition that has already closed
    does not enclose a later line. Without it, module-level code sitting after a
    function looked "enclosed" by that function, and the caller padded a hunk
    back into an unrelated body.

    ``[]`` whenever boundaries can't be found cheaply and safely: unsupported
    extension, no ast-grep binary, or any scan/parse failure — the caller then
    pads by fixed line count exactly as before.
    """
    lang_defs = block_kinds_for_path(path)
    if lang_defs is None:
        return []
    return _parse_spans(_scan_text(text, path, rule_yaml(*lang_defs), runner, find_binary))


def named_definitions(
    text: str,
    path: str,
    *,
    runner: BoundaryRunner | None = None,
    find_binary: Callable[[], str | None] = _find_binary,
) -> list[tuple[str, int, int]]:
    """``(name, start, end)`` of each definition in *text*, 1-based and inclusive.

    The same body-opening kinds as :func:`definition_spans`, each with the name
    its own ``name`` field holds, so related-test discovery can say WHICH
    function a changed line sits in. A definition with no direct ``name`` field
    (a Rust ``impl``) is simply absent. ``[]`` on the same failures as
    :func:`definition_spans`.
    """
    lang_defs = block_kinds_for_path(path)
    if lang_defs is None:
        return []
    stdout = _scan_text(text, path, definition_names_rule(*lang_defs), runner, find_binary)
    out: set[tuple[str, int, int]] = set()
    for match in iter_matches(stdout):
        name = match.get("metaVariables", {}).get("single", {}).get("NAME", {}).get("text")
        span = match.get("range", {})
        start = span.get("start", {}).get("line")
        end = span.get("end", {}).get("line")
        if (
            isinstance(name, str)
            and isinstance(start, int)
            and isinstance(end, int)
            and 0 <= start <= end
        ):
            out.add((name, start + 1, end + 1))  # ast-grep lines are 0-based
    return sorted(out, key=lambda item: (item[1], item[2], item[0]))


class DefinitionOutline(NamedTuple):
    """Where a file's definitions sit, 1-based and inclusive, decorators attached.

    ``blocks`` are the body-opening definitions (functions, methods, classes): the
    spans a symbol slice may elide. ``named`` is every definition symbol
    resolution can match, constants and types included, with its own name: the
    spans a slice can be asked for. A definition's start is moved up to its first
    decorator or attribute, so cutting the span out keeps them.

    ``shared`` are the lines where a block boundary meets code outside the block:
    a class header and its fields on a method's opening line, or module code
    after a function's closing brace. Eliding such a line would erase that code
    with the block, so a slice keeps it.

    ``bodies`` are each function's (never a class's) body lines past its
    signature: what a file outline cuts. The line opening a brace body stays
    with the signature and a line holding only the closing brace stays too, so
    the cut is the interior. A one-line function has no body to cut.
    """

    blocks: list[tuple[int, int]]
    named: list[tuple[str, int, int]]
    shared: frozenset[int] = frozenset()
    bodies: list[tuple[int, int]] = []


def definition_outline(
    text: str,
    path: str,
    *,
    runner: BoundaryRunner | None = None,
    find_binary: Callable[[], str | None] = _find_binary,
) -> DefinitionOutline | None:
    """The :class:`DefinitionOutline` of *text*, from one ast-grep scan, or None.

    None when it can't be had safely: an unsupported extension, no binary, or a
    scan whose output is not a JSON match array (a failed run). A scan that ran
    and matched nothing is an empty outline, not None.
    """
    rule = outline_rule(path)
    if rule is None:
        return None
    stdout = _scan_text(text, path, rule, runner, find_binary)
    try:
        if not isinstance(json.loads(stdout), list):
            return None
    except json.JSONDecodeError:
        return None
    # Keyed by start (line, column), so a decorator attaches to the exact node
    # the AST named as its owner, never to whatever starts on the next line.
    blocks: set[tuple[int, int, int, int]] = set()
    named: set[tuple[str, int, int, int]] = set()
    # (start line, start column, end line, end column) of each function body.
    bodies: set[tuple[int, int, int, int]] = set()
    # Owner start (line, column) -> where the first decorator it owns starts.
    leads: dict[tuple[int, int], tuple[int, int]] = {}
    for match in iter_matches(stdout):
        span = match.get("range")
        bounds = _line_range(span)
        if bounds is None:
            continue
        start, end, column = bounds
        rule_id = match.get("ruleId")
        if rule_id == "lgtmaybe-outline-blocks":
            end_column = span.get("end", {}).get("column") if isinstance(span, dict) else None
            blocks.add((start, column, end, end_column if isinstance(end_column, int) else 0))
        elif rule_id == "lgtmaybe-outline-names":
            name = match.get("metaVariables", {}).get("single", {}).get("NAME", {}).get("text")
            if isinstance(name, str):
                named.add((name, start, column, end))
        elif rule_id == "lgtmaybe-outline-bodies":
            body = match.get("metaVariables", {}).get("single", {}).get("BODY", {}).get("range")
            body_bounds = _line_range(body)
            if body_bounds is not None and isinstance(body, dict):
                end_column = body.get("end", {}).get("column")
                bodies.add(
                    (
                        body_bounds[0],
                        body_bounds[2],
                        body_bounds[1],
                        end_column if isinstance(end_column, int) else 0,
                    )
                )
        elif rule_id == "lgtmaybe-outline-decorators":
            owner = match.get("metaVariables", {}).get("single", {}).get("OWNER", {})
            owner_bounds = _line_range(owner.get("range"))
            if owner_bounds is not None:
                key = (owner_bounds[0], owner_bounds[2])
                leads[key] = min((start, column), leads.get(key, (start, column)))

    def lead(start: int, column: int) -> tuple[int, int]:
        """Where *start* really begins: at the first decorator it owns, if any."""
        return min((start, column), leads.get((start, column), (start, column)))

    lines = [line.removesuffix("\r") for line in text.split("\n")]

    def line_text(number: int) -> str:
        return lines[number - 1] if 0 < number <= len(lines) else ""

    shared: set[int] = set()
    for start, column, end, end_column in blocks:
        first, first_column = lead(start, column)
        if line_text(first)[:first_column].strip():
            shared.add(first)
        # A closing `;` or `,` is the block's own punctuation, not other code.
        if line_text(end)[end_column:].strip().strip(";,").strip():
            shared.add(end)

    interiors: set[tuple[int, int]] = set()
    for start, column, end, end_column in bodies:
        opening = line_text(start)
        # A body opening on its signature's line (a brace) or holding only its
        # opening brace keeps that line; one starting on its own line (Python,
        # Ruby) is cut from there.
        if opening[:column].strip() or opening[column:].strip() == "{":
            start += 1
        # A line holding only the closing brace stays with the outline.
        if line_text(end)[:end_column].strip() == "}":
            end -= 1
        if start <= end:
            interiors.add((start, end))

    return DefinitionOutline(
        bodies=sorted(interiors),
        blocks=sorted({(lead(start, column)[0], end) for start, column, end, _ in blocks}),
        named=sorted(
            {(name, lead(start, column)[0], end) for name, start, column, end in named},
            key=lambda item: (item[1], item[2], item[0]),
        ),
        shared=frozenset(shared),
    )


def _line_range(span: object) -> tuple[int, int, int] | None:
    """1-based ``(start line, end line, start column)`` of an ast-grep range.

    None for a missing, malformed or inverted range, which is dropped rather
    than guessed at.
    """
    if not isinstance(span, dict):
        return None
    start = span.get("start", {}).get("line")
    end = span.get("end", {}).get("line")
    column = span.get("start", {}).get("column", 0)
    if not (isinstance(start, int) and isinstance(end, int) and isinstance(column, int)):
        return None
    if not 0 <= start <= end:
        return None
    return start + 1, end + 1, column  # ast-grep lines are 0-based


def _scan_text(
    text: str,
    path: str,
    rule: str,
    runner: BoundaryRunner | None,
    find_binary: Callable[[], str | None],
) -> str:
    """Scan *text* (as a throwaway file with *path*'s suffix) with *rule*; stdout.

    "" when no binary is installed. The text is written, parsed and discarded,
    never executed.
    """
    binary = find_binary()
    if binary is None:
        return ""
    run = runner if runner is not None else _default_runner
    with tempfile.TemporaryDirectory(prefix="lgtmaybe-bounds-", ignore_cleanup_errors=True) as tmp:
        target = Path(tmp) / f"file{Path(path).suffix.lower()}"
        target.write_text(text, encoding="utf-8")
        return run(binary, rule, target)


def _parse_spans(stdout: str) -> list[tuple[int, int]]:
    """1-based, de-duplicated, sorted ``(start, end)`` spans from ast-grep's matches.

    A match whose range is missing, malformed, or inverted is dropped rather
    than guessed at — a wrong span would pad a hunk to the wrong place.
    """
    spans: set[tuple[int, int]] = set()
    for match in iter_matches(stdout):
        span = match.get("range", {})
        start = span.get("start", {}).get("line")
        end = span.get("end", {}).get("line")
        if isinstance(start, int) and isinstance(end, int) and 0 <= start <= end:
            spans.add((start + 1, end + 1))  # ast-grep lines are 0-based
    return sorted(spans)
