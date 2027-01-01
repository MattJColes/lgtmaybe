"""Feature completeness in the engine: one gated call, the gate, the cap, reflection.

Discovery is pinned in ``test_feature_completeness.py``; these tests drive a real
review through a fake provider over an on-disk corpus, so they need ast-grep to
name the member the diff adds.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from lgtmaybe.core.models import (
    PRContext,
    Provider,
    ProviderResult,
    ReviewCategory,
    ReviewConfig,
    ReviewFinding,
    Severity,
)
from lgtmaybe.engine import LLMReviewEngine
from lgtmaybe.engine.feature_completeness import SiteCorpus, build_site_corpus
from lgtmaybe.engine.injection import _markers
from lgtmaybe.engine.notices import LENSES_MARKER_PREFIX
from tests.fakes import FakeProvider

pytestmark = pytest.mark.skipif(
    shutil.which("ast-grep") is None, reason="ast-grep binary not installed"
)

_SITES_START, _SITES_END = _markers("SITES")

_MODELS = """\
from enum import Enum


class Provider(str, Enum):
    openai = "openai"
    bedrock = "bedrock"
    vertex = "vertex"
    azure = "azure"
    ollama = "ollama"
    zai = "zai"
"""
_FACTORY = """\
from app.clients import AzureClient, BedrockClient, OllamaClient, OpenAIClient, VertexClient

CLIENTS = {
    "openai": OpenAIClient,
    "bedrock": BedrockClient,
    "vertex": VertexClient,
    "azure": AzureClient,
    "ollama": OllamaClient,
}
"""
_DIFF = """\
diff --git a/src/app/models.py b/src/app/models.py
--- a/src/app/models.py
+++ b/src/app/models.py
@@ -7,3 +7,4 @@ class Provider(str, Enum):
     vertex = "vertex"
     azure = "azure"
     ollama = "ollama"
