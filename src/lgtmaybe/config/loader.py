"""Load and merge config layers with CLI overrides into a ReviewConfig.

Precedence (highest to lowest):
  1. Explicit CLI / action inputs (only keys whose value is not None)
  2. Repo config file (.lgtmaybe.yml)
  3. User-level config (~/.config/lgtmaybe/config.yml), when a path is given
  4. ReviewConfig's own field defaults

There is deliberately no built-in provider or model. A guessed default (this
used to be ollama/llama3) fails for most users minutes into a run; when no
layer names both, loading raises ``ProviderNotConfigured`` up front instead.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from lgtmaybe.config import store
from lgtmaybe.core.models import ReviewConfig

# What the local CLI should do about a missing provider/model. Entrypoints with
# a different configuration surface (the Action's inputs, GitLab CI) swap this
# line for their own via ``ProviderNotConfigured.message``.
LOCAL_SETUP_HINT = "run `lgtmaybe config init`, or pass `--provider`/`--model`."


def format_validation_error(exc: ValidationError) -> str:
    """Field and reason only: pydantic's own text echoes the input value, and a
    config file may hold a key whose value must never reach output."""
    parts = []
    for error in exc.errors():
        where = ".".join(str(part) for part in error["loc"])
        # A model-level validator has no field to name, so the message stands alone.
        parts.append(f"{where}: {error['msg']}" if where else error["msg"])
    return "; ".join(parts)


class ProviderNotConfigured(ValueError):
    """No configuration layer named a provider, or named one without a model.

    A ``ValueError`` so the callers that already turn loader errors into a clean
    CLI error keep doing so; ``missing`` names the absent keys so an entrypoint
    can phrase its own remedy (``message``).
    """

    def __init__(self, missing: tuple[str, ...]) -> None:
        self.missing = missing
        super().__init__(self.message(LOCAL_SETUP_HINT))

    def message(self, remedy: str) -> str:
        """The two-line pointer: what is missing and how to fix it, then why."""
        what = "provider" if "provider" in self.missing else "model"
        return (
            f"No {what} configured - {remedy}\n"
            "lgtmaybe has no built-in default model; it no longer assumes ollama/llama3."
        )


# Curated lens packs shipped inside the package (src/lgtmaybe/lenses/<name>/).
# Referenced from `lens_paths` as `pack:<name>` so a pip-installed user can
# enable one by name — they have no repo-relative path to point at.
_BUNDLED_LENSES_DIR = Path(__file__).resolve().parent.parent / "lenses"
_PACK_SCHEME = "pack:"


def load_config(
    *,
    config_path: Path | None = None,
    user_config_path: Path | None = None,
    config_required: bool = False,
    vet_file_api_base: Callable[[ReviewConfig, object], None] | None = None,
    **cli_inputs: Any,
) -> ReviewConfig:
    """Return a ReviewConfig by merging configs and CLI inputs.

    Pass explicit CLI values as keyword arguments — only non-None values
    override lower-precedence layers.  Supply a ``config_path`` (repo file) and/or
    ``user_config_path`` (user-level file); the user layer sits below the repo.
    With ``config_required`` (a user-chosen ``--config`` path, not the default
    probe), a missing or non-mapping file raises instead of being ignored.
    With no provider or model from any layer, raises ``ProviderNotConfigured``.

    When the ``api_base`` in effect came from the ``config_path`` file,
    ``vet_file_api_base`` is called with the merged config and the user layer's
    ``api_base``, and raises to refuse it.
    """
    user_data: dict[str, Any] = {}

    if user_config_path is not None:
        try:
            user_data = store.load(user_config_path)
        except OSError as exc:
            raise ValueError(f"could not read YAML file {user_config_path}: {exc}") from exc
        except yaml.YAMLError as exc:
            raise ValueError(
                f"could not read YAML file {user_config_path}: {yaml_problem(exc)}"
            ) from exc

    merged = dict(user_data)
    file_data = load_file(config_path, required=config_required)
    merged.update(file_data)

    # CLI inputs win only when the caller actually supplied a value.
    for key, value in cli_inputs.items():
        if value is not None:
            merged[key] = value

    # `lens_paths` is a loader directive, not a ReviewConfig field: resolve the
    # referenced skill files into extra_lenses, then drop the key (the strict
    # ReviewConfig would otherwise reject it).
    lens_paths = merged.pop("lens_paths", None)
    if lens_paths:
        loaded = load_lenses(lens_paths)
        merged["extra_lenses"] = list(merged.get("extra_lenses") or []) + loaded

    missing = tuple(key for key in ("provider", "model") if not merged.get(key))
    if missing:
        raise ProviderNotConfigured(missing)

    try:
        cfg = ReviewConfig.model_validate(merged)
    except ValidationError as exc:
        raise ValueError(format_validation_error(exc)) from exc
    from_file = file_data.get("api_base") and not cli_inputs.get("api_base")
    if vet_file_api_base is not None and from_file:
        vet_file_api_base(cfg, user_data.get("api_base"))
    return cfg


def load_lenses(lens_paths: Any) -> list[dict[str, Any]]:
    """Load custom-lens definitions from skill files / directories.

    Each path is a YAML file (one lens, or a list of lenses) or a directory of
    ``*.yml`` / ``*.yaml`` lens files. Returns plain dicts — pydantic validates
    them as ``CustomLens`` when the ReviewConfig is built. Lens files are trusted
    config (committed to the repo), never PR-author content.
    """
    if isinstance(lens_paths, str):
        paths = [lens_paths]
    elif isinstance(lens_paths, (list, tuple)):
        paths = list(lens_paths)
    else:
        raise ValueError("lens_paths must be a path or a list of paths")
    lenses: list[dict[str, Any]] = []
    for raw_path in paths:
        path = _resolve_lens_path(raw_path)
        if path.is_dir():
            files = sorted(p for ext in ("*.yml", "*.yaml") for p in path.glob(ext))
        else:
            files = [path]
        for file in files:
            parsed = _read_yaml(file)
            if isinstance(parsed, list):
                lenses.extend(item for item in parsed if isinstance(item, dict))
            elif isinstance(parsed, dict):
                lenses.append(parsed)
    return lenses


def _resolve_lens_path(raw_path: Any) -> Path:
    """Resolve one `lens_paths` entry to a filesystem path.

    A `pack:<name>` entry names a curated pack bundled in the package; any other
    string is a plain path (file or directory) on disk. An unknown pack name
    fails loudly, naming the packs that do exist, rather than silently loading
    nothing.
    """
    text = str(raw_path)
    if not text.startswith(_PACK_SCHEME):
        return Path(text)
    name = text[len(_PACK_SCHEME) :].strip()
    pack_dir = _BUNDLED_LENSES_DIR / name
    # A pack name must be a single safe directory segment that stays inside the
    # bundled-lenses dir: reject empty, "." / "..", and anything carrying a path
    # separator (e.g. `pack:../secrets` or `pack:/etc`) so the scheme can only
    # ever load one of the curated bundled packs, never arbitrary YAML on disk.
    if not name or name in {".", ".."} or name != Path(name).name or not pack_dir.is_dir():
        available = sorted(p.name for p in _BUNDLED_LENSES_DIR.glob("*") if p.is_dir())
        raise ValueError(
            f"unknown lens pack {name!r}; bundled packs are: {', '.join(available) or 'none'}"
        )
    return pack_dir


def load_file(
    config_path: Path | None,
    *,
    required: bool = False,
) -> dict[str, Any]:
    """Parse YAML from a path; return an empty dict when absent.

    With ``required`` (an explicitly chosen config file), a missing path or a
    file that doesn't parse to a mapping is an error — a typo'd ``--config``
    must not silently run with defaults. An empty file is fine either way.
    """
    if config_path is None:
        return {}
    if not config_path.exists():
        if required:
            raise ValueError(f"config file not found: {config_path}")
        return {}

    parsed = _read_yaml(config_path)
    if parsed is None:
        return {}
    if not isinstance(parsed, dict):
        if required:
            raise ValueError(
                f"config file {config_path} must be a YAML mapping, got {type(parsed).__name__}"
            )
        return {}

    return parsed


def yaml_problem(exc: yaml.YAMLError) -> str:
    """What went wrong, and where, without the source lines PyYAML quotes.

    `str(YAMLError)` reprints the offending lines, and a config file may hold a
    key whose value must never reach a report or a log next to a syntax error.
    """
    if not isinstance(exc, yaml.MarkedYAMLError):
        return str(exc)
    problem = _with_mark(exc.problem, exc.problem_mark)
    context = _with_mark(exc.context, exc.context_mark)
    if context and problem:
        return context if context == problem else f"{context}: {problem}"
    return problem or context or str(exc)


def _with_mark(text: str | None, mark: yaml.Mark | None) -> str:
    """One message fragment with its 1-based position, or nothing when absent."""
    if not text:
        return ""
    where = f" (line {mark.line + 1}, column {mark.column + 1})" if mark else ""
    return f"{text}{where}"


def _read_yaml(path: Path) -> Any:
    """Read YAML while preserving the failing path at the config boundary."""
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ValueError(f"could not read YAML file {path}: {exc}") from exc
    except yaml.YAMLError as exc:
        raise ValueError(f"could not parse YAML file {path}: {yaml_problem(exc)}") from exc
