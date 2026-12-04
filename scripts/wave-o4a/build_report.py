"""Build the requested 48-section O4A Word report from selected evidence only."""

import argparse
import json
from pathlib import Path
from statistics import median

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from report_content import MARKER, chapters

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4a-20261124"
OUT = ROOT / "outputs/wave-o4a-asset-information-20261127"
FILENAME = "P&Pmis_Wave_O4A_Asset_Information_Operations_Readiness_CMMS_Handover_Technical_Report.docx"


def table(document, headers, records, widths):
    item = document.add_table(rows=1, cols=len(headers))
    item.autofit = False
    for index, width in enumerate(widths):
        item.columns[index].width = Inches(width)
    for index, values in enumerate([headers, *records]):
        row = item.rows[0] if index == 0 else item.add_row()
        props = row._tr.get_or_add_trPr()
        props.append(OxmlElement("w:cantSplit"))
        if index == 0:
            props.append(OxmlElement("w:tblHeader"))
        for column, value in enumerate(values):
            cell = row.cells[column]
            cell.width = Inches(widths[column])
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            cell.text = str(value)
            properties = cell._tc.get_or_add_tcPr()
            shading = OxmlElement("w:shd")
            shading.set(
                qn("w:fill"),
                "E4EAF0" if index == 0 else "F7F9FB" if index % 2 else "FFFFFF",
            )
            properties.append(shading)
            margins = OxmlElement("w:tcMar")
            for edge in ("top", "bottom", "left", "right"):
                side = OxmlElement("w:" + edge)
                side.set(qn("w:w"), "85")
                side.set(qn("w:type"), "dxa")
                margins.append(side)
            properties.append(margins)
            borders = OxmlElement("w:tcBorders")
            for edge in ("top", "bottom", "left", "right"):
                side = OxmlElement("w:" + edge)
                side.set(qn("w:val"), "single")
                side.set(qn("w:sz"), "4")
                side.set(qn("w:color"), "D9D9D9")
                borders.append(side)
            properties.append(borders)
            for paragraph in cell.paragraphs:
                paragraph.paragraph_format.space_after = Pt(2)
                paragraph.paragraph_format.keep_together = True
                paragraph.paragraph_format.keep_with_next = index == 0
                for run in paragraph.runs:
                    run.font.name, run.font.size = "Aptos", Pt(9.5)
                    run.font.color.rgb, run.bold = RGBColor(0, 0, 0), index == 0
    document.add_paragraph().paragraph_format.space_after = Pt(2)


def paragraph(document, text):
    if MARKER in text:
        before, after = text.split(MARKER, 1)
        if before.strip():
            document.add_paragraph(before.strip())
        code = document.add_paragraph().add_run(MARKER)
        code.font.name, code.font.size = "Consolas", Pt(9)
        if after.strip(" ."):
            document.add_paragraph(after.strip(" ."))
    else:
        document.add_paragraph(text)


