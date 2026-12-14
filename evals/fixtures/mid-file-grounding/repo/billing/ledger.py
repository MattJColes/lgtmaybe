"""Customer ledger: balances, invoices, statements, refunds and reporting.

Amounts arrive from the API in dollars as ``Decimal``. Arithmetic on balances
runs in minor units (integer cents) so rounding never drifts across a month of
postings; :func:`to_minor_units` and :func:`to_major_units` convert at the edge.
"""

from __future__ import annotations

import csv
import io
import logging
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_EVEN, Decimal

log = logging.getLogger(__name__)

# Refund ceilings, in dollars, as the support policy states them.
MAX_REFUND = Decimal("500.00")
GOODWILL_LIMIT = Decimal("50.00")

CURRENCY = "AUD"
STATEMENT_DAY = 1
OVERDUE_AFTER = timedelta(days=30)
_NOTE_LIMIT = 200
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


class RefundTooLarge(ValueError):
    """A refund above the ceiling its reason allows."""


def to_minor_units(amount: Decimal) -> int:
    """*amount* in dollars as integer cents, rounded half-even."""
    return int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_EVEN))


def to_major_units(amount_minor: int) -> Decimal:
    """Integer cents as a dollar ``Decimal`` with two places."""
    return (Decimal(amount_minor) / 100).quantize(Decimal("0.01"))


@dataclass
class Account:
    """A customer account and its running balance, in minor units."""

    account_id: str
    owner_email: str
    balance_minor: int = 0
    frozen: bool = False
    history: list[LedgerEntry] = field(default_factory=list)


@dataclass
class LedgerEntry:
    """One posting: a signed amount in minor units and a cleaned note."""

    account_id: str
    amount_minor: int
    note: str
    posted_at: datetime


@dataclass
class RefundResult:
    """What a refund did to the account."""

    account_id: str
    refunded_minor: int
    balance_minor: int


@dataclass
class Invoice:
    """One invoice posted against an account."""

    account_id: str
    amount_minor: int
    posted_at: datetime
    memo: str = ""
    tags: list[str] = field(default_factory=list)

    def is_recent(self, now: datetime, window: timedelta = timedelta(days=7)) -> bool:
        """Whether this invoice was posted inside *window* of *now*."""
        return now - self.posted_at <= window

    def describe(self) -> str:
        """A one-line human description for statements."""
        dollars = to_major_units(self.amount_minor)
        return f"{self.posted_at:%Y-%m-%d} invoice {dollars} {CURRENCY}"


def total_invoices(items: Iterable[Invoice]) -> int:
    """Sum of every invoice in *items*, in minor units."""
    return sum(item.amount_minor for item in items)


def invoices_for(account_id: str, items: Iterable[Invoice]) -> list[Invoice]:
    """The invoices posted against *account_id*, oldest first."""
    mine = [item for item in items if item.account_id == account_id]
    return sorted(mine, key=lambda item: item.posted_at)


def invoices_between(items: Iterable[Invoice], start: date, end: date) -> Iterator[Invoice]:
    """Yield the invoices posted on or after *start* and before *end*."""
    for item in items:
        if start <= item.posted_at.date() < end:
            yield item


def invoice_summary(items: Iterable[Invoice]) -> dict[str, str]:
    """Count and total of *items*, formatted for the monthly report."""
    listed = list(items)
    total = total_invoices(listed)
    return {
        "count": str(len(listed)),
        "total": str(to_major_units(total)),
        "currency": CURRENCY,
    }


@dataclass
class Statement:
    """One statement posted against an account."""

    account_id: str
    amount_minor: int
    posted_at: datetime
    memo: str = ""
    tags: list[str] = field(default_factory=list)

    def is_recent(self, now: datetime, window: timedelta = timedelta(days=7)) -> bool:
        """Whether this statement was posted inside *window* of *now*."""
        return now - self.posted_at <= window

    def describe(self) -> str:
        """A one-line human description for statements."""
        dollars = to_major_units(self.amount_minor)
        return f"{self.posted_at:%Y-%m-%d} statement {dollars} {CURRENCY}"


def total_statements(items: Iterable[Statement]) -> int:
    """Sum of every statement in *items*, in minor units."""
    return sum(item.amount_minor for item in items)


def statements_for(account_id: str, items: Iterable[Statement]) -> list[Statement]:
    """The statements posted against *account_id*, oldest first."""
    mine = [item for item in items if item.account_id == account_id]
    return sorted(mine, key=lambda item: item.posted_at)


