"""Repeat O4B, O4A and affected native regressions without historical QA writes."""

import argparse
import importlib.util
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path
from types import FunctionType

from common import (
    NODE,
    QA,
    ROOT,
    URL,
    assert_freeze,
    assert_isolated,
    protected,
    sources,
)


def native_inventory():
    path = ROOT / "scripts/wave-o3c/backend_validation.py"
    spec = importlib.util.spec_from_file_location("o4b_close_native_regression", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class EvidenceIsolation:
    def __init__(self, target):
        self.target = target

    def pytest_collection_modifyitems(self, items):
        fixture = sys.modules.get("tests.asset_information_release_fixture")
        if fixture:
            fixture.NATIVE_CACHE = self.target / "native-fixtures"
        for module in {item.module for item in items}:
            for name in ("QA", "QA_ROOT"):
                if hasattr(module, name):
                    target = self.target / module.__name__.rsplit(".", 1)[-1]
                    target.mkdir(parents=True, exist_ok=True)
                    setattr(module, name, target)
            if module.__name__.endswith("test_maintenance_management_release"):
                (module.QA / "retained").mkdir(parents=True, exist_ok=True)
                original = module.save_proof
                module.save_proof = FunctionType(original.__code__, original.__globals__ | {"QA": module.QA},
                                                 original.__name__, original.__defaults__, original.__closure__)


def child(suite, target):
    import pytest
    if suite == "policy":
        files = [str(p.relative_to(ROOT / "backend")) for p in (ROOT / "backend/tests").glob("test_maintenance_management*policy.py")]
    elif suite == "o4a-policy":
        files = [str(p.relative_to(ROOT / "backend")) for p in (ROOT / "backend/tests").glob("test_asset_information*policy.py")]
    elif suite == "native-policy":
        files = [f"tests/test_{name}.py" for name in native_inventory().POLICY]
    elif suite == "o4a-api":
        files = ["tests/test_asset_information_release.py"]
    elif suite == "o4b-api":
        files = ["tests/test_maintenance_management_release.py"]
    else:
        files = native_inventory().LEGACY
    return pytest.main(["-q", "-p", "no:cacheprovider", "-o", "addopts=", "--tb=short", *files,
                        f"--junitxml={target / 'junit.xml'}"], plugins=[EvidenceIsolation(target)])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("suite", choices=["policy", "o4a-policy", "native-policy", "o4a-api", "o4b-api", "native-api", "frontend"])
    parser.add_argument("--cut", required=True)
    parser.add_argument("--freeze", default="")
    parser.add_argument("--child", action="store_true")
    args = parser.parse_args()
    assert args.cut.replace("-", "").isalnum()
    target = QA / "regression" / args.cut
    if args.child:
        sys.path.insert(0, str(ROOT / "backend"))
        os.chdir(ROOT / "backend")
        raise SystemExit(child(args.suite, target))
    assert_isolated()
    if args.freeze:
        assert_freeze(args.freeze)
    target.mkdir(parents=True, exist_ok=False)
    if args.suite in ("o4a-api", "native-api"):
        for subdir in ("o4a-api", "o3c-api"):
            (target / subdir).mkdir()
    before = sources()
    started = datetime.now(UTC).isoformat()
    env = os.environ | {"DATABASE_URL": URL, "PYPMIS_TEST_DATABASE_URL": URL,
        "PYPMIS_O4A_FIXTURE": "disposable-only", "PYPMIS_O4B_FIXTURE": "disposable-only",
        "PYPMIS_O3C_FIXTURE": "disposable-only", "PYPMIS_O3B_FIXTURE": "disposable-only",
        "PYPMIS_O3A_FIXTURE": "disposable-only", "AUTO_CREATE_SCHEMA": "false", "SEED_DEMO_DATA": "false",
        "RATE_LIMIT_ENABLED": "false", "LOG_LEVEL": "WARNING", "O4A_CORE_CUT": str(target / "o4a-api"),
        "O3C_CORE_CUT": str(target / "o3c-api"), "DOCUMENT_STORAGE_PATH": str(target / "document-storage"),
        "PYPMIS_PYTEST_RUNTIME_DIR": str(target / "runtime"), "PATH": str(NODE.parent) + os.pathsep + os.environ.get("PATH", "")}
    env.pop("PYPMIS_O4A_REUSE_NATIVE", None)
    if args.suite == "o4b-api":
        env["O4B_CUT"] = "retained"
        env["DOCUMENT_STORAGE_PATH"] = str(ROOT / "outputs/.qa/wave-o4a-20261124/document-storage")
    if args.suite == "frontend":
        scope = ["src/features/maintenance-management", "src/features/workspace-context/WorkspaceOperationalPage.tsx"]
        commands = [
            ("typescript", [str(NODE), "node_modules/typescript/bin/tsc", "--noEmit"]),
            ("unit", [str(NODE), "node_modules/vitest/vitest.mjs", "run", "src/features/maintenance-management", "src/features/workspace-context/WorkspaceOperationalPage.test.tsx", "--reporter=junit", f"--outputFile={target / 'junit.xml'}"]),
            ("eslint", [str(NODE), "node_modules/eslint/bin/eslint.js", *scope, "--max-warnings=0"]),
            ("prettier", [str(NODE), "node_modules/prettier/bin/prettier.cjs", "--check", *scope]),
            ("build", [str(NODE), "node_modules/vite/bin/vite.js", "build", "--outDir", str(target / "dist")])]
        cwd = ROOT / "frontend"
    else:
        commands = [("pytest", [sys.executable, "-X", "utf8", str(Path(__file__).resolve()), args.suite, "--cut", args.cut, "--child"])]
        if args.suite == "policy":
            commands.append(("ruff", [sys.executable, "-m", "ruff", "check", "app", "tests"]))
        cwd = ROOT / "backend"
    checks = []
    for name, command in commands:
        with (target / (name + ".log")).open("x", encoding="utf-8") as output:
            run = subprocess.run(command, cwd=cwd, env=env, stdout=output, stderr=subprocess.STDOUT, check=False)
        checks.append({"check": name, "exit_code": run.returncode})
        print(checks[-1], flush=True)
    cases = list(ET.parse(target / "junit.xml").iter("testcase")) if (target / "junit.xml").exists() else []
    counts = {"tests": len(cases), **{key: sum(case.find(tag) is not None for case in cases)
        for key, tag in (("failures", "failure"), ("errors", "error"), ("skipped", "skipped"))}}
    unchanged = before == sources()
    result = {"status": "PASS" if cases and not any(counts[x] for x in ("failures", "errors", "skipped"))
              and all(c["exit_code"] == 0 for c in checks) and unchanged and not protected() else "FAIL",
              "suite": args.suite, "started_at_utc": started, "finished_at_utc": datetime.now(UTC).isoformat(),
              "checks": checks, "counts": counts, "source_unchanged": unchanged, "source_sha256": before,
              "protected_deltas": protected(), "freeze": args.freeze, "normal_database_mutated": False}
    (target / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print({k: v for k, v in result.items() if k != "source_sha256"}, flush=True)
    raise SystemExit(0 if result["status"] == "PASS" else 1)


if __name__ == "__main__":
    main()
