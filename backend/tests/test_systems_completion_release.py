"""Critical O3C lifecycles, authority boundaries and negatives on real PostgreSQL."""

import json
import os
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from statistics import median
from time import perf_counter

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, text
from sqlalchemy.exc import DBAPIError
from tests.engineering_release_fixture import TODAY, request
from tests.quality_release_fixture import action as quality_action
from tests.quality_release_fixture import close_inspection, create_inspection
from tests.quality_release_fixture import command as quality_command
from tests.systems_completion_release_fixture import (
    REASON,
    action,
    call,
    command,
    create_commissioning,
    create_completion,
    create_precommissioning,
    create_turnover,
    native_signatures,
    now,
    pin,
    readiness,
    root,
    run_execution,
    setup,
    source,
    target,
)
from tests.test_procurement_o2b_release import expect
from tests.test_quality_execution_release import ncr_body

from app.database.session import SessionLocal, engine
from app.main import app
from app.modules.systems_completion.policy import DEFAULT_PROFILE

pytestmark = pytest.mark.skipif(
    os.getenv("PYPMIS_O3C_FIXTURE") != "disposable-only", reason="Dedicated O3C PostgreSQL required"
)
QA_ROOT = Path(__file__).resolve().parents[2] / "outputs/.qa/wave-o3c-20261122"
QA = QA_ROOT / os.getenv("O3C_CORE_CUT", "backend-pg")
assert QA.parent == QA_ROOT


@pytest.fixture(scope="module")
def governed():
    with SessionLocal() as db, TestClient(app) as client:
        f = setup(db, client)
        f.completion_pass_flags = set()
        try:
            create_completion(f, exercise_negatives=True)
            create_precommissioning(f, exercise_negatives=True)
            create_commissioning(f, exercise_negatives=True)
            create_turnover(f, exercise_negatives=True)
            f.completion_native_after = native_signatures(f)
            assert f.completion_native_after == f.completion_native_before
            yield f
        finally:
            QA.mkdir(parents=True, exist_ok=True)
            names = (
                "completion_system",
                "completion_subsystem",
                "completion_package",
                "completion_execution",
                "completion_punch",
                "mc",
                "precommissioning_package",
                "precommissioning_execution",
                "failed_precommissioning_execution",
                "rfc",
                "commissioning_package",
                "commissioning_execution",
                "failed_functional_test_execution",
                "functional_test_execution",
                "commissioning_deficiency",
                "rfsu",
                "turnover_package",
                "turnover_dossier",
                "rejected_incomplete_dossier",
                "turnover_acceptance",
            )
            proof = {
                "status": "PASS"
                if {
                    "COMPLETION",
                    "PRECOMMISSIONING",
                    "COMMISSIONING",
                    "TURNOVER",
                    "PURE_READS",
                    "PROGRESS_CONSUMER",
                    "FORECAST_CONSUMER",
                }
                <= f.completion_pass_flags
                else "INCOMPLETE",
                "validated_at_utc": now(),
                "database": "o3c@127.0.0.1:5569/o3c",
                "ordinary_database_used": False,
                "tenant_id": f.tenant_id,
                "workspace_id": f.project_workspace_id,
                "legacy_project_id": f.legacy_project_id,
                "identities": {
                    name: {
                        key: getattr(f, name)[key]
                        for key in ("id", "version", "source_hash", "status")
                        if key in getattr(f, name)
                    }
                    for name in names
                    if hasattr(f, name)
                },
                "actual_as_built_revision": f.completion_as_built_revision["id"],
                "native_before_completion": f.completion_native_before,
                "native_after_completion": getattr(f, "completion_native_after", None),
                "native_side_effects_unchanged": f.completion_native_before
                == getattr(f, "completion_native_after", None),
                "pass_flags": sorted(f.completion_pass_flags),
                "historical_failed_test_retained": hasattr(f, "failed_functional_test_execution"),
                "native_progress_approved": getattr(f, "completion_progress_approved", None),
                "native_forecast_signal_decisions": getattr(f, "completion_forecast_signal_decisions", None),
            }
            (QA / "critical-lifecycle-evidence.json").write_text(json.dumps(proof, indent=2), encoding="utf-8")


def test_actual_system_completion_check_sheet_punch_and_explicit_mc(governed):
    f = governed
    assert not any(f.completion_initial_counts.values())
    assert f.completion_before_check["state"] != "READY"
    assert f.completion_execution["status"] == "ACCEPTED" and f.completion_execution["result"] == "PASS"
    assert (
        f.completion_execution["created_by"]
        != f.completion_execution["verified_by"]
        != f.completion_execution["accepted_by"]
    )
    assert f.completion_with_punch["state"] != "READY"
    assert f.completion_punch["status"] == "CLOSED"
    assert f.completion_counts_before_mc["mechanical-completion"] == 0
    assert f.mc["status"] == "ISSUED"
    assert source(f, "MC", f.mc["id"])["source_state"] == "CURRENT"
    assert f.mc["snapshot_json"]["state"] == "READY"
    assert f.completion_scope_mapping["quantity"] in {"1", "1.00000000"}
    assert f.completion_iwp_mapping["target_reference"]["target_id"] == f.field_released_iwp["id"]
    f.completion_pass_flags.add("COMPLETION")