def statements_between(items: Iterable[Statement], start: date, end: date) -> Iterator[Statement]:
    """Yield the statements posted on or after *start* and before *end*."""
    for item in items:
        if start <= item.posted_at.date() < end:
            yield item


def statement_summary(items: Iterable[Statement]) -> dict[str, str]:
    """Count and total of *items*, formatted for the monthly report."""
    listed = list(items)
    total = total_statements(listed)
    return {
        "count": str(len(listed)),
        "total": str(to_major_units(total)),
        "currency": CURRENCY,
    }


@dataclass
class Payment:
    """One payment posted against an account."""

    account_id: str
    amount_minor: int
    posted_at: datetime
    memo: str = ""
    tags: list[str] = field(default_factory=list)

    def is_recent(self, now: datetime, window: timedelta = timedelta(days=7)) -> bool:
        """Whether this payment was posted inside *window* of *now*."""
        return now - self.posted_at <= window

    def describe(self) -> str:
        """A one-line human description for statements."""
        dollars = to_major_units(self.amount_minor)
        return f"{self.posted_at:%Y-%m-%d} payment {dollars} {CURRENCY}"


def total_payments(items: Iterable[Payment]) -> int:
    """Sum of every payment in *items*, in minor units."""
    return sum(item.amount_minor for item in items)


def payments_for(account_id: str, items: Iterable[Payment]) -> list[Payment]:
    """The payments posted against *account_id*, oldest first."""
    mine = [item for item in items if item.account_id == account_id]
    return sorted(mine, key=lambda item: item.posted_at)


def payments_between(items: Iterable[Payment], start: date, end: date) -> Iterator[Payment]:
    """Yield the payments posted on or after *start* and before *end*."""
    for item in items:
        if start <= item.posted_at.date() < end:
            yield item


def payment_summary(items: Iterable[Payment]) -> dict[str, str]:
    """Count and total of *items*, formatted for the monthly report."""
    listed = list(items)
    total = total_payments(listed)
    return {
        "count": str(len(listed)),
        "total": str(to_major_units(total)),
        "currency": CURRENCY,
    }


@dataclass
class CreditNote:
    """One credit note posted against an account."""

    account_id: str
    amount_minor: int
    posted_at: datetime
    memo: str = ""
    tags: list[str] = field(default_factory=list)

    def is_recent(self, now: datetime, window: timedelta = timedelta(days=7)) -> bool:
        """Whether this credit note was posted inside *window* of *now*."""
        return now - self.posted_at <= window

    def describe(self) -> str:
        """A one-line human description for statements."""
        dollars = to_major_units(self.amount_minor)
        return f"{self.posted_at:%Y-%m-%d} credit note {dollars} {CURRENCY}"


def total_credit_notes(items: Iterable[CreditNote]) -> int:
    """Sum of every credit note in *items*, in minor units."""
    return sum(item.amount_minor for item in items)


def credit_notes_for(account_id: str, items: Iterable[CreditNote]) -> list[CreditNote]:
    """The credit notes posted against *account_id*, oldest first."""
    mine = [item for item in items if item.account_id == account_id]
    return sorted(mine, key=lambda item: item.posted_at)


def credit_notes_between(
    items: Iterable[CreditNote], start: date, end: date
) -> Iterator[CreditNote]:
    """Yield the credit notes posted on or after *start* and before *end*."""
    for item in items:
        if start <= item.posted_at.date() < end:
            yield item


def credit_note_summary(items: Iterable[CreditNote]) -> dict[str, str]:
    """Count and total of *items*, formatted for the monthly report."""
    listed = list(items)
    total = total_credit_notes(listed)
    return {
        "count": str(len(listed)),
        "total": str(to_major_units(total)),
        "currency": CURRENCY,
    }


def latest_entry(account: Account) -> LedgerEntry | None:
    """The most recent posting on *account*, or None for a new account."""
    return account.history[-1] if account.history else None


