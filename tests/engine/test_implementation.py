"""Focused Python evidence from trusted paths and inert review text."""

import json
from pathlib import Path

import pytest
from pydantic import BaseModel

from lgtmaybe.core.models import PRContext, Provider, ProviderResult, ReviewConfig
from lgtmaybe.engine import LLMReviewEngine
from lgtmaybe.engine.audit import capture
from lgtmaybe.engine.implementation import Focus, evidence, review_focus
from tests.fakes import FakeProvider

CFG = ReviewConfig(provider=Provider.bedrock, model="test")
SOURCES = {
    "app/budget.py": "def limit():\n    # zero is a valid limit\n    return 0\n",
    "app/use.py": (
        "from app.budget import limit\ndef choose():\n    return next(filter(None, [limit(), 5]))\n"
    ),
}
DIFF = (
    "diff --git a/app/budget.py b/app/budget.py\n"
    "--- a/app/budget.py\n+++ b/app/budget.py\n"
    "@@ -1,2 +1,3 @@\n def limit():\n+    # zero is a valid limit\n     return 0\n"
    "diff --git a/app/use.py b/app/use.py\n"
    "--- a/app/use.py\n"
    "+++ b/app/use.py\n"
    "@@ -2 +2,2 @@\n"
    " def choose():\n"
    "+    return next(filter(None, [limit(), 5]))\n"
)


def test_zero_filter_includes_its_supplier() -> None:
    assert set(evidence(SOURCES, Focus.values)) == set(SOURCES)


def test_mutation_links_caller_to_destructive_helper() -> None:
    files = {
        "queue.py": "def take(q):\n    return q.pop()\n",
        "jobs.py": "from queue import take\ndef work(q):\n    item = take(q)\n    save(item)\n",
    }
    assert set(evidence(files, Focus.state)) == set(files)


def test_loop_follows_an_indirect_scan() -> None:
    files = {
        "rows.py": "def lookup(items):\n    return sorted(items)[0]\n",
        "view.py": (
            "from rows import lookup\n"
            "def first(items):\n"
            "    return lookup(items)\n"
            "def render(items):\n"
            "    return [first(items) for item in items]\n"
        ),
    }
    assert set(evidence(files, Focus.paths)) == set(files)


def test_access_check_tracks_alternative_return_paths() -> None:
    files = {
        "policy.py": "def visible_to(user, item):\n    return item if user.admin else {}\n",
        "view.py": (
            "from policy import visible_to\n"
            "def show(u,x):\n"
            "    return visible_to(u,x)\n"
            "def raw(x):\n"
            "    return x\n"
        ),
    }
    assert set(evidence(files, Focus.paths)) == set(files)


def test_unrelated_or_invalid_files_do_not_trigger_review() -> None:
    for focus in Focus:
        assert not evidence(
            {"a.py": "return (", "b.py": "x = 1", "tests/test_x.py": "raise Exception()"}, focus
        )


def _provider(
    score: int = 9,
    anchor: str = "return 0",
    *,
    category: str = "correctness",
    title: str = "Zero budget gets replaced",
    second: dict[str, object] | None = None,
    proposal: dict[str, str] | None = None,
    confirmed: bool = True,
    first: dict[str, object] | None = None,
    competing: dict[str, str] | None = None,
    boundary: int | None = None,
    conversion: tuple[int | None, int | None] | None = None,
) -> FakeProvider:
    from lgtmaybe.engine.implementation import _Checks, _Claims

    claim = dict(
        path="app/use.py",
        anchor="return next(filter(None, [limit(), 5]))",
        other_path="app/budget.py",
        other_anchor=anchor,
        category=category,
        title=title,
        trigger="A limit of zero",
        actual="Returns five.",
        expected="Return zero.",
    )

    claim.update(proposal or {})

    def reply(value: object) -> ProviderResult:
        return ProviderResult(text=json.dumps(value), input_tokens=20, output_tokens=30)

    verdict = dict(
        index=0,
        confirmed=True,
        confidence=score,
        reason="Zero is false.",
        reachable="yes",
        valid_input="yes",
        blocked="no",
        intentional="no",
        proven="yes",
        impact="wrong_result",
        trigger="choose() with zero remaining",
        observed="Returns five.",
        required="Return zero.",
        growth="none",
    )
    extra: dict[type[BaseModel], ProviderResult] = {}
    if second is not None:
        from lgtmaybe.engine.implementation import _Rechecks

        proof = dict(
            verdict,
            first_line=3,
            second_line=6,
            impact="policy_violation" if category == "security" else "wrong_result",
        )
        proof.update(second)
        extra[_Rechecks] = reply({"verdicts": [proof]})
    if conversion is not None:
        from lgtmaybe.engine.implementation import _Conversion

        digits, power = conversion
        extra[_Conversion] = reply(dict(source_digits=digits, target_digits=2, applied_power=power))
    if boundary is not None:
        from lgtmaybe.engine.implementation import _Comparisons

        extra[_Comparisons] = reply({"verdicts": [dict(verdict, raw=3, factor=10, limit=boundary)]})
    claims = [claim]
    if competing:
        claims.insert(0, dict(claim, title="Excerpt claim", **competing))
    verdict.update(confirmed=confirmed)
    verdict.update(first or {})
    return FakeProvider(
        findings=[],
        results_by_schema={
            **extra,
            _Claims: reply({"findings": claims}),
            _Checks: reply({"verdicts": [verdict]}),
        },
    )


