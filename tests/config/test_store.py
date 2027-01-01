"""User-level config store: set/get round-trips, coercion, and refusals."""

from __future__ import annotations

from pathlib import Path

import pytest

from lgtmaybe.config import store
from lgtmaybe.core.models import ReviewConfig


@pytest.fixture
def cfg_home(monkeypatch, tmp_path: Path) -> Path:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    return tmp_path


def test_user_config_path_honours_xdg(cfg_home: Path) -> None:
    assert store.user_config_path() == cfg_home / "lgtmaybe" / "config.yml"


def test_set_then_get_round_trips(cfg_home: Path) -> None:
    store.set_key("provider", "ollama")
    store.set_key("model", "qwen3:27b")

    assert store.get_key("provider") == "ollama"
    assert store.get_key("model") == "qwen3:27b"


def test_store_roundtrips_non_latin_values_as_utf8(tmp_path: Path) -> None:
    path = tmp_path / "config.yml"

    store.save({"model": "模型-Привет-👍"}, path)

    assert store.load(path)["model"] == "模型-Привет-👍"
    assert path.read_bytes().decode("utf-8")


def test_set_coerces_to_field_type(cfg_home: Path) -> None:
    store.set_key("max_files", "25")

    assert store.get_key("max_files") == 25  # int, not "25"


def test_set_fail_on_round_trips(cfg_home: Path) -> None:
    # A nullable-Severity field coerces the string to the enum's plain value.
    store.set_key("fail_on", "high")

    assert store.get_key("fail_on") == "high"


def test_language_round_trips(cfg_home: Path) -> None:
    store.set_key("language", "Japanese")

    assert store.get_key("language") == "Japanese"


def test_set_validates_enum_value(cfg_home: Path) -> None:
    with pytest.raises(ValueError):
        store.set_key("provider", "not-a-provider")


def test_set_rejects_api_key_with_guidance(cfg_home: Path) -> None:
    with pytest.raises(ValueError, match="environment"):
        store.set_key("api_key", "sk-secret")


def test_set_rejects_unknown_key(cfg_home: Path) -> None:
    with pytest.raises(ValueError, match="unknown config key"):
        store.set_key("favourite_colour", "blue")


def test_unknown_key_suggests_the_closest_match(cfg_home: Path) -> None:
    with pytest.raises(ValueError) as excinfo:
        store.set_key("modle", "x")

    message = str(excinfo.value)
    assert "unknown config key" in message
    assert "did you mean 'model'" in message


def test_suggestion_ignores_case(cfg_home: Path) -> None:
    with pytest.raises(ValueError, match="did you mean 'model'"):
        store.set_key("MODEL", "x")


@pytest.mark.parametrize("probe", ["zzzzqqxx", "request"])
def test_unknown_key_without_a_close_match_points_at_the_reference(
    cfg_home: Path, probe: str
) -> None:
    with pytest.raises(ValueError) as excinfo:
        store.set_key(probe, "x")

    message = str(excinfo.value)
    assert "unknown config key" in message
    assert "https://lgtmaybe.coles.codes/reference/config/" in message
    assert "valid keys:" not in message


def test_everyday_keys_are_exactly_the_curated_list() -> None:
    assert store.EVERYDAY_KEYS == {
        "provider",
        "model",
        "api_base",
        "preset",
        "min_severity",
        "max_files",
        "timeout",
        "temperature",
        "reflect",
        "min_confidence",
    }
    assert store.EVERYDAY_KEYS <= set(ReviewConfig.flat_fields())


def test_is_advanced_separates_everyday_from_advanced_from_unknown() -> None:
    assert store.is_advanced("model") is False
    assert store.is_advanced("max_concurrency") is True
    assert store.is_advanced("nope") is False
    assert store.is_advanced("api_key") is False


def test_load_absent_file_is_empty(cfg_home: Path) -> None:
    assert store.load() == {}


