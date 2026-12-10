"""Write an invented sample invoice to examples/sample_invoice.pdf (gitignored).

Used by the demo, the README and the setup self-test. Every value is made up.
Usage: .venv/bin/python scripts/make_sample.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from conftest import _invoice  # noqa: E402

out = ROOT / "examples" / "sample_invoice.pdf"
out.parent.mkdir(exist_ok=True)
_invoice(
    out,
    "1000002",
    [
        ["Friends and Family Discount", "", "", "", "-$50.00", "1.00", "-$50.00"],
        ["Office Visit - Individual", "", "99403", "Z71.84", "$120.00", "1.00", "$120.00"],
        ["Typhoid (Typhim Vi)", "49281-0790-51", "90691", "Z23", "$200.00", "1.00", "$200.00"],
        ["Hep A/B (Twinrix) *", "58160-0815-52", "90636", "Z23", "$300.00", "3.00", "$900.00"],
    ],
    [("Services", "$70.00"), ("Immunizations and Medication", "$1,100.00"), ("Total Due", "$1,170.00")],
    paid_method="Visa 0000",
)
print(out)
