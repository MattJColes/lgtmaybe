"""Tests for the provider-aware fast/full review presets."""

from __future__ import annotations

import json

import pytest

from lgtmaybe.core.models import (
    PRContext,
    Provider,
    ProviderResult,
    ReviewCategory,
    ReviewConfig,
    ReviewFinding,
    ReviewPreset,
    Severity,
)
from lgtmaybe.engine import LLMReviewEngine
from lgtmaybe.engine.feature_completeness import SiteEvidence
from lgtmaybe.engine.injection import wrap_sibling_sites
from lgtmaybe.engine.lenses import _build_lenses
from lgtmaybe.providers.factory import cheaper_reflect_sibling
from tests.conftest import make_cfg
from tests.fakes import FakeProvider

_CTX = PRContext(
    diff="@@ -1,3 +1,4 @@\n context\n+new line\n context\n",
    changed_files=["a.py"],
    base_sha="abc",
    head_sha="def",
    repo="org/repo",
    pr_number=1,
)
_CTX_WITH_INTENT = _CTX.model_copy(update={"title": "Fix pagination"})
_SITES = SiteEvidence(
    block=wrap_sibling_sites("New member `zai` ...\n--- src/factory.py ---\n4 | openai"),
    shown={"src/factory.py": {4: "openai"}},
    member_paths=frozenset({"src/models.py"}),
)


class TestFastLensGrouping:
    def test_default_preset_is_fast(self) -> None:
        assert make_cfg().preset is ReviewPreset.fast

    _FIVE = ["security", "correctness", "code-health", "artefacts", "architecture"]

    @pytest.mark.parametrize(
        "overrides",
        [
            {},  # ollama: single-worker auto-concurrency
            {"provider": Provider.openai, "max_concurrency": None},  # cloud auto
            {"provider": Provider.openai, "max_concurrency": 1},  # forced serial
            {"max_concurrency": 2},  # local provider, forced parallel
        ],
        ids=["ollama-auto", "cloud-auto", "cloud-serial", "local-parallel"],
    )
    def test_fast_builds_the_same_five_lenses_on_every_configuration(
        self, overrides: dict[str, object]
    ) -> None:
        """The lens set is a property of the preset, not of how many workers
        happen to be available: one concern per call, five calls, everywhere."""
        lenses = _build_lenses(make_cfg(**overrides), has_intent=False)
        assert [lens.id for lens in lenses] == self._FIVE

    def test_fast_covers_every_built_in_category(self) -> None:
        """Five distinct lenses cover the ten everyday categories — nothing that
        used to be reviewed silently stops being reviewed. Spec is the eleventh and
        the exception: it has its own call, and only when a spec matches the PR,
        so it is passed here as present for the coverage claim to mean anything."""
        lenses = _build_lenses(make_cfg(), has_intent=True, has_spec=True, sites=_SITES)
        covered: set[str] = set()
        for lens in lenses:
            covered.add(lens.id)
            covered |= set(lens.allowed_categories or ())
        assert covered >= {c.value for c in ReviewCategory}

    def test_merged_prompts_name_their_member_categories(self) -> None:
        lenses = {lens.id: lens for lens in _build_lenses(make_cfg(), has_intent=False)}
        code_health = lenses["code-health"].user_block
        for name in ("performance", "complexity", "ponytail", "deprecation"):
            assert f'"{name}"' in code_health
        artefacts = lenses["artefacts"].user_block
        for name in ("tests", "documentation"):
            assert f'"{name}"' in artefacts

    def test_intent_folds_into_combined_correctness_when_stated(self) -> None:
        lenses = {lens.id: lens for lens in _build_lenses(make_cfg(), has_intent=True)}
        correctness = lenses["correctness"]
        assert correctness.carries_intent
        assert correctness.allowed_categories == frozenset({"correctness", "intent"})
        assert "stated intent" in correctness.user_block
        # No stated intent → plain correctness call, no intent rubric.
        plain = {lens.id: lens for lens in _build_lenses(make_cfg(), has_intent=False)}
        assert not plain["correctness"].carries_intent
        assert "stated intent" not in plain["correctness"].user_block

    def test_full_preset_builds_one_lens_per_category(self) -> None:
        lenses = _build_lenses(
            make_cfg(preset="full"), has_intent=True, has_spec=True, sites=_SITES
        )
        assert [lens.id for lens in lenses] == [c.value for c in ReviewCategory]
        assert {"tests", "documentation"} <= {lens.id for lens in lenses}

    def test_full_preset_skips_intent_without_a_stated_intent(self) -> None:
        lenses = _build_lenses(make_cfg(preset="full"), has_intent=False)
        assert "intent" not in [lens.id for lens in lenses]

    def test_an_explicit_full_list_is_not_regrouped(self) -> None:
        cfg = make_cfg(categories=list(ReviewCategory))
        lenses = _build_lenses(cfg, has_intent=False)
        # One call per category, not the five fast groups (intent, spec and
        # feature-completeness are skipped here: no stated intent/spec/sites).
        assert [lens.id for lens in lenses] == [
            "security",
            "correctness",
            "deprecation",
            "tests",
            "documentation",
            "performance",
            "complexity",
            "ponytail",
            "architecture",
        ]

    def test_explicit_categories_override_the_fast_grouping(self) -> None:
        cfg = make_cfg(categories=[ReviewCategory.security, ReviewCategory.performance])
        lenses = _build_lenses(cfg, has_intent=False)
        assert [lens.id for lens in lenses] == ["security", "performance"]

    @pytest.mark.parametrize("provider", [Provider.ollama, Provider.openai])
    def test_fast_review_makes_five_calls_on_any_provider(self, provider: Provider) -> None:
        """Worker count changes how the five calls are scheduled, never how many
        there are — a single-slot provider runs the same five, serially."""
        fake = FakeProvider()
        LLMReviewEngine(fake).review(_CTX, make_cfg(provider=provider))
        assert len(fake.calls) == 5