def reported_failures(gate):
    counts = gate.get("counts", {})
    if all(type(counts.get(name)) is int for name in ("failures", "errors")):
        return counts["failures"] + counts["errors"]
    return "No informado"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--context", required=True)
    args = parser.parse_args()
    source = Path(args.context).resolve()
    assert source.is_relative_to(QA.resolve())
    context = json.loads(source.read_text("utf-8"))
    content = chapters(context)
    assert len(content) == 48
    inventory = json.loads((QA / "source-inventory.json").read_text("utf-8"))
    document = Document()
    document.core_properties.title = (
        "Información de activos y preparación operacional O4A"
    )
    document.core_properties.subject = "Informe técnico de implementación y validación"
    document.core_properties.author = "P&Pmis Construction AI"
    for name in ("Normal", "Title", "Subtitle", "Heading 1", "Heading 2", "Heading 3"):
        style = document.styles[name]
        style.font.name, style.font.color.rgb = "Aptos", RGBColor(0, 0, 0)
        for border in list(style.element.findall(".//" + qn("w:pBdr"))):
            border.getparent().remove(border)
    document.styles["Normal"].font.size = Pt(11)
    document.styles["Normal"].paragraph_format.space_after = Pt(7)
    document.styles["Normal"].paragraph_format.line_spacing = 1.08
    document.styles["Heading 1"].font.size = Pt(14)
    section = document.sections[0]
    section.page_width, section.page_height = Inches(8.5), Inches(11)
    section.top_margin = section.bottom_margin = Inches(0.7)
    section.left_margin = section.right_margin = Inches(0.85)
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    footer.paragraph_format.right_indent = Inches(0.12)
    footer.paragraph_format.space_after = Pt(0)
    prefix = footer.add_run("Página ")
    prefix.font.name, prefix.font.size = "Arial", Pt(9)
    page = footer.add_run()
    page.font.name, page.font.size = "Arial", Pt(9)
    begin, instruction, separate, value, end = [
        OxmlElement(tag)
        for tag in ("w:fldChar", "w:instrText", "w:fldChar", "w:t", "w:fldChar")
    ]
    begin.set(qn("w:fldCharType"), "begin")
    instruction.set(qn("xml:space"), "preserve")
    instruction.text = " PAGE "
    separate.set(qn("w:fldCharType"), "separate")
    value.text = "1"
    end.set(qn("w:fldCharType"), "end")
    for element in (begin, instruction, separate, value, end):
        page._r.append(element)
    document.add_paragraph("P&Pmis Construction AI")
    document.add_paragraph(
        "Información de activos y preparación operacional", style="Title"
    )
    document.add_paragraph(
        "O4A Informe técnico de implementación y validación", style="Subtitle"
    )
    document.add_paragraph(context["date"])
    for index, (heading, paragraphs) in enumerate(content, 1):
        title = document.add_heading(f"{index:02} {heading}", level=1)
        title.paragraph_format.space_before, title.paragraph_format.space_after = (
            Pt(12),
            Pt(5),
        )
        for text in paragraphs:
            paragraph(document, text)
        if index == 3:
            table(
                document,
                ["Entidad", "Tabla canónica"],
                [[row["entity"], row["table"]] for row in inventory["tables"]],
                [3.1, 3.7],
            )
        elif index == 42:
            table(
                document,
                ["Comprobación", "Estado", "Casos", "Fallos"],
                [
                    [
                        name,
                        gate.get("status", "PENDIENTE"),
                        gate.get("counts", {}).get("tests", "No aplica"),
                        reported_failures(gate),
                    ]
                    for name, gate in context.get("qa", {}).items()
                    if isinstance(gate, dict)
                ],
                [2.8, 1.6, 1.2, 1.2],
            )
        elif index == 45 and context.get("performance_reads"):
            table(
                document,
                ["Consulta", "Mediana ms", "Muestras", "Bytes mediana", "SQL mediana"],
                [
                    [
                        row["query"],
                        round(row["median_ms"], 2),
                        len(row.get("samples_ms", [])),
                        median(row["response_bytes"])
                        if row.get("response_bytes")
                        else "No informado",
                        median(row["sql_statements"])
                        if row.get("sql_statements")
                        else "No informado",
                    ]
                    for row in context["performance_reads"]
                ],
                [2.4, 1.1, 0.75, 1.3, 1.25],
            )
        elif index == 46 and context.get("technical_debt"):
            table(
                document,
                ["Identidad", "Estado", "Alcance pendiente"],
                [[row.get("id"), row.get("state"), row.get("description")]
                 for row in context["technical_debt"]],
                [1.9, 0.9, 4.0],
            )
    assert sum(item.style.name == "Heading 1" for item in document.paragraphs) == 48
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / FILENAME
    document.save(target)
    print(
        json.dumps(
            {
                "docx": str(target),
                "chapters": 48,
                "release_status": context.get("release", {}).get("status"),
            }
        )
    )


if __name__ == "__main__":
    main()
