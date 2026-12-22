"""The `action` entrypoint: the GitHub Action container's command.

It reads inputs from ``INPUT_*`` env vars and routes by ``GITHUB_EVENT_NAME`` —
``pull_request`` / ``pull_request_target`` run a review, ``issue_comment`` routes
a slash command. The PR URL for a review is derived from the event payload.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from click.testing import CliRunner

import lgtmaybe.review as review_module
from lgtmaybe.cli import RuntimeOptions, execute_comment, main, pr_url_from_event
from lgtmaybe.core.models import Provider, ReviewConfig
from tests.fakes import FakeEngine, FakeGitHub, FakeProvider


def test_execute_comment_missing_repository_raises_clean_error():
    """An issue_comment payload missing ``repository`` surfaces a ClickException."""
    import click

    event = {
        "comment": {"body": "/review"},
        "issue": {"pull_request": {"url": "x"}, "number": 5},
        # no "repository" key
    }
    cfg = ReviewConfig(provider=Provider.ollama, model="llama3")
    with pytest.raises(click.ClickException, match="missing required field"):
        execute_comment(event, cfg, RuntimeOptions())


class TestPrUrlFromEvent:
    def test_builds_url_from_repository_and_number(self):
        event = {
            "repository": {"full_name": "org/my-repo"},
            "pull_request": {"number": 42},
        }
        assert pr_url_from_event(event) == "https://github.com/org/my-repo/pull/42"

    def test_missing_field_raises_clean_click_exception(self):
        """A malformed event payload surfaces a clear ClickException, not KeyError."""
        import click

        with pytest.raises(click.ClickException, match="missing required field"):
            pr_url_from_event({"pull_request": {"number": 7}})  # no "repository"


def _write_event(tmp_path: Path, payload: dict) -> Path:
    path = tmp_path / "event.json"
    path.write_text(json.dumps(payload))
    return path


class TestActionRouting:
    def test_pull_request_event_runs_a_review(self, tmp_path, monkeypatch):
        github = FakeGitHub()
        engine = FakeEngine(FakeProvider())

        import lgtmaybe.cli as cli_module

        monkeypatch.setattr(
            cli_module,
            "build_review_context",
            lambda cfg, runtime: (github, engine, FakeProvider()),
        )

        event = _write_event(
            tmp_path,
            {"repository": {"full_name": "org/repo"}, "pull_request": {"number": 3}},
        )
        monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request_target")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
        monkeypatch.setenv("INPUT_PROVIDER", "ollama")
        monkeypatch.setenv("INPUT_MODEL", "llama3")

        result = CliRunner().invoke(main, ["action"])

        assert result.exit_code == 0, result.output
        assert len(github.posted) == 1

    def _run_diagram_gate(self, tmp_path, monkeypatch, *, action: str, auto: str) -> list[bool]:
        """Run the action for a PR event and record whether run_diagram fired."""
        import lgtmaybe.cli as cli_module

        github = FakeGitHub()
        engine = FakeEngine(FakeProvider())
        monkeypatch.setattr(
            cli_module,
            "build_review_context",
            lambda cfg, runtime: (github, engine, FakeProvider()),
        )

        called: list[bool] = []
        monkeypatch.setattr(
            review_module,
            "run_diagram",
            lambda github, provider, cfg, ctx=None, completed_sha=None: called.append(True),
        )

        event = _write_event(
            tmp_path,
            {
                "action": action,
                "repository": {"full_name": "org/repo"},
                "pull_request": {"number": 3},
            },
        )
        monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request_target")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
        monkeypatch.setenv("INPUT_PROVIDER", "ollama")
        monkeypatch.setenv("INPUT_MODEL", "llama3")
        monkeypatch.setenv("INPUT_AUTO_DIAGRAM", auto)

        result = CliRunner().invoke(main, ["action"])
        assert result.exit_code == 0, result.output
        # The review still runs regardless of the diagram.
        assert len(github.posted) == 1
        return called

    def test_auto_diagram_posts_on_opened_pr(self, tmp_path, monkeypatch):
        called = self._run_diagram_gate(tmp_path, monkeypatch, action="opened", auto="true")
        assert called == [True]

    def test_auto_diagram_posts_on_synchronize(self, tmp_path, monkeypatch):
        called = self._run_diagram_gate(tmp_path, monkeypatch, action="synchronize", auto="true")
        assert called == [True]

    def test_auto_diagram_posts_on_gitea_synchronized(self, tmp_path, monkeypatch):
        """Gitea Actions reports a push to the PR as ``synchronized``; the
        overview must refresh on it exactly as on GitHub's ``synchronize``."""
        called = self._run_diagram_gate(tmp_path, monkeypatch, action="synchronized", auto="true")
        assert called == [True]

    def test_auto_diagram_off_holds_on_gitea_synchronized(self, tmp_path, monkeypatch):
        called = self._run_diagram_gate(tmp_path, monkeypatch, action="synchronized", auto="false")
        assert called == []

    def _run_edited(self, tmp_path, monkeypatch, *, changes: dict) -> tuple:
        """Run the action for an ``edited`` event; return (result, github, diagrams, cfgs)."""
        import lgtmaybe.cli as cli_module

        github = FakeGitHub()
        engine = FakeEngine(FakeProvider())
        cfgs: list = []

        def build(cfg, runtime):
            cfgs.append(cfg)
            return github, engine, FakeProvider()

        monkeypatch.setattr(cli_module, "build_review_context", build)
        diagrams: list[bool] = []
        monkeypatch.setattr(
            review_module,
            "run_diagram",
            lambda github, provider, cfg, ctx=None, completed_sha=None: diagrams.append(True),
        )
        event = _write_event(
            tmp_path,
            {
                "action": "edited",
                "changes": changes,
                "repository": {"full_name": "org/repo"},
                "pull_request": {"number": 3},
            },
        )
        monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request_target")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
        monkeypatch.setenv("INPUT_PROVIDER", "ollama")
        monkeypatch.setenv("INPUT_MODEL", "llama3")
        result = CliRunner().invoke(main, ["action"])
        return result, github, diagrams, cfgs

    def test_a_retargeted_pr_gets_a_full_review_and_a_fresh_overview(self, tmp_path, monkeypatch):
        """When the PR below a stacked PR merges, GitHub retargets the one above:
        an ``edited`` event with ``changes.base``. Its diff changed but its head
        did not, so it is reviewed in full (an incremental run would see the same
        head and do nothing)."""
        result, github, diagrams, cfgs = self._run_edited(
            tmp_path, monkeypatch, changes={"base": {"ref": {"from": "feature-a"}}}
        )

        assert result.exit_code == 0, result.output
        assert len(github.posted) == 1
        assert diagrams == [True]
        assert cfgs[0].incremental is False

    def test_a_retarget_is_reviewed_in_full_even_with_incremental_on(self, tmp_path, monkeypatch):
        """`incremental: true` keeps a same-head run a no-op, and a retarget is a
        same-head run with a new diff: it must still be reviewed in full."""
        monkeypatch.setenv("INPUT_INCREMENTAL", "true")
        result, github, _diagrams, cfgs = self._run_edited(
            tmp_path, monkeypatch, changes={"base": {"ref": {"from": "feature-a"}}}
        )

        assert result.exit_code == 0, result.output
        assert cfgs[0].incremental is False
        assert len(github.posted) == 1

    @pytest.mark.parametrize("changes", [{"title": {"from": "old"}}, {"body": {"from": "x"}}, {}])
    def test_an_edit_that_leaves_the_base_alone_reviews_nothing(
        self, tmp_path, monkeypatch, changes
    ):
        """A title or description edit changes no code: no review, no model call."""
        result, github, diagrams, cfgs = self._run_edited(tmp_path, monkeypatch, changes=changes)

        assert result.exit_code == 0, result.output
        assert github.posted == []
        assert diagrams == []
        assert cfgs == []
        assert "base branch did not change" in result.output

    @pytest.mark.parametrize(
        ("action", "expected"),
        [("synchronize", True), ("synchronized", True), ("opened", False)],
    )
    def test_auto_incremental_resolves_from_the_event_action(
        self, tmp_path, monkeypatch, action, expected
    ):
        """incremental=None (auto) turns on for a push on either forge's
        spelling, and stays off for an open."""
        import lgtmaybe.cli as cli_module

        github = FakeGitHub()
        seen: list[bool | None] = []

        def _build(cfg, runtime):
            seen.append(cfg.incremental)
            return github, FakeEngine(FakeProvider()), FakeProvider()

        monkeypatch.setattr(cli_module, "build_review_context", _build)
        monkeypatch.setattr(
            review_module,
            "run_diagram",
            lambda github, provider, cfg, ctx=None, completed_sha=None: None,
        )
        event = _write_event(
            tmp_path,
            {
                "action": action,
                "repository": {"full_name": "org/repo"},
                "pull_request": {"number": 3},
            },
        )
        monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request_target")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
        monkeypatch.setenv("INPUT_PROVIDER", "ollama")
        monkeypatch.setenv("INPUT_MODEL", "llama3")

        result = CliRunner().invoke(main, ["action"])

        assert result.exit_code == 0, result.output
        assert seen == [expected]

    def test_auto_diagram_on_by_default(self, tmp_path, monkeypatch):
        called = self._run_diagram_gate(tmp_path, monkeypatch, action="opened", auto="")
        assert called == [True]

    def test_auto_diagram_can_be_disabled(self, tmp_path, monkeypatch):
        called = self._run_diagram_gate(tmp_path, monkeypatch, action="opened", auto="false")
        assert called == []

    def test_nothing_auto_posts_when_the_overview_is_off(self, tmp_path, monkeypatch):
        """auto_diagram off is the one switch: with no overview there is no
        automatic description either, since it rides that comment."""
        import lgtmaybe.cli as cli_module

        github = FakeGitHub()
        provider = FakeProvider()
        monkeypatch.setattr(
            cli_module,
            "build_review_context",
            lambda cfg, runtime: (github, FakeEngine(provider), provider),
        )

        event = _write_event(
            tmp_path,
            {
                "action": "opened",
                "repository": {"full_name": "org/repo"},
                "pull_request": {"number": 3},
            },
        )
        monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request_target")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
        monkeypatch.setenv("INPUT_PROVIDER", "ollama")
        monkeypatch.setenv("INPUT_MODEL", "llama3")
        monkeypatch.setenv("INPUT_AUTO_DIAGRAM", "false")

        result = CliRunner().invoke(main, ["action"])

        assert result.exit_code == 0, result.output
        assert len(github.posted) == 1
        assert github.diagrams == []
        assert github.described == []

    def test_the_overview_shares_one_gateway_and_context_fetch(self, tmp_path, monkeypatch):
        """The action builds the adapters once and fetches the (expensive,
        O(files)) PR context once — the review and the whole change overview
        reuse them."""
        import lgtmaybe.cli as cli_module

        class _CountingGitHub(FakeGitHub):
            def __init__(self) -> None:
                super().__init__()
                self.context_fetches = 0

            def get_pr_context(self):
                self.context_fetches += 1
                return super().get_pr_context()

        github = _CountingGitHub()
        provider = FakeProvider()
        builds: list[int] = []

        def fake_build(cfg, runtime):
            builds.append(1)
            return github, FakeEngine(provider), provider

        monkeypatch.setattr(cli_module, "build_review_context", fake_build)

        event = _write_event(
            tmp_path,
            {
                "action": "opened",
                "repository": {"full_name": "org/repo"},
                "pull_request": {"number": 3},
            },
        )
        monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request_target")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
        monkeypatch.setenv("INPUT_PROVIDER", "ollama")
        monkeypatch.setenv("INPUT_MODEL", "llama3")
        monkeypatch.setenv("INPUT_AUTO_DIAGRAM", "true")

        result = CliRunner().invoke(main, ["action"])

        assert result.exit_code == 0, result.output
        assert builds == [1]
        assert github.context_fetches == 1
        assert len(github.posted) == 1
        # One comment carries every section — the standalone description
        # comment belongs to /describe alone now.
        assert github.described == []
        assert len(github.diagrams) == 1
        assert "### **High Impact Areas**" in github.diagrams[0]

    def test_the_overview_posts_after_the_review(self, tmp_path, monkeypatch):
        """The comments lgtmaybe posts itself go out after the review, never before.

        Posting a comment fires an ``issue_comment`` workflow run. A consumer whose
        concurrency group isn't discriminated by the event name puts that run in the
        same group as the review, so ``cancel-in-progress`` kills the review that
        posted the comment. Posting last makes such a cancellation harmless instead
        of fatal — the review is already on the PR.
        """
        import lgtmaybe.cli as cli_module

        class _OrderedGitHub(FakeGitHub):
            def __init__(self) -> None:
                super().__init__()
                self.writes: list[str] = []

            def post_review(self, submission):
                self.writes.append("review")
                super().post_review(submission)

            def post_describe_comment(self, body: str) -> None:
                self.writes.append("describe")
                super().post_describe_comment(body)

            def post_diagram_comment(self, body: str, *, completed_sha: str | None = None) -> None:
                self.writes.append("diagram")
                super().post_diagram_comment(body, completed_sha=completed_sha)

        github = _OrderedGitHub()
        provider = FakeProvider()
        monkeypatch.setattr(
            cli_module,
            "build_review_context",
            lambda cfg, runtime: (github, FakeEngine(provider), provider),
        )

        event = _write_event(
            tmp_path,
            {
                "action": "opened",
                "repository": {"full_name": "org/repo"},
                "pull_request": {"number": 3},
            },
        )
        monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request_target")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
        monkeypatch.setenv("INPUT_PROVIDER", "ollama")
        monkeypatch.setenv("INPUT_MODEL", "llama3")
        monkeypatch.setenv("INPUT_AUTO_DIAGRAM", "true")

        result = CliRunner().invoke(main, ["action"])

        assert result.exit_code == 0, result.output
        assert github.writes == ["review", "diagram"]
        marker = f"<!-- lgtmaybe-diagrammed:{github.get_pr_context().head_sha} -->"
        assert marker in github.diagrams[0]

    def test_issue_comment_event_routes_slash_command(self, tmp_path, monkeypatch):
        github = FakeGitHub()
        provider = FakeProvider()

        import lgtmaybe.cli as cli_module

        monkeypatch.setattr(
            cli_module,
            "build_review_context",
            lambda cfg, runtime: (github, FakeEngine(provider), provider),
        )

        event = _write_event(
            tmp_path,
            {
                "comment": {"body": "/review", "user": {"login": "maintainer"}},
                "issue": {"number": 9, "pull_request": {"url": "x"}},
                "repository": {"full_name": "org/repo"},
            },
        )
        monkeypatch.setenv("GITHUB_EVENT_NAME", "issue_comment")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
        monkeypatch.setenv("INPUT_PROVIDER", "ollama")
        monkeypatch.setenv("INPUT_MODEL", "llama3")

        result = CliRunner().invoke(main, ["action"])

        assert result.exit_code == 0, result.output
        assert len(github.posted) == 1

    def test_review_comment_event_is_a_noop_before_configuration(self, tmp_path, monkeypatch):
        import lgtmaybe.cli.commands as commands_module

        event = _write_event(tmp_path, {"action": "created"})
        monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request_review_comment")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
        monkeypatch.setattr(
            commands_module,
            "action_inputs",
            lambda: pytest.fail("stale review-comment events must not read Action inputs"),
        )

        result = CliRunner().invoke(main, ["action"])

        assert result.exit_code == 0, result.output

    def test_inputs_read_from_env_reach_config(self, tmp_path, monkeypatch):
        """INPUT_PROVIDER / INPUT_MODEL select the provider+model for the run."""
        captured: dict[str, object] = {}

        import lgtmaybe.cli as cli_module

        def fake_build(cfg, runtime):
            captured["provider"] = cfg.provider.value
            captured["model"] = cfg.model
            captured["fallback_model"] = runtime.fallback_model
            return FakeGitHub(), FakeEngine(FakeProvider()), FakeProvider()

        monkeypatch.setattr(cli_module, "build_review_context", fake_build)

        event = _write_event(
            tmp_path,
            {"repository": {"full_name": "org/repo"}, "pull_request": {"number": 1}},
        )
        monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
        monkeypatch.setenv("INPUT_PROVIDER", "anthropic")
        monkeypatch.setenv("INPUT_MODEL", "claude-3-5-sonnet")
        monkeypatch.setenv("INPUT_FALLBACK_MODEL", "claude-3-haiku")

        result = CliRunner().invoke(main, ["action"])

        assert result.exit_code == 0, result.output
        assert captured == {
            "provider": "anthropic",
            "model": "claude-3-5-sonnet",
            "fallback_model": "claude-3-haiku",
        }

    def test_timeout_and_temperature_inputs_reach_config(self, tmp_path, monkeypatch):
        """INPUT_TIMEOUT / INPUT_TEMPERATURE tune the run from the Action."""
        captured: dict[str, object] = {}

        import lgtmaybe.cli as cli_module

        def fake_build(cfg, runtime):
            captured["timeout"] = cfg.request.timeout
            captured["temperature"] = cfg.request.temperature
            return FakeGitHub(), FakeEngine(FakeProvider()), FakeProvider()

        monkeypatch.setattr(cli_module, "build_review_context", fake_build)

        event = _write_event(
            tmp_path,
            {"repository": {"full_name": "org/repo"}, "pull_request": {"number": 1}},
        )
        monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
        monkeypatch.setenv("INPUT_PROVIDER", "ollama")
        monkeypatch.setenv("INPUT_MODEL", "llama3")
        monkeypatch.setenv("INPUT_TIMEOUT", "900")
        monkeypatch.setenv("INPUT_TEMPERATURE", "0.2")

        result = CliRunner().invoke(main, ["action"])

        assert result.exit_code == 0, result.output
        assert captured == {"timeout": 900, "temperature": 0.2}

    def test_max_tokens_input_reaches_config(self, tmp_path, monkeypatch):
        """INPUT_MAX_TOKENS caps generation from the Action.

        The cap exists for prepaid routes that reserve prompt + max_tokens against
        the balance before generating, and the Action is where those reviews
        actually run — a knob wired only into the local CLI would leave the case
        it was built for uncapped. Arrives as the env var's string, so this also
        pins the coercion to int.
        """
        captured: dict[str, object] = {}

        import lgtmaybe.cli as cli_module

        def fake_build(cfg, runtime):
            captured["max_tokens"] = cfg.request.max_tokens
            return FakeGitHub(), FakeEngine(FakeProvider()), FakeProvider()

        monkeypatch.setattr(cli_module, "build_review_context", fake_build)

        event = _write_event(
            tmp_path,
            {"repository": {"full_name": "org/repo"}, "pull_request": {"number": 1}},
        )
        monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
        monkeypatch.setenv("INPUT_PROVIDER", "openrouter")
        monkeypatch.setenv("INPUT_MODEL", "vendor/m")
        monkeypatch.setenv("INPUT_MAX_TOKENS", "8192")

        result = CliRunner().invoke(main, ["action"])

        assert result.exit_code == 0, result.output
        assert captured == {"max_tokens": 8192}

    def test_reasoning_effort_input_reaches_config(self, tmp_path, monkeypatch):
        """INPUT_REASONING_EFFORT bounds thinking from the Action.

        The Action is where the problem was measured — this repo's own dogfood
        review truncated 5 of 9 lens calls on reasoning alone — so a knob wired
        only into the local CLI would miss the case it exists for.
        """
        captured: dict[str, object] = {}

        import lgtmaybe.cli as cli_module

        def fake_build(cfg, runtime):
            captured["reasoning_effort"] = cfg.request.reasoning_effort
            return FakeGitHub(), FakeEngine(FakeProvider()), FakeProvider()

        monkeypatch.setattr(cli_module, "build_review_context", fake_build)

        event = _write_event(
            tmp_path,
            {"repository": {"full_name": "org/repo"}, "pull_request": {"number": 1}},
        )
        monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
        monkeypatch.setenv("INPUT_PROVIDER", "openrouter")
        monkeypatch.setenv("INPUT_MODEL", "vendor/m")
        monkeypatch.setenv("INPUT_REASONING_EFFORT", "low")

        result = CliRunner().invoke(main, ["action"])

        assert result.exit_code == 0, result.output
        assert captured == {"reasoning_effort": "low"}

    def test_reasoning_effort_input_absent_stays_unset(self, tmp_path, monkeypatch):
        """Action inputs default to "" — which must stay None, not become a
        literal empty effort the provider would reject.

        Run from an empty directory: the config probe reads ``.lgtmaybe.yml``
        relative to the cwd, and lgtmaybe's own now sets ``reasoning_effort``, so
        a suite run from the repo root would test that file instead of input
        coercion.
        """
        monkeypatch.chdir(tmp_path)
        captured: dict[str, object] = {}

        import lgtmaybe.cli as cli_module

        def fake_build(cfg, runtime):
            captured["reasoning_effort"] = cfg.request.reasoning_effort
            return FakeGitHub(), FakeEngine(FakeProvider()), FakeProvider()

        monkeypatch.setattr(cli_module, "build_review_context", fake_build)

        event = _write_event(
            tmp_path,
            {"repository": {"full_name": "org/repo"}, "pull_request": {"number": 1}},
        )
        monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
        monkeypatch.setenv("INPUT_PROVIDER", "openrouter")
        monkeypatch.setenv("INPUT_MODEL", "vendor/m")
        monkeypatch.setenv("INPUT_REASONING_EFFORT", "")

        result = CliRunner().invoke(main, ["action"])

        assert result.exit_code == 0, result.output
        assert captured == {"reasoning_effort": None}

    def test_max_tokens_input_absent_leaves_generation_uncapped(self, tmp_path, monkeypatch):
        """An empty/unset input must stay None, not become a cap — the Action's
        inputs default to "" and a coerced 0 would reject every request.

        Run from an empty directory: the config probe reads ``.lgtmaybe.yml``
        relative to the cwd, and lgtmaybe's own sets ``max_tokens``, so a suite
        run from the repo root would test that file instead of input coercion.
        """
        monkeypatch.chdir(tmp_path)
        captured: dict[str, object] = {}

        import lgtmaybe.cli as cli_module

        def fake_build(cfg, runtime):
            captured["max_tokens"] = cfg.request.max_tokens
            return FakeGitHub(), FakeEngine(FakeProvider()), FakeProvider()

        monkeypatch.setattr(cli_module, "build_review_context", fake_build)

        event = _write_event(
            tmp_path,
            {"repository": {"full_name": "org/repo"}, "pull_request": {"number": 1}},
        )
        monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
        monkeypatch.setenv("INPUT_PROVIDER", "openrouter")
        monkeypatch.setenv("INPUT_MODEL", "vendor/m")
        monkeypatch.setenv("INPUT_MAX_TOKENS", "")

        result = CliRunner().invoke(main, ["action"])

        assert result.exit_code == 0, result.output
        assert captured == {"max_tokens": None}

    def test_reflect_model_input_reaches_config(self, tmp_path, monkeypatch):
        """INPUT_REFLECT_MODEL selects the reflection-pass model from the Action."""
        captured: dict[str, object] = {}

        import lgtmaybe.cli as cli_module

        def fake_build(cfg, runtime):
            captured["reflect_model"] = cfg.reflect_model
            return FakeGitHub(), FakeEngine(FakeProvider()), FakeProvider()

        monkeypatch.setattr(cli_module, "build_review_context", fake_build)

        event = _write_event(
            tmp_path,
            {"repository": {"full_name": "org/repo"}, "pull_request": {"number": 1}},
        )
        monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
        monkeypatch.setenv("INPUT_PROVIDER", "ollama")
        monkeypatch.setenv("INPUT_MODEL", "llama3")
        monkeypatch.setenv("INPUT_REFLECT_MODEL", "bigger-judge")

        result = CliRunner().invoke(main, ["action"])

        assert result.exit_code == 0, result.output
        assert captured == {"reflect_model": "bigger-judge"}

    def test_high_impact_model_input_reaches_config(self, tmp_path, monkeypatch):
        """INPUT_HIGH_IMPACT_MODEL selects the High Impact Areas model from the Action."""
        captured: dict[str, object] = {}

        import lgtmaybe.cli as cli_module

        def fake_build(cfg, runtime):
            captured["high_impact_model"] = cfg.high_impact_model
            return FakeGitHub(), FakeEngine(FakeProvider()), FakeProvider()

        monkeypatch.setattr(cli_module, "build_review_context", fake_build)

        event = _write_event(
            tmp_path,
            {"repository": {"full_name": "org/repo"}, "pull_request": {"number": 1}},
        )
        monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
        monkeypatch.setenv("INPUT_PROVIDER", "ollama")
        monkeypatch.setenv("INPUT_MODEL", "llama3")
        monkeypatch.setenv("INPUT_HIGH_IMPACT_MODEL", "bigger-reasoner")

        result = CliRunner().invoke(main, ["action"])

        assert result.exit_code == 0, result.output
        assert captured == {"high_impact_model": "bigger-reasoner"}

    def test_fail_on_input_reaches_config(self, tmp_path, monkeypatch):
        """INPUT_FAIL_ON sets the merge-gate threshold from the Action."""
        captured: dict[str, object] = {}

        import lgtmaybe.cli as cli_module

        def fake_build(cfg, runtime):
            captured["fail_on"] = cfg.fail_on
            return FakeGitHub(), FakeEngine(FakeProvider()), FakeProvider()

        monkeypatch.setattr(cli_module, "build_review_context", fake_build)

        event = _write_event(
            tmp_path,
            {"repository": {"full_name": "org/repo"}, "pull_request": {"number": 1}},
        )
        monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
        monkeypatch.setenv("INPUT_PROVIDER", "ollama")
        monkeypatch.setenv("INPUT_MODEL", "llama3")
        monkeypatch.setenv("INPUT_FAIL_ON", "high")

        result = CliRunner().invoke(main, ["action"])

        assert result.exit_code == 0, result.output
        assert captured == {"fail_on": "high"}

    def test_num_ctx_and_max_input_tokens_inputs_reach_config(self, tmp_path, monkeypatch):
        """INPUT_NUM_CTX / INPUT_MAX_INPUT_TOKENS / INPUT_MAX_FILES tune a big-diff
        run from the Action (max_files: issue #870, set by hand on Gitea)."""
        captured: dict[str, object] = {}

        import lgtmaybe.cli as cli_module

        def fake_build(cfg, runtime):
            captured["num_ctx"] = cfg.request.num_ctx
            captured["max_input_tokens"] = cfg.batching.max_input_tokens
            captured["max_files"] = cfg.batching.max_files
            return FakeGitHub(), FakeEngine(FakeProvider()), FakeProvider()

        monkeypatch.setattr(cli_module, "build_review_context", fake_build)

        event = _write_event(
            tmp_path,
            {"repository": {"full_name": "org/repo"}, "pull_request": {"number": 1}},
        )
        monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
        monkeypatch.setenv("INPUT_PROVIDER", "ollama")
        monkeypatch.setenv("INPUT_MODEL", "llama3")
        monkeypatch.setenv("INPUT_NUM_CTX", "32768")
        monkeypatch.setenv("INPUT_MAX_INPUT_TOKENS", "250000")
        monkeypatch.setenv("INPUT_MAX_FILES", "200")

        result = CliRunner().invoke(main, ["action"])

        assert result.exit_code == 0, result.output
        assert captured == {"num_ctx": 32768, "max_input_tokens": 250000, "max_files": 200}

    def test_config_path_input_selects_the_repo_config(self, tmp_path, monkeypatch):
        """INPUT_CONFIG_PATH points the run at a custom repo config file."""
        cfg_file = tmp_path / "custom.yml"
        cfg_file.write_text("min_severity: high\n")
        captured: dict[str, object] = {}

        import lgtmaybe.cli as cli_module

        def fake_build(cfg, runtime):
            captured["min_severity"] = cfg.min_severity.value
            return FakeGitHub(), FakeEngine(FakeProvider()), FakeProvider()

        monkeypatch.setattr(cli_module, "build_review_context", fake_build)

        event = _write_event(
            tmp_path,
            {"repository": {"full_name": "org/repo"}, "pull_request": {"number": 1}},
        )
        monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
        monkeypatch.setenv("INPUT_PROVIDER", "ollama")
        monkeypatch.setenv("INPUT_MODEL", "llama3")
        monkeypatch.setenv("INPUT_CONFIG_PATH", str(cfg_file))

        result = CliRunner().invoke(main, ["action"])

        assert result.exit_code == 0, result.output
        assert captured == {"min_severity": "high"}

    def test_config_path_input_missing_file_errors(self, tmp_path, monkeypatch):
        """An action-configured config path that doesn't exist fails loudly —
        a typo'd config_path must not silently run with defaults."""
        event = _write_event(
            tmp_path,
            {"repository": {"full_name": "org/repo"}, "pull_request": {"number": 1}},
        )
        monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
        monkeypatch.setenv("INPUT_PROVIDER", "ollama")
        monkeypatch.setenv("INPUT_MODEL", "llama3")
        monkeypatch.setenv("INPUT_CONFIG_PATH", str(tmp_path / "mytea.yml"))

        result = CliRunner().invoke(main, ["action"])

        assert result.exit_code != 0
        assert "not found" in result.output

    def test_config_path_input_defaults_when_empty(self, monkeypatch):
        """An unset or empty INPUT_CONFIG_PATH normalises to None like every
        other input; the action falls back to .lgtmaybe.yml."""
        from lgtmaybe.cli import action_inputs

        monkeypatch.delenv("INPUT_CONFIG_PATH", raising=False)
        assert action_inputs()["config_path"] is None

        monkeypatch.setenv("INPUT_CONFIG_PATH", "")
        assert action_inputs()["config_path"] is None

    @pytest.mark.parametrize("name", ["min_severity", "include_paths"])
    def test_config_file_only_input_fails_loudly(self, tmp_path, monkeypatch, name):
        """Issue #870: a hand-written Gitea workflow set an INPUT_* var lgtmaybe
        does not read, and the review ran with the default. A config-file-only
        option set as an INPUT_* var must fail before any model call, naming
        where the option does live."""
        import lgtmaybe.cli as cli_module

        def fake_build(cfg, runtime):
            raise AssertionError("review must not start")

        monkeypatch.setattr(cli_module, "build_review_context", fake_build)
        event = _write_event(
            tmp_path,
            {"repository": {"full_name": "org/repo"}, "pull_request": {"number": 1}},
        )
        monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
        monkeypatch.setenv("INPUT_PROVIDER", "ollama")
        monkeypatch.setenv("INPUT_MODEL", "llama3")
        monkeypatch.setenv(f"INPUT_{name.upper()}", "200")

        result = CliRunner().invoke(main, ["action"])

        assert result.exit_code != 0
        assert f"INPUT_{name.upper()}" in result.output
        assert ".lgtmaybe.yml" in result.output

    def test_empty_config_file_only_input_is_unset_not_misplaced(self, monkeypatch):
        """An empty INPUT_* is how an unset optional input arrives, so it must
        not trip the misplaced-input guard."""
        from lgtmaybe.cli import action_inputs

        monkeypatch.setenv("INPUT_MIN_SEVERITY", "")
        assert "min_severity" not in action_inputs()

    def test_several_misplaced_inputs_are_named_in_one_plural_message(self, monkeypatch):
        """Two misplaced INPUT_* vars read as a plural, not 'X, Y is not an action input'."""
        import click

        from lgtmaybe.cli import action_inputs

        monkeypatch.setenv("INPUT_MIN_SEVERITY", "high")
        monkeypatch.setenv("INPUT_INCLUDE_PATHS", "src/**")
        with pytest.raises(click.ClickException) as exc:
            action_inputs()
        assert "INPUT_INCLUDE_PATHS, INPUT_MIN_SEVERITY are not action inputs" in str(exc.value)

    def test_action_inputs_are_derived_from_review_config(self):
        """`action_inputs()` reads a written-out name list, not ReviewConfig's fields.

        Deriving the names from ``ReviewConfig.flat_fields()`` would silently
        accept INPUT_* vars `action.yml` never declares — so a config field with
        no matching action input must stay unreadable from the environment.
        """
        from lgtmaybe.cli import _ACTION_CONFIG_EXCLUSIONS, _RUNTIME_INPUTS, action_inputs
        from lgtmaybe.core.models import ReviewConfig

        assert set(action_inputs()) == (
            set(ReviewConfig.flat_fields()) - _ACTION_CONFIG_EXCLUSIONS | _RUNTIME_INPUTS
        )

    def test_structured_output_input_is_read(self, monkeypatch):
        """INPUT_STRUCTURED_OUTPUT is the action's escape hatch for a gateway that
        rejects response_format (issue #104); empty/unset normalises to None."""
        from lgtmaybe.cli import action_inputs

        monkeypatch.delenv("INPUT_STRUCTURED_OUTPUT", raising=False)
        assert action_inputs()["structured_output"] is None

        monkeypatch.setenv("INPUT_STRUCTURED_OUTPUT", "false")
        assert action_inputs()["structured_output"] == "false"

    def test_static_analysis_and_profile_inputs_accept_pydantic_style_bools(
        self, tmp_path, monkeypatch
    ):
        """static_analysis and profile share one bool parser that accepts the
        same spellings pydantic does for the other bool inputs (incl. "on")."""
        captured: dict[str, object] = {}

        import lgtmaybe.cli as cli_module

        def fake_build(cfg, runtime):
            captured["static_analysis"] = cfg.static_analysis.enabled
            captured["profile"] = runtime.profile
            return FakeGitHub(), FakeEngine(FakeProvider()), FakeProvider()

        monkeypatch.setattr(cli_module, "build_review_context", fake_build)

        event = _write_event(
            tmp_path,
            {"repository": {"full_name": "org/repo"}, "pull_request": {"number": 1}},
        )
        monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
        monkeypatch.setenv("INPUT_PROVIDER", "ollama")
        monkeypatch.setenv("INPUT_MODEL", "llama3")
        monkeypatch.setenv("INPUT_STATIC_ANALYSIS", "on")
        monkeypatch.setenv("INPUT_PROFILE", "On")

        result = CliRunner().invoke(main, ["action"])

        assert result.exit_code == 0, result.output
        assert captured == {"static_analysis": True, "profile": True}

    @pytest.mark.parametrize(("value", "expected"), [(None, True), ("false", False), ("on", True)])
    def test_risk_input_reaches_the_nested_config(self, tmp_path, monkeypatch, value, expected):
        """INPUT_RISK flips risk.enabled; an empty input keeps the default (on)."""
        captured: dict[str, object] = {}

        import lgtmaybe.cli as cli_module

        def fake_build(cfg, runtime):
            captured["risk"] = cfg.risk.enabled
            return FakeGitHub(), FakeEngine(FakeProvider()), FakeProvider()

        monkeypatch.setattr(cli_module, "build_review_context", fake_build)
        event = _write_event(
            tmp_path,
            {"repository": {"full_name": "org/repo"}, "pull_request": {"number": 1}},
        )
        monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
        monkeypatch.setenv("INPUT_PROVIDER", "ollama")
        monkeypatch.setenv("INPUT_MODEL", "llama3")
        if value is None:
            monkeypatch.delenv("INPUT_RISK", raising=False)
        else:
            monkeypatch.setenv("INPUT_RISK", value)

        result = CliRunner().invoke(main, ["action"])

        assert result.exit_code == 0, result.output
        assert captured == {"risk": expected}

    def test_parse_bool_helper_matches_pydantic_spellings(self):
        from lgtmaybe.cli.commands import _parse_bool

        assert _parse_bool(None) is None
        for truthy in ("true", "True", "1", "yes", "y", "on", "t"):
            assert _parse_bool(truthy) is True, truthy
        for falsy in ("false", "0", "no", "off", "nonsense"):
            assert _parse_bool(falsy) is False, falsy

    def test_azure_api_base_input_reaches_runtime(self, tmp_path, monkeypatch):
        """INPUT_API_BASE carries the azure resource endpoint into the run."""
        captured: dict[str, object] = {}

        import lgtmaybe.cli as cli_module

        def fake_build(cfg, runtime):
            captured["api_base"] = runtime.api_base
            captured["api_key"] = runtime.api_key
            return FakeGitHub(), FakeEngine(FakeProvider()), FakeProvider()

        monkeypatch.setattr(cli_module, "build_review_context", fake_build)

        event = _write_event(
            tmp_path,
            {"repository": {"full_name": "org/repo"}, "pull_request": {"number": 1}},
        )
        monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
        monkeypatch.setenv("INPUT_PROVIDER", "azure")
        monkeypatch.setenv("INPUT_MODEL", "gpt-4o")
        monkeypatch.setenv("INPUT_API_KEY", "azure-secret")
        monkeypatch.setenv("INPUT_API_BASE", "https://my-resource.openai.azure.com")

        result = CliRunner().invoke(main, ["action"])

        assert result.exit_code == 0, result.output
        assert captured == {
            "api_base": "https://my-resource.openai.azure.com",
            "api_key": "azure-secret",
        }


