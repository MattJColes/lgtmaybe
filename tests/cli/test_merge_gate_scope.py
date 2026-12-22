"""The merge gate judges the whole pull request, never only the new commits.

The check run is published on the PR head, so a branch protection rule reads it
as the verdict on everything the PR would merge. With ``fail_on`` set the review
behind it is therefore never narrowed to the commits since the last completed
review, however incremental review was turned on. Follow-up validation of
earlier findings still works from those new commits.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from lgtmaybe.cli import INCOMPLETE_MARKER, resolve_auto_incremental, resolve_ci_incremental
from lgtmaybe.core.diff import diff_fingerprint
from lgtmaybe.core.models import (
    ActiveFinding,
    PRContext,
    ProviderResult,
    ReviewConfig,
    ReviewFinding,
    Severity,
)
from lgtmaybe.review import run_review
from tests.cli.test_incremental_review import (
    CTX,
    FULL_DIFF,
    INC_DIFF,
    FingerprintFakeGitHub,
    IncrementalFakeGitHub,
)
from tests.conftest import make_cfg
from tests.fakes import FakeProvider

# `src/other.py` carries the blocking line. It is part of the pull request but not
# of the newest commits (INC_DIFF touches only `src/app.py`).
_BLOCKING = ReviewFinding(
    path="src/other.py", line=2, side="RIGHT", severity=Severity.high, title="t", body="b"
)


class _FindsTheBlockingLine:
    """Reports the high finding only when the line that causes it is under review."""

    def __init__(self, finding: ReviewFinding = _BLOCKING) -> None:
        self._finding = finding
        self.reviewed: list[str] = []

    def review(self, ctx: PRContext, cfg: ReviewConfig) -> tuple[list[ReviewFinding], str]:
        self.reviewed.append(ctx.diff)
        return ([self._finding] if "+other" in ctx.diff else []), "summary"


_TURNED_ON: dict[str, Callable[[ReviewConfig], ReviewConfig]] = {
    "set explicitly": lambda cfg: cfg.model_copy(update={"incremental": True}),
    "auto on a synchronize push": lambda cfg: resolve_auto_incremental(
        cfg, event_action="synchronize"
    ),
    "auto in GitLab CI": resolve_ci_incremental,
}


@pytest.mark.parametrize("turned_on", _TURNED_ON)
def test_a_follow_up_push_cannot_clear_an_earlier_blocking_finding(turned_on: str) -> None:
    github = IncrementalFakeGitHub(CTX, last_sha="head1111", compare_result=INC_DIFF)
    engine = _FindsTheBlockingLine()
    cfg = _TURNED_ON[turned_on](make_cfg(fail_on=Severity.high))

    _findings, summary = run_review(github=github, engine=engine, cfg=cfg, dry_run=False)

    assert engine.reviewed == [FULL_DIFF]
    assert [(r["head_sha"], r["conclusion"]) for r in github.check_runs] == [
        (CTX.head_sha, "failure")
    ]
    assert "Incremental review" not in summary


def test_a_deleted_line_finding_counts_towards_the_gate() -> None:
    """A whole-PR review anchors LEFT lines on the PR base, so none is dropped."""
    github = IncrementalFakeGitHub(CTX, last_sha="head1111", compare_result=INC_DIFF)
    engine = _FindsTheBlockingLine(_BLOCKING.model_copy(update={"side": "LEFT"}))

    run_review(
        github=github,
        engine=engine,
        cfg=make_cfg(fail_on=Severity.high, incremental=True),
        dry_run=False,
    )

    assert github.check_runs[0]["conclusion"] == "failure"


@pytest.mark.parametrize("last_sha", [CTX.head_sha, "head1111"], ids=["same head", "rebase"])
def test_a_head_with_nothing_new_still_gets_a_verdict(last_sha: str) -> None:
    """A required check must be decided from a review, not skipped with it."""
    github = FingerprintFakeGitHub(
        CTX,
        last_sha=last_sha,
        reviewed_sha=last_sha,
        reviewed_diff=diff_fingerprint(FULL_DIFF),
        compare_result=None,
    )
    engine = _FindsTheBlockingLine()

    run_review(
        github=github,
        engine=engine,
        cfg=make_cfg(fail_on=Severity.high, incremental=True),
        dry_run=False,
    )

    assert engine.reviewed == [FULL_DIFF]
    assert [r["conclusion"] for r in github.check_runs] == ["failure"]


def test_an_incomplete_repeat_on_the_same_head_does_not_clear_the_check() -> None:
    """The repeat publishes a second check on the head, which must not pass."""

    class Incomplete:
        def review(self, ctx: PRContext, cfg: ReviewConfig) -> tuple[list[ReviewFinding], str]:
            return [], f"summary\n{INCOMPLETE_MARKER}"

    github = IncrementalFakeGitHub(CTX, last_sha=CTX.head_sha, compare_result=None)

    run_review(
        github=github,
        engine=Incomplete(),
        cfg=make_cfg(fail_on=Severity.high, incremental=True),
        dry_run=False,
    )

    assert [r["conclusion"] for r in github.check_runs] == ["failure"]


def test_earlier_findings_are_still_validated_against_the_new_commits() -> None:
    """Judging the whole PR must not stop fixed conversations being resolved."""
    active = ActiveFinding(
        thread_id="T1",
        comment_id=1,
        path="src/app.py",
        body="unchecked write",
        fingerprint="abc123abc123",
        outdated=True,
    )

    class ThreadGitHub(IncrementalFakeGitHub):
        def list_active_findings(self) -> list[ActiveFinding]:
            return [active]

    class Validator(FakeProvider):
        def complete(self, messages: Any, model: str, **opts: Any) -> ProviderResult:
            self.calls.append({"messages": messages, "model": model, "opts": opts})
            return ProviderResult(
                text='{"verdicts":[{"thread_id":"T1","status":"fixed","reason":"checked"}]}',
                input_tokens=1,
                output_tokens=1,
            )

    github = ThreadGitHub(CTX, last_sha="head1111", compare_result=INC_DIFF)
    provider = Validator()
    engine = _FindsTheBlockingLine()

    run_review(
        github=github,
        engine=engine,
        cfg=make_cfg(fail_on=Severity.high, incremental=True),
        dry_run=False,
        provider=provider,
    )

    assert engine.reviewed == [FULL_DIFF]
    prompt = "\n".join(str(m["content"]) for m in provider.calls[0]["messages"])
    assert "+newer" in prompt
    assert "+other" not in prompt
    [submission] = github.submissions
    assert submission.validated_fixed_threads == frozenset({"T1"})
    assert github.scopes == [{"src/app.py"}]
