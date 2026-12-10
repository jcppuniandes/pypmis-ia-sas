"""Published asset policies, with explicit non-waivable authority boundaries."""

from copy import deepcopy
from decimal import Decimal
from typing import Literal

from pydantic import Field, model_validator

from app.modules.asset_information.contracts import Code, Input

PROFILE_KIND = "asset_information_profile"
SOD_KEYS = {
    "author_cannot_publish",
    "definition_author_cannot_approve",
    "candidate_preparer_cannot_activate",
    "criticality_preparer_cannot_approve",
    "mapping_configurator_cannot_publish",
    "handover_preparer_cannot_approve",
    "operations_preparer_cannot_accept",
    "maintenance_author_cannot_approve",
    "technical_preparer_cannot_adopt",
    "conflict_preparer_cannot_resolve",
}

DEFAULT_PROFILE = {
    "scope": {"type": "tenant", "workspace_id": None},
    "inherit_to_descendants": True,
    "effective_from": None,
    "effective_to": None,
    "code_policy": {"case_sensitive": False, "uniqueness_scope": "WORKSPACE", "serial_uniqueness": "WORKSPACE"},
    "functional_location_types": ["AREA", "SERVICE", "EQUIPMENT_POSITION", "OTHER"],
    "asset_types": ["ROTATING", "STATIC", "ELECTRICAL", "INSTRUMENT", "PACKAGED", "INFRASTRUCTURE", "OTHER"],
    "asset_statuses": ["ACTIVE", "INACTIVE", "RETIRED"],
    "candidate_required_fields": ["asset_code", "title", "functional_location_id", "asset_class_id"],
    "required_attribute_codes": [],
    "required_source_mappings": ["ENGINEERING", "PROCUREMENT"],
    "manufacturer_required": True,
    "model_required": True,
    "serial_required": True,
    "criticality_required": True,
    "criticality": {
        "criteria": [
            {"code": "SAFETY", "weight": "1", "min": "0", "max": "5"},
            {"code": "ENVIRONMENT", "weight": "1", "min": "0", "max": "5"},
            {"code": "SERVICE", "weight": "1", "min": "0", "max": "5"},
        ],
        "bands": [{"code": "LOW", "min": "0", "max": "2"}, {"code": "HIGH", "min": "2", "max": "5"}],
    },
    "document_categories": [
        "AS_BUILT",
        "O_M_MANUAL",
        "DATASHEET",
        "VENDOR_CERTIFICATE",
        "DRAWING",
        "WARRANTY",
        "PROCEDURE",
        "TRAINING",
        "OTHER",
    ],
    "required_document_categories": ["O_M_MANUAL", "AS_BUILT"],
    "warranty_start_bases": ["TURNOVER", "RFSU", "STARTUP", "EXPLICIT_DATE"],
    "spare_types": ["COMMISSIONING", "OPERATING", "CAPITAL"],
    "maintenance_strategies": [
        "PREVENTIVE",
        "PREDICTIVE_REFERENCE",
        "CONDITION_BASED_REFERENCE",
        "RUN_TO_FAILURE",
        "STATUTORY",
    ],
    "maintenance_frequency_bases": ["CALENDAR", "RUNNING_HOURS", "CYCLES", "CONDITION_REFERENCE", "ON_DEMAND"],
    "time_units": ["h", "d", "week", "month", "year", "cycle"],
    "skill_role_references": [],
    "training_statuses": ["REQUIRED", "COMPLETED", "VERIFIED", "EXPIRED", "NOT_APPLICABLE"],
    "training_complete_statuses": ["COMPLETED", "VERIFIED"],
    "capacity_units": ["FTE", "HOURS"],
    "required_operations_foundation": ["SPARES", "MAINTENANCE", "OPERATING_PROCEDURES", "TRAINING"],
    "warranty_start_source_types": {
        "TURNOVER": "TURNOVER_ACCEPTANCE",
        "RFSU": "RFSU",
        "STARTUP": "STARTUP_RECORD",
        "CONTRACT_ACCEPTANCE": "CONTRACT_ACCEPTANCE",
    },
    "foundation_required_stages": {"ASSET": [], "OPERATIONS": [], "CMMS": [], "DOCUMENTATION": []},
    "required_operating_procedures": True,
    "required_training": True,
    "required_staffing": False,
    "warranty_required": False,
    "spares_required": True,
    "require_cmms_readiness_for_operations": False,
    "acceptance_conditions_allowed": True,
    "require_operations_acceptance_for_cmms": False,
    "cmms_adoption_independent_from_preparer": True,
    "cmms_adoption_independent_from_approver": False,
    "require_external_adoption_evidence": True,
    "operations_assessment_max_age_hours": 168,
    "separation_of_duties": dict.fromkeys(sorted(SOD_KEYS), True),
}


