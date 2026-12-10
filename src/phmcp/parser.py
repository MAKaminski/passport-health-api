"""MW.invoice.parse - Tier 0 rule step. No model call.

Input:  path to a Passport Health invoice PDF.
Output: Invoice, with checks["line_items_tie"] proven true, else ParseError.
"""
from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pdfplumber

from .models import Invoice, LineItem, NotAnInvoiceError, ParseError, UserError

MONEY = r"-?\$[\d,]+\.\d{2}"
_LINE = re.compile(
    rf"^(?P<desc>.+?)\s+"
    rf"(?:(?P<ndc>\d{{5}}-\d{{4}}-\d{{2}})\s+)?"
    rf"(?:(?P<cpt>\d{{5}}|[A-Z]\d{{4}}|N/A)\s+)?"
    rf"(?:(?P<icd>[A-Z]\d{{2}}(?:\.\d{{1,4}})?|N/A)\s+)?"
    rf"(?P<price>{MONEY})\s+(?P<qty>\d+(?:\.\d+)?)\s+(?P<total>{MONEY})$"
)
_SUMMARY_LABELS = ("Services", "Immunizations", "Supplies", "Sales Tax", "Total Due", "Amount Paid", "Balance Due")


def _money(s: str) -> Decimal:
    neg = s.startswith("-")
    v = Decimal(s.lstrip("-").replace("$", "").replace(",", ""))
    return -v if neg else v


def _na(s: str | None) -> str | None:
    return None if s in (None, "N/A") else s


def _find(pattern: str, text: str) -> str | None:
    m = re.search(pattern, text)
    return m.group(1).strip() if m else None


def _iso(d: str | None) -> str | None:
    if not d:
        return None
    for fmt in ("%b %d, %Y", "%B %d, %Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(d.strip(), fmt).date().isoformat()
        except ValueError:
            pass
    return d


def extract_text(path: str | Path) -> str:
    p = Path(path)
    if not p.is_file():
        raise UserError(f"no such file: {p}")
    if p.read_bytes()[:4] != b"%PDF":
        raise NotAnInvoiceError(f"not a PDF: {p.name}")
    with pdfplumber.open(p) as pdf:
        # Keep horizontally drawn glyphs only: drops the diagonal "Paid" watermark,
        # which otherwise splices letters into rows (e.g. NDC "581i60-...").
        pages = [pg.filter(_horizontal).extract_text() or "" for pg in pdf.pages]
    return "\n".join(pages)


def _horizontal(obj: dict) -> bool:
    if obj.get("object_type") != "char":
        return True
    m = obj.get("matrix")
    return m is None or (abs(m[1]) < 1e-6 and abs(m[2]) < 1e-6)


def parse_text(text: str) -> Invoice:
    invoice_id = _find(r"Invoice ID:\s*(\d+)", text)
    if not invoice_id or "Total Due" not in text:
        raise NotAnInvoiceError("no 'Invoice ID' / 'Total Due' found - not a Passport Health invoice")

    items: list[LineItem] = []
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith(_SUMMARY_LABELS):
            continue
        m = _LINE.match(line)
        if not m:
            continue
        items.append(
            LineItem(
                description=m["desc"].rstrip(" *").strip(),
                ndc=m["ndc"],
                cpt=_na(m["cpt"]),
                icd10=_na(m["icd"]),
                price=_money(m["price"]),
                qty=Decimal(m["qty"]),
                total=_money(m["total"]),
            )
        )

    total_due = _find(rf"Total Due\s+({MONEY})", text)
    if total_due is None:
        raise ParseError("Total Due not found")
    total = _money(total_due)

    paid_m = re.search(rf"Amount Paid(?:\s*-\s*(?P<method>[A-Za-z ]+?\s\d{{4}}))?\s+(?P<amt>{MONEY})", text)
    balance = _find(rf"Balance Due\s+({MONEY})", text)

    line_sum = sum((i.total for i in items), Decimal("0"))
    delta = line_sum - total
    checks = {
        "line_items_tie": abs(delta) <= Decimal("0.01"),
        "line_sum": float(line_sum),
        "delta": float(delta),
        "line_count": len(items),
    }
    if not items or not checks["line_items_tie"]:
        raise ParseError(f"line items sum {line_sum} != total due {total} (delta {delta}); layout may have changed")

    return Invoice(
        invoice_id=invoice_id,
        patient_id=_find(r"Patient ID:\s*(\d+)", text),
        date_of_service=_iso(_find(r"Date of Service:\s*([A-Za-z]{3,9} \d{1,2}, \d{4})", text)),
        clinic_npi=_find(r"Clinic NPI:\s*(\d{10})", text),
        line_items=items,
        total_due=total,
        amount_paid=_money(paid_m["amt"]) if paid_m else None,
        balance_due=_money(balance) if balance else None,
        payment_method=paid_m["method"].strip() if paid_m and paid_m["method"] else None,
        destinations=_find(r"Destinations:\s*(.+)", text),
        checks=checks,
    )


def parse_pdf(path: str | Path) -> Invoice:
    return parse_text(extract_text(path))
