"""Provider factory — maps (Provider, model) → configured LiteLLMProvider.

litellm model-string conventions:
  openai     → openai/<model>
  anthropic  → anthropic/<model>
  openrouter → openrouter/<model>
  bedrock    → bedrock/<model>
  vertex     → vertex_ai/<model>
  azure      → azure/<model>   (+ api_base = resource endpoint)
  ollama     → ollama_chat/<model>  (+ api_base)
  openai-compatible → openai/<model>  (+ api_base = custom endpoint)
  zai        → zai/<model>     (GLM / Zhipu AI; optional api_base override)
  chatgpt    → chatgpt/<model> (ChatGPT subscription; Codex backend, no key)
"""

from __future__ import annotations

import importlib
from collections.abc import Callable, Iterable
from types import ModuleType
from typing import TYPE_CHECKING, Any

from lgtmaybe.core.logging import get_logger, register_secret
from lgtmaybe.core.models import Provider

if TYPE_CHECKING:
    from lgtmaybe.providers.litellm_provider import LiteLLMProvider

_log = get_logger(__name__)

DEFAULT_OLLAMA_BASE = "http://localhost:11434"
CLOUD_TIMEOUT = 600
OPENAI_COMPATIBLE_PLACEHOLDER_KEY = "lgtmaybe-no-key"

_PREFIXES: dict[Provider, str] = {
    Provider.openai: "openai",
    Provider.anthropic: "anthropic",
    Provider.openrouter: "openrouter",
    Provider.bedrock: "bedrock",
    Provider.vertex: "vertex_ai",
    Provider.azure: "azure",
    Provider.ollama: "ollama_chat",
    # OpenAI-compatible servers (DeepSeek, llama.cpp, LM Studio, vLLM) ride the
    # openai route; the custom endpoint comes through api_base.
    Provider.openai_compatible: "openai",
    # GLM / Zhipu AI on litellm's native zai/ route (e.g. zai/glm-4.6).
    Provider.zai: "zai",
    # A ChatGPT Plus/Pro subscription on litellm's chatgpt/ route (e.g.
    # chatgpt/gpt-5.5), signed in with `lgtmaybe login chatgpt`.
    Provider.chatgpt: "chatgpt",
}

# Params a route's capability list names but its transform never puts on the
# wire, keyed by route prefix. litellm's `drop_params` consults the list, so it
# lets these through, and they vanish later with no warning at all.
#
# chatgpt: the route lists the whole OpenAI chat vocabulary, but its Codex
# transform (`ChatGPTResponsesAPIConfig`) forwards only model, input,
# instructions, tools, tool_choice, reasoning and a few stream keys. So the
# schema has to go as a forced tool call, and a temperature or output ceiling
# is ignored. `tests/providers/test_chatgpt.py` checks this against the real
# transform.
_WIRE_STRIPPED: dict[str, frozenset[str]] = {
    "chatgpt": frozenset({"response_format", "temperature", "max_tokens"}),
}


def wire_stripped_params(model: str) -> frozenset[str]:
    """The params *model*'s route (a litellm model string) lists but never sends."""
    return _WIRE_STRIPPED.get(model.split("/", 1)[0], frozenset())


# Default per-request timeout (seconds) when the caller doesn't set one. Some
# providers can't be assumed fast: the ones that can front a slow local server
# (ollama, and openai-compatible pointing at llama.cpp / LM Studio / vLLM), and
# openrouter, a gateway to arbitrary third-party models — including reasoning
# models that routinely think slowly on a large diff. Those get a generous
# default; direct cloud providers get a shorter one that still leaves room
# for a reasoning model to think. An explicit --timeout always wins, so a
# fast endpoint can dial it down.
#
# Both are sized for the failure that matters: a timed-out lens call posts
# "results may be incomplete" with no findings, which a human reads as a clean
# review. Waiting longer for an answer beats reporting a confident nothing, so
# these are deliberately far above what a healthy call needs. The cloud one is
# shared with the adapter's fallback.
_SLOW_TIMEOUT = 1800

# Providers whose endpoint may be a slow model (local server or open gateway).
_SLOW_CAPABLE = frozenset({Provider.ollama, Provider.openai_compatible, Provider.openrouter})