class ProfileScope(Input):
    type: Literal["tenant", "workspace"] = "tenant"
    workspace_id: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def consistent_scope(self):
        if (self.type == "workspace") != (self.workspace_id is not None):
            raise ValueError("Workspace scope requires its canonical identity only")
        return self


class CodePolicy(Input):
    case_sensitive: bool = False
    uniqueness_scope: Literal["TENANT", "WORKSPACE"] = "WORKSPACE"
    serial_uniqueness: Literal["ALLOW", "TENANT", "WORKSPACE"] = "WORKSPACE"


class CriticalityCriterion(Input):
    code: Code
    weight: Decimal = Field(gt=0, allow_inf_nan=False)
    min: Decimal = Field(allow_inf_nan=False)
    max: Decimal = Field(allow_inf_nan=False)

    @model_validator(mode="after")
    def ordered(self):
        if self.max <= self.min:
            raise ValueError("Criterion upper bound must exceed its lower bound")
        return self


class CriticalityBand(Input):
    code: Code
    min: Decimal = Field(allow_inf_nan=False)
    max: Decimal = Field(allow_inf_nan=False)

    @model_validator(mode="after")
    def ordered(self):
        if self.max <= self.min:
            raise ValueError("Band upper bound must exceed its lower bound")
        return self


class CriticalityPolicy(Input):
    criteria: list[CriticalityCriterion] = Field(min_length=1, max_length=40)
    bands: list[CriticalityBand] = Field(min_length=1, max_length=40)

    @model_validator(mode="after")
    def deterministic_method(self):
        if len({row.code for row in self.criteria}) != len(self.criteria) or len(
            {row.code for row in self.bands}
        ) != len(self.bands):
            raise ValueError("Criticality codes must be unique")
        ordered = sorted(self.bands, key=lambda value: value.min)
        if any(right.min < left.max for left, right in zip(ordered, ordered[1:], strict=False)):
            raise ValueError("Criticality bands cannot overlap; touching boundaries use the upper band")
        return self


