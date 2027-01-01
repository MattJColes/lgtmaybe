"""A lens call that blows its OUTPUT ceiling is retried SMALLER too.

Sibling of ``test_timeout_split``. A wall timeout and a blown `max_tokens`
ceiling say the same thing about the payload — one call was asked to cover more
than it could finish — so they earn the same remedy: split the batch and review
the pieces. Before this, a ceiling hit failed the whole lens, and a real dogfood
run lost three of four lenses to it.

Two wrinkles the timeout does not have:

- A truncated response is a *partial answer*, so the findings the model completed
  before the cut travel with the failure and are kept.
- The split is not guaranteed to fix it. A reasoning model spends the same
  `max_tokens` budget on thought, so a fifteen-line diff can truncate too. A
  piece that truncates again is a reachable state, not a theoretical one, and it
  must terminate naming the lever that can actually move — never recurse.
- When the numbers say the ceiling went on thought, the split is skipped
  outright: it cannot help, and attempting it re-spends the ceiling per piece.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import pytest

from lgtmaybe.core.models import (
    DirectoryRule,
    PRContext,
    Provider,
    ProviderResult,
    ReviewCategory,
    ReviewConfig,
    Severity,
)
from lgtmaybe.core.ports import Message, ProviderTruncated
from lgtmaybe.engine import LLMReviewEngine, clear_interrupt, request_interrupt
from lgtmaybe.engine.engine import ReviewIncompleteError
from lgtmaybe.providers.factory import build_provider
from lgtmaybe.providers.litellm_provider import _EFFORT_FLOOR, LiteLLMProvider
from tests.fakes import FakeProvider, RecoveringFakeProvider

_TWO_FILE_DIFF = """diff --git a/one.py b/one.py
--- a/one.py
+++ b/one.py
@@ -1,2 +1,4 @@
 import os
+first_change = os.getcwd()
+early_change = os.sep
 print(os.name)
diff --git a/two.py b/two.py
--- a/two.py
+++ b/two.py
@@ -1,2 +1,3 @@
 import sys
+second_change = sys.maxsize
 print(sys.argv)
"""

_ONE_FILE_ONE_HUNK = """diff --git a/one.py b/one.py
--- a/one.py
+++ b/one.py
@@ -1,2 +1,3 @@
 import os
+first_change = os.getcwd()
 print(os.name)
