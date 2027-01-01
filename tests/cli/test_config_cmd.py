"""The `config` command group: set/get/show/path + init wizard."""

from __future__ import annotations

from pathlib import Path

import pytest
from click.testing import CliRunner

import lgtmaybe.cli as cli_module
from lgtmaybe.cli import main
from lgtmaybe.config import detect
from lgtmaybe.core.models import Provider, ProviderResult


@pytest.fixture
def cfg_home(monkeypatch, tmp_path: Path) -> Path:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    return tmp_path


def test_set_then_show(cfg_home: Path) -> None:
    runner = CliRunner()
    assert runner.invoke(main, ["config", "set", "model", "qwen3:27b"]).exit_code == 0

    result = runner.invoke(main, ["config", "show"])
    assert result.exit_code == 0
    assert "qwen3:27b" in result.output


# --- `config show`: the resolved config with layer provenance ---------------


def test_show_names_the_layer_and_file_for_a_user_key(cfg_home: Path) -> None:
    runner = CliRunner()
    runner.invoke(main, ["config", "set", "model", "qwen3:27b"])

    result = runner.invoke(main, ["config", "show"])

    assert result.exit_code == 0
    assert f"model: qwen3:27b  # user {cfg_home / 'lgtmaybe' / 'config.yml'}" in result.output


def test_a_repo_key_wins_and_shows_repo_provenance(cfg_home: Path) -> None:
    from lgtmaybe.config import store

    store.save({"model": "user-model"}, cfg_home / "lgtmaybe" / "config.yml")
    (cfg_home / ".lgtmaybe.yml").write_text("model: repo-model\n", encoding="utf-8")

    result = CliRunner().invoke(main, ["config", "show"])

    assert result.exit_code == 0
    assert "model: repo-model  # repo .lgtmaybe.yml" in result.output
    assert "user-model" not in result.output


def test_untouched_defaults_are_hidden_unless_asked(cfg_home: Path) -> None:
    runner = CliRunner()
    runner.invoke(main, ["config", "set", "model", "qwen3:27b"])

    plain = runner.invoke(main, ["config", "show"])
    with_defaults = runner.invoke(main, ["config", "show", "--defaults"])

    assert "temperature" not in plain.output
    assert "temperature:" in with_defaults.output
    assert "# built-in default" in with_defaults.output
    # One line per key, however long the value: the categories list must not wrap.
    categories = next(
        line for line in with_defaults.output.splitlines() if line.startswith("categories:")
    )
    assert categories.endswith("# built-in default")
    # A set key keeps its layer even with --defaults.
    user_line = f"model: qwen3:27b  # user {cfg_home / 'lgtmaybe' / 'config.yml'}"
    assert user_line in with_defaults.output


def test_show_expands_groups_and_the_prototype_stage(cfg_home: Path) -> None:
    (cfg_home / ".lgtmaybe.yml").write_text(
        "request:\n  timeout: 30\nproject:\n  stage: prototype\n", encoding="utf-8"
    )

    result = CliRunner().invoke(main, ["config", "show", "--defaults"])

    assert result.exit_code == 0
    assert "timeout: 30  # repo .lgtmaybe.yml" in result.output
    assert "min_severity: medium  # built-in default" in result.output


def test_show_reflects_lens_paths_packs(cfg_home: Path) -> None:
    (cfg_home / ".lgtmaybe.yml").write_text("lens_paths:\n  - pack:design\n", encoding="utf-8")

    result = CliRunner().invoke(main, ["config", "show"])

    assert result.exit_code == 0
    assert "extra_lenses:" in result.output
    assert "errors-out-of-existence" in result.output
    assert "# repo .lgtmaybe.yml" in result.output


def test_show_never_prints_a_non_field_key_or_unknown_subkey(cfg_home: Path) -> None:
    from lgtmaybe.config import store

    store.save(
        {"api_key": "sk-secret-value", "model": "qwen3:27b"},
        cfg_home / "lgtmaybe" / "config.yml",
    )
    (cfg_home / ".lgtmaybe.yml").write_text(
        "project:\n  stage: prototype\n  nope: hidden\n", encoding="utf-8"
    )

    result = CliRunner().invoke(main, ["config", "show", "--defaults"])

    assert result.exit_code == 0
    assert "sk-secret-value" not in result.output
    assert "api_key" not in result.output
    assert "nope" not in result.output
    assert "hidden" not in result.output


