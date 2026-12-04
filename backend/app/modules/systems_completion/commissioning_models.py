"""Commissioning-owned definitions, executions and explicit milestone facts.

No object here owns a Quality result, Field event, Progress quantity, package
release, financial consequence, schedule date or CMMS activation.
"""

from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    event,
    inspect,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.modules.systems_completion.models import CompletionRecord


class Target:
    system_id: Mapped[int] = mapped_column(ForeignKey("completion_systems.id"), index=True)
    subsystem_id: Mapped[int | None] = mapped_column(ForeignKey("completion_subsystems.id"), index=True)


class Definition:
    code: Mapped[str] = mapped_column(String(120))
    title: Mapped[str] = mapped_column(String(300))
    revision: Mapped[int] = mapped_column(default=1)
    status: Mapped[str] = mapped_column(String(24), default="DRAFT")
    document_references: Mapped[list] = mapped_column(JSON, default=list)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("user_accounts.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime)


class Package:
    description: Mapped[str] = mapped_column(Text, default="")
    responsible_user_id: Mapped[int] = mapped_column(ForeignKey("user_accounts.id"))
    planned_start: Mapped[date | None] = mapped_column(Date)
    planned_finish: Mapped[date | None] = mapped_column(Date)
    source_references: Mapped[list] = mapped_column(JSON, default=list)
    prerequisites: Mapped[dict] = mapped_column(JSON, default=dict)


class Procedure:
    purpose: Mapped[str] = mapped_column(Text)
    method: Mapped[str] = mapped_column(Text)
    steps: Mapped[list] = mapped_column(JSON)
    criteria: Mapped[list] = mapped_column(JSON)
    engineering_references: Mapped[list] = mapped_column(JSON)
    vendor_document_references: Mapped[list] = mapped_column(JSON, default=list)
    safety_references: Mapped[list] = mapped_column(JSON, default=list)
    instrument_references: Mapped[list] = mapped_column(JSON, default=list)


class Execution:
    code: Mapped[str] = mapped_column(String(120))
    planned_for: Mapped[datetime] = mapped_column(DateTime)
    executed_at: Mapped[datetime | None] = mapped_column(DateTime)
    participants: Mapped[list] = mapped_column(JSON)
    conditions: Mapped[str] = mapped_column(Text)
    measurements: Mapped[list] = mapped_column(JSON, default=list)
    completed_step_codes: Mapped[list] = mapped_column(JSON, default=list)
    exceptions: Mapped[str] = mapped_column(Text, default="")
    procedure_reference: Mapped[dict] = mapped_column(JSON)
    procedure_snapshot: Mapped[dict] = mapped_column(JSON)
    source_references: Mapped[list] = mapped_column(JSON, default=list)
    document_references: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(24), default="PLANNED")
    submitted_by: Mapped[int | None] = mapped_column(ForeignKey("user_accounts.id"))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime)
    verified_by: Mapped[int | None] = mapped_column(ForeignKey("user_accounts.id"))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime)


DEFINITION_STATES = "status IN ('DRAFT','SUBMITTED','APPROVED') AND revision>0"
EXECUTION_STATES = "status IN ('PLANNED','READY','IN_PROGRESS','SUBMITTED','PASSED','FAILED','CONDITIONAL')"
TERMINAL_EXECUTION = {"PASSED", "FAILED", "CONDITIONAL"}


class PreCommissioningPackage(Target, Definition, Package, CompletionRecord, Base):
    __tablename__ = "precommissioning_packages"
    mechanical_completion_id: Mapped[int] = mapped_column(ForeignKey("mechanical_completion_certificates.id"))
    activity_types: Mapped[list] = mapped_column(JSON)
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("precommissioning_packages.id"), unique=True)
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "project_workspace_id", "code", "revision", name="uq_precommissioning_package_revision"
        ),
        CheckConstraint(DEFINITION_STATES, name="ck_precommissioning_package_state"),
    )


class PreCommissioningProcedure(Target, Definition, Procedure, CompletionRecord, Base):
    __tablename__ = "precommissioning_procedures"
    package_id: Mapped[int] = mapped_column(ForeignKey("precommissioning_packages.id"), index=True)
    activity_type: Mapped[str] = mapped_column(String(80))
    mandatory: Mapped[bool] = mapped_column(Boolean, default=True)
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("precommissioning_procedures.id"), unique=True)
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "project_workspace_id", "code", "revision", name="uq_precommissioning_procedure_revision"
        ),
        CheckConstraint(DEFINITION_STATES, name="ck_precommissioning_procedure_state"),
    )


