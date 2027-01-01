"""User-level config persistence for the local CLI.

Stores non-secret review settings (provider, model, api_base, severity floor,
caps) in a single YAML file so they can be set once and reused across repos.
API keys are deliberately never persisted — they stay in the environment.
"""

from __future__ import annotations

import difflib
import os
from enum import Enum
from pathlib import Path
from typing import Annotated, Any, get_origin

import yaml
from pydantic import BaseModel, TypeAdapter, ValidationError
from pydantic.fields import FieldInfo

from lgtmaybe.core.models import ReviewConfig, group_model_for_flat_key

# Keys we refuse to store, with a clear nudge toward the environment instead.
_SECRET_KEYS = {"api_key", "api_token", "token"}

# The everyday keys: the ones a first-time user reaches for. Every other valid
# flat key is an advanced knob, noted as such when set.
EVERYDAY_KEYS = frozenset(
    {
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
)

CONFIG_REFERENCE_URL = "https://lgtmaybe.coles.codes/reference/config/"
_YML_HOWTO_URL = "https://lgtmaybe.coles.codes/how-to/configure-lgtmaybe-yml/"


def is_advanced(key: str) -> bool:
    """True when `key` is a valid flat key that is not an everyday one."""
    return key in ReviewConfig.flat_fields() and key not in EVERYDAY_KEYS


def user_config_path() -> Path:
    """The user-level config location (honours $XDG_CONFIG_HOME)."""
    base = os.environ.get("XDG_CONFIG_HOME")
    root = Path(base) if base else Path.home() / ".config"
    return root / "lgtmaybe" / "config.yml"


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


def load(path: Path | None = None) -> dict[str, Any]:
    """Return the config dict, or empty when the file is absent/blank.

    A file that cannot be read or parsed raises ``ValueError`` carrying only the
    problem and position — never the source lines PyYAML would quote.
    """
    path = path or user_config_path()
    if not path.exists():
        return {}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ValueError(f"could not read YAML file {path}: {exc}") from exc
    try:
        parsed = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ValueError(f"could not parse YAML file {path}: {yaml_problem(exc)}") from exc
    return parsed if isinstance(parsed, dict) else {}


def save(data: dict[str, Any], path: Path | None = None) -> None:
    """Write the config dict as YAML, creating parent directories as needed."""
    path = path or user_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=True), encoding="utf-8")


def get_key(key: str, path: Path | None = None) -> Any:
    """Return one stored value, or None when unset."""
    _validate_key(key)
    return load(path).get(key)


def set_key(key: str, value: str, path: Path | None = None) -> Any:
    """Validate, type-coerce, and persist a single config value; return it."""
    _validate_key(key)
    data = load(path)
    data[key] = _coerce(key, value)
    save(data, path)
    return data[key]


def _validate_key(key: str) -> None:
    if key in _SECRET_KEYS:
        raise ValueError(
            "API keys are read from the environment, not stored in config. "
            "Set the provider's env var (e.g. OPENAI_API_KEY) or pass --api-key."
        )
    # The flat key set: a grouped setting (`max_input_tokens`) is stored under
    # its own name, which ReviewConfig lifts into its group on load.
    fields = ReviewConfig.flat_fields()
    if key not in fields:
        raise ValueError(_unknown_key_message(key, fields))


def _unknown_key_message(key: str, fields: dict[str, FieldInfo]) -> str:
    """A did-you-mean when one key is close, else a pointer to the reference."""
    matches = difflib.get_close_matches(key.lower(), list(fields), n=1, cutoff=0.65)
    if matches:
        return f"unknown config key {key!r}; did you mean {matches[0]!r}?"
    return f"unknown config key {key!r}; see {CONFIG_REFERENCE_URL}"


def _coerce(key: str, value: str) -> Any:
    """Coerce a string value to the field's type, storing enums as plain values."""
    # The FieldInfo rides along as Annotated metadata so its range limits
    # (``ge``/``le``) apply here: a bare annotation would save a value that
    # fails every later load.
    field = ReviewConfig.flat_fields()[key]
    annotation = field.annotation
    if get_origin(annotation) is list or (
        isinstance(annotation, type) and issubclass(annotation, BaseModel)
    ):
        raise ValueError(
            f"{key} holds a list or mapping, which `config set` cannot take; "
            f"edit {user_config_path()} or the repo's .lgtmaybe.yml instead "
            f"({_YML_HOWTO_URL})"
        )
    annotated: Any = Annotated[annotation, field]
    adapter: TypeAdapter[Any] = TypeAdapter(annotated)
    try:
        coerced: Any = adapter.validate_strings(value)
    except ValidationError as exc:
        reason = exc.errors()[0]["msg"]
        raise ValueError(f"invalid value {value!r} for {key}: {reason}") from exc
    coerced = coerced.value if isinstance(coerced, Enum) else coerced
    # A field validator (e.g. timeout must be positive) is not FieldInfo, so
    # the TypeAdapter misses it; validate through the owning group model too.
    owner = _owner_model(key)
    if owner is not None:
        try:
            owner.model_validate({key: coerced})
        except ValidationError as exc:
            reason = exc.errors()[0]["msg"]
            raise ValueError(f"invalid value {value!r} for {key}: {reason}") from exc
    return coerced


def _owner_model(key: str) -> type[BaseModel] | None:
    """The group model *key* lives under, or None for a top-level field."""
    return group_model_for_flat_key(key)
