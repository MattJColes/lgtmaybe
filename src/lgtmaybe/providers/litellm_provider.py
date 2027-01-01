"""LiteLLMProvider: the litellm adapter implementing ProviderClient.

Wraps litellm.completion with retry (tenacity), an explicit timeout, and an
optional fallback model.
"""

from __future__ import annotations

import copy
import hashlib
import math
import re
import threading
import time
from collections.abc import Callable, Iterable, Mapping
from concurrent.futures import Future
from concurrent.futures import TimeoutError as FutureTimeoutError
from contextlib import suppress
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from enum import Enum
from typing import Any

import litellm

# litellm.utils re-exports these without listing them in __all__, so mypy
# rejects the re-exports — import each from the module that defines it, like
# the exceptions above.
from litellm.cost_calculator import cost_per_token

# litellm re-exports the openai exception types but doesn't list them in __all__,
# so mypy rejects litellm.AuthenticationError etc. as un-exported — import them
# from litellm.exceptions, where they're defined directly.
from litellm.exceptions import (
    AuthenticationError,
    BadRequestError,
    ContextWindowExceededError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitError,
)
from litellm.llms.base_llm.base_utils import type_to_response_format_param
from litellm.types.utils import LlmProviders
from litellm.utils import ProviderConfigManager, supports_prompt_caching
from pydantic import BaseModel
from tenacity import (
    RetryCallState,
    retry,
    retry_if_exception,
    stop_after_attempt,
    stop_before_delay,
    wait_exponential_jitter,
)

from lgtmaybe.core.logging import get_logger
from lgtmaybe.core.models import (
    Provider,
    ProviderResult,
    attempts_of,
    schema_dropped_on,
    stamp_attempts,
    stamp_degradation,
    stamp_unrecoverable,
    temperature_dropped_on,
)
from lgtmaybe.core.ports import (
    Message,
    ProviderInputTooLarge,
    ProviderTruncated,
    ProviderWallTimeout,
)
from lgtmaybe.providers.factory import (
    CLOUD_TIMEOUT,
    litellm_model_string,
    wire_stripped_params,
)

_log = get_logger(__name__)

_MAX_ATTEMPTS = 4

# All attempts for one completion share a total wall-clock budget of this many
# times the per-request timeout, so a flaky model can't burn
# attempts × timeout + backoff per call. 2.5× leaves room for one full-length
# failure, a retry, and the backoff between them; a call that needs more than
# that is better failed and surfaced than ground on.
_CALL_BUDGET_MULTIPLIER = 2.5

# Prompt caching (of the shared prefix) is applied on routes where an EXPLICIT
# cache breakpoint is the mechanism:
#
# - ``anthropic/`` — cache_control, natively;
# - ``bedrock/`` — litellm translates cache_control to a Converse cachePoint
#   for Claude and Nova;
# - ``vertex_ai/`` — both families, per litellm's documented support: the
#   Anthropic partner-model route reads cache_control off the messages and sets
#   the prompt-caching beta from it, and for Gemini litellm translates the same
#   marker into Google's cachedContents API;
# - ``zai/`` — ZAIChatConfig overrides litellm's strip step to always preserve
#   cache_control, so GLM / Zhipu gets the breakpoint;
# - ``openrouter/`` — marked for the WHOLE route on purpose. litellm's
#   OpenrouterConfig keeps cache_control for the families that accept it
#   (claude, gemini, minimax, glm, z-ai) and removes it for every other model
#   before the request goes out, so a per-model allowlist here would only
#   duplicate — and drift from — that list. Marking a deepseek or qwen model is
#   a no-op upstream, not an error.
#
# Other providers either cache automatically server-side with no marker (OpenAI,
# Azure, DeepSeek direct) or don't cache at all — for them the request is sent
# unchanged. They still benefit from the split prefix shape, which keeps the
# cached region byte-identical across the lens fan-out.
_CACHE_CONTROL_PREFIXES = (
    "anthropic/",
    "bedrock/",
    "vertex_ai/",
    "zai/",
    "openrouter/",
)

# The fallback minimum cacheable block, used only when litellm's model map has
# no usable ``prompt_cache_min_tokens`` for the model (see
# :func:`_prompt_cache_min_tokens`). A prefix under a model's own minimum is
# silently not cached (no error), and the minimum is per-model: 1,024 for
# Claude Sonnet 4.x/Opus 4-4.1 and Gemini 2.5 Flash; 2,048 for Claude Haiku 3.5
# and Gemini 2.5 Pro; 4,096 for Claude Opus 4.5+/Haiku 4.5. When the map is
# silent this is the LOWEST of those, not the highest: gating on the lowest
# marks whenever caching *could* engage, and a too-low guess costs at most a
# marker the provider ignores. Below it no model caches, so the marker is pure
# request-shape churn: skip it and send the message unchanged.
_MIN_CACHEABLE_TOKENS = 1024

# Errors that retrying cannot fix: bad credentials, a malformed/unsupported
# request, an unknown model, a denied permission, and a content-policy block
# (ContentPolicyViolationError subclasses BadRequestError, so it's covered).
# Retrying these just burns the backoff budget — and, stacked across every
# lens, turns an instant failure into many minutes of wasted runner time.
# Fail fast instead.
_PERMANENT_ERROR_TYPES: tuple[type[Exception], ...] = (
    AuthenticationError,
    BadRequestError,
    NotFoundError,
    PermissionDeniedError,
)

# A 429 is overloaded: a *capacity* rate-limit is transient (back off and retry),
# but a *quota/billing* rate-limit is permanent (out of credit — retrying never
# recovers). Both arrive as RateLimitError, so we tell them apart by message.
_QUOTA_MARKERS = (
    "insufficient_quota",
    "exceeded your current quota",
    "check your plan and billing",
)

# Running out of prepaid credit is permanent, and it does NOT arrive as a
# RateLimitError: OpenRouter (and other prepaid-balance routes) reject the request
# up front with a generic APIError, so the type check above and the 429 check below
# both miss it. The refusal is a *pre-flight reservation* failure — the route costs
# prompt + max_tokens against the balance before generating a single token, and an
# uncapped request reserves the model's full output ceiling — so the balance can't
# grow mid-review and every retry is guaranteed to fail identically.
_INSUFFICIENT_CREDIT_MARKERS = (
    "requires more credits",
    "can only afford",
    "insufficient credits",
    "insufficient_credits",
)

# An expired/invalid cloud credential is permanent — a retry can't refresh it, so
# storming the backoff over every lens just delays an inevitable failure (the same
# wasted-runner-time trap as a quota error). Unlike a bad *static* key (which
# litellm raises as AuthenticationError, already caught above), an expired ambient
# token (Bedrock STS, Vertex ADC) comes back as a 403 that litellm maps to a
# generic APIConnectionError — indistinguishable by type from a transient ollama
# "connection refused" that must still be retried. So we tell them apart by
# message, exactly as with quota vs. capacity above.
_EXPIRED_CREDENTIAL_MARKERS = (
    "security token included in the request is expired",
    "security token included in the request is invalid",
    "expiredtoken",
    "expired credential",
    "the credential provided is expired",
)


# The attribute a failed call's price rides home on — the same channel as the
# attempt count (models._ATTEMPTS_ATTR), read back by profiling.record_error.
_COST_ATTR = "cost_usd"


def _merged_cost(spent: float | None, new: float | None) -> float | None:
    """Two optional prices into one optional total: a call recovered by a
    fallback or an empty-reply re-send must report the whole bill, not only
    the recovery's part of it (the same rule `attempts` follows)."""
    if spent is None and new is None:
        return None
    return sum(cost for cost in (spent, new) if cost is not None)


class ProviderReturnedNoChoices(Exception):
    """An HTTP-200 response whose ``choices`` list is empty.

    Raised by ``_map_response`` so the failure names itself instead of surfacing
    as a bare ``IndexError`` out of ``response.choices[0]``. The adapter owns
    the type (not core.ports) because the engine has no remedy for it: no
    payload change fixes a body this malformed, and the endpoint returns it
    identically on every retry.
    """


def _mentions(exc: BaseException, markers: tuple[str, ...]) -> bool:
    """True when *exc*'s message mentions any of *markers* (case-insensitively)."""
    msg = str(exc).lower()
    return any(marker in msg for marker in markers)


def _is_unrecoverable(exc: BaseException) -> bool:
    """True when NO later attempt at this call can succeed — not in this run.

    Bad credentials, exhausted quota, spent prepaid credit, a request the model
    refuses: the condition cannot change while the review runs. Narrower than
    :func:`_is_permanent`, which additionally refuses to retry a call *in place*
    when only an identical immediate re-send is on offer. The engine reads this
    one (via the stamp in :func:`stamp_unrecoverable`) to decide whether its
    rescue wave is worth a billed call — and a stalled upstream, which is
    permanent for an immediate retry, may well answer a genuinely later request.
    """
    if isinstance(exc, _PERMANENT_ERROR_TYPES):
        return True
    # A 429 is permanent only when it's a quota/billing one; a capacity 429 retries.
    if isinstance(exc, RateLimitError):
        return _mentions(exc, _QUOTA_MARKERS)
    return _mentions(exc, _EXPIRED_CREDENTIAL_MARKERS) or _mentions(
        exc, _INSUFFICIENT_CREDIT_MARKERS
    )


def _is_permanent(exc: BaseException) -> bool:
    """True when retrying *exc* cannot plausibly succeed, so we should not."""
    if _is_unrecoverable(exc):
        return True
    # A blown wall clock is not a blip: the retry re-sends the identical request
    # against the identical budget, so attempts 2..N can only fail the same way
    # and cost another full timeout each. One attempt, then say so — and let
    # the fallback model (a genuinely different request) still have its turn.
    if isinstance(exc, ProviderWallTimeout):
        return True
    # Nor is a blown output ceiling: at temperature 0 the identical request runs
    # to the identical ceiling, and each attempt costs a full ceiling-length
    # generation. Same bargain as above: one attempt, then say so, fallback still
    # tried. This stays permanent even though the ENGINE now retries a truncated
    # call by splitting the batch: the two are not in tension, they are the
    # division of labour. Only the engine holds the batch, so only the engine
    # can change the payload; the adapter can only re-send the same oversized
    # one, which is the attempt worth refusing.
    if isinstance(exc, ProviderTruncated):
        return True
    # And a refused prompt: the identical request is the identical size. Not
    # unrecoverable, though — `_is_unrecoverable` never sees this type, because
    # litellm's ContextWindowExceededError is translated into it before the
    # BadRequestError check there could claim it — so the engine keeps the
    # remedy it holds and the adapter cannot: a smaller payload.
    if isinstance(exc, ProviderInputTooLarge):
        return True
    # The same logic for a body that never contained an answer: re-sending the
    # identical request just re-bills the identical malformed response.
    return isinstance(exc, ProviderReturnedNoChoices)


# How long to back off between attempts, by what failed.
#
# The generic ladder is for a blip — a connection reset, an ollama server still
# warming up, a 5xx. Sub-second is right there: the condition is gone by the time
# the next request lands.
#
# A capacity 429 is not that. Gateways that meter a key — OpenRouter above all —
# meter it per MINUTE, so the generic ladder puts all four attempts inside the
# SAME window, where they can only fail identically. A rate limit gets its own,
# much slower ladder: long enough for the next attempt to land in a fresh window.
#
# The number that matters is the CUMULATIVE wait, not how long any one of them
# looks: waits of 5s, 10s and 20s each read as "slow" and still land all four
# attempts inside the very minute that just refused them. Starting at 20s puts
# the attempts at roughly 20s, 60s and 120s: past the first window, and past
# the second. `_RATE_LIMIT_BACKOFF_MAX` caps the growth so a fourth-attempt
# wait cannot run away.
#
# Both ladders stay well inside the call's existing `stop_before_delay` budget
# (2.5 × timeout — 1,500s on direct cloud, 4,500s on the slow-capable routes
# openrouter/ollama/openai-compatible), and that stop weighs the wait ABOUT to be
# taken, so a backoff that would blow the budget ends the call instead.
_RATE_LIMIT_BACKOFF_INITIAL = 20.0
_RATE_LIMIT_BACKOFF_MAX = 60.0

# The most we will honour from a server-supplied `Retry-After`. A gateway that
# asks for an hour is reporting a limit no single review can outwait, and
# sleeping on it would burn the whole run's wall clock inside one lens. Clamp,
# let the attempt fail, and let the engine's rescue wave (or, failing that, the
# incomplete-results notice) be what handles it.
_RETRY_AFTER_CEILING = 120.0

_generic_wait = wait_exponential_jitter(multiplier=0.1, max=5)
_rate_limit_wait = wait_exponential_jitter(
    multiplier=_RATE_LIMIT_BACKOFF_INITIAL, max=_RATE_LIMIT_BACKOFF_MAX
)


