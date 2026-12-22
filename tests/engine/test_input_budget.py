"""The batching budget is fitted to the model's context window.

`max_input_tokens` defaults to a flat number that knows nothing about the model.
A provider that can say how much prompt its model takes (the litellm adapter
reads it off litellm's model map, or off ollama's `num_ctx`) is asked, and the
default is shrunk to fit — so a batch is never built that the model refuses,
or that ollama silently truncates. A configured value is the user's call and
is left alone; a provider with no opinion changes nothing.
"""

from __future__ import annotations

from typing import Any

import pytest

from lgtmaybe.core.diffbuild import file_patch
from lgtmaybe.core.models import (
    PRContext,
    Provider,
    ProviderResult,
    ReviewCategory,
    ReviewConfig,
)
from lgtmaybe.core.ports import Message, ProviderTruncated
from lgtmaybe.engine import LLMReviewEngine
from lgtmaybe.engine.compress import count_tokens
from lgtmaybe.engine.lenses import _Lens
from tests.fakes import FakeProvider, RecoveringFakeProvider

# Two equal-sized files, padded so the per-file token count is well clear of
# the counting noise between tokenizers (CI has the real encoder; an
# egress-restricted box falls back to the character estimate).
_TWO_FILE_DIFF = """diff --git a/one.py b/one.py
--- a/one.py
+++ b/one.py
@@ -1,14 +1,15 @@
 import os
+first_change = os.getcwd()
 pad_0 = 0
 pad_1 = 1
 pad_2 = 2
 pad_3 = 3
 pad_4 = 4
 pad_5 = 5
 pad_6 = 6
 pad_7 = 7
 pad_8 = 8
 pad_9 = 9
 pad_10 = 10
 pad_11 = 11
 print(os.name)
diff --git a/two.py b/two.py
--- a/two.py
+++ b/two.py
@@ -1,14 +1,15 @@
 import sys
+second_change = sys.maxsize
 pad_0 = 0
 pad_1 = 1
 pad_2 = 2
 pad_3 = 3
 pad_4 = 4
 pad_5 = 5
 pad_6 = 6
 pad_7 = 7
 pad_8 = 8
 pad_9 = 9
 pad_10 = 10
 pad_11 = 11
 print(sys.argv)
"""


def _ctx() -> PRContext:
    return PRContext(
        diff=_TWO_FILE_DIFF,
        changed_files=["one.py", "two.py"],
        base_sha="b",
        head_sha="h",
        repo="o/r",
        pr_number=1,
    )


def _cfg(**overrides: Any) -> ReviewConfig:
    return ReviewConfig(
        provider=Provider.ollama,
        model="qwen3:8b",
        categories=[ReviewCategory.security],
        reflect=False,
        context_lines=0,
        **overrides,
    )


class _Counting(RecoveringFakeProvider):
    def __init__(self, budget: int | None) -> None:
        super().__init__()
        self._budget = budget
        self.calls = 0

    def input_budget(self) -> int | None:
        return self._budget

    def complete(self, messages: list[Message], model: str, **opts: Any) -> ProviderResult:
        self.calls += 1
        return ProviderResult(text='{"findings": []}', input_tokens=1, output_tokens=1)


def _one_file_fits_two_do_not() -> int:
    """A budget one file clears and two together overflow, in whatever counter
    this box has — the two files are the same size by construction."""
    return int(count_tokens(_TWO_FILE_DIFF) * 0.6)


def test_a_small_window_splits_what_the_default_would_send_whole() -> None:
    """Two files fit one call at the default budget; a provider whose model
    takes only one of them at a time gets them one per call."""
    provider = _Counting(budget=_one_file_fits_two_do_not())
    LLMReviewEngine(provider).review(_ctx(), _cfg())
    assert provider.calls == 2


def test_a_generous_window_leaves_the_default_alone() -> None:
    provider = _Counting(budget=1_000_000)
    LLMReviewEngine(provider).review(_ctx(), _cfg())
    assert provider.calls == 1


