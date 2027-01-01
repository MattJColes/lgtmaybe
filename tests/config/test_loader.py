"""Tests for the .lgtmaybe.yml config loader.

Precedence: CLI inputs > repo config file > user config. There is no built-in
provider or model: with neither set by any layer, loading fails clearly.
"""

from __future__ import annotations

import logging
import re

import pytest

from lgtmaybe.config.loader import ProviderNotConfigured, load_config
from lgtmaybe.core.models import ReviewCategory


def test_empty_file_without_provider_is_not_configured(tmp_path):
    """An empty YAML file names no provider, and there is no built-in guess
    (the old ollama/llama3 default failed for most users deep in the run)."""
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text("")

    with pytest.raises(ProviderNotConfigured) as excinfo:
        load_config(config_path=cfg_file)

    assert excinfo.value.missing == ("provider", "model")


def test_missing_file_without_provider_is_not_configured(tmp_path):
    """No config anywhere: a clear, catchable error rather than a guess."""
    with pytest.raises(ProviderNotConfigured, match="No provider configured"):
        load_config(config_path=tmp_path / ".lgtmaybe.yml")


def test_not_configured_is_a_value_error(tmp_path):
    """Callers that already turn loader ValueErrors into clean CLI errors keep
    doing so without a new except clause."""
    with pytest.raises(ValueError, match="lgtmaybe config init"):
        load_config(config_path=tmp_path / ".lgtmaybe.yml")


def test_provider_without_model_names_the_model(tmp_path):
    """A provider alone is not enough, and the error says which half is missing."""
    with pytest.raises(ProviderNotConfigured, match="No model configured") as excinfo:
        load_config(config_path=tmp_path / ".lgtmaybe.yml", provider="ollama")

    assert excinfo.value.missing == ("model",)


def test_blank_provider_counts_as_unset(tmp_path):
    """An empty string (a blank Action input or YAML value) is not a provider."""
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text("provider: ''\nmodel: ''\n")

    with pytest.raises(ProviderNotConfigured):
        load_config(config_path=cfg_file)


def test_flags_alone_configure_the_provider(tmp_path):
    """--provider/--model with no file at all is a complete configuration."""
    cfg = load_config(config_path=tmp_path / ".lgtmaybe.yml", provider="ollama", model="m")

    assert cfg.provider == "ollama"
    assert cfg.model == "m"


def test_file_values_are_applied(tmp_path):
    """Values in the config file are reflected in the returned ReviewConfig."""
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text(
        "provider: anthropic\nmodel: claude-3-5-sonnet-20241022\nmin_severity: medium\n"
    )

    cfg = load_config(config_path=cfg_file)

    assert cfg.provider == "anthropic"
    assert cfg.model == "claude-3-5-sonnet-20241022"
    assert cfg.min_severity == "medium"


def test_resolve_fixed_round_trips_from_file(tmp_path):
    """resolve_fixed can be disabled in .lgtmaybe.yml (default stays on)."""
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text("provider: openai\nmodel: gpt-4o\n")
    cfg = load_config(config_path=cfg_file)
    assert cfg.resolve_fixed is True

    cfg_file.write_text("provider: openai\nmodel: gpt-4o\nresolve_fixed: false\n")
    cfg = load_config(config_path=cfg_file)
    assert cfg.resolve_fixed is False


def test_learn_feedback_round_trips_from_file(tmp_path):
    """learn_feedback defaults on and can be disabled in .lgtmaybe.yml."""
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text("provider: openai\nmodel: gpt-4o\n")
    assert load_config(config_path=cfg_file).learn_feedback is True

    cfg_file.write_text("provider: openai\nmodel: gpt-4o\nlearn_feedback: false\n")
    assert load_config(config_path=cfg_file).learn_feedback is False

    # A CLI/action input overrides the file value.
    cfg_file.write_text("provider: openai\nmodel: gpt-4o\nlearn_feedback: true\n")
    assert load_config(config_path=cfg_file, learn_feedback=False).learn_feedback is False


def test_fail_on_round_trips_from_file_and_cli(tmp_path):
    """fail_on can be set in .lgtmaybe.yml and overridden via a CLI input."""
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text("provider: openai\nmodel: gpt-4o\nfail_on: high\n")
    cfg = load_config(config_path=cfg_file)
    assert cfg.fail_on == "high"

    cfg = load_config(config_path=cfg_file, fail_on="critical")
    assert cfg.fail_on == "critical"


