"""Declared co-change rules: files a team says must change together.

``co_change`` is trusted config. A rule names a ``when`` glob and the
``expect`` globs that should change with it. The check is a pure function of
the pull request's changed files, with no model call:

- a rule breaks when a changed (not deleted) file matches ``when`` and no
  changed file matches any ``expect`` glob;
- the globs are the path filters' globs, so ``**/`` also matches at the root;
- it is judged on the WHOLE pull request, so an incremental run does not
  report a test that an earlier commit already added;
- a broken rule becomes one deterministic finding with no line, so it lands in
  the review body and the reflection auditor never sees it.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from lgtmaybe.core.comment import partition_findings, render_demoted
from lgtmaybe.core.diff import build_commentable_lines
from lgtmaybe.core.findings import finding_fingerprint, finding_identity
from lgtmaybe.core.models import (
    CO_CHANGE_CATEGORY,
    CoChangeBreak,
    CoChangeRule,
    FindingRule,
    FindingRuleAction,
    FindingRuleMatch,
    PRContext,
    ReviewFinding,
    Severity,
)
from lgtmaybe.engine import LLMReviewEngine
from lgtmaybe.engine.cochange import broken_rules, co_change_breaks, co_change_findings
from lgtmaybe.engine.engine import _cap_scans
from lgtmaybe.engine.static_analysis import MAX_SCAN_FINDINGS
from lgtmaybe.review import run_review
from tests.conftest import make_cfg
from tests.fakes import FakeProvider

BILLING = CoChangeRule(when="src/billing/**", expect=["tests/billing/**", "docs/billing.md"])


def _modified(path: str) -> str:
    return f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n@@ -1 +1 @@\n-old\n+new\n"


def _deleted(path: str) -> str:
    return (
        f"diff --git a/{path} b/{path}\ndeleted file mode 100644\n"
        f"--- a/{path}\n+++ /dev/null\n@@ -1 +0,0 @@\n-old\n"
    )


def _ctx(*patches: tuple[str, str]) -> PRContext:
    return PRContext(
        diff="".join(patch for _, patch in patches),
        changed_files=[path for path, _ in patches],
        base_sha="base",
        head_sha="head",
        repo="o/r",
        pr_number=1,
    )


# --- The pure check: rules and changed files in, broken rules out ----------------


def test_a_when_match_with_no_expected_change_breaks_the_rule() -> None:
    breaks = broken_rules([BILLING], ["src/billing/invoice.py", "README.md"])

    assert breaks == [CoChangeBreak(rule=BILLING, matched=["src/billing/invoice.py"])]


def test_no_when_match_breaks_nothing() -> None:
    assert broken_rules([BILLING], ["src/shipping/rate.py"]) == []


def test_any_one_expected_change_satisfies_the_rule() -> None:
    assert broken_rules([BILLING], ["src/billing/invoice.py", "docs/billing.md"]) == []
    assert broken_rules([BILLING], ["src/billing/invoice.py", "tests/billing/test_tax.py"]) == []


def test_deleting_the_when_files_only_breaks_nothing() -> None:
    changed = ["src/billing/legacy.py"]

    assert broken_rules([BILLING], changed, deleted={"src/billing/legacy.py"}) == []


def test_a_deleted_file_is_left_out_of_the_matched_list() -> None:
    changed = ["src/billing/legacy.py", "src/billing/invoice.py"]

    (broken,) = broken_rules([BILLING], changed, deleted={"src/billing/legacy.py"})

    assert broken.matched == ["src/billing/invoice.py"]


def test_a_deleted_expected_file_still_counts_as_changed() -> None:
    """Removing a test alongside the code it tested is a change to the tests."""
    changed = ["src/billing/invoice.py", "tests/billing/test_old.py"]

    assert broken_rules([BILLING], changed, deleted={"tests/billing/test_old.py"}) == []


def test_a_double_star_prefix_also_matches_at_the_repo_root() -> None:
    rule = CoChangeRule(when="**/*.sql", expect=["**/MIGRATIONS.md"])

    assert broken_rules([rule], ["schema.sql"]) == [
        CoChangeBreak(rule=rule, matched=["schema.sql"])
    ]
    assert broken_rules([rule], ["schema.sql", "MIGRATIONS.md"]) == []


def test_each_rule_is_judged_on_its_own_in_config_order() -> None:
    api = CoChangeRule(when="api/**", expect=["openapi.yml"], severity=Severity.medium)
    changed = ["src/billing/b.py", "src/billing/a.py", "api/routes.py", "openapi.yml"]
    schema = CoChangeRule(when="db/**", expect=["db/migrations/**"])

    breaks = broken_rules([schema, BILLING, api], changed)

    assert breaks == [CoChangeBreak(rule=BILLING, matched=["src/billing/a.py", "src/billing/b.py"])]


def test_no_rules_breaks_nothing() -> None:
    assert broken_rules([], ["src/billing/invoice.py"]) == []


# --- Reading the pull request ------------------------------------------------------


def test_deletions_are_read_from_the_diff() -> None:
    ctx = _ctx(("src/billing/legacy.py", _deleted("src/billing/legacy.py")))

    assert co_change_breaks(ctx, [BILLING]) == []


def test_hunk_content_cannot_hide_a_file_by_claiming_it_is_deleted() -> None:
    path = "src/billing/invoice.py"
    # The added line "++ /dev/null" renders as "+++ /dev/null".
    patch = _modified(path).replace("+new\n", "+++ /dev/null\n")

    breaks = co_change_breaks(_ctx((path, patch)), [BILLING])

    assert [b.matched for b in breaks] == [[path]]


def test_a_modified_when_file_in_the_diff_breaks_the_rule() -> None:
    ctx = _ctx(("src/billing/invoice.py", _modified("src/billing/invoice.py")))

    assert co_change_breaks(ctx, [BILLING]) == [
        CoChangeBreak(rule=BILLING, matched=["src/billing/invoice.py"])
    ]


# --- The finding a broken rule becomes ---------------------------------------------


def test_a_broken_rule_is_an_unanchored_deterministic_finding() -> None:
    (finding,) = co_change_findings(
        [CoChangeBreak(rule=BILLING, matched=["src/billing/invoice.py"])]
    )

    assert finding.category == CO_CHANGE_CATEGORY
    assert finding.category.startswith("scan:")
    assert finding.anchored is False
    # The anchor is the normalised rule, never a diff line: it keys the identity.
    assert finding.anchor == "co-change: src/billing/** -> docs/billing.md, tests/billing/**"
    assert finding.suggestion is None
    assert finding.severity is Severity.low
    # The rule's key, not a matched file: the hidden ids derive from it.
    assert finding.path == "src/billing/**"


def test_the_finding_names_the_rule_the_files_and_the_unmet_globs() -> None:
    (finding,) = co_change_findings(
        [CoChangeBreak(rule=BILLING, matched=["src/billing/a.py", "src/billing/b.py"])]
    )

    assert "src/billing/**" in finding.title
    for text in ("`src/billing/**`", "`src/billing/a.py`", "`src/billing/b.py`"):
        assert text in finding.body
    assert "`tests/billing/**`" in finding.body
    assert "`docs/billing.md`" in finding.body
    # Plain language: two to four short sentences.
    sentences = [s for s in finding.body.replace("\n", " ").split(". ") if s.strip()]
    assert 2 <= len(sentences) <= 4


def test_a_long_matched_list_is_cut_short_and_counted() -> None:
    matched = [f"src/billing/m{i}.py" for i in range(9)]
    (finding,) = co_change_findings([CoChangeBreak(rule=BILLING, matched=matched)])

    assert "`src/billing/m0.py`" in finding.body
    assert "`src/billing/m8.py`" not in finding.body
    assert "and 4 more" in finding.body


def test_the_finding_keeps_the_rule_severity() -> None:
    rule = CoChangeRule(when="api/**", expect=["openapi.yml"], severity=Severity.high)
    (finding,) = co_change_findings([CoChangeBreak(rule=rule, matched=["api/x.py"])])

    assert finding.severity is Severity.high


def test_the_hidden_ids_hold_for_the_life_of_the_rule() -> None:
    """A PR that later adds an earlier-sorting match keeps the same ids.

    `ignore_fingerprints`, 👎 feedback and posted-id dedupe all key on these, so
    they must derive from the rule, never from which file happened to match.
    """
    first = co_change_findings([CoChangeBreak(rule=BILLING, matched=["src/billing/m.py"])])[0]
    second = co_change_findings(
        [CoChangeBreak(rule=BILLING, matched=["src/billing/a.py", "src/billing/m.py"])]
    )[0]

    assert finding_fingerprint(first.path, first.title) == finding_fingerprint(
        second.path, second.title
    )
    assert finding_identity(first) == finding_identity(second)
    assert "m.py" not in first.title and "a.py" not in second.title


def test_rules_with_different_expectations_have_different_fingerprints() -> None:
    docs = CoChangeRule(when="src/billing/**", expect=["docs/billing.md"])
    tests = CoChangeRule(when="src/billing/**", expect=["tests/billing/**"])
    one, two = co_change_findings(
        [
            CoChangeBreak(rule=docs, matched=["src/billing/a.py"]),
            CoChangeBreak(rule=tests, matched=["src/billing/a.py"]),
        ]
    )

    assert finding_fingerprint(one.path, one.title) != finding_fingerprint(two.path, two.title)
    assert finding_identity(one) != finding_identity(two)


def test_the_identity_ignores_the_order_expect_is_written_in() -> None:
    swapped = CoChangeRule(when=BILLING.when, expect=list(reversed(BILLING.expect)))
    one, two = co_change_findings(
        [
            CoChangeBreak(rule=BILLING, matched=["src/billing/a.py"]),
            CoChangeBreak(rule=swapped, matched=["src/billing/b.py"]),
        ]
    )

    assert finding_identity(one) == finding_identity(two)


def test_hostile_file_names_cannot_break_out_of_their_code_span() -> None:
    matched = ["src/billing/`evil`\n# Heading.py"]
    (finding,) = co_change_findings([CoChangeBreak(rule=BILLING, matched=matched)])

    assert "\n#" not in finding.body
    assert "`src/billing/evil # Heading.py`" in finding.body


# --- Config validation ---------------------------------------------------------------


def test_severity_defaults_to_low() -> None:
    assert CoChangeRule(when="a/**", expect=["b/**"]).severity is Severity.low


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({"expect": ["b/**"]}, "when"),
        ({"when": "a/**"}, "expect"),
        ({"when": "a/**", "expect": []}, "expect"),
        ({"when": "  ", "expect": ["b/**"]}, "when"),
        ({"when": "a/**", "expect": ["b/**", " "]}, "expect"),
        ({"when": "a/**", "expect": ["b/**"], "severity": "urgent"}, "severity"),
        ({"when": "a/**", "expect": ["b/**"], "unless": "c/**"}, "unless"),
    ],
)
def test_an_invalid_rule_fails_validation_with_a_clear_message(
    data: dict[str, object], message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        CoChangeRule.model_validate(data)


def test_review_config_defaults_to_no_rules() -> None:
    assert make_cfg().co_change == []


def test_review_config_accepts_rules() -> None:
    cfg = make_cfg(co_change=[{"when": "src/billing/**", "expect": ["tests/billing/**"]}])

    assert cfg.co_change == [CoChangeRule(when="src/billing/**", expect=["tests/billing/**"])]


# --- Through the engine ------------------------------------------------------------------

_INVOICE = ("src/billing/invoice.py", _modified("src/billing/invoice.py"))


def _review(
    tmp_path: Path, ctx: PRContext, provider: FakeProvider | None = None, **cfg: object
) -> tuple[list[ReviewFinding], str]:
    engine = LLMReviewEngine(provider or FakeProvider(findings=[]), workspace_root=tmp_path)
    return engine.review(ctx, make_cfg(**cfg))


def _co_change(findings: list[ReviewFinding]) -> list[ReviewFinding]:
    return [f for f in findings if f.category == CO_CHANGE_CATEGORY]


def test_a_broken_rule_posts_in_the_review_body(tmp_path: Path) -> None:
    ctx = _ctx(_INVOICE)

    findings, summary = _review(tmp_path, ctx, co_change=[BILLING])

    (finding,) = _co_change(findings)
    inline, demoted, broad = partition_findings(
        findings, build_commentable_lines(ctx.diff), lambda f: f
    )
    assert inline == [] and broad == []
    assert "src/billing/**" in render_demoted(demoted)
    assert not summary.startswith("👍 LGTM!")


def test_the_reflection_auditor_never_sees_a_broken_rule(tmp_path: Path) -> None:
    audited, unaudited = FakeProvider(findings=[]), FakeProvider(findings=[])

    findings, _ = _review(tmp_path, _ctx(_INVOICE), audited, co_change=[BILLING], reflect=True)
    _review(tmp_path, _ctx(_INVOICE), unaudited, co_change=[BILLING], reflect=False)

    assert len(_co_change(findings)) == 1
    # No reflection call: with no model finding there is nothing to audit.
    assert len(audited.calls) == len(unaudited.calls)


def test_the_unanchored_floor_does_not_drop_a_broken_rule(tmp_path: Path) -> None:
    findings, _ = _review(
        tmp_path, _ctx(_INVOICE), co_change=[BILLING], unanchored_min_severity=Severity.critical
    )

    assert len(_co_change(findings)) == 1


def test_two_rules_on_one_when_glob_both_post(tmp_path: Path) -> None:
    tests = CoChangeRule(when="src/billing/**", expect=["tests/billing/**"])
    docs = CoChangeRule(when="src/billing/**", expect=["docs/billing.md"])

    findings, _ = _review(tmp_path, _ctx(_INVOICE), co_change=[tests, docs])

    posted = _co_change(findings)
    assert len(posted) == 2
    assert len({finding_identity(f) for f in posted}) == 2
    assert len({finding_fingerprint(f.path, f.title) for f in posted}) == 2


def test_the_title_keeps_globs_inside_code_spans() -> None:
    """A bare `**` would close the bold title the gateways render."""
    (finding,) = co_change_findings([CoChangeBreak(rule=BILLING, matched=["src/billing/a.py"])])

    assert (
        finding.title == "`src/billing/**` changed without `tests/billing/**` or `docs/billing.md`"
    )


def test_min_severity_applies(tmp_path: Path) -> None:
    medium = CoChangeRule(when="src/**", expect=["tests/**"], severity=Severity.medium)

    findings, _ = _review(
        tmp_path, _ctx(_INVOICE), co_change=[BILLING, medium], min_severity=Severity.medium
    )

    assert [f.severity for f in _co_change(findings)] == [Severity.medium]


def test_ignore_fingerprints_applies(tmp_path: Path) -> None:
    (finding,) = co_change_findings(co_change_breaks(_ctx(_INVOICE), [BILLING]))
    fingerprint = finding_fingerprint(finding.path, finding.title)

    findings, _ = _review(
        tmp_path, _ctx(_INVOICE), co_change=[BILLING], ignore_fingerprints=[fingerprint]
    )

    assert _co_change(findings) == []


def test_finding_rules_can_target_the_category(tmp_path: Path) -> None:
    drop = FindingRule(
        match=FindingRuleMatch(category=CO_CHANGE_CATEGORY), action=FindingRuleAction(drop=True)
    )

    findings, _ = _review(tmp_path, _ctx(_INVOICE), co_change=[BILLING], finding_rules=[drop])

    assert _co_change(findings) == []


def test_an_inline_pragma_in_the_pr_cannot_suppress_a_broken_rule(tmp_path: Path) -> None:
    """The pragma is PR-author text; the rule is the maintainers' config."""
    ctx = _ctx(_INVOICE).model_copy(
        update={"file_contents": {"src/billing/invoice.py": "# lgtmaybe: ignore\nnew\n"}}
    )

    findings, _ = _review(tmp_path, ctx, co_change=[BILLING])

    assert len(_co_change(findings)) == 1


