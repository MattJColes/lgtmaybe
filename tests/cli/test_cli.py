"""Tests for the CLI entry point and run_review logic."""

from __future__ import annotations

import json

import pytest
from click.testing import CliRunner

import lgtmaybe.review as review_module
from lgtmaybe.cli import RuntimeOptions, build_review_context, main
from lgtmaybe.core.models import PRContext, ReviewConfig, ReviewFinding
from lgtmaybe.engine import INCOMPLETE_MARKER
from lgtmaybe.engine.notices import DEPENDENCY_SCAN_FAILED
from lgtmaybe.review import run_review
from tests.fakes import FakeEngine, FakeGitHub, FakeProvider


class _BoomEngine:
    """A ReviewEngine that always fails — used to exercise error surfacing."""

    def review(self, ctx: PRContext, cfg: ReviewConfig) -> tuple[list[ReviewFinding], str]:
        raise RuntimeError("provider exploded")


class _IncompleteEngine(FakeEngine):
    def review(self, ctx: PRContext, cfg: ReviewConfig) -> tuple[list[ReviewFinding], str]:
        findings, _summary = super().review(ctx, cfg)
        return findings, f"results may be incomplete\n{INCOMPLETE_MARKER}"


def _default_cfg(**overrides: object) -> ReviewConfig:
    base = {"provider": "ollama", "model": "llama3"}
    base.update(overrides)
    return ReviewConfig.model_validate(base)


_LOCAL_CTX = PRContext(
    diff="@@ -1 +1 @@\n-a\n+b\n",
    changed_files=["src/app.py"],
    base_sha="base",
    head_sha="head",
    repo="org/repo",
    pr_number=0,
)


def _patch_local(monkeypatch, engine=None):
    """Wire the local review command onto fakes: fake provider/engine + git context."""
    import lgtmaybe.cli as cli_module

    engine = engine if engine is not None else FakeEngine(FakeProvider())
    monkeypatch.setattr(cli_module, "build_provider", lambda *a, **k: FakeProvider())
    monkeypatch.setattr(cli_module, "LLMReviewEngine", lambda provider, **kwargs: engine)
    monkeypatch.setattr(cli_module, "local_pr_context", lambda **kwargs: _LOCAL_CTX)


class TestRunReview:
    def test_dry_run_does_not_post(self):
        """dry_run=True must not call post_review on the github gateway."""
        github = FakeGitHub()
        engine = FakeEngine(FakeProvider())
        cfg = _default_cfg()

        findings, summary = run_review(github=github, engine=engine, cfg=cfg, dry_run=True)

        assert github.posted == []

    def test_dry_run_returns_findings(self):
        """dry_run=True still returns findings and summary from the engine."""
        github = FakeGitHub()
        engine = FakeEngine(FakeProvider())
        cfg = _default_cfg()

        findings, summary = run_review(github=github, engine=engine, cfg=cfg, dry_run=True)

        assert len(findings) >= 1
        assert summary != ""

    def test_non_dry_run_posts(self):
        """Without dry_run, post_review is called exactly once."""
        github = FakeGitHub()
        engine = FakeEngine(FakeProvider())
        cfg = _default_cfg()

        run_review(github=github, engine=engine, cfg=cfg, dry_run=False)

        assert len(github.posted) == 1

    def test_non_dry_run_passes_fetched_diff_to_post_review(self):
        """post_review must receive the already-fetched diff so it doesn't
        re-fetch the entire PR context just to rebuild the commentable-line index."""
        github = FakeGitHub()
        engine = FakeEngine(FakeProvider())
        cfg = _default_cfg()

        run_review(github=github, engine=engine, cfg=cfg, dry_run=False)

        assert github.posted_diffs == [github.get_pr_context().diff]

    def test_non_dry_run_posts_correct_findings(self):
        """Posted findings match what the engine returned."""
        github = FakeGitHub()
        provider = FakeProvider()
        engine = FakeEngine(provider)
        cfg = _default_cfg()

        findings, summary = run_review(github=github, engine=engine, cfg=cfg, dry_run=False)

        posted_findings, posted_summary = github.posted[0]
        assert posted_findings == findings
        assert posted_summary == summary