def test_fail_on_defaults_off(tmp_path):
    """With nothing set, the merge-gate stays off (fail_on is None)."""
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text("provider: openai\nmodel: gpt-4o\n")
    cfg = load_config(config_path=cfg_file)
    assert cfg.fail_on is None


def test_reflect_model_round_trips_from_file_and_cli(tmp_path):
    """reflect_model can be set in .lgtmaybe.yml and overridden via a CLI input."""
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text("provider: openai\nmodel: gpt-4o\nreflect_model: gpt-4o-stronger\n")
    cfg = load_config(config_path=cfg_file)
    assert cfg.reflect_model == "gpt-4o-stronger"

    cfg_file.write_text("provider: openai\nmodel: gpt-4o\n")
    cfg = load_config(config_path=cfg_file, reflect_model="cli-judge")
    assert cfg.reflect_model == "cli-judge"


def test_language_round_trips_from_file_and_cli(tmp_path):
    """language can be set in .lgtmaybe.yml and overridden via a CLI input."""
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text("provider: openai\nmodel: gpt-4o\nlanguage: Japanese\n")
    cfg = load_config(config_path=cfg_file)
    assert cfg.language == "Japanese"

    cfg_file.write_text("provider: openai\nmodel: gpt-4o\n")
    cfg = load_config(config_path=cfg_file, language="Spanish")
    assert cfg.language == "Spanish"


def test_cli_input_overrides_file_value(tmp_path):
    """An explicit CLI input takes precedence over the file's value."""
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text("provider: openai\nmodel: gpt-4o\nmin_severity: low\n")

    cfg = load_config(config_path=cfg_file, min_severity="high")

    assert cfg.min_severity == "high"
    # File values still applied for keys not overridden
    assert cfg.provider == "openai"
    assert cfg.model == "gpt-4o"


def test_context_lines_defaults_and_overrides(tmp_path):
    """context_lines defaults to 20, is read from file, and can be overridden (incl. 0)."""
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text("provider: openai\nmodel: gpt-4o\n")
    assert load_config(config_path=cfg_file).batching.context_lines == 20

    cfg_file.write_text("provider: openai\nmodel: gpt-4o\ncontext_lines: 5\n")
    from_file = load_config(config_path=cfg_file)
    assert from_file.batching.context_lines == 5

    overridden = load_config(config_path=cfg_file, context_lines=0)
    assert overridden.batching.context_lines == 0


def test_max_input_tokens_and_num_ctx_defaults_and_overrides(tmp_path):
    """max_input_tokens (any provider) and num_ctx (ollama) load from file and CLI."""
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text("provider: ollama\nmodel: llama3\n")

    base = load_config(config_path=cfg_file)
    assert base.batching.max_input_tokens == 100_000
    assert base.request.num_ctx is None

    overridden = load_config(
        config_path=cfg_file,
        max_input_tokens=250_000,
        num_ctx=32768,
    )
    assert overridden.batching.max_input_tokens == 250_000
    assert overridden.request.num_ctx == 32768


def test_cli_input_overrides_provider(tmp_path):
    """A CLI --provider overrides the file's provider."""
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text("provider: openai\nmodel: gpt-4o\n")

    cfg = load_config(config_path=cfg_file, provider="anthropic")

    assert cfg.provider == "anthropic"


def test_missing_required_config_raises(tmp_path):
    """An explicitly chosen config path that doesn't exist is a clear error —
    a typo'd --config must not silently run with defaults."""
    with pytest.raises(ValueError, match="not found"):
        load_config(config_path=tmp_path / "mytea.yml", config_required=True)


def test_required_config_must_parse_to_a_mapping(tmp_path):
    """An explicitly chosen config file that parses to a YAML list is an error."""
    cfg_file = tmp_path / "list.yml"
    cfg_file.write_text("- provider: ollama\n")

    with pytest.raises(ValueError, match="mapping"):
        load_config(config_path=cfg_file, config_required=True)


def test_malformed_config_names_the_file(tmp_path):
    cfg_file = tmp_path / "broken.yml"
    cfg_file.write_text("provider: [unclosed")

    with pytest.raises(ValueError, match=r"broken\.yml"):
        load_config(config_path=cfg_file)