@pytest.mark.parametrize(
    ("key", "value"),
    [("max_concurrency", "0"), ("min_confidence", "11"), ("max_review_seconds", "-5")],
)
def test_set_rejects_out_of_range_number_and_leaves_file_untouched(
    cfg_home: Path, key: str, value: str
) -> None:
    # An out-of-range value saved here would break every later review on load.
    store.set_key("model", "kept")

    with pytest.raises(ValueError, match=key):
        store.set_key(key, value)

    assert store.load() == {"model": "kept"}


def test_set_accepts_in_range_constrained_value(cfg_home: Path) -> None:
    store.set_key("max_concurrency", "4")

    assert store.get_key("max_concurrency") == 4


def test_set_error_names_key_and_value_without_pydantic_noise(cfg_home: Path) -> None:
    with pytest.raises(ValueError) as excinfo:
        store.set_key("min_severity", "bogus")

    assert store.load() == {}

    message = str(excinfo.value)
    assert message.startswith("invalid value 'bogus' for min_severity: ")
    assert "'critical'" in message  # the allowed values survive
    assert "pydantic" not in message


@pytest.mark.parametrize(
    "key",
    ["exclude_paths", "static_analysis", "extra_lenses", "categories", "finding_rules"],
)
def test_set_refuses_a_list_or_mapping_key_and_says_where_it_goes(cfg_home: Path, key: str) -> None:
    # One string cannot express these, so pydantic's "valid array" was a dead end.
    with pytest.raises(ValueError) as excinfo:
        store.set_key(key, "docs/**")

    message = str(excinfo.value)
    assert f"{key} holds a list or mapping" in message
    assert str(store.user_config_path()) in message
    assert ".lgtmaybe.yml" in message
    assert "https://lgtmaybe.coles.codes/how-to/configure-lgtmaybe-yml/" in message


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("provider", "ollama"),
        ("model", "qwen3:27b"),
        ("api_base", "http://localhost:11434"),
        ("preset", "full"),
        ("min_severity", "medium"),
        ("max_files", "25"),
        ("timeout", "45"),
        ("temperature", "0.5"),
        ("reflect", "false"),
        ("min_confidence", "3"),
    ],
)
def test_every_everyday_key_round_trips(cfg_home: Path, key: str, value: str) -> None:
    coerced = store.set_key(key, value)

    assert store.get_key(key) == coerced


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("fallback_model", "gpt-5.5"),
        ("incremental", "true"),
        ("reasoning_effort", "high"),
        ("retry_raised_ceiling", "false"),
    ],
)
def test_sample_advanced_keys_round_trip(cfg_home: Path, key: str, value: str) -> None:
    coerced = store.set_key(key, value)

    assert store.get_key(key) == coerced


def test_set_key_rejects_a_value_a_field_validator_refuses(cfg_home: Path) -> None:
    """`timeout: 0` passes the TypeAdapter but fails RequestConfig's validator;
    saving it would break every later run."""
    with pytest.raises(ValueError, match="positive"):
        store.set_key("timeout", "0")

    assert store.get_key("timeout") is None


def test_a_corrupt_config_raises_a_value_error_without_the_source_lines(tmp_path: Path) -> None:
    """`config get`/`set`/`init` catch ValueError; PyYAML's raw error would both
    escape as a traceback and echo the offending line (which may hold a secret)."""
    path = tmp_path / "config.yml"
    path.write_text(
        "provider: ollama\napi_key: sk-secret-value\nbroken: [unclosed\n", encoding="utf-8"
    )

    with pytest.raises(ValueError, match="could not parse YAML file") as raised:
        store.load(path)

    assert "sk-secret-value" not in str(raised.value)
    assert "line" in str(raised.value)


def test_config_get_reports_a_corrupt_file_cleanly(cfg_home: Path) -> None:
    from click.testing import CliRunner

    from lgtmaybe.cli import main

    store.user_config_path().parent.mkdir(parents=True, exist_ok=True)
    store.user_config_path().write_text(
        "provider: ollama\napi_key: sk-secret-value\nbroken: [unclosed\n", encoding="utf-8"
    )

    result = CliRunner().invoke(main, ["config", "get", "provider"])

    assert result.exit_code == 1
    assert "Traceback" not in result.output
    assert "sk-secret-value" not in result.output
