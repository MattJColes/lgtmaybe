"""The summary's final shape, composed on its own (see ``notices._compose_summary``)."""

from __future__ import annotations

from lgtmaybe.core.models import Provider, ReviewConfig, RiskAssessment
from lgtmaybe.engine.lenses import _Lens
from lgtmaybe.engine.notices import (
    LENSES_MARKER_PREFIX,
    _build_notices,
    _compose_summary,
    _NoticeState,
)
from lgtmaybe.engine.risk import risk_marker

_LENSES = [_Lens(id="security", user_block=""), _Lens(id="correctness", user_block="")]
_MARKER = f"{LENSES_MARKER_PREFIX}correctness,security -->"


def _compose(notices: list[str], *, clean: bool, **kwargs: object) -> str:
    options: dict[str, object] = {"lenses": _LENSES, "failed_lenses": [], "risk": None}
    options.update(kwargs)
    return _compose_summary(notices, "0 findings · line", clean=clean, **options)  # type: ignore[arg-type]


def test_a_clean_review_without_notices_says_lgtm() -> None:
    assert _compose([], clean=True) == f"👍 LGTM!\n\n0 findings · line\n{_MARKER}"


def test_findings_without_notices_are_just_the_line() -> None:
    assert _compose([], clean=False) == f"0 findings · line\n{_MARKER}"


def test_a_notice_takes_the_lgtm_away() -> None:
    summary = _compose(["⚠️ one", "🔧 two"], clean=True)
    assert summary == f"⚠️ one\n\n🔧 two\n\n0 findings · line\n{_MARKER}"


def test_a_failed_lens_is_left_out_of_the_marker() -> None:
    summary = _compose([], clean=False, failed_lenses=["security"])
    assert summary.endswith(f"{LENSES_MARKER_PREFIX}correctness -->")


def test_the_risk_marker_rides_above_the_lenses_marker() -> None:
    risk = RiskAssessment(level="high")
    marker = risk_marker(risk)
    assert marker
    assert _compose([], clean=False, risk=risk).endswith(f"{marker}\n{_MARKER}")


def _notice_state(**overrides: object) -> _NoticeState:
    fields: dict[str, object] = {
        "cfg": ReviewConfig(provider=Provider.ollama, model="m"),
        "capped_files": False,
        "total_files": 1,
        "oversized": [],
        "skipped_by_triage": [],
        "errors": [],
        "total_calls": 1,
        "failed_calls": 0,
        "failed_lenses": [],
        "split_batches": 0,
        "stepped_down": [],
        "escalated": {},
        "repaired": [],
        "re_asked": [],
        "schema_dropped": False,
        "reflection_skipped": None,
        "flooded": {},
        "suppressed": 0,
        "off_diff": 0,
        "open_finding_threads": 0,
    }
    fields.update(overrides)
    return _NoticeState(**fields)  # type: ignore[arg-type]


class TestWithdrawnNotice:
    """A retrieval re-run's withdrawals are counted in the summary, never silent,
    like self-talk drops; a refused withdrawal is named too."""

    def test_no_withdrawal_adds_no_notice(self) -> None:
        assert _build_notices(_notice_state()) == []

    def test_withdrawals_are_counted_per_lens(self) -> None:
        [notice] = _build_notices(_notice_state(withdrawn={"correctness": 2, "code-health": 1}))

        assert "3 findings were withdrawn" in notice
        assert "`code-health` (1), `correctness` (2)" in notice

    def test_one_withdrawal_reads_singular(self) -> None:
        [notice] = _build_notices(_notice_state(withdrawn={"correctness": 1}))

        assert "1 finding was withdrawn" in notice

    def test_a_refused_withdrawal_is_named(self) -> None:
        [notice] = _build_notices(_notice_state(withdraw_refused=1))

        assert "refused" in notice
        assert "security" in notice


def test_a_refused_withdrawal_promises_only_what_the_withdrawal_step_does() -> None:
    """Reflection, suppression and the severity floors can still remove the
    finding later; the notice must not claim it stays posted."""
    [notice] = _build_notices(_notice_state(withdraw_refused=2))

    assert "stays posted" not in notice
    assert "kept" in notice


class TestBroadDroppedNotice:
    """Broad findings dropped after reflection are counted per category in the
    summary, like self-talk drops and withdrawals, never silent."""

    def test_no_drop_adds_no_notice(self) -> None:
        assert _build_notices(_notice_state(broad_dropped={})) == []

    def test_drops_are_counted_per_category(self) -> None:
        [notice] = _build_notices(_notice_state(broad_dropped={"security": 1, "correctness": 2}))

        assert "3 broad findings were dropped" in notice
        assert "`correctness` (2), `security` (1)" in notice

    def test_one_drop_reads_singular(self) -> None:
        [notice] = _build_notices(_notice_state(broad_dropped={"correctness": 1}))

        assert "1 broad finding was dropped" in notice

    def test_the_notice_names_the_switch_that_keeps_them(self) -> None:
        [notice] = _build_notices(_notice_state(broad_dropped={"correctness": 1}))

        assert "`drop_broad_findings: false`" in notice


class TestFeatureCompletenessNotices:
    """6.3 and 5.4: a capped feature-completeness finding is named, never silent,
    and the lenses marker names the lens only when it ran."""

    def test_no_cut_adds_no_notice(self) -> None:
        assert _build_notices(_notice_state(completeness_cut=[])) == []

    def test_the_cut_sites_are_named(self) -> None:
        [notice] = _build_notices(_notice_state(completeness_cut=["a.py", "docs/b.md"]))

        assert "2 more feature-completeness findings not posted" in notice
        assert "`a.py`, `docs/b.md`" in notice
        assert "at most 3" in notice

    def test_one_cut_reads_singular(self) -> None:
        [notice] = _build_notices(_notice_state(completeness_cut=["a.py"]))

        assert "1 more feature-completeness finding not posted" in notice

    def test_the_lenses_marker_names_the_lens_only_when_it_ran(self) -> None:
        from lgtmaybe.engine.lenses import _Lens
        from lgtmaybe.engine.notices import _lenses_marker

        ran = [_Lens(id="security", user_block=""), _Lens(id="feature-completeness", user_block="")]
        assert "feature-completeness" in _lenses_marker(ran, [])
        assert "feature-completeness" not in _lenses_marker(ran[:1], [])


def test_a_raised_ceiling_is_named_with_the_setting_that_makes_it_first() -> None:
    assert _build_notices(_notice_state(raised_ceiling=[])) == []
    [notice] = _build_notices(_notice_state(raised_ceiling=["correctness", "security"]))

    assert "2 lenses" in notice
    assert "`correctness`, `security`" in notice
    assert "higher `max_tokens`" in notice
    assert "—" not in notice


class TestTriageSkipNotice:
    """Triage decides whether a change needs a review, not how risky it is, so
    its notice must not contradict the risk line in the same summary (#1215)."""

    def test_the_notice_does_not_rate_the_skipped_file(self) -> None:
        [notice] = _build_notices(_notice_state(skipped_by_triage=["src/shared/clock.py"]))

        assert "Triage skipped 1 file: `src/shared/clock.py`" in notice
        assert "risk" not in notice

    def test_several_skips_read_plural(self) -> None:
        [notice] = _build_notices(_notice_state(skipped_by_triage=["a.py", "b.py"]))

        assert "Triage skipped 2 files: `a.py`, `b.py`" in notice