# Providers whose endpoint may be ONE box that serves requests in turn.
#
# lgtmaybe issues its whole lens fan-out at once, so on a single-slot server
# (ollama's OLLAMA_NUM_PARALLEL is 1 by default; llama.cpp without `-np`) five
# of six requests sit in the server's queue. Their timeout clocks are already
# running: the budget is measured from the moment the request is SENT, not from
# the moment the server starts on it. Unscaled, the last call in a six-wide
# fan-out has to be served within the same 1800s as the first, and on a slow
# model it can blow its budget having never been looked at — which posts
# "results may be incomplete" for a lens that was never actually slow.
#
# So the default is multiplied by the fan-out width for these two, and only
# these two. A hosted endpoint (including openrouter, which is capacity rather
# than a box) serves concurrently and has no queue to cover, and scaling there
# would buy nothing but a longer wait before a genuinely stuck call is reported.
#
# This does not run unbounded: `max_review_seconds` (3600s by default) is a
# whole-review deadline that stops queued work regardless of what any single
# call's budget says, so the scaled number is a ceiling the run rarely reaches.
_MAY_QUEUE = frozenset({Provider.ollama, Provider.openai_compatible})

# Ollama context window. Big enough to hold a real review prompt + diff + the
# emitted findings; ollama's own default (~4k) truncates the output to a stub.
# Sized to hold a real multi-file diff review — 16k was tight enough that a real
# review could overrun it and get truncated.
_OLLAMA_NUM_CTX = 32768

# Routes that get a default output ceiling, and the ceiling itself.
#
# A model under structured output can fail to terminate: the response keeps
# decoding, and with no ceiling the only thing that ever stops it is the
# per-call timeout — deliberately generous, because a slow endpoint has to be
# given time to answer. That makes the timeout the wrong instrument for a
# runaway decode: a single lens spent 18 minutes of sustained GPU on a one-file
# diff, and a nine-lens review takes hours. A finite ceiling stops it in
# seconds, and the stop is *reported* — a truncation posts the incomplete
# notice, where a timeout posts the same notice half an hour later.
#
# This was ollama-only, on the theory that openrouter and openai-compatible may
# equally be a hosted API with its own sane ceiling. Benchmarking disproved that.
# Behind `openai-compatible` a local model emitted 223,558 tokens on ONE lens
# call. A hosted route was no safer: one openrouter model returned a 393k-token
# response that parsed into 699 false positives on a diff with nothing wrong in
# it, and another turned a 70,344-token response into 323 findings on a clean
# diff. The failure follows from the model and the structured-output task rather
# than from where the model runs, so all three routes share one number. Only the
# first-party APIs, which have not shown the failure, are left on the model's own
# ceiling.
#
# Half of `_OLLAMA_NUM_CTX`: measured findings payloads are hundreds of tokens,
# so the rest is headroom for a thinking model (reasoning is drawn from this same
# budget). Derived from that window so the two numbers stay related rather than
# arbitrary. Measured against the benchmark corpus, 16384 truncates 2.5% of the
# calls that parse today while stopping every runaway observed (all of them 70k+);
# the older 8192 truncated 7.8%, which cost real findings. It is a FIXED ceiling:
# raising `num_ctx` for a big diff adds room for the prompt, not for a longer
# answer, and `max_tokens` is the setting for that.
_CAPPED_BY_DEFAULT = frozenset({Provider.ollama, Provider.openai_compatible, Provider.openrouter})
_DEFAULT_MAX_TOKENS = _OLLAMA_NUM_CTX // 2

# The one higher ceiling a call may be retried at when its thinking filled the
# default one (`LiteLLMProvider.raise_output_ceiling`). Three times the default:
# of 18 benchmark reviews DeepSeek V4.1 Flash cut at 16,384, 17 finished within
# 49,152, and a 65,536 ceiling finished no more. It still stops the 70k+
# runaways the default exists for. Not ollama: its answer shares the `num_ctx`
# window with the prompt, so a ceiling above that window is not real room.
_RAISED_BY_DEFAULT = _CAPPED_BY_DEFAULT - {Provider.ollama}
_RAISED_MAX_TOKENS = 3 * _DEFAULT_MAX_TOKENS


def resolve_max_tokens(provider: Provider, configured: int | None = None) -> int | None:
    """The output ceiling to send for one call, or None to send none at all.

    ``configured`` is the user's ``max_tokens``: a positive value always wins,
    ``0`` means "explicitly uncapped" (spelled the way the rest of the config
    spells an off switch — ``max_review_seconds: 0``, ``context_lines: 0``), and
    ``None`` means "unset", which is where the provider default applies.
    """
    if configured is not None:
        return configured or None
    return _DEFAULT_MAX_TOKENS if provider in _CAPPED_BY_DEFAULT else None