class TestFeatureCompletenessGating:
    """5.2: a default lens, gated on evidence under every preset."""

    def test_fast_without_evidence_is_unchanged(self) -> None:
        lenses = _build_lenses(make_cfg(), has_intent=False)
        assert "feature-completeness" not in [lens.id for lens in lenses]

    def test_fast_with_evidence_adds_one_call_on_the_member_batches(self) -> None:
        lenses = _build_lenses(make_cfg(), has_intent=False, sites=_SITES)
        assert [lens.id for lens in lenses] == [*TestFastLensGrouping._FIVE, "feature-completeness"]
        lens = lenses[-1]
        assert lens.only_paths == frozenset({"src/models.py"})
        assert _SITES.block in lens.user_block
        assert lens.user_block.index(_SITES.block) < lens.user_block.index(
            "## Feature completeness"
        )
        # Every other lens runs on every batch.
        assert all(other.only_paths is None for other in lenses[:-1])

    def test_full_without_evidence_skips_it(self) -> None:
        lenses = _build_lenses(make_cfg(preset="full"), has_intent=True, has_spec=True)
        assert "feature-completeness" not in [lens.id for lens in lenses]

    def test_the_switch_turns_it_off(self) -> None:
        for preset in ("fast", "full"):
            cfg = make_cfg(preset=preset, feature_completeness=False)
            lenses = _build_lenses(cfg, has_intent=False, sites=_SITES)
            assert "feature-completeness" not in [lens.id for lens in lenses]

    def test_an_explicit_list_runs_it_only_when_listed(self) -> None:
        without = make_cfg(categories=[ReviewCategory.security])
        assert [lens.id for lens in _build_lenses(without, has_intent=False, sites=_SITES)] == [
            "security"
        ]
        listed = make_cfg(categories=[ReviewCategory.security, ReviewCategory.feature_completeness])
        assert [lens.id for lens in _build_lenses(listed, has_intent=False, sites=_SITES)] == [
            "security",
            "feature-completeness",
        ]


class TestMergedCategoryStamping:
    def _finding(self, category: str | None) -> str:
        f = ReviewFinding(
            path="a.py",
            line=1,
            severity=Severity.medium,
            title="finding",
            body="x",
            failure_scenario="When the changed line runs, the operation fails.",
            category=category,
        )
        return json.dumps([f.model_dump(mode="json")])

    def _run(self, model_category: str | None) -> list[ReviewFinding]:
        finding_text = self._finding(model_category)

        class _CodeHealthOnly(FakeProvider):
            """Only the code-health call yields the finding, so dedupe can't
            hide which lens's stamping produced the survivor."""

            def complete(self, messages, model, **opts):  # type: ignore[override]
                self.calls.append({"messages": messages, "model": model, "opts": opts})
                prompt = "\n".join(str(m.get("content", "")) for m in messages)
                if "Code health" in prompt:
                    return ProviderResult(text=finding_text, input_tokens=1, output_tokens=1)
                return ProviderResult(text='{"findings": []}', input_tokens=1, output_tokens=1)

        cfg = make_cfg(min_severity="info")
        findings, _ = LLMReviewEngine(_CodeHealthOnly()).review(_CTX, cfg)
        return findings

    def test_member_category_from_the_model_is_kept(self) -> None:
        [finding] = self._run("performance")
        assert finding.category == "performance"

    def test_bogus_model_category_falls_back_to_the_lens_id(self) -> None:
        [finding] = self._run("made-up-lens")
        assert finding.category == "code-health"

    def test_missing_model_category_falls_back_to_the_lens_id(self) -> None:
        [finding] = self._run(None)
        assert finding.category == "code-health"


