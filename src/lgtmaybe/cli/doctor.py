"""`lgtmaybe doctor`: the checks behind "why doesn't it work", as plain lines.

Kept out of `commands.py` so the command stays a thin callback. The checks ask
what a review would ask, through the code a review uses: `load_config` for the
config (so a value the field would reject, a lens pack that does not exist, or a
repository endpoint that would carry a credential is reported the way the review
would meet it), the credential resolver for auth, and `config.detect` for the
probes, which tests inject.

The endpoint probe is the only request doctor makes itself. Resolving
credentials is the provider resolver's own work and can contact the provider's
auth service: a keyless Azure token, a ChatGPT refresh, the ambient GCP probe.

Nothing here prints a credential: the credential check reports the resolver's own
"how to auth" text, which names environment variables and never values.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, NamedTuple

from pydantic import ValidationError

from lgtmaybe.config import detect, provenance
from lgtmaybe.config.loader import LOCAL_SETUP_HINT, ProviderNotConfigured, load_config
from lgtmaybe.core.models import Provider, ReviewConfig
from lgtmaybe.providers.credentials import require_own_api_base, resolve_credentials
from lgtmaybe.providers.factory import DEFAULT_OLLAMA_BASE

#: The keys reported whatever layer supplied them. Everything else a layer set is
#: reported too; untouched built-in defaults are not, because 59 lines of
#: defaults answer nothing about why a run would fail.
ALWAYS_KEYS = ("provider", "model", "api_base")


class Check(NamedTuple):
    """One line of the checklist: whether it passed, and what it found."""

    ok: bool
    line: str


def config_lines(resolved: dict[str, tuple[Any, str]]) -> list[str]:
    """One line per reported key, naming the layer that supplied its value."""
    keys = [key for key in ALWAYS_KEYS if key in resolved]
    keys += [
        key
        for key in sorted(resolved)
        if key not in ALWAYS_KEYS and resolved[key][1] != provenance.DEFAULT_LAYER
    ]
    return [f"  {key}: {_show(*resolved[key])}" for key in keys]


def checks(source: Path, user_config_path: Path) -> list[Check]:
    """The checklist, in the order a review would meet each failure."""

    def vet(cfg: ReviewConfig, user_api_base: object) -> None:
        if cfg.api_base:
            require_own_api_base(
                cfg.provider,
                cfg.api_base,
                api_key=None,
                user_api_base=user_api_base,
                source=source,
            )

    try:
        cfg = load_config(
            config_path=source,
            config_required=False,
            user_config_path=user_config_path,
            vet_file_api_base=vet,
        )
    except ProviderNotConfigured as exc:
        return [Check(False, exc.message(LOCAL_SETUP_HINT))]
    except ValidationError as exc:
        return [Check(False, f"config: {_format(exc)}")]
    except ValueError as exc:  # A bad lens pack, an untrusted endpoint.
        return [Check(False, f"config: {exc}")]
    return _provider_checks(cfg)


def _format(exc: ValidationError) -> str:
    """Field and reason only: pydantic's own text echoes the input value, and a
    config file may hold a key whose value must never reach a report."""
    parts = []
    for error in exc.errors():
        where = ".".join(str(part) for part in error["loc"])
        # A model-level validator has no field to name, so the message stands alone.
        parts.append(f"{where}: {error['msg']}" if where else error["msg"])
    return "; ".join(parts)


def _provider_checks(cfg: ReviewConfig) -> list[Check]:
    """Credentials, then the endpoint, then the model."""
    credentials, resolved_base = _credentials(cfg)
    checks: list[Check] = [credentials]
    # The base the resolver settled on, which is the one a review reaches: it
    # reads its own environment (AZURE_API_BASE, ZAI_API_BASE), drops an
    # endpoint the provider never contacts (chatgpt), and falls back to the
    # ollama default. `_credentials` already returns cfg.api_base when
    # resolution fails, so every path lands here.
    base = resolved_base

    pulled: tuple[str, ...] | None = None
    if cfg.provider is Provider.ollama:
        base = base or DEFAULT_OLLAMA_BASE
        pulled = detect.ollama_models(base)
        checks.append(
            Check(
                pulled is not None,
                f"endpoint: ollama answered at {base}"
                if pulled is not None
                else f"endpoint: no ollama answered at {base} - start it with `ollama serve`",
            )
        )
    elif base:
        reachable = detect.endpoint_reachable(base)
        checks.append(
            Check(
                reachable,
                f"endpoint: {base} answered"
                if reachable
                else f"endpoint: nothing answered at {base} - check the endpoint is running",
            )
        )
    else:
        # The ambient cloud providers have no endpoint to reach of their own.
        checks.append(
            Check(True, f"endpoint: not probed for {cfg.provider.value} (no endpoint set)")
        )

    if cfg.provider is not Provider.ollama:
        # Every other provider's model is a name the user chose, and nothing
        # publishes a list of them cheaply, so there is nothing to check against.
        checks.append(Check(True, f"model: {cfg.model} (not checkable for {cfg.provider.value})"))
    elif pulled is None:
        checks.append(Check(True, "model: not checked, ollama did not answer"))
    elif cfg.model in pulled or (":" not in cfg.model and f"{cfg.model}:latest" in pulled):
        checks.append(Check(True, f"model: {cfg.model} is pulled"))
    else:
        checks.append(
            Check(False, f"model: {cfg.model} is not pulled - run `ollama pull {cfg.model}`")
        )
    return checks


def _credentials(cfg: ReviewConfig) -> tuple[Check, str | None]:
    """The review's own resolver, so doctor and review can never disagree.

    Returns the check and the endpoint the resolver settled on, which is the one
    worth probing: a provider can read it from its own environment variable.
    """
    try:
        auth = resolve_credentials(cfg.provider, api_base=cfg.api_base)
    except ValueError as exc:  # The resolver's contract: its message is the report.
        return Check(False, f"credentials: {exc}"), cfg.api_base
    # Bedrock hands its chain to the AWS SDK, which resolves at call time, so
    # claiming its credentials "resolve" here would be a guess.
    detail = "signed by the AWS SDK at call time" if cfg.provider is Provider.bedrock else "resolve"
    return Check(True, f"credentials: {cfg.provider.value} credentials {detail}"), auth.api_base


def _show(value: Any, layer: str) -> str:
    """A value as one short readable line, with its layer beside it."""
    if value is None:
        text = "not set"
    elif isinstance(value, dict):
        text = ", ".join(f"{key}={item}" for key, item in value.items()) or "empty"
    elif isinstance(value, list):
        text = f"{len(value)} configured"
    else:
        # Every config enum is a StrEnum, so `str` is already its value.
        text = str(value)
    return f"{text} ({layer})"
