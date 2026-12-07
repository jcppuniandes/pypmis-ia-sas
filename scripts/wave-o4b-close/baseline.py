"""Capture the O4B.CLOSE input and immutable prior evidence before work."""

import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4b-close-20261204"
PDF = Path("C:/Users/Ricardo/Documents/P&P/P&Pmis Construction AI/Diseño/Operation Processes/PPmis_Wave_O4B_CLOSE_Prompt_Codex.pdf")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    from pypdf import PdfReader
    import pypdfium2 as pdfium

    QA.mkdir(parents=True, exist_ok=False)
    prior = ROOT / "outputs/.qa/wave-o4b-20261129"
    protected = json.loads((prior / "baseline.json").read_text("utf-8"))["sha256"]
    paths = [ROOT / name for name in protected]
    paths += [p for p in prior.rglob("*") if p.is_file() and not
              any(part in {"runtime", "dist", "__pycache__"} for part in p.relative_to(prior).parts)]
    for directory in ("outputs/wave-o4b-maintenance-management-20261129", "outputs/wave-o4a-asset-information-20261127",
                      "outputs/wave-o3c-systems-completion-20261124"):
        paths += [p for p in (ROOT / directory).rglob("*") if p.is_file()]
    baseline = {"captured_at_utc": datetime.now(UTC).isoformat(), "base_commit": subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "checkout_status": subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=normal"],
                                                  cwd=ROOT, text=True),
        "source": str(PDF), "source_sha256": sha(PDF),
        "protected_sha256": {p.relative_to(ROOT).as_posix(): sha(p) for p in sorted(set(paths))},
        "prior_source_matches_original_o4b_baseline": all(sha(ROOT / p) == value for p, value in protected.items())}
    (QA / "baseline.json").write_text(json.dumps(baseline, indent=2), encoding="utf-8")
    reader = PdfReader(PDF)
    (QA / "specification.json").write_text(json.dumps({"source": str(PDF), "sha256": sha(PDF),
        "pages": [p.extract_text() for p in reader.pages]}, ensure_ascii=False, indent=2), encoding="utf-8")
    doc = pdfium.PdfDocument(str(PDF))
    for number, page in enumerate(doc, 1):
        page.render(scale=1.6).to_pil().save(QA / f"source-{number}.png")
    print(json.dumps({"protected_files": len(baseline["protected_sha256"]), "pages": len(reader.pages),
                      "base_commit": baseline["base_commit"], "prior_source_preserved": baseline["prior_source_matches_original_o4b_baseline"]}))


if __name__ == "__main__":
    main()