"""

# The adapter's real wording (litellm_provider._map_response): the ceiling named
# is `max_tokens` — in the run that prompted this it was lgtmaybe's own
# configured 16,384 against a model good for 65,536 — and the reasoning count is
# what explains a small diff truncating at all.
_CEILING = (
    "response hit the 16384-token `max_tokens` ceiling (16200 reasoning) before "
    "finishing — the batch is re-reviewed in smaller pieces automatically, so a lens "
    "that keeps doing it is usually generation instability in the model, which a "
    "higher ceiling makes more expensive rather than prevents"
)


# The same failure, but the numbers say the ceiling went on *thought*. Measured
# on a real self-review: five of nine calls spent 25,963–35,463 tokens reasoning
# against a 32,768 ceiling, i.e. the whole budget, before writing one finding.
_REASONING_CEILING = 32768
_REASONING_SPENT = 32194


def _ctx(diff: str, files: list[str]) -> PRContext:
    return PRContext(
        diff=diff,
        changed_files=files,
        base_sha="b",
        head_sha="h",
        repo="o/r",
        pr_number=1,
    )


def _cfg(**overrides: Any) -> ReviewConfig:
    return ReviewConfig(
        provider=Provider.openrouter,
        model="deepseek/deepseek-v4-pro",
        categories=[ReviewCategory.security],
        reflect=False,
        **overrides,
    )


def _finding(path: str, anchor: str, title: str) -> dict[str, Any]:
    return {
        "path": path,
        "line": 2,
        "severity": "medium",
        "title": title,
        "body": "the new binding is never validated",
        "anchor": anchor,
        "failure_scenario": "A caller reads the new binding before it is set.",
    }


def _finding_json(path: str, anchor: str, title: str | None = None) -> str:
    return json.dumps({"findings": [_finding(path, anchor, title or f"unchecked value in {path}")]})


def _cut_off_json(path: str, anchor: str, title: str) -> str:
    """One complete finding, then a second the ceiling chopped mid-object."""
    return '{"findings": [' + json.dumps(_finding(path, anchor, title)) + ', {"path": "one.py", "li'


# Which files' CHANGES a call was given — not merely which paths it names.
# Every call also names the files it was NOT shown (the not-shown manifest), so a
# filename appearing in the prompt no longer means its diff is in it. These fakes
# decide "was this the whole batch or one piece?", so they have to look at the
# added lines.
_ADDED = {
    "one.py": "first_change = os.getcwd()",
    "two.py": "second_change = sys.maxsize",
}


def _shows(diff: str, *paths: str) -> bool:
    return all(_ADDED[path] in diff for path in paths)


class _TruncatesUntilSmaller(FakeProvider):
    """Blows the output ceiling while both files ride one call; answers a half.

    The real shape of the failure: the payload, not the provider, asked for more
    output than one generation could hold.
    """

    def __init__(self, partial: str = "") -> None:
        super().__init__()
        self.diffs: list[str] = []
        self._partial = partial

    def complete(self, messages: list[Message], model: str, **opts: Any) -> ProviderResult:
        diff = "\n".join(str(m.get("content", "")) for m in messages)
        self.diffs.append(diff)
        if _shows(diff, "one.py", "two.py"):
            raise ProviderTruncated(_CEILING, text=self._partial)
        path = "one.py" if _shows(diff, "one.py") else "two.py"
        anchor = "first_change = os.getcwd()" if path == "one.py" else "second_change = sys.maxsize"
        return ProviderResult(text=_finding_json(path, anchor), input_tokens=5, output_tokens=5)


def test_an_over_ceiling_batch_is_split_and_its_halves_reviewed() -> None:
    """The remedy the error message tells a human to apply by hand, automated."""
    provider = _TruncatesUntilSmaller()
    findings, _summary = LLMReviewEngine(provider).review(
        _ctx(_TWO_FILE_DIFF, ["one.py", "two.py"]), _cfg()
    )

    assert sorted(f.path for f in findings) == ["one.py", "two.py"]
    # The oversized call, then one per half — never the same oversized payload twice.
    assert len(provider.diffs) == 3
    assert sum(_shows(d, "one.py", "two.py") for d in provider.diffs) == 1


def test_findings_completed_before_the_cut_survive_the_split() -> None:
    """A truncated response is a partial answer, not a non-answer.

    The findings the model finished emitting are real, schema-valid, already-paid-for
    work. The parse path already salvages them; the exception path threw them away.
    """
    partial = _cut_off_json("one.py", "early_change = os.sep", "sep is never validated")
    findings, _summary = LLMReviewEngine(_TruncatesUntilSmaller(partial)).review(
        _ctx(_TWO_FILE_DIFF, ["one.py", "two.py"]), _cfg()
    )

    titles = sorted(f.title for f in findings)
    assert "sep is never validated" in titles  # salvaged from the cut-off response
    assert "unchecked value in two.py" in titles  # produced by the split
    # Salvage is stamped like any other finding — it is posted like any other.
    salvaged = next(f for f in findings if f.title == "sep is never validated")
    assert salvaged.category == ReviewCategory.security.value
    assert salvaged.anchored


def test_a_piece_that_truncates_again_is_not_split_further() -> None:
    """One split level, then the failure stands.

    A reachable state, not a theoretical one: a reasoning model spends the same
    `max_tokens` budget on thought, so a piece can exhaust the cap however small
    it is. An unbounded cascade would then spend the whole review chasing a size
    that does not exist — so it stops, and says which lever is left.
    """

    class _AlwaysTruncates(FakeProvider):
        def __init__(self) -> None:
            super().__init__()
            self.diffs: list[str] = []

        def complete(self, messages: list[Message], model: str, **opts: Any) -> ProviderResult:
            self.diffs.append("\n".join(str(m.get("content", "")) for m in messages))
            raise ProviderTruncated(_CEILING, text="")

    provider = _AlwaysTruncates()
    with pytest.raises(ReviewIncompleteError) as exc_info:
        LLMReviewEngine(provider).review(_ctx(_TWO_FILE_DIFF, ["one.py", "two.py"]), _cfg())

    assert len(provider.diffs) == 3  # the batch, then its two halves — and stop
    assert "`max_tokens`" in str(exc_info.value)


def test_an_unsplittable_batch_reports_the_ceiling_with_its_salvage() -> None:
    """A single-hunk file has nothing smaller to try.

    It must report the ceiling rather than loop — and still keep what the model
    completed, exactly as the parse path does for a truncated body.
    """

    class _TruncatesOnce(FakeProvider):
        def __init__(self) -> None:
            super().__init__()
            self.diffs: list[str] = []

        def complete(self, messages: list[Message], model: str, **opts: Any) -> ProviderResult:
            self.diffs.append("\n".join(str(m.get("content", "")) for m in messages))
            raise ProviderTruncated(
                _CEILING,
                text=_cut_off_json(
                    "one.py", "first_change = os.getcwd()", "cwd is never validated"
                ),
            )

    provider = _TruncatesOnce()
    findings, summary = LLMReviewEngine(provider).review(
        _ctx(_ONE_FILE_ONE_HUNK, ["one.py"]), _cfg()
    )

    assert len(provider.diffs) == 1  # nothing smaller to try — no recursion
    assert [f.title for f in findings] == ["cwd is never validated"]
    # A partial lens is still a failed lens: the notice fires, so a half-answer is
    # never read as a clean bill of health.
    assert "results may be incomplete" in summary
    # And it names the lever that can still move. Shrinking is spent, so pointing
    # only at `max_input_tokens` would be advice the reader has already taken.
    assert "`max_tokens`" in summary


def test_an_unsplittable_parser_detected_truncation_reports_with_its_salvage() -> None:
    """Nothing smaller to try, so it reports — and does not assert a ceiling.

    The single-hunk twin of the split tests below. Two things it pins:

    - it terminates rather than looping, keeping what the model completed;
    - it does NOT claim a `max_tokens` hit. The adapter's error says that because
      it has proof; here the route called the call finished and the body merely
      stops, so naming a ceiling sends the reader to raise a number that may not
      be the one they hit. The old wording asserted it anyway, and printed
      `output_tokens` as though it were that ceiling.
    """
    provider = FakeProvider(
        result=ProviderResult(
            text=_cut_off_json("one.py", "first_change = os.getcwd()", "cwd is never validated"),
            input_tokens=10,
            output_tokens=16_384,
        )
    )

    findings, summary = LLMReviewEngine(provider).review(
        _ctx(_ONE_FILE_ONE_HUNK, ["one.py"]), _cfg()
    )

    assert [f.title for f in findings] == ["cwd is never validated"]
    assert "results may be incomplete" in summary
    assert "stopped mid-answer" in summary
    assert "`max_tokens` ceiling" not in summary


class _TruncatesOnReasoning(FakeProvider):
    """Every call spends the whole ceiling thinking, whatever the payload is.

    The shape issue #348 measured: a reasoning model's thinking budget is the
    same `max_tokens` ceiling, and it does not shrink when the diff does.
    """

    def __init__(self, partial: str = "") -> None:
        super().__init__()
        self.diffs: list[str] = []
        self._partial = partial

    def complete(self, messages: list[Message], model: str, **opts: Any) -> ProviderResult:
        self.diffs.append("\n".join(str(m.get("content", "")) for m in messages))
        raise ProviderTruncated(
            _CEILING,
            text=self._partial,
            reasoning_tokens=_REASONING_SPENT,
            output_tokens=_REASONING_CEILING,
        )


def test_a_reasoning_dominated_truncation_is_not_split() -> None:
    """Splitting cannot shrink a thinking budget, so it is not attempted.

    Halving the diff halves the payload, not the reasoning the model does before
    it answers — issue #348 recorded a fifteen-line diff truncating at the same
    ceiling. Splitting anyway burns the full ceiling again on every piece and
    fails identically, which is pure added latency on an already-slow review.
    """
    provider = _TruncatesOnReasoning()
    with pytest.raises(ReviewIncompleteError) as exc_info:
        LLMReviewEngine(provider).review(_ctx(_TWO_FILE_DIFF, ["one.py", "two.py"]), _cfg())

    assert len(provider.diffs) == 1  # the batch — and no pieces
    # And it names the lever that can actually move. `max_tokens` cannot: the cap
    # does not separate thinking from answering, so raising it buys more thought.
    assert "reasoning_effort" in str(exc_info.value)


def test_a_reasoning_dominated_truncation_keeps_its_salvage() -> None:
    """Not splitting must not become "not salvaging".

    The findings the model completed before the cut are real, already-paid-for
    work on every path — the one that splits and the one that gives up on size.
    """
    partial = _cut_off_json("one.py", "early_change = os.sep", "sep is never validated")
    findings, summary = LLMReviewEngine(_TruncatesOnReasoning(partial)).review(
        _ctx(_TWO_FILE_DIFF, ["one.py", "two.py"]), _cfg()
    )

    assert [f.title for f in findings] == ["sep is never validated"]
    assert "results may be incomplete" in summary
    assert "reasoning_effort" in summary


def test_a_reasoning_dominated_truncation_offers_the_cap_as_well() -> None:
    """Naming only `reasoning_effort` states the pessimistic case as fact.

    Two different failures produce identical numbers. Thinking that *expands to
    fill* whatever ceiling it is given is immune to a bigger cap — the case
    issue #348 measured, and the one where lowering the effort is the only move.
    Thinking with a bounded natural size that merely exceeds this ceiling is the
    opposite: raising the cap fixes it outright, and lowering the effort buys
    the fix in review quality instead. One truncation cannot tell the two apart
    — only re-running at a higher cap can — so the reader is handed both levers
    rather than the pessimistic one asserted as proven.
    """
    with pytest.raises(ReviewIncompleteError) as exc_info:
        LLMReviewEngine(_TruncatesOnReasoning()).review(
            _ctx(_TWO_FILE_DIFF, ["one.py", "two.py"]), _cfg()
        )

    reason = str(exc_info.value)
    assert "reasoning_effort" in reason
    assert "raise `max_tokens`" in reason


def test_a_truncation_that_spent_its_ceiling_on_findings_is_still_split() -> None:
    """The output-length truncation the split was built for is untouched.

    A model that thought briefly and then wrote to the ceiling really did have
    more to say than one response could hold — for that one, less to cover is
    exactly the fix.
    """

    class _TruncatesWithLittleThought(_TruncatesUntilSmaller):
        def complete(self, messages: list[Message], model: str, **opts: Any) -> ProviderResult:
            diff = "\n".join(str(m.get("content", "")) for m in messages)
            if _shows(diff, "one.py", "two.py"):
                self.diffs.append(diff)
                raise ProviderTruncated(
                    _CEILING,
                    text="",
                    reasoning_tokens=2048,
                    output_tokens=_REASONING_CEILING,
                )
            return super().complete(messages, model, **opts)

    provider = _TruncatesWithLittleThought()
    findings, _summary = LLMReviewEngine(provider).review(
        _ctx(_TWO_FILE_DIFF, ["one.py", "two.py"]), _cfg()
    )

    assert sorted(f.path for f in findings) == ["one.py", "two.py"]
    assert len(provider.diffs) == 3  # the batch, then one call per half


def test_a_piece_that_truncates_on_reasoning_names_the_lever_too() -> None:
    """The diagnosis has to reach the piece, not only the whole batch.

    A piece has nothing smaller to try, so it reports and stops either way — but
    *what* it reports is the only thing the reader gets. Falling through to the
    generic "raise `max_tokens`" there would send them to the one knob that
    provably does not move this, after the split has already been paid for.

    The batch's own truncation is answer-shaped (little thinking), so the split
    is right to happen; the pieces are where the thinking wall shows up.
    """

    class _BatchRunsLongThenPiecesRunDeep(FakeProvider):
        def __init__(self) -> None:
            super().__init__()
            self.diffs: list[str] = []

        def complete(self, messages: list[Message], model: str, **opts: Any) -> ProviderResult:
            diff = "\n".join(str(m.get("content", "")) for m in messages)
            self.diffs.append(diff)
            whole_batch = _shows(diff, "one.py", "two.py")
            raise ProviderTruncated(
                _CEILING,
                text="",
                reasoning_tokens=2048 if whole_batch else _REASONING_SPENT,
                output_tokens=_REASONING_CEILING,
            )

    provider = _BatchRunsLongThenPiecesRunDeep()
    with pytest.raises(ReviewIncompleteError) as exc_info:
        LLMReviewEngine(provider).review(_ctx(_TWO_FILE_DIFF, ["one.py", "two.py"]), _cfg())

    assert len(provider.diffs) == 3  # the batch, then its two halves — and stop
    assert "reasoning_effort" in str(exc_info.value)


def test_a_truncation_with_no_reasoning_breakdown_is_still_split() -> None:
    """Silence from the route is not evidence of thinking.

    Most routes report no reasoning count at all. Reading that as "reasoning
    dominated" would switch off the split for every provider that stays quiet.
    """
    provider = _TruncatesUntilSmaller()
    findings, _summary = LLMReviewEngine(provider).review(
        _ctx(_TWO_FILE_DIFF, ["one.py", "two.py"]), _cfg()
    )

    assert sorted(f.path for f in findings) == ["one.py", "two.py"]
    assert len(provider.diffs) == 3


def test_a_piece_that_fails_is_still_reported() -> None:
    """Half a batch reviewed is not a reviewed batch — the notice still fires."""

    class _OneHalfRefuses(FakeProvider):
        def complete(self, messages: list[Message], model: str, **opts: Any) -> ProviderResult:
            diff = "\n".join(str(m.get("content", "")) for m in messages)
            if _shows(diff, "one.py", "two.py"):
                raise ProviderTruncated(_CEILING, text="")
            if _shows(diff, "two.py"):
                raise RuntimeError("insufficient_quota")
            return ProviderResult(
                text=_finding_json("one.py", "first_change = os.getcwd()"),
                input_tokens=5,
                output_tokens=5,
            )

    findings, summary = LLMReviewEngine(_OneHalfRefuses()).review(
        _ctx(_TWO_FILE_DIFF, ["one.py", "two.py"]), _cfg()
    )

    assert [f.path for f in findings] == ["one.py"]  # the half that answered
    assert "results may be incomplete" in summary
    assert "insufficient_quota" in summary  # naming the piece's real failure


# ---------------------------------------------------------------------------
# A flaked piece must keep its retry even when a fallback model is configured
# ---------------------------------------------------------------------------

_FALLBACK = "the-fallback"


class _SplitsThenPieceBFlakes(RecoveringFakeProvider):
    """Truncates the whole batch, answers piece a, 429s piece b exactly once.

    The shape of issue #759: the split WORKED — the payload shrank and one piece
    answered — and the failure that remains is a transient provider blip on the
    other piece. A fallback model is on offer, and what it does when asked is
    the fake's parameter, so both halves of the bug are reachable: the fallback
    truncating (its error replaced the piece reason) and the fallback flaking
    (the rescue re-ran the oversized whole batch).
    """

    def __init__(self, fallback_truncates: bool) -> None:
        super().__init__()
        self.diffs: list[str] = []
        self.fallback_model = _FALLBACK
        self._fallback_truncates = fallback_truncates
        self._piece_b_flaked = False

    def escalate_model(self) -> str | None:
        return self.fallback_model

    def complete(self, messages: list[Message], model: str, **opts: Any) -> ProviderResult:
        diff = "\n".join(str(m.get("content", "")) for m in messages)
        self.diffs.append(diff)
        if opts.get("model_override") == _FALLBACK:
            if self._fallback_truncates:
                raise ProviderTruncated(_CEILING, text="")
            raise RuntimeError("rate_limited")
        if _shows(diff, "one.py", "two.py"):
            raise ProviderTruncated(_CEILING, text="")
        if _shows(diff, "two.py") and not self._piece_b_flaked:
            self._piece_b_flaked = True
            raise RuntimeError("rate_limited")
        path = "one.py" if _shows(diff, "one.py") else "two.py"
        anchor = "first_change = os.getcwd()" if path == "one.py" else "second_change = sys.maxsize"
        return ProviderResult(text=_finding_json(path, anchor), input_tokens=5, output_tokens=5)


def test_a_flaked_piece_keeps_its_retry_when_the_fallback_truncates_too() -> None:
    """The split answered; only a piece flaked — the fallback must not buy the batch.

    Escalating here re-sends the request the split already recovered from, and a
    fallback that truncates as well reports ITS failure in place of the piece
    reason, so the rescue wave never re-runs the piece: one file reviewed, a
    failed-call notice, and the transient blip that caused it all unretried.
    """
    provider = _SplitsThenPieceBFlakes(fallback_truncates=True)
    findings, summary = LLMReviewEngine(provider).review(
        _ctx(_TWO_FILE_DIFF, ["one.py", "two.py"]), _cfg()
    )

    assert sorted(f.path for f in findings) == ["one.py", "two.py"]  # the piece was retried
    assert "results may be incomplete" not in summary
    assert sum(_shows(d, "one.py", "two.py") for d in provider.diffs) == 1  # never re-sent whole


def test_a_flaked_piece_keeps_its_retry_when_the_fallback_flakes_too() -> None:
    """A fallback that 429s must not turn the rescue onto the whole batch.

    The escalation's error is retryable, so with the piece reason replaced by it
    the rescue re-ran the call it has — the oversized whole batch, which
    truncates and splits again: whole, a, b, whole, a, b, the exact replay
    `_PiecesReason` exists to stop.
    """
    provider = _SplitsThenPieceBFlakes(fallback_truncates=False)
    findings, summary = LLMReviewEngine(provider).review(
        _ctx(_TWO_FILE_DIFF, ["one.py", "two.py"]), _cfg()
    )

    assert sorted(f.path for f in findings) == ["one.py", "two.py"]
    assert "results may be incomplete" not in summary
    # The whole batch once, then a, then b's flaked try and its retry — and
    # that is every call: no escalation, no replay of the batch.
    assert len(provider.diffs) == 4
    assert sum(_shows(d, "one.py", "two.py") for d in provider.diffs) == 1


# ---------------------------------------------------------------------------
# The reasoning-bound sibling of the split: one step down, then stop.
# ---------------------------------------------------------------------------


class _TruncatesUntilEffortDrops(RecoveringFakeProvider):
    """Spends the whole ceiling thinking until asked to think less.

    The provider's own shape: it holds the configured effort and hands back the
    per-call opts that step it down, exactly as the litellm adapter does — the
    engine never knows whether that is a flat `reasoning_effort` or OpenRouter's
    nested `reasoning` object.
    """

    _NEVER = object()  # distinct from every effort value, including None

    def __init__(self, effort: str | None = "medium", answers_at: Any = "low") -> None:
        super().__init__()
        self.efforts: list[str | None] = []
        self._effort = effort
        self._answers_at = answers_at

    def lower_reasoning_effort(self) -> dict[str, Any] | None:
        if self._effort in (None, "none"):
            return None
        ladder = ["none", "minimal", "low", "medium", "high", "xhigh"]
        return {"reasoning_effort": ladder[ladder.index(self._effort) - 1]}

    def complete(self, messages: list[Message], model: str, **opts: Any) -> ProviderResult:
        effort = opts.get("reasoning_effort", self._effort)
        self.efforts.append(effort)
        if effort == self._answers_at:
            return ProviderResult(
                text=_finding_json("one.py", "first_change = os.getcwd()"),
                input_tokens=10,
                output_tokens=10,
            )
        raise ProviderTruncated(
            _CEILING,
            text="",
            reasoning_tokens=_REASONING_SPENT,
            output_tokens=_REASONING_CEILING,
        )


def test_a_reasoning_bound_truncation_retries_once_at_a_lower_effort() -> None:
    """The missing sibling of the split.

    A payload-bound truncation shrinks the payload and re-reviews. A
    reasoning-bound one was diagnosed correctly and then abandoned, losing the
    lens for that round. It changes the one variable that can help instead.
    """
    provider = _TruncatesUntilEffortDrops()

    findings, summary = LLMReviewEngine(provider).review(
        _ctx(_ONE_FILE_ONE_HUNK, ["one.py"]), _cfg()
    )

    assert provider.efforts == ["medium", "low"]  # one step down, never up
    assert [f.title for f in findings] == ["unchecked value in one.py"]
    # Not silent: a lens that answered only after being told to think less is a
    # fact about this review, and the summary says so.
    assert "reasoning_effort" in summary


def test_a_model_reasoning_at_its_own_default_still_gets_the_retry() -> None:
    """The configuration this failure actually arrives in, wired end to end.

    A benchmark run lost 8 observations across three models (GLM 4.7 Flash,
    Nemotron, Laguna) that exhausted a 16k output ceiling thinking. None had an
    explicit `reasoning_effort`, and the adapter answered "nothing to step down
    from" for exactly that case — so the one lever that can move a thinking
    budget was unavailable to the only models that needed it.

    Uses the REAL adapter method rather than a fake's, because the defect was in
    the seam between the two: the engine was always willing to retry, and was
    always told there was nothing to retry with."""

    class _UnconfiguredReasoner(_TruncatesUntilEffortDrops):
        # An OpenRouter route with nothing configured — the shape all three
        # models arrived in, and the one where the effort rides nested.
        def __init__(self) -> None:
            super().__init__(effort=None, answers_at=_EFFORT_FLOOR)
            self._adapter = LiteLLMProvider(model="openrouter/z-ai/glm-4.7-flash")

        def lower_reasoning_effort(self) -> dict[str, Any] | None:
            return self._adapter.lower_reasoning_effort()

        def complete(self, messages: list[Message], model: str, **opts: Any) -> ProviderResult:
            nested = opts.get("extra_body", {}).get("reasoning", {})
            return super().complete(messages, model, reasoning_effort=nested.get("effort"))

    provider = _UnconfiguredReasoner()

    findings, summary = LLMReviewEngine(provider).review(
        _ctx(_ONE_FILE_ONE_HUNK, ["one.py"]), _cfg()
    )

    assert provider.efforts == [None, _EFFORT_FLOOR]  # nothing, then the floor
    assert [f.title for f in findings] == ["unchecked value in one.py"]
    assert "reasoning_effort" in summary


def test_a_second_reasoning_bound_truncation_reports_and_stops() -> None:
    """One graded attempt, not a walk down the ladder — the same posture as the
    split's one level. This provider offers no off switch (its
    `disable_reasoning` answers None), so the second cut is the end of the
    road for it."""
    provider = _TruncatesUntilEffortDrops(answers_at=_TruncatesUntilEffortDrops._NEVER)

    with pytest.raises(ReviewIncompleteError) as exc_info:
        LLMReviewEngine(provider).review(_ctx(_ONE_FILE_ONE_HUNK, ["one.py"]), _cfg())

    assert provider.efforts == ["medium", "low"]  # and no third
    assert "reasoning_effort" in str(exc_info.value)


class _TruncatesUntilReasoningIsOff(_TruncatesUntilEffortDrops):
    """A model whose thinking is a switch, not a dial.

    The shape GLM 5.3 (flash and standard) showed through OpenRouter on a
    60k-token batch: `low` spent the whole 12,288 ceiling thinking, the
    step-down to `minimal` spent the whole ceiling identically (10 of 11
    retries), and the fallback model did the same. Graded levels do not move
    it; only switching thought off does.
    """

    def disable_reasoning(self) -> dict[str, Any] | None:
        if self._effort == "none":
            return None
        return {"reasoning_effort": "none"}


def test_a_step_down_that_exhausts_again_is_retried_once_with_reasoning_off() -> None:
    """The rung the ladder stopped one short of.

    Measured over three rounds on one large PR (~60k-token batches, GLM 5.3
    through OpenRouter): every reasoning-bound cut on the big batch was followed by a
    `minimal` retry that cut identically, then a fallback-model call ten times
    the price that cut identically too. The lens was lost each time, and the
    lever that would have moved a binary-thinking model — off — was never
    pulled. So a step-down that is itself reasoning-bound takes exactly one
    more step, to off, before the model is changed.
    """
    provider = _TruncatesUntilReasoningIsOff(answers_at="none")

    findings, summary = LLMReviewEngine(provider).review(
        _ctx(_ONE_FILE_ONE_HUNK, ["one.py"]), _cfg()
    )

    assert provider.efforts == ["medium", "low", "none"]  # one graded step, then off
    assert [f.title for f in findings] == ["unchecked value in one.py"]
    # Named as its own fact: findings from a run without thinking are not the
    # same claim as findings from a lower setting.
    assert "switched off" in summary


def test_a_third_reasoning_bound_cut_reports_and_stops() -> None:
    """Off is the bottom. A model that still fills the ceiling with thought it
    was told not to have is not going to answer at any setting, and the ladder
    hands the batch to the fallback model rather than spend more on it."""
    provider = _TruncatesUntilReasoningIsOff(answers_at=_TruncatesUntilEffortDrops._NEVER)

    with pytest.raises(ReviewIncompleteError):
        LLMReviewEngine(provider).review(_ctx(_ONE_FILE_ONE_HUNK, ["one.py"]), _cfg())

    assert provider.efforts == ["medium", "low", "none"]  # and no fourth


def test_reasoning_off_is_not_tried_when_the_step_down_lands_there_already() -> None:
    """Configured `minimal`, the one graded step IS the off switch. A second
    request at the same setting would be the byte-identical call that just
    failed, billed twice."""
    provider = _TruncatesUntilReasoningIsOff(
        effort="minimal", answers_at=_TruncatesUntilEffortDrops._NEVER
    )

    with pytest.raises(ReviewIncompleteError):
        LLMReviewEngine(provider).review(_ctx(_ONE_FILE_ONE_HUNK, ["one.py"]), _cfg())

    assert provider.efforts == ["minimal", "none"]  # never "none" twice


def test_reasoning_off_is_not_tried_when_the_step_down_cut_for_another_reason() -> None:
    """The off switch answers a reasoning-bound cut and nothing else. A
    step-down retry whose ANSWER outgrew the ceiling says the payload is the
    problem, and thinking less cannot fix that."""

    class _AnswerOutgrowsAtLow(_TruncatesUntilReasoningIsOff):
        def complete(self, messages: list[Message], model: str, **opts: Any) -> ProviderResult:
            effort = opts.get("reasoning_effort", self._effort)
            if effort == "low":
                self.efforts.append(effort)
                raise ProviderTruncated(
                    _CEILING, text="", reasoning_tokens=10, output_tokens=_REASONING_CEILING
                )
            return super().complete(messages, model, **opts)

    provider = _AnswerOutgrowsAtLow(answers_at=_TruncatesUntilEffortDrops._NEVER)

    with pytest.raises(ReviewIncompleteError):
        LLMReviewEngine(provider).review(_ctx(_ONE_FILE_ONE_HUNK, ["one.py"]), _cfg())

    assert provider.efforts == ["medium", "low"]  # payload-bound at low: no off retry


class _StepsDownThenAnswerOutgrows(_TruncatesUntilEffortDrops):
    """Thinks past the ceiling at its default; at the floor, the ANSWER outgrows it.

    The shape the long-horizon benchmark recorded (lgtmaybe 3.1.3, effort and
    `max_tokens` unset, a 16,384 ceiling): the whole batch spent the ceiling
    thinking, the step-down to `low` cut the thinking, mostly to 6-41% of it, then
    wrote findings until the cap, and the lens was lost with nothing posted.
    A one-file piece answers at `low`.

    Wired through the REAL adapter on an `openai-compatible` route with nothing
    configured, the way the benchmark ran its local vLLM model.
    """

    def __init__(self) -> None:
        super().__init__(effort=None, answers_at=_TruncatesUntilEffortDrops._NEVER)
        self._adapter = LiteLLMProvider(
            model="openai/local-inference-lab/Qwen4-35B-A3B-NVFP4",
            api_base="http://127.0.0.1:8000/v1",
        )
        self.calls: list[tuple[str | None, bool]] = []

    def lower_reasoning_effort(self) -> dict[str, Any] | None:
        return self._adapter.lower_reasoning_effort()

    def disable_reasoning(self) -> dict[str, Any] | None:
        return self._adapter.disable_reasoning()

    def complete(self, messages: list[Message], model: str, **opts: Any) -> ProviderResult:
        diff = "\n".join(str(m.get("content", "")) for m in messages)
        effort = opts.get("reasoning_effort")
        whole = _shows(diff, "one.py", "two.py")
        self.calls.append((effort, whole))
        if effort is None:
            raise ProviderTruncated(_CEILING, text="", reasoning_tokens=16384, output_tokens=16384)
        if whole:
            raise ProviderTruncated(_CEILING, text="", reasoning_tokens=3600, output_tokens=16384)
        path = "one.py" if _shows(diff, "one.py") else "two.py"
        return ProviderResult(
            text=_finding_json(path, _ADDED[path]), input_tokens=5, output_tokens=5
        )


def test_a_step_down_whose_answer_outgrows_the_ceiling_splits_at_the_lower_effort() -> None:
    """The step-down fixed the thinking and exposed a payload-bound cut, which
    has its own remedy: the split. Without it the lens was lost: 6 of the 7
    lenses the long-horizon runs lost went exactly this way. The pieces keep the
    lower effort, since the default already failed on thought and halving the
    diff does not halve that."""
    provider = _StepsDownThenAnswerOutgrows()

    findings, summary = LLMReviewEngine(provider).review(
        _ctx(_TWO_FILE_DIFF, ["one.py", "two.py"]), _cfg()
    )

    assert provider.calls == [(None, True), (_EFFORT_FLOOR, True), *[(_EFFORT_FLOOR, False)] * 2]
    assert sorted(f.path for f in findings) == ["one.py", "two.py"]
    assert "reasoning_effort" in summary


def test_a_piece_at_the_lower_effort_that_truncates_again_takes_no_further_step() -> None:
    """Bounded like every rung: a piece carrying the step-down's effort is a
    retry, so a cut there reports instead of stepping down or switching off."""

    class _PiecesThinkTooLong(_StepsDownThenAnswerOutgrows):
        def complete(self, messages: list[Message], model: str, **opts: Any) -> ProviderResult:
            diff = "\n".join(str(m.get("content", "")) for m in messages)
            if opts.get("reasoning_effort") and not _shows(diff, "one.py", "two.py"):
                self.calls.append((opts["reasoning_effort"], False))
                raise ProviderTruncated(
                    _CEILING, text="", reasoning_tokens=16384, output_tokens=16384
                )
            return super().complete(messages, model, **opts)

    provider = _PiecesThinkTooLong()

    with pytest.raises(ReviewIncompleteError):
        LLMReviewEngine(provider).review(_ctx(_TWO_FILE_DIFF, ["one.py", "two.py"]), _cfg())

    assert provider.calls == [(None, True), (_EFFORT_FLOOR, True), *[(_EFFORT_FLOOR, False)] * 2]


def test_the_off_switch_reaches_an_openrouter_route_through_the_real_adapter() -> None:
    """End to end through the REAL adapter methods, in the shape the failure
    arrived in: an OpenRouter GLM route with nothing configured. The floor goes
    out nested, and so does off — the flat param would be dropped there."""

    class _GlmThroughOpenRouter(_TruncatesUntilReasoningIsOff):
        def __init__(self) -> None:
            super().__init__(effort=None, answers_at="none")
            self._adapter = LiteLLMProvider(model="openrouter/z-ai/glm-5.3-flash")

        def lower_reasoning_effort(self) -> dict[str, Any] | None:
            return self._adapter.lower_reasoning_effort()

        def disable_reasoning(self) -> dict[str, Any] | None:
            return self._adapter.disable_reasoning()

        def complete(self, messages: list[Message], model: str, **opts: Any) -> ProviderResult:
            nested = opts.get("extra_body", {}).get("reasoning", {})
            return super().complete(messages, model, reasoning_effort=nested.get("effort"))

    provider = _GlmThroughOpenRouter()

    findings, _summary = LLMReviewEngine(provider).review(
        _ctx(_ONE_FILE_ONE_HUNK, ["one.py"]), _cfg()
    )

    assert provider.efforts == [None, _EFFORT_FLOOR, "none"]
    assert [f.title for f in findings] == ["unchecked value in one.py"]


def test_a_failed_step_down_is_not_reported_as_a_recovery() -> None:
    """The notice says findings came from the lower setting. A retry that
    truncated again produced none, so claiming it would be a second wrong notice
    stacked on the failure the run already reports."""

    class _TruncatesEverywhereButAnswersOneFile(_TruncatesUntilEffortDrops):
        """two.py answers at any effort; one.py truncates at every effort.

        Both lenses have to be in one run, or the review raises before a summary
        is ever built.
        """

        def complete(self, messages: list[Message], model: str, **opts: Any) -> ProviderResult:
            diff = "\n".join(str(m.get("content", "")) for m in messages)
            if "second_change" in diff and "first_change" not in diff:
                return ProviderResult(
                    text=_finding_json("two.py", "second_change = sys.maxsize"),
                    input_tokens=5,
                    output_tokens=5,
                )
            self.efforts.append(opts.get("reasoning_effort", self._effort))
            raise ProviderTruncated(
                _CEILING,
                text="",
                reasoning_tokens=_REASONING_SPENT,
                output_tokens=_REASONING_CEILING,
            )

    provider = _TruncatesEverywhereButAnswersOneFile()
    ctx = _ctx(_TWO_FILE_DIFF, ["one.py", "two.py"])

    _findings, summary = LLMReviewEngine(provider).review(
        ctx,
        _cfg(max_input_tokens=60),  # one batch per file, so one lens survives
    )

    assert provider.efforts == ["medium", "low"]  # it did step down, and failed
    assert "re-run once at a lower" not in summary
    assert "results may be incomplete" in summary


def test_no_retry_when_the_adapter_has_no_step_to_offer() -> None:
    """The engine's half of the contract: when the adapter answers None, the
    original failure is reported and nothing more is spent.

    Renamed from `test_no_retry_when_reasoning_effort_is_unset`, which no longer
    described production: since #452 an unset effort steps to a floor rather than
    nowhere, so the old name asserted the opposite of what the adapter does. The
    fake still answers None, which is now the *incapable-route* case — a route
    whose capability entry omits `reasoning_effort`, where sending it would be
    stripped and re-send the request that just failed."""
    provider = _TruncatesUntilEffortDrops(effort=None, answers_at=_TruncatesUntilEffortDrops._NEVER)

    with pytest.raises(ReviewIncompleteError):
        LLMReviewEngine(provider).review(_ctx(_ONE_FILE_ONE_HUNK, ["one.py"]), _cfg())

    assert provider.efforts == [None]  # one call, no step-down


def test_an_incapable_route_reports_rather_than_re_sending_the_same_request() -> None:
    """End to end through the REAL adapter method, which is where the decision
    lives. A route litellm's map says cannot take `reasoning_effort` gets no
    retry: the floor would be stripped by drop_params and the second call would
    be byte-identical to the first, billed twice for one answer."""

    class _IncapableRoute(_TruncatesUntilEffortDrops):
        def __init__(self) -> None:
            super().__init__(effort=None, answers_at=_EFFORT_FLOOR)
            self._adapter = LiteLLMProvider(model="openai/gpt-5.5", effort_override_supported=False)

        def lower_reasoning_effort(self) -> dict[str, Any] | None:
            return self._adapter.lower_reasoning_effort()

    provider = _IncapableRoute()

    with pytest.raises(ReviewIncompleteError):
        LLMReviewEngine(provider).review(_ctx(_ONE_FILE_ONE_HUNK, ["one.py"]), _cfg())

    assert provider.efforts == [None]  # never a second, identical request


def test_the_step_down_keeps_what_the_cut_call_completed() -> None:
    """Salvage still applies: the findings finished before the cut are real work,
    and they merge with the retry's rather than being replaced by them."""

    class _SalvagesThenAnswers(_TruncatesUntilEffortDrops):
        def complete(self, messages: list[Message], model: str, **opts: Any) -> ProviderResult:
            if opts.get("reasoning_effort", self._effort) == "low":
                return ProviderResult(
                    text=_finding_json("two.py", "second_change = sys.maxsize", "found at low"),
                    input_tokens=10,
                    output_tokens=10,
                )
            self.efforts.append("medium")
            raise ProviderTruncated(
                _CEILING,
                text=_cut_off_json("one.py", "first_change = os.getcwd()", "found before the cut"),
                reasoning_tokens=_REASONING_SPENT,
                output_tokens=_REASONING_CEILING,
            )

    provider = _SalvagesThenAnswers()

    findings, _summary = LLMReviewEngine(provider).review(
        _ctx(_TWO_FILE_DIFF, ["one.py", "two.py"]), _cfg()
    )

    assert {f.title for f in findings} == {"found before the cut", "found at low"}


