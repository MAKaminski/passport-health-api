"""Data contracts. One shape per thing; CLI --json and MCP tools return exactly these."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from decimal import Decimal


class PhmcpError(Exception):
    exit_code = 2


class UserError(PhmcpError):
    """Bad input from the caller -> exit 1."""
    exit_code = 1


class UpstreamError(PhmcpError):
    """Browser/portal unreachable, signed out, unexpected response -> exit 2."""
    exit_code = 2


class NotAnInvoiceError(UserError):
    """The PDF is not a Passport Health invoice (e.g. a vaccine record)."""


class ParseError(PhmcpError):
    """Invoice parsed but failed its rule check (line items do not tie to total)."""
    exit_code = 2


@dataclass
class LineItem:
    description: str
    ndc: str | None
    cpt: str | None
    icd10: str | None
    price: Decimal
    qty: Decimal
    total: Decimal


@dataclass
class Invoice:
    invoice_id: str
    patient_id: str | None
    date_of_service: str | None  # ISO YYYY-MM-DD
    clinic_npi: str | None
    line_items: list[LineItem]
    total_due: Decimal
    amount_paid: Decimal | None
    balance_due: Decimal | None
    payment_method: str | None  # e.g. "Visa 1234" (last four only)
    destinations: str | None
    checks: dict[str, object] = field(default_factory=dict)

    def to_json(self) -> dict:
        return _jsonable(asdict(self))


@dataclass
class InvoiceRef:
    invoice_id: str
    date: str  # ISO

    def to_json(self) -> dict:
        return asdict(self)


def _jsonable(o):
    if isinstance(o, Decimal):
        return float(o)
    if isinstance(o, dict):
        return {k: _jsonable(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_jsonable(v) for v in o]
    return o
