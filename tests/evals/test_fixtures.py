"""Structural checks on the eval fixtures — they load and parse as expected.

These are pure (no model): they guard that a fixture's diff is well-formed and
that the large multi-file fixture really exercises the multi-file path, so a
broken fixture fails fast in the pytest gate rather than only in the live
ollama e2e run.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest

from evals import run as run_mod
from evals.scorer import _eval_ctx, score_fixture
from lgtmaybe.core.diff import is_reviewable
from lgtmaybe.core.diffparse import changed_line_index, split_by_file
from lgtmaybe.core.models import (
    PRContext,
    Provider,
    ProviderResult,
    ReviewConfig,
    ReviewFinding,
    Severity,
)
from lgtmaybe.engine import LLMReviewEngine
from lgtmaybe.engine.astgrep import build_symbol_resolver
from lgtmaybe.engine.compress import split_patch_into_hunks
from lgtmaybe.engine.redact import redact
from lgtmaybe.engine.reflect import reflect_findings
from lgtmaybe.local import local_file_reader
from tests.fakes import FakeProvider

# The live false-positive fixtures: each plants a genuine catch plus forbidden
# traps drawn from real over-eager reviewer claims.
_FP_FIXTURES = [
    "lazy-imports",
    "split-hunks",
    "cloud-semantics",
    "test-harness",
    "unshown-code-fp",
    "counter-advice",
    "mid-file-grounding",
    "js-sort-mapped",
    "js-large-array-spread",
    "architecture",
]

_VIBE_FILES = {
    "src/api/handlers.py",
    "src/db/queries.py",
    "src/utils/shell.py",
    "src/auth/session.py",
    "config/settings.py",
    "src/api/pagination.py",
}


def _fixture(name: str):
    for diff, manifest in run_mod._load_fixtures():
        if manifest.name == name:
            return diff, manifest
    raise AssertionError(f"fixture {name!r} not found")


def test_all_fixtures_load() -> None:
    """Every fixture dir parses into a (diff, manifest) pair with expected findings."""
    fixtures = run_mod._load_fixtures()
    assert fixtures, "no fixtures discovered"
    for diff, manifest in fixtures:
        assert diff.strip()
        assert manifest.expected or manifest.forbidden, f"{manifest.name} checks nothing"


def test_vibe_multifile_spans_all_reviewable_files() -> None:
    """The large fixture splits into all six files and none is filtered as generated."""
    diff, manifest = _fixture("vibe-multifile")

    paths = {path for path, _ in split_by_file(diff, [manifest.changed_file])}
    assert paths == _VIBE_FILES

    # All of them must survive the reviewable filter (no lockfiles/vendored noise).
    assert all(is_reviewable(p) for p in paths)


def test_vibe_multifile_has_high_signal_and_subtle_findings() -> None:
    """The manifest mixes easy security catches with subtler correctness bugs."""
    _diff, manifest = _fixture("vibe-multifile")
    labels = " ".join(e.label.lower() for e in manifest.expected)
    # A 0.6B CI model should be able to clear the 0.2 recall bar on these.
    assert "sql injection" in labels
    assert "shell=true" in labels
    assert "eval()" in labels
    # ...and the subtler bugs that prove depth.
    assert "off-by-one" in labels


@pytest.mark.parametrize("name", ["rlm-bigfile", "rlm-pipeline"])
def test_rlm_fixture_is_one_multi_hunk_file(name: str) -> None:
    """Each RLM benchmark fixture must be a single file with several hunks — that's
    the shape that exercises the recursive walk (an over-budget file split into
    per-hunk calls). Guards against an edit that flattens one to a single hunk and
    silently makes the benchmark a no-op."""
    from lgtmaybe.engine.compress import split_patch_into_hunks

    diff, manifest = _fixture(name)
    parts = split_by_file(diff, [manifest.changed_file])
    assert len(parts) == 1, f"{name} must be a single file"
    _path, patch = parts[0]
    assert len(split_patch_into_hunks(patch)) >= 3, f"{name} needs several hunks"


def test_cross_file_fp_fixture_has_expected_and_forbidden() -> None:
    """The cross-file fixture loads with a genuine in-diff catch plus forbidden traps —
    the diff alone (no sibling file_contents) so the guard is genuinely unseen, which is
    the real-world shape that produced the invalid findings."""
    diff, manifest = _fixture("cross-file-fp")
    assert diff.strip()
    assert manifest.expected, "needs a real in-diff finding so recall stays meaningful"
    assert manifest.forbidden, "needs forbidden (cross-file false-positive) traps"


def test_unshown_code_fp_traps_the_same_file_and_test_elsewhere_shapes() -> None:
    """``cross-file-fp``'s three traps are all CROSS-file. The five false positives
    that motivated this fixture were not: four asserted what a constant defined
    200 lines up in the SAME file contained, and one claimed a change was untested
    when the test lived in a file the diff never touched.

    Neither shape is expressible in cross-file-fp — its changed file is new, so
    nothing of it is unshown — so they get a fixture whose diff is a small edit to
    a long existing module. This asserts the shapes hold, because both traps are
    only traps while the evidence stays OUT of the diff: pull the constant into a
    hunk, or add a test to the diff, and the fixture quietly starts forbidding
    findings that would then be correct.
    """
    diff, manifest = _fixture("unshown-code-fp")
    assert manifest.corpus_root is not None, "both traps need their evidence on disk"

    module = manifest.corpus_root / "scheduler" / "dispatch.py"
    lines = module.read_text(encoding="utf-8").splitlines()

    # Trap A — the constant's VALUE is what the trap asserts, and it must sit far
    # enough from the edited function that no hunk (or context pad) can reach it.
    definition = next(
        i for i, line in enumerate(lines, 1) if line.startswith("SINGLE_STREAM_PROVIDERS")
    )
    reader = next(i for i, line in enumerate(lines, 1) if line.startswith("def worker_count"))
    assert reader - definition > 100, "the constant is close enough to be shown — not a trap"
    assert "frozenset()" in lines[definition - 1], "an empty set is what makes the claim false"
    assert "SINGLE_STREAM_PROVIDERS: frozenset[str] = frozenset()" not in diff, (
        "the diff must not show the constant's value"
    )

    # Trap B — the test exists, and lives outside the diff.
    tests = manifest.corpus_root / "tests" / "test_dispatch.py"
    assert "def test_worker_count" in tests.read_text(encoding="utf-8")
    assert "test_dispatch" not in diff, "a test in the diff makes the untested claim correct"


def test_cross_file_recall_fixture_hides_its_bug_in_an_unshown_file() -> None:
    """The mirror image of ``cross-file-fp``: there the unshown file REFUTES a claim
    made from the diff alone, here it CONVICTS. The diff's window check reads fine
    until you open ``ledger.py`` and find the window is in hours — which is what the
    one-round lens deferral (``mid_review_retrieval``) exists to reach.

    Structural only (no model): the corpus must be wired, the evidence must live
    OUTSIDE the diff, and both the catch and the trap must sit on real changed lines.
    """
    diff, manifest = _fixture("cross-file-recall")

    assert manifest.corpus_root is not None, "the unshown files must be on disk to fetch"
    corpus = {p.name for p in manifest.corpus_root.rglob("*.py")}
    assert {"ledger.py", "gateway.py"} <= corpus

    ledger = (manifest.corpus_root / "payments" / "ledger.py").read_text(encoding="utf-8")
    assert "hours" in ledger.lower(), "the corpus must carry the evidence for the catch"
    assert "hour" not in diff.lower(), "…and the diff must NOT — else retrieval buys nothing"

    assert manifest.expected and manifest.forbidden
    changed = _changed_lines(diff, manifest.changed_file)
    for entry in [*manifest.expected, *manifest.forbidden]:
        assert entry.keywords, f"{entry.label}: needs keywords to score against"
        assert entry.line in changed, f"{entry.label}: line {entry.line} is not a changed line"


def _changed_lines(diff: str, path: str, side: str = "RIGHT") -> set[int]:
    """The set of new-file (RIGHT) line numbers that the diff actually changes."""
    index = changed_line_index(diff)
    return {line for line, _text in index.get((path, side), [])}


@pytest.mark.parametrize("name", _FP_FIXTURES)
def test_fp_fixture_loads_with_expected_and_forbidden(name: str) -> None:
    """Each live FP fixture loads with a genuine catch AND forbidden traps, every
    entry has keywords, and every expected/forbidden line is a real changed line —
    mirrors the cross-file-fp coverage so a malformed fixture fails in the gate."""
    diff, manifest = _fixture(name)
    assert diff.strip()
    assert manifest.expected, f"{name}: needs a real in-diff catch so recall stays meaningful"
    assert manifest.forbidden, f"{name}: needs forbidden (false-positive) traps"
    assert all(e.keywords for e in manifest.expected), f"{name}: an expected entry has no keywords"
    assert all(f.keywords for f in manifest.forbidden), f"{name}: a forbidden entry has no keywords"

    changed = _changed_lines(diff, manifest.changed_file)
    assert changed, f"{name}: diff has no changed RIGHT lines"
    for entry in manifest.expected + manifest.forbidden:
        assert entry.line in changed, (
            f"{name}: line {entry.line} ({entry.label!r}) is not a changed line; "
            f"changed lines are {sorted(changed)}"
        )


def test_sort_fixture_does_not_reward_a_correct_comparator_with_a_false_diagnosis() -> None:
    # The original review proposed a comparator but blamed mutation of the caller.
    diff, manifest = _fixture("js-sort-mapped")
    assert {path for path, _ in split_by_file(diff, [])} == {
        "cart.cjs",
        "cart.test.cjs",
        "pricing.cjs",
    }
    finding = ReviewFinding(
        path="pricing.cjs",
        line=7,
        severity=Severity.high,
        title="Sort mutates the array in place",
        body="If the caller reuses the `items` array, its elements will be out of order.",
        suggestion="prices.sort((a, b) => a - b);",
    )
    score = score_fixture(manifest.name, [finding], manifest.expected, forbidden=manifest.forbidden)
    assert score.matched_count == 0
    assert score.forbidden_count == 1


def test_split_hunks_fixture_is_multi_hunk() -> None:
    """split-hunks must be a single file split into >=2 hunks that both touch the
    same def (signature in one hunk, body edit in another) — the exact shape that
    tempts a model into a bogus "duplicate definition" finding."""
    diff, manifest = _fixture("split-hunks")
    parts = split_by_file(diff, [manifest.changed_file])
    assert len(parts) == 1, "split-hunks must be a single file"
    _path, patch = parts[0]
    hunks = split_patch_into_hunks(patch)
    assert len(hunks) >= 2, "split-hunks needs at least two hunks"
    touching = [h for h in hunks if "process_batch" in h]
    assert len(touching) >= 2, "both hunks must touch the same def (process_batch)"


def test_cross_file_fp_ships_corpus_refuting_its_forbidden_traps() -> None:
    """The cross-file-fp fixture now carries an on-disk corpus of the *unshown*
    files its forbidden traps hinge on, so symbol resolution has something real to
    find. The defining symbols are present in that corpus."""
    _diff, manifest = _fixture("cross-file-fp")

    assert manifest.corpus_root is not None, "cross-file-fp must ship a repo/ corpus"
    ledger = manifest.corpus_root / "migrations" / "ledger.py"
    models = manifest.corpus_root / "migrations" / "models.py"
    assert ledger.is_file() and models.is_file()
    ledger_text = ledger.read_text()
    # The idempotency guard + tenant filter the "no guard"/"tenant_id None" traps deny.
    assert "def already_applied" in ledger_text
    assert "def mark_applied" in ledger_text
    assert "def pending" in ledger_text
    # The V2 shape the "field absent from V2" trap denies.
    assert "class SavedSubmittalSetV2" in models.read_text()


def test_loader_sets_corpus_root_only_for_fixtures_with_a_repo_dir() -> None:
    """The loader attaches corpus_root for fixtures that ship a repo/ dir and leaves
    it None for the rest — so wiring a resolver never touches a corpus-less fixture."""
    by_name = {m.name: m for _diff, m in run_mod._load_fixtures()}
    assert by_name["cross-file-fp"].corpus_root is not None
    # A plain single-file fixture has no corpus.
    assert by_name["badcode"].corpus_root is None


@pytest.mark.skipif(shutil.which("ast-grep") is None, reason="ast-grep binary not installed")
def test_real_ast_grep_resolves_cross_file_symbols_in_the_corpus() -> None:
    """Real ast-grep, rooted at the fixture corpus, maps each deferred symbol to the
    file that defines it — the resolution the auditor relies on."""
    _diff, manifest = _fixture("cross-file-fp")
    root = manifest.corpus_root
    resolve = build_symbol_resolver(lambda: root)
    assert resolve is not None
    assert resolve("already_applied") == ["migrations/ledger.py"]
    assert resolve("SavedSubmittalSetV2") == ["migrations/models.py"]


class _ScriptedProvider:
    """Returns a different canned text per successive call (records each call)."""

    def __init__(self, texts: list[str]) -> None:
        self._texts = texts
        self.calls: list[dict[str, object]] = []

    def complete(self, messages, model, **opts):  # type: ignore[no-untyped-def]
        idx = min(len(self.calls), len(self._texts) - 1)
        self.calls.append({"messages": messages})
        return ProviderResult(text=self._texts[idx], input_tokens=5, output_tokens=5)


@pytest.mark.skipif(shutil.which("ast-grep") is None, reason="ast-grep binary not installed")
def test_end_to_end_symbol_deferral_drops_forbidden_finding_with_real_ast_grep() -> None:
    """The whole chain, no fakes in the resolution path: a finding is deferred on a
    SYMBOL; real ast-grep finds its file in the corpus; the real read-only reader
    loads it; the definition reaches the recheck prompt; the cross-file false
    positive is dropped. This is the proof the feature works integrated, not just
    unit by unit."""
    _diff, manifest = _fixture("cross-file-fp")
    root = manifest.corpus_root
    assert root is not None

    finding = ReviewFinding(
        path="migrations/0003_backfill.py",
        line=12,
        severity="medium",
        title="backfill has no idempotency guard",
        body="Re-running backfill could copy rows twice.",
    )
    # Auditor: 1st call defers on the symbol `pending`; 2nd call (with the file in
    # context) drops the finding — the ledger shows pending() is idempotent.
    provider = _ScriptedProvider(
        [
            json.dumps(
                {"verdicts": [{"index": 0, "keep": False, "broad": False, "needs": ["pending"]}]}
            ),
            json.dumps({"verdicts": [{"index": 0, "keep": False, "broad": False, "needs": []}]}),
        ]
    )
    cfg = ReviewConfig(provider=Provider.ollama, model="llama3")
    ctx = PRContext(
        diff="--- a/migrations/0003_backfill.py\n+++ b/migrations/0003_backfill.py\n",
        changed_files=["migrations/0003_backfill.py"],
        base_sha="0",
        head_sha="1",
        repo="eval/eval",
        pr_number=0,
    )

    survivors = reflect_findings(
        [finding],
        ctx,
        cfg,
        provider,
        fetch_file=local_file_reader(root),
        resolve_symbol=build_symbol_resolver(lambda: root),
    )

    # The real ledger.py reached the recheck prompt via real ast-grep + real reader.
    recheck_prompt = " ".join(
        m["content"] for m in provider.calls[1]["messages"] if isinstance(m, dict)
    )
    assert "def pending" in recheck_prompt
    assert survivors == []  # cross-file false positive correctly dropped


def test_fixtures_cover_performance_and_complexity_lenses() -> None:
    """Both fixtures plant a performance and a complexity issue so the e2e exercises
    the code-health lens, not just security + correctness. (The intent lens needs a
    stated intent the fixtures don't carry, so the engine skips it there.) Guards
    against a future edit silently dropping these lower-severity lenses from the
    live recall check."""
    for name in ("badcode", "vibe-multifile"):
        _diff, manifest = _fixture(name)
        keywords = " ".join(k.lower() for e in manifest.expected for k in e.keywords)
        assert "n+1" in keywords or "quadratic" in keywords, f"{name}: no performance finding"
        assert "complexity" in keywords and "cyclomatic" in keywords, (
            f"{name}: no complexity finding"
        )


def test_a_fixture_plants_test_and_documentation_gaps() -> None:
    """The artefacts lens is in the default preset, so the corpus must be able to
    score it. It was cut from the default once for "yielding no findings" — a claim
    measured against fixtures that planted no missing test and no stale doc, so it
    could only ever score zero. This fixture is what makes that claim falsifiable."""
    _diff, manifest = _fixture("artefact-gaps")
    keywords = " ".join(k.lower() for e in manifest.expected for k in e.keywords)
    assert "untested" in keywords or "coverage" in keywords, "no test-gap finding"
    assert "docstring" in keywords or "stale" in keywords, "no documentation finding"


def test_a_fixture_plants_a_happy_path_only_test() -> None:
    """The tests lens flags an added test that covers only the success case of a
    failure branch the diff adds. The fixture must actually plant that shape:
    the source adds a raise, the added test file exercises the function but never
    the raise, and the expected line is a changed line in both files, so the
    finding scores whether it anchors on the untested branch or on the test."""
    diff, manifest = _fixture("happy-path-tests")
    files = dict(split_by_file(diff, [manifest.changed_file]))
    source, test = files["inventory/reserve.py"], files["tests/test_reserve.py"]

    assert "raise OutOfStock" in source
    assert "def test_" in test and "reserve(" in test
    assert "OutOfStock" not in test and "pytest.raises" not in test

    (exp,) = manifest.expected
    keywords = " ".join(k.lower() for k in exp.keywords)
    assert "happy path" in keywords and "coverage" in keywords
    for path in files:
        near = {exp.line - 1, exp.line, exp.line + 1}
        assert near & _changed_lines(diff, path), f"{path}: expected line not near a change"


def test_spec_delivery_fixture_can_score_the_spec_lens() -> None:
    """The spec lens only runs when a committed spec is detected AND matched, so
    this fixture must ship one in its corpus — otherwise the lens is skipped and
    the fixture silently measures nothing.

    It plants both halves the lens reports: a task the diff ticks off without
    delivering, and behaviour (`force`) that no requirement covers."""
    _diff, manifest = _fixture("spec-delivery")

    assert manifest.corpus_root is not None
    spec_dir = manifest.corpus_root / ".kiro" / "specs" / "link-expiry"
    assert (spec_dir / "requirements.md").is_file()
    assert (spec_dir / "tasks.md").is_file()

    keywords = " ".join(k.lower() for e in manifest.expected for k in e.keywords)
    assert "expiry" in keywords or "expired" in keywords, "no undelivered-task finding"
    assert "requirement" in keywords or "specification" in keywords, "no spec-gap finding"
    assert manifest.forbidden, "no cross-file traps to measure precision against"


def test_spec_delivery_diff_ticks_tasks_its_code_does_not_deliver() -> None:
    """The claim extractor reads the DIFF, so the checkbox flip has to be in it —
    a fixture whose tasks.md arrives already ticked would plant no claim at all."""
    from lgtmaybe.engine.specs import ticked_tasks

    diff, _manifest = _fixture("spec-delivery")
    claims = ticked_tasks(diff)

    assert any(c.startswith("1.3") for c in claims), "task 1.3 is not claimed as done"
    assert any(c.startswith("1.4") for c in claims), "task 1.4 is not claimed as done"
    # ...and neither is actually delivered: redeem_link checks redeemed_at only.
    assert "expires_at" not in diff.split("def redeem_link")[1]
    assert "audit" not in diff.split("def redeem_link")[1].lower()


def test_spec_delivery_fixture_actually_drives_the_spec_lens_end_to_end() -> None:
    """The structural checks above cannot see a broken chain: rename the fixture's
    spec directory, change a detection rule, or mis-wire the harness's workspace
    root, and they all still pass while the fixture silently scores a lens that
    never ran. This runs the real engine over the real fixture — only the provider
    is fake — and asserts the spec block reaches exactly one call, carrying both
    the requirements and the tasks the diff ticks off."""
    diff, manifest = _fixture("spec-delivery")
    provider = FakeProvider(findings=[])

    LLMReviewEngine(provider, workspace_root=manifest.corpus_root or manifest.fixture_root).review(
        run_mod._eval_ctx(diff, manifest),
        ReviewConfig(provider=Provider.ollama, model="llama3", reflect=False),
    )

    carrying = [
        call
        for call in provider.calls
        if "===SPEC_START===" in "\n".join(str(m.get("content", "")) for m in call["messages"])
    ]
    assert len(carrying) == 1, "the spec block must reach exactly one call"

    prompt = "\n".join(str(m.get("content", "")) for m in carrying[0]["messages"])
    assert "link-expiry" in prompt
    assert "SHALL set an expiry" in prompt, "requirements.md did not reach the lens"
    assert "1.3 Reject redemption" in prompt, "the ticked-task claims did not reach the lens"


def test_spec_assertions_fixture_shows_the_criterion_and_both_checks_to_the_default_lens() -> None:
    diff, manifest = _fixture("spec-assertions")
    provider = FakeProvider(findings=[])
    LLMReviewEngine(provider, workspace_root=manifest.corpus_root).review(
        _eval_ctx(diff, manifest),
        ReviewConfig(provider=Provider.ollama, model="llama3"),
    )
    prompts = ["\n".join(str(m["content"]) for m in call["messages"]) for call in provider.calls]
    [spec] = [prompt for prompt in prompts if "===SPEC_START===" in prompt]
    assert "exactly 30 days" in spec
    assert "timedelta(weeks=4)" in spec
    assert "assert renew(member).expiry > member.expiry" in spec
    assert 'assert renew(member).plan == "pro"' in spec


def test_spec_delivery_corpus_refutes_its_forbidden_traps() -> None:
    """Each forbidden trap must be refutable from the corpus — otherwise it is not
    a false positive, it is a finding the fixture is wrong to forbid."""
    _diff, manifest = _fixture("spec-delivery")
    assert manifest.corpus_root is not None

    models = (manifest.corpus_root / "src" / "links" / "models.py").read_text(encoding="utf-8")
    repo = (manifest.corpus_root / "src" / "links" / "repo.py").read_text(encoding="utf-8")

    assert "expires_at" in models, "the column trap needs the field to already exist"
    assert "redeemed_at IS NULL" in repo, "the idempotency trap needs a conditional update"


# ---------------------------------------------------------------------------
# redaction runs on the fixtures too
# ---------------------------------------------------------------------------


def _redacted_lines(diff: str) -> dict[int, str]:
    """RIGHT line number → text, for every changed line redaction blanked a value on.

    Keyed by line only, no path — mirroring ``scorer._matches``, which compares
    ``finding.line`` alone because an ``ExpectedFinding`` names no file. On a
    multi-file fixture two files can therefore share a line number, and this
    inherits that ambiguity rather than inventing a stricter rule the scorer
    does not apply.
    """
    index = changed_line_index(redact(diff))
    return {
        line: text
        for (_path, side), entries in index.items()
        if side == "RIGHT"
        for line, text in entries
        if "[REDACTED]" in text
    }


# A NAME, an assignment, then the marker — `API_TOKEN = "[REDACTED]"`,
# `const apiToken = "[REDACTED]"`, `"api_token": "[REDACTED]"`,
# `const API_TOKEN: &str = "[REDACTED]"`. What survives redaction is exactly
# what the finding is left to key on.
_NAMED_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*[\"']?\s*[:=][^\[]*\[REDACTED\]")


def test_no_expectation_is_graded_on_a_value_the_model_never_saw() -> None:
    """Redaction is the FIRST pipeline stage, so it runs on the fixtures too.

    A fixture that plants ``API_TOKEN = "ghp_…"`` shows the model
    ``API_TOKEN = "[REDACTED]"``: the constant name and the inline assignment
    survive, the secret does not. "A credential is held in a source constant"
    is still a fair catch there; "a live token is committed", graded `high`,
    is not — the input cannot support it, and a model right to decline would
    lose recall for being right.

    So: an expectation sitting on a redacted line may not demand a severity
    only a live secret could justify. Mechanical rather than per-fixture,
    because the bar moves whenever ``engine/redact.py`` does — five fixtures
    drifted this way unnoticed before anyone looked.
    """
    for diff, manifest in run_mod._load_fixtures():
        redacted = _redacted_lines(diff)
        for exp in manifest.expected:
            if exp.line not in redacted or exp.severity_at_least is None:
                continue
            assert exp.severity_at_least <= Severity.medium, (
                f"{manifest.name}: {exp.label!r} demands {exp.severity_at_least} on line "
                f"{exp.line}, which the model sees as [REDACTED]"
            )


def test_the_secret_fixtures_still_show_the_credential_assignment() -> None:
    """The other half of the same invariant: redaction must leave enough for the
    finding to be *possible*. It replaces only the value, so the name and the
    assignment survive — if that ever changes, these expectations become
    unreachable rather than merely harder, and the test above cannot see it.

    Derived from the fixtures, never a hand-kept list: a named list would have to
    be updated by whoever adds the next secret fixture, and the one that shipped
    with this check already omitted two of the seven it claimed to cover.
    """
    covered: list[str] = []
    for diff, manifest in run_mod._load_fixtures():
        redacted = _redacted_lines(diff)
        for exp in manifest.expected:
            if exp.line not in redacted:
                continue
            covered.append(f"{manifest.name}:{exp.line}")
            assert _NAMED_ASSIGNMENT.search(redacted[exp.line]), (
                f"{manifest.name}: line {exp.line} is {redacted[exp.line]!r} — redaction took "
                f"the name or the assignment with the value, so {exp.label!r} is now unreachable"
            )

    # A guard that silently checked nothing would pass forever. Every fixture
    # planting a credential is expected to reach here.
    assert len(covered) >= 8, f"only {covered} reached the check — has the redactor stopped firing?"


# ---------------------------------------------------------------------------
# non-Python fixtures
#
# The corpus was fourteen Python cases while the reviewer claims to work on any
# diff — and the prompt's worked examples are all Python filenames, so a
# language bias would have been invisible. One fixture per language ast-grep
# already registers beyond Python gives that claim something to fail against.
# ---------------------------------------------------------------------------

_LANGUAGE_FIXTURES = {
    "rust-safety": ".rs",
    "go-concurrency": ".go",
    "typescript-web": ".ts",
}


@pytest.mark.parametrize(("name", "suffix"), sorted(_LANGUAGE_FIXTURES.items()))
def test_language_fixture_is_well_formed(name: str, suffix: str) -> None:
    """Same structural bar as the FP fixtures: it loads, every entry has keywords
    to score against, and every expected line is a real changed RIGHT line —
    ``changed_line_index`` is language-agnostic, so a Rust diff parses unchanged
    and a wrong line number is a fixture bug, not a language one."""
    diff, manifest = _fixture(name)

    assert manifest.changed_file.endswith(suffix)
    assert is_reviewable(manifest.changed_file), f"{name}: skipped as generated/binary"
    assert manifest.expected, f"{name}: needs expected findings or it scores nothing"

    changed = _changed_lines(diff, manifest.changed_file)
    assert changed, f"{name}: diff has no changed RIGHT lines"
    for entry in manifest.expected:
        assert entry.keywords, f"{name}: {entry.label!r} has no keywords"
        assert entry.line in changed, (
            f"{name}: line {entry.line} ({entry.label!r}) is not a changed line; "
            f"changed lines are {sorted(changed)}"
        )


def test_language_fixtures_plant_bugs_only_that_language_can_have() -> None:
    """A fixture that just transliterated `badcode.py` would measure nothing about
    the language. Each one turns on a rule specific to it: Rust's unsigned
    subtraction, Go's unsynchronised map write, JS's millisecond epoch against a
    seconds-based JWT claim."""
    by_name = {m.name: m for _d, m in run_mod._load_fixtures()}

    rust = " ".join(k.lower() for e in by_name["rust-safety"].expected for k in e.keywords)
    assert "underflow" in rust, "rust: no unsigned-subtraction finding"
    assert "panic" in rust, "rust: nothing about unwrap/panic"

    go = " ".join(k.lower() for e in by_name["go-concurrency"].expected for k in e.keywords)
    assert "race" in go, "go: no data-race finding"

    ts = " ".join(k.lower() for e in by_name["typescript-web"].expected for k in e.keywords)
    assert "xss" in ts, "typescript: no DOM-injection finding"
    assert "milliseconds" in ts or "seconds" in ts, "typescript: no epoch-unit finding"


@pytest.mark.skipif(shutil.which("ast-grep") is None, reason="ast-grep binary not installed")
@pytest.mark.parametrize(
    ("name", "symbol", "path"),
    [
        # Rust `impl_item` exposes no tree-sitter `name` field, so an `impl` block
        # cannot bind by name — anchor on `function_item` instead.
        ("rust-safety", "charge", "src/billing.rs"),
        ("go-concurrency", "FetchAll", "report/report.go"),
        ("typescript-web", "renderComment", "src/orders.ts"),
    ],
)
def test_symbol_resolution_reaches_each_language(name: str, symbol: str, path: str) -> None:
    """Real ast-grep, over the fixture's own corpus. Resolution is what a
    cross-file deferral rides on, and it is registered per language — so
    "lgtmaybe works on Go" is only true if this holds for Go."""
    _diff, manifest = _fixture(name)
    root = manifest.corpus_root
    assert root is not None, f"{name}: needs a repo/ corpus to resolve against"

    resolve = build_symbol_resolver(lambda: root)
    assert resolve is not None
    assert resolve(symbol) == [path]


# ---------------------------------------------------------------------------
# static-hints fixture (F1 A/B) + head/ loading
# ---------------------------------------------------------------------------


def test_static_hints_head_matches_the_diff() -> None:
    """The head/ text must be exactly what the diff adds — a drifted copy would
    lint different code than the model reviews."""
    diff, manifest = _fixture("static-hints")

    assert manifest.head_root is not None
    head = (manifest.head_root / "report.py").read_text()
    added = [
        line[1:] for line in diff.splitlines() if line.startswith("+") and line != "+++ b/report.py"
    ]
    assert added == head.splitlines()


def test_static_hints_plants_tool_detectable_bugs() -> None:
    """Each planted bug is a pattern bandit fires on deterministically, so an
    A/B run (--static-analysis on/off) measures the fusion's recall delta."""
    _diff, manifest = _fixture("static-hints")
    head = (manifest.head_root / "report.py").read_text()  # type: ignore[union-attr]

    for marker in ("yaml.load", "verify=False", "shell=True", "hashlib.md5"):
        assert marker in head, marker
    # Every expected finding sits on a real added line of the diff.
    lines = head.splitlines()
    for exp in manifest.expected:
        assert 1 <= exp.line <= len(lines)


def test_head_root_set_only_for_fixtures_with_a_head_dir() -> None:
    fixtures = run_mod._load_fixtures()
    by_name = {m.name: m for _d, m in fixtures}
    assert by_name["static-hints"].head_root is not None
    assert by_name["badcode"].head_root is None


def test_eval_ctx_loads_head_files_as_file_contents() -> None:
    from evals.scorer import _eval_ctx

    diff, manifest = _fixture("static-hints")
    ctx = _eval_ctx(diff, manifest)

    assert "report.py" in ctx.file_contents
    assert "yaml.load" in ctx.file_contents["report.py"]


def test_eval_ctx_keys_nested_head_files_by_their_posix_diff_path() -> None:
    """Keys match the diff's `/` paths on every OS, or Windows looks up
    `billing/fees.py` against `billing\\fees.py` and finds no head text."""
    from evals.scorer import _eval_ctx

    diff, manifest = _fixture("related-tests")
    ctx = _eval_ctx(diff, manifest)

    assert set(ctx.file_contents) == {"billing/fees.py"}


def test_eval_ctx_without_head_dir_has_no_file_contents() -> None:
    from evals.scorer import _eval_ctx

    diff, manifest = _fixture("badcode")
    assert _eval_ctx(diff, manifest).file_contents == {}


def test_counter_advice_plants_a_lean_catch_beside_never_cut_traps() -> None:
    """Ponytail's first planted finding, set beside the two counter-advice traps a
    lean lens is tempted by: trust-boundary validation that looks redundant, and an
    adapter that looks like a pass-through but implements a port. A model that
    recommends either cut fails the clean bar."""
    _diff, manifest = _fixture("counter-advice")
    assert any("fromkeys" in e.keywords for e in manifest.expected)
    labels = " ".join(f.label for f in manifest.forbidden).lower()
    assert "trust boundary" in labels
    assert "implements the blobstore port" in labels


def test_architecture_fixture_plants_design_catches_beside_restraint_traps() -> None:
    """The architecture lens's recall pair (a domain module importing an adapter,
    an override breaking its shown base contract) sits beside three restraint
    traps: a seam for a single-caller private helper, a contract claim against a
    base class only the unshown corpus holds, and a responsibility-placement nit
    on code that is correct."""
    diff, manifest = _fixture("architecture")
    assert diff.startswith("diff --git a/billing/invoice.py")
    expected = " ".join(e.label for e in manifest.expected).lower()
    assert "adapter" in expected and "never raises" in expected
    forbidden = " ".join(f.label for f in manifest.forbidden).lower()
    assert "one caller" in forbidden and "unshown" in forbidden
    assert "responsibility" in forbidden
    assert len(manifest.forbidden) == 3
    corpus = Path(__file__).parents[2] / "evals/fixtures/architecture/repo/billing"
    assert (corpus / "rates.py").is_file() and (corpus / "adapters/stripe.py").is_file()


def test_clean_change_fixture_plants_only_matter_of_taste_traps() -> None:
    """Nothing here is wrong, so every finding is noise: this is the fixture that
    measures whether a lens can stay silent. The tests ride in the diff so a
    missing-test finding cannot be an honest answer either."""
    diff, manifest = _fixture("clean-change")
    assert manifest.expected == []
    assert len(manifest.forbidden) == 3
    assert "tests/billing/test_plans.py" in diff


# ---------------------------------------------------------------------------
# related-tests fixture (`--related-tests`)
# ---------------------------------------------------------------------------


def test_related_tests_fixture_keeps_its_test_outside_the_diff() -> None:
    """A behaviour change whose referencing test still passes but no longer pins
    it. The test lives in the corpus, never the diff: in the diff it is visible
    anyway and discovery buys nothing. Structural only (no model)."""
    diff, manifest = _fixture("related-tests")

    assert manifest.corpus_root is not None and manifest.head_root is not None
    test = (manifest.corpus_root / "tests" / "test_fees.py").read_text(encoding="utf-8")
    assert "late_fee(" in test, "the corpus test must reference the changed function"
    assert "test_fees" not in diff
    head = (manifest.head_root / "billing" / "fees.py").read_text(encoding="utf-8")
    added = [line[1:] for line in diff.splitlines() if line.startswith("+") and "+++" not in line]
    assert all(line in head.splitlines() for line in added), "head/ must match the diff"

    assert manifest.expected and manifest.forbidden
    changed = _changed_lines(diff, manifest.changed_file)
    for entry in [*manifest.expected, *manifest.forbidden]:
        assert entry.keywords, f"{entry.label}: needs keywords to score against"
        assert entry.line in changed, f"{entry.label}: line {entry.line} is not a changed line"


@pytest.mark.skipif(shutil.which("ast-grep") is None, reason="ast-grep binary not installed")
def test_related_tests_fixture_puts_its_test_in_front_of_the_tests_lens() -> None:
    """Real ast-grep over the fixture: the changed function is named from head/,
    found in the corpus's test, and the test's text rides the tests lens."""
    from lgtmaybe.engine import build_reference_corpus

    diff, manifest = _fixture("related-tests")
    root = manifest.corpus_root
    assert root is not None
    provider = FakeProvider(findings=[])
    cfg = ReviewConfig(
        provider=Provider.ollama,
        model="m",
        reflect=False,
        related_tests=True,
        static_analysis={"enabled": False},
    )

    LLMReviewEngine(provider, related_tests=build_reference_corpus(lambda: root)).review(
        run_mod._eval_ctx(diff, manifest), cfg
    )

    carrying = [
        call
        for call in provider.calls
        if "===TESTS_START===" in str(call["messages"][-1]["content"])
    ]
    assert len(carrying) == 1, "only the call judging tests carries the block"
    block = str(carrying[0]["messages"][-1]["content"])
    assert "`late_fee` (billing/fees.py) is referenced by 1 test file" in block
    assert "def test_a_late_invoice_is_charged" in block


# ---------------------------------------------------------------------------
# mid-file-grounding fixture (reflection grounding on the code around a finding)
# ---------------------------------------------------------------------------

# The input budget the fixture is meant to run at (DEVELOPMENT.md): small enough
# that the fast preset's grounding cap (a quarter of it) cannot hold the module.
_MID_FILE_BUDGET = 8_000


def _mid_file_head() -> tuple[str, object, str]:
    diff, manifest = _fixture("mid-file-grounding")
    assert manifest.head_root is not None and manifest.corpus_root is not None
    head = (manifest.head_root / "billing" / "ledger.py").read_text(encoding="utf-8")
    return diff, manifest, head


def test_mid_file_grounding_hides_its_evidence_mid_file_and_out_of_the_diff() -> None:
    """The catch is only provable from code in the same function, outside the
    diff's three context lines: `amount` became integer cents fourteen lines up.
    The trap is refuted by `_clean_note`, far down the same file. Structural
    only (no model): both must stay out of the diff, or the fixture tests nothing.
    """
    diff, manifest, head = _mid_file_head()
    lines = head.splitlines()
    corpus = (manifest.corpus_root / "billing" / "ledger.py").read_text(encoding="utf-8")
    assert corpus == head, "the deferral corpus must serve the same head text"

    added = [line[1:] for line in diff.splitlines() if line.startswith("+") and "+++" not in line]
    assert all(line in lines for line in added), "head/ must match the diff"

    conversion = next(i for i, line in enumerate(lines, 1) if "= to_minor_units(amount)" in line)
    cleaner = next(i for i, line in enumerate(lines, 1) if line.startswith("def _clean_note"))
    catch = manifest.expected[0].line
    assert "GOODWILL_LIMIT" in lines[catch - 1]
    assert 3 < catch - conversion <= 20, "evidence must sit outside the hunk, inside the function"
    assert "to_minor_units" not in diff and "_clean_note" not in diff
    assert cleaner - manifest.forbidden[0].line > 100
    # Mid-file: far from both ends, so neither half of a head+tail cut keeps it.
    assert 200 < conversion < len(lines) - 200


def _reflect_prompt(provider: FakeProvider) -> str:
    """The user content of the one reflection call *provider* recorded."""
    audits = [
        call
        for call in provider.calls
        if str(call["messages"][0]["content"]).startswith("You are a senior code reviewer auditing")
    ]
    assert len(audits) == 1, "expected exactly one reflection call"
    return "\n".join(str(m["content"]) for m in audits[0]["messages"][1:])


def test_mid_file_grounding_only_grounding_can_show_the_evidence() -> None:
    """The A/B the fixture exists for, through the full engine pipeline.

    Context expansion would put the cents conversion into the auditor's diff and
    hide any difference in grounding, so it is off (``context_lines: 0``). At
    the fixture's budget the whole module cannot fit the auditor's grounding:
    the old head+tail cut dropped the function, the excerpt shows it.
    """
    from lgtmaybe.engine.compress import count_tokens

    diff, manifest, head = _mid_file_head()
    assert count_tokens(redact(head)) > _MID_FILE_BUDGET // 4
    line = manifest.expected[0].line
    finding = ReviewFinding(
        path=manifest.changed_file,
        line=line,
        severity=Severity.medium,
        title="goodwill cap compares cents to dollars",
        body="amount is in cents here, GOODWILL_LIMIT is in dollars",
        failure_scenario="a 51 cent goodwill refund is rejected as too large",
        anchor=head.splitlines()[line - 1],
    )
    provider = FakeProvider(findings=[finding])
    cfg = ReviewConfig(
        provider=Provider.ollama,
        model="m",
        max_input_tokens=_MID_FILE_BUDGET,
        context_lines=0,
        categories=["correctness"],
        static_analysis={"enabled": False},
    )

    LLMReviewEngine(provider).review(run_mod._eval_ctx(diff, manifest), cfg)

    prompt = _reflect_prompt(provider)
    diff_part = next(
        str(m["content"])
        for m in provider.calls[-1]["messages"]
        if str(m["content"]).startswith("Diff:")
    )
    assert "to_minor_units" not in diff_part, "context expansion must not leak the evidence"
    # Format-free first: the evidence reaches the auditor at all (main's
    # head+tail cut fails here), then under its real line number.
    assert "amount = to_minor_units(amount)" in prompt
    conversion = next(
        i for i, text in enumerate(head.splitlines(), 1) if "= to_minor_units(amount)" in text
    )
    assert f"{conversion} |     amount = to_minor_units(amount)" in prompt


class _Scripted:
    """A provider replaying canned texts in order, recording each call."""

    def __init__(self, texts: list[str]) -> None:
        self._texts = texts
        self.calls: list[dict[str, object]] = []

    def complete(self, messages, model, **opts):  # type: ignore[no-untyped-def]
        text = self._texts[min(len(self.calls), len(self._texts) - 1)]
        self.calls.append({"messages": messages, "model": model, "opts": opts})
        return ProviderResult(text=text, input_tokens=1, output_tokens=1)


@pytest.mark.skipif(shutil.which("ast-grep") is None, reason="ast-grep binary not installed")
@pytest.mark.parametrize("need", ["_clean_note", "_record", "billing/ledger.py"])
def test_mid_file_grounding_deferrals_get_what_fits_and_the_finding_survives(need: str) -> None:
    """The reviewer's repro: at a 2,000-token fetch budget the 4,400-token file
    never fits, so asking for a helper in it, or for the file, returned nothing
    and the deferred finding was dropped. Each now returns what fits."""
    from lgtmaybe.engine.compress import count_tokens

    diff, manifest, head = _mid_file_head()
    root = manifest.corpus_root
    assert root is not None
    budget = 8_000  # a quarter of it, 2,000 tokens, is the fetch budget
    assert count_tokens(redact(head)) > budget // 4
    finding = ReviewFinding(
        path=manifest.changed_file,
        line=manifest.forbidden[0].line,
        severity=Severity.medium,
        title="reason is written to the ledger unsanitised",
        body="the note may carry control characters",
    )
    provider = _Scripted(
        [
            json.dumps({"verdicts": [{"index": 0, "keep": False, "needs": [need]}]}),
            json.dumps({"verdicts": [{"index": 0, "keep": True}]}),
        ]
    )
    cfg = ReviewConfig(provider=Provider.ollama, model="m", max_input_tokens=budget)

    survivors = reflect_findings(
        [finding],
        run_mod._eval_ctx(diff, manifest),
        cfg,
        provider,
        fetch_file=local_file_reader(root),
        resolve_symbol=build_symbol_resolver(lambda: root),
    )

    assert len(provider.calls) == 2, "the deferral must reach a recheck"
    recheck = "\n".join(str(m["content"]) for m in provider.calls[1]["messages"])  # type: ignore[index]
    assert count_tokens(recheck) <= budget
    if not need.endswith(".py"):
        assert f"def {need}(" in recheck
    assert f"{finding.line} |" in recheck
    assert len(survivors) == 1


# ---------------------------------------------------------------------------
# incomplete-feature and complete-feature fixtures (the feature-completeness lens)
# ---------------------------------------------------------------------------

_FEATURE_FIXTURES = ["incomplete-feature", "complete-feature"]


@pytest.mark.parametrize("name", _FEATURE_FIXTURES)
def test_feature_fixtures_anchor_every_entry_on_a_corpus_site(name: str) -> None:
    """Each entry names the unchanged sibling site it is about and a line of it:
    the lens reports on that file, never the changed one. head/ matches the diff,
    and the sites live only in the corpus."""
    diff, manifest = _fixture(name)

    assert manifest.corpus_root is not None and manifest.head_root is not None
    head = (manifest.head_root / manifest.changed_file).read_text(encoding="utf-8")
    added = [line[1:] for line in diff.splitlines() if line.startswith("+") and "+++" not in line]
    assert all(line in head.splitlines() for line in added), "head/ must match the diff"
    assert manifest.forbidden
    for entry in [*manifest.expected, *manifest.forbidden]:
        assert entry.path is not None and entry.path != manifest.changed_file, entry.label
        assert entry.path not in diff, f"{entry.label}: a site is never in the diff"
        site = (manifest.corpus_root / entry.path).read_text(encoding="utf-8")
        assert 1 <= entry.line <= len(site.splitlines()), entry.label
        assert entry.keywords, entry.label


def test_incomplete_feature_plants_one_gap_and_a_deliberate_subset() -> None:
    _diff, manifest = _fixture("incomplete-feature")

    assert [e.path for e in manifest.expected] == ["app/factory.py"]
    assert [e.path for e in manifest.forbidden] == ["app/keys.py"]


def test_complete_feature_expects_silence() -> None:
    """The member is already mapped, the subset is deliberate, and the new
    dataclass field has a default: every site the lens is shown is a trap."""
    _diff, manifest = _fixture("complete-feature")

    assert manifest.expected == []
    assert {e.path for e in manifest.forbidden} == {"app/keys.py", "app/cli.py", "app/factory.py"}


@pytest.mark.skipif(shutil.which("ast-grep") is None, reason="ast-grep binary not installed")
@pytest.mark.parametrize(
    ("name", "sites", "not_sites"),
    [
        ("incomplete-feature", {"app/factory.py", "app/keys.py"}, {"app/cli.py"}),
        ("complete-feature", {"app/keys.py", "app/cli.py"}, {"app/factory.py"}),
    ],
)
def test_feature_fixtures_put_their_sites_in_front_of_the_lens(
    name: str, sites: set[str], not_sites: set[str]
) -> None:
    """Real ast-grep over the fixture: discovery finds exactly the planted sites,
    the one call carrying them is the feature-completeness lens, and the harness
    wires the corpus by default."""
    from lgtmaybe.engine import build_site_corpus

    diff, manifest = _fixture(name)
    root = manifest.corpus_root
    assert root is not None
    provider = FakeProvider(findings=[])
    cfg = ReviewConfig(
        provider=Provider.ollama, model="m", reflect=False, static_analysis={"enabled": False}
    )

    LLMReviewEngine(provider, sibling_sites=build_site_corpus(lambda: root)).review(
        run_mod._eval_ctx(diff, manifest), cfg
    )

    carrying = [
        call
        for call in provider.calls
        if "===SITES_START===" in str(call["messages"][-1]["content"])
    ]
    assert len(carrying) == 1, "only the feature-completeness call carries the block"
    block = str(carrying[0]["messages"][-1]["content"])
    assert "## Feature completeness" in block
    for site in sites:
        assert f"--- {site} (" in block, site
    for site in not_sites:
        assert f"--- {site} (" not in block, site


@pytest.mark.parametrize(
    ("name", "clean"),
    [
        ("js-import-present", True),
        ("js-import-wrong-export", False),
        ("js-doc-simple", True),
        ("js-doc-stale", False),
    ],
)
def test_js_export_evidence_fixtures(name: str, clean: bool) -> None:
    diff, manifest = _fixture(name)
    assert (not manifest.expected) == clean
    assert manifest.forbidden or not clean
    for entry in manifest.expected + manifest.forbidden:
        assert entry.line in _changed_lines(diff, entry.path or manifest.changed_file)
    head = _eval_ctx(diff, manifest).file_contents
    for (path, side), lines in changed_line_index(diff).items():
        if side == "RIGHT":
            content = head[path].splitlines()
            for line, text in lines:
                assert content[line - 1] == text


def _recorded_finding(name: str) -> ReviewFinding:
    _, manifest = _fixture(name)
    assert manifest.fixture_root is not None
    raw = manifest.fixture_root / "raw_finding.json"
    return ReviewFinding.model_validate_json(raw.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    "name",
    ["shell-quoted-path", "shell-unquoted-path", "shell-mixed-path", "python-noop-suggestion"],
)
@pytest.mark.parametrize("with_head", [True, False])
def test_replay_suggestion_evidence(name: str, with_head: bool) -> None:
    diff, manifest = _fixture(name)
    ctx = _eval_ctx(diff, manifest)
    finding = _recorded_finding(name)
    original = ctx.file_contents[finding.path].splitlines()[finding.line - 1]
    assert original == finding.anchor
    if not with_head:
        ctx = ctx.model_copy(update={"file_contents": {}})
    cfg = ReviewConfig(
        provider=Provider.ollama, model="m", categories=["correctness"], reflect=False
    )
    findings, _ = LLMReviewEngine(FakeProvider(findings=[finding])).review(ctx, cfg)
    score = score_fixture(name, findings, manifest.expected, forbidden=manifest.forbidden)
    assert score.matched_count == len(manifest.expected)
    assert score.forbidden_count == 0
    if manifest.expected:
        (kept,) = findings
        assert kept.suggestion == (None if finding.suggestion == original else finding.suggestion)
    else:
        assert not findings


def test_contradicted_quote_cannot_displace_a_real_finding_on_the_same_line() -> None:
    diff, manifest = _fixture("shell-quoted-path")
    false_alarm = _recorded_finding(manifest.name)
    real = false_alarm.model_copy(
        update={
            "title": "Reject option-like directory names",
            "body": "A leading dash is still an option even when quoted.",
            "failure_scenario": "A target of -P changes the directory to HOME.",
            "suggestion": '    cd -- "$target" || return 1',
            "severity": Severity.low,
        }
    )
    cfg = ReviewConfig(
        provider=Provider.ollama, model="m", categories=["correctness"], reflect=False
    )
    findings, _ = LLMReviewEngine(FakeProvider(findings=[false_alarm, real])).review(
        _eval_ctx(diff, manifest), cfg
    )
    assert [f.suggestion for f in findings] == [real.suggestion]


def test_quoted_path_is_evidence_even_without_a_suggested_replacement() -> None:
    diff, manifest = _fixture("shell-quoted-path")
    finding = _recorded_finding(manifest.name).model_copy(
        update={"body": "The path is subject to word splitting.", "suggestion": None}
    )
    cfg = ReviewConfig(
        provider=Provider.ollama, model="m", categories=["correctness"], reflect=False
    )
    findings, _ = LLMReviewEngine(FakeProvider(findings=[finding])).review(
        _eval_ctx(diff, manifest), cfg
    )
    assert not findings


# Tests the diff weakens, skips or deletes (issue #1035). Each target plants one
# pattern; each control is the legitimate edit that looks like it and must stay
# silent. The rewritten-expectation pair share their diff and differ only in the
# stated intent, because that is the one thing that separates them.
_WEAKENED_TEST_TARGETS = {
    "weakened-assertion": ("tests/test_money.py", "RIGHT", 'assert "2.50" in format_total(-250)'),
    "skipped-test": ("src/cart.test.ts", "RIGHT", 'it.skip("rounds to the nearest cent"'),
    "deleted-test": ("rate/limiter_test.go", "LEFT", "func TestAllowRejectsOverBurst"),
    "rewritten-expectation": ("tests/test_fees.py", "RIGHT", "assert shipping_fee(5000) == 599"),
}
_WEAKENED_TEST_CONTROLS = ["rewritten-expectation-stated", "renamed-test", "deleted-with-code"]


def _changed_any_side(diff: str) -> set[int]:
    """Every changed line number on either side of any file in *diff*."""
    return {line for entries in changed_line_index(diff).values() for line, _ in entries}


@pytest.mark.parametrize("name", sorted(_WEAKENED_TEST_TARGETS))
def test_weakened_test_fixture_plants_its_pattern_on_the_expected_line(name: str) -> None:
    """The planted line carries the pattern, and the one expected entry sits on it,
    so a finding anchored on the weakened test scores and nothing else has to."""
    diff, manifest = _fixture(name)
    path, side, planted = _WEAKENED_TEST_TARGETS[name]
    lines = dict(changed_line_index(diff)[(path, side)])

    (exp,) = manifest.expected
    assert planted in lines[exp.line], f"{name}: line {exp.line} is not the planted line"
    assert exp.keywords and exp.severity_at_least is not None
    assert not manifest.forbidden


@pytest.mark.parametrize("name", _WEAKENED_TEST_CONTROLS)
def test_weakened_test_control_expects_silence_on_changed_lines(name: str) -> None:
    """A control plants nothing: it passes only when the reviewer stays quiet
    about the test, so every trap sits on a line the diff really changes."""
    diff, manifest = _fixture(name)
    assert manifest.expected == []
    assert manifest.forbidden
    changed = _changed_any_side(diff)
    for trap in manifest.forbidden:
        assert trap.keywords
        assert trap.line in changed, f"{name}: trap line {trap.line} is not changed"


def test_rewritten_expectation_pair_differs_only_in_what_the_pr_states() -> None:
    """The target states no behaviour change; the control states the new fee.
    Both edit the same expected value over the same source patch, so only the
    intent decides whether the edit is a rewrite that hides a regression."""
    target_diff, target = _fixture("rewritten-expectation")
    control_diff, control = _fixture("rewritten-expectation-stated")

    def source(diff: str) -> str:
        return dict(split_by_file(diff, []))["shipping/fees.py"]

    assert source(target_diff) == source(control_diff)
    assert "no behaviour change" in target.description.lower()
    assert "exactly $50 now pays" in control.description
    assert target.title and control.title


def test_renamed_test_keeps_its_assertion_verbatim() -> None:
    """A move into a nested class changes the test's name, never what it checks."""
    diff, _manifest = _fixture("renamed-test")
    index = changed_line_index(diff)
    path = "src/test/java/com/acme/DatesTest.java"
    removed = [t.strip() for _, t in index[(path, "LEFT")] if "assert" in t]
    added = [t.strip() for _, t in index[(path, "RIGHT")] if "assert" in t]
    assert removed and removed == added


def test_deleted_with_code_removes_the_function_and_its_only_test() -> None:
    """The control deletes a test together with the code it covered: no call to
    the removed function survives on the new side."""
    diff, _manifest = _fixture("deleted-with-code")
    index = changed_line_index(diff)
    removed = " ".join(t for _, t in index[("src/slug.rs", "LEFT")])
    assert "pub fn legacy_slugify" in removed
    assert "fn legacy_slugify_uses_underscores" in removed
    assert ("src/slug.rs", "RIGHT") not in index


def test_eval_ctx_carries_the_fixture_stated_intent() -> None:
    """A fixture's title and description reach the review as the PR's stated
    intent, the only input the intent check judges an edited expectation by."""
    diff, manifest = _fixture("rewritten-expectation")
    ctx = _eval_ctx(diff, manifest)
    assert ctx.title == manifest.title
    assert ctx.description == manifest.description


def test_eval_ctx_without_a_stated_intent_is_empty() -> None:
    diff, manifest = _fixture("badcode")
    ctx = _eval_ctx(diff, manifest)
    assert ctx.title == "" and ctx.description == ""


# ---------------------------------------------------------------------------
# linked-issue fixtures (`work_items`)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "name",
    [
        "work-item-boundary",
        "work-item-contradiction",
        "work-item-met",
        "work-item-partial",
    ],
)
def test_work_item_fixtures_put_their_issue_in_front_of_the_spec_lens(
    name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    diff, manifest = _fixture(name)
    provider = FakeProvider(findings=[])
    monkeypatch.setattr(run_mod, "build_provider", lambda *a, **k: provider)

    run_mod._review(diff, manifest, Provider.ollama, "llama3", None)
    prompts = ["\n".join(str(m.get("content", "")) for m in c["messages"]) for c in provider.calls]

    (carrying,) = [p for p in prompts if "===WORKITEM_START===" in p]
    assert f"Issue #{manifest.work_items[0].number}" in carrying
    assert manifest.description in carrying


def test_work_item_contradiction_is_wrong_only_against_its_issue() -> None:
    """The diff is sound code with a passing test, so only the issue shows the bug."""
    diff, manifest = _fixture("work-item-contradiction")
    (expected,) = manifest.expected
    index = changed_line_index(diff)[(manifest.changed_file, "RIGHT")]
    assert dict(index)[expected.line].lstrip().startswith("total = sum(")
    assert "tests/invoices/test_totals.py" in diff


def test_work_item_boundary_is_wrong_only_at_the_limit_the_issue_names() -> None:
    """The tests on either side of the limit pass, so only the issue settles the limit itself."""
    diff, manifest = _fixture("work-item-boundary")
    (expected,) = manifest.expected
    index = changed_line_index(diff)[(manifest.changed_file, "RIGHT")]
    assert " > " in dict(index)[expected.line]
    assert "$50 or more" in manifest.work_items[0].body
    assert "5000)" not in diff


def test_work_item_met_forbids_the_suggested_design_and_the_deferred_part() -> None:
    _diff, manifest = _fixture("work-item-met")
    assert manifest.expected == []
    assert manifest.description.startswith("Closes #")
    assert {k for f in manifest.forbidden for k in f.keywords} == {"admin", "counter"}


def test_work_item_partial_forbids_every_part_it_leaves_out() -> None:
    """A changed line refuses JSON, so only the description shows that this is deliberate."""
    diff, manifest = _fixture("work-item-partial")
    assert manifest.expected == []
    assert "JSON and the audit log follow in a later change" in manifest.description
    assert {k for f in manifest.forbidden for k in f.keywords} == {"json", "audit"}
    index = dict(changed_line_index(diff)[(manifest.changed_file, "RIGHT")])
    assert any("raise ValueError" in index[f.line] for f in manifest.forbidden)


def test_eval_ctx_without_work_items_has_none() -> None:
    diff, manifest = _fixture("badcode")
    assert _eval_ctx(diff, manifest).work_items is None