class PreCommissioningExecution(Target, Execution, CompletionRecord, Base):
    __tablename__ = "precommissioning_executions"
    procedure_id: Mapped[int] = mapped_column(ForeignKey("precommissioning_procedures.id"), index=True)
    package_id: Mapped[int] = mapped_column(ForeignKey("precommissioning_packages.id"), index=True)
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("precommissioning_executions.id"), unique=True)
    __table_args__ = (
        UniqueConstraint("tenant_id", "project_workspace_id", "code", name="uq_precommissioning_execution_code"),
        CheckConstraint(EXECUTION_STATES, name="ck_precommissioning_execution_state"),
        CheckConstraint(
            "status NOT IN ('PASSED','FAILED','CONDITIONAL') OR (verified_by IS NOT NULL AND executed_at IS NOT NULL)",
            name="ck_precommissioning_execution_review",
        ),
    )


class CommissioningPackage(Target, Definition, Package, CompletionRecord, Base):
    __tablename__ = "commissioning_packages"
    rfc_id: Mapped[int] = mapped_column(ForeignKey("ready_for_commissioning_certificates.id"))
    scope: Mapped[str] = mapped_column(Text)
    system_targets: Mapped[list] = mapped_column(JSON)
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("commissioning_packages.id"), unique=True)
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "project_workspace_id", "code", "revision", name="uq_commissioning_package_revision"
        ),
        CheckConstraint(DEFINITION_STATES, name="ck_commissioning_package_state"),
    )


class CommissioningProcedure(Target, Definition, Procedure, CompletionRecord, Base):
    __tablename__ = "commissioning_procedures"
    package_id: Mapped[int] = mapped_column(ForeignKey("commissioning_packages.id"), index=True)
    procedure_type: Mapped[str] = mapped_column(String(80))
    mandatory: Mapped[bool] = mapped_column(Boolean, default=True)
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("commissioning_procedures.id"), unique=True)
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "project_workspace_id", "code", "revision", name="uq_commissioning_procedure_revision"
        ),
        CheckConstraint(DEFINITION_STATES, name="ck_commissioning_procedure_state"),
    )


class CommissioningExecution(Target, Execution, CompletionRecord, Base):
    __tablename__ = "commissioning_executions"
    procedure_id: Mapped[int] = mapped_column(ForeignKey("commissioning_procedures.id"), index=True)
    package_id: Mapped[int] = mapped_column(ForeignKey("commissioning_packages.id"), index=True)
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("commissioning_executions.id"), unique=True)
    __table_args__ = (
        UniqueConstraint("tenant_id", "project_workspace_id", "code", name="uq_commissioning_execution_code"),
        CheckConstraint(EXECUTION_STATES, name="ck_commissioning_execution_state"),
        CheckConstraint(
            "status NOT IN ('PASSED','FAILED','CONDITIONAL') OR (verified_by IS NOT NULL AND executed_at IS NOT NULL)",
            name="ck_commissioning_execution_review",
        ),
    )


class FunctionalTest(Target, Definition, CompletionRecord, Base):
    __tablename__ = "commissioning_tests"
    package_id: Mapped[int] = mapped_column(ForeignKey("commissioning_packages.id"), index=True)
    procedure_id: Mapped[int] = mapped_column(ForeignKey("commissioning_procedures.id"))
    test_kind: Mapped[str] = mapped_column(String(40), default="FUNCTIONAL")
    mandatory: Mapped[bool] = mapped_column(Boolean, default=True)
    criteria: Mapped[list] = mapped_column(JSON)
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("commissioning_tests.id"), unique=True)
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "project_workspace_id", "code", "revision", name="uq_commissioning_test_revision"
        ),
        CheckConstraint(DEFINITION_STATES, name="ck_commissioning_test_state"),
        CheckConstraint(
            "test_kind IN ('FUNCTIONAL','PERFORMANCE','RELIABILITY_RUN')", name="ck_commissioning_test_kind"
        ),
    )


