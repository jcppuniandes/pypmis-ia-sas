"""Pure O4A identity and validation contracts; not a PostgreSQL release test."""

from copy import deepcopy
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.modules.asset_information.core_service import (
    assert_acyclic,
    normalized_code,
    readiness_state,
    source_relationship_allowed,
    validated_attribute,
    weighted_criticality,
)
from app.modules.asset_information.models import (
    AssetAttributeValue,
    AssetCandidate,
    AssetClass,
    AssetClassAttributeDefinition,
    AssetEquipment,
    AssetSourceMapping,
    AssetVersion,
    FunctionalLocation,
    FunctionalLocationVersion,
)
from app.modules.asset_information.schemas import (
    ActivateAssetIn,
    AttributeDefinitionIn,
    CandidateIn,
    CriticalityIn,
    ReasonIn,
    TechnicalDataIn,
)

PIN = {"source_type": "MATERIAL_ITEM", "source_id": 1, "source_version": 1, "source_hash": "a" * 64}
DOC = {"document_id": 1, "attachment_id": 1, "source_hash": "b" * 64}
REASON = "Explicit independent owner decision"
RUBRIC = {
    "criteria": [
        {"code": "IMPACT", "weight": "2", "min": "0", "max": "5"},
        {"code": "SERVICE", "weight": "1", "min": "0", "max": "5"},
    ],
    "bands": [{"code": "ROUTINE", "min": "0", "max": "2"}, {"code": "PRIORITY", "min": "2", "max": "5"}],
}


def test_codes_follow_administrative_case_policy():
    assert normalized_code(" P-100 ") == "p-100"
    assert normalized_code(" P-100 ", {"case_sensitive": True}) == "P-100"
    with pytest.raises(ValueError, match="NONEMPTY"):
        normalized_code("  ")


def test_native_tag_identity_cannot_be_inferred_from_an_engineering_revision():
    assert source_relationship_allowed("ENGINEERING", "ENGINEERING_REVISION")
    assert not source_relationship_allowed("TAG", "ENGINEERING_REVISION")
    assert not source_relationship_allowed("TAG", "IFC_RELEASE")
    assert source_relationship_allowed("TAG", "FIELD_EQUIPMENT_REFERENCE")
    assert source_relationship_allowed("PROCUREMENT", "MATERIAL_ITEM")
    assert not source_relationship_allowed("ENGINEERING", "MATERIAL_ITEM")
    assert not source_relationship_allowed("INVENTED_RELATIONSHIP", "MATERIAL_ITEM")


@pytest.mark.parametrize(
    "identity,parent,parents", [(1, 1, {1: None}), (1, 3, {1: None, 2: 1, 3: 2}), (9, 2, {2: 3, 3: 2})]
)
def test_proposed_and_preexisting_location_or_asset_cycles_fail_closed(identity, parent, parents):
    with pytest.raises(ValueError, match="HIERARCHY_CYCLE"):
        assert_acyclic(identity, parent, parents)


def test_hierarchy_requires_resolved_parent_and_accepts_noncyclic_chains():
    assert_acyclic(8, 3, {3: 2, 2: 1, 1: None})
    assert_acyclic(None, None, {})
    with pytest.raises(ValueError, match="PARENT_NOT_FOUND"):
        assert_acyclic(8, 4, {1: None})


@pytest.mark.parametrize(
    "kind,value,expected",
    [
        ("TEXT", "owner datasheet", "owner datasheet"),
        ("BOOLEAN", True, True),
        ("INTEGER", "5", 5),
        ("DECIMAL", "1.750", "1.750"),
        ("DATE", "2026-11-24", "2026-11-24"),
    ],
)
def test_typed_attributes_preserve_owner_value_semantics(kind, value, expected):
    assert validated_attribute({"data_type": kind}, value) == {"value": expected}


@pytest.mark.parametrize(
    "kind,value",
    [
        ("BOOLEAN", 1),
        ("BOOLEAN", "true"),
        ("INTEGER", True),
        ("INTEGER", "1.5"),
        ("DECIMAL", "NaN"),
        ("DECIMAL", "Infinity"),
        ("DECIMAL", "0.000000001"),
        ("DECIMAL", "10000000000000000"),
        ("DATE", "20261124"),
        ("TEXT", ""),
    ],
)
def test_unsafe_or_lossy_attribute_coercion_is_rejected(kind, value):
    with pytest.raises(ValueError):
        validated_attribute({"data_type": kind}, value)


