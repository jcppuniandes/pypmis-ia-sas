"""Real O4A PostgreSQL critical lifecycle, isolation and native non-mutation."""

import json
import os
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from statistics import median
from time import perf_counter
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, text
from tests.asset_information_api_assertions import (
    _record,
    assert_asset_api_negatives,
    assert_cmms_api_negatives,
    assert_operations_api_negatives,
    negative_coverage,
)
from tests.asset_information_release_fixture import (
    REASON,
    activate_asset,
    call,
    command,
    detail,
    native_signatures,
    now,
    prepare_asset,
    prepare_cmms,
    prepare_operations,
    setup,
)
from tests.test_procurement_o2b_release import expect

from app.database.session import SessionLocal, engine
from app.main import app
from app.modules.asset_information.policy import DEFAULT_PROFILE

pytestmark = pytest.mark.skipif(
    os.getenv("PYPMIS_O4A_FIXTURE") != "disposable-only", reason="Literal O4A PostgreSQL required"
)


@pytest.fixture(scope="module")
def governed():
    with SessionLocal() as db, TestClient(app) as client:
        f = setup(db, client)
        suffix = uuid4().hex[:8] if getattr(f, "native_reused", False) else "01"
        prepare_asset(f, suffix)
        try:
            yield f
        finally:
            after = native_signatures(f)
            proof = {
                "tenant_id": f.tenant_id,
                "workspace_id": f.project_workspace_id,
                "project_14_used": False,
                "native_before": f.asset_native_before,
                "native_after": after,
                "native_unchanged": after == f.asset_native_before,
                "commands": f.asset_http,
                "fixture_reused": bool(getattr(f, "native_reused", False)),
                "native_trace": {
                    "system_id": f.completion_system["id"],
                    "subsystem_id": f.completion_subsystem["id"],
                    "scope_id": f.scope_items[0]["id"],
                    "quality_acceptance": f.completion_quality_pin,
                    "field_production": f.completion_field_pin,
                    "engineering_as_built": f.completion_as_built_pin,
                    "material_item_id": f.asset_material_id,
                    "turnover_acceptance": f.asset_turnover_pin,
                },
                "negative_cases": getattr(f, "asset_api_negatives", []),
                "negative_families": negative_coverage(f),
                "performance_reads": getattr(f, "asset_performance", []),
                "selected": {
                    name: getattr(f, name, None)
                    for name in (
                        "asset_profile",
                        "asset_class",
                        "asset_location",
                        "asset_candidate",
                        "asset_technical",
                        "asset_criticality",
                        "active_asset",
                        "asset_assessment",
                        "asset_warranty",
                        "asset_spare",
                        "asset_bom",
                        "asset_maintenance",
                        "asset_training",
                        "asset_procedure",
                        "operations_assessment",
                        "operations_preparation",
                        "operations_acceptance",
                        "cmms_profile",
                        "cmms_validation",
                        "cmms_export",
                        "cmms_adoption",
                        "cmms_package",
                    )
                },
            }
            target = Path(__file__).resolve().parents[2] / "outputs/.qa/wave-o4a-20261124" / os.environ["O4A_CORE_CUT"]
            (target / "lifecycle-evidence.json").write_text(json.dumps(proof, indent=2), encoding="utf-8")
            assert after == f.asset_native_before


def test_native_asset_candidate_readiness(governed):
    f = governed
    readiness = expect(call(f, "GET", f"/candidates/{f.asset_candidate['id']}/readiness"), 200)
    assert readiness["state"] == "READY", readiness
    assert native_signatures(f) == f.asset_native_before


def test_explicit_independent_asset_activation(governed):
    f = governed
    before = expect(call(f, "GET", "/assets"), 200)["items"]
    assert not any(row.get("activated_candidate_id") == f.asset_candidate["id"] for row in before)
    assessment = command(f, f"/readiness/ASSET/{f.asset_candidate['id']}", version=f.asset_candidate["version"])
    assert assessment["state"] == "READY"
    # Assessment alone never activates an asset.
    assert expect(call(f, "GET", "/assets"), 200)["items"] == before
    command(
        f,
        f"/candidates/{f.asset_candidate['id']}/activate",
        {"assessment_id": assessment["id"], "effective_at": now()},
        version=f.asset_candidate["version"],
        status=403,
    )
    command(
        f,
        f"/candidates/{f.asset_candidate['id']}/activate",
        {"assessment_id": assessment["id"], "effective_at": now()},
        actor="asset_approver",
        version=9999,
        status=412,
    )
    asset = activate_asset(f)
    assert asset["status"] == "ACTIVE" and asset["current_version_id"]
    assert detail(f, "candidates", f.asset_candidate["id"])["status"] == "ACTIVATED"
    assert native_signatures(f) == f.asset_native_before


