"""Capture and recheck the released O3C authority before adding O4A."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4a-20261124"
PREVIOUS = ROOT / "outputs/.qa/wave-o3c-20261122"
OUT = ROOT / "outputs/wave-o3c-systems-completion-20261124"
MARKER = (
    "WAVE_O3C_SYSTEMS_COMPLETION_COMMISSIONING_TURNOVER_FOUNDATION_RELEASE_VALIDATED"
)
DEBT = [
    "O2C-S3-01",
    "O2C-S3-02",
    "O3A-S3-UI01",
    "O3A-S3-01",
    "O3C-S3-UI01",
    "O3C-S3-PERFORMANCE",
]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    release = json.loads((PREVIOUS / "release-decision.json").read_text("utf-8"))
    assert release["status"] == MARKER and release["open_S1"] == release["open_S2"] == 0
    assert release["stage"] == "final" and release["artifact_review_completed"] is True
    paths = [
        PREVIOUS / name
        for name in (
            "release-decision.json",
            "word-qa.json",
            "matrix-qa.json",
            "selected-evidence.json",
            "defects.json",
        )
    ]
    for name in ("word-qa.json", "matrix-qa.json"):
        proof = json.loads((PREVIOUS / name).read_text("utf-8"))
        artifact = OUT / proof["filename"]
        assert artifact.parent == OUT and digest(artifact) == proof["sha256"]
        paths.append(artifact)
    paths += list((ROOT / "backend/app/modules/systems_completion").glob("*.py"))
    paths += [
        p
        for p in (ROOT / "frontend/src/features/systems-completion").rglob("*")
        if p.is_file()
    ]
    paths += [ROOT / "frontend/src/App.tsx"]
    hashes = {str(path.relative_to(ROOT)): digest(path) for path in paths}
    target = QA / "o3c-baseline-preservation.json"
    if target.exists():
        before = json.loads(target.read_text("utf-8"))
        assert before["sha256"] == hashes, (
            "A released O3C authority or artifact changed"
        )
        print(json.dumps({"status": "PASS", "preserved_files": len(hashes)}))
        return
    QA.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf-8") as stream:
        json.dump(
            {
                "captured_at_utc": datetime.now(UTC).isoformat(),
                "status": "PASS",
                "entry_release": MARKER,
                "sha256": hashes,
                "inherited_debt": DEBT,
                "ordinary_database_opened": False,
            },
            stream,
            indent=2,
        )
    print(json.dumps({"status": "PASS", "preserved_files": len(hashes)}))


if __name__ == "__main__":
    main()
