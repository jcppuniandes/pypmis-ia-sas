"""O4A identities, append-only versions and explicit owner adoption facts."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    event,
    inspect,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.modules.asset_information.base_models import AssetRecord, AssetTenantRecord


class FunctionalLocation(AssetRecord, Base):
    __tablename__ = "asset_functional_locations"
    location_code: Mapped[str] = mapped_column(String(120))
    code_key: Mapped[str] = mapped_column(String(120))
    current_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("asset_functional_location_versions.id", use_alter=True)
    )
    parent_location_id: Mapped[int | None] = mapped_column(ForeignKey("asset_functional_locations.id"))
    facility_workspace_id: Mapped[int | None] = mapped_column(ForeignKey("enterprise_workspaces.id"))
    geographic_workspace_id: Mapped[int | None] = mapped_column(ForeignKey("enterprise_workspaces.id"))
    system_id: Mapped[int | None] = mapped_column(ForeignKey("completion_systems.id"))
    subsystem_id: Mapped[int | None] = mapped_column(ForeignKey("completion_subsystems.id"))
    scope_id: Mapped[int | None] = mapped_column(ForeignKey("scope_items.id"))
    title: Mapped[str] = mapped_column(String(300))
    location_type: Mapped[str] = mapped_column(String(80), default="OTHER")
    discipline: Mapped[str] = mapped_column(String(80), default="GENERAL")
    area: Mapped[str] = mapped_column(String(300), default="")
    status: Mapped[str] = mapped_column(String(24), default="DRAFT")
    __table_args__ = (
        UniqueConstraint("tenant_id", "project_workspace_id", "code_key", name="uq_asset_location_code"),
        CheckConstraint("parent_location_id IS NULL OR parent_location_id<>id", name="ck_asset_location_parent"),
        CheckConstraint("status IN ('DRAFT','APPROVED')", name="ck_asset_location_status"),
    )


class FunctionalLocationVersion(AssetRecord, Base):
    __tablename__ = "asset_functional_location_versions"
    functional_location_id: Mapped[int] = mapped_column(ForeignKey("asset_functional_locations.id"))
    revision: Mapped[int] = mapped_column(default=1)
    title: Mapped[str] = mapped_column(String(300))
    location_type: Mapped[str] = mapped_column(String(80), default="OTHER")
    discipline: Mapped[str] = mapped_column(String(80), default="GENERAL")
    area: Mapped[str] = mapped_column(String(300), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    parent_location_id: Mapped[int | None] = mapped_column(ForeignKey("asset_functional_locations.id"))
    facility_workspace_id: Mapped[int | None] = mapped_column(ForeignKey("enterprise_workspaces.id"))
    geographic_workspace_id: Mapped[int | None] = mapped_column(ForeignKey("enterprise_workspaces.id"))
    system_id: Mapped[int | None] = mapped_column(ForeignKey("completion_systems.id"))
    subsystem_id: Mapped[int | None] = mapped_column(ForeignKey("completion_subsystems.id"))
    scope_id: Mapped[int | None] = mapped_column(ForeignKey("scope_items.id"))
    effective_at: Mapped[datetime] = mapped_column(DateTime)
    document_references: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(24), default="DRAFT")
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("user_accounts.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime)
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("asset_functional_location_versions.id"), unique=True)
    __table_args__ = (
        UniqueConstraint("tenant_id", "functional_location_id", "revision", name="uq_asset_location_revision"),
        CheckConstraint("revision>0 AND status IN ('DRAFT','APPROVED')", name="ck_asset_location_revision_state"),
        CheckConstraint(
            "status<>'APPROVED' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL AND approved_by<>created_by)",
            name="ck_asset_location_independent",
        ),
    )


class AssetClass(AssetTenantRecord, Base):
    __tablename__ = "asset_classes"
    class_code: Mapped[str] = mapped_column(String(120))
    code_key: Mapped[str] = mapped_column(String(120))
    revision: Mapped[int] = mapped_column(default=1)
    title: Mapped[str] = mapped_column(String(300))
    asset_type: Mapped[str] = mapped_column(String(80), default="OTHER")
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(24), default="DRAFT")
    published_by: Mapped[int | None] = mapped_column(ForeignKey("user_accounts.id"))
    published_at: Mapped[datetime | None] = mapped_column(DateTime)
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("asset_classes.id"), unique=True)
    __table_args__ = (
        UniqueConstraint("tenant_id", "code_key", "revision", name="uq_asset_class_revision"),
        CheckConstraint("revision>0 AND status IN ('DRAFT','PUBLISHED')", name="ck_asset_class_state"),
        CheckConstraint(
            "status<>'PUBLISHED' OR (published_by IS NOT NULL AND published_at IS NOT NULL AND published_by<>created_by)",
            name="ck_asset_class_independent_publish",
        ),
    )


class AssetClassAttributeDefinition(AssetTenantRecord, Base):
    __tablename__ = "asset_class_attribute_definitions"
    asset_class_id: Mapped[int] = mapped_column(ForeignKey("asset_classes.id"))
    attribute_code: Mapped[str] = mapped_column(String(120))
    title: Mapped[str] = mapped_column(String(300))
    data_type: Mapped[str] = mapped_column(String(32))
    required: Mapped[bool] = mapped_column(Boolean, default=False)
    unit_code: Mapped[str | None] = mapped_column(String(40))
    enum_values: Mapped[list] = mapped_column(JSON, default=list)
    reference_types: Mapped[list] = mapped_column(JSON, default=list)
    lower_limit: Mapped[Decimal | None] = mapped_column(Numeric(24, 8))
    upper_limit: Mapped[Decimal | None] = mapped_column(Numeric(24, 8))
    __table_args__ = (
        UniqueConstraint("tenant_id", "asset_class_id", "attribute_code", name="uq_asset_class_attribute"),
        CheckConstraint(
            "data_type IN ('TEXT','INTEGER','DECIMAL','DATE','BOOLEAN','ENUM','UNIT_NUMERIC','REFERENCE','DOCUMENT_REFERENCE')",
            name="ck_asset_attribute_type",
        ),
        CheckConstraint(
            "lower_limit IS NULL OR upper_limit IS NULL OR lower_limit<=upper_limit", name="ck_asset_attribute_limits"
        ),
    )


class AssetCandidate(AssetRecord, Base):
    __tablename__ = "asset_candidates"
    candidate_code: Mapped[str] = mapped_column(String(120))
    asset_code: Mapped[str] = mapped_column(String(120))
    code_key: Mapped[str] = mapped_column(String(120))
    title: Mapped[str] = mapped_column(String(300))
    asset_class_id: Mapped[int] = mapped_column(ForeignKey("asset_classes.id"))
    functional_location_id: Mapped[int] = mapped_column(ForeignKey("asset_functional_locations.id"))
    parent_asset_id: Mapped[int | None] = mapped_column(ForeignKey("asset_equipment.id", use_alter=True))
    manufacturer: Mapped[str] = mapped_column(String(300), default="")
    model: Mapped[str] = mapped_column(String(300), default="")
    serial_number: Mapped[str | None] = mapped_column(String(160))
    scope_id: Mapped[int] = mapped_column(ForeignKey("scope_items.id"))
    system_id: Mapped[int] = mapped_column(ForeignKey("completion_systems.id"))
    subsystem_id: Mapped[int | None] = mapped_column(ForeignKey("completion_subsystems.id"))
    turnover_acceptance_reference: Mapped[dict] = mapped_column(JSON)
    source_references: Mapped[list] = mapped_column(JSON, default=list)
    document_references: Mapped[list] = mapped_column(JSON, default=list)
    source_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(24), default="DRAFT")
    submitted_by: Mapped[int | None] = mapped_column(ForeignKey("user_accounts.id"))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime)
    validated_by: Mapped[int | None] = mapped_column(ForeignKey("user_accounts.id"))
    validated_at: Mapped[datetime | None] = mapped_column(DateTime)
    successor_of_asset_id: Mapped[int | None] = mapped_column(ForeignKey("asset_equipment.id", use_alter=True))
    supersedes_candidate_id: Mapped[int | None] = mapped_column(ForeignKey("asset_candidates.id"))
    activated_asset_id: Mapped[int | None] = mapped_column(ForeignKey("asset_equipment.id", use_alter=True))
    __table_args__ = (
        UniqueConstraint("tenant_id", "project_workspace_id", "candidate_code", name="uq_asset_candidate_code"),
        CheckConstraint("status IN ('DRAFT','SUBMITTED','VALIDATED','ACTIVATED')", name="ck_asset_candidate_state"),
        CheckConstraint(
            "status NOT IN ('VALIDATED','ACTIVATED') OR (validated_by IS NOT NULL AND validated_at IS NOT NULL AND validated_by<>created_by)",
            name="ck_asset_candidate_independent",
        ),
        CheckConstraint(
            "status<>'ACTIVATED' OR activated_asset_id IS NOT NULL", name="ck_asset_candidate_explicit_activation"
        ),
    )


class AssetEquipment(AssetRecord, Base):
    __tablename__ = "asset_equipment"
    asset_code: Mapped[str] = mapped_column(String(120))
    code_key: Mapped[str] = mapped_column(String(120))
    title: Mapped[str] = mapped_column(String(300))
    asset_type: Mapped[str] = mapped_column(String(80))
    current_version_id: Mapped[int | None] = mapped_column(ForeignKey("asset_versions.id", use_alter=True))
    asset_class_id: Mapped[int] = mapped_column(ForeignKey("asset_classes.id"))
    functional_location_id: Mapped[int] = mapped_column(ForeignKey("asset_functional_locations.id"))
    parent_asset_id: Mapped[int | None] = mapped_column(ForeignKey("asset_equipment.id"))
    manufacturer: Mapped[str] = mapped_column(String(300), default="")
    model: Mapped[str] = mapped_column(String(300), default="")
    serial_number: Mapped[str | None] = mapped_column(String(160))
    serial_key: Mapped[str | None] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(24), default="ACTIVE")
    activated_candidate_id: Mapped[int] = mapped_column(ForeignKey("asset_candidates.id"))
    activated_by: Mapped[int] = mapped_column(ForeignKey("user_accounts.id"))
    activated_at: Mapped[datetime] = mapped_column(DateTime)
    __table_args__ = (
        UniqueConstraint("tenant_id", "project_workspace_id", "code_key", name="uq_asset_equipment_code"),
        CheckConstraint("parent_asset_id IS NULL OR parent_asset_id<>id", name="ck_asset_equipment_parent"),
        CheckConstraint("status IN ('ACTIVE','INACTIVE','RETIRED')", name="ck_asset_equipment_state"),
    )


class AssetVersion(AssetRecord, Base):
    __tablename__ = "asset_versions"
    asset_id: Mapped[int] = mapped_column(ForeignKey("asset_equipment.id"))
    candidate_id: Mapped[int] = mapped_column(ForeignKey("asset_candidates.id"), unique=True)
    revision: Mapped[int] = mapped_column(default=1)
    effective_at: Mapped[datetime] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(24), default="ACTIVE")
    approved_by: Mapped[int] = mapped_column(ForeignKey("user_accounts.id"))
    class_snapshot: Mapped[dict] = mapped_column(JSON)
    technical_snapshot: Mapped[dict] = mapped_column(JSON)
    source_snapshot: Mapped[dict] = mapped_column(JSON)
    identity_snapshot: Mapped[dict] = mapped_column(JSON)
    assessment_reference: Mapped[dict] = mapped_column(JSON)
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("asset_versions.id"), unique=True)
    __table_args__ = (
        UniqueConstraint("tenant_id", "asset_id", "revision", name="uq_asset_version_revision"),
        CheckConstraint("revision>0 AND status='ACTIVE'", name="ck_asset_version_state"),
    )


class AssetSourceMapping(AssetRecord, Base):
    __tablename__ = "asset_source_mappings"
    candidate_id: Mapped[int] = mapped_column(ForeignKey("asset_candidates.id"))
    asset_id: Mapped[int | None] = mapped_column(ForeignKey("asset_equipment.id"))
    mapping_code: Mapped[str] = mapped_column(String(120))
    relationship: Mapped[str] = mapped_column(String(80))
    source_type: Mapped[str] = mapped_column(String(80))
    source_id: Mapped[int] = mapped_column()
    source_version: Mapped[int] = mapped_column()
    pinned_source_hash: Mapped[str] = mapped_column(String(64))
    source_reference: Mapped[dict] = mapped_column(JSON)
    document_references: Mapped[list] = mapped_column(JSON, default=list)
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "project_workspace_id", "candidate_id", "mapping_code", name="uq_asset_mapping_code"
        ),
        UniqueConstraint(
            "tenant_id",
            "candidate_id",
            "source_type",
            "source_id",
            "source_version",
            "relationship",
            name="uq_asset_mapping_source",
        ),
        CheckConstraint("source_id>0 AND source_version>0", name="ck_asset_mapping_exact_pin"),
    )


class AssetTechnicalData(AssetRecord, Base):
    __tablename__ = "asset_technical_data"
    candidate_id: Mapped[int] = mapped_column(ForeignKey("asset_candidates.id"))
    data_code: Mapped[str] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(24), default="PROPOSED")
    source_reference: Mapped[dict | None] = mapped_column(JSON)
    document_references: Mapped[list] = mapped_column(JSON, default=list)
    adopted_by: Mapped[int | None] = mapped_column(ForeignKey("user_accounts.id"))
    adopted_at: Mapped[datetime | None] = mapped_column(DateTime)
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("asset_technical_data.id"), unique=True)
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "project_workspace_id", "candidate_id", "data_code", name="uq_asset_technical_code"
        ),
        CheckConstraint("status IN ('PROPOSED','ADOPTED','REJECTED')", name="ck_asset_technical_state"),
        CheckConstraint(
            "status<>'ADOPTED' OR (adopted_by IS NOT NULL AND adopted_at IS NOT NULL AND adopted_by<>created_by)",
            name="ck_asset_technical_independent_adoption",
        ),
    )


class AssetAttributeValue(AssetRecord, Base):
    __tablename__ = "asset_attribute_values"
    technical_data_id: Mapped[int] = mapped_column(ForeignKey("asset_technical_data.id"))
    attribute_definition_id: Mapped[int] = mapped_column(ForeignKey("asset_class_attribute_definitions.id"))
    attribute_code: Mapped[str] = mapped_column(String(120))
    data_type: Mapped[str] = mapped_column(String(32))
    value_json: Mapped[dict] = mapped_column(JSON)
    unit_code: Mapped[str | None] = mapped_column(String(40))
    effective_date: Mapped[date | None] = mapped_column(Date)
    __table_args__ = (
        UniqueConstraint("tenant_id", "technical_data_id", "attribute_code", name="uq_asset_attribute_value"),
    )


class AssetDataConflict(AssetRecord, Base):
    __tablename__ = "asset_data_conflicts"
    candidate_id: Mapped[int] = mapped_column(ForeignKey("asset_candidates.id"))
    attribute_code: Mapped[str] = mapped_column(String(120))
    proposed_data_id: Mapped[int] = mapped_column(ForeignKey("asset_technical_data.id"))
    existing_data_id: Mapped[int] = mapped_column(ForeignKey("asset_technical_data.id"))
    competing_values: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(24), default="OPEN")
    resolution: Mapped[str | None] = mapped_column(String(24))
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey("user_accounts.id"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime)
    resolution_reason: Mapped[str | None] = mapped_column(Text)
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "candidate_id",
            "proposed_data_id",
            "existing_data_id",
            "attribute_code",
            name="uq_asset_data_conflict",
        ),
        CheckConstraint("status IN ('OPEN','RESOLVED')", name="ck_asset_conflict_state"),
        CheckConstraint(
            "status<>'RESOLVED' OR (resolution IN ('KEEP_EXISTING','ADOPT_PROPOSED') AND resolved_by IS NOT NULL AND resolved_at IS NOT NULL)",
            name="ck_asset_conflict_resolution",
        ),
    )


class AssetCriticalityAssessment(AssetRecord, Base):
    __tablename__ = "asset_criticality_assessments"
    candidate_id: Mapped[int] = mapped_column(ForeignKey("asset_candidates.id"))
    assessment_code: Mapped[str] = mapped_column(String(120))
    criteria_snapshot: Mapped[dict] = mapped_column(JSON)
    scores: Mapped[dict] = mapped_column(JSON)
    weighted_score: Mapped[Decimal] = mapped_column(Numeric(24, 8))
    band: Mapped[str] = mapped_column(String(80))
    document_references: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(24), default="DRAFT")
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("user_accounts.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime)
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("asset_criticality_assessments.id"), unique=True)
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "project_workspace_id", "candidate_id", "assessment_code", name="uq_asset_criticality_code"
        ),
        CheckConstraint("status IN ('DRAFT','APPROVED')", name="ck_asset_criticality_state"),
        CheckConstraint(
            "status<>'APPROVED' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL AND approved_by<>created_by)",
            name="ck_asset_criticality_independent",
        ),
    )


def _immutable(_mapper, _connection, row):
    if any(attribute.history.has_changes() for attribute in inspect(row).attrs):
        raise ValueError("ASSET_APPEND_ONLY_RECORD")


def _never_delete(_mapper, _connection, _row):
    raise ValueError("ASSET_APPEND_ONLY_RECORD")


def _frozen_transition(_mapper, _connection, row):
    history = inspect(row).attrs.status.history
    old = history.deleted[0] if history.deleted else row.status
    if isinstance(row, AssetCandidate) and old == "VALIDATED":
        allowed = {"status", "activated_asset_id", "version", "source_hash", "updated_by", "updated_at"}
        if row.status != "ACTIVATED" or any(
            attribute.history.has_changes() and attribute.key not in allowed for attribute in inspect(row).attrs
        ):
            raise ValueError("ASSET_VALIDATED_CANDIDATE_FROZEN")
    if old in {"APPROVED", "PUBLISHED", "ACTIVATED", "ADOPTED", "REJECTED", "RESOLVED"}:
        _immutable(_mapper, _connection, row)


for _model in (AssetVersion, AssetSourceMapping, AssetAttributeValue):
    event.listen(_model, "before_update", _immutable)
    event.listen(_model, "before_delete", _never_delete)

for _model in (
    FunctionalLocationVersion,
    AssetClass,
    AssetCandidate,
    AssetTechnicalData,
    AssetDataConflict,
    AssetCriticalityAssessment,
):
    event.listen(_model, "before_update", _frozen_transition)
    event.listen(_model, "before_delete", _never_delete)


def _frozen_attribute(_mapper, connection, row):
    status = connection.execute(
        AssetClass.__table__.select().with_only_columns(AssetClass.status).where(AssetClass.id == row.asset_class_id)
    ).scalar_one()
    if status == "PUBLISHED":
        raise ValueError("ASSET_PUBLISHED_CLASS_ATTRIBUTES_FROZEN")


for _operation in ("before_insert", "before_update", "before_delete"):
    event.listen(AssetClassAttributeDefinition, _operation, _frozen_attribute)


def _stable_identity(_mapper, _connection, row):
    state = inspect(row)
    fields = ("asset_code", "code_key") if isinstance(row, AssetEquipment) else ("location_code", "code_key")
    if any(state.attrs[field].history.has_changes() for field in fields):
        raise ValueError("ASSET_STABLE_IDENTITY_IMMUTABLE")


for _model in (FunctionalLocation, AssetEquipment):
    event.listen(_model, "before_update", _stable_identity)
    event.listen(_model, "before_delete", _never_delete)


CORE_COLLECTIONS = {
    "functional-locations": FunctionalLocation,
    "functional-location-versions": FunctionalLocationVersion,
    "candidates": AssetCandidate,
    "assets": AssetEquipment,
    "asset-versions": AssetVersion,
    "source-mappings": AssetSourceMapping,
    "technical-data": AssetTechnicalData,
    "attribute-values": AssetAttributeValue,
    "data-conflicts": AssetDataConflict,
    "criticality-assessments": AssetCriticalityAssessment,
}