def test_operations_readiness_does_not_imply_acceptance(governed):
    f = governed
    asset = activate_asset(f)
    initial = expect(call(f, "GET", f"/readiness/OPERATIONS/{asset['id']}"), 200)
    assert initial["state"] != "READY"
    acceptance = prepare_operations(f)
    assert acceptance["accepted_by"] != acceptance["prepared_by"]
    assert acceptance["asset_id"] == asset["id"]
    assert f.asset_maintenance["status"] == "READY_FOR_CMMS"
    assert native_signatures(f) == f.asset_native_before


def test_generic_cmms_handover_export_and_external_adoption(governed):
    f = governed
    adoption = prepare_cmms(f)
    assert adoption["status"] == "ADOPTED"
    assert f.cmms_package["status"] == "ADOPTED"
    download = call(f, "GET", f"/cmms-export-artifacts/{f.cmms_export['id']}/content")
    assert download.status_code == 200
    assert sha256(download.content).hexdigest() == f.cmms_export["sha256"]
    assert download.json()["import_success"] is False
    assert f.cmms_package["prepared_by"] != f.users["cmms_adopter"].id
    assert native_signatures(f) == f.asset_native_before


def test_o4a_gets_do_not_issue_dml(governed):
    f = governed
    prepare_cmms(f)
    writes = []

    def observe(_conn, _cursor, statement, _parameters, _context, _many):
        if statement.lstrip().split(" ", 1)[0].upper() in {"INSERT", "UPDATE", "DELETE", "CREATE", "ALTER", "DROP"}:
            writes.append(statement)

    event.listen(engine, "before_cursor_execute", observe)
    try:
        for path, params in (
            ("/dashboard", None),
            ("/functional-locations", None),
            ("/assets", None),
            (f"/assets/{f.active_asset['id']}", None),
            ("/technical-data", None),
            (f"/readiness/ASSET/{f.asset_candidate['id']}", None),
            (f"/readiness/OPERATIONS/{f.active_asset['id']}", None),
            ("/cmms-packages", None),
            ("/cmms-validations", None),
            ("/trace", {"entity_type": "AssetEquipment", "identity": f.active_asset["id"]}),
            ("/history", {"entity_type": "AssetEquipment", "entity_id": f.active_asset["id"]}),
        ):
            expect(call(f, "GET", path, params=params), 200)
    finally:
        event.remove(engine, "before_cursor_execute", observe)
    assert not writes, writes


def test_pg_immutable_history_and_asset_frozen_versions(governed):
    from tests.asset_information_pg_assertions import (
        assert_asset_version_immutable,
        assert_history_immutable,
        assert_published_class_pin,
        assert_stable_pointer_clearing_rejected,
    )

    f = governed
    activate_asset(f)
    for check in (
        assert_history_immutable,
        assert_asset_version_immutable,
        assert_published_class_pin,
        assert_stable_pointer_clearing_rejected,
    ):
        check(f)


def test_pg_scope_and_operations_cmms_immutability(governed):
    from tests.asset_information_pg_assertions import (
        assert_cmms_immutability,
        assert_cross_scope_foreign_keys_rejected,
        assert_operations_acceptance_immutable,
    )

    f = governed
    prepare_cmms(f)
    for check in (
        assert_cross_scope_foreign_keys_rejected,
        assert_operations_acceptance_immutable,
        assert_cmms_immutability,
    ):
        check(f)


def test_pg_populated_downgrade_refused(governed):
    from tests.asset_information_pg_assertions import assert_populated_downgrade_refused

    f = governed
    activate_asset(f)
    assert_populated_downgrade_refused(f)