class TestReviewCommandLocal:
    def test_prints_findings_in_human_form(self, monkeypatch):
        """`review` runs the local pipeline and prints findings to stdout."""
        _patch_local(monkeypatch)

        result = CliRunner().invoke(main, ["review", "--provider", "ollama", "--model", "llama3"])

        assert result.exit_code == 0, result.output
        assert "canned finding" in result.output

    def test_json_flag_outputs_parseable_array(self, monkeypatch):
        """`review --json` emits a JSON array of findings."""
        _patch_local(monkeypatch)

        result = CliRunner().invoke(
            main, ["review", "--provider", "ollama", "--model", "llama3", "--json"]
        )

        assert result.exit_code == 0, result.output
        json_line = next(line for line in result.output.splitlines() if line.startswith("[{"))
        parsed = json.loads(json_line)
        assert isinstance(parsed, list)
        assert parsed[0]["severity"] == "low"

    def test_json_flag_reports_incomplete_review_on_stderr(self, monkeypatch):
        _patch_local(monkeypatch, _IncompleteEngine(FakeProvider()))

        result = CliRunner().invoke(
            main, ["review", "--provider", "ollama", "--model", "llama3", "--json"]
        )

        assert result.exit_code == 0, result.output
        json.loads(result.stdout)
        assert "results may be incomplete" in result.stderr

    @pytest.mark.parametrize("fmt", ["json", "sarif"])
    def test_a_failed_dependency_scan_is_reported_on_stderr(self, monkeypatch, fmt):
        class _ScanFailedEngine(FakeEngine):
            def review(self, ctx: PRContext, cfg: ReviewConfig) -> tuple[list[ReviewFinding], str]:
                findings, summary = super().review(ctx, cfg)
                return findings, f"{summary}\n{DEPENDENCY_SCAN_FAILED}, so check it"

        _patch_local(monkeypatch, _ScanFailedEngine(FakeProvider()))

        result = CliRunner().invoke(
            main, ["review", "--provider", "ollama", "--model", "llama3", "--format", fmt]
        )

        assert result.exit_code == 0, result.output
        json.loads(result.stdout)
        assert "dependency scan failed" in result.stderr

    def test_format_agent_outputs_correction_instructions(self, monkeypatch):
        """`review --format agent` emits directive instructions for an AI to apply."""
        _patch_local(monkeypatch)

        result = CliRunner().invoke(
            main,
            ["review", "--provider", "ollama", "--model", "llama3", "--format", "agent"],
        )

        assert result.exit_code == 0, result.output
        assert "canned finding" in result.output
        assert "apply" in result.output.lower()

    def test_format_sarif_outputs_only_a_sarif_log_on_stdout(self, monkeypatch):
        """`review --format sarif` prints a SARIF 2.1.0 log and nothing else."""
        _patch_local(monkeypatch)

        result = CliRunner().invoke(
            main,
            ["review", "--provider", "ollama", "--model", "llama3", "--format", "sarif"],
        )

        assert result.exit_code == 0, result.output
        log = json.loads(result.stdout)
        assert log["version"] == "2.1.0"
        assert "canned finding" in log["runs"][0]["results"][0]["message"]["text"]

    def test_format_sarif_reports_incomplete_review_on_stderr(self, monkeypatch):
        _patch_local(monkeypatch, _IncompleteEngine(FakeProvider()))

        result = CliRunner().invoke(
            main,
            ["review", "--provider", "ollama", "--model", "llama3", "--format", "sarif"],
        )

        assert result.exit_code == 0, result.output
        log = json.loads(result.stdout)
        assert log["runs"][0]["invocations"][0]["executionSuccessful"] is False
        assert "results may be incomplete" in result.stderr

    def test_does_not_require_github_token(self, monkeypatch):
        """The local review must work with no GITHUB_TOKEN in the environment."""
        monkeypatch.delenv("GITHUB_TOKEN", raising=False)
        _patch_local(monkeypatch)

        result = CliRunner().invoke(main, ["review", "--provider", "ollama", "--model", "llama3"])

        assert result.exit_code == 0, result.output

    def test_working_and_uncommitted_flags_conflict(self, monkeypatch):
        """--working (worktree vs base) and --uncommitted (edits vs HEAD) are
        mutually exclusive — fail fast with a usage error, before any provider work."""
        _patch_local(monkeypatch)

        result = CliRunner().invoke(
            main,
            ["review", "--provider", "ollama", "--model", "llama3", "--working", "--uncommitted"],
        )

        # Exit 2: a usage error, not a runtime failure — the shared
        # command-level check must keep raising UsageError, not ClickException.
        assert result.exit_code == 2, result.output
        assert "mutually exclusive" in result.output

    def test_timeout_zero_fails_fast_with_the_accepted_range(self):
        """`--timeout 0` must die at config load with a clear message, not as
        four retries of a call that can never succeed."""
        result = CliRunner().invoke(
            main,
            ["review", "--provider", "ollama", "--model", "llama3", "--timeout", "0"],
        )

        assert result.exit_code != 0, result.output
        assert "timeout must be a positive number of seconds" in result.output

    def test_uncommitted_flag_is_threaded_through(self, monkeypatch):
        """`review --uncommitted` reaches local_pr_context as uncommitted=True."""
        import lgtmaybe.cli as cli_module

        seen: dict[str, object] = {}

        def _capture(**kwargs):
            seen.update(kwargs)
            return _LOCAL_CTX

        _patch_local(monkeypatch)
        monkeypatch.setattr(cli_module, "local_pr_context", _capture)

        result = CliRunner().invoke(
            main, ["review", "--provider", "ollama", "--model", "llama3", "--uncommitted"]
        )

        assert result.exit_code == 0, result.output
        assert seen.get("uncommitted") is True
        assert seen.get("working") is False

    def test_max_file_diff_lines_flag_reaches_the_config(self, monkeypatch):
        """`--max-file-diff-lines` overrides the per-file size cap, like --max-files."""
        seen: dict[str, object] = {}

        class _CapturingEngine(FakeEngine):
            def review(self, ctx, cfg):
                seen["max_file_diff_lines"] = cfg.batching.max_file_diff_lines
                return super().review(ctx, cfg)

        _patch_local(monkeypatch, engine=_CapturingEngine(FakeProvider()))

        result = CliRunner().invoke(
            main,
            [
                "review",
                "--provider",
                "ollama",
                "--model",
                "llama3",
                "--max-file-diff-lines",
                "500",
            ],
        )

        assert result.exit_code == 0, result.output
        assert seen == {"max_file_diff_lines": 500}

    @pytest.mark.parametrize(("flag", "expected"), [([], True), (["--keep-broad-findings"], False)])
    def test_broad_findings_flag_reaches_the_config(self, monkeypatch, flag, expected):
        """Broad findings are dropped by default; `--keep-broad-findings` keeps them."""
        seen: dict[str, object] = {}

        class _CapturingEngine(FakeEngine):
            def review(self, ctx, cfg):
                seen["drop_broad_findings"] = cfg.drop_broad_findings
                return super().review(ctx, cfg)

        _patch_local(monkeypatch, engine=_CapturingEngine(FakeProvider()))

        result = CliRunner().invoke(
            main, ["review", "--provider", "ollama", "--model", "llama3", *flag]
        )

        assert result.exit_code == 0, result.output
        assert seen == {"drop_broad_findings": expected}

    def test_review_forwards_named_options_without_a_manual_signature(self, monkeypatch):
        seen: dict[str, object] = {}

        class _CapturingEngine(FakeEngine):
            def review(self, ctx, cfg):
                seen.update(max_files=cfg.batching.max_files, recursive=cfg.batching.recursive)
                return super().review(ctx, cfg)

        _patch_local(monkeypatch, engine=_CapturingEngine(FakeProvider()))
        result = CliRunner().invoke(
            main,
            [
                "review",
                "--provider",
                "ollama",
                "--model",
                "llama3",
                "--max-files",
                "7",
                "--no-recursive",
            ],
        )

        assert result.exit_code == 0, result.output
        assert seen == {"max_files": 7, "recursive": False}


