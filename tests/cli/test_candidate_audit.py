"""Exercise the local review pipeline with only git and the provider replaced."""

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

import lgtmaybe.cli as cli
from lgtmaybe.core.models import (
    PRContext,
    ProviderResult,
    ReflectionResult,
    ReviewFinding,
    Severity,
)
from lgtmaybe.core.ports import Message
from tests.fakes import FakeProvider


def _review(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    provider: FakeProvider,
    *,
    expected_count: int = 0,
    second_file: bool = False,
    line: str = "x = 1",
    options: tuple[str, ...] = (),
) -> str:
    ctx = PRContext(
        diff=f"diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -0,0 +1 @@\n+{line}\n",
        changed_files=["a.py"],
        base_sha="a",
        head_sha="b",
        repo="local/local",
        pr_number=0,
    )
    if second_file:
        ctx = ctx.model_copy(
            update={
                "diff": ctx.diff + ctx.diff.replace("a.py", "b.py"),
                "changed_files": ["a.py", "b.py"],
            }
        )
    monkeypatch.setattr(cli, "local_pr_context", lambda **kw: ctx)
    monkeypatch.setattr(cli, "build_provider", lambda *a, **kw: provider)
    monkeypatch.chdir(tmp_path)
    target = tmp_path / "review.jsonl"
    result = CliRunner().invoke(
        cli.main,
        [
            "review",
            "--provider",
            "ollama",
            "--model",
            "test",
            "--json",
            "--audit-jsonl",
            str(target),
            *options,
        ],
    )
    assert result.exit_code == 0, result.output
    assert len(json.loads(result.stdout)) == expected_count
    assert "_audit_id" not in result.stdout
    return target.read_text(encoding="utf-8")


