"""Accept for MW.pricing.lookup: golden, edge, must-refuse. Synthetic invoices only; no network."""
import json
import os
import shutil
from pathlib import Path

import pytest

from phmcp import pricing
from phmcp.cli import main
from phmcp.models import UpstreamError, UserError
from phmcp.parser import parse_pdf

NO_PRICE_PAGE = "<h2>How Much Does the Typhoid Vaccine Cost?</h2><p>For specific pricing, contact your nearest clinic.</p>"


def _no_public(url):
    return NO_PRICE_PAGE


def _unreachable(url):
    raise UpstreamError("cannot reach passporthealthusa.com: offline")


@pytest.fixture
def inv_dir(fixtures, tmp_path):
    d = tmp_path / "invoices"
    d.mkdir()
    shutil.copy(fixtures["golden"], d / "Invoice_1000001.pdf")
    shutil.copy(fixtures["edge"], d / "Invoice_1000002.pdf")
    shutil.copy(fixtures["record"], d / "record.pdf")  # not an invoice: skipped, never fatal
    return d


def test_golden_invoice_line(inv_dir):
    q = pricing.lookup("typhoid", invoices_dir=inv_dir, fetch=_no_public)
    assert q.price_usd == 200.0
    assert q.source == "your invoices"
    assert q.item == "Typhoid (Typhim Vi)"
    assert q.as_of == "2026-01-05"
    assert q.clinic == "NPI 1234567890"


def test_golden_unit_price_on_multidose(inv_dir):
    q = pricing.lookup("Twinrix", invoices_dir=inv_dir, fetch=_no_public)
    assert q.price_usd == 300.0 and q.matches[0]["qty"] == 3.0 and q.matches[0]["line_total_usd"] == 900.0


def test_edge_unknown_item_is_null(inv_dir):
    q = pricing.lookup("yellow fever", invoices_dir=inv_dir, fetch=_no_public)
    assert q.price_usd is None and q.source is None
    assert "no line item matching" in q.reason and "1 PDF(s) skipped" in q.reason


def test_edge_clinic_filter(inv_dir):
    assert pricing.lookup("office visit", clinic="Springfield", invoices_dir=inv_dir, fetch=_no_public).price_usd is not None
    q = pricing.lookup("office visit", clinic="99999", invoices_dir=inv_dir, fetch=_no_public)
    assert q.price_usd is None and "99999" in q.reason


def test_edge_discounts_never_returned_as_price(inv_dir):
    assert pricing.lookup("discount", invoices_dir=inv_dir, fetch=_no_public).price_usd is None


def test_public_price_wins_when_published(inv_dir):
    page = "<h2>How Much Does the Typhoid Vaccine Cost?</h2><p>The vaccine is $129.00 per dose.</p><h2>How Long Does It Last?</h2><p>$5</p>"
    q = pricing.lookup("typhoid", invoices_dir=inv_dir, fetch=lambda u: page)
    assert (q.price_usd, q.source) == (129.0, "passporthealthusa.com")


def test_public_price_ignores_dollars_outside_cost_section():
    assert pricing.public_price("<p>Save $20 today</p>" + NO_PRICE_PAGE) is None


def test_must_refuse_empty_input(inv_dir):
    for bad in ("", "   ", "!!"):
        with pytest.raises(UserError):
            pricing.lookup(bad, invoices_dir=inv_dir, fetch=_no_public)


def test_upstream_fail_without_invoices(tmp_path):
    with pytest.raises(UpstreamError):
        pricing.lookup("typhoid", invoices_dir=tmp_path / "none", fetch=_unreachable)


def test_unreachable_public_falls_back_to_invoices(inv_dir):
    q = pricing.lookup("typhoid", invoices_dir=inv_dir, fetch=_unreachable)
    assert q.price_usd == 200.0


def test_cli_exit_codes(inv_dir, monkeypatch, capsys):
    real = pricing.lookup
    monkeypatch.setattr(pricing, "lookup", lambda item, clinic=None: real(item, clinic, invoices_dir=inv_dir, fetch=_no_public))
    assert main(["pricing", "lookup", "typhoid", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert set(out) >= {"item", "price_usd", "source", "as_of", "clinic"}
    assert main(["pricing", "lookup", "unobtainium"]) == 0
    assert "no price" in capsys.readouterr().out
    assert main(["pricing", "lookup", ""]) == 1  # must-refuse: empty input
    monkeypatch.setattr(pricing, "lookup", lambda item, clinic=None: real(item, clinic, invoices_dir=Path("/nonexistent"), fetch=_unreachable))
    assert main(["pricing", "lookup", "typhoid"]) == 2


@pytest.mark.skipif(not os.environ.get("PHMCP_REAL_INVOICE"), reason="set PHMCP_REAL_INVOICE=/path/to/your_invoice.pdf (local only)")
def test_golden_real_invoice(tmp_path):
    """Golden on your real invoice: typhoid's price equals what the parser reads on that line. No values in the repo."""
    src = Path(os.environ["PHMCP_REAL_INVOICE"])
    d = tmp_path / "inv"
    d.mkdir()
    shutil.copy(src, d / src.name)
    q = pricing.lookup("typhoid", invoices_dir=d, fetch=_no_public)
    line = next(li for li in parse_pdf(src).line_items if "Typhoid" in li.description)
    assert q.source == "your invoices"
    assert q.price_usd == float(line.price) > 0
    assert q.matches[0]["invoice_id"] == parse_pdf(src).invoice_id
