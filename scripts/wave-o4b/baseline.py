"""Read-only source capture and PDF rendering before the O4B increment."""

import hashlib
import json
import subprocess
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4b-20261129"
SOURCE = Path("C:/Users/Ricardo/Documents/P&P/P&Pmis Construction AI/Diseño/Operation Processes/P&Pmis_Wave_O4A_Validation_Next_Step_O4B.pdf")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    QA.mkdir(parents=True, exist_ok=True)
    target = QA / "baseline.json"
    assert not target.exists(), "Preserve the original source baseline"
    paths = []
    for directory in ("backend/app/modules/asset_information", "backend/app/modules/systems_completion", "frontend/src/features/asset-information"):
        paths.extend(p for p in (ROOT / directory).rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    paths.extend(ROOT / p for p in ("frontend/src/App.tsx", "backend/alembic/versions/20261124_0083_asset_information.py", "backend/alembic/versions/20261124_0083_asset_information.sql"))
    target.write_text(json.dumps({"sha256": {p.relative_to(ROOT).as_posix(): digest(p) for p in sorted(paths)}, "source_sha256": digest(SOURCE)}, indent=2), encoding="utf-8")
    reader = PdfReader(SOURCE)
    (QA / "specification.json").write_text(json.dumps({"source": str(SOURCE), "sha256": digest(SOURCE), "pages": [p.extract_text() for p in reader.pages]}, ensure_ascii=False, indent=2), encoding="utf-8")
    subprocess.run(["pdftoppm", "-scale-to", "1600", "-png", str(SOURCE), str(QA / "source")], check=True)
    print(json.dumps({"preserved_files": len(paths), "source_pages": len(reader.pages)}))


if __name__ == "__main__":
    main()