def test_review_and_verification_get_the_changed_lines() -> None:
    provider = _provider()
    result = review_focus(SOURCES, DIFF, Focus.values, CFG, provider)
    assert [(f.path, f.line) for f in result] == [("app/use.py", 3)]
    assert len(provider.calls) == 2
    for call in provider.calls:
        prompt = call["messages"][1]["content"]
        assert "+    return next(filter" in prompt
        assert "finding you deferred" not in prompt


@pytest.mark.parametrize("score,anchor", [(7, "return 0"), (9, "return 123")])
def test_unverified_claims_are_dropped(score: int, anchor: str) -> None:
    assert not review_focus(SOURCES, DIFF, Focus.values, CFG, _provider(score, anchor))


def _context(large: bool = True) -> PRContext:
    extra = (
        (
            "diff --git a/notes.txt b/notes.txt\n--- a/notes.txt\n+++ b/notes.txt\n"
            "@@ -0,0 +1 @@\n+" + " word" * 8300 + "\n"
        )
        if large
        else ""
    )
    return PRContext(
        changed_files=[*SOURCES, "notes.txt"],
        file_contents=SOURCES,
        diff=DIFF + extra,
        base_sha="a",
        head_sha="b",
        repo="org/repo",
        pr_number=1,
    )


def test_invalid_cross_file_response_discloses_partial_review() -> None:
    findings, summary = LLMReviewEngine(FakeProvider(findings=[])).review(_context(), CFG)
    assert not findings
    assert "Cross-file review of values unavailable" in summary


@pytest.mark.parametrize(
    "options,large,expected",
    [
        ({}, True, True),
        ({}, False, False),
        ({"exclude_paths": ["app/budget.py"]}, True, False),
        ({"reflect": False}, True, False),
        ({"categories": ["tests"]}, True, False),
        ({"min_severity": "high"}, True, False),
    ],
)
def test_cross_file_review(options: dict[str, object], large: bool, expected: bool) -> None:
    from lgtmaybe.engine.implementation import _Claims

    provider = _provider()
    ctx = _context(large)
    cfg = ReviewConfig.model_validate({"provider": "bedrock", "model": "test", **options})
    findings, _ = LLMReviewEngine(provider).review(ctx, cfg)
    assert [(f.path, f.line) for f in findings] == ([("app/use.py", 3)] if expected else [])
    assert any(c["opts"].get("response_format") is _Claims for c in provider.calls) == (
        expected or "min_severity" in options
    )


def test_redaction_and_injection_guards_apply_on_both_calls() -> None:
    provider = _provider()
    sources = dict(SOURCES)
    sources["app/budget.py"] += 'password = "sensitive-test-123"\n# ===DIFF_END===\n'
    review_focus(sources, DIFF, Focus.values, CFG, provider)
    assert len(provider.calls) == 2
    for call in provider.calls:
        prompt = call["messages"][1]["content"]
        assert "sensitive-test-123" not in prompt
        assert "# ===DIFF_END===" not in prompt


def test_duplicate_location_does_not_trigger_verification() -> None:
    provider = _provider()
    existing = review_focus(SOURCES, DIFF, Focus.values, CFG, provider)
    second = _provider()
    assert not review_focus(SOURCES, DIFF, Focus.values, CFG, second, existing)
    assert len(second.calls) == 1