def apply_refund(account: Account, amount: Decimal, reason: str) -> RefundResult:
    """Refund *amount* (dollars) to *account*, recording *reason* on the ledger.

    Raises ``RefundTooLarge`` above the policy ceiling and ``ValueError`` for a
    non-positive amount or a frozen account.
    """
    if amount <= 0:
        raise ValueError("refund amount must be positive")
    if account.frozen:
        raise ValueError(f"account {account.account_id} is frozen")
    if amount > MAX_REFUND:
        raise RefundTooLarge(f"refunds are capped at {MAX_REFUND} {CURRENCY}")

    # From here on the amount is in minor units (integer cents), like the
    # balance it is posted against.
    amount = to_minor_units(amount)
    entry = latest_entry(account)
    opening = entry.amount_minor if entry is not None else 0
    log.info(
        "refund requested",
        extra={"account": account.account_id, "opening": opening, "amount": amount},
    )

    # A refund never takes the account further into credit than the total
    # it has ever been charged.
    charged = sum(e.amount_minor for e in account.history if e.amount_minor > 0)
    refunded = -sum(e.amount_minor for e in account.history if e.amount_minor < 0)
    if refunded + amount > charged:
        raise ValueError("refund exceeds what the account was charged")
    if reason == "goodwill" and amount > GOODWILL_LIMIT:
        raise RefundTooLarge(f"goodwill refunds are capped at {GOODWILL_LIMIT} {CURRENCY}")

    account.balance_minor -= amount
    _record(account, -amount, f"refund: {reason}")
    return RefundResult(account.account_id, amount, account.balance_minor)


@dataclass
class Adjustment:
    """One adjustment posted against an account."""

    account_id: str
    amount_minor: int
    posted_at: datetime
    memo: str = ""
    tags: list[str] = field(default_factory=list)

    def is_recent(self, now: datetime, window: timedelta = timedelta(days=7)) -> bool:
        """Whether this adjustment was posted inside *window* of *now*."""
        return now - self.posted_at <= window

    def describe(self) -> str:
        """A one-line human description for statements."""
        dollars = to_major_units(self.amount_minor)
        return f"{self.posted_at:%Y-%m-%d} adjustment {dollars} {CURRENCY}"


def total_adjustments(items: Iterable[Adjustment]) -> int:
    """Sum of every adjustment in *items*, in minor units."""
    return sum(item.amount_minor for item in items)


def adjustments_for(account_id: str, items: Iterable[Adjustment]) -> list[Adjustment]:
    """The adjustments posted against *account_id*, oldest first."""
    mine = [item for item in items if item.account_id == account_id]
    return sorted(mine, key=lambda item: item.posted_at)


def adjustments_between(
    items: Iterable[Adjustment], start: date, end: date
) -> Iterator[Adjustment]:
    """Yield the adjustments posted on or after *start* and before *end*."""
    for item in items:
        if start <= item.posted_at.date() < end:
            yield item


def adjustment_summary(items: Iterable[Adjustment]) -> dict[str, str]:
    """Count and total of *items*, formatted for the monthly report."""
    listed = list(items)
    total = total_adjustments(listed)
    return {
        "count": str(len(listed)),
        "total": str(to_major_units(total)),
        "currency": CURRENCY,
    }


@dataclass
class Fee:
    """One fee posted against an account."""

    account_id: str
    amount_minor: int
    posted_at: datetime
    memo: str = ""
    tags: list[str] = field(default_factory=list)

    def is_recent(self, now: datetime, window: timedelta = timedelta(days=7)) -> bool:
        """Whether this fee was posted inside *window* of *now*."""
        return now - self.posted_at <= window

    def describe(self) -> str:
        """A one-line human description for statements."""
        dollars = to_major_units(self.amount_minor)
        return f"{self.posted_at:%Y-%m-%d} fee {dollars} {CURRENCY}"


def total_fees(items: Iterable[Fee]) -> int:
    """Sum of every fee in *items*, in minor units."""
    return sum(item.amount_minor for item in items)


def fees_for(account_id: str, items: Iterable[Fee]) -> list[Fee]:
    """The fees posted against *account_id*, oldest first."""
    mine = [item for item in items if item.account_id == account_id]
    return sorted(mine, key=lambda item: item.posted_at)


def fees_between(items: Iterable[Fee], start: date, end: date) -> Iterator[Fee]:
    """Yield the fees posted on or after *start* and before *end*."""
    for item in items:
        if start <= item.posted_at.date() < end:
            yield item


def fee_summary(items: Iterable[Fee]) -> dict[str, str]:
    """Count and total of *items*, formatted for the monthly report."""
    listed = list(items)
    total = total_fees(listed)
    return {
        "count": str(len(listed)),
        "total": str(to_major_units(total)),
        "currency": CURRENCY,
    }