def default_timeout_for(provider: Provider, *, concurrency: int = 1) -> int:
    """The auto timeout (seconds) for a provider when none is given explicitly.

    ``concurrency`` is the fan-out width the run will use. For a provider that
    may be a single-slot local server (:data:`_MAY_QUEUE`) the default is
    multiplied by it, so a call that spends its wait in the server's queue is
    still given a full budget for the work itself. Everywhere else it is
    ignored — see the comment on :data:`_MAY_QUEUE`.
    """
    base = _SLOW_TIMEOUT if provider in _SLOW_CAPABLE else CLOUD_TIMEOUT
    if provider in _MAY_QUEUE:
        return base * max(1, concurrency)
    return base


def cheaper_reflect_sibling(provider: Provider, model: str) -> str | None:
    """A cheaper, faster sibling of *model* to default ``reflect_model`` to.

    Used by the fast preset: the reflection audit re-reads the diff plus every
    finding, and a small sibling judges keep/drop well — the strong model's
    depth is spent on finding, not re-checking. Deliberately conservative:
    only providers whose small-model naming is stable get a mapping (anthropic
    haiku, openai mini), matched on the family name so a dated or versioned id
    still resolves. Everything else — bedrock/vertex model ids embed
    region/version schemes that drift, ollama is whatever the user pulled —
    returns None and reflection keeps using the review model, exactly as when
    the flag is unset. A wrong guess here would 404 every reflection pass, so
    "no mapping" beats a clever one.
    """
    name = model.lower()
    if provider is Provider.anthropic and ("sonnet" in name or "opus" in name):
        return "claude-haiku-4-5"
    if (
        provider is Provider.openai
        and name.startswith("gpt-5")
        and "mini" not in name
        and "nano" not in name
    ):
        return "gpt-5-mini"
    return None


def litellm_model_string(provider: Provider, model: str) -> str:
    """Return the litellm model string for the given provider and model name."""
    return f"{_PREFIXES[provider]}/{model}"


# The values OpenRouter's own `reasoning.effort` field accepts. Anything else
# (litellm's `default`) is withheld and named, never translated to a nearby level.
_OPENROUTER_REASONING_EFFORTS = frozenset(
    {"none", "minimal", "low", "medium", "high", "xhigh", "max"}
)


def dropped_params(provider: Provider, model: str, params: Iterable[str]) -> list[str]:
    """The names in *params* that litellm will silently discard for this model.

    The adapter runs with ``drop_params`` on so one unsupported param can't fail
    a whole review — the cost is that a param litellm's capability map doesn't
    list for a model vanishes with no warning at all, and a knob that was never
    connected is indistinguishable from a knob that didn't help.

    Keyed off litellm's own two maps rather than a per-param special case, so a
    param added to the config later is covered without touching this function.
    The one exception is :data:`_WIRE_STRIPPED`: params a route's list names but
    its transform never sends (chatgpt's temperature) are reported as dropped.
    Only OpenAI-vocabulary params are judged: a provider-native option (ollama's
    ``num_ctx``/``think``) never appears in the capability map and is not
    litellm's to drop, so flagging it would only teach the reader to ignore the
    warning. A lookup failure reports nothing — this is instrumentation, and it
    must never be the reason a review doesn't run.
    """
    import litellm

    # litellm re-exports this but doesn't list it in __all__, so mypy rejects
    # litellm.OPENAI_CHAT_COMPLETION_PARAMS — import it from where it's defined.
    from litellm.constants import OPENAI_CHAT_COMPLETION_PARAMS

    try:
        supported = set(
            litellm.get_supported_openai_params(
                model=model, custom_llm_provider=_PREFIXES[provider]
            )
            or []
        )
    except Exception:  # pragma: no cover - defensive; litellm raises on odd ids
        return []
    supported -= wire_stripped_params(litellm_model_string(provider, model))
    return sorted(
        name for name in params if name in OPENAI_CHAT_COMPLETION_PARAMS and name not in supported
    )


# Where litellm keeps its effort resolver, newest home first. It is internal, and
# 1.109 moved it out of ``router_utils``; the dependency floor still admits
# releases that keep it there, so both are tried.
_EFFORT_CAPABILITY_HOMES = (
    "litellm.litellm_core_utils.reasoning_effort_capability",
    "litellm.router_utils.reasoning_effort_capability",
)


