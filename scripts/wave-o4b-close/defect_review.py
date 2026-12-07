"""Evidence-backed independent review, separating limits from defects.

This is not a release verdict: open critical defects are evaluated together
with the final PostgreSQL, UI, concurrency and preservation proofs by release.
"""

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4b-close-20261204"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cut", required=True)
    args = parser.parse_args()
    assert args.cut.replace("-", "").isalnum()
    target = QA / "defects" / args.cut / "independent-review.json"
    target.parent.mkdir(parents=True, exist_ok=False)
    old = json.loads((ROOT / "outputs/.qa/wave-o4b-20261129/project-14/preservation-before.json").read_text("utf-8"))
    current = json.loads((QA / "preservation/project14-before.json").read_text("utf-8"))
    assert old["observation"]["legacy_project14"] is None
    assert old["observation"]["canonical_project14"]["id"] == 14
    assert current["project14_exists"] is False and current["canonical_workspace14_exists"] is True
    paths = list((ROOT / "backend/app/modules/maintenance_management").glob("*.py"))
    paths += [ROOT / "scripts/wave-o4b/configure_access.py", ROOT / "scripts/wave-o4b/record_guard.sql"]
    proof = {
        "observed_at_utc": datetime.now(UTC).isoformat(),
        "review_type": "Independent static/runtime inventory and migration/preservation review; not a test-count inference",
        "reviewed_source_sha256": {path.relative_to(ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                                   for path in paths},
        "confirmed_findings": [{
            "id": "O4BC-AUD-001", "kind": "DOCUMENTATION_DEFECT", "severity": "S3",
            "cause": "The previous Word report described ID 14 as absent without clearly separating legacy projects.id from enterprise_workspaces.id.",
            "impact": "Misleading scope of preservation evidence; no data corruption or cross-workspace command was observed.",
            "correction": "Keep the original report unchanged. The closeout must say legacy Project 14 is absent, while canonical workspace 14 exists and is observed read-only separately.",
            "status": "REQUIRES_CLOSEOUT_TEXT_VERIFICATION",
            "evidence": ["outputs/.qa/wave-o4b-20261129/project-14/preservation-before.json",
                         "outputs/.qa/wave-o4b-close-20261204/preservation/project14-before.json"],
            "test": "Compare legacy_project14 and canonical_project14 independently before and after the closeout.",
        }],
        "limitations_not_reclassified_as_defects": [
            {"id": "O4B-L01", "scope": "FOUNDATION_LIMIT", "limitation": "A FAIL TaskExecution is immutable and prevents technical completion. The same task cannot be overwritten to PASS.",
             "disposition": "Retain the failure evidence and prove the block; execution recovery/supersession remains separately authorized O4B.1."},
            {"id": "O4B-L02", "scope": "FOUNDATION_LIMIT", "limitation": "PM compliance counts explicitly generated due events and completed linked work, not all expired O4A templates.",
             "disposition": "Expose the cohort and denominator without claiming reliability certification or automatic recurrence."},
            {"id": "O4B-L03", "scope": "OUT_OF_SCOPE", "limitation": "Recurring plans, meter resets/replacements, automatic threshold work, Facility execution and advanced reliability are not included.",
             "disposition": "Do not implement or mark these capabilities PASS as part of O4B.CLOSE."},
        ],
        "reviewed_controls": [
            {"control": "Tenant/workspace and role authority", "static_result": "PRESENT", "owner": "dependencies.owner, service._project/_permission/_user; SQL FK scoping", "runtime_verification": "Required in the final negative suite"},
            {"control": "Immutable native authorities", "static_result": "NO_NATIVE_BUSINESS_WRITES_FOUND_IN_O4B_SERVICE", "owner": "O4B creates its twelve models plus shared SecurityEvent and idempotency ledger", "runtime_verification": "Native signatures and GET DML instrumentation required"},
            {"control": "Ordered workflow and SoD", "static_result": "PRESENT", "owner": "work_action, policy.next_work_status/assert_independent and SQL check constraints", "runtime_verification": "Full API and Chromium lifecycle required"},
            {"control": "Current CDE/foundation evidence", "static_result": "PRESENT", "owner": "_documents and _foundation_for_asset reuse canonical O4A providers; completion and service return re-resolve documents", "runtime_verification": "Stale CDE and O4A template negative cases required"},
            {"control": "Concurrent idempotency and ETag", "static_result": "PRESENT", "owner": "Existing tenant lock and actor/request-hashed ledger; If-Match checked before mutation", "runtime_verification": "Actual simultaneous commands and same-key conflict required"},
            {"control": "Explicit catalog provisioning", "static_result": "PRESENT", "owner": "configure_access.py requires organization-scoped role.manage and explicit apply; no user assignment/module activation", "runtime_verification": "Do not claim production activation or permission assignments from CLI help only"},
            {"control": "SQL fact and migration guards", "static_result": "PRESENT", "owner": "97 validated FKs, twelve triggers and twelve insert/update/delete ORM listener sets", "runtime_verification": "Real isolated migration round trip and populated refusal recorded separately"},
        ],
        "critical_defect_verdict": "DEFERRED_TO_FINAL_RELEASE_REVIEW",
        "zero_critical_defects_inferred_from_pass_count": False,
    }
    with target.open("x", encoding="utf-8") as stream:
        json.dump(proof, stream, ensure_ascii=False, indent=2)
    print(json.dumps({"path": str(target), "confirmed_findings": len(proof["confirmed_findings"]),
                      "critical_verdict": proof["critical_defect_verdict"]}))


if __name__ == "__main__":
    main()
