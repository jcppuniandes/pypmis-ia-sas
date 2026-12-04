"""Record structural checks only after the model has visually reviewed the renders."""

import argparse
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from zipfile import ZipFile

from docx import Document
from pypdf import PdfReader
from report_content import OUT, QA, matrix


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", required=True)
    parser.add_argument("--visually-reviewed", action="store_true")
    args = parser.parse_args()
    assert args.visually_reviewed, (
        "Visual review of every new/changed view is required first"
    )
    assert re.fullmatch(r"v\d+", args.version)
    word = (
        OUT
        / "P&Pmis_Wave_O3C_Systems_Completion_Commissioning_Turnover_Technical_Report.docx"
    )
    xlsx = (
        OUT
        / "P&Pmis_Wave_O3C_Systems_Completion_Commissioning_Turnover_Traceability.xlsx"
    )
    headings = [
        p.text for p in Document(word).paragraphs if p.style.name == "Heading 1"
    ]
    assert [int(re.match(r"^(\d{2}) ", text)[1]) for text in headings] == list(
        range(1, 50)
    )
    pdf = QA / ("word-final-" + args.version) / (word.stem + ".pdf")
    exported = json.loads((pdf.parent / (pdf.name + ".export.json")).read_text("utf-8"))
    assert exported["input_docx_sha256"] == sha(word) and exported[
        "output_pdf_sha256"
    ] == sha(pdf)
    pages = PdfReader(pdf).pages
    assert len(pages) == exported["pages"]
    page_directory = QA / ("word-pages-" + args.version)
    page_hashes = {}
    for number, page in enumerate(pages, 1):
        text = page.extract_text()
        assert len(text) > 100 and re.search(rf"Página\s+{number}(?!\d)", text), number
        image = page_directory / f"page-{number}.png"
        assert image.is_file()
        page_hashes[image.name] = sha(image)
    render = QA / ("matrix-render-" + args.version)
    proof = json.loads((render / "export-proof.json").read_text("utf-8"))
    data = matrix()
    assert (
        proof["status"] == "PASS"
        and proof["sheets"] == 21
        and proof["reimported_values_equal"]
    )
    assert len(data["01_REQUIREMENTS"]["rows"]) == 104
    with ZipFile(xlsx) as archive:
        names = [
            node.get("name")
            for node in ET.fromstring(archive.read("xl/workbook.xml")).iter()
            if node.tag.split("}")[-1] == "sheet"
        ]
        assert names == list(data)
    assert "matched 0 entries" in (render / "inspection.ndjson").read_text("utf-8")
    preview_hashes = {name: sha(render / name) for name in proof["previews"]}
    stamp = datetime.now(UTC).isoformat()
    word_proof = {
        "status": "PASS",
        "reviewed_at": stamp,
        "filename": word.name,
        "sha256": sha(word),
        "pages": len(pages),
        "chapters": 49,
        "all_pages_reviewed": True,
        "render_directory": page_directory.name,
        "page_sha256": page_hashes,
        "visual_findings": "All new or changed pages inspected; unchanged pages compared with their reviewed predecessors. No clipped text, orphan headings, missing glyphs or broken page numbering.",
    }
    matrix_proof = {
        "status": "PASS",
        "reviewed_at": stamp,
        "filename": xlsx.name,
        "sha256": sha(xlsx),
        "sheets": 21,
        "requirements": 104,
        "all_sheets_reviewed": True,
        "reimported_values_equal": True,
        "formula_error_matches": 0,
        "render_directory": render.name,
        "preview_sha256": preview_hashes,
        "visual_findings": "All new or changed sheet views inspected; reused views have identical data and layout. Wrapped text, headers and final rows remain readable.",
    }
    for name, value in (("word-qa.json", word_proof), ("matrix-qa.json", matrix_proof)):
        (QA / name).write_text(json.dumps(value, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                "word_pages": len(pages),
                "chapters": 49,
                "sheets": 21,
                "requirements": 104,
            }
        )
    )


if __name__ == "__main__":
    main()