def test_no_rules_is_byte_identical(tmp_path: Path) -> None:
    unset = _review(tmp_path, _ctx(_INVOICE))
    unbroken = _review(
        tmp_path, _ctx(_INVOICE), co_change=[CoChangeRule(when="api/**", expect=["x"])]
    )

    assert _co_change(unset[0]) == []
    assert unset == unbroken


def test_a_verdict_carried_on_the_context_is_used_as_is(tmp_path: Path) -> None:
    """The CLI judges the whole PR before incremental scoping narrows the diff."""
    ctx = _ctx(_INVOICE).model_copy(update={"co_change": []})

    findings, _ = _review(tmp_path, ctx, co_change=[BILLING])

    assert _co_change(findings) == []


def test_the_scan_cap_never_spends_a_slot_on_a_broken_rule() -> None:
    """The cap bounds inline tool comments; declared rules are bounded by config."""
    scans = [
        ReviewFinding(
            path="a.py",
            line=i + 1,
            severity=Severity.high,
            title=f"ruff: R{i}",
            body="b",
            category="scan:ruff",
        )
        for i in range(MAX_SCAN_FINDINGS + 1)
    ]
    (broken,) = co_change_findings([CoChangeBreak(rule=BILLING, matched=["src/billing/a.py"])])

    capped = _cap_scans([*scans, broken], off_diff=0)

    assert broken in capped
    assert len(capped) == MAX_SCAN_FINDINGS + 1