def _header_sources(exc: BaseException) -> tuple[Mapping[str, str], ...]:
    """Every place litellm may have put *exc*'s response headers.

    Three of them, because litellm's own ``_get_response_headers`` looks in the
    same three: the exception's ``headers`` attribute, the ``response`` it wraps,
    and the ``litellm_response_headers`` its exception mapper stamps on the way
    out. Which one is populated depends on the route.
    """
    return tuple(
        source
        for source in (
            getattr(exc, "headers", None),
            getattr(getattr(exc, "response", None), "headers", None),
            getattr(exc, "litellm_response_headers", None),
        )
        if source
    )


def _header(exc: BaseException, name: str) -> str | None:
    """*name*'s value from any source that carries it, whatever its casing.

    Two mistakes are worth naming, because both read as correct and both lose the
    header in exactly the case it exists for:

    - **Stopping at the first non-empty source.** That is what litellm's helper
      does, but its job is "give me the headers" and ours is "find this one" — an
      exception holding an unrelated ``headers`` dict alongside a response with
      the real hint would answer from the wrong mapping and find nothing.
    - **Matching a fixed spelling.** ``httpx.Headers`` is case-insensitive, so
      two hard-coded spellings look sufficient; litellm's ``headers=`` kwarg is a
      plain ``Dict[str, str]``, where the lookup is exact and ``RETRY-AFTER``
      misses.

    So: search every source, compare case-insensitively, first match wins.
    """
    wanted = name.lower()
    for source in _header_sources(exc):
        try:
            items = source.items()
        except AttributeError:  # pragma: no cover — a mapping-shaped non-mapping
            continue
        for key, value in items:
            if str(key).lower() == wanted:
                return value
    return None


def _retry_after_seconds(exc: BaseException) -> float | None:
    """Seconds *exc*'s ``Retry-After`` asks us to wait, or None if it said nothing.

    RFC 9110 allows either delta-seconds or an HTTP-date, and the Cloudflare edge
    these gateways sit behind sends both forms, so both are read. A stale date
    floors at zero rather than going negative, and an unparseable value is
    treated as no header at all — a malformed hint must never crash the retry
    loop, which is the one place left that can still rescue the call.

    Deliberately only ``Retry-After``: it is the one header every 429 route
    sends, and it says what we actually need in the units we need it. The
    ``X-RateLimit-Reset`` families disagree on units (seconds here, epoch
    milliseconds there) between providers, so parsing them would be guesswork
    dressed as precision.
    """
    raw = _header(exc, "Retry-After")
    if raw is None:
        return None
    try:
        seconds = float(raw)
    except (TypeError, ValueError):
        seconds = None
    if seconds is not None:
        # `float()` parses "nan" and "inf" perfectly happily, and either would
        # travel through the clamp below into tenacity's sleep — raising from
        # inside the retry loop, the one place left that can still rescue this
        # call. A header we can't use is a header we don't have.
        return max(0.0, seconds) if math.isfinite(seconds) else None
    try:
        when = parsedate_to_datetime(str(raw))
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return max(0.0, (when - datetime.now(UTC)).total_seconds())


def _retry_wait(retry_state: RetryCallState) -> float:
    """How long to wait before the next attempt, chosen by what just failed."""
    outcome = retry_state.outcome
    exc = outcome.exception() if outcome is not None else None
    if isinstance(exc, RateLimitError):
        after = _retry_after_seconds(exc)
        if after is not None:
            # The server told us when it will take us back. Nothing we compute
            # can beat that, so honour it — up to the ceiling above.
            return min(after, _RETRY_AFTER_CEILING)
        return _rate_limit_wait(retry_state)
    return _generic_wait(retry_state)


# Phrases a backend uses to say "I do not know this request field". Matched
# loosely because the wording is the backend's, not litellm's. The two
# "support" spellings are AWS's: Bedrock refuses a Converse feature a model
# lacks with "This model doesn't support …" prose rather than naming the field
# an extra input.
_REJECTION_PHRASES = (
    "not permitted",
    "not supported",
    "unsupported",
    "unknown",
    "unexpected",
    "doesn't support",
    "does not support",
)

# A self-hosted OpenAI-compatible server refuses a tool call by naming the
# start-up flag it is missing, not by calling the field unsupported — so these
# stand on their own rather than needing a phrase from the tuple above. Specific
# enough that a genuine 400 (context length, bad model) cannot match.
_TOOL_PARSER_PHRASES = ("--enable-auto-tool-choice", "tool-call-parser")


def _rejects_field(exc: Exception, *names: str) -> bool:
    """True when *exc* reads as "this route does not take <one of names>"."""
    msg = str(exc).lower()
    return any(name in msg for name in names) and any(p in msg for p in _REJECTION_PHRASES)


def _rejects_response_format(exc: Exception) -> bool:
    """True when an API error means the model won't take our structured-output param.

    Bedrock's Converse endpoint is the case that matters. For a model whose route
    doesn't implement structured outputs, litellm still translates
    ``response_format`` into a Converse ``output_config.format`` field, and the
    service rejects the whole request: ``BedrockException - {"message":"The model
    returned the following errors: output_config.format: Extra inputs are not
    permitted"}``. That arrives as a 400 — permanent, so it is never retried —
    and since every lens sends the same shape, one unsupported field fails the
    entire review.

    ``drop_params`` cannot help here: it drops params litellm's capability map
    says a model lacks, and for these models the map says the param is supported.
    So the rejection is read off the error instead: the field name plus a
    rejection phrase. A false positive costs one re-send in tool mode (see
    :func:`_schema_tool_kwargs`); a false negative costs the whole review.

    The field goes by TWO spellings, and both matter. ``output_config`` (snake
    case) is the Anthropic model layer's name, reported when the schema reaches
    the model's own validator. ``outputConfig`` (camelCase) is the
    Converse-level field litellm now sends for Claude models it believes
    support native structured output — a belief keyed on the model id alone, so
    a region or endpoint without the feature refuses the request at the
    Converse layer instead (``extraneous key [outputConfig] is not permitted``,
    or "This model doesn't support …" prose). Matching only one spelling leaves
    exactly those refusals reading as permanent.
    """
    return _rejects_field(exc, "response_format", "output_config", "outputconfig", "responseformat")


_EFFORT_FIELD = r"""\breasoning_effort\b['"]?"""
_EFFORT_REFUSAL = rf"""is not (?:a supported value|supported) for ['"]?{_EFFORT_FIELD}"""


def _names_refused_effort(exc: Exception, effort: object) -> bool:
    """A refusal of one level leaves the other levels available for retries."""
    if not isinstance(effort, str) or not effort:
        return False
    level = rf"""['"]?{re.escape(effort)}\b['"]?"""
    after_field = rf"{_EFFORT_FIELD}\s*(?:does(?: not|n't) support\s+|[:=]\s*)?{level}"
    return re.search(rf"{after_field}|{level}\s+{_EFFORT_REFUSAL}", str(exc), re.I) is not None


def _rejects_reasoning_effort(exc: Exception) -> bool:
    """True when an API error means the route refused the reasoning effort.

    litellm maps a configured ``reasoning_effort`` for adaptive Claude models
    into Anthropic's ``output_config.effort`` (bedrock also knows a Converse
    ``reasoningConfig`` for other families), and a Bedrock model or region
    without the field 400s on it. The message names ``output_config`` — the
    same word :func:`_rejects_response_format` matches — so without this the
    refusal is blamed on the SCHEMA: structured output gets downgraded for the
    run, the re-send still carries the effort, and the call fails identically.
    Checked first in :func:`LiteLLMProvider._drop_rejected_param`, and only
    when the request actually carried the effort, so the schema recovery keeps
    running for everything else.
    """
    return bool(re.search(_EFFORT_REFUSAL, str(exc), re.I)) or _rejects_field(
        exc, "output_config.effort", "reasoning_effort", "reasoningconfig", "maxreasoningeffort"
    )


def _rejects_tool_config(exc: Exception) -> bool:
    """True when an API error means the route won't take the tool schema either.

    The second half of :func:`_rejects_response_format`: a route that refuses
    ``response_format`` is asked for the same schema as a forced tool call
    instead, and a route that refuses *that* has genuinely no structured-output
    mechanism left. Bedrock names the Converse field (``toolConfig``); the
    OpenAI-shaped routes name ``tools`` / ``tool_choice``.

    A self-hosted OpenAI-compatible server refuses differently: it names the
    server flag it was started without rather than calling the field
    unsupported. vLLM answers ``"auto" tool choice requires
    --enable-auto-tool-choice and --tool-call-parser to be set``, which carries
    none of ``_REJECTION_PHRASES``, so those phrases stand on their own.

    The spaced spellings are Bedrock's. It does not always name the field: a
    model or region without forced tool use answers in prose — "This model
    doesn't support tool choice of type tool" — which carries no underscore,
    no camel case, and not even the plural ``tools``.
    """
    if any(phrase in str(exc).lower() for phrase in _TOOL_PARSER_PHRASES):
        return True
    return _rejects_field(
        exc, "toolconfig", "tool_choice", "toolchoice", "tools", "tool choice", "tool use"
    )


# The one tool we ever offer. Named, not anonymous, because ``tool_choice`` has
# to point at it by name to make the call forced rather than optional — an
# optional tool lets the model answer in prose and enforces nothing.
_SCHEMA_TOOL_NAME = "lgtmaybe_structured_output"


def _json_schema_of(response_format: Any) -> dict[str, Any] | None:
    """The JSON Schema inside a ``response_format``, or None if there isn't one.

    Two shapes reach here: the pydantic model the engine passes (litellm derives
    the schema from it) and litellm's own ``{"type": "json_schema",
    "json_schema": {"schema": …}}`` dict. Anything else — ``{"type":
    "json_object"}``, say — constrains nothing we could put in a tool's
    parameters, so there is no tool call worth making.
    """
    if isinstance(response_format, type) and issubclass(response_format, BaseModel):
        return response_format.model_json_schema()
    if isinstance(response_format, Mapping):
        nested = response_format.get("json_schema")
        schema = nested.get("schema") if isinstance(nested, Mapping) else None
        if isinstance(schema, Mapping):
            return dict(schema)
    return None


_BEDROCK_PREFIX = "bedrock/"

# Bedrock's structured-output validator accepts only a subset of JSON Schema —
# the OpenAI *strict* subset — and answers "Extra inputs are not permitted" for
# any keyword outside it, 400ing the whole request before the model ever runs.
#
# A WHITELIST, not a blacklist, and that is the point: pydantic's rendering of
# ``Field(ge=…)`` is ``minimum``, and removing a keyword a bug report reached
# leaves the next one (``default``, emitted for every field carrying one) still
# on the wire for the next report to find. Naming what the subset takes
# converges; removing what a bug report reached does not.
#
# Everything pruned is a constraint the same pydantic model re-checks when the
# reply is parsed, so nothing is enforced less by leaving it out. The structural
# keywords stay: a schema without its ``$defs``/``$ref``/``enum`` constrains
# nothing at all.
_BEDROCK_SCHEMA_KEYS = frozenset(
    {
        "type",
        "properties",
        "required",
        "additionalProperties",
        "items",
        "prefixItems",
        "enum",
        "const",
        "anyOf",
        "allOf",
        "oneOf",
        "not",
        "$ref",
        "$defs",
        "definitions",
        "title",
        "description",
    }
)

# Keys whose value maps property NAMES to schemas. The prune descends into
# their values but never pops keys off the map itself: a field literally named
# "default" is a field, not a keyword.
_SCHEMA_NAME_MAPS = ("properties", "$defs", "definitions", "patternProperties")

# The whitelisted keys whose value holds literal VALUES rather than sub-schemas.
# Descending into them would prune the keys off an object a caller wants matched
# exactly. Every other value-bearing keyword is pruned before the walk reaches it.
_SCHEMA_VALUE_KEYS = ("enum", "const")


def _prune_to_supported_keys(schema: dict[str, Any]) -> None:
    """Keep only :data:`_BEDROCK_SCHEMA_KEYS` in *schema*, in place, recursively."""
    for unsupported in [key for key in schema if key not in _BEDROCK_SCHEMA_KEYS]:
        schema.pop(unsupported, None)
    for key, value in schema.items():
        if key in _SCHEMA_VALUE_KEYS:
            continue
        if key in _SCHEMA_NAME_MAPS and isinstance(value, dict):
            children: Iterable[Any] = value.values()
        elif isinstance(value, list):
            children = value
        else:
            children = (value,)
        for child in children:
            if isinstance(child, dict):
                _prune_to_supported_keys(child)


