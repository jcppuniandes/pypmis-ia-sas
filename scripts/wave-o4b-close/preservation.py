"""Independent Project 14 observer for O4B.CLOSE; normal data is read-only."""

import argparse
import hashlib
import importlib.util
import json
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4b-close-20261204"


def capture():
    spec = importlib.util.spec_from_file_location("o4b_close_project_observer", ROOT / "scripts/wave-o2c/preservation.py")
    observer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(observer)
    return observer.capture()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("before", "after"))
    args = parser.parse_args()
    out = QA / "preservation"
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"project14-{args.phase}.json"
    assert not target.exists(), "Preserve previous observations"
    observation = capture()
    same = None
    if args.phase == "after":
        previous = json.loads((out / "project14-before.json").read_text("utf-8"))
        same = observation == previous["observation"]
        assert same, "Project 14 or its referencing catalog changed"
    baseline = json.loads((QA / "baseline.json").read_text("utf-8"))
    protected = baseline["protected_sha256"]
    changed = [name for name, expected in protected.items() if not (ROOT / name).is_file() or
               hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != expected]
    proof = {"status": "PASS" if not changed else "FAIL", "observed_at_utc": datetime.now(UTC).isoformat(),
             "database": "pypmis@127.0.0.1:5432", "read_only": True, "ordinary_database_mutated": False,
             "phase": args.phase, "observation": observation,
             "project14_exists": observation["legacy_project14"] is not None,
             "canonical_workspace14_exists": observation["canonical_project14"] is not None,
             "observation_matches_before": same, "protected_files": len(protected),
             "changed_protected_files": changed}
    with target.open("x", encoding="utf-8") as stream:
        json.dump(proof, stream, indent=2)
    assert not changed, "Protected historical source or evidence changed"
    print(json.dumps({key: value for key, value in proof.items() if key != "observation"}))


if __name__ == "__main__":
    main()