def test_numeric_units_and_limits_are_exact_not_automatically_converted():
    definition = {"data_type": "UNIT_NUMERIC", "unit_code": "kW", "lower_limit": "0", "upper_limit": "100"}
    assert validated_attribute(definition, "25", "kW") == {"value": "25"}
    for value, unit in [("25", None), ("25", "W"), ("101", "kW"), ("-1", "kW")]:
        with pytest.raises(ValueError):
            validated_attribute(definition, value, unit)
    with pytest.raises(ValueError, match="UNEXPECTED_UNIT"):
        validated_attribute({"data_type": "DECIMAL"}, "25", "kW")


def test_enum_and_native_reference_attributes_require_configured_exact_identities():
    assert validated_attribute({"data_type": "ENUM", "enum_values": ["A", "B"]}, "B") == {"value": "B"}
    with pytest.raises(ValueError, match="ENUM_NOT_CONFIGURED"):
        validated_attribute({"data_type": "ENUM", "enum_values": ["A"]}, "a")
    definition = {"data_type": "REFERENCE", "reference_types": ["MATERIAL_ITEM"]}
    assert validated_attribute(definition, PIN) == {"value": PIN}
    with pytest.raises(ValueError):
        validated_attribute(definition, {**PIN, "source_version": 0})
    with pytest.raises(ValueError, match="REFERENCE_TYPE_NOT_CONFIGURED"):
        validated_attribute(definition, {**PIN, "source_type": "ENGINEERING_REVISION"})
    assert validated_attribute({"data_type": "DOCUMENT_REFERENCE"}, DOC) == {"value": DOC}
    with pytest.raises(ValueError):
        validated_attribute({"data_type": "DOCUMENT_REFERENCE"}, {"document_id": 1})


def test_criticality_is_configured_weighted_average_and_not_a_hardcoded_taxonomy():
    original = deepcopy(RUBRIC)
    assert weighted_criticality(RUBRIC, {"IMPACT": 3, "SERVICE": 0}) == (Decimal("2.00000000"), "PRIORITY")
    assert weighted_criticality(RUBRIC, {"IMPACT": 0, "SERVICE": 0}) == (Decimal("0.00000000"), "ROUTINE")
    assert weighted_criticality(RUBRIC, {"IMPACT": 5, "SERVICE": 5}) == (Decimal("5.00000000"), "PRIORITY")
    assert RUBRIC == original


@pytest.mark.parametrize(
    "scores",
    [
        {"IMPACT": 1},
        {"IMPACT": 1, "SERVICE": 1, "INVENTED": 1},
        {"IMPACT": 6, "SERVICE": 0},
        {"IMPACT": -1, "SERVICE": 0},
        {"IMPACT": "NaN", "SERVICE": 0},
    ],
)
def test_criticality_rejects_missing_extra_out_of_range_or_nonfinite_scores(scores):
    with pytest.raises(ValueError):
        weighted_criticality(RUBRIC, scores)


def test_ambiguous_bands_or_unweighted_criticality_cannot_be_approved():
    overlapping = deepcopy(RUBRIC)
    overlapping["bands"][0]["max"] = "3"
    with pytest.raises(ValueError, match="UNAMBIGUOUS"):
        weighted_criticality(overlapping, {"IMPACT": 3, "SERVICE": 0})
    invalid = deepcopy(RUBRIC)
    invalid["criteria"][0]["weight"] = "0"
    with pytest.raises(ValueError, match="INVALID_RUBRIC"):
        weighted_criticality(invalid, {"IMPACT": 1, "SERVICE": 1})