def test_a_configured_budget_is_the_users_call() -> None:
    """An explicit `max_input_tokens` is honoured even past what the provider
    reports — the user may know something the map does not."""
    provider = _Counting(budget=_one_file_fits_two_do_not())
    LLMReviewEngine(provider).review(_ctx(), _cfg(max_input_tokens=100_000))
    assert provider.calls == 1


def test_a_budget_configured_under_its_group_is_the_users_call_too() -> None:
    """The nested form marks the budget configured just as the flat key does."""
    provider = _Counting(budget=_one_file_fits_two_do_not())
    LLMReviewEngine(provider).review(_ctx(), _cfg(batching={"max_input_tokens": 100_000}))
    assert provider.calls == 1


def test_a_sibling_batching_key_leaves_the_budget_defaulted() -> None:
    """`_cfg` always sets `context_lines` (the same group); the budget is still a
    default, so it is still fitted to the model."""
    provider = _Counting(budget=_one_file_fits_two_do_not())
    cfg = _cfg()
    assert "context_lines" in cfg.batching.model_fields_set
    LLMReviewEngine(provider).review(_ctx(), cfg)
    assert provider.calls == 2


def test_a_provider_with_no_opinion_changes_nothing() -> None:
    provider = _Counting(budget=None)
    LLMReviewEngine(provider).review(_ctx(), _cfg())
    assert provider.calls == 1


def test_a_provider_that_cannot_answer_changes_nothing() -> None:
    class _Plain(FakeProvider):
        def __init__(self) -> None:
            super().__init__()
            self.calls = 0

        def complete(self, messages: list[Message], model: str, **opts: Any) -> ProviderResult:
            self.calls += 1
            return ProviderResult(text='{"findings": []}', input_tokens=1, output_tokens=1)

    provider = _Plain()
    LLMReviewEngine(provider).review(_ctx(), _cfg())
    assert provider.calls == 1


def _multi_request(
    *, guard: str = "if cancelled: return", provider: FakeProvider | None = None, **overrides: Any
) -> list[str]:
    # The same small edit would show its guard if reviewed alone. Make two
    # unrelated files that each fit, but together leave no whole-PR padding.
    old = f"def run():\n    {guard}\n    read()\n    validate()\n    begin()\n"
    large = "".join(f"update_{i}({i}, amount_{i})\n" for i in range(1100))
    heads = {"small.py": old + "    send()\n", "one.py": large, "two.py": large}
    diff = "".join(
        file_patch(
            old_path=p if p == "small.py" else None,
            new_path=p,
            old_text=old if p == "small.py" else "",
            new_text=s,
        )
        for p, s in heads.items()
    )
    snapshot = _ctx().model_copy(
        update={"diff": diff, "changed_files": list(heads), "file_contents": heads}
    )
    cfg = ReviewConfig(
        provider=Provider.ollama,
        model="qwen3:8b",
        categories=[ReviewCategory.correctness],
        reflect=False,
        function_context=overrides.pop("function_context", False),
        max_input_tokens=overrides.pop("max_input_tokens", count_tokens(diff) - 10),
        **overrides,
    )
    provider = provider or FakeProvider(findings=[])
    LLMReviewEngine(provider, fetch_file=lambda path: "limit = 1").review(snapshot, cfg)
    assert len(provider.calls) == 2
    for call in provider.calls:
        assert (
            sum(count_tokens(m["content"]) for m in call["messages"])
            <= cfg.batching.max_input_tokens
        )
    return [call["messages"][1]["content"] for call in provider.calls]


def test_spare_request_room_shows_a_guard_once_without_splitting() -> None:
    requests = _multi_request()
    assert sum("if cancelled: return" in text for text in requests) == 1
    assert sum("+    send()" in text for text in requests) == 1


def test_spare_room_does_not_override_limits() -> None:
    for requests in (
        _multi_request(context_lines=0),
        _multi_request(mid_review_retrieval=True),
        _multi_request(max_review_tokens=90_000),
        _multi_request(guard="if cancelled: return" + " long" * 40_000),
    ):
        assert all("if cancelled: return" not in text for text in requests)


