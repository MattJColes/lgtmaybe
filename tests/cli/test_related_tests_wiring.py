"""`related_tests` wiring: the corpus reaches the engine only where a base checkout exists.

GitHub exposes a lazily cloned base tree (``SupportsBaseCheckout``); GitLab, Gitea
and Azure DevOps do not, so they must wire no corpus and the review skips the
feature with zero prompt bytes. The local CLI searches the user's own worktree.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner

import lgtmaybe.cli as cli_module
from lgtmaybe.cli import RuntimeOptions, build_review_context, main
from lgtmaybe.core.models import ReviewConfig
from lgtmaybe.engine import ReferenceCorpus
from tests.fakes import FakeEngine, FakeGitHub, FakeProvider

_URL = "https://github.com/org/repo/pull/1"


class _WithBase(FakeGitHub):
    def base_checkout_root(self) -> Path | None:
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


def test_a_forge_with_a_base_checkout_wires_the_corpus(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = _engine_kwargs(monkeypatch, _WithBase())

    assert isinstance(seen["related_tests"], ReferenceCorpus)


def test_a_forge_without_a_base_checkout_wires_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = _engine_kwargs(monkeypatch, FakeGitHub(), related_tests=True)

    assert seen["related_tests"] is None


def test_off_wires_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = _engine_kwargs(monkeypatch, _WithBase(), related_tests=False)

    assert seen["related_tests"] is None


@pytest.mark.parametrize(
    ("flags", "enabled"), [([], True), (["--related-tests"], True), (["--no-related-tests"], False)]
)
def test_the_flag_reaches_the_config_and_the_worktree_corpus(
    monkeypatch: pytest.MonkeyPatch,
    flags: list[str],
    enabled: bool,
) -> None:
    from lgtmaybe.core.models import PRContext

    seen: dict[str, Any] = {}

    class _Capturing(FakeEngine):
        def review(self, ctx: PRContext, cfg: ReviewConfig) -> Any:
            seen["related_tests"] = cfg.related_tests
            return super().review(ctx, cfg)

    def engine(provider: object, **kwargs: Any) -> FakeEngine:
        seen["corpus"] = kwargs.get("related_tests")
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

    result = CliRunner().invoke(main, ["review", "--provider", "ollama", "--model", "m", *flags])

    assert result.exit_code == 0, result.output
    assert seen["related_tests"] is enabled
    assert isinstance(seen["corpus"], ReferenceCorpus) is enabled
