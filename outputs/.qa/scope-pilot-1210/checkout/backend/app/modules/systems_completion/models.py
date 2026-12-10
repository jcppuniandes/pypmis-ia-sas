"""Concrete O3C completion facts, scoped canonical links and frozen executions."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    event,
    inspect,
    select,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utc_now
from app.database.session import Base
from app.modules.field_operations.service import record_hash
from app.modules.scope_foundation.models import ScopeRecord

completion_hash = record_hash


class CompletionRecord(ScopeRecord):
    updated_by: Mapped[int] = mapped_column(ForeignKey("user_accounts.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    configuration_id: Mapped[int] = mapped_column(ForeignKey("admin_configurations.id"))
    configuration_hash: Mapped[str] = mapped_column(String(64))
    source_hash: Mapped[str] = mapped_column(String(64), default="")


class ApprovedDefinition:
    revision: Mapped[int] = mapped_column(default=1)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    effective_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(24), default="DRAFT")
    submitted_by: Mapped[int | None] = mapped_column(ForeignKey("user_accounts.id"))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("user_accounts.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime)
    document_references: Mapped[list] = mapped_column(JSON, default=list)


class SystemizationPlan(ApprovedDefinition, CompletionRecord, Base):
    __tablename__ = "completion_systemization_plans"
    code: Mapped[str] = mapped_column(String(120))
    mapping_strategy: Mapped[str] = mapped_column(Text)
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("completion_systemization_plans.id"), unique=True)
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "project_workspace_id", "code", "revision", name="uq_completion_systemization_revision"
        ),
        CheckConstraint(
            "revision>0 AND status IN ('DRAFT','SUBMITTED','APPROVED')", name="ck_completion_systemization_state"
        ),
    )


class CompletionSystem(ApprovedDefinition, CompletionRecord, Base):
    __tablename__ = "completion_systems"
    systemization_plan_id: Mapped[int] = mapped_column(ForeignKey("completion_systemization_plans.id"))
    system_code: Mapped[str] = mapped_column(String(120))
    system_type: Mapped[str] = mapped_column(String(80))
    discipline: Mapped[str] = mapped_column(String(80), default="GENERAL")
    responsible_user_id: Mapped[int] = mapped_column(ForeignKey("user_accounts.id"))
    location_reference: Mapped[dict | None] = mapped_column(JSON)
    parent_system_id: Mapped[int | None] = mapped_column(ForeignKey("completion_systems.id"))
    planned_completion_date: Mapped[date | None] = mapped_column(Date)
    planned_startup_date: Mapped[date | None] = mapped_column(Date)
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("completion_systems.id"), unique=True)
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "project_workspace_id", "system_code", "revision", name="uq_completion_system_revision"
        ),
        CheckConstraint("revision>0 AND status IN ('DRAFT','SUBMITTED','APPROVED')", name="ck_completion_system_state"),
        CheckConstraint("parent_system_id IS NULL OR parent_system_id<>id", name="ck_completion_system_parent"),
    )


class CompletionSubsystem(ApprovedDefinition, CompletionRecord, Base):
    __tablename__ = "completion_subsystems"
    system_id: Mapped[int] = mapped_column(ForeignKey("completion_systems.id"))
    subsystem_code: Mapped[str] = mapped_column(String(120))
    discipline: Mapped[str] = mapped_column(String(80), default="GENERAL")
    responsible_user_id: Mapped[int] = mapped_column(ForeignKey("user_accounts.id"))
    location_reference: Mapped[dict | None] = mapped_column(JSON)
    planned_completion_date: Mapped[date | None] = mapped_column(Date)
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("completion_subsystems.id"), unique=True)
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "project_workspace_id",
            "system_id",
            "subsystem_code",
            "revision",
            name="uq_completion_subsystem_revision",
        ),
        CheckConstraint(
            "revision>0 AND status IN ('DRAFT','SUBMITTED','APPROVED')", name="ck_completion_subsystem_state"
        ),
    )


class Target:
    system_id: Mapped[int] = mapped_column(ForeignKey("completion_systems.id"))
    subsystem_id: Mapped[int | None] = mapped_column(ForeignKey("completion_subsystems.id"))


class SystemBoundary(Target, CompletionRecord, Base):
    __tablename__ = "completion_boundaries"
    boundary_code: Mapped[str] = mapped_column(String(120))
    boundary_type: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(Text)
    interface_references: Mapped[list] = mapped_column(JSON, default=list)
    document_references: Mapped[list] = mapped_column(JSON)
    effective_at: Mapped[datetime] = mapped_column(DateTime)
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("completion_boundaries.id"), unique=True)
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "project_workspace_id",
            "system_id",
            "boundary_code",
            "version",
            name="uq_completion_boundary_stream",
        ),
    )


class CompletionMapping(Target, CompletionRecord, Base):
    __tablename__ = "completion_mappings"
    mapping_code: Mapped[str] = mapped_column(String(120))
    mapping_type: Mapped[str] = mapped_column(String(80))
    target_reference: Mapped[dict] = mapped_column(JSON)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(24, 8))
    uom: Mapped[str | None] = mapped_column(String(40))
    effective_at: Mapped[datetime] = mapped_column(DateTime)
    action: Mapped[str] = mapped_column(String(12), default="SET")
    reason: Mapped[str] = mapped_column(Text)
    document_references: Mapped[list] = mapped_column(JSON)
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("completion_mappings.id"), unique=True)
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "project_workspace_id",
            "system_id",
            "mapping_code",
            "version",
            name="uq_completion_mapping_stream",
        ),
        CheckConstraint(
            "action IN ('SET','REMOVE') AND (quantity IS NULL OR quantity>0)", name="ck_completion_mapping_values"
        ),
    )


class CompletionPackage(Target, ApprovedDefinition, CompletionRecord, Base):
    __tablename__ = "completion_packages"
    package_code: Mapped[str] = mapped_column(String(120))
    discipline: Mapped[str] = mapped_column(String(80), default="GENERAL")
    responsible_user_id: Mapped[int] = mapped_column(ForeignKey("user_accounts.id"))
    completion_type: Mapped[str] = mapped_column(String(80))
    planned_date: Mapped[date | None] = mapped_column(Date)
    requirements_snapshot: Mapped[list] = mapped_column(JSON, default=list)
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("completion_packages.id"), unique=True)
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "project_workspace_id", "package_code", "revision", name="uq_completion_package_revision"
        ),
        CheckConstraint(
            "revision>0 AND status IN ('DRAFT','SUBMITTED','APPROVED')", name="ck_completion_package_state"
        ),
    )


class CompletionItem(Target, CompletionRecord, Base):
    __tablename__ = "completion_items"
    package_id: Mapped[int] = mapped_column(ForeignKey("completion_packages.id"))
    item_code: Mapped[str] = mapped_column(String(120))
    title: Mapped[str] = mapped_column(String(300))
    item_type: Mapped[str] = mapped_column(String(80))
    source_references: Mapped[list] = mapped_column(JSON)
    document_references: Mapped[list] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE")
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "project_workspace_id", "package_id", "item_code", name="uq_completion_item_code"
        ),
        CheckConstraint("status='ACTIVE'", name="ck_completion_item_state"),
    )


class CompletionRequirement(Target, CompletionRecord, Base):
    __tablename__ = "completion_requirements"
    package_id: Mapped[int] = mapped_column(ForeignKey("completion_packages.id"))
    item_id: Mapped[int | None] = mapped_column(ForeignKey("completion_items.id"))
    requirement_code: Mapped[str] = mapped_column(String(120))
    title: Mapped[str] = mapped_column(String(300))
    requirement_type: Mapped[str] = mapped_column(String(80))
    acceptance_criterion: Mapped[str] = mapped_column(Text)
    evidence_kind: Mapped[str] = mapped_column(String(24))
    source_reference: Mapped[dict | None] = mapped_column(JSON)
    document_reference: Mapped[dict | None] = mapped_column(JSON)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(24, 8))
    uom: Mapped[str | None] = mapped_column(String(40))
    mandatory: Mapped[bool] = mapped_column(Boolean, default=True)
    responsible_role: Mapped[str] = mapped_column(String(120))
    sequence: Mapped[int] = mapped_column()
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE")
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "project_workspace_id", "package_id", "requirement_code", name="uq_completion_requirement_code"
        ),
        UniqueConstraint(
            "tenant_id", "project_workspace_id", "package_id", "sequence", name="uq_completion_requirement_sequence"
        ),
        CheckConstraint(
            "status='ACTIVE' AND sequence>0 AND evidence_kind IN ('SOURCE','CHECK_SHEET','DOCUMENT','ATTESTATION') AND (quantity IS NULL OR quantity>0)",
            name="ck_completion_requirement_values",
        ),
    )


class CompletionCheckSheet(ApprovedDefinition, CompletionRecord, Base):
    __tablename__ = "completion_check_sheet_templates"
    code: Mapped[str] = mapped_column(String(120))
    sheet_type: Mapped[str] = mapped_column(String(80), default="GENERAL")
    items: Mapped[list] = mapped_column(JSON)
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("completion_check_sheet_templates.id"), unique=True)
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "project_workspace_id", "code", "revision", name="uq_completion_check_template_revision"
        ),
        CheckConstraint(
            "revision>0 AND status IN ('DRAFT','SUBMITTED','APPROVED')", name="ck_completion_check_template_state"
        ),
    )


class CompletionCheckSheetExecution(Target, CompletionRecord, Base):
    __tablename__ = "completion_check_sheet_executions"
    package_id: Mapped[int] = mapped_column(ForeignKey("completion_packages.id"))
    template_id: Mapped[int] = mapped_column(ForeignKey("completion_check_sheet_templates.id"))
    template_version: Mapped[int] = mapped_column()
    template_hash: Mapped[str] = mapped_column(String(64))
    template_snapshot: Mapped[dict] = mapped_column(JSON)
    execution_code: Mapped[str] = mapped_column(String(120))
    executed_at: Mapped[datetime] = mapped_column(DateTime)
    responses: Mapped[list] = mapped_column(JSON)
    requirement_ids: Mapped[list] = mapped_column(JSON, default=list)
    source_references: Mapped[list] = mapped_column(JSON, default=list)
    document_references: Mapped[list] = mapped_column(JSON)
    result: Mapped[str] = mapped_column(String(24), default="PENDING")
    status: Mapped[str] = mapped_column(String(24), default="DRAFT")
    verified_by: Mapped[int | None] = mapped_column(ForeignKey("user_accounts.id"))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime)
    accepted_by: Mapped[int | None] = mapped_column(ForeignKey("user_accounts.id"))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime)
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("completion_check_sheet_executions.id"), unique=True)
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "project_workspace_id", "execution_code", name="uq_completion_check_execution_code"
        ),
        CheckConstraint(
            "status IN ('DRAFT','READY','IN_PROGRESS','SUBMITTED','VERIFIED','ACCEPTED','REJECTED') AND result IN ('PENDING','PASS','FAIL')",
            name="ck_completion_check_execution_state",
        ),
        CheckConstraint(
            "status<>'ACCEPTED' OR (result='PASS' AND accepted_by IS NOT NULL AND accepted_at IS NOT NULL)",
            name="ck_completion_check_execution_accepted",
        ),
    )


class CompletionPunchItem(Target, CompletionRecord, Base):
    __tablename__ = "completion_punch_items"
    package_id: Mapped[int | None] = mapped_column(ForeignKey("completion_packages.id"))
    punch_code: Mapped[str] = mapped_column(String(120))
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(80))
    responsible_user_id: Mapped[int] = mapped_column(ForeignKey("user_accounts.id"))
    due_date: Mapped[date | None] = mapped_column(Date)
    quality_reference: Mapped[dict | None] = mapped_column(JSON)
    document_references: Mapped[list] = mapped_column(JSON)
    completion_document_references: Mapped[list] = mapped_column(JSON, default=list)
    verification_reference: Mapped[dict | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(32), default="OPEN")
    completed_by: Mapped[int | None] = mapped_column(ForeignKey("user_accounts.id"))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    closed_by: Mapped[int | None] = mapped_column(ForeignKey("user_accounts.id"))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime)
    __table_args__ = (
        UniqueConstraint("tenant_id", "project_workspace_id", "punch_code", name="uq_completion_punch_code"),
        CheckConstraint(
            "status IN ('OPEN','IN_PROGRESS','READY_FOR_VERIFICATION','CLOSED')", name="ck_completion_punch_state"
        ),
        CheckConstraint(
            "status<>'CLOSED' OR (closed_by IS NOT NULL AND closed_at IS NOT NULL AND verification_reference IS NOT NULL)",
            name="ck_completion_punch_closed",
        ),
    )


class MechanicalCompletionCertificate(Target, CompletionRecord, Base):
    __tablename__ = "mechanical_completion_certificates"
    package_id: Mapped[int | None] = mapped_column(ForeignKey("completion_packages.id"))
    certificate_code: Mapped[str] = mapped_column(String(120))
    effective_at: Mapped[datetime] = mapped_column(DateTime)
    scope_boundary: Mapped[list] = mapped_column(JSON)
    snapshot_json: Mapped[dict] = mapped_column(JSON)
    document_references: Mapped[list] = mapped_column(JSON)
    approved_by: Mapped[int] = mapped_column(ForeignKey("user_accounts.id"))
    approved_at: Mapped[datetime] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(24), default="ISSUED")
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("mechanical_completion_certificates.id"), unique=True)
    __table_args__ = (
        UniqueConstraint("tenant_id", "project_workspace_id", "certificate_code", name="uq_mechanical_completion_code"),
        CheckConstraint("status='ISSUED' AND effective_at<=approved_at", name="ck_mechanical_completion_issued"),
    )


class CompletionHistory(ScopeRecord, Base):
    __tablename__ = "completion_history"
    entity_type: Mapped[str] = mapped_column(String(100))
    entity_id: Mapped[int] = mapped_column()
    entity_version: Mapped[int] = mapped_column()
    previous_version: Mapped[int | None] = mapped_column()
    previous_state: Mapped[str | None] = mapped_column(String(32))
    new_state: Mapped[str | None] = mapped_column(String(32))
    event_type: Mapped[str] = mapped_column(String(120))
    reason: Mapped[str] = mapped_column(Text)
    snapshot_json: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (
        Index("ix_completion_history_entity", "tenant_id", "project_workspace_id", "entity_type", "entity_id"),
    )


CORE_MODELS = (
    SystemizationPlan,
    CompletionSystem,
    CompletionSubsystem,
    SystemBoundary,
    CompletionMapping,
    CompletionPackage,
    CompletionItem,
    CompletionRequirement,
    CompletionCheckSheet,
    CompletionCheckSheetExecution,
    CompletionPunchItem,
    MechanicalCompletionCertificate,
    CompletionHistory,
)
APPEND_ONLY = (SystemBoundary, CompletionMapping, MechanicalCompletionCertificate, CompletionHistory)
TERMINAL = {
    SystemizationPlan: {"APPROVED"},
    CompletionSystem: {"APPROVED"},
    CompletionSubsystem: {"APPROVED"},
    CompletionPackage: {"APPROVED"},
    CompletionCheckSheet: {"APPROVED"},
    CompletionCheckSheetExecution: {"ACCEPTED", "REJECTED"},
    CompletionPunchItem: {"CLOSED"},
}


def _immutable(_mapper, _connection, _row):
    raise ValueError("Governed Systems Completion fact is immutable")


def _terminal(_mapper, _connection, row):
    changed = inspect(row).attrs.status.history
    old = changed.deleted[0] if changed.deleted else row.status
    if old in TERMINAL[type(row)]:
        _immutable(_mapper, _connection, row)


def _package_child(_mapper, connection, row):
    if connection.scalar(select(CompletionPackage.status).where(CompletionPackage.id == row.package_id)) != "DRAFT":
        _immutable(_mapper, connection, row)


for _model in CORE_MODELS:
    event.listen(_model, "before_delete", _immutable)
    if _model in APPEND_ONLY:
        event.listen(_model, "before_update", _immutable)
    elif _model in TERMINAL:
        event.listen(_model, "before_update", _terminal)
for _model in (CompletionItem, CompletionRequirement):
    event.listen(_model, "before_insert", _package_child)
    event.listen(_model, "before_update", _package_child)
