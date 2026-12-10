"""MW.pricing.lookup - Tier 0 rule steps only. No model call, never an invented price.

Input:  item (vaccine or service name), clinic (zip or name, optional).
Output: PriceQuote {item, price_usd, source, as_of, clinic, reason, matches}.

Order:
  1. Public page on passporthealthusa.com (no sign-in). Only a dollar figure inside the
     page's "cost" section counts. As of 2026-12-10 the US site publishes none
     ("contact your nearest clinic"), so this step normally finds nothing.
  2. Your own invoices: every PDF in ~/.phmcp/invoices, parsed with MW.invoice.parse.
     Newest matching line item wins; every match is listed.
  3. Otherwise price_usd = null with a reason.
"""
from __future__ import annotations

import html
import re
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import Callable

from . import parser
from .models import PhmcpError, UpstreamError, UserError

PUBLIC_BASE = "https://www.passporthealthusa.com/vaccinations/"
TIMEOUT_S = 10
SOURCE_PUBLIC = "passporthealthusa.com"
SOURCE_INVOICES = "your invoices"

Fetch = Callable[[str], "str | None"]  # returns HTML, None on 404; raises UpstreamError when unreachable


@dataclass
class PriceQuote:
    item: str
    price_usd: float | None
    source: str | None
    as_of: str | None  # ISO date
    clinic: str | None
    reason: str | None = None
    matches: list[dict] = field(default_factory=list)

    def to_json(self) -> dict:
        return asdict(self)


def _tokens(s: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", s.lower())


def _slug(item: str) -> str:
    base = item.split("(")[0]
    return "-".join(_tokens(base))


def fetch_public(url: str) -> str | None:
    req = urllib.request.Request(url, headers={"User-Agent": "phmcp/0.2 (+local, read-only)"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
            return r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise UpstreamError(f"{SOURCE_PUBLIC} returned HTTP {e.code}") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise UpstreamError(f"cannot reach {SOURCE_PUBLIC}: {e}") from e


_PRICE = re.compile(r"\$\s?(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)")


def public_price(page: str) -> float | None:
    """Rule: a dollar figure inside the 'How much does ... cost' section, else None."""
    text = html.unescape(re.sub(r"<[^>]+>", "\n", page))
    m = re.search(r"How Much Does[^\n]*Cost\??(.*?)(?:\n\s*(?:How|What|When|Where|Do|Is|Can)\b[^\n]{0,80}\?|\Z)",
                  text, re.S | re.I)
    if not m:
        return None
    p = _PRICE.search(m.group(1))
    return float(p.group(1).replace(",", "")) if p else None


def _matches(query: list[str], description: str) -> bool:
    desc = set(_tokens(description))
    return all(t in desc for t in query)


def invoice_matches(item: str, clinic: str | None, invoices_dir: Path) -> tuple[list[dict], int, int]:
    """Rule: parse each PDF, keep line items whose description holds every query token."""
    query = _tokens(item)
    found: list[dict] = []
    parsed = skipped = 0
    for pdf in sorted(invoices_dir.glob("*.pdf")):
        try:
            text = parser.extract_text(pdf)
            inv = parser.parse_text(text)
        except PhmcpError:
            skipped += 1
            continue
        parsed += 1
        if clinic and clinic.lower() not in text.lower():
            continue
        for li in inv.line_items:
            if li.price > 0 and _matches(query, li.description):
                found.append({
                    "invoice_id": inv.invoice_id,
                    "date_of_service": inv.date_of_service,
                    "description": li.description,
                    "cpt": li.cpt,
                    "price_usd": float(li.price),
                    "qty": float(li.qty),
                    "line_total_usd": float(li.total),
                    "clinic_npi": inv.clinic_npi,
                })
    found.sort(key=lambda m: m["date_of_service"] or "", reverse=True)
    return found, parsed, skipped


def lookup(item: str, clinic: str | None = None, invoices_dir: Path | None = None,
           fetch: Fetch = fetch_public) -> PriceQuote:
    item = (item or "").strip()
    if not item or not _tokens(item):
        raise UserError("item is required, e.g. 'typhoid' or 'office visit'")
    clinic = clinic.strip() if clinic and clinic.strip() else None
    if invoices_dir is None:
        from .portal import STORE
        invoices_dir = STORE

    # 1. public pricing page (rule)
    public_err: str | None = None
    url = PUBLIC_BASE + _slug(item) + "/"
    try:
        page = fetch(url)
        price = public_price(page) if page else None
        if price is not None:
            return PriceQuote(item, price, SOURCE_PUBLIC, date.today().isoformat(), clinic)
    except UpstreamError as e:
        public_err = str(e)

    # 2. your invoices (rule, MW.invoice.parse)
    has_invoices = invoices_dir.is_dir() and any(invoices_dir.glob("*.pdf"))
    if not has_invoices and public_err:
        raise UpstreamError(f"{public_err}; and no invoices in {invoices_dir}")
    public_note = public_err or f"{SOURCE_PUBLIC} publishes no price for this item"
    if not has_invoices:
        return PriceQuote(item, None, None, None, clinic,
                          reason=f"{public_note}; no invoice PDFs in {invoices_dir}")

    found, parsed, skipped = invoice_matches(item, clinic, invoices_dir)
    if not found:
        where = f" at clinic matching {clinic!r}" if clinic else ""
        extra = f" ({skipped} PDF(s) skipped: not a parseable invoice)" if skipped else ""
        return PriceQuote(item, None, None, None, clinic,
                          reason=f"{public_note}; no line item matching {item!r}{where} "
                                 f"in {parsed} invoice(s){extra}")
    best = found[0]
    return PriceQuote(
        item=best["description"],
        price_usd=best["price_usd"],
        source=SOURCE_INVOICES,
        as_of=best["date_of_service"],
        clinic=clinic or (f"NPI {best['clinic_npi']}" if best["clinic_npi"] else None),
        reason=None,
        matches=found,
    )