def test_a_payload_bound_truncation_splits_and_does_not_step_down() -> None:
    """The two remedies stay disjoint. A payload-bound truncation says nothing
    about the thinking budget, so lowering the effort there would pay for a fix
    in review quality that the split provides for free."""

    class _SplitsAndCountsStepDowns(_TruncatesUntilSmaller):
        asked = 0

        def lower_reasoning_effort(self) -> dict[str, Any] | None:
            type(self).asked += 1
            return {"reasoning_effort": "low"}

    provider = _SplitsAndCountsStepDowns()

    findings, _summary = LLMReviewEngine(provider).review(
        _ctx(_TWO_FILE_DIFF, ["one.py", "two.py"]), _cfg()
    )

    assert sorted(f.path for f in findings) == ["one.py", "two.py"]  # the split still ran
    assert _SplitsAndCountsStepDowns.asked == 0


def test_the_step_down_does_not_spend_past_a_whole_review_ceiling() -> None:
    """This path reaches `_complete_lens` directly, so it does not get the
    re-check the split's pieces inherit by re-entering `_review_lens`.

    A retry that begins past the deadline, the token budget, or a termination
    signal would spend after the review was told to stop — which is the guarantee
    the partial-results notice rests on."""
    provider = _TruncatesUntilEffortDrops(answers_at=_TruncatesUntilEffortDrops._NEVER)

    with pytest.raises(ReviewIncompleteError):
        LLMReviewEngine(provider).review(
            _ctx(_ONE_FILE_ONE_HUNK, ["one.py"]),
            # A budget of one token: the first call blows it, so the retry must
            # not run — the truncation is reported, nothing more is spent.
            _cfg(max_review_tokens=1),
        )

    assert provider.efforts == ["medium"]  # no step-down attempted


