"""Accept for MW.invoice.parse: golden, edge, must-refuse - plus the rule check catches a bad tie-out."""
import os
from decimal import Decimal

import pytest

from phmcp.models import NotAnInvoiceError, ParseError, UserError
from phmcp.parser import parse_pdf


def test_golden(fixtures):
    inv = parse_pdf(fixtures["golden"])
    assert inv.invoice_id == "1000001"
    assert inv.date_of_service == "2026-01-05"
    assert inv.clinic_npi == "1234567890"
    assert [(i.cpt, i.total) for i in inv.line_items] == [("99403", Decimal("100.00")), ("90691", Decimal("200.00"))]
    assert inv.line_items[1].ndc == "49281-0790-51"
    assert inv.total_due == Decimal("300.00") and inv.balance_due == Decimal("0.00")
    assert inv.checks["line_items_tie"] is True


def test_edge_discounts_multidose_na(fixtures):
    inv = parse_pdf(fixtures["edge"])
    assert inv.checks["line_count"] == 5
    by = {i.description: i for i in inv.line_items}
    assert by["Friends and Family Discount"].total == Decimal("-50.00")
    assert by["Medical History Online Completion Discount"].cpt is None  # N/A -> None
    assert by["Hep A/B (Twinrix)"].qty == Decimal("3.00")  # trailing '*' stripped
    assert by["Rx ePrescription/Call In"].total == Decimal("0.00")
    assert inv.payment_method == "Mastercard 4242"
    assert inv.total_due == Decimal("960.00")


def test_must_refuse_vaccine_record(fixtures):
    with pytest.raises(NotAnInvoiceError):
        parse_pdf(fixtures["record"])


def test_rule_check_catches_mismatch(fixtures):
    with pytest.raises(ParseError, match="delta"):
        parse_pdf(fixtures["broken"])


def test_missing_and_non_pdf(tmp_path):
    with pytest.raises(UserError):
        parse_pdf(tmp_path / "nope.pdf")
    junk = tmp_path / "junk.pdf"
    junk.write_text("hello")
    with pytest.raises(NotAnInvoiceError):
        parse_pdf(junk)


@pytest.mark.skipif(not os.environ.get("PHMCP_REAL_INVOICE"), reason="set PHMCP_REAL_INVOICE=/path/to/your.pdf (local only)")
def test_real_invoice_ties():
    """Asserts structure only - no personal values live in the repo."""
    inv = parse_pdf(os.environ["PHMCP_REAL_INVOICE"])
    assert inv.invoice_id.isdigit()
    assert inv.checks["line_items_tie"] is True
    assert inv.checks["line_count"] >= 1
