"""Which config layer supplied each value: the answer to "where did this come from?".

A read-only companion to `load_config`. Same precedence (repo file over the user
file over the built-in defaults), the same file readers and the same grouped-key
rules, but no validation and no provider requirement, so a half-configured
machine can be reported on instead of failing on it. `lgtmaybe doctor` and
`lgtmaybe config show` are the callers today.

Only the layer is reported, never a value's origin inside a file: the three
layers are the whole configuration surface.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel
from pydantic_core import PydanticUndefined

from lgtmaybe.config import loader, store
from lgtmaybe.core.models import ReviewConfig, Severity

#: The layer labels, in precedence order (lowest to highest).
DEFAULT_LAYER = "built-in default"
USER_LAYER = "user config"
REPO_LAYER = "repo config"

#: The same three, in order, for picking the highest-precedence contributor
#: when two layers feed one value.
_LAYER_PRECEDENCE = (DEFAULT_LAYER, USER_LAYER, REPO_LAYER)


def resolve(
    *,
    config_path: Path | None = None,
    user_config_path: Path | None = None,
    expand_lenses: bool = True,
) -> dict[str, tuple[Any, str]]:
    """Every config field mapped to ``(value, the layer that supplied it)``.

    A field no layer set keeps its built-in default, or ``None`` when it is
    required. Only config fields are reported: a key no field owns (`api_key`,
    a typo) is not configuration lgtmaybe reads, and printing it would put a
    hand-written secret in the report.

    With ``expand_lenses`` off, `lens_paths` is left unresolved and
    `extra_lenses` reports only what a layer set inline: `doctor` prints its
    report before `load_config` gets a chance to reject a bad pack.
    """
    fields = ReviewConfig.flat_fields()
    groups = _groups()
    resolved: dict[str, tuple[Any, str]] = {}
    for key, field in fields.items():
        default = field.get_default(call_default_factory=True)
        resolved[key] = (None if default is PydanticUndefined else default, DEFAULT_LAYER)

    # The layers merge before the groups are expanded, the way `load_config`
    # merges them: a repo-file key replaces the user file's whole top-level key,
    # group and all. Each layer is read by the function `load_config` uses, so
    # provenance can never disagree with a review about what a file says.
    merged: dict[str, tuple[Any, str]] = {}
    for layer, path, read in (
        (USER_LAYER, user_config_path, store.load),
        (REPO_LAYER, config_path, loader.load_file),
    ):
        for key, value in _read(path, read).items():
            merged[key] = (value, layer)

    flat = {key for key, (_, layer) in merged.items() if key in fields}
    for key in flat:
        value, layer = merged[key]
        resolved[key] = (value, layer)

    for group, model in groups.items():
        entry = merged.get(group)
        if entry is None or not isinstance(entry[0], Mapping):
            # No group in this layer, or one validation will reject by type.
            continue
        for key, value in entry[0].items():
            if key not in model.model_fields:
                continue
            if key in flat:
                raise ValueError(
                    f"{key!r} is set both at the top level and under {group!r}; set it once"
                )
            resolved[key] = (value, entry[1])

    # `lens_paths` is a loader directive, not a field: resolve it the way
    # `load_config` does, so `extra_lenses` reflects the merged lens list. The
    # merged list is attributed to the highest-precedence layer that
    # contributed: the base `extra_lenses` layer or the `lens_paths` layer.
    if expand_lenses:
        lens_entry = merged.pop("lens_paths", None)
        if lens_entry and lens_entry[0]:
            paths, paths_layer = lens_entry
            # A falsy base (absent, null) contributed nothing, exactly as
            # `load_config`'s `or []` treats it; a truthy non-list is an error
            # a review would meet as one.
            entry = merged.get("extra_lenses")
            base, base_layer = entry if entry and entry[0] else ([], DEFAULT_LAYER)
            if not isinstance(base, list):
                raise ValueError("extra_lenses must be a list of lenses")
            layer = max(base_layer, paths_layer, key=_LAYER_PRECEDENCE.index)
            resolved["extra_lenses"] = (base + loader.load_lenses(paths), layer)

    _apply_stage(resolved)
    return resolved


def _apply_stage(resolved: dict[str, tuple[Any, str]]) -> None:
    """Mirror `ReviewConfig._apply_project_stage`: a stage moves an unset default.

    A prototype raises the severity floor to `medium`, and a report that said
    `low` would describe a config the review does not run.
    """
    _, layer = resolved["min_severity"]
    if layer != DEFAULT_LAYER:
        return
    project = resolved["project"][0]
    stage = project.get("stage") if isinstance(project, Mapping) else None
    if stage == "prototype":
        resolved["min_severity"] = (Severity.medium, DEFAULT_LAYER)


def _groups() -> dict[str, type[BaseModel]]:
    """The grouped settings: a top-level model field `flat_fields` expanded.

    A group's own name is absent from `flat_fields` (its members take its place)
    while a nested setting that is not a group keeps its name there, which is
    what tells the two apart without reaching into `core.models` privates.
    """
    expanded = ReviewConfig.flat_fields()
    groups: dict[str, type[BaseModel]] = {}
    for name, info in ReviewConfig.model_fields.items():
        annotation = info.annotation
        if name in expanded or not isinstance(annotation, type):
            continue
        if issubclass(annotation, BaseModel):
            groups[name] = annotation
    return groups


def _read(
    path: Path | None,
    read: Callable[..., dict[str, Any]],
) -> dict[str, Any]:
    """One layer's keys, with an unreadable file reported as a config error."""
    if path is None:
        return {}
    try:
        return read(path) or {}
    except OSError as exc:
        raise ValueError(f"could not read YAML file {path}: {exc}") from exc
    except yaml.YAMLError as exc:
        raise ValueError(f"could not read YAML file {path}: {loader.yaml_problem(exc)}") from exc
