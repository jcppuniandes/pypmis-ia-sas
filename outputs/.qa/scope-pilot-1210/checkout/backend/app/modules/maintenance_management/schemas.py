"""Strict typed O4B commands, without costs, inventory writes or CMMS connectors."""

from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, model_validator

from app.modules.asset_information.contracts import Code, DocumentPinIn, Identity, ReasonIn

Number = Annotated[Decimal, Field(ge=0, max_digits=24, decimal_places=8)]
SignedNumber = Annotated[Decimal, Field(max_digits=24, decimal_places=8)]
Positive = Annotated[Decimal, Field(gt=0, max_digits=24, decimal_places=8)]
Priority = Literal["LOW", "NORMAL", "HIGH", "CRITICAL"]


class SubjectIn(ReasonIn):
    asset_id: Identity | None = None
    functional_location_id: Identity | None = None

    @model_validator(mode="after")
    def subject_required(self):
        if self.asset_id is None and self.functional_location_id is None:
            raise ValueError("Canonical asset or functional location required")
        return self


class RequestIn(SubjectIn):
    code: Code
    description: str = Field(min_length=3, max_length=3000)
    priority: Priority = "NORMAL"


class WorkOrderIn(RequestIn):
    recurrence_due_id: Identity | None = None
    recurrence_occurrence_id: Identity | None = None
    request_id: Identity | None = None
    due_event_id: Identity | None = None
    failure_event_id: Identity | None = None
    responsible_user_id: Identity
    planned_start: AwareDatetime
    planned_finish: AwareDatetime

    @model_validator(mode="after")
    def ordered_dates(self):
        if ((self.recurrence_due_id or self.recurrence_occurrence_id) and
            sum(bool(x) for x in (self.recurrence_due_id,self.recurrence_occurrence_id,self.request_id,self.due_event_id,self.failure_event_id)) != 1):
            raise ValueError("Use one recurring origin for the order")
        if self.planned_finish <= self.planned_start:
            raise ValueError("Planned finish must follow planned start")
        return self


class ScheduleIn(ReasonIn):
    code: Code
    description: str = Field(min_length=3, max_length=3000)
    asset_id: Identity
    template_id: Identity
    due_at: AwareDatetime


class MeterReadingIn(ReasonIn):
    asset_id: Identity
    meter_definition_id: Identity
    observed_at: AwareDatetime
    reading_value: Number
    uom: str = Field(min_length=1, max_length=40)
    evidence_documents: list[DocumentPinIn] = Field(default_factory=list, max_length=30)


class ConditionReadingIn(ReasonIn):
    asset_id: Identity
    observed_at: AwareDatetime
    condition_code: Code
    severity: Literal["NORMAL", "WARNING", "CRITICAL"]
    observation: str = Field(min_length=3, max_length=3000)
    measured_value: SignedNumber | None = None
    uom: str | None = Field(default=None, min_length=1, max_length=40)
    evidence_documents: list[DocumentPinIn] = Field(default_factory=list, max_length=30)

    @model_validator(mode="after")
    def measurement_pair(self):
        if (self.measured_value is None) != (self.uom is None):
            raise ValueError("Measurement and unit must be supplied together")
        return self


class FailureEventIn(ReasonIn):
    code: Code
    asset_id: Identity
    occurred_at: AwareDatetime
    symptom: str = Field(min_length=3, max_length=3000)
    failure_mode: str = Field(min_length=2, max_length=160)
    effect: str = Field(min_length=3, max_length=3000)
    evidence_documents: list[DocumentPinIn] = Field(default_factory=list, max_length=30)


class TaskExecutionIn(ReasonIn):
    work_order_id: Identity
    task_code: Code
    sequence: int = Field(ge=1, le=10000)
    result: Literal["PASS", "FAIL", "NOT_APPLICABLE"]
    observed_at: AwareDatetime
    observation: str = Field(min_length=3, max_length=3000)
    evidence_documents: list[DocumentPinIn] = Field(min_length=1, max_length=30)


class ResourceUsageIn(ReasonIn):
    work_order_id: Identity
    usage_kind: Literal["LABOR", "EQUIPMENT", "MATERIAL"]
    quantity: Positive
    uom: str = Field(min_length=1, max_length=40)
    observed_at: AwareDatetime
    resource_user_id: Identity | None = None
    equipment_asset_id: Identity | None = None
    material_item_id: Identity | None = None
    evidence_documents: list[DocumentPinIn] = Field(default_factory=list, max_length=30)

    @model_validator(mode="after")
    def exact_resource(self):
        fields = {"LABOR": "resource_user_id", "EQUIPMENT": "equipment_asset_id", "MATERIAL": "material_item_id"}
        selected = fields[self.usage_kind]
        if any((getattr(self, field) is None) == (field == selected) for field in fields.values()):
            raise ValueError("Exactly the typed resource for usage kind is required")
        return self


class CompleteIn(ReasonIn):
    completion_summary: str = Field(min_length=8, max_length=3000)
    evidence_documents: list[DocumentPinIn] = Field(min_length=1, max_length=30)


class ReturnServiceIn(ReasonIn):
    service_observation: str = Field(min_length=8, max_length=3000)
    evidence_documents: list[DocumentPinIn] = Field(min_length=1, max_length=30)
