"""O4A operational readiness and controlled, outbound-only CMMS preparation."""

from datetime import datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    event,
    inspect,
    select,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.modules.asset_information.base_models import AssetRecord, AssetTenantRecord


class AssessmentFields:
    subject_version: Mapped[int] = mapped_column()
    subject_hash: Mapped[str] = mapped_column(String(64))
    observed_at: Mapped[datetime] = mapped_column(DateTime)
    state: Mapped[str] = mapped_column(String(24))
    checks: Mapped[list] = mapped_column(JSON)
    source_snapshot: Mapped[dict] = mapped_column(JSON)
    evidence_hash: Mapped[str] = mapped_column(String(64))
    reason: Mapped[str] = mapped_column(Text)


class AssetReadinessAssessment(AssessmentFields, AssetRecord, Base):
    __tablename__ = "asset_readiness_assessments"
    candidate_id: Mapped[int] = mapped_column(ForeignKey("asset_candidates.id"), index=True)


class OperationsReadinessAssessment(AssessmentFields, AssetRecord, Base):
    __tablename__ = "operations_readiness_assessments"
    asset_id: Mapped[int] = mapped_column(ForeignKey("asset_equipment.id"), index=True)


class CMMSHandoverReadinessAssessment(AssessmentFields, AssetRecord, Base):
    __tablename__ = "cmms_handover_readiness_assessments"
    package_id: Mapped[int] = mapped_column(ForeignKey("cmms_handover_packages.id"), index=True)


class OperationsAcceptancePreparation(AssetRecord, Base):
    __tablename__ = "operations_acceptance_preparations"
    asset_id: Mapped[int] = mapped_column(ForeignKey("asset_equipment.id"), index=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("operations_readiness_assessments.id"))
    from_party: Mapped[str] = mapped_column(String(300))
    to_party: Mapped[str] = mapped_column(String(300))
    accepted_at: Mapped[datetime] = mapped_column(DateTime)
    conditions: Mapped[list] = mapped_column(JSON, default=list)
    document_references: Mapped[list] = mapped_column(JSON)
    source_snapshot: Mapped[dict] = mapped_column(JSON)
    evidence_hash: Mapped[str] = mapped_column(String(64))
    reason: Mapped[str] = mapped_column(Text)


class OperationsAcceptance(AssetRecord, Base):
    __tablename__ = "operations_acceptances"
    asset_id: Mapped[int] = mapped_column(ForeignKey("asset_equipment.id"), index=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("operations_readiness_assessments.id"))
    preparation_id: Mapped[int] = mapped_column(ForeignKey("operations_acceptance_preparations.id"), unique=True)
    from_party: Mapped[str] = mapped_column(String(300))
    to_party: Mapped[str] = mapped_column(String(300))
    accepted_at: Mapped[datetime] = mapped_column(DateTime)
    prepared_by: Mapped[int] = mapped_column(ForeignKey("user_accounts.id"))
    accepted_by: Mapped[int] = mapped_column(ForeignKey("user_accounts.id"))
    conditions: Mapped[list] = mapped_column(JSON, default=list)
    document_references: Mapped[list] = mapped_column(JSON)
    source_snapshot: Mapped[dict] = mapped_column(JSON)
    evidence_hash: Mapped[str] = mapped_column(String(64))
    reason: Mapped[str] = mapped_column(Text)
    __table_args__ = (CheckConstraint("prepared_by <> accepted_by", name="ck_operations_acceptance_sod"),)


