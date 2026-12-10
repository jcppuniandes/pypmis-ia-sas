"""Pure O4B lifecycle and strict input contracts, not a PostgreSQL release act."""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.modules.maintenance_management.policy import (
    WORK_TRANSITIONS,
    assert_independent,
    next_work_status,
    pm_compliance,
)
from app.modules.maintenance_management.schemas import (
    CompleteIn,
    ConditionReadingIn,
    FailureEventIn,
    MeterReadingIn,
    RequestIn,
    ResourceUsageIn,
    ReturnServiceIn,
    ScheduleIn,
    TaskExecutionIn,
    WorkOrderIn,
)

REASON = {"reason": "Explicit governed isolated maintenance decision"}
OBSERVED = "2026-11-29T10:00:00-05:00"
DOC = {"document_id": 1, "attachment_id": 1, "source_hash": "a" * 64}
WORK = REASON | {
    "asset_id": 1, "code": "WO-001", "description": "Inspect pump seals",
    "responsible_user_id": 2, "planned_start": OBSERVED,
    "planned_finish": "2026-11-29T12:00:00-05:00",
}


@pytest.mark.parametrize("action,pair", list(WORK_TRANSITIONS.items()))
def test_work_decisions_have_distinct_explicit_source_and_destination(action, pair):
    assert next_work_status(pair[0], action) == pair[1]
    assert pair[0] != pair[1]


@pytest.mark.parametrize("state", ["DRAFT", "APPROVED", "IN_PROGRESS", "COMPLETED", "RETURNED_TO_SERVICE", "CANCELLED"])
@pytest.mark.parametrize("action", ["approve", "start", "complete", "return-service", "cancel", "adopt", "inventory-issue"])
def test_unlisted_or_out_of_sequence_work_transitions_fail_closed(state, action):
    allowed = action in WORK_TRANSITIONS and WORK_TRANSITIONS[action][0] == state
    allowed = allowed or (action == "cancel" and state in {"DRAFT", "APPROVED"})
    if allowed:
        assert isinstance(next_work_status(state, action), str)
    else:
        with pytest.raises(ValueError, match="MAINTENANCE_INVALID_WORK_TRANSITION"):
            next_work_status(state, action)


def test_completion_is_not_return_to_service_and_approval_is_not_start():
    assert next_work_status("DRAFT", "approve") == "APPROVED"
    assert next_work_status("IN_PROGRESS", "complete") == "COMPLETED"
    assert "RETURNED_TO_SERVICE" not in {"APPROVED", "COMPLETED"}


@pytest.mark.parametrize("preparers", [(1,), (None, 1), (2, 1, None), (1, 1)])
def test_same_actor_cannot_make_independent_owner_decision(preparers):
    with pytest.raises(ValueError, match="MAINTENANCE_INDEPENDENT_DECISION_REQUIRED"):
        assert_independent(1, *preparers)
    assert_independent(3, *preparers)


@pytest.mark.parametrize("payload", [REASON, REASON | {"asset_id": 0}, REASON | {"functional_location_id": -1}])
def test_request_requires_a_positive_canonical_subject(payload):
    with pytest.raises(ValidationError):
        RequestIn(**payload, code="MR-001", description="Observed pump leak")


@pytest.mark.parametrize("subject", [{"asset_id": 1}, {"functional_location_id": 2}, {"asset_id": 1, "functional_location_id": 2}])
def test_request_can_target_asset_or_functional_location_or_explicit_both(subject):
    row = RequestIn(**REASON, **subject, code="MR-001", description="Observed pump leak")
    assert row.asset_id or row.functional_location_id


@pytest.mark.parametrize("key,value", [
    ("status", "APPROVED"), ("created_by", 1), ("tenant_id", 7),
    ("source_hash", "a" * 64), ("actual_cost", 100), ("inventory_transaction_id", 1),
    ("cmms_writeback", True), ("p6_activity_id", 1),
])
def test_work_order_input_cannot_inject_authority_or_native_write_metadata(key, value):
    with pytest.raises(ValidationError):
        WorkOrderIn(**(WORK | {key: value}))


