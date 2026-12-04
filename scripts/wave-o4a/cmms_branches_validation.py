"""Real-PG REJECTED/SUPERSEDED branches on separate synthetic CMMS packages.

The selected release asset and adopted package are read and preserved. Only new
probe packages are transitioned; no external CMMS request or native write occurs.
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cut", required=True)
    parser.add_argument("--lifecycle", required=True)
    parser.add_argument("--native-fixture", required=True)
    args = parser.parse_args()
    assert Path(args.cut).name == args.cut and args.cut not in {"", ".", ".."}
    assert Path(args.native_fixture).name == args.native_fixture
    source = (QA / args.lifecycle).resolve(strict=True)
    assert source.is_relative_to(QA.resolve())
    primary = json.loads((source.parent / "result.json").read_text("utf-8"))
    lifecycle = json.loads(source.read_text("utf-8"))
    before = snapshot()
    assert primary["status"] == "PASS" and primary["source_unchanged"] is True
    assert before == primary["source_sha256"], (
        "Primary source is not the current application/test source"
    )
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
        LOG_LEVEL="WARNING",
        DOCUMENT_STORAGE_PATH=str(QA / "document-storage"),
    )
    sys.path.insert(0, str(ROOT / "backend"))
    from app.database.session import SessionLocal
    from app.main import app
    from fastapi.testclient import TestClient
    from tests.asset_information_release_fixture import (
        call,
        command,
        detail,
        native_signatures,
        now,
        setup,
    )

    own_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    result = {
        "status": "FAIL",
        "source_sha256": before,
        "validation_script_sha256": own_sha,
        "primary_lifecycle_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "ordinary_database_used": False,
        "database": "isolated-loopback5571/o4a",
        "started_at": datetime.now(UTC).isoformat(),
    }
    try:
        with SessionLocal() as db, TestClient(app) as client:
            f = setup(db, client)
            assert (f.tenant_id, f.project_workspace_id) == (
                lifecycle["tenant_id"],
                lifecycle["workspace_id"],
            )
            selected = lifecycle["selected"]
            original = detail(f, "cmms-packages", selected["cmms_package"]["id"])
            assert original["status"] == "ADOPTED"
            asset = detail(f, "assets", selected["active_asset"]["id"])
            assert asset["status"] == "ACTIVE"
            token = uuid4().hex[:12]

            def create(label, prior=None):
                body = {
                    "code": "BRANCH-" + token + "-" + label,
                    "title": "Synthetic lifecycle branch " + label,
                    "profile_id": original["profile_id"],
                    "asset_ids": [asset["id"]],
                }
                if prior:
                    body["supersedes_id"] = prior["id"]
                return command(f, "/cmms-packages", body, actor="cmms_preparer")

            def exported(package):
                endpoint = f"/cmms-packages/{package['id']}"
                package = command(
                    f,
                    endpoint + "/validate",
                    actor="cmms_preparer",
                    version=package["version"],
                    status=200,
                )
                validation = command(
                    f,
                    endpoint + "/evaluate",
                    actor="cmms_preparer",
                    version=package["version"],
                    status=200,
                )
                assert validation["state"] == "READY", validation
                package = command(
                    f,
                    endpoint + "/ready",
                    {"validation_id": validation["id"]},
                    actor="cmms_preparer",
                    version=package["version"],
                    status=200,
                )
                assessment = command(
                    f,
                    f"/readiness/CMMS/{package['id']}",
                    actor="cmms_preparer",
                    version=package["version"],
                )
                assert assessment["state"] == "READY", assessment
                package = command(
                    f,
                    endpoint + "/approve",
                    {"assessment_id": assessment["id"]},
                    actor="cmms_approver",
                    version=package["version"],
                    status=200,
                )
                artifact = command(
                    f,
                    endpoint + "/export",
                    actor="cmms_preparer",
                    version=package["version"],
                    status=200,
                )
                download = call(
                    f, "GET", f"/cmms-export-artifacts/{artifact['id']}/content"
                )
                assert (
                    download.status_code == 200
                    and download.json()["import_success"] is False
                )
                assert (
                    hashlib.sha256(download.content).hexdigest() == artifact["sha256"]
                )
                return detail(f, "cmms-packages", package["id"]), artifact

            rejected, artifact = exported(create("REJECTED"))
            decision = command(
                f,
                f"/cmms-packages/{rejected['id']}/adoption-decisions",
                {
                    "status": "REJECTED",
                    "external_system_reference": "urn:synthetic:rejection:" + token,
                    "decided_at": now(),
                    "document_references": [f.completion_document],
                },
                actor="cmms_adopter",
                version=rejected["version"],
                status=200,
            )
            rejected = detail(f, "cmms-packages", rejected["id"])
            assert decision["status"] == rejected["status"] == "REJECTED"
            missing = call(
                f,
                "POST",
                f"/cmms-packages/{rejected['id']}/supersede",
                actor="cmms_preparer",
                payload={"reason": "A real approved successor must exist"},
                version=rejected["version"],
            )
            assert (
                missing.status_code == 409
                and missing.json()["detail"]["code"]
                == "CMMS_PACKAGE_SUCCESSOR_REQUIRED"
            )
            successor = create("SUCCESSOR", rejected)
            premature = call(
                f,
                "POST",
                f"/cmms-packages/{rejected['id']}/supersede",
                actor="cmms_preparer",
                payload={"reason": "A draft successor is not an approved handover"},
                version=rejected["version"],
            )
            assert (
                premature.status_code == 409
                and premature.json()["detail"]["code"]
                == "CMMS_PACKAGE_APPROVED_SUCCESSOR_REQUIRED"
            )
            successor, successor_artifact = exported(successor)
            assert detail(f, "cmms-packages", rejected["id"])["status"] == "REJECTED", (
                "No automatic supersession"
            )
            superseded = command(
                f,
                f"/cmms-packages/{rejected['id']}/supersede",
                actor="cmms_preparer",
                version=rejected["version"],
                status=200,
            )
            assert (
                superseded["status"] == "SUPERSEDED"
                and successor["supersedes_id"] == superseded["id"]
            )
            assert detail(f, "cmms-activation-decisions", decision["id"]) == decision
            assert detail(f, "cmms-export-artifacts", artifact["id"]) == artifact
            assert detail(f, "cmms-packages", original["id"]) == original
            assert detail(f, "assets", asset["id"]) == asset
            assert native_signatures(f) == f.asset_native_before
            result.update(
                status="PASS",
                tenant_id=f.tenant_id,
                workspace_id=f.project_workspace_id,
                project_14_used=False,
                rejected_decision=decision,
                rejected_version=rejected,
                superseded_package=superseded,
                successor_package=successor,
                immutable_export=artifact,
                successor_export=successor_artifact,
                primary_package_unchanged=True,
                primary_asset_unchanged=True,
                no_automatic_supersession=True,
                native_before=f.asset_native_before,
                native_after=native_signatures(f),
                native_unchanged=True,
                rejection_and_supersession_actual=True,
                external_cmms_calls=0,
                commands=f.asset_http,
            )
    except Exception as error:  # noqa: BLE001 - persist failure and exit nonzero
        result["error"] = f"{type(error).__name__}: {error}"
        (target / "failure.log").write_text(traceback.format_exc(), encoding="utf-8")
    result["source_unchanged"] = (
        before == snapshot()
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
                    "source_unchanged",
                    "rejection_and_supersession_actual",
                    "error",
                )
            }
        )
    )
    if result["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