_FOREIGN_OVERVIEW = "## Walkthrough\n\n```mermaid\nflowchart LR\n  a --> b\n```\n"


class TestExistingOverview:
    """The automatic overview stands back when the PR already diagrams the change.

    The author's description or another tool's walkthrough already carrying a
    diagram makes ours a duplicate. The review still runs and says why the
    overview is missing; ``/diagram`` still posts one on request.
    """

    def _run_opened(self, tmp_path, monkeypatch, github: FakeGitHub) -> None:
        import lgtmaybe.cli as cli_module

        provider = FakeProvider()
        monkeypatch.setattr(
            cli_module,
            "build_review_context",
            lambda cfg, runtime: (github, FakeEngine(provider), provider),
        )
        event = _write_event(
            tmp_path,
            {
                "action": "opened",
                "repository": {"full_name": "org/repo"},
                "pull_request": {"number": 3},
            },
        )
        monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request_target")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
        monkeypatch.setenv("INPUT_PROVIDER", "ollama")
        monkeypatch.setenv("INPUT_MODEL", "llama3")

        result = CliRunner().invoke(main, ["action"])
        assert result.exit_code == 0, result.output
        assert len(github.posted) == 1

    def test_a_diagram_in_the_pr_description_skips_the_overview(self, tmp_path, monkeypatch):
        from tests.fakes.github import _DEFAULT_CTX

        github = FakeGitHub(_DEFAULT_CTX.model_copy(update={"description": _FOREIGN_OVERVIEW}))

        self._run_opened(tmp_path, monkeypatch, github)

        assert github.diagrams == []
        summary = github.posted[0][1]
        assert "the PR description" in summary
        assert "/diagram" in summary

    def test_another_tools_diagram_comment_skips_the_overview(self, tmp_path, monkeypatch):
        github = FakeGitHub()
        github.conversation = [("coderabbitai[bot]", _FOREIGN_OVERVIEW)]

        self._run_opened(tmp_path, monkeypatch, github)

        assert github.diagrams == []
        assert "`coderabbitai[bot]`" in github.posted[0][1]

    def test_our_own_earlier_overview_keeps_refreshing(self, tmp_path, monkeypatch):
        github = FakeGitHub()
        ours = f"{_FOREIGN_OVERVIEW}\n<!-- lgtmaybe-diagram:ollama/llama3 -->"
        github.conversation = [
            ("coderabbitai[bot]", _FOREIGN_OVERVIEW),
            ("github-actions[bot]", ours),
        ]

        self._run_opened(tmp_path, monkeypatch, github)

        assert len(github.diagrams) == 1

    def test_a_pr_without_a_diagram_still_gets_the_overview(self, tmp_path, monkeypatch):
        github = FakeGitHub()
        github.conversation = [("alice", "Looks good, one question below.")]

        self._run_opened(tmp_path, monkeypatch, github)

        assert len(github.diagrams) == 1
        assert "/diagram" not in github.posted[0][1]

    def test_a_failed_comment_scan_still_posts_the_overview(self, tmp_path, monkeypatch):
        """The scan only ever removes a duplicate — it never costs the overview."""

        class _BrokenListing(FakeGitHub):
            def list_conversation_comments(self) -> list[tuple[str, str]]:
                raise RuntimeError("comments API down")

        github = _BrokenListing()

        self._run_opened(tmp_path, monkeypatch, github)

        assert len(github.diagrams) == 1

    def test_a_failed_context_prefetch_still_runs_the_check(self, tmp_path, monkeypatch):
        """run_review refetches the context itself, and the check runs on that one."""

        class _FlakyPrefetch(FakeGitHub):
            def __init__(self) -> None:
                super().__init__()
                self.fetches = 0

            def get_pr_context(self):
                self.fetches += 1
                if self.fetches == 1:
                    raise RuntimeError("transient API error")
                return super().get_pr_context()

        github = _FlakyPrefetch()
        github.conversation = [("coderabbitai[bot]", _FOREIGN_OVERVIEW)]

        self._run_opened(tmp_path, monkeypatch, github)

        assert github.fetches == 2
        assert github.diagrams == []
        assert "/diagram" in github.posted[0][1]

    def test_a_gateway_without_comment_listing_still_checks_the_description(
        self, tmp_path, monkeypatch
    ):
        from tests.fakes.github import _DEFAULT_CTX

        class _NoListing(FakeGitHub):
            list_conversation_comments = None

        github = _NoListing(_DEFAULT_CTX.model_copy(update={"description": _FOREIGN_OVERVIEW}))

        self._run_opened(tmp_path, monkeypatch, github)

        assert github.diagrams == []

    def test_the_slash_command_still_posts_over_an_existing_overview(self):
        from lgtmaybe.cli.slash import dispatch, parse_command

        github = FakeGitHub()
        github.conversation = [("coderabbitai[bot]", _FOREIGN_OVERVIEW)]
        provider = FakeProvider()

        dispatch(
            parse_command("/diagram"),
            github=github,
            engine=FakeEngine(provider),
            provider=provider,
            cfg=ReviewConfig(provider=Provider.ollama, model="llama3"),
        )

        assert len(github.diagrams) == 1


