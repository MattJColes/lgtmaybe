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
    """

    blocks: list[tuple[int, int]]
    named: list[tuple[str, int, int]]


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
    blocks: set[tuple[int, int]] = set()
    named: set[tuple[str, int, int]] = set()
    # Decorator end line -> the earliest start of a decorator ending there.
    decorators: dict[int, int] = {}
    for match in iter_matches(stdout):
        span = match.get("range", {})
        start = span.get("start", {}).get("line")
        end = span.get("end", {}).get("line")
        if not (isinstance(start, int) and isinstance(end, int) and 0 <= start <= end):
            continue
        start, end = start + 1, end + 1  # ast-grep lines are 0-based
        rule_id = match.get("ruleId")
        if rule_id == "lgtmaybe-outline-blocks":
            blocks.add((start, end))
        elif rule_id == "lgtmaybe-outline-names":
            name = match.get("metaVariables", {}).get("single", {}).get("NAME", {}).get("text")
            if isinstance(name, str):
                named.add((name, start, end))
        elif rule_id == "lgtmaybe-outline-decorators":
            decorators[end] = min(start, decorators.get(end, start))

    def lead(start: int) -> int:
        """*start* moved up over the decorators stacked directly above it."""
        while start - 1 in decorators and decorators[start - 1] < start:
            start = decorators[start - 1]
        return start

    return DefinitionOutline(
        blocks=sorted({(lead(start), end) for start, end in blocks}),
        named=sorted(
            {(name, lead(start), end) for name, start, end in named},
            key=lambda item: (item[1], item[2], item[0]),
        ),
    )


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