class AssetProfile(Input):
    scope: ProfileScope = Field(default_factory=ProfileScope)
    inherit_to_descendants: bool = True
    effective_from: str | None = None
    effective_to: str | None = None
    code_policy: CodePolicy = Field(default_factory=CodePolicy)
    functional_location_types: list[Code] = Field(
        default_factory=lambda: deepcopy(DEFAULT_PROFILE["functional_location_types"]), min_length=1
    )
    asset_types: list[Code] = Field(default_factory=lambda: deepcopy(DEFAULT_PROFILE["asset_types"]), min_length=1)
    asset_statuses: list[Code] = Field(
        default_factory=lambda: deepcopy(DEFAULT_PROFILE["asset_statuses"]), min_length=1
    )
    candidate_required_fields: list[Code] = Field(
        default_factory=lambda: deepcopy(DEFAULT_PROFILE["candidate_required_fields"])
    )
    required_attribute_codes: list[Code] = Field(default_factory=list)
    required_source_mappings: list[Code] = Field(
        default_factory=lambda: deepcopy(DEFAULT_PROFILE["required_source_mappings"])
    )
    manufacturer_required: bool = True
    model_required: bool = True
    serial_required: bool = True
    criticality_required: bool = True
    criticality: CriticalityPolicy = Field(
        default_factory=lambda: CriticalityPolicy.model_validate(DEFAULT_PROFILE["criticality"])
    )
    document_categories: list[Code] = Field(
        default_factory=lambda: deepcopy(DEFAULT_PROFILE["document_categories"]), min_length=1
    )
    required_document_categories: list[Code] = Field(
        default_factory=lambda: deepcopy(DEFAULT_PROFILE["required_document_categories"])
    )
    warranty_start_bases: list[Code] = Field(
        default_factory=lambda: deepcopy(DEFAULT_PROFILE["warranty_start_bases"]), min_length=1
    )
    spare_types: list[Code] = Field(default_factory=lambda: deepcopy(DEFAULT_PROFILE["spare_types"]), min_length=1)
    maintenance_strategies: list[Code] = Field(
        default_factory=lambda: deepcopy(DEFAULT_PROFILE["maintenance_strategies"]), min_length=1
    )
    maintenance_frequency_bases: list[Code] = Field(
        default_factory=lambda: deepcopy(DEFAULT_PROFILE["maintenance_frequency_bases"]), min_length=1
    )
    time_units: list[Code] = Field(default_factory=lambda: deepcopy(DEFAULT_PROFILE["time_units"]), min_length=1)
    skill_role_references: list[int] = Field(default_factory=list)
    training_statuses: list[Code] = Field(
        default_factory=lambda: deepcopy(DEFAULT_PROFILE["training_statuses"]), min_length=1
    )
    foundation_required_stages: dict[Literal["ASSET", "OPERATIONS", "CMMS", "DOCUMENTATION"], list[Code]] = Field(
        default_factory=lambda: deepcopy(DEFAULT_PROFILE["foundation_required_stages"])
    )
    capacity_units: list[Code] = Field(
        default_factory=lambda: deepcopy(DEFAULT_PROFILE["capacity_units"]), min_length=1
    )
    training_complete_statuses: list[Code] = Field(
        default_factory=lambda: deepcopy(DEFAULT_PROFILE["training_complete_statuses"]), min_length=1
    )
    required_operations_foundation: list[Code] = Field(
        default_factory=lambda: deepcopy(DEFAULT_PROFILE["required_operations_foundation"])
    )
    warranty_start_source_types: dict[Code, Code] = Field(
        default_factory=lambda: deepcopy(DEFAULT_PROFILE["warranty_start_source_types"])
    )
    required_operating_procedures: bool = True
    required_training: bool = True
    required_staffing: bool = False
    warranty_required: bool = False
    spares_required: bool = True
    require_cmms_readiness_for_operations: bool = False
    acceptance_conditions_allowed: bool = True
    require_operations_acceptance_for_cmms: bool = False
    cmms_adoption_independent_from_preparer: bool = True
    cmms_adoption_independent_from_approver: bool = False
    require_external_adoption_evidence: bool = True
    operations_assessment_max_age_hours: int = Field(default=168, ge=1, le=8760)
    separation_of_duties: dict[str, bool] = Field(
        default_factory=lambda: deepcopy(DEFAULT_PROFILE["separation_of_duties"])
    )

    @model_validator(mode="after")
    def authority_boundaries(self):
        if (
            any(value is not True for value in self.separation_of_duties.values())
            or not SOD_KEYS <= self.separation_of_duties.keys()
        ):
            raise ValueError("Critical segregation duties cannot be disabled")
        if not self.cmms_adoption_independent_from_preparer or not self.require_external_adoption_evidence:
            raise ValueError("External adoption evidence and independent adoption are mandatory")
        if self.require_cmms_readiness_for_operations and self.require_operations_acceptance_for_cmms:
            raise ValueError("Operations and CMMS readiness cannot depend on each other cyclically")
        for name in (
            "functional_location_types",
            "asset_types",
            "asset_statuses",
            "required_attribute_codes",
            "document_categories",
            "required_document_categories",
            "warranty_start_bases",
            "spare_types",
            "maintenance_strategies",
            "maintenance_frequency_bases",
            "time_units",
            "training_statuses",
            "capacity_units",
            "training_complete_statuses",
            "required_operations_foundation",
        ):
            values = getattr(self, name)
            if len(values) != len(set(values)):
                raise ValueError(f"Duplicate policy entries: {name}")
        if not set(self.required_document_categories) <= set(self.document_categories):
            raise ValueError("Required document categories must exist in the governed catalog")
        if not set(self.training_complete_statuses) <= set(self.training_statuses):
            raise ValueError("Completed training statuses must exist in the governed catalog")
        if any(identity <= 0 for identity in self.skill_role_references):
            raise ValueError("Skills reference existing positive enterprise role identities")
        return self
