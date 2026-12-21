"""Contract diff analysers: oasdiff and buf breaking, as grounding for api-design.

The ``api-design`` lens judges breaking changes by reading the diff. For HTTP
and gRPC contracts kept in OpenAPI or protobuf files, a deterministic tool can
check exactly what a model guesses at: a removed required response field, a
narrowed enum, a renumbered proto field. Each changed contract file is compared
with its base text, and the tool's verdict becomes a hint like any other
static-analysis tool's (``hint`` mode by default, so the model confirms it in
context before anything posts).

The base text is the PR's own merge base, rebuilt by reverse-applying the PR's
patch to the head text (``core.diff.reverse_patch``). A checkout of the base
branch would be the branch TIP: a field added to main after the branch was cut
would read as one the PR removed. Rebuilding from the patch needs no clone, so
it works on every forge and locally. A new file has no base, and a patch that
does not fit the head text gives none either: nothing is compared.

Sandboxing posture, on top of ``static_analysis``'s (scrubbed environment, hard
timeout, throwaway temp dir, PR code never executed — both tools only parse):

- the sandbox holds only the spec files, under fixed names for oasdiff, so a
  PR-authored ``.oasdiff.yaml``, ``buf.yaml`` or ``buf.work.yaml`` is never
  there to adopt, and each tool's config is pinned besides;
- oasdiff runs with ``--allow-external-refs=false``: a PR-authored ``$ref`` to
  a URL would otherwise make the runner fetch it (SSRF from the CI runner);
- buf resolves imports only from the changed protos; an import outside them
  fails to compile, and a failure is no hints, never a finding.
"""

from __future__ import annotations

import json
import subprocess
import tempfile
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from functools import partial
from pathlib import Path, PurePosixPath
from typing import Any

from lgtmaybe.core.diff import reverse_patch
from lgtmaybe.core.diffparse import split_by_file
from lgtmaybe.core.logging import get_logger
from lgtmaybe.core.models import ReviewConfig, Severity, StaticAnalysisTool

from .static_analysis import (
    CONTRACT_TOOLS,
    TOOL_TIMEOUT,
    ToolFinding,
    _posix_rel,
    above_floor,
    find_tool,
    scrubbed_env,
    write_corpus,
)

_log = get_logger(__name__)

__all__ = [
    "CONTRACT_TOOLS",
    "contract_bases",
    "head_line",
    "is_contract_file",
    "run_contract_analysis",
    "wanted_contracts",
]

_OPENAPI_SUFFIXES = frozenset({".yaml", ".yml", ".json"})

# Ceiling on comparisons running at once. Each is a short-lived parser process;
# the ceiling only keeps a PR that changes dozens of specs from forking dozens.
_MAX_WORKERS = 8


def is_openapi_file(path: str) -> bool:
    """An OpenAPI document by the usual name: ``openapi*.{yaml,yml,json}``."""
    pure = PurePosixPath(path)
    return pure.name.lower().startswith("openapi") and pure.suffix.lower() in _OPENAPI_SUFFIXES


def is_proto_file(path: str) -> bool:
    """A protobuf schema."""
    return PurePosixPath(path).suffix.lower() == ".proto"


def is_contract_file(path: str) -> bool:
    """Whether a contract diff tool has anything to say about *path*."""
    return is_openapi_file(path) or is_proto_file(path)


_RELEVANT: dict[StaticAnalysisTool, Callable[[str], bool]] = {
    StaticAnalysisTool.oasdiff: is_openapi_file,
    StaticAnalysisTool.buf: is_proto_file,
}


def _selected(cfg: ReviewConfig) -> list[StaticAnalysisTool]:
    """The contract tools this config runs, in its `tools` order."""
    sa = cfg.static_analysis
    return [tool for tool in sa.tools if tool in CONTRACT_TOOLS] if sa.enabled else []


def wanted_contracts(paths: list[str], cfg: ReviewConfig) -> list[str]:
    """The *paths* a selected contract tool would compare, so only those need a base."""
    tools = _selected(cfg)
    return [path for path in paths if any(_RELEVANT[tool](path) for tool in tools)]


def contract_bases(head: Mapping[str, str], diff: str, changed_files: list[str]) -> dict[str, str]:
    """Base text for each contract file in *head*, rebuilt from the PR's *diff*.

    *diff* must be the raw diff the head texts belong to, not the redacted one:
    a redacted line no longer matches its head line, so the rebuild refuses it.
    """
    patches = dict(split_by_file(diff, changed_files)) if diff else {}
    bases: dict[str, str] = {}
    for path, text in head.items():
        patch = patches.get(path)
        if not is_contract_file(path) or patch is None:
            continue
        base = reverse_patch(text, patch)
        if base is None:
            # A new file has nothing to break; anything else is a patch we
            # cannot trust to rebuild the base from.
            _log.info("no base text for a contract file — not compared", extra={"path": path})
            continue
        bases[path] = base
    return bases


