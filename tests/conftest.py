"""Synthetic fixtures only - invented patient, clinic and amounts. Never commit a real invoice."""
from __future__ import annotations

import pytest
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet

GRID = TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black), ("FONTSIZE", (0, 0), (-1, -1), 8)])
HDR = ["Description", "NDC", "CPT / HCPCS", "ICD-10", "Price", "Qty", "Total"]


def _watermark(canvas, _doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 72)
    canvas.setFillColor(colors.lightgrey)
    canvas.translate(300, 420)
    canvas.rotate(45)
    canvas.drawCentredString(0, 0, "Paid")
    canvas.restoreState()


def _invoice(path, invoice_id, rows, summary, paid_method="Visa 0000", destinations="Testland"):
    ss = getSampleStyleSheet()
    story = [
        Paragraph("Invoice", ss["Title"]),
        Table([[f"Invoice ID: {invoice_id}", "Location"], ["Patient ID: 1000001", "Example Travel Clinic"],
               ["First Name: Test", "1 Example St, Springfield ZZ 00000"], ["Last Name: Patient", "Clinic NPI: 1234567890"]]),
        Spacer(1, 8),
        Table([["Date of Service: Jan 05, 2026", "Tax ID: 00-0000000", "NPI: 0987654321", "Place of Service: 11"]], style=GRID),
        Spacer(1, 8),
        Table([HDR] + rows, style=GRID),
        Spacer(1, 8),
        Table([[f"Destinations: {destinations}"]], style=GRID),
        Spacer(1, 8),
        Paragraph("Invoice Summary", ss["Heading4"]),
        Table([[k, v] for k, v in summary] + [[f"Amount Paid - {paid_method}", summary[-1][1]], ["Balance Due", "$0.00"]], style=GRID),
    ]
    SimpleDocTemplate(str(path), pagesize=letter).build(story, onFirstPage=_watermark)
    return path


@pytest.fixture(scope="session")
def fixtures(tmp_path_factory):
    d = tmp_path_factory.mktemp("fx")
    golden = _invoice(
        d / "golden.pdf", "1000001",
        [["Office Visit - Individual", "", "99403", "Z71.84", "$100.00", "1.00", "$100.00"],
         ["Typhoid (Typhim Vi)", "49281-0790-51", "90691", "Z23", "$200.00", "1.00", "$200.00"]],
        [("Services", "$100.00"), ("Immunizations and Medication", "$200.00"), ("Total Due", "$300.00")],
    )
    edge = _invoice(
        d / "edge.pdf", "1000002",
        [["Friends and Family Discount", "", "", "", "-$50.00", "1.00", "-$50.00"],
         ["Medical History Online Completion Discount", "", "N/A", "N/A", "-$10.00", "1.00", "-$10.00"],
         ["Office Visit - Individual", "", "99403", "Z71.84", "$120.00", "1.00", "$120.00"],
         ["Rx ePrescription/Call In", "", "", "", "$0.00", "2.00", "$0.00"],
         ["Hep A/B (Twinrix) *", "58160-0815-52", "90636", "Z23", "$300.00", "3.00", "$900.00"]],
        [("Services", "$60.00"), ("Immunizations and Medication", "$900.00"), ("Total Due", "$960.00")],
        paid_method="Mastercard 4242",
    )
    broken = _invoice(
        d / "broken.pdf", "1000003",
        [["Office Visit - Individual", "", "99403", "Z71.84", "$100.00", "1.00", "$100.00"]],
        [("Services", "$100.00"), ("Total Due", "$999.00")],
    )
    record = d / "record.pdf"
    ss = getSampleStyleSheet()
    SimpleDocTemplate(str(record), pagesize=letter).build([
        Paragraph("Immunization Record", ss["Title"]),
        Table([["Vaccine", "Date", "Lot"], ["Typhoid", "Jan 05, 2026", "AB123"]], style=GRID),
    ])
    return {"golden": golden, "edge": edge, "broken": broken, "record": record, "dir": d}