def test_show_with_no_config_names_where_it_looks(cfg_home: Path) -> None:
    result = CliRunner().invoke(main, ["config", "show"])

    assert result.exit_code == 0
    assert str(cfg_home / "lgtmaybe" / "config.yml") in result.output
    assert ".lgtmaybe.yml" in result.output


def test_show_reports_broken_yaml_cleanly(cfg_home: Path) -> None:
    (cfg_home / ".lgtmaybe.yml").write_text("model: [oops\n", encoding="utf-8")

    result = CliRunner().invoke(main, ["config", "show"])

    assert result.exit_code != 0
    assert "Traceback" not in result.output
    assert ".lgtmaybe.yml" in result.output


def test_show_never_prints_an_undclared_key_inside_a_list_item(cfg_home: Path) -> None:
    """A lens file is trusted config, but one key no field owns must not print:
    `load_config` rejects it, so the report hides it too."""
    (cfg_home / "lens.yml").write_text(
        "id: mine\ninstructions: hi\napi_key: sk-super-secret\n", encoding="utf-8"
    )
    (cfg_home / ".lgtmaybe.yml").write_text("lens_paths: [./lens.yml]\n", encoding="utf-8")

    result = CliRunner().invoke(main, ["config", "show"])

    assert result.exit_code == 0
    assert "sk-super-secret" not in result.output
    assert "api_key" not in result.output
    assert "mine" in result.output
    assert "instructions" in result.output


def test_show_trims_nested_subkeys_of_list_items(cfg_home: Path) -> None:
    (cfg_home / ".lgtmaybe.yml").write_text(
        "finding_rules:\n"
        "  - match:\n"
        "      path: src/**\n"
        "      nope: 1\n"
        "    action:\n"
        "      drop: true\n"
        "      also_nope: 2\n",
        encoding="utf-8",
    )

    result = CliRunner().invoke(main, ["config", "show"])

    assert result.exit_code == 0
    assert "nope" not in result.output
    assert "also_nope" not in result.output
    assert "path" in result.output
    assert "drop" in result.output


@pytest.mark.parametrize("lens_paths_value", ["5", "true"])
def test_show_reports_a_malformed_lens_paths_cleanly(cfg_home: Path, lens_paths_value: str) -> None:
    (cfg_home / ".lgtmaybe.yml").write_text(f"lens_paths: {lens_paths_value}\n", encoding="utf-8")

    result = CliRunner().invoke(main, ["config", "show"])

    assert result.exit_code != 0
    assert "Traceback" not in result.output
    assert "lens_paths" in result.output


def test_show_reports_a_malformed_extra_lenses_cleanly(cfg_home: Path) -> None:
    (cfg_home / ".lgtmaybe.yml").write_text(
        "extra_lenses: 5\nlens_paths: [pack:design]\n", encoding="utf-8"
    )

    result = CliRunner().invoke(main, ["config", "show"])

    assert result.exit_code != 0
    assert "Traceback" not in result.output
    assert "extra_lenses" in result.output


def test_show_reports_an_unknown_pack_cleanly(cfg_home: Path) -> None:
    (cfg_home / ".lgtmaybe.yml").write_text("lens_paths:\n  - pack:nope\n", encoding="utf-8")

    result = CliRunner().invoke(main, ["config", "show"])

    assert result.exit_code != 0
    assert "unknown lens pack" in result.output
    assert "Traceback" not in result.output


def test_show_renders_a_multiline_string_on_one_line(cfg_home: Path) -> None:
    (cfg_home / ".lgtmaybe.yml").write_text(
        'summary_template: "first\\nsecond"\n', encoding="utf-8"
    )

    result = CliRunner().invoke(main, ["config", "show"])

    assert result.exit_code == 0
    assert 'summary_template: "first\\nsecond"  # repo .lgtmaybe.yml' in result.output


def test_get_prints_value(cfg_home: Path) -> None:
    runner = CliRunner()
    runner.invoke(main, ["config", "set", "provider", "ollama"])

    result = runner.invoke(main, ["config", "get", "provider"])
    assert result.exit_code == 0
    assert result.output.strip() == "ollama"


def test_path_prints_location(cfg_home: Path) -> None:
    result = CliRunner().invoke(main, ["config", "path"])
    assert result.exit_code == 0
    assert str(cfg_home / "lgtmaybe" / "config.yml") in result.output