def test_spare_room_reserves_framing_after_counting_the_messages() -> None:
    # Re-measure the padded request on this tokenizer. Its text still fits,
    # but the wire format needs more than just the text.
    provider = FakeProvider(findings=[])
    guard = "if cancelled: return  #" + " xx" * 4_000
    _multi_request(guard=guard, provider=provider, context_lines=1)
    padded = next(c["messages"] for c in provider.calls if guard in c["messages"][1]["content"])
    limit = sum(count_tokens(m["content"]) for m in padded) + 100
    requests = _multi_request(guard=guard, max_input_tokens=limit, context_lines=1)
    assert all(guard not in text for text in requests)


def test_only_the_edited_function_needs_a_boundary_scan(monkeypatch: pytest.MonkeyPatch) -> None:
    scanned = []

    def spans(text: str, path: str) -> list[tuple[int, int]]:
        scanned.append(path)
        return [(1, 6)]

    monkeypatch.setattr("lgtmaybe.engine.stages.definition_spans", spans)
    fixed = _multi_request(context_lines=1)
    expanded = _multi_request(context_lines=1, function_context=True)
    assert all("def run():" not in text for text in fixed)
    assert sum("def run():" in text for text in expanded) == 1
    assert scanned == ["small.py"]


def test_unrelated_path_lens_does_not_veto_padding(monkeypatch: pytest.MonkeyPatch) -> None:
    lenses = [
        _Lens("correctness", "Review the change."),
        _Lens("other", " extra" * 40_000, only_paths=frozenset({"outside.py"})),
    ]
    monkeypatch.setattr("lgtmaybe.engine.engine._build_lenses", lambda *a, **kw: lenses)
    assert any("if cancelled: return" in text for text in _multi_request())


class _TruncatesBothEdits(FakeProvider):
    def complete(self, messages: list[Message], model: str, **opts: Any) -> ProviderResult:
        result = super().complete(messages, model, **opts)
        if "+first_" in messages[1]["content"] and "+second_" in messages[1]["content"]:
            raise ProviderTruncated("cut off")
        return result


def _two_nearby_edits(*, whole_file_fits: bool) -> list[str]:
    # Seven unchanged lines separate the edits, so padding joins the two hunks.
    heads, patches = {}, {}
    for name in ("one", "two"):
        old = [f"{name}_line_{i} = {i}\n" for i in range(40)]
        first, second = (
            [f"{tag}_{name}_{i}({i}, amount_{i})\n" for i in range(800)]
            for tag in ("first", "second")
        )
        path = f"{name}.py"
        heads[path] = "".join([*old[:10], *first, *old[10:17], *second, *old[17:]])
        patches[path] = file_patch(
            old_path=path, new_path=path, old_text="".join(old), new_text=heads[path]
        )
    snapshot = _ctx().model_copy(
        update={
            "diff": "".join(patches.values()),
            "changed_files": list(heads),
            "file_contents": heads,
        }
    )
    size = max(count_tokens(patch) for patch in patches.values())
    cfg = ReviewConfig(
        provider=Provider.ollama,
        model="qwen3:8b",
        categories=[ReviewCategory.correctness],
        reflect=False,
        function_context=False,
        max_input_tokens=size + (5_600 if whole_file_fits else -100),
    )
    provider = _TruncatesBothEdits(findings=[])
    LLMReviewEngine(provider).review(snapshot, cfg)
    return [call["messages"][1]["content"] for call in provider.calls]


def test_a_truncated_padded_request_can_still_split() -> None:
    requests = _two_nearby_edits(whole_file_fits=True)
    assert any("one_line_13 = 13" in text for text in requests)  # padded first
    for name in ("one", "two"):
        for tag in ("first", "second"):
            other = "second" if tag == "first" else "first"
            assert any(f"+{tag}_{name}_" in t and f"+{other}_{name}_" not in t for t in requests)


def test_a_file_split_for_size_is_never_padded() -> None:
    requests = _two_nearby_edits(whole_file_fits=False)
    assert len(requests) > 2
    assert all("_line_13 = 13" not in text for text in requests)