def _bedrock_wire_response_format(response_format: Any) -> Any:
    """*response_format* as Bedrock's validator will take it, or unchanged.

    A pydantic model is converted through litellm's own
    ``type_to_response_format_param`` — the exact dict litellm would derive from
    the class one layer down, so the request differs only by the stripped
    keywords — and a dict shape is deep-copied before the strip, since the
    caller's ``response_format`` is reused across the lens fan-out. Applied per
    effective model on the bedrock route ONLY: every other route keeps the
    class, because each litellm transformation knows its own schema dialect
    (vertex deliberately derives a compact ``$ref`` schema from the class that a
    pre-converted strict dict would deny it). A shape carrying no schema —
    ``{"type": "json_object"}``, say — has nothing to prune and goes out as it
    came.
    """
    if isinstance(response_format, type) and issubclass(response_format, BaseModel):
        converted: Any = type_to_response_format_param(response_format)
    elif isinstance(response_format, Mapping):
        converted = copy.deepcopy(dict(response_format))
    else:
        return response_format
    nested = converted.get("json_schema") if isinstance(converted, Mapping) else None
    schema = nested.get("schema") if isinstance(nested, Mapping) else None
    if not isinstance(schema, dict):
        return response_format
    _prune_to_supported_keys(schema)
    return converted


def _schema_tool_kwargs(response_format: Any) -> dict[str, Any] | None:
    """The same schema expressed as a forced tool call, or None if it can't be.

    A route refusing ``response_format`` has not necessarily refused *structured
    output*. Bedrock's Converse endpoint implements it as tool use — a
    ``toolConfig`` whose ``inputSchema`` is the shape you want back, plus a
    ``toolChoice`` naming that tool — which is exactly what litellm's
    OpenAI-shaped ``tools`` / ``tool_choice`` translate into. So the recovery
    from a rejected ``response_format`` is to ask for the same schema through
    the mechanism the route does implement, before giving up on enforcement and
    falling back to prompt-instructed JSON.

    That matters most on the newest models — the ones litellm's capability map
    doesn't know yet, so ``drop_params`` leaves the unsupported field on and the
    service 400s the whole review.
    """
    schema = _json_schema_of(response_format)
    if schema is None:
        return None
    return {
        "tools": [
            {
                "type": "function",
                "function": {
                    "name": _SCHEMA_TOOL_NAME,
                    "description": "Return the result. Call this exactly once, with the "
                    "whole answer as its arguments.",
                    "parameters": schema,
                },
            }
        ],
        "tool_choice": {"type": "function", "function": {"name": _SCHEMA_TOOL_NAME}},
    }


def _is_schema_tool(tools: Any) -> bool:
    """Whether *tools* is the one tool :func:`_schema_tool_kwargs` builds.

    The adapter owns only the tool it added. Everything that reacts to tool mode
    — stripping it, re-sending without it, reading the answer out of it — asks
    this first, so a caller's own ``tools`` are never retired, overwritten, or
    mistaken for our schema. Nothing in lgtmaybe passes tools today; this keeps
    the adapter honest for anything that later does.
    """
    if not isinstance(tools, list) or len(tools) != 1 or not isinstance(tools[0], Mapping):
        return False
    function = tools[0].get("function")
    return isinstance(function, Mapping) and function.get("name") == _SCHEMA_TOOL_NAME


def _tool_call_arguments(message: Any) -> str:
    """Our schema tool's arguments, or "" when the reply didn't call it.

    Under a forced tool call the answer rides in the arguments and ``content`` is
    empty, so a reader that only ever looks at ``content`` reports every lens as
    having returned nothing. Matched by name rather than taking the first call of
    any kind: a reply that answered in ``content`` and called something else on
    the side must not have that call read as its answer.
    """
    for call in getattr(message, "tool_calls", None) or []:
        function = getattr(call, "function", None)
        if getattr(function, "name", None) != _SCHEMA_TOOL_NAME:
            continue
        arguments = getattr(function, "arguments", None)
        if isinstance(arguments, str) and arguments.strip():
            return arguments
    return ""


def _rejects_temperature(exc: Exception) -> bool:
    """True when an API error means the model accepts the ``temperature`` param
    but not the value we sent (e.g. OpenAI's gpt-5.x: "'temperature' does not
    support 0 ... Only the default (1) value is supported"). ``drop_params`` does
    not catch this — the param is supported, only the value is rejected."""
    msg = str(exc).lower()
    return "temperature" in msg and (
        "does not support" in msg
        # Bedrock, for a model litellm's capability map does not know yet:
        # "This model doesn't support the temperature field".
        or "doesn't support" in msg
        or "unsupported value" in msg
        or "only the default" in msg
        # Anthropic, with extended thinking on: "`temperature` may only be set to
        # 1 when thinking is enabled". The factory withholds the temperature up
        # front on the Claude routes it recognises; this covers a route it does
        # not (a gateway fronting Claude), where the 400 is the first sign.
        or "may only be set to" in msg
        or "when thinking is enabled" in msg
    )


# We always send ``temperature`` (for determinism) and ``response_format`` (for
# structured JSON output), but not every model accepts them: some bedrock-hosted
# models (e.g. ``openai.gpt-5.5``) reject both and litellm raises
# ``UnsupportedParamsError``, which would fail the entire review. Enabling
# drop_params makes litellm consult its per-model capability map and silently
# drop only the params a given model can't take — keeping them for the local
# (ollama) and cloud models that do support them. The prompt also asks for JSON,
# and the parser is lenient, so a dropped ``response_format`` still parses.
litellm.drop_params = True

# litellm prints a "Give Feedback / Get Help" + "LiteLLM.Info:" banner (and a
# "Provider List:" one) straight to STDOUT whenever it maps a provider error.
# stdout is our machine-readable channel: on `lgtmaybe review --json` the banner
# lands in front of the findings array and breaks json.load on the output — and
# it contains a "[", so even a "find the first bracket" recovery picks the wrong
# one. Nothing is lost by silencing it: the error itself still surfaces through
# the exception and our own structured logging, which goes to stderr.
litellm.suppress_debug_info = True


class _SchemaMode(Enum):
    """The rung of the structured-output ladder one model stands on.

    One dict entry per model, so a model can never be in two modes at once —
    the ladder's rungs are mutually exclusive by construction, not by
    hand-kept-disjoint sets. ``SCHEMA_EXPRESSIBLE`` is schema mode plus the
    knowledge that the ``response_format`` we send carries a JSON Schema, so
    the tool rung exists to be stepped down onto.
    """

    SCHEMA = "schema"  # response_format, exactly as the engine sent it
    SCHEMA_EXPRESSIBLE = "schema-expressible"  # schema mode, tool rung known
    TOOL = "tool"  # the schema as a forced tool call
    NONE = "none"  # prompt-instructed JSON only


# One rung down the ladder. SCHEMA steps straight to the floor: without a
# seen schema there is no tool call to build, and pretending the rung exists
# would leave the model sending the shape the engine just rejected.
_SCHEMA_STEP_DOWN = {
    _SchemaMode.SCHEMA: _SchemaMode.NONE,
    _SchemaMode.SCHEMA_EXPRESSIBLE: _SchemaMode.TOOL,
    _SchemaMode.TOOL: _SchemaMode.NONE,
    _SchemaMode.NONE: _SchemaMode.NONE,
}