def test_set_api_key_is_refused(cfg_home: Path) -> None:
    result = CliRunner().invoke(main, ["config", "set", "api_key", "sk-secret"])
    assert result.exit_code != 0
    assert "environment" in result.output


def test_set_unknown_key_is_refused(cfg_home: Path) -> None:
    result = CliRunner().invoke(main, ["config", "set", "nope", "x"])
    assert result.exit_code != 0
    assert "unknown config key" in result.output


def test_set_unknown_key_suggests_the_closest_match(cfg_home: Path) -> None:
    result = CliRunner().invoke(main, ["config", "set", "modle", "x"])
    assert result.exit_code != 0
    assert "unknown config key" in result.output
    assert "did you mean 'model'" in result.output


def test_get_unknown_key_is_refused(cfg_home: Path) -> None:
    result = CliRunner().invoke(main, ["config", "get", "nope"])
    assert result.exit_code != 0
    assert "unknown config key" in result.output
    assert "https://lgtmaybe.coles.codes/reference/config/" in result.output
    assert "valid keys:" not in result.output


def test_set_advanced_key_notes_it_and_links_the_reference(cfg_home: Path) -> None:
    result = CliRunner().invoke(main, ["config", "set", "max_concurrency", "4"])

    assert result.exit_code == 0, result.output
    assert "max_concurrency = 4" in result.output
    assert "advanced" in result.output
    assert "https://lgtmaybe.coles.codes/reference/config/" in result.output


def test_set_everyday_key_has_no_advanced_note(cfg_home: Path) -> None:
    result = CliRunner().invoke(main, ["config", "set", "provider", "ollama"])

    assert result.exit_code == 0, result.output
    assert result.output.strip() == "provider = ollama"


def test_a_failed_advanced_set_prints_no_advanced_note(cfg_home: Path) -> None:
    result = CliRunner().invoke(main, ["config", "set", "max_concurrency", "notanint"])

    assert result.exit_code != 0
    assert "note:" not in result.output


def test_set_structured_key_points_at_the_yaml_guide(cfg_home: Path) -> None:
    result = CliRunner().invoke(main, ["config", "set", "categories", "security"])

    assert result.exit_code != 0
    assert ".lgtmaybe.yml" in result.output
    assert "https://lgtmaybe.coles.codes/how-to/configure-lgtmaybe-yml/" in result.output


# --- `config init`: detect, offer, suggest, verify, write -------------------
#
# Detection and the model call are both replaced: `detect.detect` /
# `detect.ollama_models` with canned answers, and the provider FACTORY with a
# fake client, so the real credential resolver still runs (its "how to auth"
# message is the one init must show) but nothing reaches the network.


class _Client:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls: list[str] = []

    def complete(self, messages: list[dict[str, str]], model: str, **_opts: object) -> object:
        self.calls.append(model)
        if self.error is not None:
            raise self.error
        return ProviderResult(text="ok", input_tokens=5, output_tokens=1)


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> _Client:
    fake = _Client()
    monkeypatch.setattr(cli_module, "build_provider", lambda *_a, **_k: fake)
    return fake


def _detected(monkeypatch: pytest.MonkeyPatch, *found: detect.Detection) -> None:
    monkeypatch.setattr(detect, "detect", lambda: list(found))
    monkeypatch.setattr(detect, "ollama_models", lambda _base: None)


def _written() -> dict[str, object]:
    from lgtmaybe.config import store

    return store.load()


def test_init_with_running_ollama_takes_two_keypresses(
    cfg_home: Path, monkeypatch: pytest.MonkeyPatch, client: _Client
) -> None:
    """FEATURES.md P0-2 acceptance: confirm the provider, accept the model."""
    _detected(
        monkeypatch,
        detect.Detection(
            Provider.ollama,
            "ollama running at http://localhost:11434 (2 models pulled)",
            models=("gemma4:e4b", "qwen3.6:27b"),
            api_base="http://localhost:11434",
        ),
    )

    result = CliRunner().invoke(main, ["config", "init"], input="\n\n")

    assert result.exit_code == 0, result.output
    assert _written() == {"provider": "ollama", "model": "qwen3.6:27b"}
    assert client.calls == ["qwen3.6:27b"]
    assert str(cfg_home / "lgtmaybe" / "config.yml") in result.output
    assert result.output.strip().splitlines()[-1].endswith("lgtmaybe review")