def test_a_syntax_error_keeps_the_position_but_not_the_source(tmp_path):
    """PyYAML quotes the offending lines in its own message; a config file may
    hold a key whose value must never reach a report next to a syntax error."""
    user_cfg = tmp_path / "config.yml"
    user_cfg.write_text("provider: ollama\napi_key: sk-secret-value\nbroken: [unclosed\n")

    with pytest.raises(ValueError) as raised:
        load_config(user_config_path=user_cfg)

    message = str(raised.value)
    assert "config.yml" in message
    assert re.search(r"line \d+, column \d+", message)
    assert "sk-secret-value" not in message


def test_a_reader_error_is_reported_as_it_comes(tmp_path):
    """A ReaderError is not a MarkedYAMLError, so there is no mark to reformat."""
    user_cfg = tmp_path / "config.yml"
    user_cfg.write_bytes(b"provider: ollama\napi_key: \x07sk-x\n")

    with pytest.raises(ValueError, match="unacceptable character"):
        load_config(user_config_path=user_cfg)


def test_non_mapping_default_config_is_ignored(tmp_path):
    """Without config_required (the default ./.lgtmaybe.yml probe), a non-mapping
    file is skipped leniently, as before."""
    cfg_file = tmp_path / "list.yml"
    cfg_file.write_text("- provider: openai\n")

    cfg = load_config(config_path=cfg_file, provider="ollama", model="m")

    assert cfg.provider == "ollama"
    assert cfg.model == "m"


def test_unknown_key_in_yaml_raises(tmp_path):
    """An unknown key in the YAML file is rejected with a clear error (extra=forbid)."""
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text("provider: ollama\nmodel: llama3\nunknown_key: bad\n")

    with pytest.raises(Exception, match="unknown_key|extra"):
        load_config(config_path=cfg_file)


def test_user_config_is_used_when_no_project_file(tmp_path):
    """A value in the user-level config is applied when no repo file overrides it."""
    user_cfg = tmp_path / "config.yml"
    user_cfg.write_text("provider: anthropic\nmodel: claude-3-5-sonnet-20241022\n")

    cfg = load_config(user_config_path=user_cfg)

    assert cfg.provider == "anthropic"
    assert cfg.model == "claude-3-5-sonnet-20241022"


def test_project_file_overrides_user_config(tmp_path):
    """The repo .lgtmaybe.yml takes precedence over the user-level config."""
    user_cfg = tmp_path / "config.yml"
    user_cfg.write_text("provider: anthropic\nmodel: user-model\n")
    project_cfg = tmp_path / ".lgtmaybe.yml"
    project_cfg.write_text("model: project-model\n")

    cfg = load_config(config_path=project_cfg, user_config_path=user_cfg)

    assert cfg.provider == "anthropic"  # from user config
    assert cfg.model == "project-model"  # repo file wins


def test_cli_overrides_user_and_project(tmp_path):
    """An explicit CLI input beats both the project file and the user config."""
    user_cfg = tmp_path / "config.yml"
    user_cfg.write_text("provider: anthropic\nmodel: user-model\n")
    project_cfg = tmp_path / ".lgtmaybe.yml"
    project_cfg.write_text("model: project-model\n")

    cfg = load_config(config_path=project_cfg, user_config_path=user_cfg, model="cli-model")

    assert cfg.model == "cli-model"


def test_none_cli_inputs_do_not_override(tmp_path):
    """CLI inputs that are None (not passed) do not clobber file or default values."""
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text("provider: openai\nmodel: gpt-4o\nmin_severity: high\n")

    # Passing None explicitly — simulates a click option that wasn't supplied
    cfg = load_config(config_path=cfg_file, provider=None, min_severity=None)

    assert cfg.provider == "openai"
    assert cfg.min_severity == "high"


def test_inline_extra_lenses_load_from_yml(tmp_path):
    """`extra_lenses` defined inline in .lgtmaybe.yml reach the ReviewConfig."""
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text(
        "provider: ollama\n"
        "model: qwen3.6:27b\n"
        "extra_lenses:\n"
        "  - id: simplify\n"
        "    title: Simplify or delete\n"
        "    instructions: Flag needless code.\n"
    )

    cfg = load_config(config_path=cfg_file)

    assert [lens.id for lens in cfg.extra_lenses] == ["simplify"]