def _effort_capability_module() -> ModuleType:
    """litellm's effort resolver, from whichever home the installed release has."""
    for home in _EFFORT_CAPABILITY_HOMES:
        try:
            return importlib.import_module(home)
        except ImportError:
            continue
    raise ImportError("litellm has no reasoning_effort_capability module")


def declared_effort_capability(
    provider: Provider, model: str
) -> tuple[frozenset[str] | None, str | None]:
    """The ``reasoning_effort`` levels litellm's map says this model accepts, and
    the one it reasons at by default — ``None`` for whichever the map leaves out.

    Feeds the truncation step-down only (see ``LiteLLMProvider.lower_reasoning_
    effort``): a healthy call never reads either answer. The entry is looked up
    as litellm's own ``declared_reasoning_efforts_for_model`` does — under the
    route prefix, then bare — but resolved through the per-level flags as well as
    the explicit level list, because the flags are where the map records that
    gpt-5.5 refuses ``minimal`` or azure's gpt-5 cannot switch off.

    Fails OPEN like ``dropped_params`` and for the same reason: an entry with no
    effort metadata, or with ``supports_reasoning: false`` — contradicted by the
    very truncation that makes this consulted — is no opinion, not an empty set.
    The resolver lives in litellm's internals, outside its public API (see
    ``_EFFORT_CAPABILITY_HOMES``), so any import or lookup failure is no opinion
    too.
    """
    try:
        import litellm

        resolver = _effort_capability_module()

        routed = f"{_PREFIXES[provider]}/{model}"
        key = next(
            (k for k in (routed, model) if isinstance(litellm.model_cost.get(k), dict)), None
        )
        if key is None:
            return None, None
        # The resolver reads `key` to find the entry's bare twin, where the flags
        # of a prefixed entry often live; the raw map entry does not carry it.
        entry: dict[str, Any] = {**litellm.model_cost[key], "key": key}
        levels: tuple[str, ...] | None = None
        if entry.get("supports_reasoning") is not False:
            levels = resolver.declared_reasoning_efforts(entry)
            if levels is None:
                levels = resolver.resolve_supported_reasoning_efforts(
                    entry, deployment_is_mapped=False
                )
        default = entry.get("default_reasoning_effort")
        owner = entry.get("litellm_provider")
        if default is None and isinstance(owner, str) and key.startswith(f"{owner}/"):
            twin = litellm.model_cost.get(key.removeprefix(f"{owner}/"))
            default = twin.get("default_reasoning_effort") if isinstance(twin, dict) else None
        return (
            frozenset(levels) if levels is not None else None,
            default if isinstance(default, str) else None,
        )
    except Exception:
        return None, None


def _honour_param_support(
    provider: Provider, model: str, opts: dict[str, Any], dropped: list[str]
) -> list[str]:
    """Say (once, up front) which configured params this model will discard, and
    re-route the one that has a native home on OpenRouter.

    *dropped* is the precomputed answer of :func:`dropped_params` for *opts*
    plus the ``reasoning_effort`` probe the caller also needs, so the lookup is
    paid once; only params the user actually configured are announced, so the
    probe itself stays silent. Returns *dropped* minus anything re-routed, for
    the caller's capability question.

    The OpenRouter branch is a DELIBERATE, narrowly scoped exception to the
    "litellm normalises every provider to one `completion()` call" decision in
    AGENTS.md — not licence for general per-provider plumbing. The reason it has
    to exist here: litellm's openrouter transformation only forwards
    ``reasoning_effort`` when its capability map already flags the model
    reasoning-capable, and the newest models are not in that map — which is
    exactly the set a reasoning budget gets configured for. OpenRouter itself
    accepts the budget as a top-level ``reasoning`` object regardless of model,
    so that is what gets sent, via ``extra_body``.

    Never both: OpenRouter 400s on ``reasoning`` beside ``reasoning_effort``, so
    the object replaces the flat param where litellm drops it, and always for
    ``max``, which litellm rewrites to ``xhigh`` when it forwards the flat param.
    An effort outside OpenRouter's enum is withheld either way (litellm 1.105+
    forwards it as-is).
    """
    effort = opts.get("reasoning_effort") if provider is Provider.openrouter else None
    if effort is not None and (effort == "max" or effort not in _OPENROUTER_REASONING_EFFORTS):
        dropped = sorted({*dropped, "reasoning_effort"})
    configured = [name for name in dropped if name in opts]
    if effort is not None and "reasoning_effort" in configured:
        del opts["reasoning_effort"]
        if effort in _OPENROUTER_REASONING_EFFORTS:
            opts["extra_body"] = {**opts.get("extra_body", {}), "reasoning": {"effort": effort}}
            configured.remove("reasoning_effort")
            dropped.remove("reasoning_effort")
    if configured:
        _log.warning(
            "configured params are not supported by this model and will be ignored",
            extra={
                "provider": provider.value,
                "model": litellm_model_string(provider, model),
                "ignored_params": configured,
            },
        )
    return dropped


