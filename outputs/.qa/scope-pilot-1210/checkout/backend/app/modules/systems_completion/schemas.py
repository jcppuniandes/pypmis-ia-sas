"""Typed completion contracts; canonical IDs and frozen evidence, never native writes."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, model_validator

from app.modules.quality.schemas import DocumentPinIn, Input, ReasonIn, ReferenceIn, SourcePinIn

Identity = Annotated[int, Field(gt=0)]
Code = Annotated[str, Field(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:/-]*$")]
Quantity = Annotated[Decimal, Field(gt=0, max_digits=24, decimal_places=8)]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class TargetIn(Input):
    system_id: Identity
    subsystem_id: Identity | None = None
    package_id: Identity | None = None


class DefinitionIn(ReasonIn):
    title: str = Field(min_length=1, max_length=300)
    description: str = Field(default="", max_length=10000)
    effective_date: date
    document_references: list[DocumentPinIn] = Field(default_factory=list, max_length=80)


class SystemizationIn(DefinitionIn):
    code: Code
    mapping_strategy: str = Field(min_length=8, max_length=10000)


class SystemIn(DefinitionIn):
    systemization_plan_id: Identity
    system_code: Code
    system_type: str = Field(min_length=1, max_length=80)
    discipline: str = Field(default="GENERAL", min_length=1, max_length=80)
    responsible_user_id: Identity
    location_reference: ReferenceIn | None = None
    parent_system_id: Identity | None = None
    planned_completion_date: date | None = None
    planned_startup_date: date | None = None

    @model_validator(mode="after")
    def dates(self):
        if (
            self.planned_completion_date
            and self.planned_startup_date
            and self.planned_startup_date < self.planned_completion_date
        ):
            raise ValueError("Start-up cannot be planned before completion")
        return self


class SubsystemIn(DefinitionIn):
    system_id: Identity
    subsystem_code: Code
    discipline: str = Field(default="GENERAL", min_length=1, max_length=80)
    responsible_user_id: Identity
    location_reference: ReferenceIn | None = None
    planned_completion_date: date | None = None


class BoundaryIn(ReasonIn):
    system_id: Identity
    subsystem_id: Identity | None = None
    boundary_code: Code
    boundary_type: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=8, max_length=10000)
    interface_references: list[ReferenceIn | SourcePinIn] = Field(default_factory=list, max_length=80)
    effective_at: AwareDatetime
    document_references: list[DocumentPinIn] = Field(min_length=1, max_length=80)
    supersedes_id: Identity | None = None


class MappingIn(ReasonIn):
    system_id: Identity
    subsystem_id: Identity | None = None
    mapping_code: Code
    mapping_type: Literal["SCOPE", "PLAN", "AWP", "TAG", "VENDOR_DOCUMENT"]
    target_reference: ReferenceIn | SourcePinIn
    quantity: Quantity | None = None
    uom: str | None = Field(default=None, min_length=1, max_length=40)
    effective_at: AwareDatetime
    action: Literal["SET", "REMOVE"] = "SET"
    document_references: list[DocumentPinIn] = Field(min_length=1, max_length=80)
    supersedes_id: Identity | None = None

    @model_validator(mode="after")
    def quantity_unit(self):
        if (self.quantity is None) != (self.uom is None):
            raise ValueError("Quantity and UOM must be explicit together")
        return self


class PackageIn(DefinitionIn):
    system_id: Identity
    subsystem_id: Identity | None = None
    package_code: Code
    completion_type: str = Field(min_length=1, max_length=80)
    discipline: str = Field(default="GENERAL", min_length=1, max_length=80)
    responsible_user_id: Identity
    planned_date: date | None = None


class ItemIn(ReasonIn):
    system_id: Identity
    subsystem_id: Identity | None = None
    package_id: Identity
    item_code: Code
    title: str = Field(min_length=1, max_length=300)
    item_type: str = Field(min_length=1, max_length=80)
    source_references: list[ReferenceIn | SourcePinIn] = Field(min_length=1, max_length=80)
    document_references: list[DocumentPinIn] = Field(default_factory=list, max_length=80)


class RequirementIn(ReasonIn):
    system_id: Identity
    subsystem_id: Identity | None = None
    package_id: Identity
    item_id: Identity | None = None
    requirement_code: Code
    title: str = Field(min_length=1, max_length=300)
    requirement_type: str = Field(min_length=1, max_length=80)
    acceptance_criterion: str = Field(min_length=8, max_length=10000)
    evidence_kind: Literal["SOURCE", "CHECK_SHEET", "DOCUMENT", "ATTESTATION"]
    source_reference: SourcePinIn | None = None
    document_reference: DocumentPinIn | None = None
    quantity: Quantity | None = None
    uom: str | None = Field(default=None, min_length=1, max_length=40)
    mandatory: bool = True
    responsible_role: str = Field(min_length=1, max_length=120)
    sequence: int = Field(gt=0, le=100000)

    @model_validator(mode="after")
    def evidence(self):
        if self.evidence_kind == "SOURCE" and not self.source_reference:
            raise ValueError("Canonical pinned source required")
        if self.evidence_kind in {"DOCUMENT", "ATTESTATION"} and not self.document_reference:
            raise ValueError("Controlled document evidence required")
        if (self.quantity is None) != (self.uom is None):
            raise ValueError("Quantity and UOM must be explicit together")
        return self


class CheckItemIn(Input):
    code: Code
    label: str = Field(min_length=1, max_length=500)
    response_type: Literal["PASS_FAIL", "BOOLEAN", "NUMERIC", "TEXT"]
    required: bool = True
    evidence_required: bool = True
    uom: str | None = Field(default=None, min_length=1, max_length=40)
    lower_limit: Decimal | None = None
    upper_limit: Decimal | None = None

    @model_validator(mode="after")
    def limits(self):
        values = (self.lower_limit, self.upper_limit)
        if any(value is not None and not value.is_finite() for value in values):
            raise ValueError("Finite limits required")
        if self.response_type == "NUMERIC" and (not self.uom or all(value is None for value in values)):
            raise ValueError("Numeric checks require a unit and bounded criterion")
        if self.response_type != "NUMERIC" and (self.uom or any(value is not None for value in values)):
            raise ValueError("Numeric limits apply only to numeric checks")
        if all(value is not None for value in values) and self.upper_limit < self.lower_limit:
            raise ValueError("Consistent numeric limits required")
        return self


class CheckSheetIn(DefinitionIn):
    code: Code
    sheet_type: str = Field(default="GENERAL", min_length=1, max_length=80)
    items: list[CheckItemIn] = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def distinct(self):
        if len({row.code for row in self.items}) != len(self.items):
            raise ValueError("Check codes must be unique")
        if not any(row.required for row in self.items):
            raise ValueError("At least one independently verifiable required check is necessary")
        return self


class CheckResponseIn(Input):
    code: Code
    value: str | bool | Decimal
    evidence_references: list[DocumentPinIn] = Field(default_factory=list, max_length=40)


class CheckExecutionIn(ReasonIn):
    system_id: Identity
    subsystem_id: Identity | None = None
    package_id: Identity
    template_id: Identity
    template_version: Identity | None = None
    template_hash: Digest | None = None
    execution_code: Code
    executed_at: AwareDatetime
    responses: list[CheckResponseIn] = Field(min_length=1, max_length=200)
    requirement_ids: list[Identity] = Field(default_factory=list, max_length=200)
    source_references: list[SourcePinIn] = Field(default_factory=list, max_length=80)
    document_references: list[DocumentPinIn] = Field(min_length=1, max_length=80)
    supersedes_id: Identity | None = None

    @model_validator(mode="after")
    def distinct(self):
        if len({row.code for row in self.responses}) != len(self.responses):
            raise ValueError("Check responses must be unique")
        if len(set(self.requirement_ids)) != len(self.requirement_ids):
            raise ValueError("Requirement identities must be unique")
        if (self.template_version is None) != (self.template_hash is None):
            raise ValueError("Observed template version and hash must be supplied together")
        return self


class PunchIn(ReasonIn):
    system_id: Identity
    subsystem_id: Identity | None = None
    package_id: Identity | None = None
    punch_code: Code
    title: str = Field(min_length=1, max_length=300)
    description: str = Field(min_length=8, max_length=10000)
    category: str = Field(min_length=1, max_length=80)
    responsible_user_id: Identity
    due_date: date | None = None
    quality_reference: SourcePinIn | None = None
    document_references: list[DocumentPinIn] = Field(min_length=1, max_length=80)


class PunchActionIn(ReasonIn):
    action: Literal["start", "complete", "close"]
    verification_reference: SourcePinIn | None = None
    document_references: list[DocumentPinIn] = Field(default_factory=list, max_length=80)


class DefinitionActionIn(ReasonIn):
    action: Literal["submit", "approve", "successor"]


class CheckActionIn(ReasonIn):
    action: Literal["ready", "start", "submit", "verify", "accept", "reject"]


class CertificateIn(ReasonIn):
    system_id: Identity
    subsystem_id: Identity | None = None
    package_id: Identity | None = None
    certificate_code: Code
    effective_at: AwareDatetime
    document_references: list[DocumentPinIn] = Field(min_length=1, max_length=80)
    supersedes_id: Identity | None = None


class ProfileIn(ReasonIn):
    code: Code
    name: str = Field(min_length=1, max_length=300)
    content_json: dict


class ProfileUpdateIn(ReasonIn):
    name: str = Field(min_length=1, max_length=300)
    content_json: dict