class LiteLLMProvider:
    """ProviderClient backed by litellm with retry and optional fallback."""

    def __init__(
        self,
        *,
        model: str = "",
        fallback_model: str | None = None,
        route: str = "",
        effort_override_supported: bool = True,
        effort_levels: frozenset[str] | None = None,
        default_effort: str | None = None,
        raised_ceiling: int | None = None,
        **default_opts: Any,
    ) -> None:
        if "prompt_cache" in default_opts:
            raise TypeError("prompt_cache was removed; prompt caching is always enabled")
        self.model = model
        self.fallback_model = fallback_model
        # The litellm route prefix the factory resolved `model` under (e.g.
        # "anthropic"), so a caller naming a different slot's raw model — the
        # triage or reflect model — is routed the same way. Empty for a
        # directly-built instance, which keeps its pinned model (see
        # `_resolve_model`).
        self._route = route
        # Whether this model's capability entry will actually carry a
        # `reasoning_effort` we invent for a step-down retry. Defaults True and
        # is only ever set False when litellm's map POSITIVELY omits the param:
        # the map does not know the newest models, which are exactly the ones
        # that truncate on reasoning, so silence has to mean "try it" or the
        # retry would be withheld from the models it exists for.
        self._effort_override_supported = effort_override_supported
        # Which efforts litellm's map says this model accepts, and the one it
        # reasons at by default — the step-down and the off switch only ever
        # land on a level the model takes, and never on its own default. None
        # for either means the map said nothing, and the ladder is exactly what
        # it was before the map described the model: the same fail-open rule as
        # the flag above, for the same reason. Steers those two retries only;
        # nothing here reaches a healthy call's request.
        self._effort_levels = effort_levels
        self._default_effort = default_effort
        # The higher `max_tokens` one retry may use, set by the factory only
        # when the ceiling in `default_opts` is its own default. None: the user
        # chose the ceiling (or there is none), so it is never raised.
        self._raised_ceiling = raised_ceiling
        self.default_opts: dict[str, Any] = default_opts
        # Where each model's structured output stands on the ladder (see
        # `_SchemaMode`): enforcement preserved by another mechanism, or given
        # up. A learned fact about the MODEL that routes its later calls, never
        # a report of what a review lost: that rides each call's result
        # (`ProviderResult.schema_dropped`), because this instance outlives any
        # one review and is shared by every review in the process. Keyed by
        # MODEL, not by provider instance. One instance serves
        # the primary and the fallback, and the triage/review/reflect slots
        # share its credentials, so an instance-wide flag let a rejection by
        # any one of them silently downgrade the others to prompt-instructed
        # JSON — a quality regression on the strong model triggered by a model
        # it never ran.
        self._schema_modes: dict[str, _SchemaMode] = {}
        # What each model's route takes, as litellm's per-route list answers it
        # (see `_honour_route_schema_support`): None for a route the lookup
        # could not name. A memo of the LOOKUP only — the decision it feeds is
        # re-derived on every call, so a lens that arrives while a sibling's
        # first call is still being shaped derives the same answer for itself
        # instead of reading a marker the sibling set before it finished.
        self._route_params: dict[str, frozenset[str] | None] = {}
        # Whether each model's route turns a json_schema into a prompt (see
        # `_route_prompts_schema`). A memo of the lookup only, like the one above.
        self._schema_prompted: dict[str, bool] = {}
        self._rejected_params: dict[str, frozenset[str]] = {}
        self._rejected_efforts: set[tuple[str, str]] = set()
        # Whether the factory withheld the configured `temperature` before this
        # client existed (see `note_withheld_temperature`): a build-time fact
        # about every call this instance makes, so each one reports it.
        self._temperature_withheld = False
        # Models whose lost temperature has been logged, so the warning fires
        # once per model rather than once per lens. Logging only: what a call
        # lost is reported on its own result, never read back from here.
        self._temperature_announced: set[str] = set()
        # Memo of the drop lookup, keyed by what decides it (route, value, effort).
        self._temperature_reach: dict[tuple[str, str, str], bool] = {}
        # Memoized supports-cache-control answers: the review fans out many
        # completions on the same model string, and the capability lookup is a
        # pure function of it. Instance-scoped (not lru_cache) so tests that
        # patch the litellm lookup stay isolated.
        self._cache_capable: dict[str, bool] = {}
        # Memoized per-model minimum cacheable prefix, looked up only for a
        # model on a breakpoint route (same reasoning as the memo above).
        self._cache_min_tokens: dict[str, int] = {}

    def _honour_route_schema_support(self, model: str, kwargs: dict[str, Any]) -> None:
        """Choose the schema mechanism the ROUTE takes before the first request.

        The two recoveries in :meth:`_drop_rejected_param` react to evidence — a
        400 naming the field, an empty body. A third case leaves none: litellm
        runs with ``drop_params``, which strips every OpenAI-vocabulary param a
        route's own supported-params list omits, silently, before the request
        goes out. A route that lists ``tools`` but not ``response_format`` (as
        the zai route did before litellm 1.109) makes the schema vanish on the
        wire while this adapter still reports enforcement was on.

        So the same list litellm consults is consulted here first: a route that
        omits ``response_format`` but takes ``tools`` gets the schema as the
        forced tool call up front (enforcement kept), and a route with neither
        drops it up front and says so (enforcement given up, announced, exactly
        as the 400 path does). A lookup failure — an unknown route — leaves the
        schema on: the request-level recoveries still cover it, and a capability
        lookup must never cost enforcement on a route that would have taken it.

        Listing ``response_format`` is not the same as enforcing the schema.
        Some routes keep the field but rewrite a json_schema into
        ``{"type": "json_object"}`` plus a schema prompt for any model litellm
        does not flag ``supports_response_schema`` (zai since litellm 1.109;
        vertex for its OpenAPI-form Gemini schema). The model is then asked,
        not held, to answer in shape, and nothing reports it. Such a route that
        takes ``tools`` gets the forced tool call too (see
        :func:`_route_prompts_schema`); one without ``tools`` keeps litellm's
        prompt fallback, which is still more than nothing.

        The lookup is memoised per model; the decision is not: the lens fan-out
        calls this concurrently on one instance, and a lens that arrived while a
        sibling's first call was still being shaped must derive the same answer
        for itself rather than read a half-recorded marker. Each call deriving
        its own answer from the same list cannot race: the mode it lands in is
        idempotent, and the announcements fire once. A model that has since
        given the schema up entirely keeps that: the route's list must not
        re-enable a tool the route already refused.
        """
        if kwargs.get("response_format") is None or self._mode_of(model) is _SchemaMode.NONE:
            return
        if model not in self._route_params:
            self._route_params[model] = _supported_params(model)
        supported = self._route_params[model]
        if supported is None:
            return
        if "response_format" in supported:
            if "tools" in supported and self._prompts_schema(model):
                self._use_schema_tool(model, kwargs)
            return
        if "tools" in supported and self._use_schema_tool(model, kwargs):
            return
        self._set_schema_mode(model, _SchemaMode.NONE, "route-unsupported")
        self._strip_schema(kwargs)

    def _prompts_schema(self, model: str) -> bool:
        """Memoised :func:`_route_prompts_schema`, asked only of a route that
        lists ``response_format`` and ``tools``."""
        if model not in self._schema_prompted:
            self._schema_prompted[model] = _route_prompts_schema(model)
        return self._schema_prompted[model]

    def input_budget(self) -> int | None:
        """How many prompt tokens this provider's model can take, or None.

        Part of ``SupportsRecovery``, beside ``escalate_model``: the engine's
        batching budget (``max_input_tokens``) defaults to a flat
        number, and this is what lets it fit that default to the model instead
        of learning the window from a refused prompt — or, on ollama, never
        learning it at all, because the server silently truncates to ``num_ctx``.

        Two sources, in order: ollama's ``num_ctx`` when this provider sends one
        (the server's window IS that number, whatever litellm's map says of the
        model), else the ``max_input_tokens`` litellm's model map records for the
        resolved model string. The output ceiling this provider will send is
        subtracted, because the backends reserve it: prompt plus ``max_tokens``
        must fit the window. None when the map has never heard of the model or
        records no window for it — "no opinion", so the engine keeps its default.

        A ceiling that fills the whole window (ollama's ``num_ctx`` 8192 under
        the default 16,384 ``max_tokens``) is a misconfiguration, not "no
        opinion": answering None there let the engine keep its 100k default and
        send 100k-token batches into an 8k window. Half the window is the cap
        instead, with a warning naming both numbers.
        """
        window: Any = self.default_opts.get("num_ctx")
        if not isinstance(window, int) or isinstance(window, bool) or window <= 0:
            window = _mapped_input_window(self.model)
        if window is None:
            return None
        ceiling = self.default_opts.get("max_tokens")
        reserve = ceiling if isinstance(ceiling, int) and not isinstance(ceiling, bool) else 0
        spare = int(window) - max(0, reserve)
        if spare > 0:
            return spare
        _log.warning(
            "max_tokens fills the model's context window; capping the prompt at half of it",
            extra={"max_tokens": reserve, "window": window},
        )
        return int(window) // 2

    def _mode_of(self, model: str) -> _SchemaMode:
        """The rung *model* stands on; a model never seen is still in schema mode."""
        return self._schema_modes.get(model, _SchemaMode.SCHEMA)

    def _set_schema_mode(self, model: str, mode: _SchemaMode, why: str) -> bool:
        """Move *model* to *mode*; True when the rung actually changed.

        The floor is announced because the consequence is invisible otherwise:
        every later call for this model falls back to prompt-instructed JSON,
        and a model that then answers in prose surfaces as "every review lens
        returned unparseable output" with nothing connecting the two. Once per
        model, not once per lens: the fan-out sends the same shape N times and
        N identical warnings would bury the one that matters.
        """
        if self._mode_of(model) is mode:
            return False
        self._schema_modes[model] = mode
        if mode is _SchemaMode.NONE:
            _log.warning(
                "structured output disabled for this model — later calls send "
                "prompt-instructed JSON only, which a weaker model may not honour",
                extra={"model": model, "reason": why},
            )
        return True

    def _use_schema_tool(self, model: str, kwargs: dict[str, Any]) -> bool:
        """Swap this request's ``response_format`` for the equivalent tool call.

        Returns False when there is nothing to swap — no schema in the
        ``response_format`` (so the tool would enforce nothing), or the request
        is already in tool mode. False means the caller should fall through to
        the real downgrade.

        Announced at info, not warning, precisely because it is *not* the
        downgrade the floor announcement warns about: the model is still held
        to the schema, just through the mechanism its route implements. Once
        per model, like that warning — the lens fan-out sends the same shape
        N times.
        """
        tools = kwargs.get("tools")
        if tools is not None and not _is_schema_tool(tools):
            # The caller brought their own tools; swapping ours in would drop
            # them. Their request shape wins — fall through to the plain drop.
            return False
        tool_kwargs = _schema_tool_kwargs(kwargs.get("response_format"))
        if tool_kwargs is None:
            return False
        kwargs.pop("response_format", None)
        kwargs.update(tool_kwargs)
        if self._set_schema_mode(model, _SchemaMode.TOOL, "tool"):
            _log.info(
                "structured output sent as a forced tool call for this model — "
                "the schema is still enforced",
                extra={"model": model},
            )
        return True

    def _demote_schema(self, model: str, why: str) -> None:
        """Step *model*'s structured output down ONE rung, with no request in hand.

        The request-shaped triggers demote by rewriting ``kwargs`` — a rejected
        ``response_format`` becomes the forced tool call, an empty reply under
        the tool call gives the schema up. This one is asked by the ENGINE, which
        holds no request: it has parsed a reply that arrived well-formed and
        turned out not to be findings, and that is a fact only it can see.

        The ladder is the same either way, which is the whole point of routing it
        here. Marking the model for tool mode is enough to demote it: the next
        ``_call`` reads the mode and swaps the schema over before the request
        goes out. Going straight to the floor instead would let one unparseable
        reply on one lens cost enforcement for every later call of the run,
        including the mechanism that reply was never produced under.

        The rung has to exist, though. A ``response_format`` carrying no JSON
        Schema cannot become a tool, so for a model that has only ever sent one
        of those the tool mode would be a no-op and the model would keep sending
        the shape the engine just rejected — the floor is the honest answer
        there (see `_SCHEMA_STEP_DOWN`).
        """
        if self._set_schema_mode(model, _SCHEMA_STEP_DOWN[self._mode_of(model)], why):
            if self._mode_of(model) is _SchemaMode.TOOL:
                _log.info(
                    "structured output stepped down to a forced tool call for this model — "
                    "the schema is still enforced",
                    extra={"model": model, "reason": why},
                )

    @staticmethod
    def _strip_schema(kwargs: dict[str, Any]) -> None:
        """Remove every structured-output mechanism THIS ADAPTER added.

        The tool half is conditional: a caller's own ``tools`` are not ours to
        retire, so giving up on the schema must not disable unrelated tool use
        for the model for the rest of the run.
        """
        kwargs.pop("response_format", None)
        if _is_schema_tool(kwargs.get("tools")):
            kwargs.pop("tools", None)
            kwargs.pop("tool_choice", None)

    def drop_response_format(self, model: str, why: str) -> None:
        """Step *model*'s structured output down a rung — asked by the engine.

        The two existing triggers are things the adapter can see for itself: a
        400 naming the param, and schema mode decoding to an empty string. The
        third cannot be seen from here at all — a reply that arrives non-empty
        and well-formed on the wire, and turns out not to be findings. Only the
        engine parses, so only the engine knows.

        It steps down rather than stopping outright (see :meth:`_demote_schema`),
        because the engine's evidence is against the mechanism that produced the
        reply, not against enforcement itself. The name is unchanged: the engine
        calls this method by it (``SupportsRecovery``), and what the engine
        means — "stop trusting this schema mode" — is exactly what a demotion
        does.

        The one engine→adapter *setter* among the recovery steps, where
        ``sends_response_format`` and ``lower_reasoning_effort`` are read-only.
        It stays off the frozen ``ProviderClient`` port for the same reason they
        do: an adapter that cannot honour it simply never remembers.

        Keyed exactly as ``complete`` resolves the model, so the entry matches
        the one ``_call`` looks up — a factory-built provider carries the
        prefixed litellm string, and the engine only knows ``cfg.model``.
        """
        self._demote_schema(self._resolve_model(model), why)

    def _resolve_model(self, model: str) -> str:
        """The litellm model string a caller's raw *model* names.

        One instance serves the triage, review and reflect slots on one route,
        and each caller passes its slot's raw ``cfg`` name. A factory-built
        provider routes that name exactly as the factory routed the primary, so
        the primary's own name lands on the pinned string and a different slot's
        model is the one actually called. No name — or no route, on an instance
        built without the factory — keeps the pinned model.
        """
        if model and self._route:
            return f"{self._route}/{model}"
        return self.model or model

    def sends_response_format(self, model: str) -> bool:
        """Whether a call for *model* would actually carry the schema.

        The engine passes ``response_format`` on every lens call, but ``_call``
        strips it for a model already known to refuse it — so "the engine asked
        for a schema" and "a schema went out" are different facts. The
        schema-less re-run turns on the second: blaming enforcement that was
        never applied would re-send the request that just failed, byte for byte,
        which is precisely what that retry exists to avoid.

        Keyed as ``complete`` resolves the model, like ``drop_response_format``.
        """
        return self._mode_of(self._resolve_model(model)) is not _SchemaMode.NONE

    def note_withheld_temperature(self, model: str, why: str) -> None:
        """Record a temperature withheld before a call was ever made.

        The factory's public way to say so: a temperature withheld at build
        time (Claude under extended thinking) never rides a request, so no
        request could show it missing. From here on every call this instance
        makes reports ``temperature_dropped`` on its result, like a temperature
        the route stripped. Adapter-only, beyond the frozen ``ProviderClient``
        port: only the factory that built this client calls it.
        """
        self._temperature_withheld = True
        self._announce_temperature_drop(model, why)

    def _degradation(
        self,
        model: str,
        kwargs: Mapping[str, Any],
        *,
        schema_asked: bool,
        temperature_asked: bool,
    ) -> dict[str, bool]:
        """What the call just made to *model* lost on the way, for its result.

        Read off *kwargs* after the call, because every recovery rewrites that
        one dict in place: what it holds now is the last request that went out.
        The schema counts as kept while a forced tool call carries it. Per call,
        never per instance, so two reviews sharing this client each hear only
        about their own calls.
        """
        schema_dropped = (
            schema_asked
            and kwargs.get("response_format") is None
            and not _is_schema_tool(kwargs.get("tools"))
        )
        if temperature_asked:
            temperature_dropped = "temperature" not in kwargs or self._temperature_stripped(
                model, kwargs
            )
        else:
            temperature_dropped = self._temperature_withheld
        return {"schema_dropped": schema_dropped, "temperature_dropped": temperature_dropped}

    def _safe_degradation(
        self,
        model: str,
        kwargs: Mapping[str, Any],
        *,
        schema_asked: bool,
        temperature_asked: bool,
    ) -> dict[str, bool]:
        """:meth:`_degradation`, but never the reason a call fails.

        It runs on both the success and the failure path of every call. It only
        discloses, so a lookup that breaks reports nothing lost (logged at
        debug) rather than turning a good answer into an error, or replacing a
        provider's real error with its own.
        """
        try:
            return self._degradation(
                model, kwargs, schema_asked=schema_asked, temperature_asked=temperature_asked
            )
        except Exception:  # noqa: BLE001 — disclosure must never fail or mask a call
            _log.debug("could not tell what this call lost", exc_info=True)
            return {"schema_dropped": False, "temperature_dropped": False}

    def _temperature_stripped(self, model: str, kwargs: Mapping[str, Any]) -> bool:
        """Whether litellm will strip this request's ``temperature``.

        Read-only on *kwargs*: this discloses, it never changes what is sent.
        Memoised on the three things the answer depends on, because the lens
        fan-out sends the same shape many times and the effort can change
        mid-run (the step-down retries), which can change the answer.
        """
        temperature = kwargs.get("temperature")
        if temperature is None:
            return False
        effort = kwargs.get("reasoning_effort")
        key = (model, repr(temperature), repr(effort))
        if key not in self._temperature_reach:
            self._temperature_reach[key] = _litellm_drops_temperature(model, temperature, effort)
        if self._temperature_reach[key]:
            self._announce_temperature_drop(model, "route-unsupported")
        return self._temperature_reach[key]

    def _announce_temperature_drop(self, model: str, why: str) -> None:
        """Log, once per model, a temperature that never arrived."""
        if model in self._temperature_announced:
            return
        self._temperature_announced.add(model)
        _log.warning(
            "configured temperature not sent to this model — reviews may not be reproducible",
            extra={"model": model, "reason": why},
        )

    def raise_output_ceiling(self) -> tuple[int, dict[str, Any]] | None:
        """Default output ceiling and per-call opts for one retry above it.

        ``None`` when the user configured ``max_tokens`` (including ``0``), or the
        route has no default ceiling to raise. Consulted only after a
        reasoning-bound truncation, so a healthy call never sends it.

        The primary is named as the override so that a refused limit (a smaller
        output cap, a prepaid balance that cannot cover the reservation) comes
        back to the engine, which still has a lower effort to try, instead of
        switching to the fallback model.
        """
        if self._raised_ceiling is None:
            return None
        return self.default_opts["max_tokens"], {
            "max_tokens": self._raised_ceiling,
            "model_override": self.model,
        }

    def lower_reasoning_effort(self) -> dict[str, Any] | None:
        """Per-call opts that step this provider's reasoning effort down one level.

        ``None`` when there is nothing to step: a value already at the bottom of
        the ladder, or ``default``, which names no position on it and so cannot
        be moved down from.

        With NO effort configured the step is to ``_EFFORT_FLOOR`` rather than
        nowhere: a model reasoning at its own default is the very one that
        spends a whole output ceiling thinking, and answering ``None`` there
        would leave it the only model with no lever at all. The byte-identical
        guarantee is unaffected, because this is consulted ONLY after a
        reasoning-bound truncation: a healthy call never reaches here.

        Where litellm's map declares the efforts this model accepts, the step
        skips the rungs it refuses — gpt-5.5 takes `none` but not `minimal`, so
        `low` steps to off — since a refused level is a 400, or under
        ``drop_params`` the failed request re-sent and billed twice. And where
        the map knows the model's default, the unconfigured step lands strictly
        below it: `low` from a model already reasoning at `low` is that same
        identical request. A model the map does not describe steps exactly as
        the plain ladder says.

        Adapter-only, beyond the frozen ``ProviderClient`` port, and deliberately
        so: the effort lives in one of two provider-shaped places — a flat
        ``reasoning_effort``, or the nested ``reasoning`` object the factory
        re-routes it into for OpenRouter (see ``_honour_param_support``, where
        sending both is a 400). The engine asks for "one level less" and gets back
        opts in whichever shape this provider was built with; it never learns
        which.

        Read off ``default_opts`` because that is where the configured value was
        resolved, and returned as an override rather than mutated in place: this
        is one retry's request, not a new setting for the rest of the run.
        """
        return self._effort_override(
            lambda current: _step_down(current, self._effort_levels, self._default_effort)
        )

    def disable_reasoning(self) -> dict[str, Any] | None:
        """Per-call opts that switch this provider's reasoning off entirely.

        The rung below :meth:`lower_reasoning_effort`, for a model whose thinking
        is a switch rather than a dial: some models spend the whole output
        ceiling thinking at every graded level, and only ``none`` moves them.
        Consulted by the engine ONLY after a step-down retry was itself
        reasoning-bound, so a healthy call — and a model the step-down does
        fix — never sends it.

        ``None`` when there is nothing to switch: reasoning already off, or a flat
        route whose capability map would strip the param and re-send the request
        that just failed. ``default`` is not the bottom of anything, so it CAN be
        switched off — off is a position, not a step down from one. Also ``None``
        where litellm's map declares this model's efforts without `none` (azure's
        gpt-5 cannot think less than `minimal`), and with nothing configured on a
        model whose map default already is off: either way the request would be
        refused or would be the one that just failed.

        Same shape rules as the step-down (flat ``reasoning_effort``, or the nested
        ``reasoning`` object for OpenRouter), and an override rather than a
        mutation, for the same reasons.
        """
        return self._effort_override(
            lambda current: _switch_off(current, self._effort_levels, self._default_effort)
        )

    def _effort_override(self, choose: Callable[[str | None], str | None]) -> dict[str, Any] | None:
        """Build one retry's effort override in this provider's own shape.

        *choose* maps the configured effort (``None`` when nothing is
        configured) to the level to send, or ``None`` for "nothing to send".
        The shape is decided here, once, for both the step-down and the off
        switch. Which levels the model accepts is *choose*'s business, not
        this method's.
        """
        flat = self.default_opts.get("reasoning_effort")
        if isinstance(flat, str):
            target = choose(flat)
            return {"reasoning_effort": target} if target else None
        raw_extra = self.default_opts.get("extra_body")
        extra: dict[str, Any] = raw_extra if isinstance(raw_extra, dict) else {}
        nested = extra.get("reasoning")
        if isinstance(nested, dict) and isinstance(nested.get("effort"), str):
            target = choose(nested["effort"])
            if not target:
                return None
            # The whole extra_body is replaced, not deep-merged: `complete` merges
            # per-call opts over the defaults a key at a time, so a partial
            # extra_body here would drop every other key it carries.
            return {"extra_body": {**extra, "reasoning": {**nested, "effort": target}}}
        target = choose(None)
        if not target:
            return None
        # Nothing configured in either shape, so the override picks its own shape —
        # from the ROUTE, never from whether `extra_body` happens to exist, which
        # a caller may set for any unrelated provider option.
        #
        # OpenRouter gets the nested object for the same reason the factory
        # re-routes a configured effort into it: litellm forwards the flat param
        # only for models its capability map flags reasoning-capable, and the
        # newest models are not in that map — exactly the set that truncates this
        # way. A flat param there would be dropped and the retry would fail
        # identically. OpenRouter takes the nested object regardless of model.
        if self.model.startswith(_OPENROUTER_PREFIX):
            return {"extra_body": {**extra, "reasoning": {"effort": target}}}
        # Flat param, so `drop_params` gets a say. A route whose capability entry
        # omits it would have the override stripped and re-send the request that
        # just failed — billed twice for one answer. Report the original failure
        # instead; the engine already stops when this answers None.
        if not self._effort_override_supported:
            return None
        return {"reasoning_effort": target}

    def escalate_model(self) -> str | None:
        """The resolved fallback model, for a caller that owns the escalation.

        Part of ``SupportsRecovery`` exactly as ``lower_reasoning_effort`` is,
        and off the frozen :class:`ProviderClient` port for the same reason: which
        litellm model string a configured fallback resolves to is adapter
        knowledge, and a provider that has no second model should simply not
        answer rather than every fake in the suite growing a no-op.

        Pairs with the ``model_override`` option on :meth:`complete`. The engine
        asks whether an escalation is on offer, then spends it — rather than
        re-billing the primary to reach the adapter's own fallback branch.
        """
        return None if self.fallback_model == self.model else self.fallback_model

    def complete(self, messages: list[Message], model: str, **opts: Any) -> ProviderResult:
        # Adapter-owned options, popped BEFORE the merge so neither can reach
        # litellm as a request param. Both exist for one caller — the engine —
        # which owns the recovery ordering for a lens call; see `escalate_model`.
        defer_truncation = bool(opts.pop("defer_truncation", False))
        model_override: str | None = opts.pop("model_override", None)
        merged = {**self.default_opts, **opts}
        merged.setdefault("timeout", CLOUD_TIMEOUT)
        # We own retries (tenacity, below). Disable litellm's own retry loop so a
        # failure isn't ground through two stacked backoff layers.
        merged.setdefault("num_retries", 0)
        # Sticky-routing / cache-routing hint, keyed on the shared prefix.
        # OpenRouter pins a conversation to one provider endpoint to keep its
        # cache warm, but with no key it only starts doing so AFTER it observes
        # a cache hit — too late for a fan-out that dispatches its lenses at
        # once. OpenAI uses the same field as a hint for prefix-sharing
        # requests, so one param serves both; drop_params strips it elsewhere.
        if "prompt_cache_key" not in merged:
            merged["prompt_cache_key"] = _prefix_cache_key(messages)
        # The caller's raw cfg name, routed as the factory routed the primary
        # (see `_resolve_model`). An explicit override outranks it: it is the
        # caller naming a model this adapter resolved for it, which is the
        # escalation below run early.
        effective_model = model_override or self._resolve_model(model)
        try:
            return self._complete_with_retry(messages, effective_model, **merged)
        except Exception as exc:
            # Triage and reflection may already be using the fallback even when
            # the review model differs. Don't give that same call a second budget.
            if self.fallback_model is None or self.fallback_model == effective_model:
                raise
            if model_override is not None:
                # This call IS the escalation. Falling back from it would send the
                # request to the model that just failed it — a second full-price
                # answer to a question already answered wrong.
                raise
            if defer_truncation and isinstance(exc, ProviderTruncated | ProviderInputTooLarge):
                # The caller asked to own this one. A truncation — or a prompt the
                # window refused — is the one failure where somebody upstream has
                # a *better* remedy than switching model: the engine holds the
                # batch and the token counts, so it can shrink the payload or
                # lower the thinking budget — cheap, aimed at the cause the
                # counts named, and still on the model the user chose. All this
                # adapter could do is re-send the identical oversized request to
                # a second model. It still gets to, from `escalate_model`, once
                # the cheap remedy has had its go. Every other failure falls back
                # here as before.
                raise
            # The primary's requests were still issued and still billed, so they
            # stay in the total: a fallback rescue that reported one request would
            # hide the fact that the primary burned its budget first. The price
            # travels with the attempt count — where the primary ran up a tab
            # (a truncation priced before it raised) the rescue reports the whole
            # bill, not just its own part of it.
            spent = attempts_of(exc)
            spent_cost = getattr(exc, "cost_usd", None)
            # What the primary lost travels the same way: its requests went out,
            # so a schema or temperature they dropped was this call's loss too.
            primary_schema = schema_dropped_on(exc)
            primary_temperature = temperature_dropped_on(exc)
            try:
                result = self._complete_with_retry(messages, self.fallback_model, **merged)
            except BaseException as fallback_exc:
                stamp_attempts(fallback_exc, spent + attempts_of(fallback_exc))
                stamp_degradation(
                    fallback_exc,
                    schema_dropped=primary_schema or schema_dropped_on(fallback_exc),
                    temperature_dropped=primary_temperature or temperature_dropped_on(fallback_exc),
                )
                fallback_cost = _merged_cost(spent_cost, getattr(fallback_exc, "cost_usd", None))
                if fallback_cost is not None:
                    # setattr via a named constant, not an attribute assignment:
                    # the target is typed BaseException (the same reason
                    # models.stamp_attempts sets rather than assigns).
                    with suppress(Exception):
                        setattr(fallback_exc, _COST_ATTR, fallback_cost)
                raise
            return result.model_copy(
                update={
                    "attempts": result.attempts + spent,
                    "cost_usd": _merged_cost(spent_cost, result.cost_usd),
                    "schema_dropped": primary_schema or result.schema_dropped,
                    "temperature_dropped": primary_temperature or result.temperature_dropped,
                }
            )

    def _complete_with_retry(
        self, messages: list[Message], model: str, **kwargs: Any
    ) -> ProviderResult:
        # Applied per effective model (the primary and the fallback can differ
        # in cache support), and to a copy — the caller's messages are not ours
        # to mutate.
        messages = self._with_cache_control(messages, model)
        # Same per-model scope: only a bedrock model needs the schema stripped
        # to the subset its validator takes, and a non-bedrock fallback must
        # keep the class for its own route's conversion.
        if model.startswith(_BEDROCK_PREFIX) and kwargs.get("response_format") is not None:
            kwargs["response_format"] = _bedrock_wire_response_format(kwargs["response_format"])
        # Counted here (not read from tenacity's statistics) so the number lands
        # on the result even when the mocked/fake retry layer changes shape — and
        # counted per REQUEST, not per tenacity attempt: one attempt can issue a
        # second request (the empty-structured-output and rejected-temperature
        # re-sends below), and a count that missed those would understate what the
        # call actually cost, which is the whole point of reporting it.
        attempts = 0

        def count_request() -> None:
            nonlocal attempts
            attempts += 1

        # What the caller asked for, before any recovery rewrites `kwargs`: the
        # result reports what of it never reached the model (see _degradation).
        schema_asked = kwargs.get("response_format") is not None
        temperature_asked = "temperature" in kwargs

        # Attempts share one deadline derived from the per-request timeout (the
        # fallback model, when configured, gets its own fresh budget — it is a
        # separate recovery path, not another attempt).
        timeout = float(kwargs.get("timeout") or CLOUD_TIMEOUT)

        @retry(
            retry=retry_if_exception(lambda exc: not _is_permanent(exc)),
            # stop_BEFORE_delay, not after: `after` reads the clock only once a
            # wait has already been taken, so a call with most of its budget
            # spent could still sleep out a full `Retry-After` on top of it —
            # two minutes past a budget that had all but run out. `before` weighs
            # the UPCOMING sleep, so a wait that would blow the budget ends the
            # call instead of being taken.
            stop=stop_after_attempt(_MAX_ATTEMPTS)
            | stop_before_delay(timeout * _CALL_BUDGET_MULTIPLIER),
            wait=_retry_wait,
            reraise=True,
        )
        def _call() -> ProviderResult:
            # What the route can take at all is settled before the first request;
            # a prior call may already have settled how this model takes (or
            # refuses) the schema, so don't pay the wasted round-trip again —
            # apply either up front.
            self._honour_route_schema_support(model, kwargs)
            if (
                self._mode_of(model) is _SchemaMode.SCHEMA
                and _json_schema_of(kwargs.get("response_format")) is not None
            ):
                # The tool rung exists for this model from now on; a model
                # already past schema mode keeps the rung it stands on.
                self._set_schema_mode(model, _SchemaMode.SCHEMA_EXPRESSIBLE, "expressible")
            # Immutable snapshots: one provider is shared across lens threads,
            # so a sibling adding another rejected param must never mutate the
            # set this loop is reading.
            for param in self._rejected_params.get(model, frozenset()):
                kwargs.pop(param, None)
            effort = kwargs.get("reasoning_effort")
            if isinstance(effort, str) and (model, effort) in self._rejected_efforts:
                kwargs.pop("reasoning_effort")
            mode = self._mode_of(model)
            if mode is _SchemaMode.NONE:
                self._strip_schema(kwargs)
            elif mode is _SchemaMode.TOOL:
                self._use_schema_tool(model, kwargs)
            result = self._raw_completion(model, messages, kwargs, count_request)
            if not result.text.strip():
                result = self._retry_after_empty_reply(
                    model, messages, kwargs, result, count_request
                )
            return result

        try:
            result = _call()
        except BaseException as exc:
            # A failure has no ProviderResult to ride home on, so the count goes
            # on the exception — else the instrumentation records a budget-burning
            # failure as `attempts=0`, which reads as "never retried". The same
            # channel carries whether any later attempt could have helped, which
            # is what stops the engine's rescue wave re-billing a dead key.
            stamp_attempts(exc, attempts)
            if _is_unrecoverable(exc):
                stamp_unrecoverable(exc)
            # Last, and guarded: disclosure must never displace the real error.
            stamp_degradation(
                exc,
                **self._safe_degradation(
                    model, kwargs, schema_asked=schema_asked, temperature_asked=temperature_asked
                ),
            )
            raise
        degraded = self._safe_degradation(
            model, kwargs, schema_asked=schema_asked, temperature_asked=temperature_asked
        )
        return result.model_copy(update={"attempts": attempts, **degraded})

    def _retry_after_empty_reply(
        self,
        model: str,
        messages: list[Message],
        kwargs: dict[str, Any],
        result: ProviderResult,
        count_request: Callable[[], None],
    ) -> ProviderResult:
        """Re-send a request whose reply came back empty: once, one rung down.

        An empty completion is never a valid answer: a lens that found nothing
        still owes `{"findings": []}`. Some grammar-constrained backends return
        EMPTY content under a response_format JSON schema — the schema decoder
        yields nothing — and a route that accepts `tools` and then ignores them
        is the same dead end. Where the request carried a schema it is the
        first suspect, so the re-send steps the schema down first; where it
        carried none, the engine has no remedy for an empty body either
        (`repair_findings` returns None on one), so re-issuing the request is
        the only move left.

        One re-send, never a loop: a model answering empty twice reports empty
        rather than spending a third call. The empty body was still billed, so
        its price rides onto the re-send's, like the extra attempt does.
        """
        spent_cost = result.cost_usd
        # ONE RUNG, not the floor: an empty body is evidence against the
        # mechanism that was in play, not against structured output as a whole.
        # The drop is keyed by model on an instance the whole fan-out shares and
        # is never lifted, so going straight to the floor would cost enforcement
        # for every later call of the run — and on bedrock it would skip the one
        # mechanism Converse actually implements.
        had_schema = kwargs.get("response_format") is not None
        demoted = had_schema and self._use_schema_tool(model, kwargs)
        if not demoted and (had_schema or _is_schema_tool(kwargs.get("tools"))):
            self._set_schema_mode(model, _SchemaMode.NONE, "empty-response")
            self._strip_schema(kwargs)
        result = self._raw_completion(model, messages, kwargs, count_request)
        if spent_cost is not None:
            result = result.model_copy(
                update={"cost_usd": _merged_cost(spent_cost, result.cost_usd)}
            )
        return result

    def _remember_rejected_param(self, model: str, param: str) -> None:
        """Record a refused optional param for *model* as a new immutable set."""
        self._rejected_params[model] = self._rejected_params.get(model, frozenset()) | {param}

    def _raw_completion(
        self,
        model: str,
        messages: list[Message],
        kwargs: dict[str, Any],
        count_request: Callable[[], None] = lambda: None,
    ) -> ProviderResult:
        """One litellm call, re-sent without any param the model just rejected.

        ``count_request`` is called immediately before each request actually goes
        out, so the reported attempt count matches the number of model calls this
        made — including the re-sends below, each a second billed request.
        """
        while True:
            count_request()
            try:
                return self._map_response(
                    _completion_with_wall_timeout(model, messages, kwargs),
                    model,
                    _configured_ceiling(kwargs),
                )
            except ContextWindowExceededError as exc:
                # litellm names this one itself, on every route that reports it
                # (anthropic's "prompt is too long", OpenAI's "maximum context
                # length"). Handed up under the port's name so the engine can tell
                # it from the generic bad request it subclasses: that one ends
                # the lens, this one earns the split. Raised from here — inside
                # the retry — so `_is_permanent` sees the translated type and
                # declines the identical re-send.
                raise ProviderInputTooLarge(str(exc)) from exc
            except Exception as exc:
                if not self._drop_rejected_param(exc, model, kwargs):
                    raise

    def _drop_rejected_param(self, exc: Exception, model: str, kwargs: dict[str, Any]) -> bool:
        """Strip the one request param *exc* says this model won't take.

        Four params are sent for review quality rather than necessity —
        ``temperature`` (determinism), ``reasoning_effort`` (a thinking budget),
        ``prompt_cache_key`` (a cache-routing hint) and ``response_format``
        (structured output) — and a model that refuses any of them would
        otherwise fail the whole review over a preference.
        The refusals are permanent 400s, so the recovery is to drop the param
        and re-send; ``kwargs`` is the dict every later retry of this call
        reuses, so the drop sticks for them too. The effort is judged before
        the schema because its refusal names ``output_config``, the schema
        matcher's own word (see :func:`_rejects_reasoning_effort`).

        Structured output gets two recoveries rather than one, in order of how
        much they keep: a rejected ``response_format`` becomes the same schema as
        a forced tool call, and only a route that refuses *that* too falls back
        to prompt-instructed JSON.

        Returns True when something was dropped and the call is worth re-sending.
        """
        if "temperature" in kwargs and _rejects_temperature(exc):
            # The param is accepted, only our value isn't — let the model use its
            # own default.
            kwargs.pop("temperature")
            self._remember_rejected_param(model, "temperature")
            self._announce_temperature_drop(model, "rejected")
            return True
        # Sent on every call (see `complete`), and drop_params leaves it on the
        # `openai/` route, so a strict OpenAI-compatible server ("Extra inputs
        # are not permitted") would otherwise refuse every lens of the review.
        if "prompt_cache_key" in kwargs and _rejects_field(exc, "prompt_cache_key"):
            kwargs.pop("prompt_cache_key")
            self._remember_rejected_param(model, "prompt_cache_key")
            return True
        # Before the schema branch, deliberately: a refused reasoning effort
        # arrives naming `output_config.effort`, which the schema matcher below
        # would claim — dropping the wrong param and re-sending a request that
        # fails identically, with structured output disabled as collateral.
        if "reasoning_effort" in kwargs and _rejects_reasoning_effort(exc):
            refused = kwargs.pop("reasoning_effort")
            # A step-down retry sends its own level. Refusing that one says nothing
            # about the configured level, which later calls must still carry.
            if self.default_opts.get("reasoning_effort") in (None, refused):
                if _names_refused_effort(exc, refused):
                    self._rejected_efforts.add((model, refused))
                else:
                    self._remember_rejected_param(model, "reasoning_effort")
            return True
        # Both branches remember the outcome for this model's later calls, not
        # just this one: the lens fan-out sends the same shape N times, and
        # without that every one of them pays its own rejected round-trip first.
        if kwargs.get("response_format") is not None and _rejects_response_format(exc):
            if not self._use_schema_tool(model, kwargs):
                self._set_schema_mode(model, _SchemaMode.NONE, "rejected")
                kwargs.pop("response_format")
            return True
        # The schema is in flight but the refusal names a TOOL field, and there
        # is no tool of ours on the request — so litellm rewrote the schema into
        # one of its own. It does that for every bedrock model its capability map
        # does not flag for native structured output, which is most of them: a
        # forced ``json_tool_call`` this adapter never sees in ``kwargs``.
        #
        # Neither recovery above can fire here: the response_format matcher
        # does not know the word ``toolConfig``, and ``_is_schema_tool`` is
        # False because the tool was never ours. Swapping OUR tool in would
        # re-send the same forced-tool shape the route just refused, at the same
        # ceiling, so this rung is the floor: prompt-instructed JSON, announced.
        #
        # Only when the caller brought no tools. With theirs on the request a
        # ``toolConfig`` refusal may be about theirs, and guessing would disable
        # enforcement over someone else's bug.
        if (
            kwargs.get("response_format") is not None
            and kwargs.get("tools") is None
            and _rejects_tool_config(exc)
        ):
            self._set_schema_mode(model, _SchemaMode.NONE, "internal-tool-rejected")
            self._strip_schema(kwargs)
            return True
        if _is_schema_tool(kwargs.get("tools")) and _rejects_tool_config(exc):
            self._set_schema_mode(model, _SchemaMode.NONE, "tool-rejected")
            self._strip_schema(kwargs)
            return True
        return False

    def _with_cache_control(self, messages: list[Message], model: str) -> list[Message]:
        """Return *messages* shaped for the model's caching route, when it pays.

        The engine sends the review prompt as a lens-independent system
        preamble, then the shared prefix (the wrapped diff, plus hints), then
        the lens-specific instruction. This adapter is where that shape meets
        each provider:

        - On a route with an explicit cache breakpoint (:data:`_CACHE_CONTROL_PREFIXES`,
          confirmed by litellm's capability map): consecutive user messages are
          merged into ONE user message of text blocks, with ``cache_control``
          on the system prompt and on the last *prefix* block — so every call
          in the fan-out after the first reads the whole preamble-plus-diff
          prefix from cache. The final (lens) block stays uncached. A
          breakpoint is only emitted once the prefix it closes clears the
          model's minimum cacheable block (smaller is silently not cached, so
          the marker would be pure request-shape churn). The minimum is the
          model's own ``prompt_cache_min_tokens`` from litellm's model map
          (4,096 for Haiku 4.5, 1,024 for Sonnet 4.5), else the flat
          :data:`_MIN_CACHEABLE_TOKENS`; see :func:`_prompt_cache_min_tokens`.
        - Everywhere else (no breakpoint route or capability lookup failure):
          consecutive user messages are merged into one plain string and no
          marker is attached.
        """
        if model not in self._cache_capable:
            self._cache_capable[model] = _supports_cache_control(model)
        if not self._cache_capable[model]:
            return _merge_user_messages(messages)
        if model not in self._cache_min_tokens:
            self._cache_min_tokens[model] = _prompt_cache_min_tokens(model)
        minimum = self._cache_min_tokens[model]

        from lgtmaybe.engine.compress import count_tokens

        out = list(messages)
        cumulative = 0
        sys_index = next((i for i, m in enumerate(out) if m.get("role") == "system"), None)
        if sys_index is not None and isinstance(out[sys_index].get("content"), str):
            sys_text = out[sys_index]["content"]
            cumulative = count_tokens(sys_text)
            if cumulative >= minimum:
                sys_marked: Any = [_cache_block(sys_text)]
                out[sys_index] = {**out[sys_index], "content": sys_marked}

        run_start, run = _trailing_user_run(out)
        if len(run) >= 2:
            # Split shape: every user message but the last is shared prefix.
            prefix_texts = [str(m.get("content", "")) for m in run[:-1]]
            cumulative += sum(count_tokens(t) for t in prefix_texts)
            blocks: list[dict[str, Any]] = [{"type": "text", "text": t} for t in prefix_texts]
            if cumulative >= minimum:
                blocks[-1] = _cache_block(prefix_texts[-1])
            blocks.append({"type": "text", "text": str(run[-1].get("content", ""))})
            merged: Any = blocks
            out[run_start:] = [{"role": "user", "content": merged}]
        return out

    def _map_response(
        self, response: Any, model: str, ceiling: int | None = None
    ) -> ProviderResult:
        # A 200 with no choices is malformed, not empty; permanent, so it fails
        # here rather than as a bare IndexError on the line below.
        if not getattr(response, "choices", None):
            raise ProviderReturnedNoChoices(
                f"model {model} returned no choices: the endpoint answered HTTP 200 with "
                "an empty choices list, so there is no answer to read"
            )
        # Some providers return null content (e.g. a model that answered only via
        # a reasoning channel under JSON mode); treat that as empty, not a crash.
        message = response.choices[0].message
        text: str = message.content or ""
        # In tool mode the answer IS the tool call's arguments and `content` holds
        # nothing (or a preamble). Prefer the arguments wherever a call came back:
        # they are the schema-enforced payload, where the content is whatever the
        # model said around it.
        text = _tool_call_arguments(message) or text
        usage = response.usage
        input_tokens: int = usage.prompt_tokens
        output_tokens: int = usage.completion_tokens
        # Priced here, before the truncation check, so a ceiling hit — routinely
        # the costliest call of a run — carries its price on the exception just
        # like it carries its token counts.
        cost_usd = _estimated_cost_usd(model, usage)
        # A generation that stopped because it ran out of output tokens is cut off
        # mid-token: it can never parse, and passing it on gets it reported as
        # "unparseable model output", which points at the prompt rather than at
        # the ceiling actually hit. Raised here so the failure names itself. The
        # body travels with it: unusable as an answer, but the findings finished
        # before the cut are real, and the engine salvages them from it.
        #
        # The ceiling is named as `max_tokens`, NOT as "the model's limit": the
        # configured ceiling can sit below what the model is good for, and
        # blaming the model sends the reader to a knob they cannot move. The
        # reasoning count is named when the route reports it, because it is the
        # whole explanation for a fifteen-line diff truncating — a reasoning
        # model spends this same budget on thought before it writes a single
        # finding.
        #
        # The advice deliberately does NOT say "raise `max_tokens`": the dominant
        # truncation is a CONTENT runaway, which no ceiling prevents, and raising
        # it only buys a larger wasted call. The engine already splits the batch,
        # so the reader's real lever is the model, not this number.
        #
        # Second test, for the routes that never say it. litellm maps an
        # unrecognised finish reason to `stop`, and ollama's route reports
        # nothing useful at all, so a call cut off at the cap arrives looking
        # like a clean finish. Spending the ceiling to the token is not a
        # stopping point a model chooses; it is what being cut off looks like
        # from the outside. Only ever applied against a ceiling WE set — with
        # none configured there is nothing to compare against and a long answer
        # is just a long answer.
        if _finish_reason(response) == "length" or _spent_the_ceiling(output_tokens, ceiling):
            reasoning = _reasoning_tokens(usage)
            detail = f" ({reasoning} reasoning)" if reasoning else ""
            raise ProviderTruncated(
                f"response hit the {output_tokens}-token `max_tokens` ceiling{detail} before "
                "finishing. The batch is re-reviewed in smaller pieces automatically, so a "
                "lens that keeps doing it is usually generation instability in the model, "
                "which a higher ceiling makes more expensive rather than prevents",
                text=text,
                # The same two numbers as the message, carried as data: the engine
                # decides whether shrinking the payload can help from the ratio
                # between them, and re-reading them out of the prose above would be
                # parsing our own sentence. None, not 0, when the route reported no
                # breakdown — "it never said" must not read as "it thought nothing".
                reasoning_tokens=reasoning,
                output_tokens=output_tokens,
                # Not diagnosis but accounting: the prompt was sent and billed,
                # so the spend ceiling must see it (see profiling.record_error).
                input_tokens=input_tokens,
                cost_usd=cost_usd,
            )
        cache_read, cache_creation = _cache_usage(usage)
        if cache_read or cache_creation:
            # Instrumentation: whether the static prefix hit or (re)wrote the
            # cache — a run whose reads never climb has a busted prefix.
            _log.info(
                "prompt cache usage",
                extra={
                    "model": model,
                    "cache_read_tokens": cache_read,
                    "cache_creation_tokens": cache_creation,
                },
            )

        return ProviderResult(
            text=text,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cache_read_tokens=cache_read,
            cache_creation_tokens=cache_creation,
            # Same helper as the truncation message above, so a call that
            # succeeded and a call that hit the ceiling can never report the
            # thinking they did by two different readings of the same field.
            reasoning_tokens=_reasoning_tokens(usage),
            # The denominator for that count. Carried from the request rather
            # than looked up later: a per-call `max_tokens` overrides the
            # provider's, and a share against the wrong ceiling is worse than no
            # share at all.
            output_ceiling=ceiling,
            # Which model answered, resolved. Stamped on every result, not only a
            # fallback's: "the primary answered" is a claim worth being able to
            # make, and a field that appeared only on rescues would leave the
            # common case unreadable rather than uninteresting.
            model=model,
            # The price litellm's map puts on this call, or None when it declines.
            cost_usd=cost_usd,
        )