class TestReviewFailOnLocal:
    """`review --fail-on` turns the local review into a gate (e.g. a pre-commit hook).

    The FakeProvider's canned finding is `low`, so `--fail-on low` trips the gate
    and `--fail-on medium` does not.
    """

    _ARGS = ("review", "--provider", "ollama", "--model", "llama3")

    def test_exits_with_the_gate_code_when_a_finding_meets_the_threshold(self, monkeypatch):
        from lgtmaybe.cli import FAIL_ON_EXIT_CODE

        _patch_local(monkeypatch)

        result = CliRunner().invoke(main, [*self._ARGS, "--fail-on", "low"])

        assert result.exit_code == FAIL_ON_EXIT_CODE, result.output
        # The findings still print: the gate explains itself, it doesn't hide them.
        assert "canned finding" in result.stdout
        assert "1 finding(s) at or above low" in result.stderr

    def test_gate_code_is_distinct_from_errors_and_usage_errors(self):
        from lgtmaybe.cli import FAIL_ON_EXIT_CODE

        # 1 = ClickException (a failed review), 2 = click UsageError.
        assert FAIL_ON_EXIT_CODE not in (0, 1, 2)

    def test_exits_zero_when_nothing_meets_the_threshold(self, monkeypatch):
        _patch_local(monkeypatch)

        result = CliRunner().invoke(main, [*self._ARGS, "--fail-on", "medium"])

        assert result.exit_code == 0, result.output
        assert "canned finding" in result.stdout

    def test_json_stdout_stays_parseable_when_the_gate_trips(self, monkeypatch):
        from lgtmaybe.cli import FAIL_ON_EXIT_CODE

        _patch_local(monkeypatch)

        result = CliRunner().invoke(main, [*self._ARGS, "--json", "--fail-on", "low"])

        assert result.exit_code == FAIL_ON_EXIT_CODE, result.output
        assert json.loads(result.stdout)[0]["title"] == "canned finding"

    def test_config_file_fail_on_does_not_gate_the_local_review(self, monkeypatch, tmp_path):
        """A repo's `fail_on` is the Action's merge gate; only the explicit flag
        gates a local run, so configuring CI never changes a plain local review."""
        _patch_local(monkeypatch)
        cfg_file = tmp_path / "lgtmaybe.yml"
        cfg_file.write_text("provider: ollama\nmodel: llama3\nfail_on: low\n")

        result = CliRunner().invoke(main, [*self._ARGS, "--config", str(cfg_file)])

        assert result.exit_code == 0, result.output

    def test_a_review_error_still_exits_one(self, monkeypatch):
        _patch_local(monkeypatch, engine=_BoomEngine())

        result = CliRunner().invoke(main, [*self._ARGS, "--fail-on", "low"])

        assert result.exit_code == 1, result.output
        assert "provider exploded" in result.output


def test_the_incomplete_notice_on_stderr_carries_no_control_characters(monkeypatch):
    """With --format json the summary goes to stderr, which is still a terminal."""
    import lgtmaybe.cli as cli_module
    from lgtmaybe.engine import INCOMPLETE_MARKER

    summary = f"lens failed: \x1b]0;owned\x07boom {INCOMPLETE_MARKER}"
    monkeypatch.setattr(cli_module, "run_local_review", lambda *a, **k: ([], summary))

    result = CliRunner().invoke(
        main,
        ["review", "--format", "json", "--provider", "ollama", "--model", "llama3"],
        color=True,
    )

    assert result.exit_code == 0, result.output
    assert "lens failed: ]0;ownedboom" in result.stderr
    assert not {"\x1b", "\x07"} & set(result.stderr)


