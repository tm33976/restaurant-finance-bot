"""PDF and Word copies of an answer already computed."""

from __future__ import annotations

import os
from pathlib import Path

from docx import Document
from docx.shared import Pt
from fpdf import FPDF

from namma.engine import Answer

ROOT = Path(__file__).resolve().parent.parent
EXPORTS = ROOT / "exports"


def _plain(text: str, ascii_money: bool) -> str:
    text = text.replace("—", "-").replace("–", "-").replace("→", "->")
    if ascii_money:
        text = text.replace("₹", "Rs ")
    return text


def _write(pdf: FPDF, font: str, size: int, height: int, text: str):
    pdf.set_x(pdf.l_margin)
    pdf.set_font(font, size=size)
    pdf.multi_cell(pdf.epw, height, text)
    pdf.ln(1)


def to_pdf(result: Answer) -> Path:
    EXPORTS.mkdir(exist_ok=True)
    path = EXPORTS / f"{result.id}.pdf"
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    font, ascii_money = _pick_font(pdf)

    def line(size, height, text):
        _write(pdf, font, size, height, _plain(text, ascii_money))

    line(16, 8, result.headline)
    if result.commentary:
        line(11, 6, result.commentary)
    for label, value in result.kpis:
        line(11, 6, f"{label}: {value}")
    if result.table:
        line(11, 6, result.table.caption)
        for row in result.table.rows:
            line(10, 6, "  |  ".join(str(cell) for cell in row))
    if result.notes:
        line(11, 6, "Notes")
        for note in result.notes:
            line(10, 6, f"- {note}")
    if result.sources:
        line(11, 6, "Where this comes from")
        for source in result.sources:
            line(10, 6, f"- {source}")
    line(9, 5, f"Question: {result.question}")
    line(9, 5, "Namma Oota Kitchens. Computed from the workbook when asked, not a stored report.")
    pdf.output(str(path))
    return path


def _pick_font(pdf: FPDF) -> tuple[str, bool]:
    for candidate in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\calibri.ttf",
        r"C:\Windows\Fonts\arial.ttf",
    ):
        if os.path.exists(candidate):
            pdf.add_font("Body", "", candidate)
            return "Body", False
    return "Helvetica", True


def to_docx(result: Answer) -> Path:
    EXPORTS.mkdir(exist_ok=True)
    path = EXPORTS / f"{result.id}.docx"
    document = Document()
    document.add_heading("Namma Oota", level=2)
    heading = document.add_paragraph()
    run = heading.add_run(result.headline)
    run.bold = True
    run.font.size = Pt(14)
    if result.commentary:
        document.add_paragraph(result.commentary)
    for label, value in result.kpis:
        document.add_paragraph(f"{label}: {value}")
    if result.table:
        document.add_paragraph(result.table.caption)
        table = document.add_table(rows=1, cols=len(result.table.columns))
        table.style = "Table Grid"
        for index, column in enumerate(result.table.columns):
            table.rows[0].cells[index].text = column
        for row in result.table.rows:
            cells = table.add_row().cells
            for index, value in enumerate(row):
                cells[index].text = str(value)
    if result.notes:
        document.add_heading("Notes", level=3)
        for note in result.notes:
            document.add_paragraph(note, style="List Bullet")
    if result.sources:
        document.add_heading("Where this comes from", level=3)
        for source in result.sources:
            document.add_paragraph(source, style="List Bullet")
    document.add_paragraph(f"Question: {result.question}")
    document.add_paragraph("Computed from the workbook when the question was asked.")
    document.save(path)
    return path
