"""Supplemental real-PG decision check: READY cannot authorize backdating.

Run only after other O4A writers stop: upstream facts are reused by immutable
checkpoint, but the candidate, technical adoption and assessment are authored
afresh through real APIs. No main application/test source is edited or rebased.
"""

import argparse
import hashlib
import json
import os
import sys
import traceback
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from backend_validation import snapshot

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4a-20261124"


def instant(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return (
        parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cut", required=True)
    parser.add_argument("--native-fixture", required=True)
    args = parser.parse_args()
    assert Path(args.cut).name == args.cut and args.cut not in {"", ".", ".."}
    assert Path(args.native_fixture).name == args.native_fixture
    target = QA / args.cut
    target.mkdir(parents=True, exist_ok=False)
    os.environ.update(
        DATABASE_URL="postgresql+psycopg://o4a:o4a@127.0.0.1:5571/o4a",
        PYPMIS_TEST_DATABASE_URL="postgresql+psycopg://o4a:o4a@127.0.0.1:5571/o4a",
        PYPMIS_O4A_FIXTURE="disposable-only",
        PYPMIS_O4A_REUSE_NATIVE=args.native_fixture,
        AUTO_CREATE_SCHEMA="false",
        SEED_DEMO_DATA="false",
        RATE_LIMIT_ENABLED="false",
        DOCUMENT_STORAGE_PATH=str(QA / "document-storage"),
    )
    sys.path.insert(0, str(ROOT / "backend"))
    from app.database.session import SessionLocal
    from app.main import app
    from fastapi.testclient import TestClient
    from tests.asset_information_release_fixture import (
        REASON,
        call,
        command,
        detail,
        native_signatures,
        prepare_asset,
        setup,
    )

    before = snapshot()
    own_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    result = {
        "status": "FAIL",
        "database": "isolated-loopback5571/o4a",
        "ordinary_database_used": False,
        "validation_script_sha256": own_sha,
        "source_sha256": before,
        "started_at": datetime.now(UTC).isoformat(),
        "actual_historical_activation_request": False,
        "native_fixture_sha256": hashlib.sha256(
            (QA / "native-fixtures" / args.native_fixture).read_bytes()
        ).hexdigest(),
    }
    try:
        with SessionLocal() as db, TestClient(app) as client:
            f = setup(db, client)
            prepare_asset(f, "TEMP-" + uuid4().hex[:10])
            candidate = detail(f, "candidates", f.asset_candidate["id"])
            assessed = command(
                f, f"/readiness/ASSET/{candidate['id']}", version=candidate["version"]
            )
            assert assessed["state"] == "READY", assessed
            validated_at, assessment_created_at = (
                instant(candidate["validated_at"]),
                instant(assessed["created_at"]),
            )
            assert validated_at < assessment_created_at
            effective_at = validated_at + (assessment_created_at - validated_at) / 2
            assert (
                validated_at <= effective_at < assessment_created_at < datetime.now(UTC)
            )
            assets_before = call(f, "GET", "/assets")
            assert assets_before.status_code == 200
            response = call(
                f,
                "POST",
                f"/candidates/{candidate['id']}/activate",
                actor="asset_approver",
                payload=REASON
                | {
                    "assessment_id": assessed["id"],
                    "effective_at": effective_at.isoformat(),
                },
                version=candidate["version"],
            )
            result["actual_historical_activation_request"] = True
            result["response"] = {
                "status": response.status_code,
                "body": response.json(),
            }
            assert response.status_code == 422, response.text
            assert (
                response.json()["detail"]["code"]
                == "ASSET_ACTIVATION_CANNOT_BACKDATE_APPROVAL"
            ), response.text
            assert call(f, "GET", "/assets").json() == assets_before.json()
            assert detail(f, "candidates", candidate["id"]) == candidate
            assert native_signatures(f) == f.asset_native_before
            result.update(
                status="PASS",
                tenant_id=f.tenant_id,
                workspace_id=f.project_workspace_id,
                project_14_used=False,
                candidate_id=candidate["id"],
                assessment_id=assessed["id"],
                candidate_pin={
                    key: candidate[key]
                    for key in ("id", "version", "source_hash", "validated_at")
                },
                assessment_pin={
                    key: assessed[key]
                    for key in (
                        "id",
                        "version",
                        "source_hash",
                        "evidence_hash",
                        "observed_at",
                    )
                },
                decision_actor_id=f.users["asset_approver"].id,
                current_assessment_state="READY",
                candidate_validated_at=validated_at.isoformat(),
                proposed_effective_at=effective_at.isoformat(),
                assessment_created_at=assessment_created_at.isoformat(),
                late_evidence="Persisted readiness assessment",
                no_automatic_activation=True,
                candidate_unchanged=True,
                native_unchanged=True,
                native_before=f.asset_native_before,
                native_after=native_signatures(f),
                commands=f.asset_http,
                boundary="This checks actual backdating before a later assessment; it is not relabelled future-GET rejection.",
            )
    except Exception as error:  # noqa: BLE001 - persist a failed validation, then exit nonzero
        result["error"] = f"{type(error).__name__}: {error}"
        (target / "failure.log").write_text(traceback.format_exc(), encoding="utf-8")
    after = snapshot()
    result["source_unchanged"] = (
        before == after
        and own_sha == hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    )
    if not result["source_unchanged"]:
        result["status"] = "FAIL"
    result["finished_at"] = datetime.now(UTC).isoformat()
    (target / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                key: result.get(key)
                for key in (
                    "status",
                    "actual_historical_activation_request",
                    "source_unchanged",
                    "response",
                    "error",
                )
            }
        )
    )
    if result["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