class TestDiagramCommand:
    def _patch_diagram_provider(self, monkeypatch):
        import lgtmaybe.cli as cli_module
        from lgtmaybe.core.models import ProviderResult

        payload = json.dumps(
            {
                "title": "Change map",
                "nodes": [
                    {
                        "id": "client",
                        "label": "Client",
                        "technology": "",
                        "description": "",
                        "change": "unchanged",
                    },
                    {
                        "id": "app",
                        "label": "App",
                        "technology": "",
                        "description": "",
                        "change": "changed",
                    },
                ],
                "edges": [{"source": "client", "target": "app", "label": "calls"}],
                "notes": "",
            }
        )
        from lgtmaybe.core.schemas import DescribeResult, DiagramResult, HighImpactResult

        provider = FakeProvider(
            results_by_schema={
                DiagramResult: ProviderResult(text=payload, input_tokens=1, output_tokens=1),
                DescribeResult: ProviderResult(
                    text=json.dumps({"title": "Cache user lookups", "change_type": "feature"}),
                    input_tokens=1,
                    output_tokens=1,
                ),
                HighImpactResult: ProviderResult(
                    text=json.dumps(
                        {
                            "areas": [
                                {
                                    "area": "availability",
                                    "title": "Cache on the read path",
                                    "files": [],
                                    "why": "",
                                    "check": "",
                                }
                            ],
                            "notes": "",
                        }
                    ),
                    input_tokens=1,
                    output_tokens=1,
                ),
            }
        )
        monkeypatch.setattr(cli_module, "build_provider", lambda *a, **k: provider)
        monkeypatch.setattr(cli_module, "local_pr_context", lambda **kwargs: _LOCAL_CTX)

    def test_diagram_output_carries_no_control_characters(self, monkeypatch):
        """Model prose reaches the terminal, so it must not be able to drive it."""
        import lgtmaybe.cli as cli_module
        from lgtmaybe.core.models import ProviderResult
        from lgtmaybe.core.schemas import DescribeResult

        self._patch_diagram_provider(monkeypatch)

        provider = cli_module.build_provider()
        hostile = json.dumps({"title": "Cache\x1b]0;owned\x07\x9b2J lookups"})
        provider._results_by_schema[DescribeResult] = ProviderResult(
            text=hostile, input_tokens=1, output_tokens=1
        )

        # color=True keeps click from removing escape sequences itself, which it
        # does only when the output is not a terminal.
        result = CliRunner().invoke(
            main, ["diagram", "--provider", "ollama", "--model", "llama3"], color=True
        )

        assert result.exit_code == 0, result.output
        assert "## Cache]0;owned2J lookups" in result.output
        assert not {"\x1b", "\x07", "\x9b"} & set(result.output)

    def test_diagram_prints_the_overview(self, monkeypatch):
        """The local command prints the same body the comment carries:
        description, high impact areas, then the diagrams."""
        self._patch_diagram_provider(monkeypatch)

        result = CliRunner().invoke(main, ["diagram", "--provider", "ollama", "--model", "llama3"])

        assert result.exit_code == 0, result.output
        assert "## Cache user lookups" in result.output
        assert "### **High Impact Areas**" in result.output
        assert "Cache on the read path" in result.output
        assert "```mermaid" in result.output
        assert "flowchart LR" in result.output
        assert "[Client] --calls--> [App (changed)]" in result.output

    def test_diagram_prints_the_risk_section(self, monkeypatch, tmp_path):
        """The local overview carries the same Risk of Change section the PR
        comment does, above High Impact Areas."""
        self._patch_diagram_provider(monkeypatch)
        monkeypatch.chdir(tmp_path)

        result = CliRunner().invoke(main, ["diagram", "--provider", "ollama", "--model", "llama3"])

        assert result.exit_code == 0, result.output
        assert "### **Risk of Change: " in result.output
        assert result.output.index("Risk of Change") < result.output.index("High Impact Areas")

    def test_diagram_output_flattens_the_collapsible_wrapper(self, monkeypatch):
        """A terminal cannot collapse a <details> block, so the local view shows
        each text rendering as a plain labelled section rather than raw HTML —
        while the Mermaid source stays intact to paste into GitHub."""
        self._patch_diagram_provider(monkeypatch)

        result = CliRunner().invoke(main, ["diagram", "--provider", "ollama", "--model", "llama3"])

        assert result.exit_code == 0, result.output
        assert "<details>" not in result.output
        assert "</details>" not in result.output
        assert "<summary>" not in result.output
        assert "Text version:" in result.output
        assert "[Client] --calls--> [App (changed)]" in result.output
        assert "```mermaid" in result.output

    def test_working_and_uncommitted_flags_conflict(self, monkeypatch):
        self._patch_diagram_provider(monkeypatch)

        result = CliRunner().invoke(
            main,
            ["diagram", "--provider", "ollama", "--model", "llama3", "--working", "--uncommitted"],
        )

        # Exit 2: a usage error, not a runtime failure — the shared
        # command-level check must keep raising UsageError, not ClickException.
        assert result.exit_code == 2, result.output
        assert "mutually exclusive" in result.output


class TestModuleEntrypoint:
    def test_python_m_lgtmaybe_runs_the_cli_group(self):
        """`python -m lgtmaybe` (Docker ENTRYPOINT) must invoke the real CLI."""
        import lgtmaybe.__main__ as entry

        assert entry.main is main

    def test_help_lists_review_and_comment_commands(self):
        result = CliRunner().invoke(main, ["--help"])
        assert result.exit_code == 0
        assert "review" in result.output
        assert "comment" in result.output


