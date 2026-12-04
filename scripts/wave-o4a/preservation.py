"""Independent read-only Project 14 observation for the O4A increment."""

import argparse
import importlib.util
import json
import re
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "o4a_preservation_observer", ROOT / "scripts/wave-o2c/preservation.py"
)
observer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(observer)
observer.OUT = ROOT / "outputs/.qa/wave-o4a-20261124/project-14"
if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("before", "after"))
    parser.add_argument(
        "--cut",
        help="Additional immutable after-observation, never a replacement baseline",
    )
    args = parser.parse_args()
    if not args.cut:
        observer.main()
    else:
        assert args.phase == "after" and re.fullmatch(r"[A-Za-z0-9-]+", args.cut)
        before = json.loads(
            (observer.OUT / "preservation-before.json").read_text("utf-8")
        )
        result = observer.capture()
        assert result == before["observation"], (
            "Project14 changed; do not rebase the protected observation"
        )
        with (observer.OUT / ("preservation-after-" + args.cut + ".json")).open(
            "x", encoding="utf-8"
        ) as stream:
            json.dump(
                {
                    "observed_at_utc": datetime.now(UTC).isoformat(),
                    "read_only": True,
                    "observation": result,
                },
                stream,
                indent=2,
            )
        print(
            json.dumps(
                {
                    "status": "PASS",
                    "read_only": True,
                    "legacy_reference_checks": len(result["project14_references"]),
                    "canonical_reference_checks": len(
                        result["canonical_workspace14_references"]
                    ),
                }
            )
        )