def test_actual_precommissioning_pass_is_not_automatic_rfc(governed):
    f = governed
    assert f.failed_precommissioning_execution["status"] == "FAILED" and f.rfc_failed["state"] != "READY"
    assert f.precommissioning_execution["status"] == "PASSED"
    assert f.precommissioning_execution["supersedes_id"] == f.failed_precommissioning_execution["id"]
    assert f.completion_counts_before_rfc["rfc"] == 0
    assert f.rfc["status"] == "ISSUED"
    assert f.rfc["approved_by"] not in f.rfc["snapshot_json"]["preparer_ids"]
    assert source(f, "RFC", f.rfc["id"])["source_state"] == "CURRENT"
    assert f.rfc["snapshot_json"]["target"]["package_id"] == f.precommissioning_package["id"]
    f.completion_pass_flags.add("PRECOMMISSIONING")


def test_actual_functional_failure_successor_deficiency_and_explicit_rfsu(governed):
    f = governed
    assert f.failed_functional_test_execution["status"] == "FAILED"
    assert f.functional_test_execution["status"] == "PASSED"
    assert f.functional_test_execution["supersedes_id"] == f.failed_functional_test_execution["id"]
    historical = expect(call(f, "GET", f"/test-executions/{f.failed_functional_test_execution['id']}"), 200)
    assert (
        historical["status"] == "FAILED"
        and historical["source_hash"] == f.failed_functional_test_execution["source_hash"]
    )
    assert f.rfsu_failed["state"] != "READY" and f.rfsu_with_deficiency["state"] != "READY"
    assert f.commissioning_deficiency["status"] == "CLOSED"
    assert f.completion_counts_before_rfsu["rfsu"] == 0
    assert source(f, "RFSU", f.rfsu["id"])["source_state"] == "CURRENT"
    assert f.rfsu["snapshot_json"]["target"]["package_id"] == f.commissioning_package["id"]
    f.completion_pass_flags.add("COMMISSIONING")


def test_actual_turnover_uses_engineering_as_built_dossier_and_explicit_acceptance(governed):
    f = governed
    assert f.turnover_without_dossier["state"] != "READY"
    assert f.turnover_dossier["status"] == "VERIFIED"
    as_built = [row for row in f.turnover_dossier["document_entries"] if row["document_type"] == "AS_BUILT"]
    assert len(as_built) == 1 and as_built[0]["source_reference"]["facts"]["purpose_of_issue"] == "AS_BUILT"
    assert as_built[0]["source_reference"]["source_id"] == f.completion_as_built_revision["id"]
    assert f.completion_counts_before_acceptance["turnover-acceptances"] == 0
    assert source(f, "TURNOVER_ACCEPTANCE", f.turnover_acceptance["id"])["source_state"] == "CURRENT"
    assert f.turnover_acceptance["accepted_by"] != f.turnover_dossier["created_by"]
    assert f.completion_native_before == f.completion_native_after
    f.completion_pass_flags.add("TURNOVER")


def measured_reads(f, queries):
    measurements, writes = [], []

    def observe(_connection, _cursor, statement, _parameters, _context, _many):
        if statement.lstrip().upper().startswith(("INSERT ", "UPDATE ", "DELETE ", "MERGE ")):
            writes.append(statement.splitlines()[0][:100])

    event.listen(engine, "before_cursor_execute", observe)
    try:
        for name, path, params in queries:
            samples, sizes, rows = [], [], []
            for _index in range(3):
                started = perf_counter()
                response = call(f, "GET", path, params=params)
                assert response.status_code == 200, response.text
                samples.append(round((perf_counter() - started) * 1000, 3))
                sizes.append(len(response.content))
                data = response.json()
                rows.append(len(data["items"]) if isinstance(data, dict) and isinstance(data.get("items"), list) else 1)
            measurements.append(
                {"query": name, "samples_ms": samples, "median_ms": median(samples), "bytes": sizes, "rows": rows}
            )
    finally:
        event.remove(engine, "before_cursor_execute", observe)
    assert not writes, writes
    return measurements


