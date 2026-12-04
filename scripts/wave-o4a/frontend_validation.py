"""Capture stable TypeScript, UI tests, lint, format and production-bundle checks."""

import argparse
import hashlib
import json
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
QA = ROOT / "outputs/.qa/wave-o4a-20261124"
SCOPED = ["src/features/asset-information", "src/components/AdminConfigurationView.tsx",
          "src/features/workspace-context/WorkspaceOperationalPage.tsx", "src/views/LoginView.tsx",
          "src/views/LoginView.test.tsx", "src/api/auth.ts", "src/features/progress-foundation/Fields.tsx",
          "src/features/progress-foundation/Fields.test.tsx"]


def snapshot():
    return {str(path.relative_to(FRONTEND)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (FRONTEND / "src").rglob("*") if path.is_file()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--node", required=True)
    parser.add_argument("--cut", required=True)
    args = parser.parse_args()
    node = Path(args.node).resolve()
    assert node.is_file() and node.name.lower() == "node.exe"
    assert Path(args.cut).name == args.cut and args.cut not in {".", "..", ""}
    target = QA / args.cut
    target.mkdir(parents=True, exist_ok=False)
    before = snapshot()
    (target / "source-before.json").write_text(json.dumps(before, indent=2), encoding="utf-8")
    tests = ["src/features/asset-information/assetInformation.test.tsx",
             "src/features/workspace-context/WorkspaceOperationalPage.test.tsx", "src/views/LoginView.test.tsx",
             "src/features/progress-foundation/Fields.test.tsx", "src/features/systems-completion"]
    commands = [
        ("typescript", ["node_modules/typescript/bin/tsc", "--noEmit"]),
        ("unit", ["node_modules/vitest/vitest.mjs", "run", *tests, "--reporter=json",
                  f"--outputFile={target / 'unit.json'}"]),
        ("eslint", ["node_modules/eslint/bin/eslint.js", *SCOPED, "--max-warnings=0"]),
        ("prettier", ["node_modules/prettier/bin/prettier.cjs", "--check", *SCOPED]),
        ("build", ["node_modules/vite/bin/vite.js", "build", "--outDir", str(target / "dist")]),
    ]
    results = []
    env = os.environ | {"PATH": str(node.parent) + os.pathsep + os.environ.get("PATH", "")}
    for name, command in commands:
        started = datetime.now(UTC).isoformat()
        done = subprocess.run([str(node), *command], cwd=FRONTEND, env=env, text=True, capture_output=True, check=False)
        (target / f"{name}.log").write_text(done.stdout + done.stderr, encoding="utf-8")
        results.append({"check": name, "exit_code": done.returncode, "started_at": started,
                        "finished_at": datetime.now(UTC).isoformat()})
        print(json.dumps(results[-1]), flush=True)
    after = snapshot()
    unit = json.loads((target / "unit.json").read_text("utf-8")) if (target / "unit.json").exists() else {}
    proof = {"status": "PASS" if before == after and all(row["exit_code"] == 0 for row in results) else "FAIL",
             "source_unchanged": before == after, "source_sha256": after, "checks": results,
             "unit_counts": {key: unit.get(key) for key in ("numTotalTests", "numPassedTests", "numFailedTests",
                                                            "numPendingTests")}}
    (target / "result.json").write_text(json.dumps(proof, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in proof.items() if key != "source_sha256"}), flush=True)
    if proof["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
