"""Create the 49-chapter Word report and the traceability workbook source."""

import importlib.util
import json

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from report_content import (
    AUTHORITY,
    DATE,
    MARKER,
    OUT,
    QA,
    ROOT,
    WORKFLOWS,
    domain_rows,
    matrix,
    proof,
    read,
    sections,
    tests,
)


def table_helpers():
    spec = importlib.util.spec_from_file_location(
        "o3c_existing_word_tables", ROOT / "scripts/wave-o2c/build_report.py"
    )
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    return helper


def report_table(helper, document, headers, rows, widths):
    helper.table(document, headers, rows, widths)
    item = document.tables[-1]
    header_properties = item.rows[0]._tr.get_or_add_trPr()
    if header_properties.find(qn("w:tblHeader")) is None:
        header_properties.append(OxmlElement("w:tblHeader"))
    for index, row in enumerate(item.rows):
        properties = row._tr.get_or_add_trPr()
        properties.append(OxmlElement("w:cantSplit"))
        for cell in row.cells:
            for paragraph in cell.paragraphs:
                paragraph.paragraph_format.keep_with_next = index == 0
                paragraph.paragraph_format.keep_together = True


def word_state(value):
    return {
        "CORREGIDO_VALIDADO": "Corregido y validado",
        "MEJORADO_VALIDADO_LOCAL_SIN_SLA": "Mejora local validada sin SLA",
    }.get(value, value.replace("_", " "))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    doc = Document()
    doc.core_properties.title = "Systems Completion, Commissioning y Turnover O3C"
    doc.core_properties.subject = "Informe técnico de implementación y validación"
    doc.core_properties.author = "P&Pmis Construction AI"
    for name in ("Normal", "Title", "Subtitle", "Heading 1", "Heading 2", "Heading 3"):
        style = doc.styles[name]
        style.font.name = "Aptos"
        style.font.color.rgb = RGBColor(0, 0, 0)
        for border in list(style.element.findall(".//" + qn("w:pBdr"))):
            border.getparent().remove(border)
    normal = doc.styles["Normal"]
    normal.font.size = Pt(11)
    normal.paragraph_format.space_after = Pt(7)
    normal.paragraph_format.line_spacing = 1.08
    doc.styles["Heading 1"].font.size = Pt(14)
    section = doc.sections[0]
    section.page_width, section.page_height = Inches(8.5), Inches(11)
    section.top_margin = section.bottom_margin = Inches(0.7)
    section.left_margin = section.right_margin = Inches(0.85)
    footer = section.footer.paragraphs[0]
    footer.style = doc.styles["Normal"]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    footer.paragraph_format.right_indent = Inches(0.12)
    footer.paragraph_format.space_before = Pt(0)
    footer.paragraph_format.space_after = Pt(0)
    footer.paragraph_format.line_spacing = 1
    prefix = footer.add_run("Página ")
    prefix.font.name, prefix.font.size = "Arial", Pt(9)
    run = footer.add_run()
    run.font.name, run.font.size = "Arial", Pt(9)
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instruction = OxmlElement("w:instrText")
    instruction.set(qn("xml:space"), "preserve")
    instruction.text = " PAGE "
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = "1"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    for element in (begin, instruction, separate, text, end):
        run._r.append(element)
    doc.add_paragraph("P&Pmis Construction AI")
    doc.add_paragraph("Systems Completion Commissioning y Turnover", style="Title")
    doc.add_paragraph(
        "Wave O3C Informe técnico de implementación y validación", style="Subtitle"
    )
    doc.add_paragraph(DATE)
    helper = table_helpers()
    for label, paragraphs in sections():
        heading = doc.add_heading(label, level=1)
        heading.paragraph_format.space_before = Pt(12)
        heading.paragraph_format.space_after = Pt(5)
        for paragraph in paragraphs:
            doc.add_paragraph(paragraph)
        number = int(label[:2])
        if number == 3:
            report_table(
                helper,
                doc,
                ["Entidad", "Tabla"],
                [[name, table] for name, table, _, _ in domain_rows()],
                [2.9, 3.9],
            )
        elif number == 4:
            report_table(
                helper,
                doc,
                ["Dominio", "Autoridad", "Límite de integración"],
                AUTHORITY,
                [1.2, 2.2, 3.4],
            )
        elif number == 11:
            report_table(
                helper,
                doc,
                ["Ciclo", "Transiciones y control"],
                [
                    [name, states + ". " + condition]
                    for name, states, condition in WORKFLOWS
                ],
                [1.7, 5.1],
            )
        elif number == 40:
            inventory = read("implementation-inventory.json")
            doc.add_paragraph(
                f"Inventario de rutas implementadas: {len(inventory.get('routes', []))}. La matriz adjunta contiene método y ruta para cada contrato expuesto, junto con su prueba y evidencia."
            )
        elif number == 42:
            report_table(
                helper,
                doc,
                ["Operación", "Revisión", "Tablas", "Triggers", "Estado"],
                [
                    [
                        row["direction"],
                        row["revision"],
                        row["owned_tables"],
                        row["guard_triggers"],
                        row["status"],
                    ]
                    for row in proof("migration").get("empty_round_trip", [])
                ],
                [1.3, 1.8, 1.1, 1.2, 1.4],
            )
        elif number == 43:
            report_table(
                helper,
                doc,
                ["Suite seleccionada", "Casos", "Fallos", "Omitidos"],
                [
                    [name, count, failed + errors, skipped]
                    for name, count, failed, errors, skipped, _ in tests()
                ],
                [3.8, 1, 1, 1],
            )
            evidence = proof("lifecycle")
            if evidence.get("identities"):
                report_table(
                    helper,
                    doc,
                    ["Hecho", "ID", "Versión", "Estado"],
                    [
                        [
                            name,
                            value["id"],
                            value.get("version", ""),
                            value.get("status", ""),
                        ]
                        for name, value in evidence["identities"].items()
                    ],
                    [3.8, 1, 1, 1],
                )
        elif number == 46:
            perf = proof("performance").get("reads", [])
            if perf:
                report_table(
                    helper,
                    doc,
                    ["Consulta", "Mediana ms", "Muestras"],
                    [
                        [
                            value["query"],
                            value["median_ms"],
                            len(value.get("ms", value.get("samples_ms", []))),
                        ]
                        for value in perf
                    ],
                    [3.8, 1.5, 1.5],
                )
        elif number == 48:
            defects = read("defects.json").get("defects", [])
            if defects:
                report_table(
                    helper,
                    doc,
                    ["ID", "Hallazgo", "Estado"],
                    [
                        [value["id"], value["description"], word_state(value["state"])]
                        for value in defects
                    ],
                    [1.2, 4.3, 1.3],
                )
        elif number == 49 and read("release-decision.json").get("status") == MARKER:
            marker = doc.add_paragraph()
            marker.add_run("Marcador de liberación\n").font.size = Pt(9)
            code = marker.add_run(MARKER)
            code.font.name, code.font.size = "Consolas", Pt(9)
    target = (
        OUT
        / "P&Pmis_Wave_O3C_Systems_Completion_Commissioning_Turnover_Technical_Report.docx"
    )
    assert sum(p.style.name == "Heading 1" for p in doc.paragraphs) == 49
    doc.save(target)
    (QA / "matrix-data.json").write_text(
        json.dumps(matrix(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            {"docx": str(target), "chapters": 49, "matrix_sheets": 21},
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