# The reasoning ladder, lowest first. litellm's normalised set minus `default`,
# which is a "let the route decide" sentinel rather than a rung — there is no
# telling what it is one level below.
_EFFORT_LADDER = ("none", "minimal", "low", "medium", "high", "xhigh", "max")

# Where a step-down lands when NOTHING was configured to step down from — the
# case that produces this failure most often, since a model reasoning at its own
# default is precisely the one that spends a whole output ceiling thinking.
#
# `low` rather than `none` or `minimal`: a model whose thinking overran is still
# a reasoning model, and switching thought off entirely trades a truncated
# review for a worse one. `low` is also the rung every reasoning route
# understands, where the two below it are unevenly supported. Only when litellm's
# map is silent on the model, though: where it names the default or the accepted
# set, `_step_down` keeps the floor only if it is below one and inside the other.
_EFFORT_FLOOR = "low"

# Thinking switched off: the rung below every graded level, and the only one a
# model that treats effort as a switch responds to (see `disable_reasoning`).
_EFFORT_OFF = "none"

# ``openrouter/`` — derived rather than spelled out, so it cannot drift from the
# route prefix the factory builds model strings with. The one route that reads a
# nested ``reasoning`` object.
_OPENROUTER_PREFIX = litellm_model_string(Provider.openrouter, "")


