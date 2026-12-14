"""Late fees for overdue invoices."""

GRACE_DAYS = 3
DAILY_FEE_CENTS = 100
BASE_FEE_CENTS = 500


def late_fee(days_late: int) -> int:
    """The fee in cents for an invoice paid *days_late* days after its due date."""
    if days_late <= GRACE_DAYS:
        return 0
    return BASE_FEE_CENTS + DAILY_FEE_CENTS * (days_late - GRACE_DAYS)