class FunctionalTestExecution(Target, Execution, CompletionRecord, Base):
    __tablename__ = "commissioning_test_executions"
    test_id: Mapped[int] = mapped_column(ForeignKey("commissioning_tests.id"), index=True)
    procedure_id: Mapped[int] = mapped_column(ForeignKey("commissioning_procedures.id"))
    package_id: Mapped[int] = mapped_column(ForeignKey("commissioning_packages.id"), index=True)
    test_reference: Mapped[dict] = mapped_column(JSON)
    test_snapshot: Mapped[dict] = mapped_column(JSON)
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("commissioning_test_executions.id"), unique=True)
    __table_args__ = (
        UniqueConstraint("tenant_id", "project_workspace_id", "code", name="uq_commissioning_test_execution_code"),
        CheckConstraint(EXECUTION_STATES, name="ck_commissioning_test_execution_state"),
        CheckConstraint(
            "status NOT IN ('PASSED','FAILED','CONDITIONAL') OR (verified_by IS NOT NULL AND executed_at IS NOT NULL)",
            name="ck_commissioning_test_execution_review",
        ),
    )


class CommissioningEvent(Target, CompletionRecord, Base):
    __tablename__ = "commissioning_events"
    code: Mapped[str] = mapped_column(String(120))
    package_id: Mapped[int | None] = mapped_column(ForeignKey("commissioning_packages.id"))
    event_type: Mapped[str] = mapped_column(String(80))
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text)
    observed_at: Mapped[datetime] = mapped_column(DateTime)
    source_references: Mapped[list] = mapped_column(JSON, default=list)
    document_references: Mapped[list] = mapped_column(JSON)
    __table_args__ = (
        UniqueConstraint("tenant_id", "project_workspace_id", "code", name="uq_commissioning_event_code"),
    )


class CommissioningDeficiency(Target, CompletionRecord, Base):
    __tablename__ = "commissioning_deficiencies"
    code: Mapped[str] = mapped_column(String(120))
    package_id: Mapped[int | None] = mapped_column(ForeignKey("commissioning_packages.id"))
    event_id: Mapped[int | None] = mapped_column(ForeignKey("commissioning_events.id"))
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text)
    deficiency_type: Mapped[str] = mapped_column(String(80))
    blocking: Mapped[bool] = mapped_column(Boolean, default=True)
    responsible_user_id: Mapped[int] = mapped_column(ForeignKey("user_accounts.id"))
    due_date: Mapped[date] = mapped_column(Date)
    source_references: Mapped[list] = mapped_column(JSON, default=list)
    document_references: Mapped[list] = mapped_column(JSON)
    completion_document_references: Mapped[list] = mapped_column(JSON, default=list)
    verification_document_references: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(30), default="OPEN")
    completed_by: Mapped[int | None] = mapped_column(ForeignKey("user_accounts.id"))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    verified_by: Mapped[int | None] = mapped_column(ForeignKey("user_accounts.id"))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime)
    __table_args__ = (
        UniqueConstraint("tenant_id", "project_workspace_id", "code", name="uq_commissioning_deficiency_code"),
        CheckConstraint(
            "status IN ('OPEN','IN_PROGRESS','READY_FOR_VERIFICATION','CLOSED')",
            name="ck_commissioning_deficiency_state",
        ),
        CheckConstraint(
            "status <> 'CLOSED' OR (verified_by IS NOT NULL AND completed_by IS NOT NULL)",
            name="ck_commissioning_deficiency_review",
        ),
    )


class Certificate:
    code: Mapped[str] = mapped_column(String(120))
    effective_at: Mapped[datetime] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(24), default="ISSUED")
    snapshot_json: Mapped[dict] = mapped_column(JSON)
    source_references: Mapped[list] = mapped_column(JSON)
    document_references: Mapped[list] = mapped_column(JSON)
    approved_by: Mapped[int] = mapped_column(ForeignKey("user_accounts.id"))


class ReadyForCommissioningCertificate(Target, Certificate, CompletionRecord, Base):
    __tablename__ = "ready_for_commissioning_certificates"
    package_id: Mapped[int] = mapped_column(ForeignKey("precommissioning_packages.id"), index=True)
    supersedes_id: Mapped[int | None] = mapped_column(
        ForeignKey("ready_for_commissioning_certificates.id"), unique=True
    )
    __table_args__ = (
        UniqueConstraint("tenant_id", "project_workspace_id", "code", name="uq_rfc_code"),
        CheckConstraint("status='ISSUED'", name="ck_rfc_explicit_fact"),
    )


class ReadyForStartUpCertificate(Target, Certificate, CompletionRecord, Base):
    __tablename__ = "ready_for_startup_certificates"
    package_id: Mapped[int] = mapped_column(ForeignKey("commissioning_packages.id"), index=True)
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("ready_for_startup_certificates.id"), unique=True)
    __table_args__ = (
        UniqueConstraint("tenant_id", "project_workspace_id", "code", name="uq_rfsu_code"),
        CheckConstraint("status='ISSUED'", name="ck_rfsu_explicit_fact"),
    )