def head_line(base: str, head: str, line: int) -> int:
    """Map 1-based *line* of *base* onto *head*.

    oasdiff locates a removal only in the base spec. A line the PR kept follows
    any insertion above it; a line it changed or removed lands where the change
    is in the head, which is where the finding belongs.
    """
    head_lines = head.removesuffix("\n").split("\n")
    target = line - 1
    matcher = SequenceMatcher(None, base.removesuffix("\n").split("\n"), head_lines, autojunk=False)
    mapped = len(head_lines)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if not i1 <= target < i2:
            continue
        if tag == "equal":
            mapped = j1 + (target - i1) + 1
        elif tag == "replace":
            mapped = min(j1 + (target - i1), j2 - 1) + 1
        else:  # "delete": the head line now sitting where it was
            mapped = j1 + 1
        break
    return max(1, min(mapped, len(head_lines)))


def run_contract_analysis(
    head: Mapping[str, str], base: Mapping[str, str], cfg: ReviewConfig
) -> list[ToolFinding]:
    """Run each selected contract tool over the files that have a base text.

    *head* is the scan corpus (every reviewed file's head text); *base* holds
    the base text of the contract files among them. Returns ``[]`` with no
    subprocess when the feature is off, no contract tool is selected or
    installed, or no contract file has a base. Every failure degrades to no
    hints from that tool. Findings come back in `tools` order, then path
    order, so the hint block stays byte-stable run to run.

    Every comparison (oasdiff once per spec, buf once) is submitted to one pool,
    each under its own timeout, and up to ``_MAX_WORKERS`` run in parallel. A
    PR changing many specs waits for the slowest batch, not for their sum.
    """
    jobs: list[Callable[[], list[ToolFinding]]] = []
    for tool in _selected(cfg):
        pairs = {
            path: (base[path], head[path])
            for path in sorted(head)
            if _RELEVANT[tool](path) and path in base
        }
        if not pairs:
            continue
        binary = find_tool(tool, cfg)
        if binary is None:
            continue
        if tool is StaticAnalysisTool.oasdiff:
            jobs.extend(
                partial(_oasdiff, binary, path, old, new) for path, (old, new) in pairs.items()
            )
        else:
            protos = {path: text for path, text in head.items() if is_proto_file(path)}
            bases = {path: old for path, (old, _) in pairs.items()}
            jobs.append(partial(_buf, binary, protos, bases))
    if not jobs:
        return []
    # `map` yields in submission order whatever order the processes finish in.
    with ThreadPoolExecutor(max_workers=min(len(jobs), _MAX_WORKERS)) as pool:
        findings = [finding for found in pool.map(lambda job: job(), jobs) for finding in found]
    return above_floor(findings, cfg)


def _execute(argv: list[str], cwd: Path, home: Path) -> subprocess.CompletedProcess[str]:
    """Run one contract tool in the sandbox; *home* is kept apart from the input."""
    return subprocess.run(  # noqa: S603 — argv is built here, never from PR data
        argv,
        cwd=str(cwd),
        env=scrubbed_env(home),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=TOOL_TIMEOUT,
    )


def _sandbox(work: Path, *names: str) -> list[Path]:
    """Create one directory per name under *work*."""
    dirs = [work / name for name in names]
    for directory in dirs:
        directory.mkdir()
    return dirs


# oasdiff grades each change: 3 is an error (a client breaks), 2 a warning.
_OASDIFF_LEVELS = {3: Severity.high, 2: Severity.medium}