class TestCheaperReflectSibling:
    def test_anthropic_sonnet_and_opus_map_to_haiku(self) -> None:
        assert cheaper_reflect_sibling(Provider.anthropic, "claude-sonnet-4-6") == (
            "claude-haiku-4-5"
        )
        assert cheaper_reflect_sibling(Provider.anthropic, "claude-opus-4-8") == "claude-haiku-4-5"

    def test_openai_gpt5_maps_to_mini(self) -> None:
        assert cheaper_reflect_sibling(Provider.openai, "gpt-5.5") == "gpt-5-mini"

    def test_already_small_models_do_not_map(self) -> None:
        assert cheaper_reflect_sibling(Provider.anthropic, "claude-haiku-4-5") is None
        assert cheaper_reflect_sibling(Provider.openai, "gpt-5-mini") is None
        assert cheaper_reflect_sibling(Provider.openai, "gpt-5-nano") is None

    @pytest.mark.parametrize(
        "provider",
        [p for p in Provider if p not in (Provider.anthropic, Provider.openai)],
    )
    def test_other_providers_never_map(self, provider: Provider) -> None:
        """Model-id schemes elsewhere (bedrock/vertex regions and versions,
        user-pulled ollama tags) drift — a wrong guess 404s every reflection
        pass, so those providers keep reflecting with the review model."""
        assert cheaper_reflect_sibling(provider, "claude-sonnet-4-6") is None

    @pytest.mark.parametrize(
        ("overrides", "expected"),
        [
            ({}, "claude-haiku-4-5"),
            ({"reflect_model": "explicit-auditor"}, "explicit-auditor"),
            ({"preset": ReviewPreset.full}, "claude-sonnet-4-6"),
        ],
        ids=["fast-default-sibling", "explicit-wins", "full-review-model"],
    )
    def test_reflection_call_uses_the_configured_auditor(
        self, monkeypatch: pytest.MonkeyPatch, overrides: dict[str, object], expected: str
    ) -> None:
        import lgtmaybe.cli as cli_module

        finding = ReviewFinding(
            path="a.py",
            line=1,
            severity=Severity.high,
            title="real bug",
            body="definitely broken",
            failure_scenario="When the changed path runs, it produces the reported failure.",
        )
        findings_text = json.dumps([finding.model_dump(mode="json")])

        class _Recording(FakeProvider):
            def complete(self, messages, model, **opts):  # type: ignore[override]
                self.calls.append({"messages": messages, "model": model, "opts": opts})
                if "auditing another reviewer" in messages[0]["content"]:
                    return ProviderResult(text='{"0": true}', input_tokens=1, output_tokens=1)
                return ProviderResult(text=findings_text, input_tokens=1, output_tokens=1)

        provider = _Recording()
        monkeypatch.setattr(cli_module, "build_provider", lambda *a, **k: provider)
        monkeypatch.setattr(cli_module, "local_pr_context", lambda **_: _CTX)
        cfg = ReviewConfig(
            provider=Provider.anthropic,
            model="claude-sonnet-4-6",
            min_severity="info",
            **overrides,  # type: ignore[arg-type]
        )
        cli_module.run_local_review(
            cfg, cli_module.RuntimeOptions(api_key="test-key"), base=None, working=True
        )
        reflection_models = [
            call["model"]
            for call in provider.calls
            if "auditing another reviewer" in call["messages"][0]["content"]
        ]
        assert reflection_models == [expected]
        assert cfg.reflect_model == overrides.get("reflect_model")

    def test_hosted_review_passes_the_sibling_to_the_run(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import lgtmaybe.cli as cli_module

        captured: dict[str, object] = {}
        monkeypatch.setattr(
            cli_module,
            "_build_context_or_fail",
            lambda cfg, runtime: (object(), object(), object()),
        )
        monkeypatch.setattr(
            cli_module, "run_review", lambda **kwargs: captured.update(cfg=kwargs["cfg"])
        )
        cfg = ReviewConfig(provider=Provider.anthropic, model="claude-sonnet-4-6")
        cli_module.execute_review(cfg, cli_module.RuntimeOptions(api_key="test-key"))
        assert captured["cfg"].reflect_model == "claude-haiku-4-5"  # type: ignore[union-attr]
        assert cfg.reflect_model is None


def test_lenses_narrow_dependency_health_when_a_scanner_covers_it() -> None:
    """Config-derived, not environment-derived.

    Deciding this from `shutil.which` would make the prompt — and so the shared
    prefix cache — depend on what happens to be installed on the machine. A
    configured-but-missing scanner warns instead.
    """
    from lgtmaybe.core.models import (
        Provider,
        ReviewConfig,
        StaticAnalysisTool,
        ToolMode,
    )
    from lgtmaybe.engine.lenses import _build_lenses

    def _lens_text(cfg: ReviewConfig) -> str:
        return " ".join(lens.user_block for lens in _build_lenses(cfg, has_intent=False))

    # Default: osv-scanner runs as a hint, so the model still reports advisories.
    default = ReviewConfig(provider=Provider.ollama, model="llama3")
    assert "known-vulnerable" in _lens_text(default)

    sa = default.static_analysis.model_copy(
        update={
            "enabled": True,
            "tools": [StaticAnalysisTool.osv_scanner],
            "tool_mode": {StaticAnalysisTool.osv_scanner: ToolMode.finding},
        }
    )
    posting = default.model_copy(update={"static_analysis": sa})
    assert "known-vulnerable" not in _lens_text(posting)

    # Switched off, the opt-in no longer covers anything.
    off = posting.model_copy(update={"static_analysis": sa.model_copy(update={"enabled": False})})
    assert "known-vulnerable" in _lens_text(off)