class TestFederation:
    """A runner's OIDC ID token is federated before any provider is built."""

    def _invoke(self, tmp_path, monkeypatch, federate):
        import lgtmaybe.cli as cli_module
        from lgtmaybe.providers import federation

        seen: dict[str, str | None] = {}

        def build(cfg, runtime):
            seen["AWS_ROLE_ARN"] = os.environ.get("AWS_ROLE_ARN")
            return FakeGitHub(), FakeEngine(FakeProvider()), FakeProvider()

        monkeypatch.setattr(cli_module, "build_review_context", build)
        monkeypatch.setattr(federation, "federate_ci_credentials", federate)
        # setenv first so teardown removes whatever the run exports.
        monkeypatch.setenv("AWS_ROLE_ARN", "")
        monkeypatch.delenv("AWS_ROLE_ARN")
        event = _write_event(
            tmp_path, {"repository": {"full_name": "org/repo"}, "pull_request": {"number": 3}}
        )
        monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request_target")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
        monkeypatch.setenv("INPUT_PROVIDER", "ollama")
        monkeypatch.setenv("INPUT_MODEL", "llama3")
        return CliRunner().invoke(main, ["action"]), seen

    def test_federated_variables_are_set_before_the_provider_is_built(self, tmp_path, monkeypatch):
        calls: list[object] = []

        def federate(env, **_kwargs):
            calls.append(env)
            return {"AWS_ROLE_ARN": "arn:aws:iam::1:role/r"}

        result, seen = self._invoke(tmp_path, monkeypatch, federate)

        assert result.exit_code == 0, result.output
        assert calls == [os.environ]
        assert seen["AWS_ROLE_ARN"] == "arn:aws:iam::1:role/r"

    def test_a_federation_failure_fails_the_run_before_any_build(self, tmp_path, monkeypatch):
        from lgtmaybe.providers.federation import FederationError

        def federate(env, **_kwargs):
            raise FederationError("add `enable-openid-connect: true` to the job")

        result, seen = self._invoke(tmp_path, monkeypatch, federate)

        assert result.exit_code != 0
        assert "enable-openid-connect: true" in result.output
        assert seen == {}
