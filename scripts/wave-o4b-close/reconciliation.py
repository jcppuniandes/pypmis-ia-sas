"""Reconcile the Dec 6 closeout with a complete, version-aware O4A rerun."""
import json
import subprocess
from pathlib import Path
from xml.etree import ElementTree as ET

from common import OUT, QA, ROOT, assert_freeze, sha

CUT = "reconciliation-final-1210"
RESULT = QA / "regression" / CUT
FREEZE = QA / "release" / CUT
DELIVERY = ROOT / "outputs/wave-o4b-revalidation-20261210"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def evaluate():
    current = assert_freeze(FREEZE / "freeze.json")
    prior = read(QA / "release/pagination-1206/freeze.json")
    before, after = prior["source_sha256"], current["source_sha256"]
    assert before.keys() == after.keys()
    changes = sorted(k for k in before if before[k] != after[k])
    assert changes == ["backend/tests/asset_information_api_assertions.py",
                       "backend/tests/asset_information_pg_assertions.py",
                       "backend/tests/test_asset_information_release.py"]
    assert current["published_profiles"] == prior["published_profiles"]
    assert current["alembic_head"] == prior["alembic_head"] == "20261129_0084"
    assert current["base_commit"] == subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    previous = read(QA / "release/delivery-verification.json")
    for name, digest in previous["deliverables"].items():
        assert sha(OUT / name) == digest, name
    matrix = read(QA / "release/matrix-close.json")
    for path, size, digest in matrix["EVIDENCE_MANIFEST"]["rows"]:
        p = QA / Path(path)
        assert p.stat().st_size == size and sha(p) == digest, path
    issues = [r[0] for r in matrix["DEFECTS"]["rows"] if r[5] != "Corregido"]
    assert issues == ["O4BC-REG-01"]
    retained = ["regression/policy-pagination-1206", "regression/o4a-policy-1206",
                "regression/native-policy-1206", "regression/frontend-pagination-1206",
                "regression/original-o4b-api-retest-1206","regression/native-api-pagination-1206",
                "postgres/pagination-1206","migration/candidate-1206","performance/pagination-1206"]
    for folder in retained:
        assert read(QA / folder / "result.json")["status"] == "PASS", folder
    for path in ["chromium/pagination-1206/browser-evidence.json","chromium/pagination-1206/persistence.json",
                 "preservation/project14-after.json","migration/candidate-1206/o4a-0083-guard.json"]:
        assert read(QA / path)["status"] == "PASS", path
    run = read(RESULT / "result.json")
    cases = list(ET.parse(RESULT / "junit.xml").iter("testcase"))
    passed = (run["status"] == "PASS" and run["source_unchanged"] is True
              and run["source_sha256"] == after and run["counts"] == dict(tests=16,failures=0,errors=0,skipped=0))
    passed = passed and len(cases)==16 and all(not any(c.find(t) is not None for t in ("failure","error","skipped")) for c in cases)
    life_file = RESULT / "o4a-api/lifecycle-evidence.json"
    life = read(life_file) if life_file.exists() else {}
    families = life.get("negative_families",[])
    passed = passed and life.get("native_unchanged") and life.get("project_14_used") is False and not life.get("fixture_reused")
    passed = passed and {r["family"] for r in families if r["status"]=="PASS" and r["evidence"]} == set(range(1,27))
    passed = passed and any(r["case"]=="asset_actor_has_no_work_order_authority" and r["status"]==403
                            and r["code"]=="MAINTENANCE_WORK_PREPARE_DENIED" for r in life["negative_cases"])
    verdict = "WAVE_O4B_MAINTENANCE_WORK_MANAGEMENT_FOUNDATION_RELEASE_VALIDATED" if passed else "WAVE_O4B_RELEASE_BLOCKED"
    proof = {"decision":verdict,"resolved":bool(passed),"base_commit":current["base_commit"],
             "baseline_commit":current["historical_baseline_commit"],"changed_test_files":changes,
             "counts":run["counts"],"started_at_utc":run["started_at_utc"],"finished_at_utc":run["finished_at_utc"],
             "negative_families_verified":sum(r["status"]=="PASS" for r in families),
             "native_unchanged":life.get("native_unchanged"),"tenant_id":life.get("tenant_id"),
             "carried_controls":retained,"source_files":len(after),"profile_count":len(current["published_profiles"]),
             "reused_historical_evidence_without_rerunning_chromium":True,
             "new_validation_tools":{p.relative_to(ROOT).as_posix():sha(p) for p in [
                 *sorted(Path(__file__).parent.glob("*reconciliation*")),Path(__file__).parent/"common.py",
                 ROOT/"scripts/wave-o4a/prepare_selection.py"] if p.is_file()},
             "chain":[
                 [p.relative_to(QA).as_posix(),p.stat().st_size,sha(p)] for p in
                 [FREEZE/"freeze.json",RESULT/"result.json",RESULT/"junit.xml",life_file] if p.exists()]}
    (FREEZE/"decision.json").write_text(json.dumps(proof,ensure_ascii=False,indent=2),encoding="utf-8")
    return proof


if __name__=="__main__":
    print(evaluate()["decision"])