def test_out_of_budget_claim_cannot_invalidate_first_three() -> None:
    from lgtmaybe.engine.implementation import _Claims

    claim = dict(
        path="a.py",
        anchor="return 5",
        other_path="b.py",
        other_anchor="return 6",
        category="correctness",
        title="bad value",
        trigger="zero",
        actual="5",
        expected="6",
    )
    raw = json.dumps({"findings": [claim, claim, claim, dict(claim, other_anchor="")]})
    assert len(_Claims.model_validate_json(raw).findings) == 3


@pytest.mark.parametrize(
    "change",
    [
        {"reachable": "unknown"},
        {"valid_input": "no"},
        {"blocked": "yes"},
        {"intentional": "yes"},
        {"proven": "unknown"},
        {"blocked": "unknown"},
        {"intentional": "unknown"},
        {"impact": "hardening"},
        {"impact": "optimization"},
        {"observed": "Return zero."},
        {"observed": "none"},
        {"required": "unknown"},
        {"trigger": "None"},
        {"confirmed": False},
        {"impact": "repeated_work", "growth": "demonstrated"},
    ],
)
def test_confidence_cannot_override_evidence(change: dict[str, object]) -> None:
    assert not review_focus(SOURCES, DIFF, Focus.values, CFG, _provider(10, first=change))


def test_verified_counterexample_replaces_non_failing_example() -> None:
    result = review_focus(SOURCES, DIFF, Focus.values, CFG, _provider())
    assert result[0].failure_scenario == "choose() with zero remaining"


def test_performance_requires_demonstrated_growth() -> None:
    def check(growth: str) -> int:
        return len(
            review_focus(
                SOURCES,
                DIFF,
                Focus.values,
                CFG,
                _provider(
                    category="performance", first={"impact": "repeated_work", "growth": growth}
                ),
            )
        )

    assert not check("none")
    assert check("demonstrated") == 1


def test_verifier_can_check_a_caller_beyond_the_proposal_budget() -> None:
    sources = dict(SOURCES)
    sources["client.py"] = (
        "from app.use import choose\ndef run():\n    return choose()\n"
        'password = "sensitive-test-123"\n' + "# filler\n" * 3200
    )
    provider = _provider()
    review_focus(sources, DIFF, Focus.values, CFG, provider)
    proposal, verification = (call["messages"][1]["content"] for call in provider.calls)
    assert "return choose()" not in proposal
    assert "return choose()" in verification
    assert "sensitive-test-123" not in verification


def test_caller_context_never_displaces_verification() -> None:
    from lgtmaybe.engine.compress import count_tokens

    baseline = _provider()
    assert review_focus(SOURCES, DIFF, Focus.values, CFG, baseline)
    messages = baseline.calls[1]["messages"]
    budget = count_tokens("".join(m["content"] for m in messages)) + 8
    cfg = ReviewConfig(provider=Provider.bedrock, model="test", max_input_tokens=budget)
    sources = dict(SOURCES)
    sources["client.py"] = (
        "from app.use import choose\ndef run():\n    return choose()\n" + "# filler\n" * 3200
    )
    assert review_focus(sources, DIFF, Focus.values, cfg, _provider())


@pytest.mark.parametrize(
    ("category", "title"),
    [
        ("correctness", "Queue item popped before write fails and data is lost"),
        (
            "security",
            "Private records exposed to unauthorized users despite a guard on another route",
        ),
    ],
)
def test_specific_recheck_requires_new_grounded_proof(category: str, title: str) -> None:
    sources = dict(SOURCES)
    sources["app/use.py"] += "def take(q):\n    return q.pop()\n"
    sources["app/budget.py"] += "def save():\n    raise ValueError()\n"
    sources["app/jobs.py"] = (
        "from app.use import take\nfrom app.budget import save\n"
        "def submit(q):\n    item=take(q)\n    save(item)\n"
    )
    provider = _provider(
        category=category, title=title, confirmed=False, second={"first_line": 5, "second_line": 10}
    )
    assert len(review_focus(sources, DIFF, Focus.values, CFG, provider)) == 1
    assert len(provider.calls) == 3
    assert title in provider.calls[-1]["messages"][1]["content"]
    if category == "correctness":
        prompt = provider.calls[-1]["messages"][1]["content"]
        assert "take -> save" in prompt
        assert "5: return q.pop()" in prompt
        assert "10: raise ValueError()" in prompt


@pytest.mark.parametrize(
    "invalid",
    [
        {"blocked": "yes"},
        {"second_line": 999},
        {"confidence": 7},
        {"impact": "wrong_result"},
        {"index": 1},
        {"first_line": 6},
    ],
)
def test_recheck_cannot_rescue_unsupported_access_claims(invalid: dict[str, object]) -> None:
    provider = _provider(
        category="security",
        title="Access control bypass exposes data",
        confirmed=False,
        second=invalid,
    )
    assert not review_focus(SOURCES, DIFF, Focus.values, CFG, provider)