def test_read_only_roles_cannot_write_other_native_authorities(governed):
    from tests.engineering_release_fixture import request

    f = governed
    schedule = getattr(f, "current_schedule_version", None)
    assert schedule and schedule.get("register_id"), "A real native schedule register is required; no nonexistent route"
    for name, path in (
        ("procurement", f"/api/v1/procurement/projects/{f.project_workspace_id}/material-items"),
        ("cost", f"/api/v1/cost/projects/{f.project_workspace_id}/cost-codes"),
        (
            "schedule",
            f"/api/v1/schedule/projects/{f.project_workspace_id}/registers/{schedule['register_id']}/versions",
        ),
    ):
        # Assert the command is mounted, not a 404/405 accidentally mistaken for
        # an authorization control. The actor has no native write privilege.
        assert any(
            "POST" in getattr(route, "methods", set()) and route.path_regex.fullmatch(path) for route in app.routes
        )
        # Native Schedule requires a positive ETag before its authorization
        # dependency; zero would test malformed headers (400), not write RBAC.
        response = request(
            f, "POST", path, actor="asset_preparer", payload=REASON, version=1 if name == "schedule" else 0
        )
        assert response.status_code == 403, (path, response.status_code, response.text)
        _record(f, f"asset_actor_cannot_write_{name}", 403, "NATIVE_COMMAND_AUTHORIZATION_DENIED")
    assert native_signatures(f) == f.asset_native_before


def test_asset_actor_cannot_create_work_orders_outside_wave(governed):
    f = governed
    # Select the contract from the database revision, not from the observed routes:
    # an accidentally missing O4B route must never turn into a passing 404.
    head = f.db.scalar(text("SELECT version_num FROM alembic_version"))
    assert head in {"20261124_0083", "20261129_0084"}, head
    mounted = [
        route.path
        for route in app.routes
        if "POST" in getattr(route, "methods", set())
        and any(token in route.path.lower().replace("_", "-") for token in ("work-order", "workorder"))
    ]
    assert not any(p.startswith("/api/v1/asset-information/") for p in mounted), mounted
    response = call(f, "POST", "/work-orders", payload=REASON | {"asset_id": f.active_asset["id"]})
    assert response.status_code == 404, response.text
    if head == "20261124_0083":
        assert mounted == [], mounted
        _record(f, "asset_actor_has_no_work_order_authority", 404, "NO_MAINTENANCE_EXECUTION_COMMAND_MOUNTED")
    else:
        route = "/api/v1/maintenance-management/projects/{workspace_id}/work-orders"
        assert route in mounted
        start = datetime.now(UTC)
        payload = REASON | {
            "code": "ISOLATION-" + uuid4().hex, "description": "Prove separation of maintenance authority",
            "asset_id": f.active_asset["id"], "responsible_user_id": f.users["asset_preparer"].id,
            "planned_start": start.isoformat(), "planned_finish": (start + timedelta(hours=1)).isoformat(),
        }
        orders = text("SELECT id, version, source_hash FROM maintenance_work_orders WHERE tenant_id=:tenant ORDER BY id")
        before = f.db.execute(orders, {"tenant": f.tenant_id}).all()
        response = call(f, "POST", route.format(workspace_id=f.project_workspace_id), payload=payload)
        assert response.status_code == 403, response.text
        assert response.json()["detail"] == "Missing required permission: maintenance_management.work.prepare"
        assert f.db.execute(orders, {"tenant": f.tenant_id}).all() == before
        _record(f, "asset_actor_has_no_work_order_authority", 403, "MAINTENANCE_WORK_PREPARE_DENIED")
    assert native_signatures(f) == f.asset_native_before


def test_asset_real_http_negative_families(governed):
    f = governed
    activate_asset(f)
    assert_asset_api_negatives(f)
    assert native_signatures(f) == f.asset_native_before


def test_operations_real_http_negative_decisions(governed):
    f = governed
    prepare_operations(f)
    assert_operations_api_negatives(f)
    assert native_signatures(f) == f.asset_native_before


def test_cmms_real_http_negative_target_contracts(governed):
    f = governed
    prepare_cmms(f)
    assert_cmms_api_negatives(f)
    assert native_signatures(f) == f.asset_native_before