def test_trace_follows_same_line_candidates_through_broad_filter(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    verdict = ProviderResult(
        input_tokens=1,
        output_tokens=2,
        text='{"verdicts":[{"index":0,"keep":true,"broad":true,"confidence":8}]}',
    )
    provider = FakeProvider(results_by_schema={ReflectionResult: verdict})
    trace = _review(tmp_path, monkeypatch, provider)
    rows = [json.loads(line) for line in trace.splitlines()]
    candidates = [r for r in rows if r["event"] == "candidate"]
    assert len({r["id"] for r in candidates}) == len(candidates) == 5
    assert candidates[0]["finding"]["title"] == "canned finding"
    votes = [r for r in rows if r["event"] == "verdict"]
    assert len(votes) == 1 and votes[0]["confidence"] == 8 and votes[0]["broad"]
    stages = {r["stage"]: r["ids"] for r in rows if r["event"] == "stage"}
    assert stages["dedupe"] == [votes[0]["id"]]
    assert stages["broad"] == []
    assert rows[-1]["event"] == "run_finished" and rows[-1]["status"] == "completed"


def test_trace_protects_existing_evidence(tmp_path: Path) -> None:
    target = tmp_path / "history.jsonl"
    target.write_text("original", encoding="utf-8")
    result = CliRunner().invoke(
        cli.main,
        ["review", "--provider", "ollama", "--model", "test", "--audit-jsonl", str(target)],
    )
    assert result.exit_code != 0
    assert target.read_text(encoding="utf-8") == "original"


def test_trace_cannot_be_overwritten_by_profile(tmp_path: Path) -> None:
    path = str(tmp_path / "shared.json")
    result = CliRunner().invoke(
        cli.main,
        [
            "review",
            "--provider",
            "ollama",
            "--model",
            "test",
            "--profile-json",
            path,
            "--audit-jsonl",
            path,
        ],
    )
    assert "different files" in result.output
    assert not Path(path).exists()


def test_trace_redacts_finding_text_before_writing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    value = "test-only-placeholder"
    secret = f'password = "{value}"'
    finding = ReviewFinding(
        path="a.py",
        line=1,
        severity=Severity.low,
        title="Example",
        body=secret,
        suggestion=secret,
        failure_scenario=secret,
    )
    trace = _review(tmp_path, monkeypatch, FakeProvider(findings=[finding]), expected_count=1)
    assert value not in trace
    assert "[REDACTED]" in trace


class _Timeout(FakeProvider):
    def complete(self, messages: list[Message], model: str, **opts: object) -> ProviderResult:
        if "owasp" in str(messages).lower():
            raise TimeoutError("review timeout")
        return super().complete(messages, model, **opts)


def test_one_failed_lens_marks_trace_partial(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    trace = _review(tmp_path, monkeypatch, _Timeout(), expected_count=1)
    assert any(json.loads(line)["event"] == "candidate" for line in trace.splitlines())
    assert json.loads(trace.splitlines()[-1])["status"] == "partial"


def test_shadow_requires_a_private_trace() -> None:
    result = CliRunner().invoke(cli.main, ["review", "--shadow-check", "edit-base"])
    assert result.exit_code == 2
    assert "requires --audit-jsonl" in result.output


@pytest.mark.parametrize(
    ("check", "proof"),
    [
        ("edit-base", "intervening write"),
        ("loop-scan", "same underlying collection"),
        ("loop-scan", "one shown caller"),
        ("event-order", "two reachable events"),
    ],
)
def test_shadow_is_a_separate_review_only_in_the_trace(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    check: str,
    proof: str,
) -> None:
    verdict = ProviderResult(
        input_tokens=1,
        output_tokens=2,
        text='{"verdicts":[{"index":0,"keep":true,"broad":true,"confidence":8}]}',
    )
    provider = FakeProvider(results_by_schema={ReflectionResult: verdict})
    trace = _review(tmp_path, monkeypatch, provider, options=("--shadow-check", check))
    rows = [json.loads(line) for line in trace.splitlines()]
    extra = [r["record"] for r in rows if r["event"] == "shadow" and r["check"] == check]
    assert [r["lens"] for r in extra if r["event"] == "candidate"] == [check]
    assert any(r["event"] == "verdict" and r["broad"] for r in extra)
    assert [r["ids"] for r in extra if r.get("stage") == "returned"] == [[]]
    assert sum(r["event"] == "candidate" for r in rows) == 5
    assert sum(proof in str(c["messages"]) for c in provider.calls) == 1


class _ShadowOnly(FakeProvider):
    def complete(self, messages: list[Message], model: str, **opts: object) -> ProviderResult:
        if "intervening write" in str(messages):
            return super().complete(messages, model, **opts)
        return ProviderResult(text='{"findings":[]}', input_tokens=1, output_tokens=1)


def test_surviving_shadow_finding_never_reaches_review_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    trace = _review(
        tmp_path,
        monkeypatch,
        _ShadowOnly(),
        options=("--shadow-check", "edit-base", "--shadow-check", "edit-base", "--no-reflect"),
    )
    rows = [json.loads(line) for line in trace.splitlines()]
    extra = [r["record"] for r in rows if r["event"] == "shadow"]
    assert [r["ids"] for r in extra if r.get("stage") == "returned"] == [[1]]
    assert rows[-1]["event"] == "run_finished"


class _FailedShadow(FakeProvider):
    def complete(self, messages: list[Message], model: str, **opts: object) -> ProviderResult:
        if "intervening write" in str(messages):
            raise OSError("shadow unavailable")
        return super().complete(messages, model, **opts)


def test_shadow_failure_is_visible_and_keeps_the_normal_review(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    trace = _review(
        tmp_path,
        monkeypatch,
        _FailedShadow(),
        expected_count=1,
        options=("--shadow-check", "edit-base"),
    )
    rows = [json.loads(line) for line in trace.splitlines()]
    assert any(r["event"] == "shadow" and r["record"].get("status") == "failed" for r in rows)
    assert rows[-1]["status"] == "completed"


def test_incomplete_review_skips_requested_shadow_checks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    trace = _review(
        tmp_path, monkeypatch, _Timeout(), expected_count=1, options=("--shadow-check", "edit-base")
    )
    rows = [json.loads(line) for line in trace.splitlines()]
    assert rows[-1]["status"] == "partial"
    assert not any(r["event"] == "shadow" for r in rows)


def test_shadow_skips_existing_location_without_another_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    provider = FakeProvider()
    trace = _review(
        tmp_path,
        monkeypatch,
        provider,
        expected_count=1,
        options=("--shadow-check", "loop-scan", "--no-reflect"),
    )
    rows = [json.loads(line) for line in trace.splitlines()]
    assert [r["record"]["ids"] for r in rows if r.get("record", {}).get("stage") == "returned"] == [
        []
    ]
    assert len(provider.calls) == 6


class _Compare(FakeProvider):
    def __init__(self, answer: str) -> None:
        super().__init__()
        self.answer = answer

    def complete(self, messages: list[Message], model: str, **opts: object) -> ProviderResult:
        if "Compare a shadow" in str(messages):
            return ProviderResult(text=self.answer, input_tokens=1, output_tokens=1)
        if "chronological order" in str(messages) and "Trace a first" in str(messages):
            text = (
                '{"findings":[{"path":"b.py","line":1,"severity":"high","title":"Changed order",'
                '"body":"The final selection disagrees.",'
                '"failure_scenario":"A reverse sort reports the wrong update."}]}'
            )
            return ProviderResult(text=text, input_tokens=1, output_tokens=1)
        return super().complete(messages, model, **opts)


@pytest.mark.parametrize(
    ("answer", "ids"),
    [
        ('{"decision":"duplicate","match":0}', []),
        ('{"decision":"distinct","match":null}', [1]),
        ('{"decision":"uncertain","match":null}', []),
        ('{"decision":"duplicate","match":99}', []),
        ('{"decision":"distinct","match":1}', []),
        ("bad response", []),
    ],
)
def test_shadow_requires_explicit_distinct_decision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, answer: str, ids: list[int]
) -> None:
    trace = _review(
        tmp_path,
        monkeypatch,
        _Compare(answer),
        expected_count=1,
        options=("--shadow-check", "event-order", "--no-reflect"),
        second_file=True,
    )
    extra = [r["record"] for r in map(json.loads, trace.splitlines()) if r["event"] == "shadow"]
    assert [r["ids"] for r in extra if r.get("stage") == "returned"] == [ids]
    assert any(r["event"] == "duplicate_check" for r in extra)


class _TwoChecks(FakeProvider):
    def complete(self, messages: list[Message], model: str, **opts: object) -> ProviderResult:
        if "Trace optimistic concurrency" in str(messages) or "Trace a first" in str(messages):
            return super().complete(messages, model, **opts)
        return ProviderResult(text='{"findings":[]}', input_tokens=1, output_tokens=1)


def test_prior_shadow_result_is_not_added_twice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    trace = _review(
        tmp_path,
        monkeypatch,
        _TwoChecks(),
        options=("--shadow-check", "edit-base", "--shadow-check", "event-order", "--no-reflect"),
    )
    records = [r["record"] for r in map(json.loads, trace.splitlines()) if r["event"] == "shadow"]
    assert [r["ids"] for r in records if r.get("stage") == "returned"] == [[1], []]
    assert any(r.get("decision") == "same_site" for r in records)


@pytest.mark.parametrize(
    ("options", "decision"),
    [
        (("--no-structured-output",), "unavailable"),
        (("--max-input-tokens", "10000"), "over_budget"),
    ],
)
def test_skips_comparison_when_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, options: tuple[str, ...], decision: str
) -> None:
    class _LargePrior(_Compare):
        def complete(self, messages: list[Message], model: str, **opts: object) -> ProviderResult:
            if "Compare a shadow" in str(messages):
                pytest.fail("unavailable comparison reached the provider")
            result = super().complete(messages, model, **opts)
            return result.model_copy(
                update={"text": result.text.replace("from FakeProvider", "prior " * 15000)}
            )

    trace = _review(
        tmp_path,
        monkeypatch,
        _LargePrior(""),
        expected_count=1,
        options=("--shadow-check", "event-order", "--no-reflect", *options),
        second_file=True,
    )
    records = [r["record"] for r in map(json.loads, trace.splitlines()) if r["event"] == "shadow"]
    assert [r["decision"] for r in records if r["event"] == "duplicate_check"] == [decision]
    assert [r["ids"] for r in records if r.get("stage") == "returned"] == [[]]


def test_optional_projection_protects_escalated_severity(tmp_path: Path) -> None:
    from lgtmaybe.engine.audit import capture

    with capture(tmp_path / "trace") as audit:
        assert audit
        findings = [
            ReviewFinding(
                path="a.py",
                line=1,
                title="Test gap",
                body="Add coverage",
                category="tests",
                severity=severity,
            )
            for severity in Severity
        ]
        audit.candidates(findings, "artefacts")
        audit.optional.update(range(1, len(findings) + 1))
        assert audit.optional_positions(findings) == [0, 1, 2]


@pytest.mark.parametrize(
    ("label", "severity", "expected"),
    [
        ("optional", "low", [0]),
        ("uncertain", "medium", []),
        ("required", "low", []),
        ("defect", "medium", []),
    ],
)
def test_optional_projection_only_in_trace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, label: str, severity: str, expected: list[int]
) -> None:
    class Votes(FakeProvider):
        def complete(self, messages: list[Message], model: str, **opts: object) -> ProviderResult:
            if '"shadow"' in str(messages):
                data = {"verdicts": [dict(index=0, keep=True, shadow=label)]}
            else:
                data = {
                    "findings": [
                        dict(
                            path="a.py",
                            line=1,
                            severity=severity,
                            category="documentation",
                            title="Clarify",
                            body="Explain x.",
                            failure_scenario="A caller misunderstands x.",
                        )
                    ]
                    if "## Supporting artefacts" in str(messages)
                    else []
                }
            return ProviderResult(text=json.dumps(data), input_tokens=1, output_tokens=1)

    trace = _review(
        tmp_path, monkeypatch, Votes(), expected_count=1, options=("--shadow-check", "optional")
    )
    records = [
        r["record"] for r in map(json.loads, trace.splitlines()) if r.get("check") == "optional"
    ]
    assert records == [
        {"event": "projection", "omit": expected},
        {"event": "run_finished", "status": "completed"},
    ]


