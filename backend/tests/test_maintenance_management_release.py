"""Real isolated O4B maintenance execution and unchanged O4A/native authority."""

import json
import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from tests.maintenance_management_release_fixture import (
    QA,
    call,
    command,
    get,
    preserve,
    save_proof,
    setup,
    setup_meter,
)

from app.database.session import SessionLocal
from app.main import app

pytestmark = pytest.mark.skipif(
    os.getenv("PYPMIS_O4B_FIXTURE") != "disposable-only", reason="Literal isolated O4B PostgreSQL required"
)


def instant(delta=0):
    return (datetime.now(UTC) + timedelta(seconds=delta)).isoformat()


@pytest.fixture(scope="module")
def governed():
    selected = {}
    with SessionLocal() as db, TestClient(app) as client:
        f = setup(db, client)
        f.selected = selected
        try:
            yield f
        finally:
            save_proof(f, selected)


def planned_work(f, suffix, **extra):
    return {
        "asset_id": f.asset_id, "functional_location_id": f.location_id,
        "code": f"WO-{f.token}-{suffix}", "description": "Governed maintenance inspection and restoration",
        "priority": "HIGH", "responsible_user_id": f.users["maintenance_executor"].id,
        "planned_start": instant(-60), "planned_finish": instant(3600), **extra,
    }


def detail(f, resource, identity):
    return get(f, f"/{resource}/{identity}")


def work_action(f, row, action, *, actor, payload=None, status=200):
    return command(f, f"/work-orders/{row['id']}/{action}", payload,
                   actor=actor, version=row["version"], status=status)


def doc(f):
    return f.completion_document


def test_notification_failure_and_pm_planning_never_start_work_automatically(governed):
    f = governed
    before = get(f, "/work-orders")["items"]
    notification = command(f, "/requests", {
        "asset_id": f.asset_id, "functional_location_id": f.location_id,
        "code": "MR-" + f.token, "description": "Observed seal leak requires investigation", "priority": "HIGH",
    }, actor="maintenance_preparer")
    failure = command(f, "/failure-events", {
        "asset_id": f.asset_id, "code": "FAIL-" + f.token, "occurred_at": instant(-10),
        "symptom": "Seal oil leak", "failure_mode": "SEAL_LEAK", "effect": "Reduced pressure",
        "evidence_documents": [doc(f)],
    }, actor="maintenance_executor")
    schedule = command(f, "/schedules", {
        "asset_id": f.asset_id, "template_id": f.template_id, "code": "PM-" + f.token,
        "description": "Explicit schedule instance from the approved O4A plan", "due_at": instant(-5),
    }, actor="maintenance_preparer")
    assert schedule["status"] == "DRAFT" and schedule["template_snapshot"]
    approved = command(f, f"/schedules/{schedule['id']}/approve", actor="maintenance_approver",
                       version=schedule["version"], status=200)
    due = command(f, f"/schedules/{schedule['id']}/generate-due-event", actor="maintenance_preparer",
                  version=approved["version"])
    assert due["schedule_id"] == approved["id"]
    assert get(f, "/work-orders")["items"] == before
    assert notification["status"] == "OPEN"
    f.selected.update(notification=notification, failure_event=failure, schedule=approved, due_event=due)


def test_work_authorization_start_completion_and_return_are_separate_governed_decisions(governed):
    f = governed
    notification = f.selected["notification"]
    due = f.selected["due_event"]
    failure = f.selected["failure_event"]
    work = command(f, "/work-orders", planned_work(
        f, "MAIN", request_id=notification["id"], due_event_id=due["id"], failure_event_id=failure["id"]
    ), actor="maintenance_preparer")
    assert work["status"] == "DRAFT"
    work_action(f, work, "start", actor="maintenance_executor", status=409)
    work_action(f, work, "complete", actor="maintenance_executor", payload={
        "completion_summary": "No implicit completion before execution", "evidence_documents": [doc(f)],
    }, status=409)
    approved = work_action(f, work, "approve", actor="maintenance_approver")
    assert approved["status"] == "APPROVED" and approved["started_at"] is None
    current = detail(f, "work-orders", work["id"])
    assert current["status"] == "APPROVED"
    started = work_action(f, approved, "start", actor="maintenance_executor")
    assert started["status"] == "IN_PROGRESS" and started["completed_at"] is None
    f.selected["work_order_started"] = started
    f.selected["work_order"] = started


