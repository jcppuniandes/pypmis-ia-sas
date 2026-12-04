"""Preserve the released O3B artifacts and inherited debt, without a CLOSE increment."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o3c-20261122"
PREVIOUS = ROOT / "outputs/.qa/wave-o3b-20261119"
ARTIFACTS = ROOT / "outputs/wave-o3b-quality-management-inspection-20261122"


def main():
    release = json.loads((PREVIOUS / "release-decision.json").read_text("utf-8"))
    assert release["status"] == "WAVE_O3B_QUALITY_MANAGEMENT_INSPECTION_FOUNDATION_RELEASE_VALIDATED"
    assert release["open_S1"] == release["open_S2"] == 0
    paths = [PREVIOUS / name for name in ("release-decision.json", "consumer-evidence.json", "consumer-performance.json", "word-qa.json", "matrix-qa.json")]
    paths += list(ARTIFACTS.glob("*.docx")) + list(ARTIFACTS.glob("*.xlsx"))
    hashes = {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
    target = QA / "o3b-baseline-preservation.json"
    if target.exists():
        assert json.loads(target.read_text("utf-8"))["sha256"] == hashes, "Released O3B evidence changed"
        print("O3B released artifacts and proof hashes remain unchanged")
        return
    proof = {"captured_at": datetime.now(UTC).isoformat(), "entry_commit": "cc71b3da5b0cba25ba146d4ea8eac8efb6f9612a", "released_o3b_marker": release["status"], "sha256": hashes, "inherited_debt": ["O2C-S3-01", "O2C-S3-02", "O3A-S3-UI01", "O3A-S3-01"], "o3b_close_created": False}
    QA.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf-8") as stream:
        json.dump(proof, stream, indent=2)
    print("Captured released O3B artifact hashes without changing them")


if __name__ == "__main__":
    main()
