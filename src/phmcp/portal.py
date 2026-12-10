"""MW.session.attach / MW.invoice.list / MW.invoice.get - drives YOUR signed-in browser.

Read-only. Never types or stores a password: you sign in yourself, this reuses that session
over the Chrome DevTools Protocol. The portal's signed PDF URL is never logged or returned.
"""
from __future__ import annotations

import os
import re
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlparse

from .models import InvoiceRef, UpstreamError, UserError

PORTAL = "https://mypassporthealth.com"
INVOICES_PATH = "/tabs/invoices"
ROW_RE = re.compile(r"([A-Z][a-z]{2} \d{1,2}, \d{4})\s*-\s*Invoice #(\d+)")
STORE = Path(os.environ.get("PHMCP_HOME", Path.home() / ".phmcp")) / "invoices"
TIMEOUT_MS = 15_000


def cdp_url() -> str:
    return os.environ.get("PHMCP_CDP_URL", "http://127.0.0.1:9222")


def parse_rows(text: str) -> list[InvoiceRef]:
    """Rule step: rendered invoice list text -> InvoiceRef[] (newest first, de-duplicated)."""
    seen: dict[str, InvoiceRef] = {}
    for d, inv in ROW_RE.findall(text):
        seen[inv] = InvoiceRef(invoice_id=inv, date=datetime.strptime(d, "%b %d, %Y").date().isoformat())
    return sorted(seen.values(), key=lambda r: (r.date, r.invoice_id), reverse=True)


async def _open(pw):
    try:
        browser = await pw.chromium.connect_over_cdp(cdp_url(), timeout=TIMEOUT_MS)
    except Exception as e:  # noqa: BLE001
        raise UpstreamError(
            f"cannot reach your browser at {cdp_url()} - start Brave with the phmcp profile "
            "(see README 'Launch'), sign in at https://mypassporthealth.com, then retry"
        ) from e
    if not browser.contexts:
        raise UpstreamError("browser has no open profile context")
    ctx = browser.contexts[0]
    page = await ctx.new_page()
    return ctx, page


async def _goto_invoices(page) -> None:
    await page.goto(PORTAL + INVOICES_PATH, wait_until="networkidle", timeout=TIMEOUT_MS)
    if "/login" in urlparse(page.url).path:
        raise UpstreamError("portal session expired - sign in at https://mypassporthealth.com, then retry")


async def session_check() -> dict:
    from playwright.async_api import async_playwright

    async with async_playwright() as pw:
        _, page = await _open(pw)
        try:
            await page.goto(PORTAL + INVOICES_PATH, wait_until="networkidle", timeout=TIMEOUT_MS)
            path = urlparse(page.url).path
            return {"ok": "/login" not in path, "path": path}
        finally:
            await page.close()


async def list_invoices(since: date | None = None) -> list[InvoiceRef]:
    from playwright.async_api import async_playwright

    async with async_playwright() as pw:
        _, page = await _open(pw)
        try:
            await _goto_invoices(page)
            try:
                await page.get_by_text(re.compile(r"Invoice #\d+")).first.wait_for(timeout=TIMEOUT_MS)
            except Exception:  # noqa: BLE001 - an account with no invoices
                return []
            rows = parse_rows(await page.inner_text("body"))
        finally:
            await page.close()
    if since:
        rows = [r for r in rows if r.date >= since.isoformat()]
    return rows


async def download_invoice(invoice_id: str) -> Path:
    from playwright.async_api import async_playwright

    if not invoice_id.isdigit():
        raise UserError(f"invoice id must be digits, got {invoice_id!r}")
    async with async_playwright() as pw:
        ctx, page = await _open(pw)
        try:
            await _goto_invoices(page)
            row = page.get_by_text(re.compile(rf"Invoice #{invoice_id}\b"))
            if await row.count() == 0:
                raise UserError(f"invoice #{invoice_id} not found on your portal")
            async with ctx.expect_page(timeout=TIMEOUT_MS) as popup_info:
                await row.first.click()
            popup = await popup_info.value
            await popup.wait_for_load_state("domcontentloaded")
            resp = await ctx.request.get(popup.url, timeout=TIMEOUT_MS)  # same session; URL not logged
            body = await resp.body()
            await popup.close()
        finally:
            await page.close()
    if not resp.ok or body[:4] != b"%PDF":
        raise UpstreamError(f"portal did not return a PDF for invoice #{invoice_id} (status {resp.status})")
    STORE.mkdir(parents=True, exist_ok=True)
    os.chmod(STORE.parent, 0o700)
    out = STORE / f"Invoice_{invoice_id}.pdf"
    out.write_bytes(body)
    os.chmod(out, 0o600)
    return out
