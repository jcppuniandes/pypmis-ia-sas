"""O4A preparation facts; native documents, materials and vendors retain authority."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    event,
    inspect,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.modules.asset_information.base_models import AssetRecord


class FoundationSubject:
    candidate_id: Mapped[int | None] = mapped_column(ForeignKey("asset_candidates.id"), index=True)
    asset_id: Mapped[int | None] = mapped_column(ForeignKey("asset_equipment.id"), index=True)


class FoundationFact(FoundationSubject, AssetRecord):
    code: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text)
    applicability: Mapped[dict] = mapped_column(JSON, default=dict)
    subject_snapshot: Mapped[dict] = mapped_column(JSON)
    effective_from: Mapped[datetime] = mapped_column(DateTime)
    effective_to: Mapped[datetime | None] = mapped_column(DateTime)
    supersedes_id: Mapped[int | None] = mapped_column()
    status: Mapped[str] = mapped_column(String(24), default="DRAFT")


def constraints(label, *, approval=False):
    values = [
        CheckConstraint(
            "(candidate_id IS NOT NULL AND asset_id IS NULL) OR (candidate_id IS NULL AND asset_id IS NOT NULL)",
            name=f"ck_asset_{label}_subject",
        ),
        CheckConstraint("effective_to IS NULL OR effective_to>effective_from", name=f"ck_asset_{label}_effectivity"),
        CheckConstraint("version>0", name=f"ck_asset_{label}_version"),
        Index(
            f"uq_asset_{label}_candidate_version",
            "tenant_id",
            "project_workspace_id",
            "candidate_id",
            "code",
            "version",
            unique=True,
            postgresql_where=text("candidate_id IS NOT NULL"),
            sqlite_where=text("candidate_id IS NOT NULL"),
        ),
        Index(
            f"uq_asset_{label}_equipment_version",
            "tenant_id",
            "project_workspace_id",
            "asset_id",
            "code",
            "version",
            unique=True,
            postgresql_where=text("asset_id IS NOT NULL"),
            sqlite_where=text("asset_id IS NOT NULL"),
        ),
    ]
    if approval:
        values.append(
            CheckConstraint("status IN ('DRAFT','APPROVED','READY_FOR_CMMS')", name=f"ck_asset_{label}_state")
        )
        values.append(
            CheckConstraint(
                "status='DRAFT' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL AND approved_by<>created_by)",
                name=f"ck_asset_{label}_independent_approval",
            )
        )
    return tuple(values)


class AssetWarranty(FoundationFact, Base):
    __tablename__ = "asset_warranties"
    vendor_id: Mapped[int] = mapped_column(ForeignKey("procurement_vendors.id"))
    start_basis: Mapped[str] = mapped_column(String(80))
    start_reference: Mapped[dict | None] = mapped_column(JSON)
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    duration_days: Mapped[int | None] = mapped_column()
    terms: Mapped[str] = mapped_column(Text)
    document_references: Mapped[list] = mapped_column(JSON)
    __table_args__ = constraints("warranty") + (
        CheckConstraint("duration_days IS NULL OR duration_days>0", name="ck_asset_warranty_duration"),
        CheckConstraint(
            "end_date IS NULL OR start_date IS NULL OR end_date>=start_date", name="ck_asset_warranty_dates"
        ),
    )


class AssetDocumentRequirement(FoundationFact, Base):
    __tablename__ = "asset_document_requirements"
    category: Mapped[str] = mapped_column(String(80))
    mandatory: Mapped[bool] = mapped_column(default=True)
    __table_args__ = constraints("document_requirement")


class AssetDocumentMapping(FoundationFact, Base):
    __tablename__ = "asset_document_mappings"
    requirement_id: Mapped[int] = mapped_column(ForeignKey("asset_document_requirements.id"), index=True)
    document_reference: Mapped[dict] = mapped_column(JSON)
    engineering_reference: Mapped[dict | None] = mapped_column(JSON)
    __table_args__ = constraints("document_mapping")


class SparePartRequirement(FoundationFact, Base):
    __tablename__ = "asset_spare_part_requirements"
    part_number: Mapped[str] = mapped_column(String(160))
    spare_type: Mapped[str] = mapped_column(String(80))
    critical: Mapped[bool] = mapped_column(default=False)
    recommended_quantity: Mapped[Decimal] = mapped_column(Numeric(24, 8))
    uom: Mapped[str] = mapped_column(String(40))
    technical_references: Mapped[list] = mapped_column(JSON)
    __table_args__ = constraints("spare_requirement") + (
        CheckConstraint("recommended_quantity>0", name="ck_asset_spare_recommended_quantity"),
    )


class AssetSpareMapping(FoundationFact, Base):
    __tablename__ = "asset_spare_mappings"
    requirement_id: Mapped[int] = mapped_column(ForeignKey("asset_spare_part_requirements.id"), index=True)
    material_item_id: Mapped[int] = mapped_column(ForeignKey("procurement_material_items.id"))
    material_reference: Mapped[dict] = mapped_column(JSON)
    uom: Mapped[str] = mapped_column(String(40))
    __table_args__ = constraints("spare_mapping")


class AssetBOM(FoundationFact, Base):
    __tablename__ = "asset_boms"
    revision: Mapped[int] = mapped_column(default=1)
    components_json: Mapped[list] = mapped_column(JSON)
    __table_args__ = constraints("bom")


class ApprovedFoundation(FoundationFact):
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("user_accounts.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime)


class MaintenanceStrategy(ApprovedFoundation, Base):
    __tablename__ = "asset_maintenance_strategies"
    strategy_code: Mapped[str] = mapped_column(String(120))
    class_reference: Mapped[dict | None] = mapped_column(JSON)
    scope_reference: Mapped[dict | None] = mapped_column(JSON)
    __table_args__ = constraints("maintenance_strategy", approval=True)


class TaskTemplate(ApprovedFoundation, Base):
    __tablename__ = "asset_maintenance_task_templates"
    strategy_id: Mapped[int] = mapped_column(ForeignKey("asset_maintenance_strategies.id"))
    strategy_reference: Mapped[dict] = mapped_column(JSON)
    frequency_basis: Mapped[str] = mapped_column(String(80))
    frequency_interval: Mapped[Decimal] = mapped_column(Numeric(24, 8))
    time_uom: Mapped[str] = mapped_column(String(40))
    skill_role_reference: Mapped[int] = mapped_column(ForeignKey("security_roles.id"))
    duration: Mapped[Decimal] = mapped_column(Numeric(24, 8))
    duration_uom: Mapped[str] = mapped_column(String(40))
    safety_procedure_references: Mapped[list] = mapped_column(JSON)
    __table_args__ = constraints("task_template", approval=True) + (
        CheckConstraint("frequency_interval>0 AND duration>0", name="ck_asset_task_intervals"),
    )


class MaintenancePlanTemplate(ApprovedFoundation, Base):
    __tablename__ = "asset_maintenance_plan_templates"
    task_references: Mapped[list] = mapped_column(JSON)
    __table_args__ = constraints("plan_template", approval=True)


class MeterDefinition(FoundationFact, Base):
    __tablename__ = "asset_meter_definitions"
    meter_type: Mapped[str] = mapped_column(String(80))
    uom: Mapped[str] = mapped_column(String(40))
    measurement_basis: Mapped[str] = mapped_column(String(240))
    __table_args__ = constraints("meter")


class TrainingRequirement(FoundationFact, Base):
    __tablename__ = "asset_training_requirements"
    target_role_reference: Mapped[int] = mapped_column(ForeignKey("security_roles.id"))
    vendor_id: Mapped[int | None] = mapped_column(ForeignKey("procurement_vendors.id"))
    required_date: Mapped[date] = mapped_column(Date)
    mandatory: Mapped[bool] = mapped_column(default=True)
    __table_args__ = constraints("training_requirement")


class TrainingEvidence(FoundationFact, Base):
    __tablename__ = "asset_training_evidence"
    requirement_id: Mapped[int] = mapped_column(ForeignKey("asset_training_requirements.id"))
    target_role_reference: Mapped[int] = mapped_column(ForeignKey("security_roles.id"))
    vendor_id: Mapped[int | None] = mapped_column(ForeignKey("procurement_vendors.id"))
    completed_date: Mapped[date] = mapped_column(Date)
    evidence_status: Mapped[str] = mapped_column(String(80))
    document_references: Mapped[list] = mapped_column(JSON)
    __table_args__ = constraints("training_evidence")


class OperatingProcedureRequirement(FoundationFact, Base):
    __tablename__ = "asset_operating_procedure_requirements"
    target_role_reference: Mapped[int] = mapped_column(ForeignKey("security_roles.id"))
    vendor_id: Mapped[int | None] = mapped_column(ForeignKey("procurement_vendors.id"))
    required_date: Mapped[date] = mapped_column(Date)
    mandatory: Mapped[bool] = mapped_column(default=True)
    document_references: Mapped[list] = mapped_column(JSON)
    __table_args__ = constraints("operating_procedure")


class StaffingGap(FoundationFact, Base):
    __tablename__ = "asset_staffing_gaps"
    role_reference: Mapped[int] = mapped_column(ForeignKey("security_roles.id"))
    required_capacity: Mapped[Decimal] = mapped_column(Numeric(24, 8))
    available_capacity: Mapped[Decimal] = mapped_column(Numeric(24, 8))
    capacity_uom: Mapped[str] = mapped_column(String(40))
    __table_args__ = constraints("staffing_gap") + (
        CheckConstraint("required_capacity>=0 AND available_capacity>=0", name="ck_asset_staffing_capacity"),
    )


FOUNDATION_COLLECTIONS = {
    "warranties": AssetWarranty,
    "document-requirements": AssetDocumentRequirement,
    "documents": AssetDocumentMapping,
    "spare-requirements": SparePartRequirement,
    "spares": AssetSpareMapping,
    "boms": AssetBOM,
    "maintenance-strategies": MaintenanceStrategy,
    "maintenance-task-templates": TaskTemplate,
    "maintenance-plan-templates": MaintenancePlanTemplate,
    "meters": MeterDefinition,
    "training-requirements": TrainingRequirement,
    "training": TrainingEvidence,
    "procedures": OperatingProcedureRequirement,
    "staffing-gaps": StaffingGap,
}
MODELS = tuple(FOUNDATION_COLLECTIONS.values())


def _guard_foundation(_mapper, _connection, record):
    history = inspect(record).attrs.status.history
    previous = history.deleted[0] if history.deleted else record.status
    if previous == "APPROVED" and isinstance(record, MaintenancePlanTemplate) and record.status == "READY_FOR_CMMS":
        allowed = {"status", "version", "source_hash", "updated_by", "updated_at"}
        if not any(
            attribute.history.has_changes() for attribute in inspect(record).attrs if attribute.key not in allowed
        ):
            return
    if previous != "DRAFT":
        raise ValueError("ASSET_FOUNDATION_ACCEPTED_FACT_IMMUTABLE_USE_SUCCESSOR")


def _guard_delete(_mapper, _connection, _record):
    raise ValueError("ASSET_FOUNDATION_HISTORY_CANNOT_BE_DELETED")


for _model in MODELS:
    event.listen(_model, "before_update", _guard_foundation)
    event.listen(_model, "before_delete", _guard_delete)