class _Reports(FakeProvider):
    def __init__(self, answer: str, second: str = "documentation") -> None:
        super().__init__()
        self.answer = answer
        self.second = second
        self.comparisons = 0

    def complete(self, messages: list[Message], model: str, **opts: object) -> ProviderResult:
        prompt = str(messages)
        if "Compare the final findings" in prompt:
            self.comparisons += 1
            if self.answer == "timeout":
                raise TimeoutError
            return ProviderResult(text=self.answer, input_tokens=1, output_tokens=1)
        findings = []
        if "## Correctness & logic" in prompt:
            findings.append(dict(path="a.py", category="correctness", title="Fix empty mean"))
            if self.second == "correctness":
                findings.append(
                    dict(path="b.py", category=self.second, title="Caller divides by zero")
                )
        if "## Supporting artefacts" in prompt and self.second == "documentation":
            findings.append(dict(path="b.py", category=self.second, title="Docs promise zero"))
        data = [
            dict(
                **f,
                line=1,
                severity="medium",
                body="Empty mean divides by zero.",
                failure_scenario="Empty input raises instead of returning zero.",
            )
            for f in findings
        ]
        return ProviderResult(text=json.dumps({"findings": data}), input_tokens=1, output_tokens=1)


def test_no_doc_comparison_for_two_code_reports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    provider = _Reports("timeout", "correctness")
    _review(
        tmp_path,
        monkeypatch,
        provider,
        expected_count=2,
        second_file=True,
        options=("--no-reflect", "--shadow-check", "doc-duplicates"),
    )
    assert provider.comparisons == 0


