"""The stage transition decides what was dropped, not a provisional model vote."""

import json
from pathlib import Path

import pytest

from evals.broad_drops import broad_drops
from lgtmaybe.core.models import ProviderResult, ReflectionResult
from lgtmaybe.core.ports import Message
from tests.cli.test_candidate_audit import _review
from tests.fakes import FakeProvider


def _audit(*events: dict) -> list[str]:
    return [json.dumps({"schema_version": 1, **e}) for e in ({"event": "run_started"}, *events)]


_FINISH = {"event": "run_finished", "status": "completed"}


def test_only_correctness_candidates_removed_between_the_two_stages() -> None:
    trace = _audit(
        *(
            {
                "event": "candidate",
                "id": i,
                "lens": name,
                "finding": {"category": "correctness", "body": "private"},
            }
            for i, name in enumerate(["correctness"] * 4 + ["performance"], start=1)
        ),
        {"event": "verdict", "id": 1, "confidence": 9, "deferred": True},
        {"event": "verdict", "id": 1, "confidence": 6, "deferred": False},
        {"event": "verdict", "id": 3, "confidence": 8, "deferred": False},
        {"event": "stage", "stage": "arbitrate", "ids": [1, 2, 3, 5]},
        {"event": "contradiction", "candidates": [2, 3], "confirmed": [2]},
        {"event": "stage", "stage": "broad", "ids": [2]},
        {"event": "stage", "stage": "returned", "ids": []},
        {"event": "shadow", "record": {"event": "stage", "stage": "broad", "ids": [1]}},
        _FINISH,
    )
    assert broad_drops(trace) == [
        {"id": 1, "confidence": 6, "listed_for_contradiction": False},
        {"id": 3, "confidence": 8, "listed_for_contradiction": True},
    ]


def test_keep_broad_has_no_drops() -> None:
    trace = _audit(
        {"event": "candidate", "id": 1, "lens": "correctness"},
        {"event": "stage", "stage": "arbitrate", "ids": [1]},
        {"event": "stage", "stage": "broad", "ids": [1]},
        _FINISH,
    )
    assert broad_drops(trace) == []


def test_incomplete_or_combined_traces_are_not_clean_reports() -> None:
    stages = _audit(
        {"event": "stage", "stage": "arbitrate", "ids": []},
        {"event": "stage", "stage": "broad", "ids": []},
        _FINISH,
    )
    partial = json.dumps({"schema_version": 1, "event": "run_finished", "status": "partial"})
    for rows in (stages[:-1], stages * 2, _audit(_FINISH), [*stages[:-1], partial]):
        with pytest.raises(ValueError):
            broad_drops(rows)


class _OneBroadCorrectnessFinding(FakeProvider):
    def complete(self, messages: list[Message], model: str, **opts: object) -> ProviderResult:
        reflecting = opts.get("response_format") is ReflectionResult
        if reflecting or "## Correctness & logic" in str(messages):
            return super().complete(messages, model, **opts)
        return ProviderResult(text='{"findings":[]}', input_tokens=1, output_tokens=1)


def test_reads_the_audit_a_local_review_writes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    verdict = ProviderResult(
        input_tokens=1,
        output_tokens=1,
        text='{"verdicts":[{"index":0,"keep":true,"broad":true,"confidence":8}]}',
    )
    provider = _OneBroadCorrectnessFinding(results_by_schema={ReflectionResult: verdict})
    trace = _review(tmp_path, monkeypatch, provider)
    assert broad_drops(trace.splitlines()) == [
        {"id": 1, "confidence": 8, "listed_for_contradiction": False}
    ]
