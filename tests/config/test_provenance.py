"""Grouped config keys reach provenance the same way they reach a review.

`docs/reference/config.md` promises a setting can be written flat at the top
level or under its group, and both forms load the same config. `doctor` reports
what a review would read, so a nested group must be expanded into its members
here too, and the one shape both forms cannot express (a member given twice)
must be reported rather than guessed.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from click.testing import CliRunner

import lgtmaybe.cli as cli_module
import lgtmaybe.cli.commands as cli_commands
from lgtmaybe.cli import main
from lgtmaybe.config import detect, provenance, store
from lgtmaybe.config.loader import load_config
from lgtmaybe.core.models import Severity


@pytest.fixture
def home(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    return tmp_path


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


@pytest.fixture
def ollama_up(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(detect, "ollama_models", lambda _base: ("qwen3.6:27b",))


def _configured(home: Path) -> None:
    store.save({"provider": "ollama", "model": "qwen3.6:27b"}, home / "lgtmaybe" / "config.yml")


def test_a_nested_group_member_is_reported_with_its_layer(
    tmp_path: Path, home: Path, no_model_call: None, ollama_up: None
) -> None:
    _configured(home)
    (tmp_path / ".lgtmaybe.yml").write_text("request:\n  timeout: 30\n", encoding="utf-8")

    result = CliRunner().invoke(main, ["doctor"])

    assert "timeout: 30 (repo config)" in result.output


def test_a_group_and_a_flat_member_of_it_merge_across_layers(
    tmp_path: Path, home: Path, no_model_call: None, ollama_up: None
) -> None:
    """What `load_config` produces: the members survive, each from its own layer."""
    store.save(
        {"provider": "ollama", "model": "qwen3.6:27b", "request": {"timeout": 30}},
        home / "lgtmaybe" / "config.yml",
    )
    (tmp_path / ".lgtmaybe.yml").write_text("temperature: 0.5\n", encoding="utf-8")

    result = CliRunner().invoke(main, ["doctor"])

    assert "timeout: 30 (user config)" in result.output
    assert "temperature: 0.5 (repo config)" in result.output


def test_a_member_given_both_ways_is_reported_not_guessed(
    tmp_path: Path, home: Path, no_model_call: None
) -> None:
    _configured(home)
    (tmp_path / ".lgtmaybe.yml").write_text(
        "timeout: 3\nrequest:\n  timeout: 9\n", encoding="utf-8"
    )

    result = CliRunner().invoke(main, ["doctor"])

    assert result.exit_code == 1
    assert "timeout" in result.output
    assert "request" in result.output
    assert "Traceback" not in result.output


def test_an_unknown_group_subkey_is_not_a_field_to_report(tmp_path: Path) -> None:
    """Provenance reports fields. `load_config` is what rejects the stray key."""
    repo = tmp_path / ".lgtmaybe.yml"
    repo.write_text("request:\n  timeout: 30\n  nope: 1\n", encoding="utf-8")

    resolved = provenance.resolve(config_path=repo)

    assert "nope" not in resolved
    assert resolved["timeout"] == (30, provenance.REPO_LAYER)


def test_a_group_that_is_not_a_mapping_is_left_to_validation(tmp_path: Path) -> None:
    repo = tmp_path / ".lgtmaybe.yml"
    repo.write_text("request: 5\n", encoding="utf-8")

    resolved = provenance.resolve(config_path=repo)

    assert resolved["timeout"][1] == provenance.DEFAULT_LAYER


def test_an_unreadable_config_file_is_reported(tmp_path: Path) -> None:
    """A directory where a file belongs: the reader's OSError becomes a ValueError
    naming the file, not a traceback."""
    with pytest.raises(ValueError, match="could not read YAML file"):
        provenance.resolve(config_path=tmp_path)


def test_a_prototype_stage_raises_the_reported_floor(tmp_path: Path) -> None:
    """`ReviewConfig._apply_project_stage` moves an unset default, so the report
    must say `medium` or it describes a config the review does not run."""
    repo = tmp_path / ".lgtmaybe.yml"
    repo.write_text("project:\n  stage: prototype\n", encoding="utf-8")

    resolved = provenance.resolve(config_path=repo)

    assert resolved["min_severity"] == (Severity.medium, provenance.DEFAULT_LAYER)
    loaded = load_config(config_path=repo, provider="ollama", model="m")
    assert loaded.min_severity == Severity.medium


def test_a_floor_a_layer_set_survives_the_stage(tmp_path: Path) -> None:
    repo = tmp_path / ".lgtmaybe.yml"
    repo.write_text("project:\n  stage: prototype\nmin_severity: high\n", encoding="utf-8")

    resolved = provenance.resolve(config_path=repo)

    assert resolved["min_severity"] == (Severity.high, provenance.REPO_LAYER)


def test_lens_paths_packs_reach_extra_lenses(tmp_path: Path) -> None:
    """`lens_paths` is a loader directive, not a field, but it feeds
    `extra_lenses`: provenance must resolve it the way `load_config` does."""
    repo = tmp_path / ".lgtmaybe.yml"
    repo.write_text("lens_paths:\n  - pack:design\n", encoding="utf-8")

    resolved = provenance.resolve(config_path=repo)

    value, layer = resolved["extra_lenses"]
    assert layer == provenance.REPO_LAYER
    loaded = load_config(config_path=repo, provider="ollama", model="m")
    assert [lens["id"] for lens in value] == [lens.id for lens in loaded.extra_lenses]
    assert "errors-out-of-existence" in {lens["id"] for lens in value}


def test_inline_and_pack_lenses_merge_across_layers(tmp_path: Path, home: Path) -> None:
    """The base `extra_lenses` survives the merge; the pack lenses append to it,
    and the merged list is attributed to the highest-precedence layer that
    contributed (the repo here, which supplies `lens_paths`)."""
    user = home / "lgtmaybe" / "config.yml"
    store.save(
        {"extra_lenses": [{"id": "inline-lens", "instructions": "Flag everything."}]},
        user,
    )
    repo = tmp_path / ".lgtmaybe.yml"
    repo.write_text("lens_paths:\n  - pack:frontend\n", encoding="utf-8")

    resolved = provenance.resolve(config_path=repo, user_config_path=user)

    value, layer = resolved["extra_lenses"]
    assert layer == provenance.REPO_LAYER
    assert [lens["id"] for lens in value][0] == "inline-lens"
    loaded = load_config(config_path=repo, user_config_path=user, provider="ollama", model="m")
    assert [lens["id"] for lens in value] == [lens.id for lens in loaded.extra_lenses]


def test_the_merge_is_attributed_to_the_highest_precedence_contributor(
    tmp_path: Path, home: Path
) -> None:
    """The reverse direction: the user supplies `lens_paths`, the repo supplies
    `extra_lenses`. The repo entry is in effect, so the repo layer is reported."""
    user = home / "lgtmaybe" / "config.yml"
    store.save({"lens_paths": ["pack:frontend"]}, user)
    repo = tmp_path / ".lgtmaybe.yml"
    repo.write_text(
        "extra_lenses:\n  - id: repo-lens\n    instructions: Flag everything.\n",
        encoding="utf-8",
    )

    resolved = provenance.resolve(config_path=repo, user_config_path=user)

    value, layer = resolved["extra_lenses"]
    assert layer == provenance.REPO_LAYER
    assert [lens["id"] for lens in value][0] == "repo-lens"
    loaded = load_config(config_path=repo, user_config_path=user, provider="ollama", model="m")
    assert [lens["id"] for lens in value] == [lens.id for lens in loaded.extra_lenses]


def test_a_malformed_lens_paths_is_a_reported_error(tmp_path: Path) -> None:
    repo = tmp_path / ".lgtmaybe.yml"
    repo.write_text("lens_paths: 5\n", encoding="utf-8")

    with pytest.raises(ValueError, match="lens_paths must be"):
        provenance.resolve(config_path=repo)


def test_a_malformed_extra_lenses_base_is_a_reported_error(tmp_path: Path) -> None:
    repo = tmp_path / ".lgtmaybe.yml"
    repo.write_text("extra_lenses: 5\nlens_paths: [pack:design]\n", encoding="utf-8")

    with pytest.raises(ValueError, match="extra_lenses"):
        provenance.resolve(config_path=repo)


def test_null_extra_lenses_with_a_pack_still_resolves(tmp_path: Path) -> None:
    """An empty `extra_lenses:` key plus a pack is valid to load_config."""
    repo = tmp_path / ".lgtmaybe.yml"
    repo.write_text("extra_lenses:\nlens_paths:\n  - pack:design\n", encoding="utf-8")

    resolved = provenance.resolve(config_path=repo)

    value, _layer = resolved["extra_lenses"]
    loaded = load_config(config_path=repo, provider="ollama", model="m")
    assert [lens["id"] for lens in value] == [lens.id for lens in loaded.extra_lenses]


def test_an_unknown_pack_is_reported_not_guessed(tmp_path: Path) -> None:
    repo = tmp_path / ".lgtmaybe.yml"
    repo.write_text("lens_paths:\n  - pack:nope\n", encoding="utf-8")

    with pytest.raises(ValueError, match="unknown lens pack"):
        provenance.resolve(config_path=repo)