class TestGitHubReviewErrorSurfacing:
    """The GitHub path (execute_review, used by the action) posts a failure notice."""

    def test_prefetch_enables_dependency_manifests(self, monkeypatch):
        import lgtmaybe.cli as cli_module

        class ManifestAwareGitHub(FakeGitHub):
            def __init__(self):
                super().__init__()
                self.scan_manifests = False

            def set_scan_manifests(self, enabled):
                self.scan_manifests = enabled

            def get_pr_context(self):
                assert self.scan_manifests
                return super().get_pr_context()

        github = ManifestAwareGitHub()
        provider = FakeProvider()
        monkeypatch.setattr(
            cli_module,
            "build_review_context",
            lambda cfg, runtime: (github, FakeEngine(provider), provider),
        )

        cli_module.execute_review(
            _default_cfg(static_analysis={"enabled": True}),
            RuntimeOptions(pr_url="x"),
            diagram=True,
        )

    def test_engine_failure_posts_comment_and_raises(self, monkeypatch):
        import click

        import lgtmaybe.cli as cli_module

        github = FakeGitHub()
        monkeypatch.setattr(
            cli_module,
            "build_review_context",
            lambda cfg, runtime: (github, _BoomEngine(), FakeProvider()),
        )

        with pytest.raises(click.ClickException):
            cli_module.execute_review(_default_cfg(), RuntimeOptions(pr_url="x"))

        assert len(github.posted) == 1
        posted_findings, posted_summary = github.posted[0]
        assert posted_findings == []
        assert "fail" in posted_summary.lower()

    def test_required_diagram_does_not_post_when_the_review_fails(self, monkeypatch):
        """A diagram completion marker can only follow a successful review."""
        import click

        import lgtmaybe.cli as cli_module

        github = FakeGitHub()
        monkeypatch.setattr(
            cli_module,
            "build_review_context",
            lambda cfg, runtime: (github, _BoomEngine(), FakeProvider()),
        )

        with pytest.raises(click.ClickException):
            cli_module.execute_review(_default_cfg(), RuntimeOptions(pr_url="x"), diagram=True)

        assert github.diagrams == []
        assert "fail" in github.posted[0][1].lower()

    def test_required_diagram_failure_clears_the_pending_watermark(self, monkeypatch):
        import click

        import lgtmaybe.cli as cli_module
        from tests.cli.test_incremental_review import CTX, IncrementalFakeGitHub, RecordingEngine

        github = IncrementalFakeGitHub(CTX)
        monkeypatch.setattr(
            cli_module,
            "build_review_context",
            lambda cfg, runtime: (github, RecordingEngine(), FakeProvider()),
        )
        monkeypatch.setattr(
            review_module,
            "run_diagram",
            lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("diagram failed")),
        )

        with pytest.raises(click.ClickException):
            cli_module.execute_review(_default_cfg(), RuntimeOptions(pr_url="x"), diagram=True)

        assert github.marked_reviewed == ["head2222", None]
        assert len(github.posted) == 2
        assert "fail" in github.posted[-1][1].lower()

    def test_post_review_failure_clears_the_reviewed_watermark(self, monkeypatch):
        """A failed post must not leave the reviewed watermark stamped — the
        failure notice would carry it and the next incremental run would skip
        commits whose findings were never posted."""
        import click

        import lgtmaybe.cli as cli_module
        from tests.cli.test_incremental_review import (
            CTX,
            IncrementalFakeGitHub,
            RecordingEngine,
        )

        class _FailingPostGitHub(IncrementalFakeGitHub):
            def post_review(self, submission):
                # The real review post carries the diff; the failure notice
                # (posted by _post_failure) does not.
                if submission.diff is not None:
                    self.marked_reviewed.append(submission.completed_sha)
                    raise RuntimeError("post exploded")
                super().post_review(submission)

        github = _FailingPostGitHub(CTX)
        monkeypatch.setattr(
            cli_module,
            "build_review_context",
            lambda cfg, runtime: (github, RecordingEngine(), FakeProvider()),
        )

        with pytest.raises(click.ClickException):
            cli_module.execute_review(_default_cfg(), RuntimeOptions(pr_url="x"))

        # The review post carried the completed head; the failure notice,
        # posted through the same gateway afterwards, carries none.
        assert github.marked_reviewed == ["head2222", None]
        assert len(github.posted) == 1  # only the failure notice landed
        assert "fail" in github.posted[0][1].lower()


