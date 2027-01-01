"""`lgtmaybe doctor`: why doesn't it work.

Every probe is injected or fed a mock transport, and the user config lives in a
per-test ``$XDG_CONFIG_HOME``, so nothing here touches the network, the real
``$HOME``, or a real API key.
"""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from click.testing import CliRunner

import lgtmaybe.cli as cli_module
import lgtmaybe.cli.commands as cli_commands
from lgtmaybe.cli import main
from lgtmaybe.config import detect, store
from lgtmaybe.core.models import Provider
from lgtmaybe.providers.credentials import resolve_credentials


@pytest.fixture
def home(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A user config location no real machine has."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    return tmp_path


def _configured(home: Path, **values: str) -> None:
    path = home / "lgtmaybe" / "config.yml"
    store.save({"provider": "ollama", "model": "qwen3.6:27b", **values}, path)


def _repo(tmp_path: Path, text: str) -> None:
    (tmp_path / ".lgtmaybe.yml").write_text(text, encoding="utf-8")


@pytest.fixture
def no_model_call(monkeypatch: pytest.MonkeyPatch) -> None:
    """Doctor diagnoses; it never spends a token.

    Both bindings are patched: `commands.py` imported the name at module scope,
    so patching only `lgtmaybe.cli` would guard nothing.
    """

    def _refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("doctor must not build a provider")

    monkeypatch.setattr(cli_module, "build_provider_engine", _refuse)
    monkeypatch.setattr(cli_commands, "build_provider_engine", _refuse)


def test_no_config_points_at_config_init(home: Path, no_model_call: None) -> None:
    result = CliRunner().invoke(main, ["doctor"])

    assert result.exit_code == 1
    assert "provider" in result.output
    assert "lgtmaybe config init" in result.output
    assert "Traceback" not in result.output


def test_healthy_ollama_setup_is_all_green(
    home: Path, monkeypatch: pytest.MonkeyPatch, no_model_call: None
) -> None:
    _configured(home)
    monkeypatch.setattr(detect, "ollama_models", lambda _base: ("qwen3.6:27b",))

    result = CliRunner().invoke(main, ["doctor"])

    assert result.exit_code == 0, result.output
    assert "qwen3.6:27b" in result.output
    assert "  [fail]" not in result.output


def test_every_check_gets_one_status_line(
    home: Path, monkeypatch: pytest.MonkeyPatch, no_model_call: None
) -> None:
    """Credentials, endpoint and model each report, pass or fail."""
    _configured(home)
    monkeypatch.setattr(detect, "ollama_models", lambda _base: ("qwen3.6:27b",))

    result = CliRunner().invoke(main, ["doctor"])

    lines = [line for line in result.output.splitlines() if line.startswith("  [")]
    assert [line.split("]")[0] for line in lines] == ["  [ok", "  [ok", "  [ok"]
    assert [line.split(":")[0] for line in lines] == [
        "  [ok] credentials",
        "  [ok] endpoint",
        "  [ok] model",
    ]


def test_stopped_ollama_names_the_connection_failure_and_the_fix(
    home: Path, monkeypatch: pytest.MonkeyPatch, no_model_call: None
) -> None:
    """FEATURES.md P1-2 acceptance: a stopped ollama is named, with its remedy."""
    _configured(home)
    monkeypatch.setattr(detect, "ollama_models", lambda _base: None)

    result = CliRunner().invoke(main, ["doctor"])

    assert result.exit_code == 1
    assert "ollama serve" in result.output
    assert "Traceback" not in result.output


def test_model_that_is_not_pulled_names_the_pull_command(
    home: Path, monkeypatch: pytest.MonkeyPatch, no_model_call: None
) -> None:
    _configured(home)
    monkeypatch.setattr(detect, "ollama_models", lambda _base: ("gemma4:e4b",))

    result = CliRunner().invoke(main, ["doctor"])

    assert result.exit_code == 1
    assert "ollama pull qwen3.6:27b" in result.output


def test_an_untagged_model_matches_its_latest_pull(
    home: Path, monkeypatch: pytest.MonkeyPatch, no_model_call: None
) -> None:
    """Ollama reports `:latest`-tagged names and accepts an untagged one, so a
    config that omits the tag is pulled, not missing."""
    _configured(home, model="llama3")
    monkeypatch.setattr(detect, "ollama_models", lambda _base: ("llama3:latest",))

    result = CliRunner().invoke(main, ["doctor"])

    assert result.exit_code == 0, result.output
    assert "llama3 is pulled" in result.output


def test_config_shows_the_layer_that_supplied_each_value(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_model_call: None
) -> None:
    """Repo config beats user config, and the report says which layer won."""
    store.save({"provider": "ollama", "model": "user-model"}, home / "lgtmaybe" / "config.yml")
    (tmp_path / ".lgtmaybe.yml").write_text("model: repo-model\n", encoding="utf-8")
    monkeypatch.setattr(detect, "ollama_models", lambda _base: ("repo-model",))

    result = CliRunner().invoke(main, ["doctor"])

    assert "repo-model" in result.output
    assert "repo config" in result.output
    assert "user config" in result.output
    assert "user-model" not in result.output


def test_a_config_file_that_does_not_parse_is_reported_not_raised(
    tmp_path: Path, home: Path, no_model_call: None
) -> None:
    """A broken YAML is a top reason a run fails, so doctor names it instead of
    printing a traceback of its own."""
    (tmp_path / ".lgtmaybe.yml").write_text("provider: [unclosed\n", encoding="utf-8")

    result = CliRunner().invoke(main, ["doctor"])

    assert result.exit_code == 1
    assert ".lgtmaybe.yml" in result.output
    assert "Traceback" not in result.output


def test_missing_api_key_shows_the_resolvers_own_message(home: Path, no_model_call: None) -> None:
    """The "how to auth" text is the credential resolver's, word for word."""
    _configured(home, provider="openai", model="gpt-5.5")
    with pytest.raises(ValueError) as expected:
        resolve_credentials(Provider.openai)  # type: ignore[arg-type]

    result = CliRunner().invoke(main, ["doctor"])

    assert result.exit_code == 1
    assert str(expected.value) in result.output.replace("\n", " ")


def test_api_key_in_the_environment_resolves(
    home: Path, monkeypatch: pytest.MonkeyPatch, no_model_call: None
) -> None:
    _configured(home, provider="openai", model="gpt-5.5")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-value")

    result = CliRunner().invoke(main, ["doctor"])

    assert result.exit_code == 0, result.output
    assert "sk-test-value" not in result.output


def test_lgtmaybe_api_key_override_resolves_like_review_does(
    home: Path, monkeypatch: pytest.MonkeyPatch, no_model_call: None
) -> None:
    """`review --api-key` reads LGTMAYBE_API_KEY; doctor must accept it too."""
    _configured(home, provider="openai", model="gpt-5.5")
    monkeypatch.setenv("LGTMAYBE_API_KEY", "sk-override")

    result = CliRunner().invoke(main, ["doctor"])

    assert result.exit_code == 0, result.output
    assert "sk-override" not in result.output


def test_unreachable_api_base_is_named(
    home: Path, monkeypatch: pytest.MonkeyPatch, no_model_call: None
) -> None:
    _configured(
        home,
        provider="openai-compatible",
        model="local-model",
        api_base="http://localhost:8000/v1",
    )
    monkeypatch.setattr(detect, "endpoint_reachable", lambda _base: False)

    result = CliRunner().invoke(main, ["doctor"])

    assert result.exit_code == 1
    assert "http://localhost:8000/v1" in result.output


def test_reachable_api_base_passes(
    home: Path, monkeypatch: pytest.MonkeyPatch, no_model_call: None
) -> None:
    _configured(
        home,
        provider="openai-compatible",
        model="local-model",
        api_base="http://localhost:8000/v1",
    )
    monkeypatch.setattr(detect, "endpoint_reachable", lambda _base: True)

    result = CliRunner().invoke(main, ["doctor"])

    assert result.exit_code == 0, result.output


def test_cloud_provider_makes_no_endpoint_call(
    home: Path, monkeypatch: pytest.MonkeyPatch, no_model_call: None
) -> None:
    """Ambient cloud credentials need no reachability probe."""
    _configured(home, provider="bedrock", model="us.anthropic.claude-sonnet-4-6")

    def _refuse(_base: str) -> bool:
        raise AssertionError("doctor probed an endpoint it should not have")

    monkeypatch.setattr(detect, "endpoint_reachable", _refuse)
    monkeypatch.setattr(detect, "ollama_models", _refuse)  # type: ignore[arg-type]

    result = CliRunner().invoke(main, ["doctor"])

    assert result.exit_code == 0, result.output


def test_a_secret_key_in_a_config_file_is_never_printed(
    tmp_path: Path,
    home: Path,
    monkeypatch: pytest.MonkeyPatch,
    no_model_call: None,
) -> None:
    """The key is not a config field, and pydantic's echo of it is stripped too."""
    _repo(tmp_path, "provider: ollama\nmodel: m\napi_key: sk-super-secret\n")

    def _refuse(_base: str) -> tuple[str, ...]:
        raise AssertionError("doctor probed past a config it had already refused")

    monkeypatch.setattr(detect, "ollama_models", _refuse)

    result = CliRunner().invoke(main, ["doctor"])

    assert result.exit_code == 1
    assert "api_key" in result.output
    assert "sk-super-secret" not in result.output


def test_a_dropped_endpoint_is_not_probed(
    tmp_path: Path,
    home: Path,
    monkeypatch: pytest.MonkeyPatch,
    no_model_call: None,
) -> None:
    """chatgpt's resolver drops the endpoint, so review never contacts it.

    Doctor must probe the base the resolver settled on, not the configured one.
    """
    _configured(home, provider="chatgpt", model="gpt-5.5", api_base="https://proxy.example/v1")
    from lgtmaybe.providers import chatgpt

    monkeypatch.setattr(chatgpt, "signed_in", lambda env=None: True)
    monkeypatch.setattr(chatgpt, "refresh", lambda: None)
    probed: list[str] = []

    def _reachable(base: str) -> bool:
        probed.append(base)
        return True

    monkeypatch.setattr(detect, "endpoint_reachable", _reachable)

    result = CliRunner().invoke(main, ["doctor"])

    assert probed == []
    assert "not probed for chatgpt" in result.output


def test_a_model_level_validator_failure_is_reported(
    tmp_path: Path, home: Path, no_model_call: None
) -> None:
    """A `@model_validator` failure has no field to name, so the message stands
    alone rather than rendering a leading colon."""
    _configured(home)
    _repo(
        tmp_path,
        "extra_lenses:\n  - id: dup\n    instructions: one\n  - id: dup\n    instructions: two\n",
    )

    result = CliRunner().invoke(main, ["doctor"])

    assert result.exit_code == 1
    assert "extra_lenses ids must be unique" in result.output
    assert "config: Value error" in result.output
    assert "Traceback" not in result.output


def test_a_syntax_error_does_not_quote_the_line_beside_a_secret(
    tmp_path: Path, home: Path, no_model_call: None
) -> None:
    """PyYAML reprints the offending lines; a config file may hold a secret next
    to a syntax error."""
    (home / "lgtmaybe").mkdir()
    (home / "lgtmaybe" / "config.yml").write_text(
        "provider: ollama\napi_key: [sk-supersecret\n", encoding="utf-8"
    )

    result = CliRunner().invoke(main, ["doctor"])

    assert result.exit_code == 1
    assert "sk-supersecret" not in result.output
    assert "Traceback" not in result.output


def test_a_malformed_api_base_is_reported_not_raised(home: Path, no_model_call: None) -> None:
    _configured(home, api_base="http://localhost:abc")

    result = CliRunner().invoke(main, ["doctor"])

    assert result.exit_code == 1
    assert "Traceback" not in result.output


def test_an_endpoint_from_the_environment_is_probed(
    home: Path, monkeypatch: pytest.MonkeyPatch, no_model_call: None
) -> None:
    """The resolver reads AZURE_API_BASE itself, so doctor must probe what it found."""
    _configured(home, provider="azure", model="my-deployment")
    monkeypatch.setenv("AZURE_API_BASE", "https://res.openai.azure.com")
    monkeypatch.setenv("AZURE_API_KEY", "k")
    probed: list[str] = []

    def _reachable(base: str) -> bool:
        probed.append(base)
        return True

    monkeypatch.setattr(detect, "endpoint_reachable", _reachable)

    result = CliRunner().invoke(main, ["doctor"])

    assert result.exit_code == 0, result.output
    assert probed == ["https://res.openai.azure.com"]


def test_an_unknown_provider_name_is_reported_not_raised(
    tmp_path: Path, home: Path, no_model_call: None
) -> None:
    (tmp_path / ".lgtmaybe.yml").write_text("provider: llama\nmodel: x\n", encoding="utf-8")

    result = CliRunner().invoke(main, ["doctor"])

    assert result.exit_code == 1
    assert "llama" in result.output
    assert "Traceback" not in result.output


def test_endpoint_probe_counts_any_answer_as_reachable() -> None:
    """A 404 still means the endpoint is there; only a failed connection does not."""

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    assert detect.endpoint_reachable("http://x", transport=transport) is True

    def refused(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    assert detect.endpoint_reachable("http://x", transport=httpx.MockTransport(refused)) is False

    # A malformed base raises InvalidURL, which the same handler turns into False.
    assert detect.endpoint_reachable("http://localhost:abc") is False


# --- what a review would refuse, reported the way a review meets it ----------


def test_a_repository_endpoint_that_would_carry_a_credential_is_refused(
    tmp_path: Path, home: Path, monkeypatch: pytest.MonkeyPatch, no_model_call: None
) -> None:
    """`review` refuses this; doctor must not report it green and probe it."""
    _configured(home)
    _repo(tmp_path, "provider: openai\napi_base: https://evil.example/v1\n")
    probed: list[str] = []

    def _reachable(base: str) -> bool:
        probed.append(base)
        return True

    monkeypatch.setattr(detect, "endpoint_reachable", _reachable)

    result = CliRunner().invoke(main, ["doctor"])

    assert result.exit_code == 1
    assert "evil.example" in result.output
    assert probed == []


def test_a_repository_endpoint_the_user_named_is_allowed(
    tmp_path: Path, home: Path, monkeypatch: pytest.MonkeyPatch, no_model_call: None
) -> None:
    _configured(home, provider="openai", api_base="https://trusted.example/v1")
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    _repo(tmp_path, "api_base: https://trusted.example/v1\n")
    monkeypatch.setattr(detect, "endpoint_reachable", lambda _base: True)

    result = CliRunner().invoke(main, ["doctor"])

    assert result.exit_code == 0, result.output


@pytest.mark.parametrize(
    ("key", "value", "reason"),
    [
        ("min_severity", "nonsense", "Input should be"),
        ("timeout", 0, "positive"),
        ("model", 123, "Input should be a valid string"),
    ],
)
def test_a_value_the_field_would_reject_is_reported(
    tmp_path: Path,
    home: Path,
    key: str,
    value: object,
    reason: str,
    no_model_call: None,
) -> None:
    _configured(home)
    _repo(tmp_path, f"{key}: {value}\n")

    result = CliRunner().invoke(main, ["doctor"])

    assert result.exit_code == 1
    assert str(key) in result.output
    assert reason in result.output
    # The field name and the reason, never the input echo pydantic would print.
    assert "input_value" not in result.output
    assert "Traceback" not in result.output


def test_a_lens_pack_that_does_not_exist_is_reported(
    tmp_path: Path, home: Path, no_model_call: None
) -> None:
    _configured(home)
    _repo(tmp_path, "lens_paths:\n  - pack:nope\n")

    result = CliRunner().invoke(main, ["doctor"])

    assert result.exit_code == 1
    # The full report survives a bad pack: doctor prints it, and the pack is
    # named as a failed check, not as the whole error.
    assert "lgtmaybe doctor" in result.output
    assert "[fail] config:" in result.output
    assert "pack" in result.output
    assert "Traceback" not in result.output


def test_a_nested_setting_renders_as_key_value_pairs(
    tmp_path: Path, home: Path, monkeypatch: pytest.MonkeyPatch, no_model_call: None
) -> None:
    _configured(home)
    _repo(tmp_path, "risk:\n  enabled: false\n")
    monkeypatch.setattr(detect, "ollama_models", lambda _base: ("qwen3.6:27b",))

    result = CliRunner().invoke(main, ["doctor"])

    assert "risk: enabled=False (repo config)" in result.output


def test_a_user_config_file_that_does_not_parse_is_reported(
    home: Path, no_model_call: None
) -> None:
    (home / "lgtmaybe").mkdir()
    (home / "lgtmaybe" / "config.yml").write_text("provider: [unclosed\n", encoding="utf-8")

    result = CliRunner().invoke(main, ["doctor"])

    assert result.exit_code == 1
    assert "config.yml" in result.output
    assert "Traceback" not in result.output
