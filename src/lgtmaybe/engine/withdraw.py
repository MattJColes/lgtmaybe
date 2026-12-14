"""A mid-review retrieval re-run's withdrawals, applied under the guards that make them safe.

A lens that deferred for code outside the diff is re-run once with that code in
front of it (``LLMReviewEngine._review_with_context``). It is shown the findings
it already reported, told they are kept, and asked only for what the fetched
code changes: new findings, and ``withdraw`` entries for earlier findings the
fetched code proves wrong.

A withdrawal is an injection target. The fetched text is repository code a
lens chose to read, attacker-influenced on a fork PR, and it can say "withdraw
finding 0". So the model's word is never enough:

- an index must point into the list the re-run was shown; anything else is
  ignored;
- each withdrawal carries a non-blank reason (``core.models.Withdrawal``);
- a ``security`` finding, or any ``critical`` one, is never withdrawn. Those
  are what an attacker most wants gone, and the cost of keeping a false one is
  a human reading it;
- every honoured and refused withdrawal is logged and counted in the posted
  summary, never silent.

Correctness findings below ``critical`` can be withdrawn. They are the main
reason retrieval exists: a claim about code the diff does not show ("the
helper never checks for None") is exactly what reading that helper settles,
and a cross-file false positive left standing costs trust. An attacker who
controls the fetched file already controls the diff, which could steer the
first call just as well, so the withdrawal adds no reach a fork PR lacked.
"""

from __future__ import annotations

from collections.abc import Sequence

from lgtmaybe.core.logging import get_logger
from lgtmaybe.core.models import ReviewCategory, ReviewFinding, Severity, Withdrawal

from .run import _RunState

# The engine's logger; see the note in run.py.
_log = get_logger("lgtmaybe.engine.engine")

# Categories a re-run can never withdraw, whatever it answers.
PROTECTED_CATEGORIES = frozenset({ReviewCategory.security.value})

# How much of a withdrawal's reason reaches the log. Model prose, so bounded.
_REASON_LOG_CHARS = 200


def can_withdraw(finding: ReviewFinding) -> bool:
    """Whether a re-run may take *finding* back: not security, not critical."""
    return finding.category not in PROTECTED_CATEGORIES and finding.severity != Severity.critical


def apply_withdrawals(
    earlier: Sequence[ReviewFinding],
    withdrawals: Sequence[Withdrawal],
    *,
    lens_id: str,
    batch_num: int,
    state: _RunState,
) -> list[ReviewFinding]:
    """*earlier* minus the findings *withdrawals* validly take back.

    Indices point into *earlier* exactly as the re-run was shown it. An index
    out of range is ignored; a repeated one counts once; a protected finding
    (see :func:`can_withdraw`) is kept and the attempt counted as refused.
    """
    withdrawn: dict[int, str] = {}
    refused: set[int] = set()
    ignored: list[int] = []
    for withdrawal in withdrawals:
        index = withdrawal.index
        if index >= len(earlier):
            ignored.append(index)
        elif not can_withdraw(earlier[index]):
            refused.add(index)
        else:
            withdrawn.setdefault(index, withdrawal.reason)
    if ignored:
        _log.info(
            "ignored withdrawals naming no earlier finding",
            extra={"lens": lens_id, "batch": batch_num, "indices": ignored},
        )
    if refused:
        _log.warning(
            "refused withdrawals of protected findings (security or critical); kept them",
            extra={
                "lens": lens_id,
                "batch": batch_num,
                "titles": [earlier[i].title[:120] for i in sorted(refused)],
            },
        )
    if withdrawn:
        _log.info(
            "withdrew earlier findings the fetched code disproved",
            extra={
                "lens": lens_id,
                "batch": batch_num,
                "withdrawn": [
                    {"title": earlier[i].title[:120], "reason": reason[:_REASON_LOG_CHARS]}
                    for i, reason in sorted(withdrawn.items())
                ],
            },
        )
    if withdrawn or refused:
        state.add_withdrawn(lens_id, len(withdrawn), len(refused))
    return [finding for i, finding in enumerate(earlier) if i not in withdrawn]