def _one_level_lower(effort: str, levels: frozenset[str] | None = None) -> str | None:
    """The nearest rung below *effort* that *levels* admits (any rung when the
    map declared nothing), or None at (or off) the bottom of the ladder."""
    try:
        index = _EFFORT_LADDER.index(effort)
    except ValueError:
        return None
    return next(
        (rung for rung in reversed(_EFFORT_LADDER[:index]) if levels is None or rung in levels),
        None,
    )


def _step_down(
    current: str | None, levels: frozenset[str] | None, default: str | None
) -> str | None:
    """Where :meth:`LiteLLMProvider.lower_reasoning_effort` lands.

    A configured effort steps to the nearest rung below it the model accepts.
    With nothing configured, a known default sets the bar: the floor if it sits
    below that default and the model takes it, else the nearest accepted rung
    under the default — anything at or above it is the request that just
    failed, or a step UP. With the default unknown, the floor, or failing that
    the nearest accepted rung under it: rounding up would most likely land on
    the default itself, and answering None would forfeit the off switch too,
    which the engine only reaches through a step-down.
    """
    if current is not None:
        return _one_level_lower(current, levels)
    floor_taken = levels is None or _EFFORT_FLOOR in levels
    if default in _EFFORT_LADDER:
        if floor_taken and _EFFORT_LADDER.index(_EFFORT_FLOOR) < _EFFORT_LADDER.index(default):
            return _EFFORT_FLOOR
        return _one_level_lower(default, levels)
    return _EFFORT_FLOOR if floor_taken else _one_level_lower(_EFFORT_FLOOR, levels)