class CMMSIntegrationProfile(AssetTenantRecord, Base):
    __tablename__ = "cmms_integration_profiles"
    code: Mapped[str] = mapped_column(String(120))
    title: Mapped[str] = mapped_column(String(300))
    target_system: Mapped[str] = mapped_column(String(120))
    revision: Mapped[int] = mapped_column(default=1)
    status: Mapped[str] = mapped_column(String(24), default="DRAFT")
    rules: Mapped[dict] = mapped_column(JSON)
    mapping_snapshot: Mapped[list] = mapped_column(JSON, default=list)
    content_hash: Mapped[str] = mapped_column(String(64), default="")
    published_by: Mapped[int | None] = mapped_column(ForeignKey("user_accounts.id"))
    published_at: Mapped[datetime | None] = mapped_column(DateTime)
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("cmms_integration_profiles.id"))
    __table_args__ = (
        UniqueConstraint("tenant_id", "code", "revision", name="uq_cmms_profile_revision"),
        CheckConstraint("status IN ('DRAFT','PUBLISHED') AND revision > 0", name="ck_cmms_profile_state"),
        CheckConstraint(
            "status <> 'PUBLISHED' OR (published_by IS NOT NULL AND published_at IS NOT NULL AND published_by <> created_by)",
            name="ck_cmms_profile_independent_publisher",
        ),
    )


class CMMSFieldMapping(AssetTenantRecord, Base):
    __tablename__ = "cmms_field_mappings"
    profile_id: Mapped[int] = mapped_column(ForeignKey("cmms_integration_profiles.id"), index=True)
    entity: Mapped[str] = mapped_column(String(40))
    source_path: Mapped[str] = mapped_column(String(240))
    target_field: Mapped[str] = mapped_column(String(120))
    required: Mapped[bool] = mapped_column(default=False)
    format: Mapped[str] = mapped_column(String(24), default="STRING")
    max_length: Mapped[int | None] = mapped_column()
    enum_values: Mapped[list] = mapped_column(JSON, default=list)
    uom: Mapped[str | None] = mapped_column(String(40))
    __table_args__ = (
        UniqueConstraint("profile_id", "entity", "target_field", name="uq_cmms_mapping_target"),
        CheckConstraint("max_length IS NULL OR max_length > 0", name="ck_cmms_mapping_length"),
    )


class CMMSHandoverPackage(AssetRecord, Base):
    __tablename__ = "cmms_handover_packages"
    code: Mapped[str] = mapped_column(String(120))
    title: Mapped[str] = mapped_column(String(300))
    profile_id: Mapped[int] = mapped_column(ForeignKey("cmms_integration_profiles.id"))
    asset_ids: Mapped[list] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(24), default="DRAFT")
    prepared_by: Mapped[int] = mapped_column(ForeignKey("user_accounts.id"))
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("user_accounts.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime)
    latest_validation_id: Mapped[int | None] = mapped_column(ForeignKey("cmms_handover_validations.id", use_alter=True))
    readiness_assessment_id: Mapped[int | None] = mapped_column(
        ForeignKey("cmms_handover_readiness_assessments.id", use_alter=True)
    )
    frozen_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    snapshot_hash: Mapped[str] = mapped_column(String(64), default="")
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("cmms_handover_packages.id"), unique=True)
    __table_args__ = (
        UniqueConstraint("tenant_id", "project_workspace_id", "code", name="uq_cmms_package_code"),
        CheckConstraint(
            "status IN ('DRAFT','VALIDATING','READY','APPROVED','EXPORTED','ADOPTED','REJECTED','SUPERSEDED')",
            name="ck_cmms_package_state",
        ),
    )


class CMMSHandoverValidation(AssessmentFields, AssetRecord, Base):
    __tablename__ = "cmms_handover_validations"
    package_id: Mapped[int] = mapped_column(ForeignKey("cmms_handover_packages.id"), index=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("cmms_integration_profiles.id"))
    profile_hash: Mapped[str] = mapped_column(String(64))
    mapping_hash: Mapped[str] = mapped_column(String(64))
    issues: Mapped[list] = mapped_column(JSON)