# --- Incremental review: the whole pull request is judged -------------------------------


def _incremental(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, full: PRContext, inc: str):  # type: ignore[no-untyped-def]
    from tests.cli.test_incremental_review import IncrementalFakeGitHub, RecordingEngine

    monkeypatch.chdir(tmp_path)
    github = IncrementalFakeGitHub(full, last_sha="h1", compare_result=inc)
    engine = RecordingEngine()
    cfg = make_cfg(incremental=True, co_change=[BILLING])
    run_review(github=github, engine=engine, cfg=cfg, dry_run=False)
    return engine.reviewed_ctxs[0]


def test_a_test_added_in_an_earlier_commit_still_counts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    full = _ctx(_INVOICE, ("tests/billing/test_tax.py", _modified("tests/billing/test_tax.py")))

    reviewed = _incremental(tmp_path, monkeypatch, full, _INVOICE[1])

    assert reviewed.diff == _INVOICE[1]
    assert reviewed.co_change == []


def test_a_deletion_in_an_earlier_commit_still_counts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    legacy = ("src/billing/legacy.py", _deleted("src/billing/legacy.py"))
    full = _ctx(legacy, ("README.md", _modified("README.md")))

    reviewed = _incremental(tmp_path, monkeypatch, full, _modified("README.md"))

    assert reviewed.co_change == []


