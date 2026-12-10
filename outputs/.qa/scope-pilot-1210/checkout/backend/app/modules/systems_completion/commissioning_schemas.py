"""Typed commissioning input; no native Progress/Cost/Contract/P6 write fields."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, model_validator

from app.modules.systems_completion.schemas import DocumentPinIn, Input, ReasonIn, SourcePinIn

Identity = Annotated[int, Field(gt=0)]
Code = Annotated[str, Field(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:/-]*$")]
Number = Annotated[Decimal, Field(max_digits=24, decimal_places=8, allow_inf_nan=False)]


class CommissioningTargetIn(Input):
    system_id: Identity
    subsystem_id: Identity | None = None
    rfc_id: Identity | None = None


class CommissioningPrerequisitesIn(Input):
    temporary_systems_identified: bool = False
    temporary_system_references: list[DocumentPinIn] = Field(default_factory=list, max_length=50)
    isolation_reference: DocumentPinIn | None = None
    operating_procedure_references: list[DocumentPinIn] = Field(default_factory=list, max_length=50)
    vendor_reference: DocumentPinIn | None = None
    safety_reference: DocumentPinIn | None = None
    permit_reference: DocumentPinIn | None = None
    training_references: list[DocumentPinIn] = Field(default_factory=list, max_length=50)
    vendor_document_references: list[DocumentPinIn] = Field(default_factory=list, max_length=50)
    configuration_reference: DocumentPinIn | None = None
    configuration_frozen: bool = False
    dossier_minimum_reference: DocumentPinIn | None = None


class CommissioningPackageBaseIn(ReasonIn):
    code: Code
    title: str = Field(min_length=1, max_length=300)
    system_id: Identity
    subsystem_id: Identity | None = None
    description: str = Field(default="", max_length=5000)
    responsible_user_id: Identity
    planned_start: date | None = None
    planned_finish: date | None = None
    source_references: list[SourcePinIn] = Field(default_factory=list, max_length=100)
    document_references: list[DocumentPinIn] = Field(min_length=1, max_length=50)
    prerequisites: CommissioningPrerequisitesIn
    supersedes_id: Identity | None = None

    @model_validator(mode="after")
    def ordered_dates(self):
        if self.planned_start and self.planned_finish and self.planned_finish < self.planned_start:
            raise ValueError("Planned finish cannot precede planned start")
        return self


class PreCommissioningPackageIn(CommissioningPackageBaseIn):
    mechanical_completion_id: Identity
    activity_types: list[str] = Field(min_length=1, max_length=50)


class CommissioningPackageIn(CommissioningPackageBaseIn):
    rfc_id: Identity
    scope: str = Field(min_length=3, max_length=5000)
    system_targets: list[CommissioningTargetIn] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def distinct_targets(self):
        keys = {(row.system_id, row.subsystem_id) for row in self.system_targets}
        if len(keys) != len(self.system_targets) or (self.system_id, self.subsystem_id) not in keys:
            raise ValueError("Distinct system targets must include the primary package target")
        return self


class CommissioningStepIn(Input):
    code: Code
    instruction: str = Field(min_length=3, max_length=3000)
    mandatory: bool = True


class CommissioningCriterionIn(Input):
    code: Code
    label: str = Field(min_length=1, max_length=500)
    kind: Literal["NUMERIC", "QUALITATIVE"]
    mandatory: bool = True
    uom: str | None = Field(default=None, min_length=1, max_length=40)
    lower_limit: Number | None = None
    upper_limit: Number | None = None
    expected: str | None = Field(default=None, min_length=1, max_length=500)

    @model_validator(mode="after")
    def typed_criterion(self):
        if self.kind == "NUMERIC":
            if not self.uom or (self.lower_limit is None and self.upper_limit is None) or self.expected is not None:
                raise ValueError("Numeric criterion requires units and at least one explicit limit")
            if self.lower_limit is not None and self.upper_limit is not None and self.lower_limit > self.upper_limit:
                raise ValueError("Criterion limits are reversed")
        elif self.expected is None or self.lower_limit is not None or self.upper_limit is not None or self.uom:
            raise ValueError("Qualitative criterion requires an expected response, not numeric limits")
        return self


class ProcedureBaseIn(ReasonIn):
    code: Code
    title: str = Field(min_length=1, max_length=300)
    package_id: Identity
    purpose: str = Field(min_length=3, max_length=5000)
    method: str = Field(min_length=3, max_length=5000)
    steps: list[CommissioningStepIn] = Field(min_length=1, max_length=100)
    criteria: list[CommissioningCriterionIn] = Field(min_length=1, max_length=100)
    engineering_references: list[SourcePinIn] = Field(min_length=1, max_length=40)
    vendor_document_references: list[DocumentPinIn] = Field(default_factory=list, max_length=50)
    safety_references: list[DocumentPinIn] = Field(min_length=1, max_length=50)
    instrument_references: list[SourcePinIn] = Field(default_factory=list, max_length=50)
    document_references: list[DocumentPinIn] = Field(min_length=1, max_length=50)
    supersedes_id: Identity | None = None
    mandatory: bool = True

    @model_validator(mode="after")
    def distinct_steps_and_criteria(self):
        if len({row.code for row in self.steps}) != len(self.steps) or len({row.code for row in self.criteria}) != len(
            self.criteria
        ):
            raise ValueError("Steps and acceptance criteria require distinct codes")
        if not any(row.mandatory for row in self.steps) or not any(row.mandatory for row in self.criteria):
            raise ValueError("A procedure needs mandatory steps and acceptance criteria")
        return self


class PreCommissioningProcedureIn(ProcedureBaseIn):
    activity_type: str = Field(min_length=1, max_length=80)


class CommissioningProcedureIn(ProcedureBaseIn):
    procedure_type: str = Field(min_length=1, max_length=80)


class DefinitionActionIn(ReasonIn):
    action: Literal["submit", "approve"]


class FunctionalTestIn(ReasonIn):
    code: Code
    title: str = Field(min_length=1, max_length=300)
    package_id: Identity
    procedure_id: Identity
    test_kind: Literal["FUNCTIONAL", "PERFORMANCE", "RELIABILITY_RUN"] = "FUNCTIONAL"
    mandatory: bool = True
    criteria: list[CommissioningCriterionIn] = Field(min_length=1, max_length=100)
    document_references: list[DocumentPinIn] = Field(min_length=1, max_length=50)
    supersedes_id: Identity | None = None

    @model_validator(mode="after")
    def distinct_criteria(self):
        if len({row.code for row in self.criteria}) != len(self.criteria):
            raise ValueError("Test criteria require distinct codes")
        if not any(row.mandatory for row in self.criteria):
            raise ValueError("A test requires mandatory acceptance criteria")
        return self


class CommissioningExecutionIn(ReasonIn):
    code: Code
    procedure_id: Identity
    planned_for: AwareDatetime
    participants: list[Identity] = Field(min_length=1, max_length=50)
    conditions: str = Field(min_length=3, max_length=5000)
    source_references: list[SourcePinIn] = Field(default_factory=list, max_length=100)
    document_references: list[DocumentPinIn] = Field(min_length=1, max_length=50)
    supersedes_id: Identity | None = None

    @model_validator(mode="after")
    def distinct_participants(self):
        if len(set(self.participants)) != len(self.participants):
            raise ValueError("Participants must be distinct active users")
        return self


class FunctionalTestExecutionIn(CommissioningExecutionIn):
    test_id: Identity


class CommissioningMeasurementIn(Input):
    code: Code
    value: Number | None = None
    text: str | None = Field(default=None, min_length=1, max_length=500)
    uom: str | None = Field(default=None, min_length=1, max_length=40)
    step_code: Code | None = None

    @model_validator(mode="after")
    def typed_value(self):
        if (self.value is None) == (self.text is None):
            raise ValueError("Exactly one numeric or qualitative measurement is required")
        return self


class CommissioningExecutionActionIn(ReasonIn):
    action: Literal["ready", "start", "submit", "pass", "fail", "conditional"]
    executed_at: AwareDatetime | None = None
    measurements: list[CommissioningMeasurementIn] = Field(default_factory=list, max_length=200)
    completed_step_codes: list[Code] = Field(default_factory=list, max_length=100)
    exceptions: str = Field(default="", max_length=5000)
    document_references: list[DocumentPinIn] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def capture_only_on_submission(self):
        if self.action == "submit":
            if self.executed_at is None or not self.measurements or not self.document_references:
                raise ValueError("Submission requires observed time, measurements and evidence")
            if len({row.code for row in self.measurements}) != len(self.measurements):
                raise ValueError("Measurement criteria cannot be duplicated")
            if len(set(self.completed_step_codes)) != len(self.completed_step_codes):
                raise ValueError("Completed procedure steps cannot be duplicated")
        elif self.executed_at is not None or self.measurements or self.completed_step_codes or self.exceptions:
            raise ValueError("Review and transition cannot overwrite the submitted observation")
        return self


class CommissioningEventIn(ReasonIn):
    code: Code
    system_id: Identity
    subsystem_id: Identity | None = None
    package_id: Identity | None = None
    event_type: str = Field(min_length=1, max_length=80)
    title: str = Field(min_length=1, max_length=300)
    description: str = Field(min_length=3, max_length=5000)
    observed_at: AwareDatetime
    source_references: list[SourcePinIn] = Field(default_factory=list, max_length=100)
    document_references: list[DocumentPinIn] = Field(min_length=1, max_length=50)


class CommissioningDeficiencyIn(ReasonIn):
    code: Code
    system_id: Identity
    subsystem_id: Identity | None = None
    package_id: Identity | None = None
    event_id: Identity | None = None
    title: str = Field(min_length=1, max_length=300)
    description: str = Field(min_length=3, max_length=5000)
    deficiency_type: str = Field(min_length=1, max_length=80)
    blocking: bool = True
    responsible_user_id: Identity
    due_date: date
    source_references: list[SourcePinIn] = Field(default_factory=list, max_length=100)
    document_references: list[DocumentPinIn] = Field(min_length=1, max_length=50)


class CommissioningDeficiencyActionIn(ReasonIn):
    action: Literal["start", "complete", "verify"]
    document_references: list[DocumentPinIn] = Field(default_factory=list, max_length=50)
    verification_reference: SourcePinIn | None = None


class CommissioningCertificateIn(ReasonIn):
    code: Code
    system_id: Identity
    subsystem_id: Identity | None = None
    package_id: Identity
    effective_at: AwareDatetime
    document_references: list[DocumentPinIn] = Field(min_length=1, max_length=50)
    supersedes_id: Identity | None = None


class EnergizationAuthorizationIn(ReasonIn):
    code: Code
    rfc_id: Identity
    effective_at: AwareDatetime
    expires_at: AwareDatetime
    operating_mode: str = Field(min_length=1, max_length=120)
    safety_reference: DocumentPinIn
    permit_reference: DocumentPinIn
    isolation_reference: DocumentPinIn
    document_references: list[DocumentPinIn] = Field(min_length=1, max_length=50)
    supersedes_id: Identity | None = None

    @model_validator(mode="after")
    def authorization_window(self):
        if self.expires_at <= self.effective_at:
            raise ValueError("Authorization expiry must follow its effective time")
        return self


class EnergizationEventIn(ReasonIn):
    code: Code
    authorization_id: Identity
    actual_at: AwareDatetime
    operating_mode: str = Field(min_length=1, max_length=120)
    initial_conditions: str = Field(min_length=3, max_length=5000)
    document_references: list[DocumentPinIn] = Field(min_length=1, max_length=50)


class SystemStartUpEventIn(ReasonIn):
    code: Code
    rfsu_id: Identity
    actual_at: AwareDatetime
    operating_mode: str = Field(min_length=1, max_length=120)
    initial_conditions: str = Field(min_length=3, max_length=5000)
    document_references: list[DocumentPinIn] = Field(min_length=1, max_length=50)
