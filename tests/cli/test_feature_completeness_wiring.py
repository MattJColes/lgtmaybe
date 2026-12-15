"""`feature_completeness` wiring: on by default, and only where a base checkout exists.

GitHub exposes a lazily cloned base tree (``SupportsBaseCheckout``); GitLab, Gitea
and Azure DevOps do not, so they wire no corpus and the lens never runs there. The
local CLI walks the user's own worktree. Wiring never clones: the root resolves
only when a diff adds a member.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner

import lgtmaybe.cli as cli_module
from lgtmaybe.cli import RuntimeOptions, build_review_context, main
from lgtmaybe.core.models import PRContext, ReviewCategory, ReviewConfig
from lgtmaybe.engine import SiteCorpus
from tests.fakes import FakeEngine, FakeGitHub, FakeProvider

_URL = "https://github.com/org/repo/pull/1"


class _WithBase(FakeGitHub):
    cloned = 0

    def base_checkout_root(self) -> Path | None:
        type(self).cloned += 1
        return None


def _engine_kwargs(monkeypatch: pytest.MonkeyPatch, gateway: object, **cfg: Any) -> dict[str, Any]:
    seen: dict[str, Any] = {}

    def engine(provider: object, **kwargs: Any) -> FakeEngine:
        seen.update(kwargs)
        return FakeEngine(FakeProvider())

    monkeypatch.setenv("GITHUB_TOKEN", "t")
    monkeypatch.setattr(cli_module, "build_provider", lambda *a, **k: FakeProvider())
    monkeypatch.setattr(cli_module, "LLMReviewEngine", engine)
    monkeypatch.setattr(cli_module, "gateway_builder", lambda forge: lambda *a: gateway)
    config = ReviewConfig.model_validate({"provider": "ollama", "model": "m", **cfg})
    build_review_context(config, RuntimeOptions(pr_url=_URL))
    return seen


def test_on_by_default_with_a_base_checkout_and_no_clone_yet(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _WithBase.cloned = 0
    seen = _engine_kwargs(monkeypatch, _WithBase())

    assert isinstance(seen["sibling_sites"], SiteCorpus)
    assert _WithBase.cloned == 0, "the base clone waits for a diff that adds a member"


def test_a_forge_without_a_base_checkout_wires_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = _engine_kwargs(monkeypatch, FakeGitHub())

    assert seen["sibling_sites"] is None


@pytest.mark.parametrize(
    "cfg",
    [{"feature_completeness": False}, {"categories": [ReviewCategory.security]}],
    ids=["switch-off", "not-listed"],
)
def test_off_wires_nothing(monkeypatch: pytest.MonkeyPatch, cfg: dict[str, Any]) -> None:
    seen = _engine_kwargs(monkeypatch, _WithBase(), **cfg)

    assert seen["sibling_sites"] is None


@pytest.mark.parametrize(("flag", "expected"), [([], True), (["--no-feature-completeness"], False)])
def test_the_flag_reaches_the_config_and_the_worktree_corpus(
    monkeypatch: pytest.MonkeyPatch, flag: list[str], expected: bool
) -> None:
    seen: dict[str, Any] = {}

    class _Capturing(FakeEngine):
        def review(self, ctx: PRContext, cfg: ReviewConfig) -> Any:
            seen["feature_completeness"] = cfg.feature_completeness
            return super().review(ctx, cfg)

    def engine(provider: object, **kwargs: Any) -> FakeEngine:
        seen["corpus"] = kwargs.get("sibling_sites")
        return _Capturing(FakeProvider())

    monkeypatch.setattr(cli_module, "build_provider", lambda *a, **k: FakeProvider())
    monkeypatch.setattr(cli_module, "LLMReviewEngine", engine)
    monkeypatch.setattr(
        cli_module,
        "local_pr_context",
        lambda **kwargs: PRContext(
            diff="@@ -1 +1 @@\n-a\n+b\n",
            changed_files=["src/app.py"],
            base_sha="base",
            head_sha="head",
            repo="org/repo",
            pr_number=0,
        ),
    )

    result = CliRunner().invoke(main, ["review", "--provider", "ollama", "--model", "m", *flag])

    assert result.exit_code == 0, result.output
    assert seen["feature_completeness"] is expected
    assert isinstance(seen["corpus"], SiteCorpus) is expected


def test_the_action_input_reaches_the_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INPUT_FEATURE_COMPLETENESS", "false")

    assert cli_module.action_inputs()["feature_completeness"] == "false"