def test_execution_resource_consumption_and_condition_evidence_are_not_native_transactions(governed):
    f = governed
    work = f.selected["work_order"]
    planned = work["origin_snapshot"]["job_plan"]["tasks"]
    assert planned, "The real approved O4A plan must supply its exact job tasks"
    tasks = [command(f, "/task-executions", {
        "work_order_id": work["id"], "task_code": item["code"], "sequence": sequence,
        "result": "PASS", "observed_at": instant(), "observation": "Seal replaced and inspected",
        "evidence_documents": [doc(f)],
    }, actor="maintenance_executor", version=work["version"])
        for sequence, item in enumerate(planned, 1)]
    usages = []
    for kind, field, resource, unit in (
        ("LABOR", "resource_user_id", f.users["maintenance_executor"].id, "h"),
        ("EQUIPMENT", "equipment_asset_id", f.asset_id, "h"),
        ("MATERIAL", "material_item_id", f.asset_material_id, "EA"),
    ):
        usages.append(command(f, "/resource-usages", {
            "work_order_id": work["id"], "usage_kind": kind, field: resource,
            "quantity": "1", "uom": unit, "observed_at": instant(), "evidence_documents": [doc(f)],
        }, actor="maintenance_executor", version=work["version"]))
    condition = command(f, "/condition-readings", {
        "asset_id": f.asset_id, "condition_code": "VIBRATION", "severity": "NORMAL",
        "observed_at": instant(), "observation": "Stable vibration after inspection",
        "measured_value": "1.25", "uom": "mm/s", "evidence_documents": [doc(f)],
    }, actor="maintenance_executor")
    assert {usage["usage_kind"] for usage in usages} == {"LABOR", "EQUIPMENT", "MATERIAL"}
    assert all("actual_cost" not in row and "inventory_transaction_id" not in row for row in usages)
    assert detail(f, "work-orders", work["id"])["status"] == "IN_PROGRESS"
    f.selected.update(task_execution=tasks[0], task_executions=tasks, resource_usages=usages, condition_reading=condition)


def test_technical_completion_and_independent_service_return_do_not_change_o4a_master(governed):
    f = governed
    work = detail(f, "work-orders", f.selected["work_order"]["id"])
    completed = work_action(f, work, "complete", actor="maintenance_executor", payload={
        "completion_summary": "Inspection tasks passed and consumption captured", "evidence_documents": [doc(f)],
    })
    assert completed["status"] == "COMPLETED" and completed["returned_at"] is None
    assert get(f, "/work-completions")["items"]
    # The author/executor may have every permission, but cannot self-accept return.
    returned = work_action(f, completed, "return-service", actor="maintenance_return_acceptor", payload={
        "service_observation": "Independent verification authorizes service return", "evidence_documents": [doc(f)],
    })
    assert returned["status"] == "RETURNED_TO_SERVICE"
    assert returned["returned_by"] not in {returned["started_by"], returned["completed_by"]}
    f.selected.update(work_order=returned,
                      work_completion=get(f, "/work-completions", params={"work_order_id": work["id"]})["items"][0],
                      service_return=get(f, "/service-returns", params={"work_order_id": work["id"]})["items"][0])


