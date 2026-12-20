"""Check review suggestions against changed lines and validate edits in the destination file."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from enum import Enum, auto
from pathlib import Path
from tempfile import TemporaryDirectory

from lgtmaybe.core.logging import get_logger
from lgtmaybe.core.models import ReviewFinding

from .astgrep import block_kinds_for_path
from .risk import is_test_path
from .static_analysis import scrubbed_env

_log = get_logger(__name__)


_ADJACENT_MEAN = re.compile(
    r"if\((?P<index>[\w$]+)%1===0\)return"
    r"0?\.5\*(?P<array>[\w$]+)\[(?P=index)-1\]\+0?\.5\*(?P=array)\[(?P=index)\];?"
)


def _length_alias(lines: list[str], row: int, array: str, index: str) -> str | None:
    """Require a direct length assignment, optionally followed by index arithmetic."""
    prior = (lines[i].strip() for i in range(row - 1, -1, -1) if lines[i].strip())
    statement = next(prior, "")
    if re.fullmatch(rf"{re.escape(index)}\s*=\s*[\w$*/+. -]+;", statement):
        statement = next(prior, "")
    alias = re.fullmatch(
        rf"(?:const |let |var )?([a-zA-Z_$][\w$]*)\s*=\s*{re.escape(array)}\.length;",
        statement.rsplit("{", 1)[-1].strip(),
    )
    return alias[1] if alias else None


def _preserve_empty_input(lines: list[str], row: int, replacement: str) -> str:
    """Keep the original mean on empty input and fix only the rounded upper endpoint."""
    original = lines[row].rstrip("\r\n")
    compact = "".join(original.split())
    mean = _ADJACENT_MEAN.fullmatch(compact)
    if not mean:
        return replacement
    index, array = mean.group("index", "array")
    size = _length_alias(lines, row, array, index)
    if not size:
        return replacement
    edit = "".join(replacement.split())
    last = f"{index} === {size} ? {array}[{size} - 1] :"
    # A bounds-only edit still falls through to an invalid element at length.
    bounded = compact.replace(")return", f"&&{index}>0&&{index}<{size})return")
    if edit == bounded:
        following = next((line for line in lines[row + 1 :] if line.strip()), "")
        if not "".join(following.split()).startswith(f"return{array}[Math.floor({index})];"):
            return replacement
    elif edit != compact.replace("return", "return" + last.replace(" ", ""), 1):
        return replacement
    return original.replace("return", f"return {size} > 0 && {last}", 1)


class _Verdict(Enum):
    KEEP = auto()
    WITHHOLD = auto()
    REDUNDANT = auto()


def _check(language: str, source: str, start: int, end: int, copy_only: bool) -> _Verdict:
    try:
        with TemporaryDirectory() as root:
            env = scrubbed_env(Path(root))
            if getattr(sys, "frozen", False):
                # Reuse the extracted bundle instead of unpacking it for every edit.
                env.update({k: v for k, v in os.environ.items() if k.startswith("_PYI_")})
                parser = ["--internal-check-js"]
            else:
                parser = ["-I", str(Path(__file__).with_name("_syntax.py"))]
            result = subprocess.run(
                [
                    sys.executable,
                    *parser,
                    language,
                    str(start),
                    str(end),
                    "copy" if copy_only else "edit",
                ],
                cwd=root,
                env=env,
                input=source.encode("utf-8"),
                capture_output=True,
                timeout=5,
                check=False,
            )
    except subprocess.TimeoutExpired:
        _log.warning("suggestion syntax check timed out")
        return _Verdict.WITHHOLD
    except (OSError, subprocess.SubprocessError, UnicodeError):
        _log.warning("could not check suggestion syntax")
        return _Verdict.WITHHOLD
    if result.returncode:
        return _Verdict.WITHHOLD
    if result.stdout.strip() == b"redundant-copy":
        return _Verdict.REDUNDANT
    return _Verdict.KEEP


# Prove the entire argument is one double-quoted scalar. Mixed words,
# substitutions and extra commands need shell parsing, so leave them alone.
_QUOTED_CD = re.compile(
    r'cd\s+(?:--\s+)?"\$(?:[a-zA-Z_]\w*|\{[a-zA-Z_]\w*\})"'
    r"(?:\s*\|\|\s*(?:return|exit)(?:\s+\d+)?)?;?"
)


def _contradicted_quote(finding: ReviewFinding, original: str) -> bool:
    return (
        finding.side == "RIGHT"
        and finding.path.endswith((".sh", ".bash", ".zsh"))
        and _QUOTED_CD.fullmatch(original.strip()) is not None
        and re.search(r"\b(?:quote|unquoted|quoting)\b", finding.title, re.I) is not None
        and re.search(
            r"\b(?:unquoted|word splitting|globbing)\b", f"{finding.title} {finding.body}", re.I
        )
        is not None
    )


def check_changed_lines(
    findings: list[ReviewFinding],
    index: dict[tuple[str, str], list[tuple[int, str, str, str]]],
) -> list[ReviewFinding]:
    """Check snapped suggestions against their original changed lines before deduplication."""
    kept = []
    for snapped in findings:
        if snapped.anchored:
            rows = index.get((snapped.path, snapped.side), [])
            original = next((text for line, text, _, _ in rows if line == snapped.line), None)
            if original is not None:
                checked = check_changed_line(snapped, original)
                if checked is None:
                    continue
                snapped = checked
        kept.append(snapped)
    return kept


def check_changed_line(finding: ReviewFinding, original: str) -> ReviewFinding | None:
    """Reject a disproved diagnosis before it can win deduplication on this line."""
    if _contradicted_quote(finding, original):
        _log.info("dropping contradicted unquoted cd claim", extra={"path": finding.path})
        return None
    # A no-op alone says nothing about the diagnosis. Preserve indentation:
    # replacing a single line with a differently indented one can fix a bug.
    edit = finding.suggestion
    if edit is None:
        return finding
    if edit.removesuffix("\n").removesuffix("\r") == original.removesuffix("\r"):
        return finding.model_copy(update={"suggestion": None})
    return finding


# A test declaration can parse perfectly inside an application file.
_TEST_CODE = re.compile(
    r"""^[ \t]*(?:(?:async )?def test_\w+\s*\(|func Test\w*\(\w+ \*testing\.T|"""
    r"""(?:describe|it|test)(?:\.(?:skip|only))?\s*\(\s*['"`])""",
    re.MULTILINE,
)


def checked_suggestion(finding: ReviewFinding, files: dict[str, str]) -> ReviewFinding | None:
    """Keep the diagnosis without an unverifiable edit.

    Only a proven redundant copy on a private temporary drops the finding.
    """
    replacement = finding.suggestion
    if replacement is None:
        return finding
    if not is_test_path(finding.path.lower()) and (
        _TEST_CODE.search(replacement)
        or (
            finding.category == "tests"
            and re.search(r"\b(?:tests?|coverage|assertions?)\b", finding.title, re.IGNORECASE)
        )
    ):
        return finding.model_copy(update={"suggestion": None})
    spec = block_kinds_for_path(finding.path)
    if not spec or spec[0] not in {"javascript", "typescript", "tsx", "python", "go"}:
        return finding
    lines = files.get(finding.path, "").splitlines(keepends=True)
    if finding.anchored and finding.side == "RIGHT" and 1 <= finding.line <= len(lines):
        original = lines[finding.line - 1]
        if spec[0] in {"javascript", "typescript", "tsx"}:
            replacement = _preserve_empty_input(lines, finding.line - 1, replacement)
        # Repeating the enclosing declaration is often legal syntax but inserts
        # a second block when applied as a single-line GitHub suggestion.
        first = replacement.strip().split("\n", 1)[0].strip()
        repeats = "\n" in replacement.strip() and any(
            line.strip() == first
            for line in lines[
                max(0, finding.line - 1 - len(replacement.splitlines())) : finding.line - 1
            ]
        )
        if not repeats and (spec[0] == "python" or original.strip() != replacement.strip()):
            lines[finding.line - 1] = replacement + "\n"
            copy_only = (
                finding.category == "correctness"
                and ".sort(" in original
                and replacement.strip() == original.strip().replace(".sort(", ".slice().sort(", 1)
            )
            start = finding.line - 1
            status = _check(
                spec[0], "".join(lines), start, start + replacement.count("\n"), copy_only
            )
            if status is _Verdict.REDUNDANT and copy_only:
                _log.info(
                    "dropping redundant copy on private temporary", extra={"path": finding.path}
                )
                return None
            if status is _Verdict.KEEP:
                return finding.model_copy(update={"suggestion": replacement})
    _log.info(
        "withholding unverified suggestion", extra={"path": finding.path, "line": finding.line}
    )
    return finding.model_copy(update={"suggestion": None})
