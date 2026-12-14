from billing.fees import late_fee


def test_no_fee_when_paid_on_time():
    assert late_fee(0) == 0


def test_a_late_invoice_is_charged():
    assert late_fee(10) > 0