class CMMSExportArtifact(AssetRecord, Base):
    __tablename__ = "cmms_export_artifacts"
    package_id: Mapped[int] = mapped_column(ForeignKey("cmms_handover_packages.id"), index=True)
    package_version: Mapped[int] = mapped_column()
    snapshot_hash: Mapped[str] = mapped_column(String(64))
    media_type: Mapped[str] = mapped_column(String(80), default="application/json")
    filename: Mapped[str] = mapped_column(String(180))
    byte_count: Mapped[int] = mapped_column()
    sha256: Mapped[str] = mapped_column(String(64))
    manifest: Mapped[dict] = mapped_column(JSON)
    content: Mapped[bytes] = mapped_column(LargeBinary)
    __table_args__ = (CheckConstraint("byte_count > 0 AND byte_count <= 5242880", name="ck_cmms_export_size"),)


class CMMSActivationDecision(AssetRecord, Base):
    __tablename__ = "cmms_activation_decisions"
    package_id: Mapped[int] = mapped_column(ForeignKey("cmms_handover_packages.id"), unique=True)
    package_version: Mapped[int] = mapped_column()
    package_snapshot_hash: Mapped[str] = mapped_column(String(64))
    profile_id: Mapped[int] = mapped_column(ForeignKey("cmms_integration_profiles.id"))
    profile_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(24))
    external_system_reference: Mapped[str] = mapped_column(String(300))
    decided_at: Mapped[datetime] = mapped_column(DateTime)
    document_references: Mapped[list] = mapped_column(JSON)
    source_snapshot: Mapped[dict] = mapped_column(JSON)
    evidence_hash: Mapped[str] = mapped_column(String(64))
    reason: Mapped[str] = mapped_column(Text)
    __table_args__ = (CheckConstraint("status IN ('ADOPTED','REJECTED')", name="ck_cmms_activation_decision_state"),)


APPEND_ONLY_MODELS = (
    AssetReadinessAssessment,
    OperationsReadinessAssessment,
    CMMSHandoverReadinessAssessment,
    OperationsAcceptancePreparation,
    OperationsAcceptance,
    CMMSHandoverValidation,
    CMMSExportArtifact,
    CMMSActivationDecision,
)


def _immutable(_mapper, _connection, _target):
    raise ValueError("ASSET_INFORMATION_APPEND_ONLY_RECORD")


for _model in APPEND_ONLY_MODELS:
    event.listen(_model, "before_update", _immutable)
    event.listen(_model, "before_delete", _immutable)


def _published_profile_immutable(_mapper, _connection, target):
    state = inspect(target)
    previous = state.attrs.status.history.deleted
    if (previous[0] if previous else target.status) == "PUBLISHED":
        raise ValueError("CMMS_PUBLISHED_PROFILE_IMMUTABLE")


def _mapping_parent_draft(_mapper, connection, target):
    parent = CMMSIntegrationProfile.__table__
    status = connection.scalar(
        select(parent.c.status).where(parent.c.id == target.profile_id, parent.c.tenant_id == target.tenant_id)
    )
    if status != "DRAFT":
        raise ValueError("CMMS_PUBLISHED_PROFILE_IMMUTABLE")


def _package_snapshot_immutable(_mapper, _connection, target):
    state = inspect(target)
    previous = state.attrs.status.history.deleted
    old_status = previous[0] if previous else target.status
    protected = ("frozen_snapshot", "snapshot_hash", "asset_ids", "profile_id", "prepared_by")
    if old_status not in {"DRAFT", "VALIDATING"} and any(state.attrs[key].history.has_changes() for key in protected):
        raise ValueError("CMMS_FROZEN_PACKAGE_SNAPSHOT_IMMUTABLE")


event.listen(CMMSIntegrationProfile, "before_update", _published_profile_immutable)
event.listen(CMMSIntegrationProfile, "before_delete", _published_profile_immutable)
event.listen(CMMSFieldMapping, "before_insert", _mapping_parent_draft)
event.listen(CMMSFieldMapping, "before_update", _immutable)
event.listen(CMMSFieldMapping, "before_delete", _immutable)
event.listen(CMMSHandoverPackage, "before_update", _package_snapshot_immutable)
event.listen(CMMSHandoverPackage, "before_delete", _immutable)

MODELS = (*APPEND_ONLY_MODELS, CMMSIntegrationProfile, CMMSFieldMapping, CMMSHandoverPackage)
