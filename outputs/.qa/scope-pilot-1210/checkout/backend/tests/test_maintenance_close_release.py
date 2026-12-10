"""O4B.CLOSE real PostgreSQL lifecycle, semantics and negative controls."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from tests.maintenance_close_fixture import (
    QA,
    REASON,
    assert_gets_read_only,
    call,
    command,
    get,
    native_mutations,
    save,
    setup_close,
    setup_meter_close,
    temporary_source,
    threaded,
)
from tests.operational_context_fixture import fixture_headers

from app.core.time import utc_now
from app.database.session import SessionLocal
from app.domain.models import Document, UserAccount, WorkspaceModuleSetting
from app.main import app
from app.modules.asset_information.foundation_models import MaintenancePlanTemplate
from app.modules.asset_information.service import AssetInformationService

pytestmark = pytest.mark.skipif(os.getenv("PYPMIS_O4B_CLOSE_FIXTURE") != "disposable-only",
                                reason="Explicit literal isolated O4B.CLOSE PostgreSQL required")


def instant(seconds=0):
    return (datetime.now(UTC) + timedelta(seconds=seconds)).isoformat()


@pytest.fixture(scope="module")
def f():
    with SessionLocal() as db, TestClient(app) as client:
        context = setup_close(db, client)
        try:
            yield context
        finally:
            assert_gets_read_only(context)
            assert not native_mutations(context), native_mutations(context)
            save(context, context.selected, QA / "postgres" / os.environ["MAINTENANCE_CLOSE_CUT"])


def work_payload(f, name, **extra):
    return {"asset_id": f.asset_id, "functional_location_id": f.location_id,
            "code": f"CLOSE-{f.close_token}-{name}", "description": "Governed maintenance CLOSE inspection",
            "priority": "HIGH", "responsible_user_id": f.actor_ids["maintenance_executor"],
            "planned_start": instant(-10), "planned_finish": instant(3600), **extra}


def action(f, row, name, *, actor, status=200, payload=None, key=None):
    return command(f, f"/work-orders/{row['id']}/{name}", actor=actor, version=row["version"],
                   status=status, payload=payload, key=key)


def started(f, name, *, executor="maintenance_executor", **extra):
    work = command(f, "/work-orders", work_payload(f, name, **extra), actor="maintenance_preparer")
    work = action(f, work, "approve", actor="maintenance_approver")
    return action(f, work, "start", actor=executor)


def task(f, work, code="INSPECT", result="PASS", *, actor="maintenance_executor", sequence=1):
    return command(f, "/task-executions", {
        "work_order_id": work["id"], "task_code": code, "sequence": sequence, "result": result,
        "observed_at": instant(), "observation": "Recorded real inspection result for CLOSE",
        "evidence_documents": [f.completion_document],
    }, actor=actor, version=work["version"])


def completion(f, work, *, actor="maintenance_executor", status=200):
    return action(f, work, "complete", actor=actor, status=status, payload={
        "completion_summary": "Technical maintenance tasks completed with recorded evidence",
        "evidence_documents": [f.completion_document],
    })


def return_service(f, work, *, actor="maintenance_return_acceptor", status=200):
    return action(f, work, "return-service", actor=actor, status=status, payload={
        "service_observation": "Independent physical verification authorizes return to service",
        "evidence_documents": [f.completion_document],
    })


def orders_count(f):
    return f.db.scalar(text("SELECT count(*) FROM maintenance_work_orders WHERE tenant_id=:tenant"),
                       {"tenant": f.tenant_id})


def test_request_failure_and_pm_due_event_have_no_automatic_work_authority(f):
    count = orders_count(f)
    notice = command(f, "/requests", {
        "code": f"NOTICE-{f.close_token}", "asset_id": f.asset_id, "description": "Seal leak needs inspection",
        "priority": "HIGH",
    }, actor="maintenance_preparer")
    failure = command(f, "/failure-events", {
        "code": f"FAILURE-{f.close_token}", "asset_id": f.asset_id, "occurred_at": instant(-1),
        "symptom": "Seal leak", "failure_mode": "SEAL_FAILURE", "effect": "Reduced pressure",
        "evidence_documents": [f.completion_document],
    }, actor="maintenance_executor")
    schedule = command(f, "/schedules", {
        "code": f"PM-{f.close_token}", "asset_id": f.asset_id, "template_id": f.template_id,
        "description": "One explicit PM occurrence, not a recurring scheduler", "due_at": instant(-1),
    }, actor="maintenance_preparer")
    command(f, f"/schedules/{schedule['id']}/generate-due-event", actor="maintenance_preparer",
            version=schedule["version"], status=409)
    approved = command(f, f"/schedules/{schedule['id']}/approve", actor="maintenance_approver",
                       version=schedule["version"], status=200)
    key = "close-pm-due-" + uuid4().hex
    due = command(f, f"/schedules/{schedule['id']}/generate-due-event", actor="maintenance_preparer",
                  version=approved["version"], key=key)
    assert command(f, f"/schedules/{schedule['id']}/generate-due-event", actor="maintenance_preparer",
                   version=approved["version"], key=key) == due
    assert due["schedule_id"] == approved["id"] and due["schedule_reference"]["version"] == approved["version"]
    assert orders_count(f) == count
    f.selected.update(notification=notice, failure=failure, schedule=approved, due=due)


def test_order_approval_start_and_complete_are_not_the_same_decision(f):
    work = command(f, "/work-orders", work_payload(
        f, "CRITICAL", request_id=f.selected["notification"]["id"], due_event_id=f.selected["due"]["id"],
        failure_event_id=f.selected["failure"]["id"]), actor="maintenance_preparer")
    assert work["status"] == "DRAFT" and work["version"] == 1
    action(f, work, "start", actor="maintenance_executor", status=409)
    completion(f, work, status=409)
    action(f, work, "approve", actor="maintenance_preparer", status=403)
    approved = action(f, work, "approve", actor="maintenance_approver")
    assert approved["status"] == "APPROVED" and approved["started_at"] is None
    running = action(f, approved, "start", actor="maintenance_executor")
    assert running["status"] == "IN_PROGRESS" and running["completed_at"] is None
    completion(f, running, status=409)
    return_service(f, running, status=409)
    f.selected["critical_started"] = running


def test_execution_captures_three_resource_kinds_and_signed_condition_without_native_writes(f):
    work = f.selected["critical_started"]
    planned = work["origin_snapshot"]["job_plan"]["tasks"]
    assert planned
    executed = [task(f, work, row["code"], sequence=i) for i, row in enumerate(planned, 1)]
    consumed = []
    for kind, field, identity, unit in (
        ("LABOR", "resource_user_id", f.actor_ids["maintenance_executor"], "h"),
        ("EQUIPMENT", "equipment_asset_id", f.asset_id, "h"),
        ("MATERIAL", "material_item_id", f.asset_material_id, "EA"),
    ):
        consumed.append(command(f, "/resource-usages", {
            "work_order_id": work["id"], "usage_kind": kind, field: identity,
            "quantity": "1.12345678", "uom": unit, "observed_at": instant(),
            "evidence_documents": [f.completion_document],
        }, actor="maintenance_executor", version=work["version"]))
    condition = command(f, "/condition-readings", {
        "asset_id": f.asset_id, "condition_code": "TEMPERATURE", "severity": "NORMAL",
        "observed_at": instant(), "observation": "Signed observed temperature",
        "measured_value": "-12.12345678", "uom": "degC", "evidence_documents": [f.completion_document],
    }, actor="maintenance_executor")
    assert Decimal(condition["measured_value"]) == Decimal("-12.12345678")
    assert all(Decimal(row["quantity"]) == Decimal("1.12345678") for row in consumed)
    assert all("actual_cost" not in row and "inventory_transaction_id" not in row for row in consumed)
    f.selected.update(tasks=executed, usage=consumed, condition=condition)


def test_technical_completion_and_independent_service_return_leave_immutable_history(f):
    work = f.selected["critical_started"]
    completed = completion(f, work)
    assert completed["status"] == "COMPLETED" and completed["returned_at"] is None
    technical = get(f, "/work-completions", params={"work_order_id": work["id"]})["items"][0]
    assert technical["execution_snapshot"]["tasks"] and len(technical["execution_snapshot"]["usages"]) == 3
    returned = return_service(f, completed)
    assert returned["status"] == "RETURNED_TO_SERVICE"
    assert returned["returned_by"] not in {returned["started_by"], returned["completed_by"]}
    history = get(f, "/history", params={"work_order_id": work["id"]})["items"]
    assert any(row["event_type"] == "work.complete" for row in history)
    assert any(row["event_type"] == "work.return-service" for row in history)
    f.selected.update(critical_order=returned, technical_completion=technical, history=history)


def test_reader_no_permission_foreign_tenant_workspace_and_subject_are_rejected(f):
    payload = {"asset_id": f.asset_id, "code": f"DENIED-{f.close_token}", "description": "Denied command"}
    command(f, "/requests", payload, actor="maintenance_reader", status=403)
    user = UserAccount(tenant_id=f.tenant_id, email=f"no-maint-{f.close_token}@close.test",
                       full_name="No maintenance permission", status="active")
    f.db.add(user)
    f.db.commit()
    f.users["no_permission"], f.headers["no_permission"] = user, fixture_headers(user)
    f.actor_ids["no_permission"] = user.id
    command(f, "/requests", payload, actor="no_permission", status=403)
    command(f, "/requests", payload, actor="foreign", status=403)
    cross = call(f, "GET", f"/work-orders/{f.selected['critical_order']['id']}",
                 workspace=f.workspaces["other_project"].id)
    assert cross.status_code in {403, 404, 409}
    command(f, "/requests", payload | {"asset_id": 3}, actor="maintenance_preparer", status=404)


def test_disabled_module_rejects_queries_and_commands_without_retaining_fixture_mutation(f):
    def disable(_connection, db):
        row = db.scalar(select(WorkspaceModuleSetting).where(
            WorkspaceModuleSetting.tenant_id == f.tenant_id,
            WorkspaceModuleSetting.workspace_id == f.project_workspace_id,
            WorkspaceModuleSetting.module_key == "maintenance-management"))
        if row:
            row.enabled = False
        else:
            db.add(WorkspaceModuleSetting(tenant_id=f.tenant_id, workspace_id=f.project_workspace_id,
                                         module_key="maintenance-management", enabled=False,
                                         updated_by_user_id=f.actor_ids["admin"]))
    with temporary_source(f, disable):
        get(f, "/dashboard", status=409)
        command(f, "/requests", {"asset_id": f.asset_id, "code": f"DISABLED-{f.close_token}",
                "description": "Module disabled"}, actor="maintenance_preparer", status=409)
    assert get(f, "/dashboard")


def test_stale_etag_and_reused_key_different_payload_fail_closed(f):
    payload = work_payload(f, "KEY")
    key = "close-replay-" + uuid4().hex
    first = command(f, "/work-orders", payload, actor="maintenance_preparer", key=key)
    assert command(f, "/work-orders", payload, actor="maintenance_preparer", key=key) == first
    command(f, "/work-orders", payload | {"description": "Changed semantic command"},
            actor="maintenance_preparer", key=key, status=409)
    command(f, f"/work-orders/{first['id']}/approve", actor="maintenance_approver", version=99, status=412)
    assert get(f, f"/work-orders/{first['id']}")["status"] == "DRAFT"
    f.selected["idempotent"] = first


def test_simultaneous_same_key_and_competing_approval_do_not_duplicate_work(f):
    payload = REASON | work_payload(f, "CONCURRENT")
    key, barrier = "close-concurrent-" + uuid4().hex, Barrier(2)
    def create(_):
        with TestClient(app) as client:
            barrier.wait(timeout=10)
            return call(threaded(f, client), "POST", "/work-orders", actor="maintenance_preparer", payload=payload, key=key)
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(create, range(2)))
    assert [row.status_code for row in responses] == [201, 201]
    assert responses[0].json() == responses[1].json()
    work = responses[0].json()
    assert f.db.scalar(text("SELECT count(*) FROM maintenance_work_orders WHERE tenant_id=:tenant AND code=:code"),
                       {"tenant": f.tenant_id, "code": work["code"]}) == 1
    barrier = Barrier(2)
    def approve(_):
        with TestClient(app) as client:
            barrier.wait(timeout=10)
            return call(threaded(f, client), "POST", f"/work-orders/{work['id']}/approve",
                        actor="maintenance_approver", version=work["version"], payload=REASON)
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(approve, range(2)))
    assert sorted(row.status_code for row in responses) == [200, 412]
    f.selected["concurrent_order"] = get(f, f"/work-orders/{work['id']}")


def test_same_actor_with_multiple_duties_cannot_self_approve_or_return(f):
    work = command(f, "/work-orders", work_payload(f, "SELF"), actor="admin")
    action(f, work, "approve", actor="admin", status=403)
    work = action(f, work, "approve", actor="maintenance_approver")
    running = action(f, work, "start", actor="admin")
    task(f, running, actor="admin")
    complete = completion(f, running, actor="admin")
    rejected = return_service(f, complete, actor="admin", status=403)
    assert rejected["detail"]["code"] == "MAINTENANCE_INDEPENDENT_DECISION_REQUIRED"
    f.selected["same_actor_completion"] = complete


def test_fail_is_irreversible_and_blocks_completion_without_recovery_or_evidence_deletion(f):
    work = started(f, "FAIL")
    failed = task(f, work, result="FAIL")
    completion(f, work, status=409)
    command(f, "/task-executions", {
        "work_order_id": work["id"], "task_code": "INSPECT", "sequence": 1, "result": "PASS",
        "observed_at": instant(), "observation": "Prohibited overwrite of recorded FAIL",
        "evidence_documents": [f.completion_document],
    }, actor="maintenance_executor", version=work["version"], status=409)
    assert get(f, f"/task-executions/{failed['id']}")["result"] == "FAIL"
    completion(f, work, status=409)
    assert get(f, f"/work-orders/{work['id']}")["status"] == "IN_PROGRESS"
    f.selected["irreversible_fail"] = {"work_order": work, "task": failed,
                                       "limitation": "No rework/supersession in O4B; O4B.1 is not authorized here"}


def test_stale_cde_evidence_blocks_completion_and_is_restored_by_fixture_rollback(f):
    work = started(f, "CDE")
    task(f, work)
    def stale(connection, _db):
        connection.execute(Document.__table__.update().where(Document.id == f.completion_document["document_id"])
                           .values(status="superseded"))
    with temporary_source(f, stale):
        denied = completion(f, work, status=409)
        assert "CDE" in denied["detail"]["code"] or "DOCUMENT" in denied["detail"]["code"]
    assert get(f, f"/work-orders/{work['id']}")["status"] == "IN_PROGRESS"
    f.selected["cde_restored_completion"] = completion(f, work)


def test_foreign_resources_template_and_meter_do_not_cross_authority(f):
    work = started(f, "FOREIGN")
    command(f, "/resource-usages", {
        "work_order_id": work["id"], "usage_kind": "LABOR", "resource_user_id": f.actor_ids["foreign"],
        "quantity": "1", "uom": "h", "observed_at": instant(),
    }, actor="maintenance_executor", version=work["version"], status=422)
    command(f, "/resource-usages", {
        "work_order_id": work["id"], "usage_kind": "EQUIPMENT", "equipment_asset_id": 3,
        "quantity": "1", "uom": "h", "observed_at": instant(),
    }, actor="maintenance_executor", version=work["version"], status=404)
    command(f, "/schedules", {
        "code": f"FOREIGN-PM-{f.close_token}", "asset_id": f.asset_id, "template_id": 1,
        "description": "Foreign canonical template", "due_at": instant(-1),
    }, actor="maintenance_preparer", status=404)
    command(f, "/meter-readings", {
        "asset_id": f.asset_id, "meter_definition_id": 1, "observed_at": instant(), "reading_value": "99", "uom": "h",
    }, actor="maintenance_executor", status=404)


def test_expired_o4a_template_is_rejected_in_real_rolled_back_postgres_source_variation(f):
    def expired(_connection, db):
        original = db.get(MaintenancePlanTemplate, f.template_id)
        values = {c.key: getattr(original, c.key) for c in original.__table__.columns
                  if c.key not in {"id", "source_hash"}}
        subject = AssetInformationService(db, f.tenant_id, f.actor_ids["admin"])._foundation_target(
            f.project_workspace_id, asset_id=f.asset_id)
        values.update(candidate_id=None, asset_id=f.asset_id, version=1, code=f"EXPIRED-{f.close_token}",
                      status="APPROVED", supersedes_id=None, subject_snapshot=subject,
                      effective_from=utc_now() - timedelta(days=3), effective_to=utc_now() - timedelta(days=1),
                      created_at=utc_now() - timedelta(days=3), updated_at=utc_now() - timedelta(days=2))
        row = MaintenancePlanTemplate(**values)
        db.add(row)
        db.flush()
        return row.id
    with temporary_source(f, expired) as identity:
        denied = command(f, "/schedules", {
            "code": f"EXPIRED-PM-{f.close_token}", "asset_id": f.asset_id, "template_id": identity,
            "description": "Expired canonical plan must not authorize PM execution", "due_at": instant(-1),
        }, actor="maintenance_preparer", status=409)
        assert denied["detail"]["code"] == "ASSET_FOUNDATION_EXPIRED"


def test_accepted_terminal_facts_are_immutable_and_cannot_be_reopened(f):
    work = f.selected["critical_order"]
    action(f, work, "start", actor="maintenance_executor", status=409)
    task_id = f.selected["tasks"][0]["id"]
    for statement in (
        "UPDATE maintenance_task_executions SET observation='forbidden' WHERE id=:id",
        "DELETE FROM maintenance_task_executions WHERE id=:id",
    ):
        with pytest.raises(DBAPIError), f.db.begin_nested():
            f.db.execute(text(statement), {"id": task_id})
    f.db.rollback()
    assert get(f, f"/task-executions/{task_id}")["result"] == "PASS"
    assert get(f, f"/work-orders/{work['id']}")["status"] == "RETURNED_TO_SERVICE"


def test_canonical_meter_exact_precision_decreasing_wrong_unit_future_and_no_automatic_orders():
    with SessionLocal() as db, TestClient(app) as client:
        f = setup_meter_close(db, client)
        before = orders_count(f)
        value = db.scalar(text("SELECT max(reading_value) FROM maintenance_meter_readings WHERE tenant_id=5 AND asset_id=3"))
        value = (value or Decimal("200")) + Decimal("1.12345678")
        selected = []
        try:
            payload = {"asset_id": 3, "meter_definition_id": 1, "observed_at": instant(),
                       "reading_value": str(value), "uom": "h"}
            first = command(f, "/meter-readings", payload, actor="maintenance_executor")
            selected.append(first)
            assert Decimal(first["reading_value"]) == value
            command(f, "/meter-readings", payload | {"observed_at": instant(), "reading_value": str(value - 1)},
                    actor="maintenance_executor", status=409)
            command(f, "/meter-readings", payload | {"observed_at": instant(), "uom": "cycles"},
                    actor="maintenance_executor", status=422)
            command(f, "/meter-readings", payload | {"observed_at": instant(3600)}, actor="maintenance_executor", status=422)
            second = command(f, "/meter-readings", payload | {"observed_at": instant(),
                "reading_value": str(value + Decimal("0.00000001"))}, actor="maintenance_executor")
            selected.append(second)
            assert Decimal(second["reading_value"]) - Decimal(first["reading_value"]) == Decimal("0.00000001")
            assert orders_count(f) == before
            get(f, "/meter-readings")
        finally:
            assert_gets_read_only(f)
            assert not native_mutations(f)
            save(f, {"meter_readings": selected}, QA / "postgres" / os.environ["MAINTENANCE_CLOSE_CUT"] / "meter")