# Efforts that switch a Claude model's extended thinking OFF rather than on.
# `none` is the literal off switch; `default` names no budget at all, so
# litellm sends no thinking block for it either.
_THINKING_OFF_EFFORTS = frozenset({"none", "default"})


def _is_claude_route(provider: Provider, model: str) -> bool:
    """Whether (*provider*, *model*) reaches a Claude model on one of its
    direct routes — the ones whose reasoning effort litellm turns into
    Anthropic's `thinking` block."""
    if provider is Provider.anthropic:
        return True
    if provider in (Provider.bedrock, Provider.vertex):
        return "claude" in model.lower()
    return False


def _withhold_temperature_under_thinking(
    provider: Provider, model: str, opts: dict[str, Any]
) -> bool:
    """Drop `temperature` from a Claude request that turns thinking on.

    litellm maps a `reasoning_effort` on the anthropic, bedrock and vertex
    Claude routes into Anthropic's extended-thinking block, and Anthropic
    refuses a temperature beside it (`temperature` may only be set to 1 when
    thinking is enabled) — a 400, permanent, on every lens at once. litellm
    forwards both regardless: it strips sampling params only for the models
    that reject them outright. So the one the user did not ask for is withheld
    here: the effort was configured; the temperature is our determinism
    default, and thinking is not deterministic anyway. Said out loud, like
    every other param this factory declines to send.

    Returns whether the temperature was withheld, so the caller can seed the
    adapter's drop record — the disclosure channel a route-stripped or
    model-rejected temperature uses, and this pre-adapter loss must too.
    """
    effort = opts.get("reasoning_effort")
    if "temperature" not in opts or not isinstance(effort, str):
        return False
    if effort in _THINKING_OFF_EFFORTS or not _is_claude_route(provider, model):
        return False
    del opts["temperature"]
    _log.info(
        "temperature not sent: extended thinking is on for this Claude model, and "
        "Anthropic rejects a temperature beside it",
        extra={"provider": provider.value, "model": litellm_model_string(provider, model)},
    )
    return True