def test_permission_isolation_and_same_actor_with_both_duties_rejections(governed):
    f = governed
    work = command(f, "/work-orders", planned_work(f, "SOD"), actor="admin")
    work_action(f, work, "approve", actor="admin", status=403)
    work_action(f, work, "approve", actor="maintenance_reader", status=403)
    approved = work_action(f, work, "approve", actor="maintenance_approver")
    started = work_action(f, approved, "start", actor="admin")
    command(f, "/task-executions", {
        "work_order_id": work["id"], "task_code": "CHECK", "sequence": 1,
        "result": "PASS", "observed_at": instant(), "observation": "Physical condition checked",
        "evidence_documents": [doc(f)],
    }, actor="admin", version=started["version"])
    completed = work_action(f, started, "complete", actor="admin", payload={
        "completion_summary": "All recorded tasks complete", "evidence_documents": [doc(f)],
    })
    work_action(f, completed, "return-service", actor="admin", payload={
        "service_observation": "Attempt prohibited self acceptance", "evidence_documents": [doc(f)],
    }, status=403)
    assert detail(f, "work-orders", work["id"])["status"] == "COMPLETED"
    # A real other-project workspace, not a fabricated missing workspace ID.
    response = call(f, "GET", f"/work-orders/{work['id']}", workspace=f.workspaces["other_project"].id)
    assert response.status_code in {403, 404, 409}
    assert call(f, "GET", f"/work-orders/{work['id']}", actor="foreign").status_code == 403
    f.selected["same_actor_rejected_work"] = completed


def test_optimistic_version_idempotency_and_read_only_queries(governed):
    f = governed
    payload = planned_work(f, "IDEMPOTENT")
    key = "o4b-idempotent-" + uuid4().hex
    first = command(f, "/work-orders", payload, actor="maintenance_preparer", key=key)
    second = command(f, "/work-orders", payload, actor="maintenance_preparer", key=key)
    assert first == second
    command(f, "/work-orders", payload | {"description": "Different intent with same key"},
            actor="maintenance_preparer", key=key, status=409)
    command(f, f"/work-orders/{first['id']}/approve", actor="maintenance_approver", version=999999, status=412)
    assert detail(f, "work-orders", first["id"])["status"] == "DRAFT"
    before = f.db.scalar(text("SELECT count(*) FROM maintenance_history WHERE tenant_id=:tenant"), {"tenant": f.tenant_id})
    assert get(f, "/dashboard")
    assert isinstance(get(f, "/backlog")["items"], list)
    assert get(f, "/signals")
    after = f.db.scalar(text("SELECT count(*) FROM maintenance_history WHERE tenant_id=:tenant"), {"tenant": f.tenant_id})
    assert before == after
    f.selected["idempotent_work"] = first


def test_evidence_is_append_only_and_terminal_execution_cannot_be_reopened(governed):
    f = governed
    work = f.selected["work_order"]
    work_action(f, work, "start", actor="maintenance_executor", status=409)
    command(f, "/resource-usages", {
        "work_order_id": work["id"], "usage_kind": "LABOR", "resource_user_id": f.users["maintenance_executor"].id,
        "quantity": "1", "uom": "h", "observed_at": instant(),
    }, actor="maintenance_executor", version=work["version"], status=409)
    # Savepoints make the actual SQL attempts observable without retaining a
    # mutation. The guard, not the test fixture, must reject accepted history.
    identity = f.selected["task_execution"]["id"]
    with pytest.raises(DBAPIError), f.db.begin_nested():
        f.db.execute(text("UPDATE maintenance_task_executions SET observation='forbidden rewrite' WHERE id=:id"), {"id": identity})
    with pytest.raises(DBAPIError), f.db.begin_nested():
        f.db.execute(text("DELETE FROM maintenance_task_executions WHERE id=:id"), {"id": identity})
    f.db.rollback()
    assert detail(f, "task-executions", identity)["observation"] == "Seal replaced and inspected"


def test_invalid_scope_units_future_readings_and_unknown_authority_fields_fail_closed(governed):
    f = governed
    command(f, "/requests", {
        "asset_id": f.asset_id, "functional_location_id": 999999,
        "code": "BAD-LOC-" + f.token, "description": "Mismatched explicit location", "priority": "NORMAL",
    }, actor="maintenance_preparer", status=422)
    command(f, "/condition-readings", {
        "asset_id": f.asset_id, "condition_code": "TEMP", "severity": "NORMAL",
        "observed_at": instant(3600), "observation": "Future event cannot be physical evidence",
    }, actor="maintenance_executor", status=422)
    command(f, "/work-orders", planned_work(f, "NO-COST") | {"actual_cost": 100}, actor="maintenance_preparer", status=422)
    command(f, "/meter-readings", {
        "asset_id": f.asset_id, "meter_definition_id": 999999, "observed_at": instant(),
        "reading_value": "10", "uom": "h",
    }, actor="maintenance_executor", status=404)