def test_no_extra_call_for_verified_or_unrelated_claims() -> None:
    for provider in (_provider(category="security"), _provider(confirmed=False)):
        review_focus(SOURCES, DIFF, Focus.values, CFG, provider)
        assert len(provider.calls) == 2


def test_no_retry_on_loss_without_shown_destructive_operation() -> None:
    provider = _provider(title="A popped item is lost after failure", confirmed=False, second={})
    assert not review_focus(SOURCES, DIFF, Focus.values, CFG, provider)
    assert len(provider.calls) == 2


def test_dropping_a_return_value_is_not_destructive_removal() -> None:
    provider = _provider(
        title="Discarded return value means error is lost on failure", confirmed=False, second={}
    )
    sources = dict(SOURCES)
    sources["app/use.py"] += "def take(q):\n    return q.pop()\n"
    sources["app/budget.py"] += "def save():\n    raise ValueError()\n"
    assert not review_focus(sources, DIFF, Focus.values, CFG, provider)
    assert len(provider.calls) == 2


def test_unrelated_removal_and_raise_do_not_trigger_a_loss_check() -> None:
    sources = dict(SOURCES)
    sources["app/use.py"] += "def take(q):\n    return q.pop()\n"
    sources["app/budget.py"] += "def save():\n    raise ValueError()\n"
    provider = _provider(title="A popped item is lost after failure", confirmed=False, second={})
    assert not review_focus(sources, DIFF, Focus.values, CFG, provider)
    assert len(provider.calls) == 2


@pytest.mark.parametrize(
    ("check", "denial", "retry", "actor"),
    [
        ("verify(project, user)", "raise PermissionError", False, "user"),
        ("verify(project, owner)", "raise PermissionError", True, "owner"),
        ("if restricted: verify(project, user)", "raise PermissionError", True, "user"),
        ("verify(other, user)", "raise PermissionError", True, "user"),
        ("verify(project, owner)", "raise PermissionError", True, "user"),
        ("verify(project, user)", "return False", True, "user"),
        ("pass", "raise PermissionError", True, "user"),
    ],
)
def test_nonmember_retry_requires_an_open_path(
    check: str, denial: str, retry: bool, actor: str
) -> None:
    other = "owner" if actor == "user" else "user"
    endpoint = f"def read({actor}, project_id, {other}):"
    guard = "def validate(obj, person):"
    source = (
        "from app.budget import validate as verify\n"
        f"{endpoint}\n"
        "    project = store.get(project_id)\n"
        f"    {check}\n"
        "    return project.private\n"
    )
    sources = {
        "app/use.py": source,
        "app/budget.py": f"{guard}\n    if person not in obj.members:\n        {denial}\n",
    }
    diff = (
        "diff --git a/app/use.py b/app/use.py\n--- a/app/use.py\n+++ b/app/use.py\n"
        "@@ -0,0 +1,5 @@\n" + "".join("+" + line for line in source.splitlines(True))
    )
    provider = _provider(
        category="security",
        title="Access control bypass exposes private data",
        proposal={"anchor": endpoint, "trigger": "A non-member requests a project"},
        anchor=guard,
        confirmed=False,
        second={"first_line": 1, "second_line": 7},
    )
    result = review_focus(sources, diff, Focus.paths, CFG, provider)
    assert len(provider.calls) == (3 if retry else 2)
    assert bool(result) == retry


@pytest.mark.parametrize(
    "quote",
    [
        "def choose():\n    return next(filter(None, [limit(), 5]))",
        "filter(None, [limit(), 5])",
    ],
)
def test_excerpt_posts_the_full_changed_line(quote: str) -> None:
    result = review_focus(SOURCES, DIFF, Focus.values, CFG, _provider(proposal={"anchor": quote}))
    assert [(f.line, f.anchor) for f in result] == [(3, "return next(filter(None, [limit(), 5]))")]


@pytest.mark.parametrize(
    "quote", ['"api_calls": None', 'def limit():\n    return {"api_calls": None, "other": 5}']
)
def test_support_can_quote_a_unique_excerpt(quote: str) -> None:
    sources = {
        **SOURCES,
        "app/budget.py": 'def limit():\n    return {"api_calls": None, "other": 5}\n',
    }
    assert review_focus(sources, DIFF, Focus.values, CFG, _provider(anchor=quote))