+    zai = "zai"
"""
_CTX = PRContext(
    diff=_DIFF,
    changed_files=["src/app/models.py"],
    base_sha="a",
    head_sha="b",
    repo="org/repo",
    pr_number=1,
    file_contents={"src/app/models.py": _MODELS},
)


def _corpus(tmp_path: Path, extra: dict[str, str] | None = None) -> SiteCorpus:
    for rel, text in {
        "src/app/factory.py": _FACTORY,
        "src/app/models.py": _MODELS,
        **(extra or {}),
    }.items():
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return build_site_corpus(lambda: tmp_path)


def _cfg(**overrides: Any) -> ReviewConfig:
    base: dict[str, Any] = {"provider": Provider.ollama, "model": "m", "reflect": False}
    base.update(overrides)
    return ReviewConfig(**base)


def _finding(
    path: str = "src/app/factory.py", anchor: str = '"ollama": OllamaClient,', **kw: Any
) -> ReviewFinding:
    values: dict[str, Any] = {
        "path": path,
        "line": 99,
        "side": "RIGHT",
        "severity": Severity.medium,
        "title": "Add zai to the client map",
        "body": "The client map lists every provider but zai, so build() fails for it.",
        "failure_scenario": "Selecting zai raises KeyError in build().",
        "anchor": anchor,
    }
    values.update(kw)
    return ReviewFinding(**values)


def _prompts(provider: FakeProvider) -> list[str]:
    """Every prompt sent, order-free: lens calls run concurrently."""
    return sorted(json.dumps(c["messages"], sort_keys=True) for c in provider.calls)


def _is_fc_call(messages: list[Any]) -> bool:
    return "## Feature completeness" in str(messages[-1]["content"])


class _Routed(FakeProvider):
    """Answers the feature-completeness call with *findings*, every other with []."""

    def __init__(
        self, findings: list[ReviewFinding], verdicts: list[dict[str, Any]] | None = None
    ) -> None:
        super().__init__(findings=[])
        self._fc = findings
        self._verdicts = verdicts

    def complete(self, messages: list[Any], model: str, **opts: Any) -> ProviderResult:
        self.calls.append({"messages": messages, "model": model, "opts": opts})
        text = "\n".join(str(m.get("content", "")) for m in messages)
        if "auditing another reviewer" in text:
            verdicts = self._verdicts or []
            return ProviderResult(
                text=json.dumps({"verdicts": verdicts}), input_tokens=1, output_tokens=1
            )
        if _is_fc_call(messages):
            body = json.dumps({"findings": [f.model_dump(mode="json") for f in self._fc]})
            return ProviderResult(text=body, input_tokens=1, output_tokens=1)
        return ProviderResult(text='{"findings": []}', input_tokens=1, output_tokens=1)


def _review(
    provider: FakeProvider,
    corpus: SiteCorpus | None,
    cfg: ReviewConfig | None = None,
    ctx: PRContext = _CTX,
) -> tuple[list[ReviewFinding], str]:
    return LLMReviewEngine(provider, sibling_sites=corpus).review(ctx, cfg or _cfg())


# --- 5.3 and 5.4: one gated call, the prefix untouched, the marker ---


def test_a_found_site_adds_one_call_carrying_the_evidence(tmp_path: Path) -> None:
    provider = _Routed([])
    _, summary = _review(provider, _corpus(tmp_path))

    calls = [c["messages"] for c in provider.calls]
    assert len(calls) == 6, "the fast preset's five, plus feature completeness"
    [fc] = [m for m in calls if _is_fc_call(m)]
    block = str(fc[-1]["content"])
    assert block.count(_SITES_START) == 1 and block.count(_SITES_END) == 1
    assert '"openai": OpenAIClient,' in block
    # The shared prefix (system preamble + wrapped diff) is byte-identical to
    # every other lens's, and no other lens sees the evidence.
    others = [m for m in calls if not _is_fc_call(m)]
    assert all(m[:-1] == fc[:-1] for m in others)
    assert all(_SITES_START not in str(part["content"]) for m in others for part in m)
    assert all(_SITES_START not in str(part["content"]) for part in fc[:-1])
    marker = summary[summary.index(LENSES_MARKER_PREFIX) :]
    assert "feature-completeness" in marker.split("-->")[0]


def test_nothing_discovered_is_zero_bytes_and_no_marker(tmp_path: Path) -> None:
    with_corpus = _Routed([])
    # The site already names zai, so nothing qualifies.
    _, summary = _review(
        with_corpus, _corpus(tmp_path, {"src/app/factory.py": _FACTORY + "# zai\n"})
    )
    without = _Routed([])
    _review(without, None)

    assert _prompts(with_corpus) == _prompts(without)
    assert "feature-completeness" not in summary.split(LENSES_MARKER_PREFIX)[1].split("-->")[0]


def test_the_switch_off_is_zero_bytes(tmp_path: Path) -> None:
    off = _Routed([])
    _review(off, _corpus(tmp_path), _cfg(feature_completeness=False))
    without = _Routed([])
    _review(without, None)

    assert _prompts(off) == _prompts(without)


def test_a_batch_without_the_member_file_makes_no_call(tmp_path: Path) -> None:
    other = "".join(f"value_{i} = compute({i})\n" for i in range(800))
    big = (
        "diff --git a/src/app/other.py b/src/app/other.py\n"
        "--- a/src/app/other.py\n+++ b/src/app/other.py\n"
        "@@ -0,0 +1,800 @@\n" + "".join(f"+{line}\n" for line in other.splitlines())
    )
    ctx = _CTX.model_copy(
        update={
            "diff": big + _DIFF,
            "changed_files": ["src/app/other.py", "src/app/models.py"],
            "file_contents": {**_CTX.file_contents, "src/app/other.py": other},
        }
    )
    provider = _Routed([])
    cfg = _cfg(batching={"max_input_tokens": 10_000, "recursive": False})
    LLMReviewEngine(provider, sibling_sites=_corpus(tmp_path)).review(ctx, cfg)

    diffs = [
        str(c["messages"][-2]["content"]) for c in provider.calls if _is_fc_call(c["messages"])
    ]
    lens_calls = [c for c in provider.calls if not _is_fc_call(c["messages"])]
    assert len(lens_calls) == 10, "two batches of the five fast lenses"
    assert len(diffs) == 1, "feature completeness runs on the member's batch only"


# --- 6.1: the gate ---


def test_a_confirmed_site_posts_in_the_body_at_its_excerpt_line(tmp_path: Path) -> None:
    findings, _ = _review(_Routed([_finding(severity=Severity.high)]), _corpus(tmp_path))

    [posted] = findings
    assert posted.path == "src/app/factory.py"
    assert posted.line == 8
    assert posted.anchored is False
    assert posted.category == ReviewCategory.feature_completeness.value
    assert posted.severity is Severity.medium, "capped at medium"


def test_a_low_site_finding_clears_the_unanchored_floor(tmp_path: Path) -> None:
    findings, _ = _review(
        _Routed([_finding(severity=Severity.low)]), _corpus(tmp_path), _cfg(min_severity="low")
    )

    assert [f.severity for f in findings] == [Severity.low]


def test_an_invented_file_or_line_is_dropped(tmp_path: Path) -> None:
    findings, _ = _review(
        _Routed([_finding(path="src/app/auth.py"), _finding(anchor="def build(provider):")]),
        _corpus(tmp_path),
    )

    assert findings == []


# --- 6.3: the cap ---


def test_more_than_three_post_the_most_severe_and_name_the_cut(tmp_path: Path) -> None:
    sites = {f"src/app/site{i}.py": _FACTORY for i in range(3)}
    corpus = _corpus(tmp_path, sites)
    findings = [
        _finding(path=path, severity=severity, title=f"Add zai to {path}")
        for path, severity in zip(
            ["src/app/factory.py", *sites],
            [Severity.low, Severity.medium, Severity.low, Severity.medium],
            strict=True,
        )
    ]
    # A fifth file the lens was not shown never reaches the cap.
    findings.append(_finding(path="src/app/unshown.py"))

    posted, summary = _review(_Routed(findings), corpus, _cfg(min_severity="low"))

    assert len(posted) == 3
    assert sorted(f.severity.value for f in posted) == ["low", "medium", "medium"]
    assert "feature-completeness" in summary
    assert "1 more" in summary


# --- 6.2: reflection ---


def test_reflection_sees_the_evidence_only_for_a_feature_completeness_finding(
    tmp_path: Path,
) -> None:
    provider = _Routed([_finding()], verdicts=[{"index": 0, "keep": True, "confidence": 9}])
    findings, _ = _review(provider, _corpus(tmp_path), _cfg(reflect=True))

    audits = [c for c in provider.calls if "auditing another reviewer" in str(c["messages"])]
    [audit] = audits
    assert _SITES_START in str(audit["messages"])
    assert [f.confidence for f in findings] == [9]


def test_reflection_drops_a_low_confidence_feature_completeness_finding(tmp_path: Path) -> None:
    provider = _Routed([_finding()], verdicts=[{"index": 0, "keep": True, "confidence": 6}])

    findings, _ = _review(provider, _corpus(tmp_path), _cfg(reflect=True))

    assert findings == []


def test_no_reflect_still_gates_and_caps(tmp_path: Path) -> None:
    findings, _ = _review(
        _Routed([_finding(severity=Severity.critical), _finding(path="src/x.py")]),
        _corpus(tmp_path),
        _cfg(reflect=False),
    )

    assert [(f.path, f.severity) for f in findings] == [("src/app/factory.py", Severity.medium)]


def test_reflection_without_a_feature_completeness_finding_carries_no_evidence(
    tmp_path: Path,
) -> None:
    class _Correctness(_Routed):
        def complete(self, messages: list[Any], model: str, **opts: Any) -> ProviderResult:
            text = "\n".join(str(m.get("content", "")) for m in messages)
            if "## Correctness" in str(messages[-1]["content"]) and "auditing" not in text:
                self.calls.append({"messages": messages, "model": model, "opts": opts})
                bug = _finding(path="src/app/models.py", anchor='zai = "zai"', title="bug")
                return ProviderResult(
                    text=json.dumps({"findings": [bug.model_dump(mode="json")]}),
                    input_tokens=1,
                    output_tokens=1,
                )
            return super().complete(messages, model, **opts)

    provider = _Correctness([], verdicts=[{"index": 0, "keep": True, "confidence": 9}])
    _review(provider, _corpus(tmp_path), _cfg(reflect=True))

    audits = [c for c in provider.calls if "auditing another reviewer" in str(c["messages"])]
    assert audits and all(_SITES_START not in str(a["messages"]) for a in audits)


def test_feature_completeness_can_be_the_only_configured_lens(tmp_path: Path) -> None:
    """The evidence-gated lens is added after the configured list is built, so
    the "no lens could run" guard must run after discovery, not before."""
    provider = _Routed([])
    cfg = _cfg(categories=[ReviewCategory.feature_completeness])

    findings, summary = _review(provider, _corpus(tmp_path), cfg)

    assert findings == []
    assert any(_is_fc_call(c["messages"]) for c in provider.calls)
