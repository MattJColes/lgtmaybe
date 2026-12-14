"""Late fees for overdue invoices."""

BASE_FEE_CENTS = 500


def late_fee(days_late: int) -> int:
    """The fee in cents for an invoice paid *days_late* days after its due date."""
    if days_late <= 0:
        return 0
    return BASE_FEE_CENTS