def test_the_step_down_does_not_outlive_the_review_deadline() -> None:
    """The budget is one of three stops `_skip_reason` enforces. This is the
    second: a deadline already passed when the truncation lands must not buy a
    second billed call."""

    class _SlowTruncation(_TruncatesUntilEffortDrops):
        """Overruns the 1s ceiling before it truncates, exactly as a real
        reasoning runaway does — it is the slowest call in the run by far."""

        def complete(self, messages: list[Message], model: str, **opts: Any) -> ProviderResult:
            time.sleep(1.2)
            return super().complete(messages, model, **opts)

    provider = _SlowTruncation(answers_at=_TruncatesUntilEffortDrops._NEVER)

    with pytest.raises(ReviewIncompleteError):
        LLMReviewEngine(provider).review(
            _ctx(_ONE_FILE_ONE_HUNK, ["one.py"]), _cfg(max_review_seconds=1)
        )

    assert provider.efforts == ["medium"]


def test_the_step_down_respects_a_termination_signal() -> None:
    """And the third: a cancelled or timed-out CI job. An interrupted run posts
    what it has — it does not spend one more call on the way out."""

    class _TruncatesThenAsksToStop(_TruncatesUntilEffortDrops):
        def complete(self, messages: list[Message], model: str, **opts: Any) -> ProviderResult:
            request_interrupt()
            return super().complete(messages, model, **opts)

    provider = _TruncatesThenAsksToStop(answers_at=_TruncatesUntilEffortDrops._NEVER)
    try:
        with pytest.raises(ReviewIncompleteError):
            LLMReviewEngine(provider).review(_ctx(_ONE_FILE_ONE_HUNK, ["one.py"]), _cfg())
    finally:
        clear_interrupt()

    assert provider.efforts == ["medium"]