def test_cancellation_is_explicit_and_is_not_work_completion(governed):
    f = governed
    draft = command(f, "/work-orders", planned_work(f, "CANCEL"), actor="maintenance_preparer")
    cancelled = work_action(f, draft, "cancel", actor="maintenance_approver")
    assert cancelled["status"] == "CANCELLED"
    assert cancelled["completed_at"] is None and cancelled["returned_at"] is None
    f.selected["cancelled_work"] = cancelled


def test_missing_or_malformed_command_headers_do_not_create_a_notification(governed):
    f = governed
    root = f"/api/v1/maintenance-management/projects/{f.project_workspace_id}/requests"
    payload = {
        "reason": "Command requires explicit concurrency authority", "asset_id": f.asset_id,
        "code": "HEADERS-" + f.token, "description": "No implicit optimistic command metadata",
    }
    before = get(f, "/requests")["items"]
    for patch, accepted in (
        ({"Idempotency-Key": "o4b-header-" + uuid4().hex}, {428}),
        ({"If-Match": '"0"'}, {422}),
        ({"If-Match": "not-a-version", "Idempotency-Key": "o4b-header-" + uuid4().hex}, {400}),
    ):
        response = f.client.post(root, headers=f.headers["maintenance_preparer"] | patch, json=payload)
        assert response.status_code in accepted, response.text
    assert get(f, "/requests")["items"] == before


def test_pm_compliance_uses_only_explicit_due_events_in_the_observed_cohort(governed):
    f = governed
    signals = get(f, "/signals")
    assert signals["basis"] == "EXPLICIT_RECORDED_DUE_EVENTS_ONLY"
    assert signals["advanced_reliability"] is False
    assert signals["automatic_work_orders"] is False
    assert 0 <= signals["completed_due_events"] <= signals["due_events"]
    if signals["due_events"]:
        assert 0 <= signals["compliance_percent"] <= 100


def test_real_canonical_meter_readings_advance_without_rewriting_o4a_or_creating_work():
    with SessionLocal() as db, TestClient(app) as client:
        f = setup_meter(db, client)
        before = get(f, "/work-orders")["items"]
        highest = db.scalar(text(
            "SELECT max(reading_value) FROM maintenance_meter_readings WHERE tenant_id=5 AND asset_id=3 AND meter_definition_id=1"
        ))
        value = (highest or Decimal("100")) + Decimal("1.00000001")
        selected = []
        payload = {
            "asset_id": f.asset_id, "meter_definition_id": f.meter_definition_id,
            "observed_at": instant(), "reading_value": str(value), "uom": "h",
        }
        try:
            first = command(f, "/meter-readings", payload, actor="maintenance_executor")
            selected.append(first)
            assert Decimal(first["reading_value"]) == value
            command(f, "/meter-readings", payload | {
                "observed_at": instant(), "reading_value": str(value - 1),
            }, actor="maintenance_executor", status=409)
            command(f, "/meter-readings", payload | {
                "observed_at": instant(), "uom": "cycles",
            }, actor="maintenance_executor", status=422)
            command(f, "/meter-readings", payload | {
                "observed_at": instant(3600), "reading_value": str(value + 1),
            }, actor="maintenance_executor", status=422)
            second = command(f, "/meter-readings", payload | {
                "observed_at": instant(), "reading_value": str(value + Decimal("0.00000001")),
            }, actor="maintenance_executor")
            selected.append(second)
            assert Decimal(second["reading_value"]) > Decimal(first["reading_value"])
            assert get(f, "/work-orders")["items"] == before
        finally:
            preservation = preserve(f)
            with (QA / os.environ["O4B_CUT"] / "meter-evidence.json").open("x", encoding="utf-8") as stream:
                json.dump({
                    "tenant_id": f.tenant_id, "workspace_id": f.project_workspace_id,
                    "asset_id": f.asset_id, "meter_definition_id": f.meter_definition_id,
                    "selected": selected, "commands": f.maintenance_http,
                    "ordinary_database_used": False, "project_14_used": False, **preservation,
                }, stream, indent=2)
            assert preservation["native_unchanged"] and preservation["asset_unchanged"]
