"""Preserve the supplied O4A specification as 100 ordered, page-located clauses."""

import hashlib
import json
import re
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path(r"C:\Users\Ricardo\Documents\P&P\P&Pmis Construction AI\Diseño\Operation Processes\P&Pmis_Wave_O4A_Asset_Information_Operations_Readiness_CMMS_Handover_Foundation_Prompt_Codex.pdf")
OUTPUT = ROOT / "outputs/.qa/wave-o4a-20261124/specification.json"


def main():
    clauses, current = [], None
    reader = PdfReader(SOURCE)
    for page_number, page in enumerate(reader.pages, 1):
        for raw in page.extract_text().splitlines():
            line = raw.strip()
            if not line or line.startswith("P&Pmis Construction AI"):
                continue
            match = re.fullmatch(r"(\d{1,3})\.\s+(.+)", line)
            if match:
                current = {"id": int(match[1]), "title": match[2], "page": page_number, "lines": []}
                clauses.append(current)
            elif current:
                current["lines"].append(line)
    assert [item["id"] for item in clauses] == list(range(1, 101)), "Do not silently omit or merge requirements"
    data = {"source": SOURCE.name, "sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
            "pages": len(reader.pages), "requirements": clauses}
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(data, ensure_ascii=False, indent=2)
    if OUTPUT.exists():
        assert OUTPUT.read_text("utf-8") == encoded, "The specification changed; investigate instead of overwriting"
    else:
        OUTPUT.write_text(encoded, encoding="utf-8")
    print(json.dumps({"pages": len(reader.pages), "requirements": len(clauses), "source_sha256": data["sha256"]}))


if __name__ == "__main__":
    main()