def _switch_off(
    current: str | None, levels: frozenset[str] | None, default: str | None
) -> str | None:
    """Where :meth:`LiteLLMProvider.disable_reasoning` lands: off, unless it is
    already the setting or the model's declared set has no off at all."""
    if current == _EFFORT_OFF or (current is None and default == _EFFORT_OFF):
        return None
    if levels is not None and _EFFORT_OFF not in levels:
        return None
    return _EFFORT_OFF


def _configured_ceiling(kwargs: dict[str, Any]) -> int | None:
    """The output ceiling this request was actually sent with, if any.

    Read off the request rather than off ``default_opts``: a per-call
    ``max_tokens`` overrides the one the provider was built with, and judging a
    256-token call against a 4,096 default would miss every ceiling hit.

    ``max_completion_tokens`` is the same ceiling under the newer OpenAI
    spelling, which litellm accepts either way — but it is only consulted when
    ``max_tokens`` is ABSENT, never when it is merely falsy. ``max_tokens: 0`` is
    the uncapped escape hatch, and falling through on it would re-impose a
    ceiling the caller explicitly turned off, then report a truncation against
    it.
    """
    if "max_tokens" in kwargs:
        ceiling: int | None = kwargs["max_tokens"]
        return ceiling
    return kwargs.get("max_completion_tokens")


def _spent_the_ceiling(output_tokens: int, ceiling: int | None) -> bool:
    """Whether this response generated all the way to the ceiling we configured.

    ``>=`` rather than ``==``: some routes count a token or two past the cap, and
    a ceiling hit reported as 513-of-512 is still a ceiling hit. A ``ceiling`` of
    None (or 0, the uncapped escape hatch) means we set no cap, so there is
    nothing to judge against and this never fires.
    """
    return ceiling is not None and ceiling > 0 and output_tokens >= ceiling


def _finish_reason(response: Any) -> str | None:
    """The response's finish reason, or None when the route doesn't report one.

    Only ``length`` is acted on, and only when the provider says it plainly.
    litellm normalises the field through a fixed map and quietly rewrites
    anything it doesn't recognise to ``stop`` (it logs "Unmapped finish_reason
    '<x>', defaulting to 'stop'"), so a route that reports a ceiling hit under
    its own name — OpenRouter answers ``error`` — arrives here indistinguishable
    from a clean finish. That case is caught downstream instead, by the parser
    noticing the JSON never closed.
    """
    choice = response.choices[0]
    reason = getattr(choice, "finish_reason", None)
    return str(reason) if reason is not None else None


def _prefix_cache_key(messages: list[Message]) -> str:
    """A stable routing key identifying this call's *cacheable prefix*.

    Everything except the final message, which is the per-lens block that sits
    outside the cached region. So every lens of a batch produces the same key
    (they share a prefix and should share a cache), while another PR — or the
    reflection pass, which has its own preamble — produces a different one.

    A digest, not the content: it travels to the provider as a routing hint,
    and it is bounded well inside OpenRouter's 256-character ceiling.
    """
    prefix = "".join(f"{m.get('role')}:{m.get('content')!r}\n" for m in messages[:-1])
    return "lgtmaybe-" + hashlib.sha256(prefix.encode("utf-8", "replace")).hexdigest()[:32]