class TestLocalReviewErrors:
    def test_not_a_git_repo_exits_nonzero(self, monkeypatch):
        import lgtmaybe.cli as cli_module

        monkeypatch.setattr(cli_module, "build_provider", lambda *a, **k: FakeProvider())
        monkeypatch.setattr(
            cli_module, "LLMReviewEngine", lambda provider, **kwargs: FakeEngine(provider)
        )

        def boom(**kwargs):
            raise ValueError("not a git repository")

        monkeypatch.setattr(cli_module, "local_pr_context", boom)

        result = CliRunner().invoke(main, ["review", "--provider", "ollama", "--model", "llama3"])

        assert result.exit_code != 0
        assert "not a git repository" in result.output

    def test_git_timeout_surfaces_as_a_clean_cli_error(self, monkeypatch):
        """A hung git must surface as a ClickException naming the command, not
        a raw traceback: the local module's error is converted at the cli seam."""
        import lgtmaybe.cli as cli_module
        from lgtmaybe.local import LocalGitError

        monkeypatch.setattr(cli_module, "build_provider", lambda *a, **k: FakeProvider())
        monkeypatch.setattr(
            cli_module, "LLMReviewEngine", lambda provider, **kwargs: FakeEngine(provider)
        )

        def hung_git(**kwargs):
            raise LocalGitError("git diff timed out after 120s")

        monkeypatch.setattr(cli_module, "local_pr_context", hung_git)

        result = CliRunner().invoke(main, ["review", "--provider", "ollama", "--model", "llama3"])

        assert result.exit_code != 0
        assert "Error: git diff timed out after 120s" in result.output

    def test_diagram_git_timeout_surfaces_as_a_clean_cli_error(self, monkeypatch):
        """The diagram path resolves the default base outside its context call,
        so a hung git there must also surface as a ClickException."""
        import click

        import lgtmaybe.cli as cli_module
        from lgtmaybe.local import LocalGitError

        empty = PRContext(
            diff="",
            changed_files=[],
            base_sha="base",
            head_sha="head",
            repo="org/repo",
            pr_number=0,
        )
        monkeypatch.setattr(cli_module, "_local_context", lambda **kwargs: empty)

        def hung_default_base(cwd=None):
            raise LocalGitError("git rev-parse origin/HEAD timed out after 120s")

        monkeypatch.setattr(cli_module, "default_base", hung_default_base)

        with pytest.raises(click.ClickException, match="timed out"):
            cli_module.execute_local_diagram(
                _default_cfg(), RuntimeOptions(), base=None, working=False
            )

    def test_engine_failure_exits_nonzero(self, monkeypatch):
        _patch_local(monkeypatch, engine=_BoomEngine())

        result = CliRunner().invoke(main, ["review", "--provider", "ollama", "--model", "llama3"])

        assert result.exit_code != 0


class TestLocalEmptyDiff:
    """An empty comparison must never cost model calls or print 👍 LGTM."""

    @staticmethod
    def _repo(path, branch: str) -> None:  # type: ignore[no-untyped-def]
        import subprocess

        def git(*args: str) -> None:
            subprocess.run(["git", *args], cwd=path, check=True, capture_output=True)

        git("init", "-b", branch)
        git("config", "user.email", "t@example.com")
        git("config", "user.name", "Test")
        git("config", "commit.gpgsign", "false")
        (path / "app.py").write_text("x = eval(input())\n")
        git("add", "app.py")
        git("commit", "-m", "base")

    @staticmethod
    def _forbid_model_calls(monkeypatch) -> list[str]:  # type: ignore[no-untyped-def]
        import lgtmaybe.cli as cli_module
        import lgtmaybe.features.overview as overview_module

        called: list[str] = []

        class _Engine:
            def review(self, ctx, cfg):  # type: ignore[no-untyped-def]
                called.append("review")
                return [], "👍 LGTM!"

        monkeypatch.setattr(cli_module, "build_provider", lambda *a, **k: FakeProvider())
        monkeypatch.setattr(cli_module, "LLMReviewEngine", lambda provider, **kwargs: _Engine())
        monkeypatch.setattr(
            overview_module, "build_overview", lambda *a, **k: called.append("diagram") or ""
        )
        return called

    @pytest.mark.parametrize("command", ["review", "diagram"])
    def test_the_head_fallback_base_fails_and_names_the_flag(self, command, monkeypatch, tmp_path):  # type: ignore[no-untyped-def]
        """No origin/HEAD, origin/main, origin/master, main or master: the base
        falls back to HEAD, which compares the branch with itself."""
        self._repo(tmp_path, "trunk")
        called = self._forbid_model_calls(monkeypatch)

        result = CliRunner().invoke(main, [command, "--provider", "ollama", "--model", "llama3"])

        assert result.exit_code != 0
        assert "no changes vs HEAD" in result.output
        assert "--base" in result.output
        assert "LGTM" not in result.output
        assert called == []

    @pytest.mark.parametrize("command", ["review", "diagram"])
    def test_a_real_base_with_no_changes_exits_cleanly(self, command, monkeypatch, tmp_path):  # type: ignore[no-untyped-def]
        self._repo(tmp_path, "main")
        called = self._forbid_model_calls(monkeypatch)

        result = CliRunner().invoke(main, [command, "--provider", "ollama", "--model", "llama3"])

        assert result.exit_code == 0, result.output
        assert "no changes vs main" in result.output
        assert "LGTM" not in result.output
        assert called == []

    def test_json_output_stays_parseable(self, monkeypatch, tmp_path):  # type: ignore[no-untyped-def]
        self._repo(tmp_path, "main")
        self._forbid_model_calls(monkeypatch)

        result = CliRunner().invoke(
            main, ["review", "--provider", "ollama", "--model", "llama3", "--json"]
        )

        assert result.exit_code == 0, result.output
        assert json.loads(result.stdout) == []