@pytest.mark.parametrize("patch", [
    {"planned_start": "2026-11-29T10:00:00"},
    {"planned_finish": "2026-11-29T10:00:00"},
    {"planned_finish": OBSERVED},
    {"planned_finish": "2026-11-29T09:59:59-05:00"},
    {"responsible_user_id": 0}, {"priority": "URGENT_UNCONFIGURED"},
])
def test_work_order_rejects_ambiguous_or_unordered_planning_data(patch):
    with pytest.raises(ValidationError):
        WorkOrderIn(**(WORK | patch))


def test_pm_schedule_requires_exact_template_and_does_not_become_work_order():
    row = ScheduleIn(**REASON, code="PM-01", description="Monthly pump inspection", asset_id=1, template_id=6, due_at=OBSERVED)
    assert row.template_id == 6
    assert "work_order_id" not in row.model_dump()
    with pytest.raises(ValidationError):
        ScheduleIn(**(row.model_dump() | {"template_id": 0}))


@pytest.mark.parametrize("number", ["NaN", "Infinity", "-1", "1.000000001", True])
def test_meter_reading_requires_nonnegative_finite_supported_precision(number):
    with pytest.raises(ValidationError):
        MeterReadingIn(**REASON, asset_id=1, meter_definition_id=1, observed_at=OBSERVED, reading_value=number, uom="h")


def test_meter_reading_preserves_value_unit_and_timezone_without_creating_work_order():
    row = MeterReadingIn(**REASON, asset_id=1, meter_definition_id=1, observed_at=OBSERVED, reading_value="102.500", uom="h")
    assert row.reading_value == Decimal("102.500")
    assert row.uom == "h" and row.observed_at.utcoffset().total_seconds() == -18000
    assert "work_order_id" not in row.model_dump()


@pytest.mark.parametrize("patch", [{"measured_value": "3"}, {"uom": "mm"}])
def test_condition_value_and_unit_must_be_paired(patch):
    with pytest.raises(ValidationError):
        ConditionReadingIn(**REASON, asset_id=1, observed_at=OBSERVED, condition_code="VIBRATION", severity="WARNING", observation="Observed vibration", **patch)


def test_failure_event_is_not_a_work_order_or_automatic_work_request():
    row = FailureEventIn(**REASON, code="FAIL-01", asset_id=1, occurred_at=OBSERVED, symptom="Oil leak", failure_mode="SEAL", effect="Loss of pressure")
    assert "work_order_id" not in row.model_dump() and "request_id" not in row.model_dump()


@pytest.mark.parametrize("kind,resource", [("LABOR", "resource_user_id"), ("EQUIPMENT", "equipment_asset_id"), ("MATERIAL", "material_item_id")])
def test_usage_requires_exactly_its_typed_canonical_resource(kind, resource):
    base = REASON | {"work_order_id": 1, "usage_kind": kind, "quantity": "1.5", "uom": "h", "observed_at": OBSERVED}
    assert ResourceUsageIn(**(base | {resource: 1})).quantity == Decimal("1.5")
    with pytest.raises(ValidationError):
        ResourceUsageIn(**base)
    with pytest.raises(ValidationError):
        ResourceUsageIn(**(base | {"resource_user_id": 1, "equipment_asset_id": 1, "material_item_id": 1}))
    with pytest.raises(ValidationError):
        ResourceUsageIn(**(base | {resource: 1, "actual_cost": 100}))
    with pytest.raises(ValidationError):
        ResourceUsageIn(**(base | {resource: 1, "quantity": 0}))


def test_task_execution_completion_and_service_return_require_documentary_evidence():
    inputs = [
        (TaskExecutionIn, {"work_order_id": 1, "task_code": "INSPECT", "sequence": 1, "result": "PASS", "observed_at": OBSERVED, "observation": "Seal inspected"}),
        (CompleteIn, {"completion_summary": "Maintenance tasks completed"}),
        (ReturnServiceIn, {"service_observation": "Independent return verification"}),
    ]
    for schema, data in inputs:
        with pytest.raises(ValidationError):
            schema(**REASON, **data, evidence_documents=[])
        assert len(schema(**REASON, **data, evidence_documents=[DOC]).evidence_documents) == 1


@pytest.mark.parametrize("due,completed,ratio", [(0, 0, None), (1, 0, 0), (2, 1, 50), (3, 2, 66.67), (5, 5, 100)])
def test_pm_compliance_reports_observed_ratio_without_inventing_zero_population_success(due, completed, ratio):
    assert pm_compliance(due, completed) == {"due_events": due, "completed_due_events": completed, "compliance_percent": ratio}
