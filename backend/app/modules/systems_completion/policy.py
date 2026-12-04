"""Governed O3C methodologies and non-waivable authority boundaries."""

from copy import deepcopy
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

PROFILE_KIND = "systems_completion_profile"
SOD_KEYS = {
    "definition_author_cannot_approve",
    "completion_executor_cannot_verify",
    "completion_verifier_cannot_accept",
    "mc_preparer_cannot_approve",
    "punch_owner_cannot_verify",
    "punch_completer_cannot_verify",
    "commissioning_author_cannot_approve",
    "commissioning_executor_cannot_verify",
    "rfc_preparer_cannot_approve",
    "rfsu_executor_cannot_approve",
    "turnover_preparer_cannot_accept",
    "energization_authorizer_cannot_record",
    "startup_authorizer_cannot_record",
}
DEFAULT_PROFILE = {
    "scope": {"type": "tenant", "workspace_id": None},
    "inherit_to_descendants": True,
    "effective_from": None,
    "effective_to": None,
    "system_types": ["PROCESS", "UTILITY", "ELECTRICAL", "CONTROL", "STRUCTURAL", "OTHER"],
    "completion_item_types": [
        "EQUIPMENT",
        "LINE",
        "CABLE",
        "INSTRUMENT",
        "PANEL",
        "STRUCTURE",
        "CIRCUIT",
        "LOOP",
        "PACKAGE",
        "TAG",
        "OTHER",
    ],
    "completion_types": ["MECHANICAL", "SYSTEM", "SUBSYSTEM", "TURNOVER"],
    "completion_requirement_types": [
        "CONSTRUCTION",
        "QUALITY_ACCEPTANCE",
        "INSPECTION",
        "TEST",
        "ENGINEERING",
        "DOCUMENT",
        "VENDOR_DOCUMENT",
        "CHECK_SHEET",
        "OTHER",
    ],
    "check_sheet_types": ["GENERAL", "MECHANICAL", "ELECTRICAL", "INSTRUMENT", "CIVIL"],
    "boundary_types": ["PHYSICAL", "INTERFACE", "BATTERY_LIMIT", "TIE_IN", "ISOLATION", "ENERGIZATION"],
    "punch_categories": {
        "BLOCKING": {"blocking": True, "allow_open_turnover": False},
        "NON_BLOCKING": {"blocking": False, "allow_open_turnover": True},
        "POST_TURNOVER": {"blocking": False, "allow_open_turnover": True},
    },
    "precommissioning_activity_types": [
        "CLEANING",
        "FLUSHING",
        "BLOWING",
        "PRESSURE_TESTING",
        "MEGGER_TESTING",
        "LOOP_CHECKING",
        "ALIGNMENT",
        "LUBRICATION",
        "CALIBRATION_VERIFICATION",
        "ENERGIZATION_PREPARATION",
        "ROTATION_CHECKS",
        "OTHER",
    ],
    "commissioning_procedure_types": ["GENERAL", "FUNCTIONAL", "PERFORMANCE", "RELIABILITY"],
    "test_types": ["FUNCTIONAL", "PERFORMANCE", "RELIABILITY_RUN"],
    "commissioning_event_types": [
        "TRIP",
        "FAILURE",
        "ALARM",
        "INTERLOCK_ISSUE",
        "CONTROL_ISSUE",
        "VENDOR_ISSUE",
        "TEMPORARY_CONDITION",
        "PERFORMANCE_DEVIATION",
        "UNEXPECTED_RESPONSE",
        "OTHER",
    ],
    "deficiency_types": ["FUNCTIONAL", "CONSTRUCTION", "DOCUMENTATION", "SAFETY", "OTHER"],
    "certificate_types": ["MC", "RFC", "RFSU", "TURNOVER"],
    "turnover_document_types": [
        "AS_BUILT",
        "OM_MANUAL",
        "VENDOR_DATA",
        "TRAINING",
        "SPARES",
        "WARRANTY",
        "HANDOVER_FORM",
        "PERMIT",
        "ISOLATION",
        "OPERATING_PROCEDURE",
    ],
    "required_turnover_document_types": ["AS_BUILT", "OM_MANUAL", "VENDOR_DATA", "TRAINING", "HANDOVER_FORM"],
    "readiness_policies": {
        "require_defined_boundary": True,
        "require_scope_mapping": True,
        "require_field_completion": True,
        "require_current_quality_acceptance": True,
        "block_open_ncr": True,
        "block_open_punch": True,
        "require_mandatory_requirements": True,
        "require_independent_check_acceptance": True,
        "require_mc_before_rfc": True,
        "require_precommissioning_pass_before_rfc": True,
        "require_rfc_before_commissioning": True,
        "require_mandatory_test_pass_before_rfsu": True,
        "require_dossier_before_turnover": True,
    },
    "separation_of_duties": dict.fromkeys(sorted(SOD_KEYS), True),
    "lookahead_days": 14,
}