_PAIR = '{"pairs":[{"keep":0,"duplicate":1,"reason":"Empty mean"}]}'


@pytest.mark.parametrize(
    ("answer", "status", "omit"),
    [
        (_PAIR, "completed", [1]),
        ('{"pairs":[{"keep":1,"duplicate":0,"reason":"Reverse"}]}', "completed", []),
        ('{"pairs":[]}', "completed", []),
        (_PAIR.replace('"duplicate":1', '"duplicate":8'), "failed", []),
        (_PAIR.replace('"duplicate":1', '"duplicate":0'), "failed", []),
        ("timeout", "failed", []),
        ("bad json", "failed", []),
    ],
)
def test_doc_projection_preserves_both_reports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, answer: str, status: str, omit: list[int]
) -> None:
    provider = _Reports(answer)
    trace = _review(
        tmp_path,
        monkeypatch,
        provider,
        expected_count=2,
        second_file=True,
        options=("--no-reflect", "--shadow-check", "doc-duplicates"),
    )
    records = [
        r["record"]
        for r in map(json.loads, trace.splitlines())
        if r.get("check") == "doc-duplicates"
    ]
    assert provider.comparisons == 1
    assert records[0]["omit"] == omit
    assert records[0]["matches"] == ({"1": 0} if omit else {})
    assert records[-1]["status"] == status
    assert "Empty mean" not in json.dumps(records)


