"""Typed operational acceptance, CMMS configuration and handover commands."""

from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from app.modules.asset_information.contracts import Code, DocumentPinIn, Identity, Input, ReasonIn


class AssessmentIn(ReasonIn):
    pass


class AcceptanceConditionIn(Input):
    description: str = Field(min_length=8, max_length=3000)
    responsible_user_id: Identity
    due_at: AwareDatetime
    evidence: list[DocumentPinIn] = Field(min_length=1, max_length=30)


class OperationsAcceptancePreparationIn(ReasonIn):
    asset_id: Identity
    assessment_id: Identity
    from_party: str = Field(min_length=1, max_length=300)
    to_party: str = Field(min_length=1, max_length=300)
    accepted_at: AwareDatetime
    conditions: list[AcceptanceConditionIn] = Field(default_factory=list, max_length=50)
    document_references: list[DocumentPinIn] = Field(min_length=1, max_length=40)

    @model_validator(mode="after")
    def separate_parties(self):
        if self.from_party.casefold() == self.to_party.casefold():
            raise ValueError("Operational transfer requires different from/to parties")
        return self


class OperationsAcceptanceIn(ReasonIn):
    preparation_id: Identity


class CMMSProfileRulesIn(Input):
    allowed_uoms: list[str] = Field(default_factory=list, max_length=500)
    required_document_types: list[str] = Field(default_factory=list, max_length=50)
    require_parent_in_package: bool = True
    require_operations_acceptance: bool = False
    require_independent_adopter: Literal[True] = True
    adopter_must_differ_from_approver: bool = False
    maximum_export_bytes: int = Field(default=5242880, ge=1, le=5242880)


class CMMSProfileIn(ReasonIn):
    code: Code
    title: str = Field(min_length=1, max_length=300)
    target_system: str = Field(min_length=1, max_length=120)
    rules: CMMSProfileRulesIn = Field(default_factory=CMMSProfileRulesIn)
    supersedes_id: Identity | None = None


class CMMSFieldMappingIn(ReasonIn):
    entity: Literal["ASSET", "LOCATION", "ATTRIBUTE", "SPARE", "DOCUMENT", "MAINTENANCE", "WARRANTY"]
    source_path: str = Field(min_length=1, max_length=240, pattern=r"^[A-Za-z_][A-Za-z0-9_.]*$")
    target_field: Code
    required: bool = False
    format: Literal["STRING", "INTEGER", "NUMBER", "BOOLEAN", "DATE", "DATETIME"] = "STRING"
    max_length: int | None = Field(default=None, gt=0, le=1000000)
    enum_values: list[str] = Field(default_factory=list, max_length=500)
    uom: str | None = Field(default=None, min_length=1, max_length=40)


class CMMSPackageIn(ReasonIn):
    code: Code
    title: str = Field(min_length=1, max_length=300)
    profile_id: Identity
    asset_ids: list[Identity] = Field(min_length=1, max_length=1000)
    supersedes_id: Identity | None = None

    @model_validator(mode="after")
    def unique_assets(self):
        if len(self.asset_ids) != len(set(self.asset_ids)):
            raise ValueError("Duplicate assets are not allowed in a handover package")
        return self


class CMMSReadyIn(ReasonIn):
    validation_id: Identity


class CMMSApproveIn(ReasonIn):
    assessment_id: Identity


class CMMSActivationDecisionIn(ReasonIn):
    status: Literal["ADOPTED", "REJECTED"]
    external_system_reference: str = Field(min_length=1, max_length=300)
    decided_at: AwareDatetime
    document_references: list[DocumentPinIn] = Field(min_length=1, max_length=40)