class ProfileScope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: str
    workspace_id: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def target(self):
        if self.type not in {"tenant", "workspace"} or (self.type == "workspace") != (self.workspace_id is not None):
            raise ValueError("Explicit tenant or workspace profile scope required")
        return self


class PunchRule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    blocking: bool
    allow_open_turnover: bool

    @model_validator(mode="after")
    def no_blocking_handover(self):
        if self.blocking and self.allow_open_turnover:
            raise ValueError("Blocking punch cannot be handed over open")
        return self


class SystemsCompletionProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scope: ProfileScope
    inherit_to_descendants: bool
    effective_from: str | None
    effective_to: str | None
    system_types: list[str] = Field(min_length=1, max_length=100)
    completion_item_types: list[str] = Field(min_length=1, max_length=100)
    completion_types: list[str] = Field(min_length=1, max_length=100)
    completion_requirement_types: list[str] = Field(min_length=1, max_length=100)
    check_sheet_types: list[str] = Field(min_length=1, max_length=100)
    boundary_types: list[str] = Field(min_length=1, max_length=100)
    punch_categories: dict[str, PunchRule] = Field(min_length=1, max_length=100)
    precommissioning_activity_types: list[str] = Field(min_length=1, max_length=100)
    commissioning_procedure_types: list[str] = Field(min_length=1, max_length=100)
    test_types: list[str] = Field(min_length=1, max_length=100)
    commissioning_event_types: list[str] = Field(min_length=1, max_length=100)
    deficiency_types: list[str] = Field(min_length=1, max_length=100)
    certificate_types: list[str] = Field(min_length=1, max_length=100)
    turnover_document_types: list[str] = Field(min_length=1, max_length=100)
    required_turnover_document_types: list[str] = Field(min_length=1, max_length=100)
    readiness_policies: dict[str, bool]
    separation_of_duties: dict[str, bool]
    lookahead_days: int = Field(ge=1, le=365)

    @model_validator(mode="after")
    def safe_policy(self):
        for key, default in DEFAULT_PROFILE.items():
            value = getattr(self, key)
            if isinstance(default, list) and (
                len(set(value)) != len(value) or any(not item or len(item) > 80 for item in value)
            ):
                raise ValueError("Distinct bounded catalog values required")
        if self.readiness_policies != DEFAULT_PROFILE["readiness_policies"]:
            raise ValueError("Mandatory completion authority and prerequisite policy cannot be disabled")
        if not set(self.required_turnover_document_types).issubset(self.turnover_document_types):
            raise ValueError("Required turnover document types must belong to the governed catalog")
        if set(self.separation_of_duties) != SOD_KEYS or not all(self.separation_of_duties.values()):
            raise ValueError("Mandatory segregation of duties cannot be disabled")
        if not any(rule.blocking for rule in self.punch_categories.values()):
            raise ValueError("At least one blocking punch class required")
        if any(not code or len(code) > 80 for code in self.punch_categories):
            raise ValueError("Bounded punch codes required")
        if any(
            value and (not datetime.fromisoformat(value.replace("Z", "+00:00")).tzinfo)
            for value in (self.effective_from, self.effective_to)
        ):
            raise ValueError("Timezone-aware profile window required")
        return self


def default_profile():
    return deepcopy(DEFAULT_PROFILE)