def test_init_offers_a_detected_api_key_and_suggests_a_current_model(
    cfg_home: Path, monkeypatch: pytest.MonkeyPatch, client: _Client
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-value")
    _detected(monkeypatch, detect.Detection(Provider.anthropic, "ANTHROPIC_API_KEY"))

    result = CliRunner().invoke(main, ["config", "init"], input="\n\n")

    assert result.exit_code == 0, result.output
    assert "Found ANTHROPIC_API_KEY - use anthropic?" in result.output
    assert _written() == {"provider": "anthropic", "model": "claude-sonnet-4-6"}


def test_init_never_persists_the_api_key(
    cfg_home: Path, monkeypatch: pytest.MonkeyPatch, client: _Client
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-value")
    _detected(monkeypatch, detect.Detection(Provider.anthropic, "ANTHROPIC_API_KEY"))

    CliRunner().invoke(main, ["config", "init"], input="\n\n")

    text = (cfg_home / "lgtmaybe" / "config.yml").read_text(encoding="utf-8")
    assert "sk-ant-test-value" not in text
    assert "api_key" not in text


def test_init_wrong_key_fails_now_and_writes_nothing(
    cfg_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A bad key fails during init, not minutes into the first review."""
    monkeypatch.setenv("OPENAI_API_KEY", "sk-wrong")
    _detected(monkeypatch, detect.Detection(Provider.openai, "OPENAI_API_KEY"))
    failing = _Client(error=RuntimeError("AuthenticationError: Incorrect API key provided"))
    monkeypatch.setattr(cli_module, "build_provider", lambda *_a, **_k: failing)

    result = CliRunner().invoke(main, ["config", "init"], input="\n\n")

    assert result.exit_code != 0
    assert "Incorrect API key provided" in result.output
    assert "--no-verify" in result.output
    assert not (cfg_home / "lgtmaybe" / "config.yml").exists()


def test_init_missing_credentials_shows_the_resolvers_auth_message(
    cfg_home: Path, monkeypatch: pytest.MonkeyPatch, client: _Client
) -> None:
    """The "how to auth" text is the credential resolver's own, word for word,
    so init and review can never give different advice."""
    from lgtmaybe.providers.credentials import resolve_credentials

    with pytest.raises(ValueError) as expected:
        resolve_credentials(Provider.openai)
    _detected(monkeypatch)

    result = CliRunner().invoke(main, ["config", "init"], input="openai\n\n")

    assert result.exit_code != 0
    assert str(expected.value) in result.output.replace("\n", " ")
    assert client.calls == []
    assert not (cfg_home / "lgtmaybe" / "config.yml").exists()


def test_init_no_verify_writes_without_a_model_call(
    cfg_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _refuse(*_a: object, **_k: object) -> None:
        raise AssertionError("--no-verify must not build a provider")

    monkeypatch.setattr(cli_module, "build_provider", _refuse)
    _detected(monkeypatch)

    result = CliRunner().invoke(main, ["config", "init", "--no-verify"], input="openai\ngpt-5.5\n")

    assert result.exit_code == 0, result.output
    assert _written() == {"provider": "openai", "model": "gpt-5.5"}


def test_init_rejects_an_unknown_provider_and_asks_again(
    cfg_home: Path, monkeypatch: pytest.MonkeyPatch, client: _Client
) -> None:
    _detected(monkeypatch)

    result = CliRunner().invoke(main, ["config", "init", "--no-verify"], input="llama\nopenai\n\n")

    assert result.exit_code == 0, result.output
    assert "unknown provider 'llama'" in result.output
    assert _written()["provider"] == "openai"


def test_init_accepts_a_provider_by_number(
    cfg_home: Path, monkeypatch: pytest.MonkeyPatch, client: _Client
) -> None:
    _detected(monkeypatch)
    number = list(Provider).index(Provider.vertex) + 1

    result = CliRunner().invoke(main, ["config", "init", "--no-verify"], input=f"{number}\n\n")

    assert result.exit_code == 0, result.output
    assert f"{number}. vertex" in result.output
    assert _written() == {"provider": "vertex", "model": "gemini-3.8-flash"}


def test_init_declining_the_detection_offers_the_full_list(
    cfg_home: Path, monkeypatch: pytest.MonkeyPatch, client: _Client
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    _detected(monkeypatch, detect.Detection(Provider.openai, "OPENAI_API_KEY"))

    result = CliRunner().invoke(main, ["config", "init", "--no-verify"], input="n\nopenrouter\n\n")

    assert result.exit_code == 0, result.output
    assert _written()["provider"] == "openrouter"


def test_init_wizard_writes_file(cfg_home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An undetected ollama on another host: the base is asked for and kept."""
    _detected(monkeypatch)
    probed: list[str] = []

    def _models(base: str) -> tuple[str, ...]:
        probed.append(base)
        return ("qwen3:27b",)

    monkeypatch.setattr(detect, "ollama_models", _models)

    result = CliRunner().invoke(
        main, ["config", "init", "--no-verify"], input="ollama\nhttp://gpu-box:11434\n\n"
    )
    assert result.exit_code == 0, result.output

    from lgtmaybe.config import store

    assert probed == ["http://gpu-box:11434"]
    assert store.get_key("provider") == "ollama"
    assert store.get_key("model") == "qwen3:27b"
    assert store.get_key("api_base") == "http://gpu-box:11434"


def test_init_azure_asks_for_the_endpoint_and_deployment(
    cfg_home: Path, monkeypatch: pytest.MonkeyPatch, client: _Client
) -> None:
    """No model is guessed for a provider whose model is a name the user chose."""
    _detected(monkeypatch)

    result = CliRunner().invoke(
        main,
        ["config", "init", "--no-verify"],
        input="azure\nhttps://res.openai.azure.com\nmy-deployment\n",
    )

    assert result.exit_code == 0, result.output
    assert _written() == {
        "provider": "azure",
        "model": "my-deployment",
        "api_base": "https://res.openai.azure.com",
    }


def test_init_drops_a_stale_api_base_when_the_new_provider_needs_none(
    cfg_home: Path, monkeypatch: pytest.MonkeyPatch, client: _Client
) -> None:
    """A base kept from an earlier setup would be sent to the new provider."""
    from lgtmaybe.config import store

    store.save({"provider": "ollama", "model": "q", "api_base": "http://gpu-box:11434"})
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    _detected(monkeypatch, detect.Detection(Provider.anthropic, "ANTHROPIC_API_KEY"))

    result = CliRunner().invoke(main, ["config", "init"], input="\n\n")

    assert result.exit_code == 0, result.output
    assert _written() == {"provider": "anthropic", "model": "claude-sonnet-4-6"}


def test_init_verification_treats_truncation_as_success(
    cfg_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A reasoning model may spend the whole tiny budget thinking: it still answered."""
    from lgtmaybe.core.ports import ProviderTruncated

    truncating = _Client(error=ProviderTruncated("ran out of output tokens"))
    monkeypatch.setattr(cli_module, "build_provider", lambda *_a, **_k: truncating)
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    _detected(monkeypatch, detect.Detection(Provider.openai, "OPENAI_API_KEY"))

    result = CliRunner().invoke(main, ["config", "init"], input="\n\n")

    assert result.exit_code == 0, result.output
    assert "OK: the model answered." in result.output
    assert _written() == {"provider": "openai", "model": "gpt-5.5"}


def test_init_azure_with_the_endpoint_in_the_environment_skips_the_prompt(
    cfg_home: Path, monkeypatch: pytest.MonkeyPatch, client: _Client
) -> None:
    """The resolver reads AZURE_API_BASE itself, so init neither asks nor stores it."""
    monkeypatch.setenv("AZURE_API_BASE", "https://res.openai.azure.com")
    _detected(monkeypatch)

    result = CliRunner().invoke(
        main, ["config", "init", "--no-verify"], input="azure\nmy-deployment\n"
    )

    assert result.exit_code == 0, result.output
    assert "endpoint" not in result.output
    assert _written() == {"provider": "azure", "model": "my-deployment"}


def test_init_for_the_same_provider_keeps_a_configured_api_base(
    cfg_home: Path, monkeypatch: pytest.MonkeyPatch, client: _Client
) -> None:
    """Re-running init for ollama with a local server also running must not
    drop a previously configured remote endpoint."""
    from lgtmaybe.config import store

    store.save({"provider": "ollama", "model": "old", "api_base": "http://gpu-box:11434"})
    _detected(
        monkeypatch,
        detect.Detection(
            Provider.ollama,
            "ollama running at http://localhost:11434 (1 model pulled)",
            models=("qwen3.6:27b",),
            api_base="http://localhost:11434",
        ),
    )

    result = CliRunner().invoke(main, ["config", "init"], input="\n\n")

    assert result.exit_code == 0, result.output
    assert _written()["api_base"] == "http://gpu-box:11434"