class TestConfigPathOption:
    """An explicit --config path must exist; the default stays lenient."""

    def test_explicit_missing_config_errors_clearly(self, monkeypatch, tmp_path):
        """A typo'd --config must not silently run with defaults."""
        _patch_local(monkeypatch)

        result = CliRunner().invoke(
            main,
            [
                "review",
                "--provider",
                "ollama",
                "--model",
                "llama3",
                "--config",
                str(tmp_path / "mytea.yml"),
            ],
        )

        assert result.exit_code != 0
        assert "not found" in result.output

    def test_explicit_non_mapping_config_errors_clearly(self, monkeypatch, tmp_path):
        """An explicit config file that parses to a YAML list is an error."""
        cfg_file = tmp_path / "list.yml"
        cfg_file.write_text("- provider: ollama\n")
        _patch_local(monkeypatch)

        result = CliRunner().invoke(
            main,
            ["review", "--provider", "ollama", "--model", "llama3", "--config", str(cfg_file)],
        )

        assert result.exit_code != 0
        assert "mapping" in result.output

    def test_malformed_config_errors_without_a_traceback(self, monkeypatch, tmp_path):
        cfg_file = tmp_path / "broken.yml"
        cfg_file.write_text("provider: [unclosed")
        _patch_local(monkeypatch)

        result = CliRunner().invoke(main, ["review", "--config", str(cfg_file)])

        assert result.exit_code != 0
        assert f"Error: could not parse YAML file {cfg_file}" in result.output

    def test_missing_default_config_is_fine(self, monkeypatch, tmp_path):
        """No --config given and no ./.lgtmaybe.yml present still reviews."""
        _patch_local(monkeypatch)
        monkeypatch.chdir(tmp_path)

        result = CliRunner().invoke(main, ["review", "--provider", "ollama", "--model", "llama3"])

        assert result.exit_code == 0, result.output


class TestBuildReviewContext:
    def test_builds_real_adapters_for_ollama(self, monkeypatch):
        """build_review_context returns a RestGitHubGateway + LLMReviewEngine wired from config."""
        from lgtmaybe.engine import LLMReviewEngine
        from lgtmaybe.github import RestGitHubGateway

        monkeypatch.setenv("GITHUB_TOKEN", "ghp_test")
        cfg = _default_cfg(provider="ollama", model="llama3")
        runtime = RuntimeOptions(pr_url="https://github.com/org/repo/pull/7")

        github, engine = build_review_context(cfg, runtime)[:2]

        assert isinstance(github, RestGitHubGateway)
        assert isinstance(engine, LLMReviewEngine)

    @pytest.mark.parametrize(
        ("url", "token_var"),
        [
            ("https://github.com/org/repo/pull/7", "GITHUB_TOKEN"),
            ("https://gitlab.example.com/group/proj/-/merge_requests/7", "GITLAB_TOKEN"),
            ("https://gitea.example.com/org/repo/pulls/7", "GITEA_TOKEN"),
        ],
    )
    def test_the_forge_token_is_redacted_from_logs(self, monkeypatch, url, token_var):
        import logging

        from lgtmaybe.core.logging import JsonFormatter

        monkeypatch.setenv(token_var, "forge-token-0123456789")
        cfg = _default_cfg(provider="ollama", model="llama3")

        build_review_context(cfg, RuntimeOptions(pr_url=url))

        record = logging.makeLogRecord({"msg": "auth: forge-token-0123456789"})
        assert "forge-token-0123456789" not in JsonFormatter().format(record)

    def test_requires_github_token(self, monkeypatch):
        monkeypatch.delenv("GITHUB_TOKEN", raising=False)
        cfg = _default_cfg(provider="ollama", model="llama3")
        runtime = RuntimeOptions(pr_url="https://github.com/org/repo/pull/7")

        with pytest.raises(ValueError, match="GITHUB_TOKEN"):
            build_review_context(cfg, runtime)[:2]

    def test_surfaces_missing_provider_credentials(self, monkeypatch):
        """An API-key provider with no key raises the resolver's clear error."""
        monkeypatch.setenv("GITHUB_TOKEN", "ghp_test")
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        cfg = _default_cfg(provider="openai", model="gpt-4o")
        runtime = RuntimeOptions(pr_url="https://github.com/org/repo/pull/7")

        with pytest.raises(ValueError, match="OPENAI_API_KEY"):
            build_review_context(cfg, runtime)[:2]

    def test_fallback_model_threads_to_provider(self, monkeypatch):
        """A runtime fallback_model reaches the built LiteLLMProvider."""
        monkeypatch.setenv("GITHUB_TOKEN", "ghp_test")
        cfg = _default_cfg(provider="ollama", model="llama3")
        runtime = RuntimeOptions(
            pr_url="https://github.com/org/repo/pull/7", fallback_model="llama2"
        )

        _github, _engine, provider = build_review_context(cfg, runtime)

        assert provider.fallback_model == "ollama_chat/llama2"

    def test_a_configured_fallback_model_threads_to_provider(self, monkeypatch):
        """It belongs in `.lgtmaybe.yml` beside `model`, `triage_model` and
        `reflect_model`: a team standardising "this model, that one when it
        fails" is describing the review, not one invocation of it."""
        monkeypatch.setenv("GITHUB_TOKEN", "ghp_test")
        cfg = _default_cfg(provider="ollama", model="llama3", fallback_model="llama2")
        runtime = RuntimeOptions(pr_url="https://github.com/org/repo/pull/7")

        _github, _engine, provider = build_review_context(cfg, runtime)

        assert provider.fallback_model == "ollama_chat/llama2"

    def test_the_flag_wins_over_the_configured_fallback_model(self, monkeypatch):
        """Same precedence as `api_base`: the invocation overrides the repo."""
        monkeypatch.setenv("GITHUB_TOKEN", "ghp_test")
        cfg = _default_cfg(provider="ollama", model="llama3", fallback_model="from-config")
        runtime = RuntimeOptions(
            pr_url="https://github.com/org/repo/pull/7", fallback_model="from-flag"
        )

        _github, _engine, provider = build_review_context(cfg, runtime)

        assert provider.fallback_model == "ollama_chat/from-flag"

    def test_azure_keyless_ad_token_threads_to_provider(self, monkeypatch):
        """Keyless azure resolves an ambient AD token provider and threads it to litellm."""
        monkeypatch.setenv("GITHUB_TOKEN", "ghp_test")
        monkeypatch.delenv("AZURE_API_KEY", raising=False)
        monkeypatch.setattr(
            "lgtmaybe.providers.credentials._default_azure_token_provider",
            lambda: lambda: "ad-token-from-oidc",
        )
        cfg = _default_cfg(provider="azure", model="my-deployment")
        runtime = RuntimeOptions(
            pr_url="https://github.com/org/repo/pull/7",
            api_base="https://my-resource.openai.azure.com",
        )

        _github, _engine, provider = build_review_context(cfg, runtime)

        assert provider.default_opts["azure_ad_token_provider"]() == "ad-token-from-oidc"
        assert "api_key" not in provider.default_opts