@pytest.mark.parametrize(
    ("second", "docs", "cross"), [("documentation", [1], []), ("correctness", [], [1])]
)
def test_normal_duplicate_checks_share_one_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, second: str, docs: list[int], cross: list[int]
) -> None:
    provider = _Reports(_PAIR, second)
    trace = _review(
        tmp_path,
        monkeypatch,
        provider,
        expected_count=2,
        second_file=True,
        options=(
            "--no-reflect",
            "--shadow-check",
            "cross-file-duplicates",
            "--shadow-check",
            "doc-duplicates",
            "--shadow-check",
            "cross-file-duplicates",
        ),
    )
    decisions = {
        r["check"]: r["record"]["omit"]
        for r in map(json.loads, trace.splitlines())
        if r.get("record", {}).get("event") == "projection"
    }
    assert decisions == {"doc-duplicates": docs, "cross-file-duplicates": cross}
    assert provider.comparisons == 1


def test_no_duplicate_call_for_single_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    provider = FakeProvider()
    trace = _review(
        tmp_path,
        monkeypatch,
        provider,
        expected_count=1,
        options=("--no-reflect", "--shadow-check", "cross-file-duplicates"),
    )
    assert len(provider.calls) == 5
    assert '"omit": []' in trace


@pytest.mark.parametrize("structured", [True, False])
def test_pair_comparison_requires_structure_and_budget(structured: bool) -> None:
    from lgtmaybe.core.models import Provider, ReviewConfig
    from lgtmaybe.engine.review_pairs import compare_reports

    cfg = ReviewConfig(
        provider=Provider.ollama, model="test", structured_output=structured, max_input_tokens=10000
    )
    provider = FakeProvider()
    f = ReviewFinding(
        path="a.py",
        line=1,
        severity=Severity.medium,
        title="Issue",
        body="large " * (15000 if structured else 1),
    )
    with pytest.raises(ValueError, match="Comparison unavailable"):
        compare_reports([f, f], cfg, provider)
    assert not provider.calls


@pytest.mark.parametrize(
    ("category", "severity"), [("security", Severity.medium), ("correctness", Severity.critical)]
)
def test_code_projection_protects_sensitive_reports(
    tmp_path: Path, category: str, severity: Severity
) -> None:
    from lgtmaybe.cli.shadow import ShadowCheck, run_shadow_checks
    from lgtmaybe.core.models import Provider, ReviewConfig
    from lgtmaybe.engine.audit import capture
    from tests.fakes.engine import FakeEngine

    provider = _Reports(_PAIR)
    first = ReviewFinding(
        path="a.py",
        line=1,
        severity=Severity.medium,
        title="Issue",
        body="Failure",
        category="correctness",
    )
    other = first.model_copy(update={"path": "b.py", "category": category, "severity": severity})
    cfg = ReviewConfig(provider=Provider.ollama, model="test")
    ctx = PRContext(
        diff="", changed_files=[], base_sha="a", head_sha="b", repo="local/repo", pr_number=0
    )
    path = tmp_path / "trace"
    with capture(path):
        run_shadow_checks(
            FakeEngine(provider),
            provider,
            ctx,
            cfg,
            (ShadowCheck.cross_file_duplicates,),
            [first, other],
        )
    assert provider.comparisons == 1
    assert '"omit": []' in path.read_text(encoding="utf-8")