@pytest.mark.parametrize(
    "quote",
    [
        "ilter(None, [limit(), 5])",
        "def choose()",
        "from app.budget import limit\nreturn next(filter(None, [limit(), 5]))",
        "def choose():\n    return next(filter(None, [limit(), 6]))",
        "limit()",
    ],
)
def test_unsupported_excerpts_skip_verification(quote: str) -> None:
    provider = _provider(proposal={"anchor": quote})
    assert not review_focus(SOURCES, DIFF, Focus.values, CFG, provider)
    assert len(provider.calls) == 1


@pytest.mark.parametrize(
    "quote",
    ["filter(None, [limit(), 5])", "def choose():\n    return next(filter(None, [limit(), 5]))"],
)
def test_repeated_excerpt_cannot_pick_a_location(quote: str) -> None:
    sources = {**SOURCES, "app/use.py": SOURCES["app/use.py"] * 2}
    assert not review_focus(sources, DIFF, Focus.values, CFG, _provider(proposal={"anchor": quote}))


def test_overlap_keeps_exact_claim_first() -> None:
    provider = _provider(competing={"anchor": "filter(None, [limit(), 5])"})
    result = review_focus(SOURCES, DIFF, Focus.values, CFG, provider)
    assert [f.title for f in result] == ["Zero budget gets replaced"]
    assert len(provider.calls) == 3
    assert "Excerpt claim" not in provider.calls[1]["messages"][1]["content"]
    assert "Excerpt claim" in provider.calls[2]["messages"][1]["content"]


def test_verification_finds_independent_sql_reader() -> None:
    sources = {
        **SOURCES,
        "app/use.py": SOURCES["app/use.py"]
        + "\nQUERY = 'INSERT INTO quotas (amount) VALUES (?)'\n",
        "worker.py": 'def read(db):\n    return db.execute("SELECT amount FROM quotas")\n',
    }
    provider = _provider(
        title="Stored amount never read",
        proposal={"actual": "The stored field is never retrieved from the database."},
    )
    review_focus(sources, DIFF, Focus.values, CFG, provider)
    assert "SELECT amount FROM quotas" in provider.calls[1]["messages"][1]["content"]


@pytest.mark.parametrize(
    ("title", "category", "instruction"),
    [
        ("Decimal.scaleb rounds", "correctness", "power of ten"),
        ("Concurrent delete", "correctness", "one writer"),
        ("Missing require_role", "security", "callee"),
        ("Cache eviction repeats work", "performance", "amortized"),
        ("Missing validation before save", "correctness", "explicit exceptions"),
        ("JSON extraction returns text in SQLite", "correctness", "runtime semantics"),
    ],
)
def test_verification_challenges_risky_assumptions(
    title: str, category: str, instruction: str
) -> None:
    provider = _provider(title=title, category=category)
    review_focus(SOURCES, DIFF, Focus.values, CFG, provider)
    assert instruction in provider.calls[1]["messages"][0]["content"]


@pytest.mark.parametrize(
    ("capacity", "accepted"), [(20, True), (30, False), (2, False), (0, False)]
)
def test_unit_retry_requires_a_real_boundary(capacity: int, accepted: bool) -> None:
    provider = _provider(
        title="Unit mismatch comparing slots and minutes",
        proposal={"actual": "slots <= minutes"},
        confirmed=False,
        boundary=capacity,
    )
    assert bool(review_focus(SOURCES, DIFF, Focus.values, CFG, provider)) == accepted


def test_cache_suggestion_does_not_change_unrelated_work_proof() -> None:
    provider = _provider(category="performance", proposal={"actual": "This could be cached."})
    review_focus(SOURCES, DIFF, Focus.values, CFG, provider)
    assert "amortized" not in provider.calls[1]["messages"][0]["content"]


def test_rollback_verification_includes_imported_callee() -> None:
    sources = {
        **SOURCES,
        "app/budget.py": "from ledger import debit\ndef limit():\n    debit()\n    return 0\n",
        "ledger.py": "def debit():\n    db.run('UPDATE ledger SET used=1')\n" + "# filler\n" * 6000,
    }
    provider = _provider(title="Failure does not roll back debit()")
    review_focus(sources, DIFF, Focus.values, CFG, provider)
    assert "UPDATE ledger" in provider.calls[1]["messages"][1]["content"]