def test_pure_reads_performance_and_no_automatic_native_authority(governed):
    f = governed
    before = native_signatures(f)
    with SessionLocal() as db:
        before_history = db.scalar(
            text("SELECT count(*) FROM completion_history WHERE tenant_id=:t"), {"t": f.tenant_id}
        )
        before_facts = db.scalar(
            text("SELECT count(*) FROM mechanical_completion_certificates WHERE tenant_id=:t"), {"t": f.tenant_id}
        )
    results = measured_reads(
        f,
        [
            ("Systems Dashboard", "/dashboard", None),
            ("Systems Register", "/systems", None),
            ("Completion Packages", "/packages", None),
            ("Check Sheets", "/check-sheets", None),
            ("Punch", "/punch", None),
            ("Mechanical Completion", "/mechanical-completion", None),
            ("Commissioning Queue", "/commissioning-executions", None),
            ("Readiness", "/readiness", {"stage": "COMPLETION", **target(f, f.completion_package["id"])}),
            ("Look-Ahead", "/lookahead", {"system_id": f.completion_system["id"], "horizon_days": 14}),
            ("Trace", "/trace", {"system_id": f.completion_system["id"]}),
            ("Turnover Register", "/turnover-packages", None),
        ],
    )
    with SessionLocal() as db:
        assert before_history == db.scalar(
            text("SELECT count(*) FROM completion_history WHERE tenant_id=:t"), {"t": f.tenant_id}
        )
        assert before_facts == db.scalar(
            text("SELECT count(*) FROM mechanical_completion_certificates WHERE tenant_id=:t"), {"t": f.tenant_id}
        )
    assert before == native_signatures(f)
    QA.mkdir(parents=True, exist_ok=True)
    (QA / "performance.json").write_text(
        json.dumps(
            {
                "environment": "PostgreSQL16 isolated loopback5569 real ASGI APIs Windows",
                "reads": results,
                "no_sql_writes": True,
                "no_sla": True,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    f.completion_pass_flags.add("PURE_READS")


def test_tenant_workspace_object_hiding_and_specific_permissions(governed):
    f = governed
    expect(call(f, "GET", f"/systems/{f.completion_system['id']}", actor="foreign"), 404)
    expect(
        call(
            f, "GET", root(f, f.workspaces["other_project"].id) + f"/systems/{f.completion_system['id']}", actor="admin"
        ),
        404,
    )
    expect(call(f, "GET", "/systems", actor="quality_reporter"), 403)
    expect(
        call(
            f,
            "POST",
            "/rfsu",
            actor="completion_preparer",
            payload=REASON
            | target(f, f.commissioning_package["id"])
            | {"code": "UNAUTHORIZED", "effective_at": now(), "document_references": [f.completion_document]},
        ),
        403,
    )


@pytest.mark.parametrize(
    "domain,path",
    [
        ("progress", "/measurements"),
        ("cost", "/actuals"),
        ("contracts", "/contracts"),
        ("schedule", "/registers"),
        ("awp", "/packages"),
    ],
)
def test_completion_actor_cannot_write_native_domains(governed, domain, path):
    f = governed
    before = native_signatures(f)
    expect(
        call(
            f,
            "POST",
            f"/api/v1/{domain}/projects/{f.project_workspace_id}{path}",
            payload=REASON,
            actor="completion_preparer",
        ),
        403,
    )
    assert before == native_signatures(f)


def test_native_awp_release_and_p6_dates_not_authorized_by_completion(governed):
    f = governed
    before = native_signatures(f)
    expect(
        call(
            f,
            "POST",
            f"/api/v1/awp/projects/{f.project_workspace_id}/packages/{f.field_released_iwp['id']}/release",
            payload=REASON,
            actor="completion_preparer",
            version=f.field_released_iwp["version"],
        ),
        403,
    )
    assert before == native_signatures(f)


def test_if_match_idempotency_and_independent_definition_approval(governed):
    f = governed
    action(f, "systems", f.completion_system | {"version": 999}, "approve", actor="completion_approver", status=412)
    body = {
        "code": "IDEMPOTENT-PLAN",
        "title": "Independent idempotency fixture",
        "effective_date": TODAY.isoformat(),
        "mapping_strategy": "No source remapping by name is permitted",
        "document_references": [f.completion_document],
    }
    key = "o3c-idempotent-" + f.token
    created = command(f, "/systemization-plans", body, actor="admin", key=key)
    assert command(f, "/systemization-plans", body, actor="admin", key=key) == created
    command(
        f,
        "/systemization-plans",
        body | {"title": "A materially different command body"},
        actor="admin",
        key=key,
        status=409,
    )
    submitted = action(f, "systemization-plans", created, "submit", actor="admin")
    action(f, "systemization-plans", submitted, "approve", actor="admin", status=403)


def test_invalid_scope_iwp_engineering_and_future_pins_fail_closed(governed):
    f = governed
    base = target(f) | {
        "mapping_code": "INVALID-SCOPE",
        "mapping_type": "SCOPE",
        "target_reference": {"target_kind": "SCOPE", "target_id": f.scope_items[0]["id"], "source_hash": "0" * 64},
        "quantity": "1",
        "uom": f.scope_items[0]["unit"],
        "effective_at": now(),
        "document_references": [f.completion_document],
    }
    command(f, "/mappings", base, actor="completion_definer", status=409)
    command(
        f,
        "/mappings",
        base | {"mapping_code": "HIDDEN-SCOPE", "target_reference": {"target_kind": "SCOPE", "target_id": 999999999}},
        actor="completion_definer",
        status=404,
    )
    command(
        f,
        "/mappings",
        base
        | {
            "mapping_code": "WRONG-IWP",
            "mapping_type": "AWP",
            "quantity": None,
            "uom": None,
            "target_reference": {"target_kind": "IWP", "target_id": f.engineering_packages["CWP"][0]["id"]},
        },
        actor="completion_definer",
        status=409,
    )
    body = {
        "code": "INVALID-ENGINEERING",
        "title": "Invalid technical reference must not execute",
        "package_id": f.commissioning_package["id"],
        "purpose": "Reject invalid technical evidence",
        "method": "Controlled source verification",
        "steps": [{"code": "CHECK", "instruction": "Check governed source", "mandatory": True}],
        "criteria": [
            {"code": "CONFIRM", "label": "Confirmation", "kind": "QUALITATIVE", "expected": "PASS", "mandatory": True}
        ],
        "engineering_references": [
            f.completion_engineering_pin | {"source_version": f.completion_engineering_pin["source_version"] + 1}
        ],
        "safety_references": [f.completion_document],
        "document_references": [f.completion_document],
        "procedure_type": "FUNCTIONAL",
    }
    command(f, "/commissioning-procedures", body, actor="commissioning_executor", status=409)
    future = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    expect(
        call(
            f,
            "GET",
            "/source",
            params={"source_type": "QUALITY_ACCEPTANCE", "source_id": f.quality_acceptance["id"], "as_of": future},
        ),
        422,
    )
    command(
        f,
        "/rfsu",
        target(f, f.commissioning_package["id"])
        | {"code": "FUTURE-RFSU", "effective_at": future, "document_references": [f.completion_document]},
        actor="startup_approver",
        status=422,
    )


def test_postgresql_terminal_facts_cannot_be_updated_or_deleted(governed):
    f = governed
    for table, row in (
        ("mechanical_completion_certificates", f.mc),
        ("ready_for_commissioning_certificates", f.rfc),
        ("ready_for_startup_certificates", f.rfsu),
        ("turnover_acceptances", f.turnover_acceptance),
        ("completion_check_sheet_executions", f.completion_execution),
        ("commissioning_test_executions", f.functional_test_execution),
    ):
        for statement in (
            f"UPDATE {table} SET source_hash=:hash WHERE tenant_id=:tenant AND id=:id",
            f"DELETE FROM {table} WHERE tenant_id=:tenant AND id=:id",
        ):
            with SessionLocal() as db, pytest.raises(DBAPIError):
                with db.begin_nested():
                    db.execute(text(statement), {"hash": "0" * 64, "tenant": f.tenant_id, "id": row["id"]})
        current = expect(
            call(
                f,
                "GET",
                "/"
                + {
                    "mechanical_completion_certificates": "mechanical-completion",
                    "ready_for_commissioning_certificates": "rfc",
                    "ready_for_startup_certificates": "rfsu",
                    "turnover_acceptances": "turnover-acceptances",
                    "completion_check_sheet_executions": "check-sheet-executions",
                    "commissioning_test_executions": "test-executions",
                }[table]
                + f"/{row['id']}",
            ),
            200,
        )
        assert current["source_hash"] == row["source_hash"]


def native_measurement(f):
    return expect(
        request(
            f,
            "GET",
            f"/api/v1/progress/projects/{f.project_workspace_id}/measurements/{f.completion_native_measurement_id}",
            actor="cost_controller",
        ),
        200,
    )


def test_explicit_progress_consumer_does_not_duplicate_measurement_and_native_approval_remains_native(governed):
    f = governed
    path = f"/api/v1/progress/projects/{f.project_workspace_id}/completion-adoptions"
    row = native_measurement(f)
    original = deepcopy(row)
    assert Decimal(row["numerator"]) > 1
    source_pin = pin(source(f, "MC", f.mc["id"]))
    before = native_signatures(f)
    body = {"source_reference": source_pin, "decision": "ADOPT", "linked_entity_id": row["id"]}
    key = "o3c-progress-adopt-" + f.token
    adopted = command(f, path, body, actor="cost_controller", key=key)
    assert command(f, path, body, actor="cost_controller", key=key) == adopted
    assert native_measurement(f) == original and native_signatures(f) == before
    command(f, path, body | {"decision": "REJECT"}, actor="cost_controller", key=key, status=409)
    command(f, path, body | {"decision": "RECONCILE"}, actor="cost_controller", version=0, status=412)
    command(f, path, body, actor="completion_preparer", status=403)
    command(
        f,
        path,
        body | {"source_reference": source_pin | {"source_hash": "0" * 64}},
        actor="cost_controller",
        status=409,
    )
    handover = pin(source(f, "TURNOVER_ACCEPTANCE", f.turnover_acceptance["id"]))
    f.completion_progress_turnover_decision = command(
        f, path, body | {"source_reference": handover}, actor="cost_controller"
    )
    assert native_measurement(f) == original and native_signatures(f) == before
    for endpoint, actor, payload in (
        ("transition", "cost_controller", {"status": "SUBMITTED"}),
        (
            "certify",
            "manager",
            {"evidence_reference": "Independent native certification, not a completion certificate"},
        ),
        ("transition", "manager", {"status": "UNDER_REVIEW"}),
        ("transition", "manager", {"status": "APPROVED"}),
    ):
        row = expect(
            request(
                f,
                "POST",
                f"/api/v1/progress/projects/{f.project_workspace_id}/measurements/{row['id']}/{endpoint}",
                actor=actor,
                payload=REASON | payload,
                version=row["version"],
            ),
            200,
        )
    assert row["status"] == "APPROVED" and row["numerator"] == original["numerator"]
    assert source(f, "MC", f.mc["id"])["source_state"] == "CURRENT"
    assert source(f, "TURNOVER_ACCEPTANCE", f.turnover_acceptance["id"])["source_state"] == "CURRENT"
    f.completion_progress_approved = {
        "measurement_id": row["id"],
        "status": row["status"],
        "numerator_unchanged": row["numerator"] == original["numerator"],
        "completion_decision_id": adopted["id"],
    }
    f.completion_pass_flags.add("PROGRESS_CONSUMER")


def test_native_contracts_cost_schedule_milestones_are_read_only(governed):
    f = governed
    before = native_signatures(f)
    for domain in ("contracts", "cost", "schedule"):
        path = f"/api/v1/{domain}/projects/{f.project_workspace_id}/completion-adoptions"
        result = expect(
            request(f, "GET", path + "/lookup", actor="manager", params={"source_type": "MC", "source_id": f.mc["id"]}),
            200,
        )
        assert result["facts"]["effective_at"] == f.mc["effective_at"]
        expect(
            request(
                f,
                "POST",
                path,
                actor="manager",
                version=0,
                payload=REASON | {"source_reference": pin(result), "decision": "ADOPT", "linked_entity_id": 1},
            ),
            404,
        )
        expect(
            request(
                f,
                "GET",
                path + "/lookup",
                actor="completion_preparer",
                params={"source_type": "MC", "source_id": f.mc["id"]},
            ),
            403,
        )
    assert before == native_signatures(f)


def test_forecast_target_signals_are_read_only_until_explicit_native_adoption(governed):
    f = governed
    path = f"/api/v1/forecast/projects/{f.project_workspace_id}"
    forecast = expect(request(f, "GET", path + f"/versions/{f.draft_forecast['id']}", actor="cost_controller"), 200)
    approved_before = expect(
        request(f, "GET", path + f"/versions/{f.approved_forecast['id']}", actor="cost_controller"), 200
    )
    before = native_signatures(f)
    decisions = []
    for kind, row in (
        ("COMPLETION_TARGET", f.completion_package),
        ("SYSTEM_TARGET", f.completion_system),
        ("PRECOMMISSIONING_TARGET", f.precommissioning_package),
        ("COMMISSIONING_TARGET", f.commissioning_package),
        ("TURNOVER_TARGET", f.turnover_package),
    ):
        signal = expect(
            request(
                f,
                "GET",
                path + "/completion-adoptions/lookup",
                actor="cost_controller",
                params={"source_type": kind, "source_id": row["id"]},
            ),
            200,
        )
        assert signal["source_type"] == kind and signal["source_state"] == "CURRENT"
        assert any(
            signal["facts"].get(field) for field in ("planned_date", "planned_finish", "planned_completion_date")
        ), signal
        expect(
            request(
                f,
                "GET",
                f"/api/v1/progress/projects/{f.project_workspace_id}/completion-adoptions/lookup",
                actor="cost_controller",
                params={"source_type": kind, "source_id": row["id"]},
            ),
            422,
        )
        body = {"source_reference": pin(signal), "linked_entity_id": forecast["id"], "decision": "ADOPT"}
        adopted = command(f, path + "/completion-adoptions", body, actor="cost_controller")
        reconciled = command(
            f,
            path + "/completion-adoptions",
            body | {"decision": "RECONCILE"},
            actor="cost_controller",
            version=adopted["version"],
        )
        assert reconciled["previous_decision_id"] == adopted["id"] and reconciled["version"] == adopted["version"] + 1
        decisions.append(
            {
                "kind": kind,
                "adoption_id": adopted["id"],
                "reconciliation_id": reconciled["id"],
                "native_forecast_id": forecast["id"],
            }
        )
    assert expect(request(f, "GET", path + f"/versions/{forecast['id']}", actor="cost_controller"), 200) == forecast
    assert (
        expect(request(f, "GET", path + f"/versions/{f.approved_forecast['id']}", actor="cost_controller"), 200)
        == approved_before
    )
    assert native_signatures(f) == before
    f.completion_forecast_signal_decisions = decisions
    f.completion_pass_flags.add("FORECAST_CONSUMER")


def test_energization_authorization_and_physical_startup_are_distinct_events(governed):
    f = governed
    before = native_signatures(f)
    with SessionLocal() as db:
        assert db.scalar(text("SELECT count(*) FROM startup_events WHERE tenant_id=:t"), {"t": f.tenant_id}) == 0
        assert db.scalar(text("SELECT count(*) FROM energization_events WHERE tenant_id=:t"), {"t": f.tenant_id}) == 0
    authorization = command(
        f,
        "/energization-authorizations",
        {
            "code": "ENERGIZATION-AUTHORIZATION",
            "rfc_id": f.rfc["id"],
            "effective_at": now(),
            "expires_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
            "operating_mode": "SYNTHETIC_TEST",
            "safety_reference": f.completion_document,
            "permit_reference": f.completion_document,
            "isolation_reference": f.completion_document,
            "document_references": [f.completion_document],
        },
        actor="startup_approver",
    )
    event = command(
        f,
        "/energization-events",
        {
            "code": "ENERGIZATION-EVENT",
            "authorization_id": authorization["id"],
            "actual_at": now(),
            "operating_mode": "SYNTHETIC_TEST",
            "initial_conditions": "No physical plant operated; governed synthetic fixture event only",
            "document_references": [f.completion_document],
        },
        actor="startup_operator",
    )
    startup = command(
        f,
        "/startup",
        {
            "code": "SYSTEM-STARTUP",
            "rfsu_id": f.rfsu["id"],
            "actual_at": now(),
            "operating_mode": "SYNTHETIC_TEST",
            "initial_conditions": "Actual event distinct from RFSU within the isolated synthetic project",
            "document_references": [f.completion_document],
        },
        actor="startup_operator",
    )
    assert event["created_by"] != authorization["approved_by"] and startup["created_by"] != f.rfsu["approved_by"]
    assert before == native_signatures(f)


def test_superseded_certificate_and_real_quality_failure_open_ncr_invalidate_consumption():
    with SessionLocal() as db, TestClient(app) as client:
        f = setup(db, client)
        create_completion(f)
        old = f.mc
        replacement = command(
            f,
            "/mechanical-completion",
            target(f, f.completion_package["id"])
            | {
                "certificate_code": "MC-SUCCESSOR",
                "supersedes_id": old["id"],
                "effective_at": now(),
                "document_references": [f.completion_document],
            },
            actor="completion_approver",
            version=old["version"],
        )
        expect(call(f, "GET", "/source", params={"source_type": "MC", "source_id": old["id"]}), 409)
        assert source(f, "MC", replacement["id"])["source_state"] == "CURRENT"
        failed = close_inspection(f, create_inspection(f, result="FAIL", code="O3C-STALE-QUALITY"))
        stale = source(f, "QUALITY_ACCEPTANCE", f.quality_acceptance["id"])
        assert stale["source_state"] == "STALE"
        ncr = quality_command(f, "/ncrs", ncr_body(f, failed))
        ncr = quality_action(f, "ncrs", ncr, "issue", actor="quality_reporter")
        deficiency = command(
            f,
            "/deficiencies",
            target(f)
            | {
                "code": "QUALITY-FAIL-CANNOT-VERIFY",
                "title": "Failed Quality result cannot verify functional correction",
                "description": "A FAIL is an upstream fact, not satisfactory corrective evidence",
                "deficiency_type": "FUNCTIONAL",
                "blocking": True,
                "responsible_user_id": f.users["commissioning_executor"].id,
                "due_date": TODAY.isoformat(),
                "document_references": [f.completion_document],
            },
            actor="commissioning_executor",
        )
        deficiency = action(f, "deficiencies", deficiency, "start", actor="commissioning_executor")
        deficiency = action(
            f,
            "deficiencies",
            deficiency,
            "complete",
            actor="commissioning_executor",
            document_references=[f.completion_document],
        )
        failed_pin = pin(source(f, "QUALITY_INSPECTION", failed["id"]))
        action(
            f,
            "deficiencies",
            deficiency,
            "verify",
            actor="commissioning_verifier",
            status=409,
            document_references=[f.completion_document],
            verification_reference=failed_pin,
        )
        before = native_signatures(f)
        blocked = readiness(f)
        assert blocked["state"] == "STALE" and any(
            row["code"] == f"QUALITY_NCR:{ncr['id']}" and row["state"] != "READY" for row in blocked["checks"]
        )
        expect(call(f, "GET", "/source", params={"source_type": "MC", "source_id": replacement["id"]}), 409)
        assert native_signatures(f) == before
        QA.mkdir(parents=True, exist_ok=True)
        (QA / "stale-quality-and-ncr-evidence.json").write_text(
            json.dumps(
                {
                    "status": "PASS",
                    "tenant_id": f.tenant_id,
                    "workspace_id": f.project_workspace_id,
                    "old_mc_id": old["id"],
                    "successor_mc_id": replacement["id"],
                    "quality_acceptance_id": f.quality_acceptance["id"],
                    "failed_inspection_id": failed["id"],
                    "open_ncr_id": ncr["id"],
                    "readiness_state": blocked["state"],
                    "pure_queries_preserve_native_signatures": True,
                },
                indent=2,
            ),
            encoding="utf-8",
        )


def test_postgresql_simple_parent_scope_and_frozen_package_children(governed):
    from app.modules.systems_completion.models import CompletionRequirement, SystemizationPlan

    f = governed

    def cloned_insert(model, identity, changes):
        columns = [column.name for column in model.__table__.columns if column.name != "id"]
        names = ", ".join('"' + name + '"' for name in columns)
        values = ", ".join(":" + name if name in changes else 't."' + name + '"' for name in columns)
        statement = text(
            f'INSERT INTO "{model.__tablename__}" ({names}) SELECT {values} FROM "{model.__tablename__}" t WHERE t.id=:baseline'
        )
        with SessionLocal() as db, pytest.raises(DBAPIError) as error:
            with db.begin_nested():
                db.execute(statement, changes | {"baseline": identity})
        return str(error.value)

    foreign_actor = cloned_insert(
        SystemizationPlan,
        f.systemization["id"],
        {"code": "FORGED-FOREIGN-CREATOR", "status": "DRAFT", "created_by": f.users["foreign"].id},
    )
    assert "parent tenant or workspace mismatch" in foreign_actor
    foreign_profile = cloned_insert(
        SystemizationPlan,
        f.systemization["id"],
        {
            "code": "FORGED-QUALITY-PROFILE",
            "status": "DRAFT",
            "configuration_id": f.quality_profile["id"],
            "configuration_hash": f.quality_profile["content_hash"],
        },
    )
    assert "published profile pin invalid" in foreign_profile
    frozen_child = cloned_insert(
        CompletionRequirement,
        f.completion_requirements[0]["id"],
        {"requirement_code": "FORGED-APPROVED-PACKAGE-CHILD", "sequence": 9999},
    )
    assert "package children are frozen" in frozen_child


def test_populated_o3c_downgrade_refuses_before_any_ddl(governed):
    import importlib.util

    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    path = Path(__file__).resolve().parents[1] / "alembic/versions/20261122_0082_systems_completion.py"
    spec = importlib.util.spec_from_file_location("o3c_populated_downgrade", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    observed_ddl = []

    def observe(_connection, _cursor, statement, _parameters, _context, _many):
        if statement.lstrip().upper().startswith(("ALTER ", "DROP ", "CREATE ", "TRUNCATE ")):
            observed_ddl.append(statement)

    with engine.begin() as connection:
        event.listen(connection, "before_cursor_execute", observe)
        try:
            assert connection.scalar(text("SELECT EXISTS (SELECT 1 FROM completion_systemization_plans)"))
            with (
                Operations.context(MigrationContext.configure(connection)),
                pytest.raises(RuntimeError, match="Refusing to discard governed O3C facts"),
            ):
                migration.downgrade()
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "20261122_0082"
            assert not observed_ddl
        finally:
            event.remove(connection, "before_cursor_execute", observe)
    target_directory = QA / "migration"
    target_directory.mkdir(parents=True, exist_ok=True)
    (target_directory / "populated-refusal.json").write_text(
        json.dumps(
            {
                "status": "PASS",
                "real_alembic_operations": True,
                "revision_unchanged": "20261122_0082",
                "ddl_executed": False,
                "preserved_governed_systemization_id": governed.systemization["id"],
            },
            indent=2,
        ),
        encoding="utf-8",
    )


def test_terminal_failed_successor_invalidates_previously_passed_source(governed):
    """Run after all positive consumers: a later FAIL is not hidden by an older PASS."""
    f = governed
    before = native_signatures(f)
    old = f.precommissioning_execution
    assert old["status"] == "PASSED"
    assert source(f, "PRECOMMISSIONING_EXECUTION", old["id"])["source_state"] == "CURRENT"
    assert source(f, "RFC", f.rfc["id"])["source_state"] == "CURRENT"
    failed = run_execution(
        f,
        "precommissioning-executions",
        f.precommissioning_procedure,
        "PRE-TERMINAL-FAILED-SUCCESSOR",
        actor="precommissioning_executor",
        passed=False,
        supersedes_id=old["id"],
    )
    assert failed["status"] == "FAILED" and failed["supersedes_id"] == old["id"]
    observed = expect(call(f, "GET", f"/precommissioning-executions/{old['id']}"), 200)
    assert observed["status"] == "PASSED" and observed["source_hash"] == old["source_hash"]
    previous_source = expect(
        call(f, "GET", "/source", params={"source_type": "PRECOMMISSIONING_EXECUTION", "source_id": old["id"]}),
        409,
    )
    assert previous_source["detail"]["code"] == "COMPLETION_SOURCE_SUPERSEDED"
    expect(call(f, "GET", "/source", params={"source_type": "RFC", "source_id": f.rfc["id"]}), 409)
    assert native_signatures(f) == before
    QA.mkdir(parents=True, exist_ok=True)
    (QA / "terminal-failed-successor-evidence.json").write_text(
        json.dumps(
            {
                "status": "PASS",
                "tenant_id": f.tenant_id,
                "workspace_id": f.project_workspace_id,
                "historical_pass_id": old["id"],
                "historical_pass_unchanged": True,
                "terminal_failed_successor_id": failed["id"],
                "previous_source_and_rfc_rejected": True,
                "native_authority_unchanged": True,
            },
            indent=2,
        ),
        encoding="utf-8",
    )


def test_certificate_type_catalog_blocks_disabled_explicit_milestones(governed):
    """Last common-chain test: a published workspace override governs all four issuers."""
    f = governed
    before = native_signatures(f)
    profile = deepcopy(DEFAULT_PROFILE)
    profile["scope"] = {"type": "workspace", "workspace_id": f.project_workspace_id}
    profile["certificate_types"] = ["OTHER"]
    endpoint = "/api/v1/systems-completion/admin/profiles"
    draft = command(
        f,
        endpoint,
        {
            "code": "O3C-CATALOG-OVERRIDE-" + f.token,
            "name": "Explicit certificate types disabled for the isolated workspace",
            "content_json": profile,
        },
        actor="completion_configurator",
    )
    published = command(
        f,
        endpoint + f"/{draft['id']}/publish",
        actor="completion_publisher",
        version=draft["version"],
        status=200,
    )
    assert published["content_json"]["certificate_types"] == ["OTHER"]
    current = expect(call(f, "GET", "/configuration"), 200)["profile"]
    assert current["id"] == published["id"]
    docs = [f.completion_document]
    attempts = [
        (
            "MC",
            "/mechanical-completion",
            "completion_approver",
            target(f, f.completion_package["id"])
            | {"certificate_code": "MC-CATALOG-DISABLED", "effective_at": now(), "document_references": docs},
        ),
        (
            "RFC",
            "/rfc",
            "startup_approver",
            target(f, f.precommissioning_package["id"])
            | {"code": "RFC-CATALOG-DISABLED", "effective_at": now(), "document_references": docs},
        ),
        (
            "RFSU",
            "/rfsu",
            "startup_approver",
            target(f, f.commissioning_package["id"])
            | {"code": "RFSU-CATALOG-DISABLED", "effective_at": now(), "document_references": docs},
        ),
        (
            "TURNOVER",
            "/turnover-acceptances",
            "turnover_acceptor",
            {
                "package_id": f.turnover_package["id"],
                "dossier_id": f.turnover_dossier["id"],
                "acceptance_code": "TURNOVER-CATALOG-DISABLED",
                "effective_at": now(),
                "from_party": "Synthetic constructor",
                "to_party": "Synthetic asset owner",
                "conditions": "Catalog rejection must precede the deliberately stale prerequisite evaluation",
                "open_punch_ids": [],
                "document_references": docs,
            },
        ),
    ]
    for kind, path, actor, payload in attempts:
        rejected = command(f, path, payload, actor=actor, status=422)
        assert rejected["detail"]["code"] == "COMPLETION_CERTIFICATE_TYPE_NOT_CONFIGURED", kind
    assert native_signatures(f) == before
