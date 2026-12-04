"""Strict O4A commands: identities are distinct from proposed/adopted values."""

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from app.modules.asset_information.contracts import Code, DocumentPinIn, Identity, Input, ReasonIn, SourcePinIn


class LocationIn(ReasonIn):
    location_code: Code
    title: str = Field(min_length=1, max_length=300)
    location_type: Code = "OTHER"
    discipline: Code = "GENERAL"
    area: str = Field(default="", max_length=300)
    description: str = Field(default="", max_length=5000)
    parent_location_id: Identity | None = None
    facility_workspace_id: Identity | None = None
    geographic_workspace_id: Identity | None = None
    system_id: Identity | None = None
    subsystem_id: Identity | None = None
    scope_id: Identity | None = None
    effective_at: AwareDatetime
    document_references: list[DocumentPinIn] = Field(default_factory=list, max_length=60)

    @model_validator(mode="after")
    def structural_parent(self):
        if self.subsystem_id is not None and self.system_id is None:
            raise ValueError("A native subsystem requires its explicit native system")
        return self


class ClassIn(ReasonIn):
    class_code: Code
    title: str = Field(min_length=1, max_length=300)
    asset_type: Code = "OTHER"
    description: str = Field(default="", max_length=5000)
    supersedes_id: Identity | None = None


class AttributeDefinitionIn(ReasonIn):
    attribute_code: Code
    title: str = Field(min_length=1, max_length=300)
    data_type: Literal[
        "TEXT", "INTEGER", "DECIMAL", "DATE", "BOOLEAN", "ENUM", "UNIT_NUMERIC", "REFERENCE", "DOCUMENT_REFERENCE"
    ]
    required: bool = False
    unit_code: str | None = Field(default=None, min_length=1, max_length=40)
    enum_values: list[str] = Field(default_factory=list, max_length=200)
    reference_types: list[str] = Field(default_factory=list, max_length=60)
    lower_limit: Decimal | None = Field(default=None, max_digits=24, decimal_places=8, allow_inf_nan=False)
    upper_limit: Decimal | None = Field(default=None, max_digits=24, decimal_places=8, allow_inf_nan=False)

    @model_validator(mode="after")
    def consistent(self):
        if self.data_type == "ENUM" and (not self.enum_values or len(set(self.enum_values)) != len(self.enum_values)):
            raise ValueError("Enumeration requires distinct configured choices")
        if self.data_type != "ENUM" and self.enum_values:
            raise ValueError("Choices apply only to ENUM")
        if self.data_type == "UNIT_NUMERIC" and not self.unit_code:
            raise ValueError("Unit numeric attribute requires an administered unit")
        if self.data_type != "UNIT_NUMERIC" and self.unit_code is not None:
            raise ValueError("A unit is permitted only for UNIT_NUMERIC")
        if self.data_type == "REFERENCE" and not self.reference_types:
            raise ValueError("Reference attribute requires explicit allowed native source types")
        if self.data_type != "REFERENCE" and self.reference_types:
            raise ValueError("Reference types apply only to REFERENCE")
        if self.lower_limit is not None and self.upper_limit is not None and self.lower_limit > self.upper_limit:
            raise ValueError("Invalid attribute limits")
        if self.data_type not in {"INTEGER", "DECIMAL", "UNIT_NUMERIC"} and (
            self.lower_limit is not None or self.upper_limit is not None
        ):
            raise ValueError("Numeric limits apply only to numeric attributes")
        return self


class CandidateIn(ReasonIn):
    candidate_code: Code
    asset_code: Code
    title: str = Field(min_length=1, max_length=300)
    asset_class_id: Identity
    functional_location_id: Identity
    parent_asset_id: Identity | None = None
    manufacturer: str = Field(default="", max_length=300)
    model: str = Field(default="", max_length=300)
    serial_number: str | None = Field(default=None, min_length=1, max_length=160)
    scope_id: Identity
    system_id: Identity
    subsystem_id: Identity | None = None
    turnover_acceptance_reference: SourcePinIn
    source_references: list[SourcePinIn] = Field(min_length=1, max_length=100)
    document_references: list[DocumentPinIn] = Field(default_factory=list, max_length=80)
    successor_of_asset_id: Identity | None = None
    supersedes_candidate_id: Identity | None = None


class CandidateActionIn(ReasonIn):
    action: Literal["submit", "validate"]


class ActivateAssetIn(ReasonIn):
    assessment_id: Identity
    effective_at: AwareDatetime


class MappingIn(ReasonIn):
    candidate_id: Identity
    mapping_code: Code
    relationship: Code
    source_reference: SourcePinIn
    document_references: list[DocumentPinIn] = Field(default_factory=list, max_length=40)


class AttributeValueIn(Input):
    attribute_code: Code
    value: str | int | float | bool | dict
    unit_code: str | None = Field(default=None, min_length=1, max_length=40)
    effective_date: date | None = None


class TechnicalDataIn(ReasonIn):
    candidate_id: Identity
    data_code: Code
    attributes: list[AttributeValueIn] = Field(min_length=1, max_length=200)
    source_reference: SourcePinIn | None = None
    document_references: list[DocumentPinIn] = Field(default_factory=list, max_length=60)
    supersedes_id: Identity | None = None

    @model_validator(mode="after")
    def distinct(self):
        codes = [item.attribute_code for item in self.attributes]
        if len(set(codes)) != len(codes):
            raise ValueError("Attribute codes must be distinct")
        if not self.source_reference and not self.document_references:
            raise ValueError("Explicit evidence for proposed technical data is required")
        return self


class ConflictResolutionIn(ReasonIn):
    resolution: Literal["KEEP_EXISTING", "ADOPT_PROPOSED"]


class CriticalityScoreIn(Input):
    criterion_code: Code
    score: Decimal = Field(max_digits=24, decimal_places=8, allow_inf_nan=False)


class CriticalityIn(ReasonIn):
    candidate_id: Identity
    assessment_code: Code
    scores: list[CriticalityScoreIn] = Field(min_length=1, max_length=60)
    document_references: list[DocumentPinIn] = Field(min_length=1, max_length=40)
    supersedes_id: Identity | None = None

    @model_validator(mode="after")
    def distinct(self):
        if len({item.criterion_code for item in self.scores}) != len(self.scores):
            raise ValueError("Criticality criteria must be distinct")
        return self