def build_provider(
    provider: Provider,
    model: str,
    *,
    api_key: str | None = None,
    api_base: str | None = None,
    azure_ad_token_provider: Callable[[], str] | None = None,
    fallback_model: str | None = None,
    timeout: int | None = None,
    concurrency: int = 1,
    **extra_opts: Any,
) -> LiteLLMProvider:
    """Build a configured LiteLLMProvider for the given provider and model.

    ``timeout`` of ``None`` resolves to a provider-aware default
    (:func:`default_timeout_for`) — so ollama always gets a long timeout without
    the caller having to ask, scaled by ``concurrency`` when the endpoint may be
    a server that queues. An explicit value is honoured as-is: ``timeout: 600``
    means 600, at any fan-out width.
    """
    # litellm's import is multi-second; deferring it here keeps `import
    # lgtmaybe.cli` fast for commands that never build a provider (config, help).
    from lgtmaybe.providers.litellm_provider import LiteLLMProvider

    if provider is Provider.chatgpt:
        # litellm's token lookup prompts on stdout when no sign-in is usable;
        # a review must fail instead (see providers/chatgpt.py).
        from lgtmaybe.providers import chatgpt

        chatgpt.forbid_interactive_login()

    resolved_model = litellm_model_string(provider, model)
    resolved_fallback = litellm_model_string(provider, fallback_model) if fallback_model else None
    opts: dict[str, Any] = dict(extra_opts)

    # Before anything the factory itself adds (timeout, credentials, ollama's own
    # options), so what is judged is exactly what the USER configured — and it is
    # judged here because this is where the litellm model string the capability
    # map keys on comes into existence. The effort rides along in the same lookup
    # (probed even when unconfigured) so the map is consulted once, not twice.
    dropped = _honour_param_support(
        provider, model, opts, dropped_params(provider, model, [*opts, "reasoning_effort"])
    )
    withheld_temperature = _withhold_temperature_under_thinking(provider, model, opts)

    opts["timeout"] = (
        timeout if timeout is not None else default_timeout_for(provider, concurrency=concurrency)
    )

    # Resolved here, not at the caller, so every path that builds a provider gets
    # the ceiling — and so the one value that must never be sent (0, the
    # uncapped escape hatch, which litellm would forward as "generate nothing")
    # is removed in the same place it is interpreted.
    configured_ceiling = opts.pop("max_tokens", None)
    ceiling = resolve_max_tokens(provider, configured_ceiling)
    # A ceiling the user chose is theirs, so only our own default may be raised.
    raised_ceiling = (
        _RAISED_MAX_TOKENS
        if configured_ceiling is None and provider in _RAISED_BY_DEFAULT
        else None
    )
    if ceiling is not None:
        opts["max_tokens"] = ceiling

    # Every key reaches the provider through here, so this is where it is kept
    # out of log lines. The keyless placeholder is not a secret.
    if api_key != OPENAI_COMPATIBLE_PLACEHOLDER_KEY:
        register_secret(api_key)

    if api_key is not None:
        opts["api_key"] = api_key

    # Keyless Azure: an Azure AD bearer-token provider instead of a static key.
    if azure_ad_token_provider is not None:
        fetch_token = azure_ad_token_provider

        def _registered_token() -> str:
            # Each refresh is a new bearer token, so each one is registered.
            token = fetch_token()
            register_secret(token)
            return token

        opts["azure_ad_token_provider"] = _registered_token

    is_ollama = provider is Provider.ollama
    if is_ollama:
        opts["api_base"] = api_base or DEFAULT_OLLAMA_BASE
        # `think` is deliberately NOT sent. Ollama already decides it per model —
        # its chat route defaults thinking ON for a thinking-capable model when the
        # field is unset, and 400s outright if you ask a non-thinking model for it.
        # So sending nothing gets the right answer for both, where sending either
        # literal gets one of them wrong.
        #
        # This used to be pinned to False, because a thinking model routed its whole
        # answer into the reasoning channel and returned EMPTY content under
        # structured output, leaving JSON mode nothing to parse. Two things have
        # since made that the wrong trade. Ollama now separates the trace into
        # `message.thinking` and leaves the answer in `message.content`; and when a
        # backend does still come back empty under a schema, the adapter drops
        # `response_format` and re-sends (see LiteLLMProvider._call), remembering it
        # for the rest of the run. The cost of being wrong is one re-send; the cost
        # of pinning it False was every local reasoning model reviewing with its
        # reasoning switched off, which four measured runs say is the single
        # biggest lever on finding quality there is.
        # Ollama's default context window (~4k) is smaller than a real review
        # prompt (system prompt + wrapped diff + context lines), which truncates
        # the output to a stub. Give it enough room to read the prompt AND emit the
        # findings. Overridable for very large diffs or memory-constrained hosts.
        opts.setdefault("num_ctx", _OLLAMA_NUM_CTX)
    elif api_base is not None:
        # Azure routes to a per-resource endpoint; any other provider that
        # supplies an explicit base (e.g. a proxy) is honoured too.
        opts["api_base"] = api_base

    # Answered here because this is where both halves live: `dropped_params`
    # needs the Provider enum and the RAW model name, and the adapter holds
    # neither — only the already-prefixed litellm string. Fails open by
    # construction: `dropped_params` returns [] both when the param is supported
    # and when the lookup fails, so only a map that positively omits it marks the
    # route incapable.
    effort_supported = "reasoning_effort" not in dropped
    # Same place, same reason, same fail-open rule: which rungs the step-down
    # may land on, resolved once here rather than on every retry.
    effort_levels, default_effort = declared_effort_capability(provider, model)
    # OpenRouter lists these levels before LiteLLM knows the models (#1115).
    if (
        effort_levels is None
        and provider is Provider.openrouter
        and model in {"mistralai/mistral-5-flash", "mistralai/mistral-5-nano"}
    ):
        effort_levels = frozenset({"low", "high", "max"})

    client = LiteLLMProvider(
        model=resolved_model,
        fallback_model=resolved_fallback,
        route=_PREFIXES[provider],
        effort_override_supported=effort_supported,
        effort_levels=effort_levels,
        default_effort=default_effort,
        raised_ceiling=raised_ceiling,
        **opts,
    )
    if withheld_temperature:
        # The adapter's own drop record, not a factory-side flag: it is the one
        # channel the engine's temperature disclosure reads, and no call can
        # ever report a param that was withheld before the client existed.
        client.note_withheld_temperature(resolved_model, "withheld-under-thinking")
    return client