def test_pg_unpublished_profile_cannot_govern_operational_facts(governed):
    from copy import deepcopy

    from tests.asset_information_pg_assertions import assert_draft_operational_profile_rejected

    f = governed
    activate_asset(f)
    content = deepcopy(DEFAULT_PROFILE) | {"skill_role_references": [f.asset_skill_role_id]}
    draft = command(
        f,
        "/api/v1/asset-information/admin/profiles",
        {
            "code": "NEG-UNPUBLISHED-" + uuid4().hex[:12],
            "name": "Draft-only profile cannot enter a governed operational pin",
            "content_json": content,
        },
        actor="asset_configurator",
    )
    assert draft["status"] == "draft"
    assert_draft_operational_profile_rejected(f, draft)
    assert native_signatures(f) == f.asset_native_before


def test_all_twenty_six_required_negative_families_have_actual_evidence(governed):
    coverage = negative_coverage(governed)
    assert len(coverage) == 26
    assert all(row["status"] == "PASS" and row["evidence"] for row in coverage), coverage


def test_performance_observation_ten_reads_three_samples_no_sla(governed):
    """Observe real isolated PG requests; no latency threshold or SLA is inferred."""
    f = governed
    prepare_cmms(f)
    reads = (
        ("Asset Dashboard", "/dashboard", None),
        ("Functional Location Register", "/functional-locations", None),
        ("Asset Register", "/assets", None),
        ("Asset Detail", f"/assets/{f.active_asset['id']}", None),
        ("Technical Data", "/technical-data", None),
        ("Readiness", f"/readiness/ASSET/{f.asset_candidate['id']}", None),
        ("Operations Readiness", f"/readiness/OPERATIONS/{f.active_asset['id']}", None),
        ("CMMS Handover Register", "/cmms-packages", None),
        ("CMMS Validation", f"/cmms-validations/{f.cmms_validation['id']}", None),
        ("Trace", "/trace", {"entity_type": "AssetEquipment", "identity": f.active_asset["id"]}),
    )
    f.asset_performance = []
    for label, path, params in reads:
        samples = []
        for sample in range(1, 4):
            observations, starts, writes = [], [], []

            def before(_conn, _cursor, statement, _parameters, _context, _many, _starts=starts, _writes=writes):
                _starts.append(perf_counter())
                operation = statement.lstrip().split(None, 1)[0].upper()
                if operation in {"INSERT", "UPDATE", "DELETE", "CREATE", "ALTER", "DROP", "TRUNCATE", "MERGE"}:
                    _writes.append(operation)

            def after(
                _conn, _cursor, _statement, _parameters, _context, _many, _observations=observations, _starts=starts
            ):
                _observations.append((perf_counter() - _starts.pop()) * 1000)

            event.listen(engine, "before_cursor_execute", before)
            event.listen(engine, "after_cursor_execute", after)
            try:
                started = perf_counter()
                response = call(f, "GET", path, params=params)
                elapsed_ms = (perf_counter() - started) * 1000
            finally:
                event.remove(engine, "before_cursor_execute", before)
                event.remove(engine, "after_cursor_execute", after)
            assert response.status_code == 200, (label, response.status_code, response.text)
            assert writes == [], (label, writes)
            samples.append(
                {
                    "sample": sample,
                    "status": response.status_code,
                    "elapsed_ms": round(elapsed_ms, 3),
                    "response_bytes": len(response.content),
                    "sql_count": len(observations),
                    "sql_elapsed_ms": round(sum(observations), 3),
                    "dml_count": len(writes),
                }
            )
        f.asset_performance.append(
            {
                "name": label,
                "path": path,
                "params": params,
                "actor": "asset_preparer",
                "samples": samples,
                "median_ms": median(row["elapsed_ms"] for row in samples),
                "median_response_bytes": median(row["response_bytes"] for row in samples),
                "median_sql_count": median(row["sql_count"] for row in samples),
                "no_sla_declared": True,
                "status": "PASS",
            }
        )
    assert len(f.asset_performance) == 10 and all(len(row["samples"]) == 3 for row in f.asset_performance)
    assert native_signatures(f) == f.asset_native_before