@dataclass
class TaxLine:
    """One tax line posted against an account."""

    account_id: str
    amount_minor: int
    posted_at: datetime
    memo: str = ""
    tags: list[str] = field(default_factory=list)

    def is_recent(self, now: datetime, window: timedelta = timedelta(days=7)) -> bool:
        """Whether this tax line was posted inside *window* of *now*."""
        return now - self.posted_at <= window

    def describe(self) -> str:
        """A one-line human description for statements."""
        dollars = to_major_units(self.amount_minor)
        return f"{self.posted_at:%Y-%m-%d} tax line {dollars} {CURRENCY}"


def total_tax_lines(items: Iterable[TaxLine]) -> int:
    """Sum of every tax line in *items*, in minor units."""
    return sum(item.amount_minor for item in items)


def tax_lines_for(account_id: str, items: Iterable[TaxLine]) -> list[TaxLine]:
    """The tax lines posted against *account_id*, oldest first."""
    mine = [item for item in items if item.account_id == account_id]
    return sorted(mine, key=lambda item: item.posted_at)


def tax_lines_between(items: Iterable[TaxLine], start: date, end: date) -> Iterator[TaxLine]:
    """Yield the tax lines posted on or after *start* and before *end*."""
    for item in items:
        if start <= item.posted_at.date() < end:
            yield item


def tax_line_summary(items: Iterable[TaxLine]) -> dict[str, str]:
    """Count and total of *items*, formatted for the monthly report."""
    listed = list(items)
    total = total_tax_lines(listed)
    return {
        "count": str(len(listed)),
        "total": str(to_major_units(total)),
        "currency": CURRENCY,
    }


@dataclass
class WriteOff:
    """One write off posted against an account."""

    account_id: str
    amount_minor: int
    posted_at: datetime
    memo: str = ""
    tags: list[str] = field(default_factory=list)

    def is_recent(self, now: datetime, window: timedelta = timedelta(days=7)) -> bool:
        """Whether this write off was posted inside *window* of *now*."""
        return now - self.posted_at <= window

    def describe(self) -> str:
        """A one-line human description for statements."""
        dollars = to_major_units(self.amount_minor)
        return f"{self.posted_at:%Y-%m-%d} write off {dollars} {CURRENCY}"


def total_write_offs(items: Iterable[WriteOff]) -> int:
    """Sum of every write off in *items*, in minor units."""
    return sum(item.amount_minor for item in items)


def write_offs_for(account_id: str, items: Iterable[WriteOff]) -> list[WriteOff]:
    """The write offs posted against *account_id*, oldest first."""
    mine = [item for item in items if item.account_id == account_id]
    return sorted(mine, key=lambda item: item.posted_at)


def write_offs_between(items: Iterable[WriteOff], start: date, end: date) -> Iterator[WriteOff]:
    """Yield the write offs posted on or after *start* and before *end*."""
    for item in items:
        if start <= item.posted_at.date() < end:
            yield item


def write_off_summary(items: Iterable[WriteOff]) -> dict[str, str]:
    """Count and total of *items*, formatted for the monthly report."""
    listed = list(items)
    total = total_write_offs(listed)
    return {
        "count": str(len(listed)),
        "total": str(to_major_units(total)),
        "currency": CURRENCY,
    }


def _clean_note(note: str) -> str:
    """*note* made safe to store and export: control characters removed
    (no forged CSV rows or log lines), a leading formula character neutralised
    for spreadsheets, and the length capped."""
    cleaned = _CONTROL.sub(" ", note).strip()
    if cleaned[:1] in ("=", "+", "-", "@"):
        cleaned = "'" + cleaned
    return cleaned[:_NOTE_LIMIT]


def _record(account: Account, amount_minor: int, note: str) -> LedgerEntry:
    """Append a posting to *account*'s history. Every note goes through
    :func:`_clean_note` first, whoever supplied it."""
    entry = LedgerEntry(
        account_id=account.account_id,
        amount_minor=amount_minor,
        note=_clean_note(note),
        posted_at=datetime.now(UTC),
    )
    account.history.append(entry)
    return entry


def export_history(account: Account) -> str:
    """The account's postings as CSV, oldest first."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["posted_at", "amount", "note"])
    for entry in account.history:
        amount = to_major_units(entry.amount_minor)
        writer.writerow([entry.posted_at.isoformat(), amount, entry.note])
    return buffer.getvalue()