def test_runtime_options_is_owned_by_the_cli_package() -> None:
    assert RuntimeOptions.__module__ == "lgtmaybe.cli"


class TestDiffUnavailable:
    """GitHub refuses to serve the diff of a PR over 300 files / 20,000 lines
    (HTTP 406). lgtmaybe never checks PR code out, so with no diff there is
    nothing to review — that is a skip to disclose, not a failure to report."""

    REASON = "Sorry, the diff exceeded the maximum number of files (300)."

    def _github(self):
        from lgtmaybe.core.ports import DiffUnavailable

        reason = self.REASON

        class _NoDiffGitHub(FakeGitHub):
            def get_pr_context(self):
                raise DiffUnavailable(reason)

        return _NoDiffGitHub()

    @pytest.mark.parametrize("diagram", [False, True])
    def test_posts_a_skip_notice_and_exits_zero(self, monkeypatch, diagram):
        import lgtmaybe.cli as cli_module

        github = self._github()
        monkeypatch.setattr(
            cli_module,
            "build_review_context",
            lambda cfg, runtime: (github, FakeEngine(FakeProvider()), FakeProvider()),
        )

        # No ClickException: the job must go green.
        cli_module.execute_review(_default_cfg(), RuntimeOptions(pr_url="x"), diagram=diagram)

        # One review body (no findings, no diff fetch) and the same notice as a
        # PR comment, exactly like a failure — an in-place body edit on a
        # re-run notifies nobody.
        assert len(github.posted) == 1
        findings, summary = github.posted[0]
        assert findings == []
        assert github.posted_diffs == [None]
        assert github.comments == [summary]
        # It says what happened and why, in GitHub's words, and that nothing
        # was looked at — never "LGTM", never "failed".
        assert "not reviewed" in summary
        assert self.REASON in summary
        assert "lgtm" not in summary.lower().replace("lgtmaybe", "")
        assert "failed" not in summary.lower()
        assert "<!-- lgtmaybe-skipped -->" in summary
        # Nothing is stamped complete and no overview is attempted.
        assert all(s.completed_sha is None for s in github.submissions)
        assert github.diagrams == []

    @pytest.mark.parametrize("command", ["/review", "/improve", "/describe", "/diagram"])
    def test_slash_commands_post_the_same_skip_notice(self, monkeypatch, command):
        """Every command that needs the diff takes the skip path, not the
        failure one — the spec names them all, so the test does too."""
        import lgtmaybe.cli as cli_module

        github = self._github()
        monkeypatch.setattr(
            cli_module,
            "build_review_context",
            lambda cfg, runtime: (github, FakeEngine(FakeProvider()), FakeProvider()),
        )
        event = {
            "comment": {"body": command, "user": {"login": "maintainer"}},
            "issue": {"number": 7, "pull_request": {}},
            "repository": {"full_name": "owner/repo"},
        }

        cli_module.execute_comment(event, _default_cfg(), RuntimeOptions(pr_url="x"))

        assert len(github.posted) == 1
        assert "not reviewed" in github.posted[0][1]
        assert github.comments == [github.posted[0][1]]


class TestRiskFlag:
    """`--risk/--no-risk` flips only `risk.enabled`, keeping `core_paths`."""

    def _captured(self, monkeypatch, args, tmp_path, yml=""):
        import lgtmaybe.cli.commands as commands

        captured = {}
        monkeypatch.setattr(
            commands, "execute_local_review", lambda cfg, *a, **k: captured.setdefault("cfg", cfg)
        )
        cfg_file = tmp_path / ".lgtmaybe.yml"
        cfg_file.write_text(f"provider: ollama\nmodel: llama3\n{yml}")
        result = CliRunner().invoke(main, ["review", "--config", str(cfg_file), *args])
        assert result.exit_code == 0, result.output
        return captured["cfg"]

    def test_default_keeps_risk_on(self, monkeypatch, tmp_path):
        assert self._captured(monkeypatch, [], tmp_path).risk.enabled is True

    def test_no_risk_turns_it_off_and_keeps_core_paths(self, monkeypatch, tmp_path):
        cfg = self._captured(
            monkeypatch, ["--no-risk"], tmp_path, yml="risk:\n  core_paths: ['core/**']\n"
        )
        assert cfg.risk.enabled is False
        assert cfg.risk.core_paths == ["core/**"]