class EnergizationAuthorization(Target, Certificate, CompletionRecord, Base):
    __tablename__ = "energization_authorizations"
    rfc_id: Mapped[int] = mapped_column(ForeignKey("ready_for_commissioning_certificates.id"))
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    operating_mode: Mapped[str] = mapped_column(String(120))
    safety_reference: Mapped[dict] = mapped_column(JSON)
    permit_reference: Mapped[dict] = mapped_column(JSON)
    isolation_reference: Mapped[dict] = mapped_column(JSON)
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("energization_authorizations.id"), unique=True)
    __table_args__ = (
        UniqueConstraint("tenant_id", "project_workspace_id", "code", name="uq_energization_authorization_code"),
        CheckConstraint("status='ISSUED' AND expires_at>effective_at", name="ck_energization_window"),
    )


class EnergizationEvent(Target, CompletionRecord, Base):
    __tablename__ = "energization_events"
    code: Mapped[str] = mapped_column(String(120))
    authorization_id: Mapped[int] = mapped_column(ForeignKey("energization_authorizations.id"))
    authorization_reference: Mapped[dict] = mapped_column(JSON)
    actual_at: Mapped[datetime] = mapped_column(DateTime)
    operating_mode: Mapped[str] = mapped_column(String(120))
    initial_conditions: Mapped[str] = mapped_column(Text)
    document_references: Mapped[list] = mapped_column(JSON)
    __table_args__ = (
        UniqueConstraint("tenant_id", "project_workspace_id", "code", name="uq_energization_event_code"),
        UniqueConstraint("authorization_id", name="uq_energization_event_authorization"),
    )


class SystemStartUpEvent(Target, CompletionRecord, Base):
    __tablename__ = "startup_events"
    code: Mapped[str] = mapped_column(String(120))
    rfsu_id: Mapped[int] = mapped_column(ForeignKey("ready_for_startup_certificates.id"))
    rfsu_reference: Mapped[dict] = mapped_column(JSON)
    actual_at: Mapped[datetime] = mapped_column(DateTime)
    operating_mode: Mapped[str] = mapped_column(String(120))
    initial_conditions: Mapped[str] = mapped_column(Text)
    document_references: Mapped[list] = mapped_column(JSON)
    __table_args__ = (
        UniqueConstraint("tenant_id", "project_workspace_id", "code", name="uq_startup_event_code"),
        UniqueConstraint("rfsu_id", name="uq_startup_event_rfsu"),
    )


COMMISSIONING_MODELS = (
    PreCommissioningPackage,
    PreCommissioningProcedure,
    PreCommissioningExecution,
    CommissioningPackage,
    CommissioningProcedure,
    CommissioningExecution,
    FunctionalTest,
    FunctionalTestExecution,
    CommissioningEvent,
    CommissioningDeficiency,
    ReadyForCommissioningCertificate,
    ReadyForStartUpCertificate,
    EnergizationAuthorization,
    EnergizationEvent,
    SystemStartUpEvent,
)
APPEND_ONLY = (
    CommissioningEvent,
    ReadyForCommissioningCertificate,
    ReadyForStartUpCertificate,
    EnergizationAuthorization,
    EnergizationEvent,
    SystemStartUpEvent,
)
DEFINITIONS = (
    PreCommissioningPackage,
    PreCommissioningProcedure,
    CommissioningPackage,
    CommissioningProcedure,
    FunctionalTest,
)
EXECUTIONS = (PreCommissioningExecution, CommissioningExecution, FunctionalTestExecution)


def immutable(_mapper, _connection, target):
    state = inspect(target)
    old = state.attrs.status.history.deleted if hasattr(target, "status") else []
    status = old[0] if old else getattr(target, "status", None)
    if (
        isinstance(target, APPEND_ONLY)
        or (isinstance(target, DEFINITIONS) and status == "APPROVED")
        or (isinstance(target, EXECUTIONS) and status in TERMINAL_EXECUTION)
        or (isinstance(target, CommissioningDeficiency) and status == "CLOSED")
    ):
        raise ValueError("COMMISSIONING_TERMINAL_FACT_IMMUTABLE")


for _model in COMMISSIONING_MODELS:
    event.listen(_model, "before_update", immutable)
    event.listen(_model, "before_delete", immutable)
