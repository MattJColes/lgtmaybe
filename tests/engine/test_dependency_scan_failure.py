"""A dependency scan that fails must be named in the summary, not read as clean.

osv-scanner 2.0.2 exits 0 with no vulnerabilities, 1 with some, 128 when it
found no packages, and 127 for an error such as a missing offline database. With
no database for one ecosystem of several it can still exit 1, and then reports
advisories against the wrong packages, so only its stderr line says the scan is
unusable. A manifest it cannot parse is skipped with another stderr line, and the
exit status is then 128 or, beside a vulnerable manifest, 1.

When the scanner posts findings itself, a failed scan also leaves the review
incomplete: a completed head would let resolve-on-fix close an advisory that is
still open.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from types import SimpleNamespace

import pytest

import lgtmaybe.engine.static_analysis as static_analysis
from lgtmaybe.core.models import (
    PRContext,
    Provider,
    ReviewConfig,
    ReviewFinding,
    StaticAnalysisTool,
    ToolMode,
)
from lgtmaybe.engine import INCOMPLETE_MARKER, LLMReviewEngine
from lgtmaybe.review import run_review
from tests.fakes import FakeGitHub, FakeProvider

_NOTICE = "dependency scan failed"
_NO_DATABASE = (
    "could not load db for npm ecosystem: unable to fetch OSV database: "
    "no offline version of the OSV database is available\n"
)
_REPORT = json.dumps(
    {
        "results": [
            {
                "source": {"path": "uv.lock"},
                "packages": [
                    {
                        "package": {"name": "jinja2", "version": "2.4.1"},
                        "vulnerabilities": [
                            {"id": "GHSA-1234", "database_specific": {"severity": "HIGH"}}
                        ],
                    }
                ],
            }
        ]
    }
)
_EMPTY_REPORT = json.dumps({"results": []})
_UNREAD_MANIFEST = (
    "Error during extraction: (extracting as javascript/packagelockjson) "
    'could not extract from "tmp/package-lock.json": invalid character\n'
)
_NO_SOURCES = "No package sources found, --help for usage information.\n"

_CTX = PRContext(
    diff="diff --git a/f.py b/f.py\n@@ -1 +1,2 @@\n old\n+new\n",
    changed_files=["f.py", "uv.lock"],
    base_sha="abc",
    head_sha="def",
    repo="org/repo",
    pr_number=3,
    file_contents={"f.py": "old\nnew\n"},
    scan_contents={"uv.lock": "a\nb\n"},
)


class _NoFindings(FakeProvider):
    def complete(self, messages, model, **opts):  # type: ignore[no-untyped-def,override]
        result = super().complete(messages, model, **opts)
        return result.model_copy(update={"text": "[]"})


def _arrange(
    monkeypatch: pytest.MonkeyPatch,
    *,
    returncode: int = 0,
    stdout: str = _EMPTY_REPORT,
    stderr: str = "",
    raises: Exception | None = None,
    mode: ToolMode = ToolMode.finding,
) -> tuple[LLMReviewEngine, ReviewConfig]:
    """An engine with the real runner and a stand-in osv-scanner process."""

    def run(argv: list[str], **kwargs: object) -> SimpleNamespace:
        if raises is not None:
            raise raises
        return SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr)

    monkeypatch.setattr(
        "lgtmaybe.engine.stages.run_static_analysis", static_analysis.run_static_analysis
    )
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(subprocess, "run", run)
    cfg = ReviewConfig(provider=Provider.ollama, model="llama3")
    scan = cfg.static_analysis.model_copy(
        update={
            "tools": [StaticAnalysisTool.osv_scanner],
            "tool_mode": {StaticAnalysisTool.osv_scanner: mode},
        }
    )
    return LLMReviewEngine(_NoFindings()), cfg.model_copy(update={"static_analysis": scan})


def _review(
    monkeypatch: pytest.MonkeyPatch, *, ctx: PRContext = _CTX, **outcome: object
) -> tuple[list[ReviewFinding], str]:
    """Review *ctx* with the scanner in finding mode."""
    engine, cfg = _arrange(monkeypatch, **outcome)  # type: ignore[arg-type]
    return engine.review(ctx, cfg)


@pytest.mark.parametrize(
    "outcome",
    [
        pytest.param(
            {"returncode": 127, "stderr": _NO_DATABASE}, id="no-database-for-any-ecosystem"
        ),
        pytest.param({"returncode": 127, "stdout": ""}, id="general-error"),
        pytest.param({"returncode": -9, "stdout": ""}, id="killed"),
        pytest.param({"stdout": "not json"}, id="unreadable-report"),
        pytest.param({"raises": subprocess.TimeoutExpired("osv-scanner", 1)}, id="timed-out"),
        pytest.param(
            {"returncode": 128, "stdout": "", "stderr": _UNREAD_MANIFEST + _NO_SOURCES},
            id="only-manifest-unparsed",
        ),
    ],
)
def test_a_failed_scan_is_named_in_the_summary(
    monkeypatch: pytest.MonkeyPatch, outcome: dict[str, object]
) -> None:
    findings, summary = _review(monkeypatch, **outcome)  # type: ignore[arg-type]

    assert findings == []
    assert _NOTICE in summary
    assert "LGTM" not in summary


def test_an_unparsed_manifest_keeps_the_other_advisories(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    findings, summary = _review(monkeypatch, returncode=1, stdout=_REPORT, stderr=_UNREAD_MANIFEST)

    assert [finding.path for finding in findings] == ["uv.lock"]
    assert _NOTICE in summary


def test_the_notice_names_both_likely_causes(monkeypatch: pytest.MonkeyPatch) -> None:
    _findings, summary = _review(monkeypatch, returncode=1, stdout=_REPORT, stderr=_UNREAD_MANIFEST)

    assert "some dependencies may not have been checked" in summary
    assert "offline database" in summary
    assert "manifest" in summary and "parsed" in summary


def test_a_partly_missing_database_posts_no_advisory(monkeypatch: pytest.MonkeyPatch) -> None:
    findings, summary = _review(monkeypatch, returncode=1, stdout=_REPORT, stderr=_NO_DATABASE)

    assert findings == []
    assert _NOTICE in summary


def test_a_failed_scan_is_named_when_only_a_lockfile_changed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx = _CTX.model_copy(update={"diff": "", "changed_files": ["uv.lock"], "file_contents": {}})

    _findings, summary = _review(monkeypatch, returncode=127, ctx=ctx)

    assert _NOTICE in summary


@pytest.mark.parametrize(
    ("outcome", "expected"),
    [
        pytest.param({"returncode": 0}, [], id="clean"),
        pytest.param({"returncode": 1, "stdout": _REPORT}, ["uv.lock"], id="vulnerable"),
        pytest.param(
            {"returncode": 128, "stdout": "", "stderr": "No package sources found\n"},
            [],
            id="no-packages",
        ),
        pytest.param(
            {
                "returncode": 1,
                "stdout": _REPORT,
                "stderr": "Scanned /tmp/requirements could not load db for.txt file\n",
            },
            ["uv.lock"],
            id="file-named-like-the-error",
        ),
        pytest.param(
            {
                "returncode": 1,
                "stdout": _REPORT,
                "stderr": "Scanned /tmp/requirements Error during extraction:.txt file\n",
            },
            ["uv.lock"],
            id="file-named-like-the-extraction-error",
        ),
    ],
)
def test_a_scan_that_ran_adds_no_notice(
    monkeypatch: pytest.MonkeyPatch, outcome: dict[str, object], expected: list[str]
) -> None:
    findings, summary = _review(monkeypatch, **outcome)  # type: ignore[arg-type]

    assert [finding.path for finding in findings] == expected
    assert _NOTICE not in summary


@pytest.mark.parametrize(
    "outcome",
    [
        pytest.param({"returncode": 127, "stdout": ""}, id="failed"),
        pytest.param(
            {"returncode": 1, "stdout": _REPORT, "stderr": _UNREAD_MANIFEST}, id="partly-failed"
        ),
    ],
)
def test_a_failed_posting_scan_does_not_complete_the_head(
    monkeypatch: pytest.MonkeyPatch, outcome: dict[str, object]
) -> None:
    engine, cfg = _arrange(monkeypatch, **outcome)  # type: ignore[arg-type]
    github = FakeGitHub(_CTX)

    run_review(github=github, engine=engine, cfg=cfg, dry_run=False)

    [submission] = github.submissions
    assert submission.completed_sha is None
    assert INCOMPLETE_MARKER in submission.summary


@pytest.mark.parametrize(
    ("outcome", "noticed"),
    [
        pytest.param({"mode": ToolMode.finding}, False, id="posting-scan-ran"),
        pytest.param(
            {"mode": ToolMode.hint, "returncode": 127, "stdout": ""}, True, id="hinting-scan-failed"
        ),
    ],
)
def test_the_head_is_completed(
    monkeypatch: pytest.MonkeyPatch, outcome: dict[str, object], noticed: bool
) -> None:
    engine, cfg = _arrange(monkeypatch, **outcome)  # type: ignore[arg-type]
    github = FakeGitHub(_CTX)

    run_review(github=github, engine=engine, cfg=cfg, dry_run=False)

    [submission] = github.submissions
    assert submission.completed_sha == _CTX.head_sha
    assert (_NOTICE in submission.summary) is noticed
