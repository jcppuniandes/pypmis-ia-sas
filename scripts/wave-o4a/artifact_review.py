"""Bind structural and visual review to the exact O4A Word and XLSX files.

The switch is an attestation after inspecting every rendered page and sheet;
it never performs, substitutes or automatically infers that visual inspection.
"""

import argparse
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path
from zipfile import ZipFile

from docx import Document
from openpyxl import load_workbook
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4a-20261124"
OUT = ROOT / "outputs/wave-o4a-asset-information-20261127"
STEM = "P&Pmis_Wave_O4A_Asset_Information_Operations_Readiness_CMMS_Handover"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bounded(name):
    assert re.fullmatch(r"[A-Za-z0-9-]+", name), name
    return QA / name


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cut", required=True)
    parser.add_argument("--word-export", required=True)
    parser.add_argument("--word-pages", required=True)
    parser.add_argument("--matrix-render", required=True)
    parser.add_argument("--visually-reviewed", action="store_true")
    args = parser.parse_args()
    assert args.visually_reviewed, (
        "Inspect all rendered pages and sheet tiles before attesting"
    )
    target = bounded(args.cut)
    assert not target.exists(), "Keep earlier review proofs immutable"
    word, xlsx = (
        OUT / (STEM + "_Technical_Report.docx"),
        OUT / (STEM + "_Traceability.xlsx"),
    )
    headings = [
        p.text for p in Document(word).paragraphs if p.style.name == "Heading 1"
    ]
    assert [int(re.match(r"^(\d{2}) ", text)[1]) for text in headings] == list(
        range(1, 49)
    )
    pdf = bounded(args.word_export) / (word.stem + ".pdf")
    exported = json.loads((pdf.parent / (pdf.name + ".export.json")).read_text("utf-8"))
    assert exported["input_docx_sha256"] == digest(word)
    assert exported["output_pdf_sha256"] == digest(pdf)
    pages = PdfReader(pdf).pages
    assert len(pages) == exported["pages"]
    page_hashes = {}
    for number, page in enumerate(pages, 1):
        text = page.extract_text()
        assert len(text) > 80 and re.search(rf"Página\s+{number}(?!\d)", text), number
        image = bounded(args.word_pages) / f"page-{number}.png"
        assert image.is_file(), image
        page_hashes[str(image.relative_to(QA))] = digest(image)
    render = bounded(args.matrix_render)
    proof = json.loads((render / "export-proof.json").read_text("utf-8"))
    data = json.loads((render / "data.json").read_text("utf-8"))
    assert proof["status"] == "PASS" and proof["sheets"] == len(data) == 23
    assert proof["reimported_values_equal"] and proof["recalculated"]
    assert len(data["01_REQUIREMENTS"]["rows"]) == 100
    with ZipFile(xlsx) as archive:
        names = [
            n.get("name")
            for n in ET.fromstring(archive.read("xl/workbook.xml")).iter()
            if n.tag.split("}")[-1] == "sheet"
        ]
    assert names == list(data)
    # Re-check the native file, not just the previous renderer's assertion.
    # This prevents pairing an older preview cut with a same-named new workbook.
    xlsx_sha = digest(xlsx)
    native = load_workbook(xlsx, read_only=True, data_only=False)
    try:
        assert native.sheetnames == list(data)
        for name, sheet in data.items():
            actual = native[name]
            assert actual["A2"].value == sheet["title"], name
            assert [actual.cell(6, col).value for col in range(1, 8)] == sheet["headers"], name
            values = [list(row) for row in actual.iter_rows(
                min_row=7, max_row=len(sheet["rows"]) + 6,
                min_col=1, max_col=7, values_only=True)]
            assert values == sheet["rows"], name
    finally:
        native.close()
    assert digest(xlsx) == xlsx_sha, "Workbook changed during read-only verification"
    assert "matched 0 entries" in (render / "inspection.ndjson").read_text("utf-8")
    expected = {
        f"{name}-{start:03}.png"
        for name, sheet in data.items()
        for start in range(1, len(sheet["rows"]) + 7, 15)
    }
    assert set(proof["previews"]) == expected
    preview_hashes = {
        str((render / name).relative_to(QA)): digest(render / name)
        for name in sorted(expected)
    }
    value = {
        "status": "PASS",
        "reviewed_at": datetime.now(UTC).isoformat(),
        "all_pages_reviewed": True,
        "all_sheets_reviewed": True,
        "word": {
            "filename": word.name,
            "sha256": digest(word),
            "pages": len(pages),
            "chapters": 48,
            "render_sha256": page_hashes,
        },
        "matrix": {
            "filename": xlsx.name,
            "sha256": digest(xlsx),
            "sheets": 23,
            "requirements": 100,
            "reimported_values_equal": True,
            "current_native_values_equal_render_input": True,
            "formula_error_matches": 0,
            "render_sha256": preview_hashes,
        },
        "visual_findings": "Every page and sheet tile inspected; no clipped content, broken headers or page numbering.",
    }
    target.mkdir()
    (target / "result.json").write_text(json.dumps(value, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                "status": "PASS",
                "pages": len(pages),
                "sheets": len(data),
                "tiles": len(expected),
            }
        )
    )


if __name__ == "__main__":
    main()