def _oasdiff(binary: str, path: str, base: str, head: str) -> list[ToolFinding]:
    """Compare one OpenAPI file's base and head texts with ``oasdiff breaking``."""
    suffix = PurePosixPath(path).suffix.lower()
    old, new = f"base{suffix}", f"revision{suffix}"
    try:
        with tempfile.TemporaryDirectory(
            prefix="lgtmaybe-contract-", ignore_cleanup_errors=True
        ) as tmp:
            spec, home = _sandbox(Path(tmp).resolve(), "spec", "home")
            # Fixed names, not the PR path: oasdiff reads `ref:path` as a git
            # revision, and a PR path can hold a colon.
            (spec / old).write_text(base, encoding="utf-8")
            (spec / new).write_text(head, encoding="utf-8")
            config = home / "oasdiff.yaml"
            config.write_text("", encoding="utf-8")
            result = _execute(
                [
                    binary,
                    "breaking",
                    old,
                    new,
                    "--format",
                    "json",
                    # A PR-authored `$ref: http://…` must never be fetched.
                    "--allow-external-refs=false",
                    # Never a `.oasdiff.*` found by lookup; ours is empty.
                    "--config",
                    str(config),
                ],
                spec,
                home,
            )
        if result.returncode != 0:
            raise RuntimeError(f"exit status {result.returncode}")
        items = json.loads(result.stdout) or []
        return [_oasdiff_finding(item, path, base, head) for item in items]
    except Exception as exc:  # noqa: BLE001 — grounding is best-effort, never fatal
        _log.warning(
            "contract diff tool failed — skipping",
            extra={"tool": "oasdiff", "path": path, "error": str(exc)[:200]},
        )
        return []


def _source_line(item: dict[str, Any], key: str) -> int:
    source = item.get(key)
    line = source.get("line") if isinstance(source, dict) else None
    return line if isinstance(line, int) and line > 0 else 0


def _oasdiff_finding(item: dict[str, Any], path: str, base: str, head: str) -> ToolFinding:
    """Map one oasdiff change onto a hint about the head file."""
    line = _source_line(item, "revisionSource")
    if not line:
        # A removal exists only in the base: put it where the head changed.
        base_line = _source_line(item, "baseSource")
        line = head_line(base, head, base_line) if base_line else 1
    text = str(item.get("text", ""))
    operation, api_path = item.get("operation"), item.get("path")
    return ToolFinding(
        tool=StaticAnalysisTool.oasdiff.value,
        path=path,
        line=line,
        rule=str(item.get("id", "")),
        message=f"{operation} {api_path}: {text}" if operation and api_path else text,
        severity=_OASDIFF_LEVELS.get(item.get("level", 0), Severity.low),
    )


# Every rule in buf's FILE category is a wire or source break for some client.
# Pinned so a PR-authored buf.yaml can never narrow it (none is in the sandbox).
_BUF_CONFIG = json.dumps({"version": "v2", "breaking": {"use": ["FILE"]}})
# buf exits 100 when it found breaking changes; any other non-zero status is a
# failure. A proto that does not compile (an import outside the changed files)
# ALSO exits 100, reported as a `COMPILE` violation: that run compared nothing,
# so it is a failure too, never a finding.
_BUF_BREAKING = 100
_BUF_COMPILE = "COMPILE"


def _buf(binary: str, protos: Mapping[str, str], bases: Mapping[str, str]) -> list[ToolFinding]:
    """Compare the changed protos with their bases using ``buf breaking``.

    The head side holds every changed proto, so an import between two of them
    resolves; the base side holds only the files that had a base.
    """
    try:
        with tempfile.TemporaryDirectory(
            prefix="lgtmaybe-contract-", ignore_cleanup_errors=True
        ) as tmp:
            head_dir, base_dir, home = _sandbox(Path(tmp).resolve(), "head", "base", "home")
            write_corpus(head_dir, dict(protos))
            write_corpus(base_dir, dict(bases))
            result = _execute(
                [
                    binary,
                    "breaking",
                    ".",
                    "--against",
                    str(base_dir),
                    "--config",
                    _BUF_CONFIG,
                    "--against-config",
                    _BUF_CONFIG,
                    "--error-format",
                    "json",
                    "--disable-symlinks",
                ],
                head_dir,
                home,
            )
        if result.returncode not in (0, _BUF_BREAKING):
            raise RuntimeError(f"exit status {result.returncode}")
        items = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
        if any(item.get("type") == _BUF_COMPILE for item in items):
            raise RuntimeError("a proto did not compile")
        return [_buf_finding(item) for item in items]
    except Exception as exc:  # noqa: BLE001 — grounding is best-effort, never fatal
        # str(exc) only: buf's stderr quotes PR-authored proto text.
        _log.warning(
            "contract diff tool failed — skipping",
            extra={"tool": "buf", "error": str(exc)[:200]},
        )
        return []


def _buf_finding(item: dict[str, Any]) -> ToolFinding:
    """Map one ``buf breaking`` violation onto a hint; its line is already the head's."""
    line = item.get("start_line")
    return ToolFinding(
        tool=StaticAnalysisTool.buf.value,
        path=_posix_rel(str(item.get("path", ""))),
        line=line if isinstance(line, int) and line > 0 else 1,
        rule=str(item.get("type", "")),
        message=str(item.get("message", "")),
        severity=Severity.high,
    )
