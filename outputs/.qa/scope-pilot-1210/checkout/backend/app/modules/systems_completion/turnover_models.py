"""Turnover projects CDE identities and records explicit, immutable handover facts."""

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
from app.modules.systems_completion.models import ApprovedDefinition, CompletionRecord, Target


class TurnoverPackage(Target, ApprovedDefinition, CompletionRecord, Base):
    __tablename__ = "turnover_packages"
    package_code: Mapped[str] = mapped_column(String(120))
    rfsu_id: Mapped[int] = mapped_column(ForeignKey("ready_for_startup_certificates.id"))
    rfsu_reference: Mapped[dict] = mapped_column(JSON)
    required_document_types: Mapped[list] = mapped_column(JSON)
    as_built_required: Mapped[bool] = mapped_column(Boolean, default=True)
    planned_date: Mapped[date | None] = mapped_column(Date)
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("turnover_packages.id"), unique=True)
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "project_workspace_id", "package_code", "revision", name="uq_turnover_package_revision"
        ),
        CheckConstraint("status IN ('DRAFT','SUBMITTED','APPROVED') AND revision>0", name="ck_turnover_package_state"),
    )


class TurnoverDossier(Target, CompletionRecord, Base):
    __tablename__ = "turnover_dossiers"
    package_id: Mapped[int] = mapped_column(ForeignKey("turnover_packages.id"))
    dossier_code: Mapped[str] = mapped_column(String(120))
    package_reference: Mapped[dict] = mapped_column(JSON)
    document_entries: Mapped[list] = mapped_column(JSON)
    source_references: Mapped[list] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(24), default="DRAFT")
    submitted_by: Mapped[int | None] = mapped_column(ForeignKey("user_accounts.id"))
    verified_by: Mapped[int | None] = mapped_column(ForeignKey("user_accounts.id"))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime)
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("turnover_dossiers.id"), unique=True)
    __table_args__ = (
        UniqueConstraint("tenant_id", "project_workspace_id", "dossier_code", name="uq_turnover_dossier_code"),
        CheckConstraint("status IN ('DRAFT','SUBMITTED','VERIFIED','REJECTED')", name="ck_turnover_dossier_state"),
        CheckConstraint(
            "status<>'VERIFIED' OR (verified_by IS NOT NULL AND verified_at IS NOT NULL)",
            name="ck_turnover_dossier_verified",
        ),
    )


class VendorDocumentRequirement(Target, CompletionRecord, Base):
    __tablename__ = "completion_vendor_document_requirements"
    package_id: Mapped[int] = mapped_column(ForeignKey("turnover_packages.id"))
    requirement_code: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text)
    procurement_reference: Mapped[dict] = mapped_column(JSON)
    document_type: Mapped[str] = mapped_column(String(80))
    document_reference: Mapped[dict] = mapped_column(JSON)
    mandatory: Mapped[bool] = mapped_column(Boolean, default=True)
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "project_workspace_id",
            "package_id",
            "requirement_code",
            name="uq_completion_vendor_doc_requirement",
        ),
    )


class TurnoverAcceptance(Target, CompletionRecord, Base):
    __tablename__ = "turnover_acceptances"
    package_id: Mapped[int] = mapped_column(ForeignKey("turnover_packages.id"))
    dossier_id: Mapped[int] = mapped_column(ForeignKey("turnover_dossiers.id"))
    acceptance_code: Mapped[str] = mapped_column(String(120))
    effective_at: Mapped[datetime] = mapped_column(DateTime)
    from_party: Mapped[str] = mapped_column(String(300))
    to_party: Mapped[str] = mapped_column(String(300))
    accepted_by: Mapped[int] = mapped_column(ForeignKey("user_accounts.id"))
    conditions: Mapped[str] = mapped_column(Text)
    open_punch_accepted: Mapped[list] = mapped_column(JSON)
    snapshot_json: Mapped[dict] = mapped_column(JSON)
    document_references: Mapped[list] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(24), default="ACCEPTED")
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("turnover_acceptances.id"), unique=True)
    __table_args__ = (
        UniqueConstraint("tenant_id", "project_workspace_id", "acceptance_code", name="uq_turnover_acceptance_code"),
        CheckConstraint("status='ACCEPTED'", name="ck_turnover_explicit_acceptance"),
    )


class CompletionReadinessAssessment(CompletionRecord, Base):
    __tablename__ = "completion_readiness_assessments"
    stage: Mapped[str] = mapped_column(String(24))
    system_id: Mapped[int] = mapped_column(ForeignKey("completion_systems.id"))
    subsystem_id: Mapped[int | None] = mapped_column(ForeignKey("completion_subsystems.id"))
    target_key: Mapped[str] = mapped_column(String(300))
    target_json: Mapped[dict] = mapped_column(JSON)
    as_of: Mapped[datetime] = mapped_column(DateTime)
    readiness_state: Mapped[str] = mapped_column(String(30))
    snapshot_json: Mapped[dict] = mapped_column(JSON)
    reason: Mapped[str] = mapped_column(Text)
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "project_workspace_id", "stage", "target_key", "version", name="uq_completion_readiness_stream"
        ),
        CheckConstraint(
            "stage IN ('COMPLETION','RFC','RFSU','TURNOVER','DOSSIER','AS_BUILT') AND readiness_state IN ('READY','PARTIALLY_READY','NOT_READY','STALE','BROKEN_REFERENCE')",
            name="ck_completion_readiness_state",
        ),
    )


TURNOVER_MODELS = (
    TurnoverPackage,
    TurnoverDossier,
    VendorDocumentRequirement,
    TurnoverAcceptance,
    CompletionReadinessAssessment,
)
APPEND_ONLY = (VendorDocumentRequirement, TurnoverAcceptance, CompletionReadinessAssessment)


def immutable(_mapper, _connection, row):
    old = inspect(row).attrs.status.history.deleted if hasattr(row, "status") else []
    if (
        isinstance(row, APPEND_ONLY)
        or (isinstance(row, TurnoverDossier) and (old or [row.status])[0] in {"VERIFIED", "REJECTED"})
        or (isinstance(row, TurnoverPackage) and (old or [row.status])[0] == "APPROVED")
    ):
        raise ValueError("TURNOVER_IMMUTABLE_GOVERNED_FACT")


for _model in TURNOVER_MODELS:
    event.listen(_model, "before_update", immutable)
    event.listen(
        _model,
        "before_delete",
        lambda *_args: (_ for _ in ()).throw(ValueError("TURNOVER_GOVERNED_FACT_DELETE_FORBIDDEN")),
    )
