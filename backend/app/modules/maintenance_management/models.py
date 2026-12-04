"""O4B facts; canonical asset, users, documents and materials remain references."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.modules.asset_information.base_models import AssetRecord


class SubjectRecord(AssetRecord):
    asset_id: Mapped[int | None] = mapped_column(ForeignKey("asset_equipment.id"), index=True)
    functional_location_id: Mapped[int | None] = mapped_column(ForeignKey("asset_functional_locations.id"), index=True)
    subject_snapshot: Mapped[dict] = mapped_column(JSON)


def subject_constraints(label):
    return (
        CheckConstraint("asset_id IS NOT NULL OR functional_location_id IS NOT NULL", name=f"ck_mm_{label}_subject"),
        CheckConstraint("version>0", name=f"ck_mm_{label}_version"),
    )


class MaintenanceRequest(SubjectRecord, Base):
    __tablename__ = "maintenance_requests"
    code: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(24), default="OPEN")
    __table_args__ = subject_constraints("request") + (
        UniqueConstraint("tenant_id", "project_workspace_id", "code", name="uq_mm_request_code"),
        CheckConstraint("status='OPEN'", name="ck_mm_request_status"),
        CheckConstraint("priority IN ('LOW','NORMAL','HIGH','CRITICAL')", name="ck_mm_request_priority"),
    )


class PreventiveMaintenanceSchedule(SubjectRecord, Base):
    __tablename__ = "maintenance_pm_schedules"
    code: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text)
    template_id: Mapped[int] = mapped_column(ForeignKey("asset_maintenance_plan_templates.id"))
    template_snapshot: Mapped[dict] = mapped_column(JSON)
    due_at: Mapped[datetime] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(24), default="DRAFT")
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("user_accounts.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime)
    __table_args__ = subject_constraints("schedule") + (
        UniqueConstraint("tenant_id", "project_workspace_id", "code", name="uq_mm_pm_code"),
        CheckConstraint("status IN ('DRAFT','APPROVED')", name="ck_mm_pm_status"),
        CheckConstraint(
            "status='DRAFT' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL AND approved_by<>created_by)",
            name="ck_mm_pm_approval",
        ),
    )


class PMDueEvent(SubjectRecord, Base):
    __tablename__ = "maintenance_pm_due_events"
    schedule_id: Mapped[int] = mapped_column(ForeignKey("maintenance_pm_schedules.id"))
    schedule_reference: Mapped[dict] = mapped_column(JSON)
    due_at: Mapped[datetime] = mapped_column(DateTime)
    __table_args__ = subject_constraints("due") + (
        UniqueConstraint("tenant_id", "schedule_id", "due_at", name="uq_mm_pm_due"),
    )


class FailureEvent(SubjectRecord, Base):
    __tablename__ = "maintenance_failure_events"
    code: Mapped[str] = mapped_column(String(120))
    occurred_at: Mapped[datetime] = mapped_column(DateTime)
    symptom: Mapped[str] = mapped_column(Text)
    failure_mode: Mapped[str] = mapped_column(String(160))
    effect: Mapped[str] = mapped_column(Text)
    evidence_documents: Mapped[list] = mapped_column(JSON)
    __table_args__ = subject_constraints("failure") + (
        UniqueConstraint("tenant_id", "project_workspace_id", "code", name="uq_mm_failure_code"),
    )


class WorkOrder(SubjectRecord, Base):
    __tablename__ = "maintenance_work_orders"
    code: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(16))
    request_id: Mapped[int | None] = mapped_column(ForeignKey("maintenance_requests.id"))
    due_event_id: Mapped[int | None] = mapped_column(ForeignKey("maintenance_pm_due_events.id"), unique=True)
    failure_event_id: Mapped[int | None] = mapped_column(ForeignKey("maintenance_failure_events.id"))
    origin_snapshot: Mapped[dict] = mapped_column(JSON)
    responsible_user_id: Mapped[int] = mapped_column(ForeignKey("user_accounts.id"))
    planned_start: Mapped[datetime] = mapped_column(DateTime)
    planned_finish: Mapped[datetime] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(32), default="DRAFT")
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("user_accounts.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime)
    started_by: Mapped[int | None] = mapped_column(ForeignKey("user_accounts.id"))
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    completed_by: Mapped[int | None] = mapped_column(ForeignKey("user_accounts.id"))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    returned_by: Mapped[int | None] = mapped_column(ForeignKey("user_accounts.id"))
    returned_at: Mapped[datetime | None] = mapped_column(DateTime)
    __table_args__ = subject_constraints("wo") + (
        UniqueConstraint("tenant_id", "project_workspace_id", "code", name="uq_mm_work_order_code"),
        CheckConstraint("priority IN ('LOW','NORMAL','HIGH','CRITICAL')", name="ck_mm_work_priority"),
        CheckConstraint("planned_finish>planned_start", name="ck_mm_work_dates"),
        CheckConstraint(
            "status IN ('DRAFT','APPROVED','IN_PROGRESS','COMPLETED','RETURNED_TO_SERVICE','CANCELLED')",
            name="ck_mm_work_state",
        ),
        CheckConstraint(
            "status IN ('DRAFT','CANCELLED') OR (approved_by IS NOT NULL AND approved_at IS NOT NULL AND approved_by<>created_by)",
            name="ck_mm_work_approval",
        ),
        CheckConstraint(
            "status NOT IN ('IN_PROGRESS','COMPLETED','RETURNED_TO_SERVICE') OR (started_by IS NOT NULL AND started_at IS NOT NULL AND started_at>=approved_at)",
            name="ck_mm_work_start",
        ),
        CheckConstraint(
            "status NOT IN ('COMPLETED','RETURNED_TO_SERVICE') OR (completed_by IS NOT NULL AND completed_at IS NOT NULL AND completed_at>=started_at)",
            name="ck_mm_work_completion",
        ),
        CheckConstraint(
            "status<>'RETURNED_TO_SERVICE' OR (returned_by IS NOT NULL AND returned_at IS NOT NULL AND returned_at>=completed_at AND returned_by<>completed_by AND returned_by<>started_by)",
            name="ck_mm_work_return",
        ),
    )


class MeterReading(SubjectRecord, Base):
    __tablename__ = "maintenance_meter_readings"
    meter_definition_id: Mapped[int] = mapped_column(ForeignKey("asset_meter_definitions.id"))
    definition_snapshot: Mapped[dict] = mapped_column(JSON)
    observed_at: Mapped[datetime] = mapped_column(DateTime)
    reading_value: Mapped[Decimal] = mapped_column(Numeric(24, 8))
    uom: Mapped[str] = mapped_column(String(40))
    evidence_documents: Mapped[list] = mapped_column(JSON)
    __table_args__ = subject_constraints("meter") + (
        UniqueConstraint("tenant_id", "asset_id", "meter_definition_id", "observed_at", name="uq_mm_meter_observed"),
        CheckConstraint("reading_value>=0 AND asset_id IS NOT NULL", name="ck_mm_meter_value"),
    )


class ConditionReading(SubjectRecord, Base):
    __tablename__ = "maintenance_condition_readings"
    observed_at: Mapped[datetime] = mapped_column(DateTime)
    condition_code: Mapped[str] = mapped_column(String(120))
    severity: Mapped[str] = mapped_column(String(16))
    observation: Mapped[str] = mapped_column(Text)
    measured_value: Mapped[Decimal | None] = mapped_column(Numeric(24, 8))
    uom: Mapped[str | None] = mapped_column(String(40))
    evidence_documents: Mapped[list] = mapped_column(JSON)
    __table_args__ = subject_constraints("condition") + (
        CheckConstraint("severity IN ('NORMAL','WARNING','CRITICAL')", name="ck_mm_condition_severity"),
        CheckConstraint("(measured_value IS NULL)=(uom IS NULL)", name="ck_mm_condition_unit"),
    )


class WorkFact(AssetRecord):
    work_order_id: Mapped[int] = mapped_column(ForeignKey("maintenance_work_orders.id"), index=True)
    work_order_reference: Mapped[dict] = mapped_column(JSON)
    observed_at: Mapped[datetime] = mapped_column(DateTime)
    evidence_documents: Mapped[list] = mapped_column(JSON)


class TaskExecution(WorkFact, Base):
    __tablename__ = "maintenance_task_executions"
    task_code: Mapped[str] = mapped_column(String(120))
    sequence: Mapped[int] = mapped_column()
    result: Mapped[str] = mapped_column(String(24))
    observation: Mapped[str] = mapped_column(Text)
    __table_args__ = (
        UniqueConstraint("tenant_id", "work_order_id", "task_code", name="uq_mm_task_execution"),
        UniqueConstraint("tenant_id", "work_order_id", "sequence", name="uq_mm_task_sequence"),
        CheckConstraint("sequence>0 AND result IN ('PASS','FAIL','NOT_APPLICABLE')", name="ck_mm_task_result"),
    )


class ResourceUsage(WorkFact, Base):
    __tablename__ = "maintenance_resource_usages"
    usage_kind: Mapped[str] = mapped_column(String(16))
    quantity: Mapped[Decimal] = mapped_column(Numeric(24, 8))
    uom: Mapped[str] = mapped_column(String(40))
    resource_user_id: Mapped[int | None] = mapped_column(ForeignKey("user_accounts.id"))
    equipment_asset_id: Mapped[int | None] = mapped_column(ForeignKey("asset_equipment.id"))
    material_item_id: Mapped[int | None] = mapped_column(ForeignKey("procurement_material_items.id"))
    resource_snapshot: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (
        CheckConstraint("quantity>0", name="ck_mm_usage_quantity"),
        CheckConstraint(
            "(usage_kind='LABOR' AND resource_user_id IS NOT NULL AND equipment_asset_id IS NULL AND material_item_id IS NULL) OR "
            "(usage_kind='EQUIPMENT' AND resource_user_id IS NULL AND equipment_asset_id IS NOT NULL AND material_item_id IS NULL) OR "
            "(usage_kind='MATERIAL' AND resource_user_id IS NULL AND equipment_asset_id IS NULL AND material_item_id IS NOT NULL)",
            name="ck_mm_usage_typed_resource",
        ),
    )


class WorkCompletion(WorkFact, Base):
    __tablename__ = "maintenance_work_completions"
    completion_summary: Mapped[str] = mapped_column(Text)
    execution_snapshot: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (UniqueConstraint("tenant_id", "work_order_id", name="uq_mm_work_completion"),)


class ServiceReturn(WorkFact, Base):
    __tablename__ = "maintenance_service_returns"
    completion_id: Mapped[int] = mapped_column(ForeignKey("maintenance_work_completions.id"))
    completion_reference: Mapped[dict] = mapped_column(JSON)
    service_observation: Mapped[str] = mapped_column(Text)
    __table_args__ = (UniqueConstraint("tenant_id", "work_order_id", name="uq_mm_service_return"),)


class MaintenanceHistory(AssetRecord, Base):
    __tablename__ = "maintenance_history"
    asset_id: Mapped[int | None] = mapped_column(ForeignKey("asset_equipment.id"), index=True)
    functional_location_id: Mapped[int | None] = mapped_column(ForeignKey("asset_functional_locations.id"), index=True)
    work_order_id: Mapped[int | None] = mapped_column(ForeignKey("maintenance_work_orders.id"), index=True)
    entity_type: Mapped[str] = mapped_column(String(80))
    entity_id: Mapped[int] = mapped_column()
    entity_version: Mapped[int] = mapped_column()
    event_type: Mapped[str] = mapped_column(String(80))
    reason: Mapped[str] = mapped_column(Text)
    snapshot_json: Mapped[dict] = mapped_column(JSON)


COLLECTIONS = {
    "requests": MaintenanceRequest,
    "work-orders": WorkOrder,
    "schedules": PreventiveMaintenanceSchedule,
    "due-events": PMDueEvent,
    "meter-readings": MeterReading,
    "condition-readings": ConditionReading,
    "failure-events": FailureEvent,
    "task-executions": TaskExecution,
    "resource-usages": ResourceUsage,
    "work-completions": WorkCompletion,
    "service-returns": ServiceReturn,
    "history": MaintenanceHistory,
}
MODELS = tuple(COLLECTIONS.values())