# --- The same truncation, seen by the parser instead of the adapter -----------
#
# Two detectors, and until now only one of them was wired to the ladder above.
#
# The adapter's test (litellm_provider._map_response) is `finish_reason ==
# "length"` or the response spending a ceiling we configured. A route that
# reports neither — litellm rewrites any finish reason it does not recognise to
# `stop`, and a model can stop mid-JSON well short of the cap — arrives looking
# like a clean finish, and only `parse_findings` notices the object never closed.
#
# That is not a different failure. It is the same cut-off generation, and the
# same batch is still the thing that asked for more answer than one call could
# hold. Measured: one gateway model reported 43.2% completeness on 100k-token
# inputs — over half its lens calls returning nothing parseable — while a model
# whose route DOES declare the ceiling recovered from the identical condition.
# The difference bought recovery, not accuracy.


def _clean_but_cut_off(text: str) -> ProviderResult:
    """A response the route calls finished, whose body stops mid-object.

    `output_tokens` deliberately sits well under any ceiling and no reasoning
    breakdown is reported, so nothing here trips the adapter's test — this is
    the shape that reaches the engine as a success.
    """
    return ProviderResult(text=text, input_tokens=10, output_tokens=120)


class _CutsOffUntilSmaller(FakeProvider):
    """Returns an unterminated body for the whole batch; answers a half cleanly.

    The parse-path twin of ``_TruncatesUntilSmaller`` — identical behaviour,
    reported through a clean ``ProviderResult`` rather than an exception.
    """

    def __init__(self, partial: str = "") -> None:
        super().__init__()
        self.diffs: list[str] = []
        self._partial = partial or '{"findings": [{"path": "one.py", "li'

    def complete(self, messages: list[Message], model: str, **opts: Any) -> ProviderResult:
        diff = "\n".join(str(m.get("content", "")) for m in messages)
        self.diffs.append(diff)
        if _shows(diff, "one.py", "two.py"):
            return _clean_but_cut_off(self._partial)
        path = "one.py" if _shows(diff, "one.py") else "two.py"
        anchor = "first_change = os.getcwd()" if path == "one.py" else "second_change = sys.maxsize"
        return ProviderResult(text=_finding_json(path, anchor), input_tokens=5, output_tokens=5)