def test_directory_rules_load_from_repo_config(tmp_path):
    """`directory_rules` is YAML-only (a list of objects, like finding_rules)."""
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text(
        "provider: ollama\n"
        "model: qwen3.6:27b\n"
        "directory_rules:\n"
        "  - paths: ['payments/**']\n"
        "    instructions: Money code is strict.\n"
        "    context_files: ['ARCHITECTURE.md']\n"
        "  - instructions: Keep every review terse.\n"
    )

    cfg = load_config(config_path=cfg_file)

    assert [rule.paths for rule in cfg.directory_rules] == [["payments/**"], []]
    assert cfg.directory_rules[0].context_files == ["ARCHITECTURE.md"]
    assert cfg.directory_rules[1].instructions == "Keep every review terse."


def test_lens_paths_load_skill_files_from_dir(tmp_path):
    """`lens_paths` pointing at a directory loads every *.yml lens file in it,
    and the directive itself is consumed (never reaches the strict ReviewConfig)."""
    skills = tmp_path / "skills"
    skills.mkdir()
    (skills / "simplify.yml").write_text(
        "id: simplify\ntitle: Simplify or delete\ninstructions: Flag needless code.\n"
    )
    (skills / "house.yml").write_text("id: house-style\ninstructions: Enforce house style.\n")

    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text(f"provider: ollama\nmodel: m\nlens_paths:\n  - {skills}\n")

    cfg = load_config(config_path=cfg_file)

    assert sorted(lens.id for lens in cfg.extra_lenses) == ["house-style", "simplify"]


def test_lens_paths_accept_a_list_of_lenses_in_one_file(tmp_path):
    """A single lens file may hold a YAML list of lenses."""
    lens_file = tmp_path / "lenses.yml"
    lens_file.write_text("- id: a\n  instructions: first\n- id: b\n  instructions: second\n")
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text(f"provider: ollama\nmodel: m\nlens_paths:\n  - {lens_file}\n")

    cfg = load_config(config_path=cfg_file)

    assert sorted(lens.id for lens in cfg.extra_lenses) == ["a", "b"]


@pytest.mark.parametrize("contents", [None, "id: [unclosed"])
def test_bad_lens_file_names_the_path(tmp_path, contents):
    lens_file = tmp_path / "broken-lens.yml"
    if contents is not None:
        lens_file.write_text(contents)
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text(f"lens_paths: [{lens_file}]\n")

    with pytest.raises(ValueError, match=r"broken-lens\.yml"):
        load_config(config_path=cfg_file)


def test_lens_paths_pack_scheme_loads_a_bundled_pack(tmp_path):
    """`lens_paths: [pack:<name>]` resolves to a curated pack shipped in the package,
    so pip-installed users enable it by name (no repo-relative path exists for them)."""
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text("provider: ollama\nmodel: m\nlens_paths:\n  - pack:design\n")

    cfg = load_config(config_path=cfg_file)

    # The bundled "design" pack ships several curated lenses; each must be valid.
    assert len(cfg.extra_lenses) >= 5
    assert len({lens.id for lens in cfg.extra_lenses}) == len(cfg.extra_lenses)


def test_lens_paths_can_combine_several_bundled_packs(tmp_path):
    """Several `pack:` entries compose into one lens set with unique ids."""
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text(
        "provider: ollama\nmodel: m\nlens_paths:\n  - pack:design\n  - pack:robustness\n"
    )

    cfg = load_config(config_path=cfg_file)

    ids = [lens.id for lens in cfg.extra_lenses]
    assert "wrong-abstraction" in ids  # from design
    assert "bounded" in ids  # from robustness
    assert len(ids) == len(set(ids))


def test_lens_paths_unknown_pack_fails_clearly(tmp_path):
    """An unknown bundled pack name fails loudly, naming the packs that do exist."""
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text("provider: ollama\nmodel: m\nlens_paths:\n  - pack:nope\n")

    with pytest.raises(ValueError, match="nope|pack"):
        load_config(config_path=cfg_file)


def test_a_malformed_lens_paths_is_a_config_error(tmp_path):
    """A scalar `lens_paths` is a config error naming the key, not a TypeError."""
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text("provider: ollama\nmodel: m\nlens_paths: 5\n", encoding="utf-8")

    with pytest.raises(ValueError, match="lens_paths must be"):
        load_config(config_path=cfg_file)


