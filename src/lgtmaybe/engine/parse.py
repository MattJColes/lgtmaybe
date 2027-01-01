"""JSON parse + repair for LLM review output.

Tolerates:
- The ``{"findings": [...]}`` structured-output envelope and a bare array alike
- ``<think>...</think>`` reasoning blocks (qwen-style models) before the JSON
- Markdown code fences (```json ... ```)
- Leading/trailing prose — even when it carries stray brackets
- Trailing commas in objects/arrays
- A bare object instead of an array

This matters most for ``openai-compatible`` gateways that don't honour the
``response_format`` JSON-mode hint (see issue #104): the model then answers in
conversational prose around the JSON, and that prose routinely contains brackets
(``"reviewed 3 files [a, b, c]"``). Extraction therefore scans for *balanced*
delimiters that respect JSON string literals, rather than greedily matching the
first ``[`` to the last ``]`` — and never rewrites the bytes inside a string,
so a code fence inside a ``suggestion`` survives intact.

Raises ParseError for unrecoverable input.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterator
from enum import StrEnum
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from lgtmaybe.core.logging import get_logger
from lgtmaybe.core.models import ReviewFinding, Withdrawal

_M = TypeVar("_M", bound=BaseModel)

_log = get_logger(__name__)


class ParseFailure(StrEnum):
    """Which fault produced an unparseable response.

    "It did not parse" is not a diagnosis: a model that answered in prose, one
    that meant to emit JSON and got the syntax wrong, and one that emitted clean
    JSON of a shape nobody asked for are three different problems with three
    different fixes. The parser is the only place that can still tell them
    apart — by the time the engine sees a ``ParseError`` the evidence is gone —
    so it says which, and the reason travels far enough that a run names its own
    cause without anyone re-running it with the raw body captured.

    A ``StrEnum`` because it rides into reason strings and JSON log fields,
    where ``ParseFailure.prose`` would read as a leaked repr.
    """

    empty = "empty"
    """The provider returned nothing at all."""
    prose = "prose"
    """No balanced JSON delimiter ever opened — the model ignored the ask."""
    malformed_json = "malformed_json"
    """JSON was attempted and does not decode."""
    not_findings = "not_findings"
    """Valid JSON that was never findings-shaped."""
    schema = "schema"
    """Findings-shaped, but rejected by the strict schema."""
    truncated = "truncated"
    """Cut off mid-JSON — the model ran out of output tokens."""


class ParseError(Exception):
    """Raised when the LLM response cannot be parsed into findings.

    ``shape`` names which fault it was (see ``ParseFailure``). ``truncated``
    predates it and remains the flag callers branch on — a response cut off
    mid-JSON is not a badly-behaved model, and the salvage below applies only to
    it — but it is now *derived* from the shape rather than tracked beside it,
    so the two can never disagree about the same failure.

    ``recovered`` carries the findings the model finished emitting before a
    truncation — real, schema-valid work worth posting. It rides on the error
    rather than being returned, because a caller must not be able to take the
    salvage without also seeing that the lens was cut short.

    The offending text is deliberately *not* carried here. Every caller parses
    text it already holds, so a ``raw`` field would hand back its own argument —
    and keeping the provider's body out of this module is what lets it stay
    free of logging, config and redaction concerns.
    """

    def __init__(
        self,
        message: str,
        *,
        shape: ParseFailure,
        recovered: list[ReviewFinding] | None = None,
    ) -> None:
        super().__init__(message)
        self.shape = shape
        self.recovered = recovered or []

    @property
    def truncated(self) -> bool:
        return self.shape is ParseFailure.truncated


# Regex to strip trailing commas before ] or }
_TRAILING_COMMA_RE = re.compile(r",\s*([}\]])")

# Reasoning blocks emitted by "thinking" models (qwen3.x etc.) — stripped before
# we look for JSON so their contents can't be mistaken for the answer.
_THINK_RE = re.compile(r"<think(?:ing)?>.*?</think(?:ing)?>", re.DOTALL | re.IGNORECASE)

_CLOSER = {"{": "}", "[": "]"}


def _strip_think_blocks(text: str) -> str:
    """Remove <think>...</think> reasoning blocks."""
    return _THINK_RE.sub("", text)


def _outside_strings(text: str, start: int = 0) -> Iterator[tuple[int, str]]:
    """Yield ``(index, char)`` for each character of *text* outside a string literal.

    The single home of the quote/escape state machine this module sells as its
    whole point: a brace inside a ``suggestion`` is data, not nesting. Both
    delimiter walks below read it, so a fix to the invariant can no longer be a
    silent bug in the other one.
    """
    in_string = escaped = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
        else:
            yield i, ch


def _balanced_spans(text: str) -> Iterator[str]:
    """Yield balanced container spans in opening order with one text walk."""
    starts: list[int] = []
    stacks: dict[str, list[int]] = {opener: [] for opener in _CLOSER}
    ends: dict[int, int] = {}
    open_for = {closer: opener for opener, closer in _CLOSER.items()}
    for i, ch in _outside_strings(text):
        if ch in stacks:
            starts.append(i)
            stacks[ch].append(i)
        elif opener := open_for.get(ch):
            if stacks[opener]:
                ends[stacks[opener].pop()] = i + 1
    for start in starts:
        if end := ends.get(start):
            yield text[start:end]


def _strip_trailing_commas(text: str) -> str:
    """Remove trailing commas outside JSON string literals."""
    outside_commas = {i for i, ch in _outside_strings(text) if ch == ","}
    return _TRAILING_COMMA_RE.sub(
        lambda match: match.group(1) if match.start() in outside_commas else match.group(0),
        text,
    )


def iter_json_values(raw: str) -> Iterator[Any]:
    """Yield every JSON value recoverable from *raw*, most-likely first.

    Tries the whole think-stripped text first (clean JSON, no rewriting), then
    each balanced ``{``/``[`` span in order. Trailing commas are repaired before
    parsing. Spans that don't parse are skipped. The caller picks the value whose
    *shape* it wants, so embedded prose JSON (a stray ``["a", "b"]``) can be
    passed over in favour of the real payload.
    """
    text = _strip_think_blocks(raw).strip()
    if not text:
        return

    seen: set[str] = set()

    def _try(candidate: str) -> Iterator[Any]:
        if candidate in seen:
            return
        seen.add(candidate)
        try:
            yield json.loads(candidate)
        except json.JSONDecodeError:
            if _TRAILING_COMMA_RE.search(candidate) is None:
                return
            repaired = _strip_trailing_commas(candidate)
            if repaired == candidate or repaired in seen:
                return
            seen.add(repaired)
            try:
                yield json.loads(repaired)
            except json.JSONDecodeError:
                return

    yield from _try(text)
    for span in _balanced_spans(text):
        yield from _try(span)


def _classify(raw: str) -> ParseFailure:
    """Which non-truncation fault *raw* is, told apart by how far it got.

    Cold path only — reached once a call has already failed, so re-walking the
    text costs nothing next to the model call that produced it. Written as its
    own walk rather than by instrumenting ``iter_json_values``, whose signature
    is shared with reflection, ``parse_structured`` and the truncation salvage;
    none of them want a second return value to answer a question only the
    failure path asks.

    The whole-text candidate ``iter_json_values`` tries first is deliberately
    *not* counted as an attempt at JSON: prose is text that does not decode, so
    counting it would make every prose response look like broken JSON. Only a
    balanced delimiter is evidence the model reached for a container at all —
    and only one carrying a quote, because the reason extraction scans for
    balanced spans in the first place is that prose is full of brackets that are
    not JSON (``reviewed 3 files [a, b, c]``). A findings payload cannot exist
    without a quoted key, so a span with no quote in it never was one, and
    calling it malformed would send the reader hunting a syntax bug in a model
    that never attempted the format.
    """
    text = _strip_think_blocks(raw).strip()
    if not text:
        return ParseFailure.empty
    # A complete scalar (``42``, ``true``, ``null``, ``"no findings"``) is valid
    # JSON with no container to find, so the span walk below would call it prose.
    # Checked first: reaching here at all means nothing findings-shaped
    # validated, so whatever this decodes to was never findings.
    try:
        json.loads(text)
    except json.JSONDecodeError:
        pass
    else:
        return ParseFailure.not_findings
    spans = [span for span in _balanced_spans(text) if '"' in span]
    if not spans:
        return ParseFailure.prose
    for span in spans:
        try:
            json.loads(_strip_trailing_commas(span))
        except json.JSONDecodeError:
            continue
        # Something decoded, so the syntax was fine and the shape was not — the
        # findings-shaped candidates are already exhausted by the caller.
        return ParseFailure.not_findings
    return ParseFailure.malformed_json


def _is_unterminated(text: str) -> bool:
    """True when *text* opens a JSON container it never closes.

    The provider-independent truncation signal, and the only one available when
    the route misreports why it stopped: litellm rewrites a finish reason it
    doesn't recognise to ``stop`` (OpenRouter answers ``error`` on a ceiling
    hit), so the response arrives looking clean and cut off in the same breath.

    String-aware, so a bracket inside a ``suggestion`` or a prose aside
    (``"reviewed [a, b"``) is data, not an unclosed container. Only consulted
    once parsing has already failed — a balanced payload followed by stray
    prose parses fine and never reaches here.

    Once a complete container closes, only a following JSON-looking opener that
    never closes (a chatter object before a cut-off envelope) counts: prose
    after a complete answer can carry an unmatched bracket of its own.
    """
    depth = 0
    opened = False
    end_at: int | None = None
    for index, ch in _outside_strings(text):
        if ch in _CLOSER:
            depth += 1
            opened = True
        elif ch in _CLOSER.values():
            if depth == 0:
                continue
            depth -= 1
            if depth == 0:
                end_at = index + 1
                break
    if depth > 0 and end_at is None:
        return True
    if not opened or end_at is None:
        return False
    return _tail_has_cut_container(text[end_at:])


def _tail_has_cut_container(tail: str) -> bool:
    """True when JSON-looking text after a closed container opens and never closes.

    Scanned across the whole tail, not only its first character: a short prose
    word can precede a cut-off envelope. An opener must be followed by a JSON
    value start (object/array/string/close), so a prose citation like ``[1]``
    does not count.
    """
    for index, ch in _outside_strings(tail):
        if ch not in _CLOSER:
            continue
        rest = tail[index + 1 :].lstrip()
        if not rest or rest[0] not in '"{[]}':
            continue
        if _opens_unclosed_container(tail[index:]):
            return True
    return False


def _opens_unclosed_container(text: str) -> bool:
    """True when the container *text* opens is never closed."""
    depth = 0
    opened = False
    for _, ch in _outside_strings(text):
        if ch in _CLOSER:
            depth += 1
            opened = True
        elif ch in _CLOSER.values():
            if depth == 0:
                continue
            depth -= 1
            if depth == 0:
                return False
    return opened and depth > 0


def _as_findings_list(data: Any) -> list[Any] | None:
    """Return *data* as a findings list if it is findings-shaped, else None.

    Accepts the ``{"findings": [...]}`` envelope, a bare object (a single
    finding), an empty list, or a list of objects. A list of non-objects (e.g. a
    stray ``["security", "perf"]`` from the prose) is *not* findings-shaped.
    """
    if isinstance(data, dict):
        findings = data.get("findings")
        if isinstance(findings, list):
            return findings
        return [data]  # a bare single finding object
    if isinstance(data, list):
        return data if all(isinstance(item, dict) for item in data) else None
    return None


def _is_container(value: Any) -> bool:
    """Whether *value* is a whole findings payload rather than one finding.

    The ``{"findings": [...]}`` envelope or a bare array — both of which a model
    can only emit once it has closed them, so seeing one means nothing was cut
    off. A lone object is the ambiguous case: the entire answer when the model
    found exactly one issue, or the first survivor of a truncated array.
    """
    if isinstance(value, list):
        return True
    return isinstance(value, dict) and isinstance(value.get("findings"), list)


# Fields the engine derives after parsing (re-anchoring and reflection), so a
# reviewing model's own value is meaningless — and, since they sit on the schema
# the lens call advertises, a model will fill them in anyway. Claude scores
# `confidence` on 0-100, which failed the strict 0-10 bound and took every
# finding in the lens down with it. The same three `reflect` hides from the
# auditor. `category` is deliberately NOT here: a merged lens reads the model's
# per-finding attribution.
_ENGINE_OWNED = frozenset({"anchored", "broad", "confidence"})


def _validate_finding(item: Any) -> ReviewFinding:
    """*item* as a ReviewFinding, with any engine-owned field the model wrote dropped."""
    if isinstance(item, dict):
        item = {k: v for k, v in item.items() if k not in _ENGINE_OWNED}
    return ReviewFinding.model_validate(item)


def _recover_complete_findings(raw: str) -> list[ReviewFinding]:
    """Every valid finding the model finished emitting before it was cut off.

    Findings already generated, already paid for, and already validated against
    the strict schema — dropping them loses real signal, and a half-written
    trailing object simply fails validation and is left out rather than guessed
    at. Order follows the response, so the salvaged findings read as the model
    emitted them.
    """
    recovered: list[ReviewFinding] = []
    for value in iter_json_values(raw):
        if not isinstance(value, dict) or _is_container(value):
            continue
        try:
            recovered.append(_validate_finding(value))
        except Exception:  # noqa: S110 — a non-finding object is simply not one
            continue
    return recovered


def coerce_needs(value: object) -> list[str]:
    """Normalise a ``needs`` value into a clean list of non-empty path/symbol strings.

    Tolerates a caller that omits it (None), emits a single string, or includes
    blank/non-string entries — so a sloppy ``needs`` never raises, it just yields
    the paths worth fetching. Shared by the two places a model may defer: a
    reflection verdict (``reflect._parse_verdicts``) and a review lens's findings
    envelope (:func:`parse_needs`), so both read a deferral identically.
    """
    if value is None:
        return []
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


def parse_needs(raw: str) -> list[str]:
    """The ``needs`` deferral a review lens put on its findings envelope, else [].

    A lens that cannot decide without seeing code outside the diff answers
    ``{"findings": [...], "needs": [...]}`` — the paths (or symbols) it must
    read. Extraction is the same lenient walk :func:`parse_findings` uses, so a
    fenced or prose-wrapped answer still defers; the values go through
    :func:`coerce_needs`, so a malformed one degrades to "no deferral" rather
    than raising. ``parse_findings`` ignores the extra key, so the two are read
    independently from the one response.
    """
    for value in iter_json_values(raw):
        if isinstance(value, dict) and value.get("needs") is not None:
            return coerce_needs(value["needs"])
    return []


def _withdrawals_of(items: Any) -> list[Withdrawal]:
    """*items* (an envelope's ``withdraw`` value) as validated withdrawals.

    Each entry is validated on its own (strict, so ``"0"`` is no index): a
    negative or non-integer index, a blank reason or a drifted field drops that
    entry only. A value that is not a list is no withdrawal at all.
    """
    if not isinstance(items, list):
        return []
    parsed: list[Withdrawal] = []
    for item in items:
        try:
            parsed.append(Withdrawal.model_validate(item, strict=True))
        except ValidationError:
            continue
    return parsed


def _is_envelope(value: Any) -> bool:
    """Whether *value* is a ``{"findings": [...]}`` envelope object."""
    return isinstance(value, dict) and isinstance(value.get("findings"), list)


def parse_rerun(raw: str) -> tuple[list[ReviewFinding], list[Withdrawal]]:
    """A retrieval re-run's findings and ``withdraw`` list, read from ONE envelope.

    The findings are parsed exactly as :func:`parse_findings` reads them, and the
    withdrawals come from the very envelope those findings came from, never from
    some other object in the reply: an example ``{"withdraw": [...]}`` ahead of
    the real answer must not take back a finding the answer keeps. Two
    different envelopes in one reply are ambiguous (which is the answer?), and
    a wrong guess deletes a real finding, so then nothing is withdrawn. A bare
    array or lone finding carries no withdrawals.

    Whether an index is in range, and whether its finding may be withdrawn, is
    the engine's call (``engine/withdraw.py``): only it holds the list the index
    points into.

    Raises:
        ParseError: exactly when :func:`parse_findings` would.
    """
    findings, source = _parse_findings_from(raw)
    if not _is_envelope(source):
        return findings, []
    envelopes = {
        json.dumps(value, sort_keys=True) for value in iter_json_values(raw) if _is_envelope(value)
    }
    if len(envelopes) > 1:
        _log.warning(
            "re-run reply held more than one findings envelope; ignoring its withdrawals",
            extra={"envelopes": len(envelopes)},
        )
        return findings, []
    return findings, _withdrawals_of(source.get("withdraw"))


def parse_findings(raw: str) -> list[ReviewFinding]:
    """Parse *raw* LLM text into a list of ReviewFinding objects.

    Accepts the ``{"findings": [...]}`` structured-output envelope or a bare
    array, with reasoning blocks, fences, prose (even bracket-bearing prose), and
    trailing commas tolerated. Each finding is validated on its own: an invalid
    one is dropped (and logged) while its valid siblings are kept.

    Raises:
        ParseError: if the text cannot be recovered into valid findings.
    """
    return _parse_findings_from(raw)[0]


def _parse_findings_from(raw: str) -> tuple[list[ReviewFinding], Any]:
    """:func:`parse_findings`, plus the JSON value the findings were read from.

    The value is the envelope or array that supplied them, or None for a lone
    finding object. :func:`parse_rerun` reads ``withdraw`` off that same value,
    so the two can never come from different objects in one reply.
    """
    if not raw or not raw.strip():
        raise ParseError("Empty response from provider", shape=ParseFailure.empty)

    # A findings-shaped candidate can still fail validation — e.g. a small model
    # emits a chatter object ({"note": "found 1 issue"}) before the real envelope,
    # and `_as_findings_list` treats any bare dict as a single finding. Keep trying
    # later candidates instead of aborting on the first that doesn't validate, so
    # the real `{"findings": [...]}` that follows is still recovered.
    last_error: Exception | None = None
    # A bare object is only the whole answer when nothing was cut off. In a
    # truncated array it is the FIRST of several complete findings, and returning
    # it here would report a fraction of the lens as the whole of it — silently,
    # with no notice, which is the one outcome worth more than the findings.
    # Held back until the truncation question is settled below.
    single: list[ReviewFinding] | None = None
    # An empty envelope may be the prompt's own "nothing clears the bar" example
    # quoted in prose; hold it and keep looking for a real one.
    empty_container: tuple[list[ReviewFinding], object] | None = None
    for value in iter_json_values(raw):
        items = _as_findings_list(value)
        if items is None:
            continue
        # Item by item: one rejected finding (an unknown severity, `line: 0`, an
        # extra field) must not take its valid siblings down with it.
        parsed: list[ReviewFinding] = []
        rejected: list[ValidationError] = []
        for item in items:
            try:
                parsed.append(_validate_finding(item))
            except ValidationError as exc:
                rejected.append(exc)
        if rejected and not parsed:
            last_error = rejected[0]
            continue
        if rejected:
            # Field locations and error types only — never the input values,
            # which are the provider's body.
            _log.warning(
                "dropped findings that failed validation",
                extra={
                    "rejected": len(rejected),
                    "kept": len(parsed),
                    "errors": sorted(
                        {
                            f"{'.'.join(map(str, err['loc']))}: {err['type']}"
                            for exc in rejected
                            for err in exc.errors()
                        }
                    ),
                },
            )
        if _is_container(value):
            if parsed:
                return parsed, value
            if empty_container is None:
                empty_container = (parsed, value)
            continue
        single = single if single is not None else parsed

    # Checked BEFORE returning a bare object or reporting the validation error
    # below, both of which a truncated response also produces: a cut-off array
    # still holds complete earlier objects, and the first of those parses as a
    # bare single finding — validating (and masking the truncation) or failing
    # the schema (a symptom reported in place of the cause).
    if _is_unterminated(_strip_think_blocks(raw)):
        raise ParseError(
            "Response ended mid-JSON: the model ran out of output tokens",
            shape=ParseFailure.truncated,
            recovered=_recover_complete_findings(raw),
        )
    if single is not None:
        return single, None
    if empty_container is not None:
        return empty_container
    if last_error is not None:
        # Something WAS findings-shaped and the strict schema refused it, which
        # `_classify` cannot see: by its lights the payload decoded fine.
        raise ParseError(
            f"Finding validation failed: {last_error}", shape=ParseFailure.schema
        ) from last_error
    raise ParseError("Cannot parse JSON findings from response", shape=_classify(raw))


def parse_structured(
    raw: str, result_model: type[_M], wanted: Callable[[dict[str, Any]], bool]
) -> _M | None:
    """Leniently extract the first *wanted* JSON object from *raw*; None when absent."""
    for data in iter_json_values(raw):
        if not isinstance(data, dict) or not wanted(data):
            continue
        try:
            return result_model.model_validate(
                {k: v for k, v in data.items() if k in result_model.model_fields}
            )
        except Exception:  # noqa: BLE001 — fall through to the raw-text fallback
            continue
    return None
