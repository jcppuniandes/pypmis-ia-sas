"""Typed preparation-only commands; no inventory, work order or live meter input."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, model_validator

from app.modules.asset_information.contracts import Code, Digest, DocumentPinIn, Identity, Input, ReasonIn, SourcePinIn
from app.modules.quality.schemas import ReferenceIn

Quantity = Annotated[Decimal, Field(gt=0, max_digits=24, decimal_places=8, allow_inf_nan=False)]
Capacity = Annotated[Decimal, Field(ge=0, max_digits=24, decimal_places=8, allow_inf_nan=False)]


class ApplicabilityIn(Input):
    scope_item_id: Identity | None = None
    system_id: Identity | None = None
    subsystem_id: Identity | None = None

    @model_validator(mode="after")
    def parent(self):
        if self.subsystem_id and not self.system_id:
            raise ValueError("ASSET_APPLICABILITY_SYSTEM_REQUIRED")
        return self


class FoundationIn(ReasonIn):
    candidate_id: Identity | None = None
    asset_id: Identity | None = None
    code: Code
    description: str = Field(min_length=1, max_length=10000)
    applicability: ApplicabilityIn = Field(default_factory=ApplicabilityIn)
    effective_from: AwareDatetime
    effective_to: AwareDatetime | None = None
    supersedes_id: Identity | None = None

    @model_validator(mode="after")
    def target(self):
        if (self.candidate_id is None) == (self.asset_id is None):
            raise ValueError("ASSET_EXACTLY_ONE_FOUNDATION_SUBJECT_REQUIRED")
        if self.effective_to and self.effective_to <= self.effective_from:
            raise ValueError("ASSET_FOUNDATION_EFFECTIVITY_INVALID")
        return self


class WarrantyIn(FoundationIn):
    vendor_id: Identity
    start_basis: Code
    start_reference: SourcePinIn | None = None
    start_date: date | None = None
    end_date: date | None = None
    duration_days: int | None = Field(default=None, gt=0, le=36500)
    terms: str = Field(min_length=1, max_length=10000)
    document_references: list[DocumentPinIn] = Field(min_length=1, max_length=80)

    @model_validator(mode="after")
    def dates(self):
        if self.start_basis == "EXPLICIT_DATE":
            if not self.start_date or self.start_reference is not None:
                raise ValueError("ASSET_WARRANTY_EXPLICIT_DATE_REQUIRED")
        elif not self.start_reference or self.start_date is not None:
            raise ValueError("ASSET_WARRANTY_NATIVE_START_EVENT_REQUIRED")
        if self.end_date and self.start_date and self.end_date < self.start_date:
            raise ValueError("ASSET_WARRANTY_END_BEFORE_START")
        if self.end_date is None and self.duration_days is None:
            raise ValueError("ASSET_WARRANTY_DURATION_OR_END_REQUIRED")
        return self


class DocumentRequirementIn(FoundationIn):
    category: Code
    mandatory: bool = True


class DocumentMappingIn(FoundationIn):
    requirement_id: Identity
    document_reference: DocumentPinIn
    engineering_reference: SourcePinIn | None = None


class SpareRequirementIn(FoundationIn):
    part_number: str = Field(min_length=1, max_length=160)
    spare_type: Code
    critical: bool = False
    recommended_quantity: Quantity
    uom: str = Field(min_length=1, max_length=40)
    technical_references: list[DocumentPinIn] = Field(min_length=1, max_length=80)


class SpareMappingIn(FoundationIn):
    requirement_id: Identity
    material_item_id: Identity
    uom: str = Field(min_length=1, max_length=40)


class BOMComponentIn(Input):
    material_item_id: Identity
    part_number: str = Field(min_length=1, max_length=160)
    quantity: Quantity
    uom: str = Field(min_length=1, max_length=40)


class BOMIn(FoundationIn):
    components: list[BOMComponentIn] = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def unique_components(self):
        identities = [(row.material_item_id, row.part_number) for row in self.components]
        if len(set(identities)) != len(identities):
            raise ValueError("ASSET_BOM_DUPLICATE_COMPONENT")
        return self


class ClassReferenceIn(Input):
    class_id: Identity
    version: Identity
    source_hash: Digest


class StrategyIn(FoundationIn):
    strategy_code: Code
    class_reference: ClassReferenceIn | None = None
    scope_reference: ReferenceIn | None = None

    @model_validator(mode="after")
    def scope(self):
        if self.scope_reference and self.scope_reference.target_kind != "SCOPE":
            raise ValueError("ASSET_MAINTENANCE_SCOPE_IDENTITY_REQUIRED")
        return self


class TaskIn(FoundationIn):
    strategy_id: Identity
    frequency_basis: Code
    frequency_interval: Quantity
    time_uom: str = Field(min_length=1, max_length=40)
    skill_role_reference: Identity
    duration: Quantity
    duration_uom: str = Field(min_length=1, max_length=40)
    safety_procedure_references: list[DocumentPinIn] = Field(min_length=1, max_length=80)


class FoundationPinIn(Input):
    id: Identity
    version: Identity
    source_hash: Digest


class PlanIn(FoundationIn):
    task_references: list[FoundationPinIn] = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def tasks(self):
        ids = [row.id for row in self.task_references]
        if len(set(ids)) != len(ids):
            raise ValueError("ASSET_PLAN_DUPLICATE_TASK")
        return self


class MeterIn(FoundationIn):
    meter_type: Code
    uom: str = Field(min_length=1, max_length=40)
    measurement_basis: str = Field(min_length=1, max_length=240)


class TrainingRequirementIn(FoundationIn):
    target_role_reference: Identity
    vendor_id: Identity | None = None
    required_date: date
    mandatory: bool = True


class TrainingEvidenceIn(FoundationIn):
    requirement_id: Identity
    target_role_reference: Identity
    vendor_id: Identity | None = None
    completed_date: date
    evidence_status: Code
    document_references: list[DocumentPinIn] = Field(min_length=1, max_length=80)


class ProcedureIn(FoundationIn):
    target_role_reference: Identity
    vendor_id: Identity | None = None
    required_date: date
    mandatory: bool = True
    document_references: list[DocumentPinIn] = Field(min_length=1, max_length=80)


class StaffingIn(FoundationIn):
    role_reference: Identity
    required_capacity: Capacity
    available_capacity: Capacity
    capacity_uom: str = Field(min_length=1, max_length=40)


class FoundationActionIn(ReasonIn):
    action: Literal["approve", "ready_for_cmms"]