def _cache_block(text: str) -> dict[str, Any]:
    """A text content block carrying an ephemeral cache breakpoint."""
    return {"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}


def _completion_with_wall_timeout(
    model: str, messages: list[Message], kwargs: dict[str, Any]
) -> Any:
    """Call LiteLLM with a real wall-clock bound even if its transport hangs.

    The deadline is owned by the monotonic clock, not delegated to a single
    ``Future.result(timeout=...)`` wait: on a coarse-timer platform (Windows'
    default granularity is ~15.6ms) that wait can resolve either side of the
    deadline, which made "did this time out?" a question about thread scheduling
    rather than about elapsed time. Re-checking the clock keeps the bound honest and
    puts the measured wait in the error.

    A call that *did* complete, even a hair past the deadline, is still honoured —
    discarding it would waste a response the provider already billed for and, worse,
    replace its real error (a quota 429, a bad key) with a bare timeout, hiding the
    one thing that tells the user what to fix.
    """
    timeout = float(kwargs.get("timeout") or CLOUD_TIMEOUT)
    future: Future[Any] = Future()

    def complete() -> None:
        try:
            future.set_result(litellm.completion(model=model, messages=messages, **kwargs))
        except BaseException as exc:
            future.set_exception(exc)

    start = time.monotonic()
    deadline = start + timeout
    threading.Thread(target=complete, name="lgtmaybe-provider", daemon=True).start()
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        try:
            return future.result(timeout=remaining)
        except FutureTimeoutError:
            continue  # the wait resolved early — trust the clock, not the wakeup
    if future.done():
        return future.result()
    raise ProviderWallTimeout(
        f"provider request exceeded {timeout:g}s (waited {time.monotonic() - start:.3f}s)"
    )


def _trailing_user_run(messages: list[Message]) -> tuple[int, list[Message]]:
    """The trailing run of consecutive user messages: ``(start_index, run)``."""
    end = len(messages)
    start = end
    while start > 0 and messages[start - 1].get("role") == "user":
        start -= 1
    return start, messages[start:end]


def _merge_user_messages(messages: list[Message]) -> list[Message]:
    """Collapse a trailing run of user messages into one plain-string message.

    The engine's split prompt shape carries the shared prefix and the lens
    instruction as separate user messages; providers that take no cache marker
    get them joined back into the single user message they have always
    received. Anything else (one user message, non-string content) passes
    through untouched.
    """
    start, run = _trailing_user_run(messages)
    if len(run) < 2 or not all(isinstance(m.get("content"), str) for m in run):
        return messages
    joined = "\n\n".join(str(m.get("content")) for m in run)
    return [*messages[:start], {"role": "user", "content": joined}]


def _supported_params(model: str) -> frozenset[str] | None:
    """The OpenAI-vocabulary params litellm forwards on *model*'s route, or None.

    The same list litellm's own ``drop_params`` consults, so what this answers
    is exactly what would be silently removed, less the params the route's
    transform strips later despite listing them (``wire_stripped_params``).
    None on any lookup failure — an unknown route is a route to try, not a
    route to strip.
    """
    try:
        supported = litellm.get_supported_openai_params(model=model)
    except Exception:
        return None
    if supported is None:
        return None
    return frozenset(str(name) for name in supported) - wire_stripped_params(model)


# A json_schema response_format with one property, enough for a route's param
# mapping to show which schema field it would put on the request.
_PROBE_RESPONSE_FORMAT: dict[str, Any] = {
    "type": "json_schema",
    "json_schema": {
        "name": "probe",
        "schema": {"type": "object", "properties": {"probe": {"type": "string"}}},
    },
}


def _route_prompts_schema(model: str) -> bool:
    """Whether litellm sends *model*'s json_schema as a prompt, not a schema.

    Keyed on litellm's own data, never on a route name. The flag is
    ``supports_response_schema`` from litellm's model map: a flagged model is
    always sent its schema natively. For an unflagged model, the schema is
    downgraded only where the route's transform consults that flag, and
    litellm declares both such places:

    * a chat config with ``prompts_unsupported_json_schema`` set (zai and
      bigmodel since litellm 1.109) rewrites the json_schema to
      ``{"type": "json_object"}`` and appends the schema as a user message;
    * a param mapping that yields Gemini's OpenAPI-form ``response_schema``
      (vertex, for pre-2.0 and omni models) has that schema replaced by the
      same appended prompt.

    Every other route forwards json_schema whatever the flag says (openai,
    openai-compatible, openrouter, ollama's ``format``, Gemini 2+'s
    ``response_json_schema``), so the flag alone must not decide. Pure and
    offline: no request is made. Any failure answers False, which leaves the
    request exactly as litellm would send it.
    """
    try:
        if litellm.supports_response_schema(model=model):
            return False
        bare, route, _, _ = litellm.get_llm_provider(model=model)
        config = ProviderConfigManager.get_provider_chat_config(
            model=bare, provider=LlmProviders(route)
        )
        if getattr(config, "prompts_unsupported_json_schema", False) is True:
            return True
        mapped = litellm.get_optional_params(
            model=bare, custom_llm_provider=route, response_format=_PROBE_RESPONSE_FORMAT
        )
    except Exception:
        return False
    return "response_schema" in mapped


def _litellm_drops_temperature(model: str, temperature: Any, effort: Any) -> bool:
    """Whether litellm will strip *temperature* from a request to *model*.

    Asked of the function litellm's own ``completion()`` uses to build the
    request params (``get_optional_params``) — once with the temperature, once
    without — rather than predicted from a capability list. The drop has
    several shapes a list cannot express: Converse omits the param for models
    flagged ``supports_sampling_params: false``, but the OpenAI gpt-5 route
    LISTS it and still discards any non-1 value unless the reasoning effort
    resolves to ``none`` (explicitly, or as the model's declared default), and
    the Anthropic route does the same per model. Mapping the real request
    params follows whatever rule the installed litellm applies. The response
    cannot answer this instead: its ``_hidden_params["optional_params"]`` holds
    the caller's pre-mapping values, temperature included, even when the wire
    request carried none.

    Dropped means BOTH: no ``temperature`` key in the mapped params, and the
    mapped params identical to a request that never set one — so a route that
    renames the field (it changed the output) or injects its own value (the key
    is present) is never flagged. The effort goes in because the gpt-5 rule
    turns on it; it is the only other request input the drop rules above read.
    Pure and offline: no request is made. Any failure — an unknown route, a
    lookup that raises — reports "not dropped": this is disclosure, never a
    reason a review fails.
    """
    if "temperature" in wire_stripped_params(model):
        return True
    try:
        bare, route, _, _ = litellm.get_llm_provider(model=model)
        extra = {} if effort is None else {"reasoning_effort": effort}
        sent = litellm.get_optional_params(
            model=bare, custom_llm_provider=route, temperature=temperature, **extra
        )
        unset = litellm.get_optional_params(model=bare, custom_llm_provider=route, **extra)
    except Exception:
        return False
    return "temperature" not in sent and sent == unset


def _mapped_input_window(model: str) -> int | None:
    """The context window litellm's model map records for *model*, or None.

    A lookup failure or a missing/zero entry is "no opinion": the map does not
    know the newest models, and an unknown window must never shrink a budget.
    """
    try:
        info = litellm.get_model_info(model)
    except Exception:
        return None
    window = info.get("max_input_tokens") if isinstance(info, Mapping) else None
    if isinstance(window, bool) or not isinstance(window, int) or window <= 0:
        return None
    return window


def _supports_cache_control(model: str) -> bool:
    """Whether *model*'s route takes an explicit cache_control breakpoint.

    Feature detection, not configuration: the route must be one where litellm
    forwards ``cache_control`` (see :data:`_CACHE_CONTROL_PREFIXES`), and
    litellm's model-capability map must say the model itself caches. Any lookup
    failure (an unknown or freshly released model) means "don't mark" — caching
    is an optimisation, never worth an error.

    That capability map has gaps (it answers False for, say, a dated
    ``vertex_ai/claude-3-5-sonnet@…`` id that does cache). A gap costs a missed
    discount, never a broken call, so the conservative answer stays the right
    one — and the split prefix shape still helps a model we decline to mark.
    """
    if not model.startswith(_CACHE_CONTROL_PREFIXES):
        return False
    try:
        return bool(supports_prompt_caching(model=model))
    except Exception:
        return False


def _prompt_cache_min_tokens(model: str) -> int:
    """The smallest prefix *model* caches, per litellm's model map.

    litellm records the provider's own figure as ``prompt_cache_min_tokens``
    (4,096 for Claude Haiku 4.5 and Opus 4.5, 1,024 for Sonnet 4.5, 2,048 for
    Gemini 2.5 Pro). Any other answer (an unmapped model, a lookup error, no
    field, or a value that is not a positive whole number) is "no opinion" and
    falls back to :data:`_MIN_CACHEABLE_TOKENS`, so a model without the field
    is shaped exactly as before. Never raises: caching is an optimisation.

    The map is read directly rather than through litellm's
    ``get_prompt_cache_min_tokens``, which lets the process-wide
    ``MINIMUM_PROMPT_CACHE_TOKEN_COUNT`` override win over the per-model figure.

    The prefix is measured with the engine's one ``cl100k_base`` encoder, not
    the provider's tokenizer, and counts only the message text, not a forced
    tool schema or message framing. Claude's tokenizer yields more tokens than
    cl100k for the same text, and the schema sits ahead of the system prompt in
    the cached order, so the measure is usually low: near the threshold the
    likelier error is a skipped marker that could have engaged, not a marker
    the provider ignores (which is harmless anyway). When the encoder cannot
    load, the engine's character estimate over-counts instead, which errs
    toward the harmless side.
    """
    try:
        info = litellm.get_model_info(model)
    except Exception:
        return _MIN_CACHEABLE_TOKENS
    value = info.get("prompt_cache_min_tokens") if isinstance(info, Mapping) else None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return _MIN_CACHEABLE_TOKENS
    return value


def _reasoning_tokens(usage: Any) -> int | None:
    """Output tokens the model spent thinking, or None when the route doesn't say.

    litellm normalises this onto ``completion_tokens_details.reasoning_tokens``
    for the routes that report it. Read defensively — a route that omits the
    wrapper, or fills it with a non-number, must not turn a truncation report
    into a crash.

    None rather than 0, because they are different claims: "it never said" and
    "it did no thinking" send a reader to different conclusions about whether the
    ceiling has headroom, and only one of them is knowable here.

    A route that DOES report the breakdown and puts 0 in it has said the second
    one, and that is kept: it is a measurement, and a non-reasoning model landing
    at 0% belongs in the table beside the ones that did not. Booleans are
    excluded explicitly — `True` is an `int` in Python, and a route filling the
    field with a flag would otherwise be read as "one reasoning token".
    """
    details = getattr(usage, "completion_tokens_details", None)
    value = getattr(details, "reasoning_tokens", None)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def _cache_usage(usage: Any) -> tuple[int, int]:
    """Extract (cache_read, cache_creation) token counts from a usage object.

    Anthropic/Bedrock report ``cache_read_input_tokens`` /
    ``cache_creation_input_tokens`` at the top level. Everything else arrives
    through litellm's normalised ``prompt_tokens_details`` wrapper —
    OpenAI-style ``cached_tokens`` (which is also where DeepSeek's
    ``prompt_cache_hit_tokens`` and an OpenRouter response land), plus a write
    count under one of two names: litellm's own ``cache_creation_tokens`` or
    OpenRouter's ``cache_write_tokens``, which litellm passes straight through
    (its wrapper accepts extra fields, and it does not translate the name).

    Every name is checked, because a count that exists but isn't read back
    reports 0 — and in ``--profile`` a zero is indistinguishable from caching
    never having engaged at all. All optional; genuinely absent means 0.
    """
    details = getattr(usage, "prompt_tokens_details", None)

    def _detail(*names: str) -> Any:
        for name in names:
            value = getattr(details, name, None) if details is not None else None
            if value:
                return value
        return None

    cache_read = getattr(usage, "cache_read_input_tokens", None) or _detail("cached_tokens")
    cache_creation = getattr(usage, "cache_creation_input_tokens", None) or _detail(
        "cache_creation_tokens", "cache_write_tokens"
    )
    return int(cache_read or 0), int(cache_creation or 0)


def _estimated_cost_usd(model: str, usage: Any) -> float | None:
    """What litellm's pricing map says this call cost, or None to decline.

    Money is the unit every token count in the profile is a proxy for, and this
    is the one place that holds both the resolved model string the map keys on
    and the usage the price is computed from. The cache counts ride along
    because reads bill at a discount on every route that reports them — pricing
    the same call without them overstates every cached lens.

    Three shapes of "no price", all answered None because they are the same
    claim — "no estimate available" — and a profile that renders a number for
    any of them is lying with more precision than silence:

    - the map has never heard of the model (a brand-new id) and raises;
    - the map half-knows the id and prices it silently at zero (an unversioned
      bedrock id does exactly this — indistinguishable by output from the
      genuinely free routes, so a zero can never be reported as a price);
    - the call reported no usage at all, so there is nothing to price.

    A price is instrumentation, exactly like the capability lookups above: any
    failure in here degrades to None, never to a failed review.
    """
    prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
    completion_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
    if not prompt_tokens and not completion_tokens:
        return None
    cache_read, cache_creation = _cache_usage(usage)
    try:
        prompt_cost, completion_cost = cost_per_token(
            model=model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cache_read_input_tokens=cache_read,
            cache_creation_input_tokens=cache_creation,
        )
    except Exception:  # noqa: BLE001 — an unpriced model is not a failed review
        return None
    total = float(prompt_cost) + float(completion_cost)
    return total if total > 0 else None