def test_a_rule_the_whole_pr_breaks_is_carried_to_the_engine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    full = _ctx(_INVOICE, ("README.md", _modified("README.md")))

    reviewed = _incremental(tmp_path, monkeypatch, full, _modified("README.md"))

    assert reviewed.co_change == [CoChangeBreak(rule=BILLING, matched=["src/billing/invoice.py"])]


def test_run_review_judges_nothing_without_rules(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.cli.test_incremental_review import IncrementalFakeGitHub, RecordingEngine

    monkeypatch.chdir(tmp_path)
    engine = RecordingEngine()
    github = IncrementalFakeGitHub(_ctx(_INVOICE), last_sha="h1", compare_result=_INVOICE[1])

    run_review(github=github, engine=engine, cfg=make_cfg(incremental=True), dry_run=False)

    assert engine.reviewed_ctxs[0].co_change is None


class _FailingProvider(FakeProvider):
    def complete(self, messages, model, **opts):  # type: ignore[no-untyped-def,override]
        self.calls.append({"messages": messages, "model": model, "opts": opts})
        raise TimeoutError("connection timed out")


def test_a_broken_rule_is_posted_even_when_every_model_call_fails(tmp_path: Path) -> None:
    """The co-change finding is deterministic: a dead model backend must not
    turn it into an "every review call failed" abort."""
    engine = LLMReviewEngine(_FailingProvider(findings=[]), workspace_root=tmp_path)

    findings, _ = engine.review(_ctx(_INVOICE), make_cfg(co_change=[BILLING]))

    assert _co_change(findings)