@pytest.mark.parametrize(
    "states,expected",
    [
        ([], "NOT_READY"),
        (["READY"], "READY"),
        (["READY", "PARTIALLY_READY"], "PARTIALLY_READY"),
        (["READY", "NOT_READY"], "NOT_READY"),
        (["READY", "STALE"], "STALE"),
        (["STALE", "BROKEN_REFERENCE"], "BROKEN_REFERENCE"),
    ],
)
def test_readiness_never_hides_stale_or_broken_evidence(states, expected):
    assert readiness_state([{"state": state} for state in states]) == expected


def test_unknown_readiness_states_fail_closed():
    assert readiness_state([{"state": "READY"}, {"state": "INVENTED"}]) == "NOT_READY"


def test_attribute_definition_requires_distinct_enumerations_units_and_reference_types():
    base = {"reason": REASON, "attribute_code": "POWER", "title": "Rated power"}
    for values in [
        {"data_type": "UNIT_NUMERIC"},
        {"data_type": "REFERENCE"},
        {"data_type": "ENUM", "enum_values": ["A", "A"]},
        {"data_type": "TEXT", "lower_limit": 0},
        {"data_type": "DECIMAL", "lower_limit": 2, "upper_limit": 1},
    ]:
        with pytest.raises(ValidationError):
            AttributeDefinitionIn(**base, **values)


def test_technical_proposals_need_evidence_and_have_no_duplicate_values():
    base = {
        "reason": REASON,
        "candidate_id": 1,
        "data_code": "DATA-1",
        "attributes": [{"attribute_code": "POWER", "value": 10}],
    }
    with pytest.raises(ValidationError):
        TechnicalDataIn(**base)
    valid = TechnicalDataIn(**base, document_references=[DOC])
    assert valid.candidate_id == 1
    base["attributes"] *= 2
    with pytest.raises(ValidationError):
        TechnicalDataIn(**base, source_reference=PIN)


def test_criticality_command_requires_each_criterion_once():
    with pytest.raises(ValidationError):
        CriticalityIn(
            reason=REASON,
            candidate_id=1,
            assessment_code="C-1",
            scores=[{"criterion_code": "A", "score": 1}] * 2,
            document_references=[DOC],
        )


@pytest.mark.parametrize(
    "field",
    [
        "activate",
        "active",
        "cmms_asset_id",
        "maintenance_plan",
        "actual_cost",
        "progress_percentage",
        "native_tag_id",
        "scope_ref",
    ],
)
def test_commands_cannot_smuggle_automatic_activation_or_other_domain_authority(field):
    with pytest.raises(ValidationError):
        ReasonIn(reason=REASON, **{field: True})


def test_activation_cannot_omit_a_persisted_readiness_assessment():
    with pytest.raises(ValidationError):
        ActivateAssetIn(reason=REASON, effective_at="2026-11-24T12:00:00Z")


def test_candidate_requires_distinct_native_scope_system_and_turnover_pins():
    with pytest.raises(ValidationError):
        CandidateIn(
            reason=REASON,
            candidate_code="C-1",
            asset_code="A-1",
            title="Owner asset",
            asset_class_id=1,
            functional_location_id=1,
            source_references=[PIN],
        )


def test_location_and_equipment_are_distinct_stable_identities_with_separate_versions():
    assert FunctionalLocation.__tablename__ != AssetEquipment.__tablename__
    assert FunctionalLocationVersion.__table__.c.functional_location_id.foreign_keys
    assert AssetVersion.__table__.c.asset_id.foreign_keys
    assert AssetVersion.__table__.c.candidate_id.unique
    assert "class_snapshot" in AssetVersion.__table__.c
    assert "technical_snapshot" in AssetVersion.__table__.c
    assert "parent_location_id" not in AssetEquipment.__table__.c
    assert "parent_asset_id" not in FunctionalLocation.__table__.c


def test_classes_are_tenant_wide_but_candidates_and_owner_adoption_are_workspace_scoped():
    for model in (AssetClass, AssetClassAttributeDefinition):
        assert "tenant_id" in model.__table__.c
        assert "project_workspace_id" not in model.__table__.c
    for model in (AssetCandidate, AssetEquipment, AssetAttributeValue, AssetSourceMapping):
        assert "project_workspace_id" in model.__table__.c
    assert "source_version" in AssetSourceMapping.__table__.c
    assert "pinned_source_hash" in AssetSourceMapping.__table__.c