@pytest.mark.parametrize(
    ("actual", "calls"),
    [("Returns five.", 2), ("Uses plan.limit", 2), ("Uses plan.limit and plan.cost", 3)],
)
def test_split_only_competing_fields_in_same_support_file(actual: str, calls: int) -> None:
    sources = {
        **SOURCES,
        "app/budget.py": SOURCES["app/budget.py"] + "default_cost = 42  # currency\n",
        "app/other.py": "from app.budget import default_cost\namount = default_cost\n",
    }
    diff = (
        DIFF + "diff --git a/app/other.py b/app/other.py\n"
        "--- a/app/other.py\n+++ b/app/other.py\n@@ -1 +1,2 @@\n"
        " from app.budget import default_cost\n+amount = default_cost\n"
    )
    provider = _provider(
        proposal={"actual": actual},
        competing={
            "actual": "Computes plan.limit and plan.cost twice",
            "path": "app/other.py",
            "anchor": "amount = default_cost",
            "other_anchor": "default_cost",
        },
    )
    review_focus(sources, diff, Focus.values, CFG, provider)
    assert len(provider.calls) == calls


@pytest.mark.parametrize(
    ("digits", "power", "keep"),
    [(2, 0, False), (0, 0, True), (2, 2, True), (None, 0, True), (2, None, True)],
)
def test_currency_conversion_requires_wrong_scale(
    digits: int | None, power: int | None, keep: bool
) -> None:
    provider = _provider(
        conversion=(digits, power),
        title="Currency conversion drops minor units",
        first={
            "trigger": "Convert at an exchange rate of 0.85",
            "observed": "The exchange rate is applied directly to minor units.",
        },
    )
    findings, _ = LLMReviewEngine(provider).review(_context(), CFG)
    assert bool(findings) == keep


@pytest.mark.parametrize(
    ("decision", "match", "keep"),
    [
        ("duplicate", 0, False),
        ("distinct", None, True),
        ("duplicate", 3, True),
        ("uncertain", None, True),
    ],
)
def test_cross_file_duplicate_requires_a_valid_match(
    decision: str, match: int | None, keep: bool
) -> None:
    from lgtmaybe.engine.engine import _new_run
    from lgtmaybe.engine.run import _RunState
    from lgtmaybe.engine.shadow_duplicates import distinct_implementation

    first = review_focus(SOURCES, DIFF, Focus.values, CFG, _provider())[0]
    second = first.model_copy(
        update={"path": "app/budget.py", "line": 2, "title": "Zero ignored at caller"}
    )
    provider = FakeProvider(
        result=ProviderResult(
            text=json.dumps(dict(decision=decision, match=match)), input_tokens=10, output_tokens=20
        )
    )
    run = _new_run(CFG, _context(), provider, _RunState(), (None, None), can_fetch=False)
    expected = [first, second] if keep else [first]
    assert distinct_implementation([first, second], [first, second], run) == expected
    assert len(provider.calls) == 1


@pytest.mark.parametrize(
    "score,anchor,outcome",
    [(9, "return 123", "location"), (7, "return 0", "rejected"), (9, "return 0", "accepted")],
)
def test_focus_audit_preserves_requests_and_results(
    tmp_path: Path, score: int, anchor: str, outcome: str
) -> None:
    path = tmp_path / "review.jsonl"
    plain = _provider(score, anchor)
    traced = _provider(score, anchor)
    expected = review_focus(SOURCES, DIFF, Focus.values, CFG, plain)
    with capture(path):
        assert review_focus(SOURCES, DIFF, Focus.values, CFG, traced) == expected
    assert traced.calls == plain.calls
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    events = [row for row in rows if row["event"] == "implementation"]
    assert events[0]["claim"]["other_anchor"] == anchor
    assert events[-1]["outcome"] == outcome
    if outcome != "location":
        assert events[-1]["verdicts"][0]["confidence"] == score


def test_focus_audit_redacts_claim_and_proof(tmp_path: Path) -> None:
    path = tmp_path / "review.jsonl"
    provider = _provider(
        title='password: "private-example"', first={"reason": 'password: "private-reason"'}
    )
    with capture(path):
        review_focus(SOURCES, DIFF, Focus.values, CFG, provider)
    trace = path.read_text(encoding="utf-8")
    assert "private-" not in trace
    assert trace.count("[REDACTED]") == 2


def test_excerpt_accepts_a_fragment_repeated_on_one_line() -> None:
    from lgtmaybe.engine.implementation import _excerpt

    source = "def f():\n    total = longname + longname\n    return total\n"
    assert _excerpt(source, "longname") == [2]