def test_a_parser_detected_truncation_is_split_like_any_other() -> None:
    """The lens is recovered, not lost, when only the parser saw the cut.

    Which detector fired is an accident of what the route reports. It must not
    decide whether the batch gets its remedy.
    """
    provider = _CutsOffUntilSmaller()
    findings, _summary = LLMReviewEngine(provider).review(
        _ctx(_TWO_FILE_DIFF, ["one.py", "two.py"]), _cfg()
    )

    assert sorted(f.path for f in findings) == ["one.py", "two.py"]
    assert len(provider.diffs) == 3  # the cut-off call, then one per half
    assert sum(_shows(d, "one.py", "two.py") for d in provider.diffs) == 1


def test_a_parser_detected_truncation_keeps_its_salvage_through_the_split() -> None:
    """The findings completed before the cut ride along, as on the other path."""
    partial = _cut_off_json("one.py", "early_change = os.sep", "sep is never validated")
    findings, _summary = LLMReviewEngine(_CutsOffUntilSmaller(partial)).review(
        _ctx(_TWO_FILE_DIFF, ["one.py", "two.py"]), _cfg()
    )

    titles = sorted(f.title for f in findings)
    assert "sep is never validated" in titles  # salvaged from the cut-off body
    assert "unchecked value in two.py" in titles  # produced by the split
    salvaged = next(f for f in findings if f.title == "sep is never validated")
    assert salvaged.category == ReviewCategory.security.value


