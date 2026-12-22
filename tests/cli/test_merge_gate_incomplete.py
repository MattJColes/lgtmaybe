"""An incomplete review never satisfies the severity gate.

When a review call fails or is skipped, finding nothing says nothing about the
code that call should have read. The merge-gate check run therefore concludes
``failure`` (never ``neutral``, which branch protection accepts), and a local
``--fail-on`` run exits with the gate status.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from click.testing import CliRunner

from lgtmaybe.cli import FAIL_ON_EXIT_CODE, INCOMPLETE_MARKER, main
from lgtmaybe.core.models import (
    PRContext,
    ProviderResult,
    ReviewConfig,
    ReviewFinding,
    Severity,
)
from lgtmaybe.engine import LLMReviewEngine
from lgtmaybe.review import run_review
from tests.cli.test_cli import _patch_local
from tests.conftest import make_cfg
from tests.fakes import FakeGitHub, FakeProvider

_CTX = PRContext(
    diff="diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1,1 +1,2 @@\n old\n+new = 1\n",
    changed_files=["a.py"],
    base_sha="basesha",
    head_sha="headsha",
    repo="owner/repo",
    pr_number=42,
)


class _Answers(FakeProvider):
    """Finds nothing; optionally times out on the security lens."""

    def __init__(self, *, security_fails: bool = False) -> None:
        super().__init__()
        self._security_fails = security_fails

    def complete(self, messages: Any, model: str, **opts: Any) -> ProviderResult:
        self.calls.append({"messages": messages, "model": model, "opts": opts})
        prompt = "\n".join(str(m.get("content", "")) for m in messages).lower()
        if self._security_fails and "owasp" in prompt:
            raise TimeoutError("provider request exceeded 60s")
        return ProviderResult(text=json.dumps({"findings": []}), input_tokens=1000, output_tokens=5)


def _gate(provider: FakeProvider, **cfg: Any) -> tuple[dict[str, str], str]:
    github = FakeGitHub(_CTX)
    _findings, summary = run_review(
        github=github,
        engine=LLMReviewEngine(provider),
        cfg=make_cfg(fail_on=Severity.high, **cfg),
        dry_run=False,
    )
    [check] = github.check_runs
    return check, summary


@pytest.mark.parametrize(
    ("provider", "cfg"),
    [
        (_Answers(security_fails=True), {}),
        (_Answers(), {"max_review_tokens": 1, "max_concurrency": 1}),
    ],
    ids=["failed lens", "token budget stop"],
)
def test_an_incomplete_review_fails_the_check(provider: FakeProvider, cfg: dict[str, Any]) -> None:
    check, summary = _gate(provider, **cfg)

    assert INCOMPLETE_MARKER in summary
    assert check["conclusion"] == "failure"
    assert check["title"] == "Review incomplete: 0 finding(s) at or above high so far"
    assert "did not finish" in check["summary"]


def test_a_complete_clean_review_still_passes_the_check() -> None:
    check, summary = _gate(_Answers())

    assert INCOMPLETE_MARKER not in summary
    assert check["conclusion"] == "success"
    assert check["title"] == "No findings at or above high"


def test_an_incomplete_review_counts_the_blocking_findings_it_did_get() -> None:
    finding = ReviewFinding(path="a.py", line=2, severity=Severity.high, title="t", body="b")

    class Partial:
        def review(self, ctx: PRContext, cfg: ReviewConfig) -> tuple[list[ReviewFinding], str]:
            return [finding], f"summary\n{INCOMPLETE_MARKER}"

    github = FakeGitHub(_CTX)

    run_review(github=github, engine=Partial(), cfg=make_cfg(fail_on=Severity.high), dry_run=False)

    assert github.check_runs[0]["conclusion"] == "failure"
    assert github.check_runs[0]["title"] == (
        "Review incomplete: 1 finding(s) at or above high so far"
    )


class _IncompleteEngine:
    def review(self, ctx: PRContext, cfg: ReviewConfig) -> tuple[list[ReviewFinding], str]:
        return [], f"1 of 5 review calls failed; results may be incomplete.\n{INCOMPLETE_MARKER}"


_ARGS = ("review", "--provider", "ollama", "--model", "llama3")


@pytest.mark.parametrize("extra", [(), ("--json",)], ids=["human", "json"])
def test_a_local_incomplete_review_trips_the_gate(
    monkeypatch: pytest.MonkeyPatch, extra: tuple[str, ...]
) -> None:
    _patch_local(monkeypatch, engine=_IncompleteEngine())

    result = CliRunner().invoke(main, [*_ARGS, *extra, "--fail-on", "high"])

    assert result.exit_code == FAIL_ON_EXIT_CODE, result.output
    assert "Review incomplete: 0 finding(s) at or above high so far (--fail-on)" in result.stderr


def test_a_local_incomplete_review_without_the_gate_exits_zero(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_local(monkeypatch, engine=_IncompleteEngine())

    result = CliRunner().invoke(main, [*_ARGS])

    assert result.exit_code == 0, result.output
