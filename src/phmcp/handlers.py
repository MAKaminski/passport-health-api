"""Command handlers. One function per registry entry; CLI and MCP both call these."""
from __future__ import annotations

from datetime import date

from . import parser, portal, pricing
from .models import UserError


async def session_check() -> dict:
    """Confirm your browser holds a live Passport Health portal session."""
    return await portal.session_check()


async def invoices_list(since: str | None = None) -> list[dict]:
    """List invoices on your Passport Health portal (id + date). since: YYYY-MM-DD, optional."""
    try:
        d = date.fromisoformat(since) if since else None
    except ValueError as e:
        raise UserError(f"--since must be YYYY-MM-DD, got {since!r}") from e
    return [r.to_json() for r in await portal.list_invoices(d)]


async def invoices_get(invoice_id: str) -> dict:
    """Download one invoice PDF from the portal; return it parsed and rule-checked."""
    path = await portal.download_invoice(invoice_id)
    inv = parser.parse_pdf(path)
    out = inv.to_json()
    out["pdf_path"] = str(path)
    return out


async def invoices_parse(path: str) -> dict:
    """Parse a Passport Health invoice PDF already on disk (offline, no browser)."""
    return parser.parse_pdf(path).to_json()


async def pricing_lookup(item: str, clinic: str | None = None) -> dict:
    """Look up what a vaccine or service costs: Passport Health's public pages, else your own invoices. Never invents a price."""
    return pricing.lookup(item, clinic).to_json()