def test_a_parser_detected_truncation_that_split_cleanly_reports_no_failure() -> None:
    """A lens the split recovered is a lens that answered.

    The incomplete notice exists to stop a half-answer reading as a clean bill of
    health. Once the pieces covered the batch there is no half-answer left, and
    firing it anyway would train readers to ignore it.
    """
    _findings, summary = LLMReviewEngine(_CutsOffUntilSmaller()).review(
        _ctx(_TWO_FILE_DIFF, ["one.py", "two.py"]), _cfg()
    )

    assert "results may be incomplete" not in summary


def test_split_pieces_carry_their_own_blocks_not_the_batchs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Issue #768: a piece must not inherit the batch's per-file blocks.

    A piece shows a subset of the batch's files, so the batch's blocks are
    wrong for it twice over: the intent/spec not-visible lists omit the sibling
    piece's files (the very omission recomputing the HIDDEN block prevents),
    and the hints and directory rules cover files the piece cannot see. Every
    per-batch block is rebuilt for the piece's own file set.
    """
    from lgtmaybe.engine.static_analysis import ToolFinding

    spec_dir = tmp_path / ".kiro" / "specs" / "payment-links"
    spec_dir.mkdir(parents=True)
    (spec_dir / "requirements.md").write_text(
        "### Requirement 1\n\n1. WHEN a link is created THEN it SHALL expire in 30 days\n",
        encoding="utf-8",
    )
    (spec_dir / "tasks.md").write_text(
        "- [ ] 1.1 Add the model\n- [ ] 1.2 Enforce the expiry in one.py\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    hint_one = ToolFinding(
        tool="bandit",
        path="one.py",
        line=2,
        rule="B101",
        message="hint only for one.py",
        severity=Severity.medium,
    )
    hint_two = ToolFinding(
        tool="bandit",
        path="two.py",
        line=2,
        rule="B307",
        message="hint only for two.py",
        severity=Severity.medium,
    )
    monkeypatch.setattr(
        "lgtmaybe.engine.stages.run_static_analysis",
        lambda files, cfg: [hint_one, hint_two],
    )
    cfg = ReviewConfig(
        provider=Provider.openrouter,
        model="deepseek/deepseek-v4-pro",
        categories=[ReviewCategory.security, ReviewCategory.intent, ReviewCategory.spec],
        reflect=False,
        directory_rules=[
            DirectoryRule(paths=["one.py"], instructions="RULE ONE ONLY"),
            DirectoryRule(paths=["two.py"], instructions="RULE TWO ONLY"),
        ],
    )
    ctx = _ctx(_TWO_FILE_DIFF, ["one.py", "two.py"]).model_copy(
        update={
            "title": "ship the two-file change",
            # Static analysis only runs when head text travels with the context,
            # so without this the hint assertions below would hold vacuously.
            "file_contents": {
                "one.py": "import os\nprint(os.name)\n",
                "two.py": "import sys\nprint(sys.argv)\n",
            },
        }
    )

    provider = _TruncatesUntilSmaller()
    LLMReviewEngine(provider).review(ctx, cfg)

    ones = [d for d in provider.diffs if _shows(d, "one.py") and not _shows(d, "two.py")]
    assert ones, "the batch split into per-file pieces"
    # Rules and hints never cover a file the piece cannot see — and the piece's
    # own file's rule and hint must be there, or a regression that drops
    # per-piece blocks entirely would pass the negative assertions below.
    assert all("RULE ONE ONLY" in d for d in ones)
    assert all("hint only for one.py" in d for d in ones)
    assert all("RULE TWO ONLY" not in d for d in ones)
    assert all("hint only for two.py" not in d for d in ones)
    # The intent lens's piece names the sibling file as NOT SHOWN, so a promise
    # delivered in two.py is "not shown", never "undone".
    intent_piece = next(d for d in ones if "===INTENT_START===" in d)
    intent_block = intent_piece.split("===INTENT_START===")[1].split("===INTENT_END===")[0]
    assert "ship the two-file change" in intent_block
    assert "two.py" in intent_block
    # The spec lens's piece gets the same correction: a requirement delivered
    # in two.py is not shown to it, never undelivered.
    spec_piece = next(d for d in ones if "===SPEC_START===" in d)
    spec_block = spec_piece.split("===SPEC_START===")[1].split("===SPEC_END===")[0]
    assert "two.py" in spec_block


class _ThinksPastTheDefaultCeiling(RecoveringFakeProvider):
    """Needs more than the default 16,384 tokens, and answers when it gets them.

    The recovery steps are the REAL adapter's, built by the factory with nothing
    configured but the route, so the seam between the two is under test."""

    def __init__(self, needs: int, provider: Provider, **configured: Any) -> None:
        super().__init__()
        self._needs = needs
        self._adapter = build_provider(
            provider, "some/thinker", api_base="http://x/v1", **configured
        )
        self.sent: list[tuple[int, str | None]] = []

    def raise_output_ceiling(self) -> tuple[int, dict[str, Any]] | None:
        return self._adapter.raise_output_ceiling()

    def lower_reasoning_effort(self) -> dict[str, Any] | None:
        return {"reasoning_effort": "low"}

    def complete(self, messages: list[Message], model: str, **opts: Any) -> ProviderResult:
        ceiling = opts.get("max_tokens", self._adapter.default_opts["max_tokens"])
        effort = opts.get("reasoning_effort")
        self.sent.append((ceiling, effort))
        if effort == "low" or ceiling >= self._needs:
            return ProviderResult(
                text=_finding_json("one.py", "first_change = os.getcwd()"),
                input_tokens=10,
                output_tokens=10,
            )
        raise ProviderTruncated(_CEILING, text="", reasoning_tokens=ceiling, output_tokens=ceiling)


def test_the_default_skips_the_cost_of_a_larger_retry() -> None:
    provider = _ThinksPastTheDefaultCeiling(30_000, Provider.openrouter)

    LLMReviewEngine(provider).review(_ctx(_ONE_FILE_ONE_HUNK, ["one.py"]), _cfg())

    assert provider.sent == [(16384, None), (16384, "low")]


def _review_thinker(provider: _ThinksPastTheDefaultCeiling) -> tuple[list[str], str]:
    findings, summary = LLMReviewEngine(provider).review(
        _ctx(_ONE_FILE_ONE_HUNK, ["one.py"]), _cfg(retry_raised_ceiling=True)
    )
    return [f.title for f in findings], summary


@pytest.mark.parametrize("route", [Provider.openai_compatible, Provider.openrouter])
def test_a_cut_at_the_default_ceiling_is_retried_higher_at_the_same_effort(
    route: Provider,
) -> None:
    provider = _ThinksPastTheDefaultCeiling(30_000, route)

    titles, summary = _review_thinker(provider)

    assert provider.sent == [(16384, None), (49152, None)]
    assert titles == ["unchecked value in one.py"]
    assert "higher `max_tokens`" in summary
    assert "lower `reasoning_effort`" not in summary


def test_thinking_that_fills_the_raised_ceiling_too_steps_down() -> None:
    provider = _ThinksPastTheDefaultCeiling(200_000, Provider.openrouter)

    titles, summary = _review_thinker(provider)

    assert provider.sent == [(16384, None), (49152, None), (16384, "low")]
    assert titles == ["unchecked value in one.py"]
    assert "lower `reasoning_effort`" in summary
    assert "higher `max_tokens`" not in summary


@pytest.mark.parametrize("parser_cut", [False, True])
def test_both_retries_must_fit_at_the_prompt_size_the_provider_billed(parser_cut: bool) -> None:
    class _BilledPrompt(_ThinksPastTheDefaultCeiling):
        def complete(self, messages: list[Message], model: str, **opts: Any) -> ProviderResult:
            try:
                return super().complete(messages, model, **opts)
            except ProviderTruncated as exc:
                if parser_cut:
                    return ProviderResult(
                        text='{"findings": [{',
                        input_tokens=6_000,
                        output_tokens=16_380,
                        reasoning_tokens=16_200,
                        output_ceiling=16_384,
                    )
                exc.input_tokens = 6_000
                raise

    # The lens has 99,000 tokens. Three prompts plus the three output caps
    # need 99,920, even though counting only the message text says they fit.
    provider = _BilledPrompt(30_000, Provider.openrouter)
    LLMReviewEngine(provider).review(
        _ctx(_ONE_FILE_ONE_HUNK, ["one.py"]),
        _cfg(retry_raised_ceiling=True, max_review_tokens=110_000),
    )

    assert provider.sent == [(16384, None), (16384, "low")]


def test_a_configured_ceiling_is_never_raised() -> None:
    provider = _ThinksPastTheDefaultCeiling(30_000, Provider.openrouter, max_tokens=16384)

    _review_thinker(provider)

    assert provider.sent == [(16384, None), (16384, "low")]


def test_ollama_is_never_raised_past_the_window_its_prompt_shares() -> None:
    provider = _ThinksPastTheDefaultCeiling(30_000, Provider.ollama)

    _review_thinker(provider)

    assert provider.sent == [(16384, None), (16384, "low")]


class _AnswersInProse(_ThinksPastTheDefaultCeiling):
    """Cut at every default-ceiling call, and never finds the findings shape at
    the step named by *prose_at*, a ``(max_tokens, effort)`` pair."""

    def __init__(self, prose_at: tuple[int, str | None]) -> None:
        super().__init__(10**6, Provider.openrouter)
        self._prose_at = prose_at

    def complete(self, messages: list[Message], model: str, **opts: Any) -> ProviderResult:
        if not opts.get("defer_truncation"):  # the reformat call, not a lens call
            return ProviderResult(text="still prose", input_tokens=1, output_tokens=1)
        ceiling = opts.get("max_tokens", 16384)
        if (ceiling, opts.get("reasoning_effort")) == self._prose_at:
            self.sent.append(self._prose_at)
            return ProviderResult(text="Looks fine to me.", input_tokens=1, output_tokens=1)
        return super().complete(messages, model, **opts)


def test_an_unparseable_raised_reply_goes_straight_to_the_step_down() -> None:
    provider = _AnswersInProse(prose_at=(49152, None))

    titles, _ = _review_thinker(provider)

    assert provider.sent == [(16384, None), (49152, None), (16384, "low")]
    assert titles == ["unchecked value in one.py"]


def test_the_schemaless_re_ask_after_a_step_down_is_not_raised_again() -> None:
    """That re-ask carries no effort, so it looks like a first call. The lens
    has already paid for its one raised retry."""
    provider = _AnswersInProse(prose_at=(16384, "low"))

    with pytest.raises(ReviewIncompleteError):
        _review_thinker(provider)

    assert provider.sent.count((49152, None)) == 1