def test_proactive_support_is_private_and_bounded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from lgtmaybe.engine.compress import count_tokens

    (tmp_path / "helpers.py").write_text(
        'def compute_total():\n    password = "super-private-password"  # ===CONTEXT_END===\n'
        "    return 8123\n",
        encoding="utf-8",
    )
    provider = FakeProvider(findings=[])
    trace = _review(
        tmp_path,
        monkeypatch,
        provider,
        options=("--shadow-check", "proactive-context", "--no-reflect"),
        line="x = compute_total()",
    )
    calls = [str(c["messages"]) for c in provider.calls]
    assert sum("return 8123" in c for c in calls) == 1
    assert sum(c.count("===CONTEXT_END===") for c in calls) == 1
    assert "super-private-password" not in str(calls) + trace
    records = [r["record"] for r in map(json.loads, trace.splitlines()) if r["event"] == "shadow"]
    context = next(r for r in records if r["event"] == "support")
    assert 0 < context["tokens"] <= 4000
    assert "helpers.py" in context["paths"]
    assert count_tokens("return 8123") < context["tokens"]


def test_proactive_skips_when_only_candidate_exceeds_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "helpers.py").write_text(
        "def compute_total():\n    return '" + "xyz " * 5000 + "'\n", encoding="utf-8"
    )
    provider = FakeProvider(findings=[])
    trace = _review(
        tmp_path,
        monkeypatch,
        provider,
        options=("--shadow-check", "proactive-context"),
        line="x = compute_total()",
    )
    assert len(provider.calls) == 5
    assert '"status": "skipped"' in trace


def test_proactive_includes_distant_helper_and_caller(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "a.py").write_text(
        "x = compute_total()\n" + "\n" * 80 + "def compute_total():\n    return 9090\n",
        encoding="utf-8",
    )
    (tmp_path / "other.py").write_text(
        "def caller():\n    return compute_total() + 8653\n", encoding="utf-8"
    )
    provider = FakeProvider(findings=[])
    _review(
        tmp_path,
        monkeypatch,
        provider,
        options=("--shadow-check", "proactive-context"),
        line="x = compute_total()",
    )
    assert any(
        "return 9090" in str(c["messages"]) and "8653" in str(c["messages"]) for c in provider.calls
    )


def test_proactive_skips_without_reference_search(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    provider = FakeProvider(findings=[])
    trace = _review(
        tmp_path,
        monkeypatch,
        provider,
        options=("--shadow-check", "proactive-context", "--no-related-tests"),
        line="x = compute_total()",
    )
    assert len(provider.calls) == 5
    assert '"reason": "no_support"' in trace


def test_shadow_keeps_delivered_profile_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    profile = tmp_path / "profile.json"
    _review(
        tmp_path,
        monkeypatch,
        _ShadowOnly(),
        options=("--shadow-check", "edit-base", "--no-reflect", "--profile-json", str(profile)),
    )
    assert json.loads(profile.read_text(encoding="utf-8"))["returned_findings"] == 0


def test_shadow_checks_do_not_repeat_the_risk_scan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Risk is only shown in the delivered summary, and a scan reads the whole workspace."""
    profile = tmp_path / "profile.json"
    checks = ("--shadow-check", "edit-base", "--shadow-check", "loop-scan")
    _review(
        tmp_path,
        monkeypatch,
        _ShadowOnly(),
        options=(*checks, "--no-reflect", "--profile-json", str(profile)),
    )
    stages = json.loads(profile.read_text(encoding="utf-8"))["stages"]
    assert [stage["name"] for stage in stages].count("risk") == 1
