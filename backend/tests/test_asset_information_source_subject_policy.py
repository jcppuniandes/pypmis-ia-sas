"""Native identity shapes only; no DB, seed, HTTP flow or mocked governance."""

from copy import deepcopy
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.modules.asset_information.native_subjects import scoped_source_subject, source_scope_id
from app.modules.asset_information.sources import AssetSourcesMixin
from app.modules.field_operations.execution_models import ProductionRecord
from app.modules.quality.execution_models import QualityAcceptance
from app.modules.quality.models import InspectionRecord
from app.modules.quality.models import TestRecord as QualityTestRecord


@pytest.mark.parametrize("identity", [1, 2147483647])
def test_contract_acceptance_adapter_fails_closed_without_inventing_native_authority(identity):
    """Auxiliary adapter branch only; the PG release helper probes the real HTTP API."""
    workspaces = []

    def reject(status, code):
        raise HTTPException(status, detail={"code": code})

    owner = SimpleNamespace(_read_project=workspaces.append, _error=reject)
    with pytest.raises(HTTPException) as rejected:
        AssetSourcesMixin._source_lookup(owner, 88, "CONTRACT_ACCEPTANCE", identity)
    assert rejected.value.status_code == 422
    assert rejected.value.detail == {"code": "ASSET_NATIVE_CONTRACT_ACCEPTANCE_AUTHORITY_UNAVAILABLE"}
    assert workspaces == [88]


def field_subject(kind="FIELD_PRODUCTION", scope_id=17):
    return {
        "source_type": kind,
        "source_id": 8,
        "source_version": 2,
        "source_hash": "a" * 64,
        "facts": {
            "scope_item_id": scope_id,
            "plan_item_id": 23,
            "iwp_id": 31,
            "production_type": "REWORKED" if kind == "FIELD_REWORK" else "INSTALLED",
        },
    }


def test_native_models_retain_quality_subject_pin_not_an_invented_top_level_scope_column():
    for model in (QualityAcceptance, InspectionRecord, QualityTestRecord):
        columns = set(model.__table__.columns.keys())
        assert "subject_reference" in columns
        assert "scope_item_id" not in columns
        assert "scope_id" not in columns
    assert "scope_item_id" in ProductionRecord.__table__.columns
    assert ProductionRecord.__table__.columns.scope_item_id.nullable is False


@pytest.mark.parametrize("kind", ["FIELD_PRODUCTION", "FIELD_REWORK", "FIELD_EVENT"])
def test_quality_facts_reach_only_their_native_subject_reference_facts(kind):
    reference = field_subject(kind)
    facts = {"subject_reference": reference, "subject_key": f"FIELD_OPERATIONS:{kind}:8", "quantity": "2", "uom": "EA"}
    assert scoped_source_subject(facts) == {"scope_item_id": 17, "plan_item_id": 23, "iwp_id": 31}
    assert source_scope_id(facts) == 17


def test_field_production_and_rework_use_same_canonical_scope_column_without_changing_identity():
    installed, rework = field_subject(), field_subject("FIELD_REWORK")
    rework["source_id"] = 9
    rework["facts"].update(original_production_id=8, original_production_root_id=6)
    assert scoped_source_subject(installed["facts"]) == scoped_source_subject(rework["facts"])
    assert rework["source_id"] != installed["source_id"]
    assert rework["facts"]["production_type"] == "REWORKED"


def test_same_project_and_similar_code_cannot_cover_another_scope():
    facts = {"subject_reference": field_subject(scope_id=99), "project_workspace_id": 5, "asset_code": "MATCHING_CODE"}
    assert source_scope_id(facts) == 99
    assert source_scope_id(facts) != 17


@pytest.mark.parametrize(
    "unrelated",
    [
        {"scope_id": 17},
        {"subject_key": "SCOPE:17"},
        {"engineering_reference": {"facts": {"scope_item_id": 17}}},
        {"source_references": [{"source_type": "SCOPE", "source_id": 17}]},
        {"readiness_snapshot": {"subject_reference": field_subject()}},
        {"location_reference": {"target_kind": "SCOPE", "target_id": 17}},
        {"scope_reference": {"target_kind": "SCOPE", "target_id": 17}},
        {"plan_item_id": 23, "iwp_id": 31},
    ],
)
def test_context_document_or_readiness_evidence_is_never_promoted_to_subject_scope(unrelated):
    assert scoped_source_subject(unrelated) is None


@pytest.mark.parametrize(
    "kind",
    [
        "MATERIAL_ACCEPTANCE",
        "MATERIAL_ALLOCATION",
        "MATERIAL_RECEIPT_LINE",
        "ENGINEERING_REVISION",
        "IFC_RELEASE",
        "FIELD_EQUIPMENT_REFERENCE",
        "FIELD_WORKFRONT",
        "QUALITY_ACCEPTANCE",
        "UNKNOWN",
    ],
)
def test_unsupported_nested_subject_authorities_need_their_own_native_relationship_adapter(kind):
    facts = {"subject_reference": field_subject(kind)}
    assert source_scope_id(facts) is None


def test_subject_scope_wins_over_unrelated_engineering_location_and_original_rework_context():
    reference = field_subject("FIELD_REWORK", scope_id=99)
    reference["facts"].update(location_reference={"target_kind": "SCOPE", "target_id": 17}, original_production_id=17)
    facts = {"subject_reference": reference, "engineering_reference": {"facts": {"scope_item_id": 17}}}
    assert source_scope_id(facts) == 99


@pytest.mark.parametrize("value", [0, -1, True, False, "17", 17.0, [], {}])
def test_identity_extraction_does_not_coerce_untrusted_or_ambiguous_ids(value):
    with pytest.raises(ValueError, match="INVALID_SCOPE_ITEM_ID"):
        source_scope_id({"scope_item_id": value})


def test_contradictory_quality_and_native_scope_is_rejected_not_silently_shadowed():
    with pytest.raises(ValueError, match="CONTRADICTORY_SCOPE"):
        source_scope_id({"scope_item_id": 99, "subject_reference": field_subject(scope_id=17)})


@pytest.mark.parametrize(
    "facts",
    [
        {"subject_reference": None},
        {"subject_reference": []},
        {"subject_reference": {"source_type": "FIELD_PRODUCTION", "source_id": 8}},
        {"subject_reference": {"source_type": "FIELD_REWORK", "source_id": 0, "facts": {"scope_item_id": 17}}},
    ],
)
def test_malformed_subject_edges_fail_closed(facts):
    with pytest.raises(ValueError, match="ASSET_NATIVE_SUBJECT_"):
        source_scope_id(facts)


def test_projection_is_read_only_and_does_not_assert_current_or_passed_quality():
    facts = {"subject_reference": field_subject(), "status": "CLOSED", "result": "FAIL", "source_state": "STALE"}
    original = deepcopy(facts)
    assert source_scope_id(facts) == 17
    assert facts == original
    # Eligibility remains entirely in the native adapters; extracting identity
    # is deliberately not an acceptance, freshness or readiness decision.
