"""Exporta el documento académico Markdown a PDF A4 sin alterar su fuente.

Uso: python scripts/generar_documento_tecnico.py
Requiere reportlab (herramienta de generación, no dependencia de la app).
"""
from html import escape
from pathlib import Path
import re

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs/documento_tecnico_entrega2.md"
OUTPUT = ROOT / "docs/documento_tecnico_entrega2.pdf"


def font_name():
    for name, path in (
        ("ArialUnicode", "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"),
        ("DejaVu", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    ):
        if Path(path).is_file():
            pdfmetrics.registerFont(TTFont(name, path))
            return name
    return "Helvetica"


def format_text(text):
    return re.sub(r"`([^`]+)`", lambda m: '<font color="#245b73">' + m[1] + '</font>', escape(text))


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont(font_name(), 8)
    canvas.setFillColor(colors.HexColor("#245b73"))
    canvas.drawString(42, 30, "Gestión Eficiente de Estacionamientos · Entrega 2")
    canvas.drawRightString(A4[0] - 42, 30, str(doc.page))
    canvas.restoreState()


def export():
    font = font_name()
    base = getSampleStyleSheet()
    styles = {
        "body": ParagraphStyle("body", parent=base["Normal"], fontName=font,
                                fontSize=8.6, leading=12.2, spaceAfter=5),
        "title": ParagraphStyle("title", parent=base["Title"], fontName=font,
                                 fontSize=16, leading=21, alignment=TA_CENTER, spaceAfter=9),
        "section": ParagraphStyle("section", parent=base["Heading2"], fontName=font,
                                   fontSize=11, leading=15, spaceBefore=10, spaceAfter=6,
                                   textColor=colors.HexColor("#245b73")),
        "cell": ParagraphStyle("cell", parent=base["Normal"], fontName=font,
                                fontSize=7.3, leading=10),
    }
    story = []
    lines = SOURCE.read_text(encoding="utf-8").splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if not line:
            i += 1
            continue
        if line.startswith("| "):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                    rows.append([Paragraph(format_text(c), styles["cell"]) for c in cells])
                i += 1
            table = Table(rows, colWidths=[75, 201, 235], repeatRows=1, hAlign="LEFT")
            table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e9f2f5")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.HexColor("#245b73")),
            ]))
            story.extend([table, Spacer(1, 8)])
            continue
        if line.startswith("# "):
            story.append(Paragraph(format_text(line[2:]), styles["title"]))
        elif line.startswith("## "):
            story.append(Paragraph(format_text(line[3:]), styles["section"]))
        elif line.startswith("- "):
            story.append(Paragraph("• " + format_text(line[2:]), styles["body"]))
        else:
            story.append(Paragraph(format_text(line), styles["body"]))
        i += 1
    doc = SimpleDocTemplate(str(OUTPUT), pagesize=A4, leftMargin=42,
                            rightMargin=42, topMargin=42, bottomMargin=48)
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    pages = doc.page
    if pages > 4:
        raise SystemExit(f"PDF excede el máximo académico: {pages} páginas")
    print(f"{OUTPUT}: {pages} páginas A4")


if __name__ == "__main__":
    export()