@pytest.mark.parametrize("evil", ["pack:../secrets", "pack:../../etc", "pack:/etc", "pack:.."])
def test_lens_paths_pack_cannot_escape_bundled_dir(tmp_path, evil):
    """A `pack:` name with a path separator or '..' is rejected, never resolved
    to a directory outside the bundled lenses dir (path-traversal guard)."""
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text(f"provider: ollama\nmodel: m\nlens_paths:\n  - {evil}\n")

    with pytest.raises(ValueError, match="lens pack"):
        load_config(config_path=cfg_file)


def test_risk_round_trips_from_file(tmp_path):
    """risk.enabled defaults on; risk.core_paths comes from .lgtmaybe.yml."""
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text("provider: openai\nmodel: gpt-4o\n")
    assert load_config(config_path=cfg_file).risk.enabled is True

    cfg_file.write_text(
        "provider: openai\nmodel: gpt-4o\n"
        "risk:\n  enabled: false\n  core_paths: ['src/shared/**']\n"
    )
    cfg = load_config(config_path=cfg_file)
    assert cfg.risk.enabled is False
    assert cfg.risk.core_paths == ["src/shared/**"]


def test_project_profile_loads_from_file(tmp_path):
    """A `project:` block calibrates the review; a prototype raises the floor."""
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text(
        "provider: openai\nmodel: gpt-4o\n"
        "project:\n  stage: prototype\n  domain: internal tooling\n  notes: Demo only.\n"
    )

    cfg = load_config(config_path=cfg_file)

    assert cfg.project.stage == "prototype"
    assert cfg.project.domain == "internal tooling"
    assert cfg.project.notes == "Demo only."
    assert cfg.min_severity == "medium"


def test_cli_severity_floor_beats_the_project_default(tmp_path):
    """An explicitly supplied min_severity is never overridden by the stage."""
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text("provider: openai\nmodel: gpt-4o\nproject:\n  stage: prototype\n")

    cfg = load_config(config_path=cfg_file, min_severity="low")

    assert cfg.min_severity == "low"


def test_a_config_listing_the_architecture_lens_selects_it(tmp_path, caplog) -> None:
    """A 2.x config that lists `architecture` runs the lens again, with no warning."""
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text(
        "provider: ollama\nmodel: llama3\ncategories: [security, architecture]\n",
        encoding="utf-8",
    )
    with caplog.at_level(logging.WARNING):
        cfg = load_config(config_path=cfg_file)

    assert cfg.categories == [ReviewCategory.security, ReviewCategory.architecture]
    assert not any("architecture" in r.getMessage() for r in caplog.records)


def test_an_unknown_category_is_still_rejected(tmp_path) -> None:
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text(
        "provider: ollama\nmodel: llama3\ncategories: [architecure]\n", encoding="utf-8"
    )
    # Rejected with the field and allowed values; the input echo pydantic adds
    # is never shown, so a secret typed into a config field cannot leak.
    with pytest.raises(ValueError, match="categories") as caught:
        load_config(config_path=cfg_file)
    assert "architecure" not in str(caught.value)


def test_co_change_rules_load_from_repo_config(tmp_path):
    """`co_change` is YAML-only (a list of objects, like finding_rules)."""
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text(
        "provider: ollama\n"
        "model: qwen3.6:27b\n"
        "co_change:\n"
        "  - when: 'src/billing/**'\n"
        "    expect: ['tests/billing/**', 'docs/billing.md']\n"
        "    severity: medium\n",
        encoding="utf-8",
    )

    cfg = load_config(config_path=cfg_file)

    (rule,) = cfg.co_change
    assert rule.when == "src/billing/**"
    assert rule.expect == ["tests/billing/**", "docs/billing.md"]
    assert rule.severity == "medium"


def test_a_co_change_rule_without_expect_fails_loudly(tmp_path):
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text(
        "provider: ollama\nmodel: m\nco_change:\n  - when: 'src/**'\n", encoding="utf-8"
    )

    with pytest.raises(ValueError, match="expect"):
        load_config(config_path=cfg_file)


def test_validation_error_does_not_echo_input_values(tmp_path) -> None:
    """A stray secret key in a config file must not reach CLI/CI output."""
    cfg_file = tmp_path / ".lgtmaybe.yml"
    cfg_file.write_text(
        "provider: openai\nmodel: gpt-5.5\napi_key: sk-super-secret\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="api_key") as caught:
        load_config(config_path=cfg_file)
    assert "sk-super-secret" not in str(caught.value)
    assert "input_value" not in str(caught.value)
