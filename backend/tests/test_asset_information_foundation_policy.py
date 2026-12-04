"""Pure O4A foundation policy tests: no app fixture, engine connection or native writes."""

import ast
import inspect
import textwrap
from copy import deepcopy
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select

from app.modules.asset_information import foundation_models as models
from app.modules.asset_information import foundation_schemas as schemas
from app.modules.asset_information import foundation_service
from app.modules.asset_information.base_models import asset_hash
from app.modules.asset_information.foundation_service import (
    FoundationMixin,
    applicability_matches,
    exact_as_built,
    foundation_state,
)
from app.modules.asset_information.models import AssetCandidate

NOW = datetime(2026, 11, 23, 10, tzinfo=UTC)
DOC = {
    "document_id": 2,
    "attachment_id": 3,
    "sha256": "a" * 64,
    "document_version": 4,
    "attachment_version": 1,
    "binding_id": 7,
}


def base(**updates):
    return {
        "candidate_id": 5,
        "code": "F-1",
        "description": "Preparation evidence",
        "effective_from": NOW,
        "reason": "Pure policy verification",
        **updates,
    }


def engineering(**updates):
    return {
        "source_type": "ENGINEERING_REVISION",
        "source_id": 8,
        "source_version": 3,
        "source_hash": "b" * 64,
        "facts": {"purpose_of_issue": "AS_BUILT", "document_reference": dict(DOC)},
        **updates,
    }


@pytest.mark.parametrize("values", [{}, {"candidate_id": 1, "asset_id": 2}])
def test_exactly_one_candidate_or_asset(values):
    payload = base()
    payload.pop("candidate_id")
    with pytest.raises(ValidationError, match="EXACTLY_ONE"):
        schemas.DocumentRequirementIn(**payload, category="AS_BUILT", **values)


def test_preparation_inputs_forbid_work_order_stock_and_live_meter_fields():
    for field in ("work_order_id", "stock_quantity", "purchase_requisition_id", "reading_value"):
        with pytest.raises(ValidationError, match="Extra inputs"):
            schemas.MeterIn(**base(), meter_type="HOURS", uom="h", measurement_basis="Metadata only", **{field: 2})


def test_foundation_effectivity_and_applicability_are_explicit():
    with pytest.raises(ValidationError, match="EFFECTIVITY"):
        schemas.DocumentRequirementIn(**base(effective_to=NOW), category="AS_BUILT")
    with pytest.raises(ValidationError, match="SYSTEM_REQUIRED"):
        schemas.ApplicabilityIn(subsystem_id=2)
    assert applicability_matches({"scope_item_id": 9, "system_id": 4}, {"scope_id": 9, "system_id": 4})
    assert not applicability_matches({"scope_item_id": 8}, {"scope_id": 9})
    assert not applicability_matches({"system_id": 4}, {})


def test_as_built_requires_exact_approved_engineering_document_identity():
    assert exact_as_built(DOC, engineering())
    for field in DOC:
        wrong = dict(DOC, **{field: "wrong"})
        assert not exact_as_built(wrong, engineering())
    assert not exact_as_built(DOC, engineering(source_type="MATERIAL_ITEM"))
    assert not exact_as_built(DOC, engineering(facts={"purpose_of_issue": "IFC", "document_reference": DOC}))
    assert not exact_as_built(DOC, {})
    assert not exact_as_built({"document_id": 2, "attachment_id": 3}, engineering())


def test_warranty_native_event_and_explicit_date_cannot_be_confused():
    pin = {"source_type": "RFSU", "source_id": 1, "source_version": 1, "source_hash": "c" * 64}
    values = {
        "vendor_id": 3,
        "terms": "Manufacturer warranty terms",
        "duration_days": 365,
        "document_references": [{"document_id": 2, "attachment_id": 3}],
    }
    schemas.WarrantyIn(**base(), **values, start_basis="EXPLICIT_DATE", start_date=NOW.date())
    schemas.WarrantyIn(**base(), **values, start_basis="RFSU", start_reference=pin)
    with pytest.raises(ValidationError, match="NATIVE_START_EVENT"):
        schemas.WarrantyIn(**base(), **values, start_basis="RFSU", start_date=NOW.date())
    with pytest.raises(ValidationError, match="EXPLICIT_DATE"):
        schemas.WarrantyIn(**base(), **values, start_basis="EXPLICIT_DATE", start_date=NOW.date(), start_reference=pin)


def test_material_bom_requires_native_components_without_duplicate_catalog_or_stock():
    component = {"material_item_id": 5, "part_number": "PN-42", "quantity": 2, "uom": "EA"}
    schemas.BOMIn(**base(), components=[component])
    with pytest.raises(ValidationError, match="DUPLICATE_COMPONENT"):
        schemas.BOMIn(**base(), components=[component, component])
    with pytest.raises(ValidationError):
        schemas.BOMComponentIn(**dict(component, quantity=0))
    assert "stock_quantity" not in models.AssetBOM.__table__.columns
    assert "vendor_name" not in models.AssetWarranty.__table__.columns


def test_task_plan_pins_and_configurable_roles_are_explicit():
    pin = {"id": 7, "version": 3, "source_hash": "d" * 64}
    schemas.PlanIn(**base(), task_references=[pin])
    with pytest.raises(ValidationError, match="DUPLICATE_TASK"):
        schemas.PlanIn(**base(), task_references=[pin, pin])
    with pytest.raises(ValidationError):
        schemas.PlanIn(**base(), task_references=[{"id": 7}])
    with pytest.raises(ValidationError, match="SCOPE_IDENTITY"):
        schemas.StrategyIn(
            **base(), strategy_code="CONFIGURABLE", scope_reference={"target_kind": "CWP", "target_id": 3}
        )


@pytest.mark.parametrize(
    "states,expected",
    [
        ([], "NOT_READY"),
        (["READY"], "READY"),
        (["NOT_READY"], "NOT_READY"),
        (["READY", "NOT_READY"], "PARTIALLY_READY"),
        (["READY", "STALE"], "STALE"),
        (["STALE", "BROKEN_REFERENCE"], "BROKEN_REFERENCE"),
    ],
)
def test_documentation_five_state_rollup(states, expected):
    assert foundation_state([{"state": state} for state in states]) == expected


def readiness_owner(profile, data=None, errors=None):
    owner = FoundationMixin()
    owner._ready = lambda *_args: (None, SimpleNamespace(content_json=profile))
    owner._foundation_subject = lambda *_args: {"id": 5, "candidate_id": 5, "subject_kind": "CANDIDATE"}
    owner._foundation_collect = lambda *_args: (
        data or {key: [] for key in models.FOUNDATION_COLLECTIONS},
        errors or [],
    )
    owner._out = lambda row: vars(row)
    owner._foundation_pin = lambda row: {"id": row.id, "version": 1, "source_hash": "e" * 64}
    return owner


def test_documentation_get_is_pure_and_does_not_invent_missing_as_built():
    owner = readiness_owner({"required_document_categories": ["O_M_MANUAL", "AS_BUILT"]})
    before = dict(owner.__dict__)
    value = owner._documentation_readiness(1, "CANDIDATE", 5, NOW)
    assert value["state"] == "NOT_READY"
    assert {check["code"] for check in value["checks"]} == {"O_M_MANUAL", "AS_BUILT"}
    assert all(check["state"] == "NOT_READY" for check in value["checks"])
    assert owner.__dict__ == before
    assert value["snapshot"]["documents"] == []


def test_unrelated_document_cannot_cover_another_requirement():
    data = {key: [] for key in models.FOUNDATION_COLLECTIONS}
    data["document-requirements"] = [SimpleNamespace(id=2, category="AS_BUILT", mandatory=True)]
    data["documents"] = [SimpleNamespace(id=8, requirement_id=3)]
    owner = readiness_owner({"required_document_categories": ["AS_BUILT"]}, data)
    result = owner._documentation_readiness(1, "CANDIDATE", 5, NOW)
    assert next(check for check in result["checks"] if check["code"] == "AS_BUILT")["state"] == "NOT_READY"


def test_operations_mandatory_foundation_cannot_pass_without_evidence():
    required = ["WARRANTY", "SPARES", "MAINTENANCE", "OPERATING_PROCEDURES", "TRAINING", "STAFFING"]
    owner = readiness_owner(
        {"required_document_categories": ["AS_BUILT"], "foundation_required_stages": {"OPERATIONS": required}}
    )
    result = owner._foundation_readiness(
        1, {"id": 5, "candidate_id": 5, "subject_kind": "CANDIDATE"}, "OPERATIONS", NOW
    )
    for code in required:
        assert next(check for check in result["checks"] if check["code"] == code)["state"] == "NOT_READY"
    assert {"documents", "spares", "maintenance", "warranty"} <= set(result["snapshot"])


def test_required_flat_flags_cannot_be_waived_by_empty_stage_lists():
    owner = readiness_owner({"warranty_required": True, "required_staffing": True})
    result = owner._foundation_readiness(
        1, {"id": 5, "candidate_id": 5, "subject_kind": "CANDIDATE"}, "OPERATIONS", NOW
    )
    for code in ("WARRANTY", "STAFFING"):
        assert next(check for check in result["checks"] if check["code"] == code)["state"] == "NOT_READY"


def test_foundation_evidence_hash_is_stable_across_observation_times():
    owner = readiness_owner({"required_document_categories": ["AS_BUILT"]})
    before = owner._documentation_readiness(1, "CANDIDATE", 5, NOW)
    after = owner._documentation_readiness(1, "CANDIDATE", 5, NOW.replace(hour=11))
    assert before["observed_at"] != after["observed_at"]
    assert before["basis_hash"] == after["basis_hash"]
    assert "as_of" not in after["snapshot"]


def test_foundation_role_references_are_canonical_ids_not_parallel_names():
    for model, column in (
        (models.TaskTemplate, "skill_role_reference"),
        (models.StaffingGap, "role_reference"),
        (models.TrainingRequirement, "target_role_reference"),
    ):
        assert {fk.target_fullname for fk in model.__table__.c[column].foreign_keys} == {"security_roles.id"}
    with pytest.raises(ValidationError):
        schemas.StaffingIn(
            **base(), role_reference="new role name", required_capacity=1, available_capacity=0, capacity_uom="FTE"
        )


def test_readiness_functions_contain_no_write_path():
    for name in (
        "_documentation_readiness",
        "_foundation_readiness",
        "_operations_foundation_snapshot",
        "_foundation_collect",
    ):
        tree = ast.parse(textwrap.dedent(inspect.getsource(getattr(FoundationMixin, name))))
        calls = {
            node.func.attr
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        }
        assert not calls & {"flush", "commit", "delete", "_write", "_record", "foundation_create"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "add":
                assert ast.unparse(node.func.value) != "self.db"


def test_all_models_have_exact_subject_constraints_and_no_native_master_tables():
    names = {model.__tablename__ for model in models.MODELS}
    assert not names & {"procurement_vendors", "procurement_material_items", "enterprise_workspaces", "documents"}
    for model in models.MODELS:
        constraints = " ".join(str(getattr(item, "sqltext", "")) for item in model.__table__.constraints)
        assert "candidate_id IS NOT NULL AND asset_id IS NULL" in constraints
        assert "candidate_id IS NULL AND asset_id IS NOT NULL" in constraints
        assert "effective_to>effective_from" in constraints


def candidate_subject(**updates):
    return {
        "id": 5,
        "subject_kind": "CANDIDATE",
        "candidate_id": 5,
        "asset_id": None,
        "scope_id": 9,
        "scope_item_id": 9,
        "system_id": 3,
        "subsystem_id": 4,
        "class_id": 6,
        "version": 1,
        "source_hash": "c" * 64,
        **updates,
    }


def current_fact(**updates):
    row = models.AssetDocumentRequirement(
        id=1,
        candidate_id=5,
        asset_id=None,
        code="DOC-1",
        category="AS_BUILT",
        mandatory=True,
        subject_snapshot=candidate_subject(),
        applicability={},
        version=1,
        status="RECORDED",
        created_at=NOW,
        updated_at=NOW,
        effective_from=NOW,
        effective_to=None,
        **updates,
    )
    row.source_hash = asset_hash(row)
    return row


def validation_owner():
    owner = FoundationMixin()

    def reject(status, detail):
        raise HTTPException(status, detail)

    owner._error = reject
    owner._asset_pinned_profile = lambda _row: None
    owner._scoped = lambda model, _workspace: select(model)
    owner.db = SimpleNamespace(scalar=lambda _query: None)
    return owner


def adopted_subject(row, **updates):
    return candidate_subject(
        id=20,
        subject_kind="ASSET",
        candidate_id=None,
        asset_id=20,
        adopted_candidate_id=5,
        adopted_foundation_snapshot={"document_requirements": [FoundationMixin()._foundation_pin(row)]},
        **updates,
    )


@pytest.mark.parametrize("field", ["scope_id", "system_id", "subsystem_id", "class_id"])
def test_empty_optional_applicability_does_not_allow_semantic_subject_drift(field):
    row = current_fact()
    subject = candidate_subject(**{field: 99})
    assert applicability_matches(row.applicability, subject)
    with pytest.raises(HTTPException, match="ASSET_FOUNDATION_SUBJECT_CHANGED"):
        validation_owner()._current_foundation(1, row, subject, NOW)


def test_workflow_version_and_hash_advancement_does_not_stale_same_semantic_subject():
    row = current_fact()
    subject = candidate_subject(version=8, source_hash="f" * 64)
    assert validation_owner()._current_foundation(1, row, subject, NOW) is row


def test_exact_explicit_candidate_adoption_preserves_foundation_parent_reference():
    row = current_fact()
    owner = validation_owner()
    owner._get = lambda *_args, **_kwargs: row
    assert owner._foundation_parent(models.AssetDocumentRequirement, 1, row.id, adopted_subject(row), NOW) is row


@pytest.mark.parametrize("field,value", [("id", 2), ("version", 2), ("source_hash", "f" * 64)])
def test_adopted_parent_requires_exact_frozen_id_version_and_hash(field, value):
    row = current_fact()
    subject = adopted_subject(row)
    subject["adopted_foundation_snapshot"]["document_requirements"][0][field] = value
    owner = validation_owner()
    owner._get = lambda *_args, **_kwargs: row
    with pytest.raises(HTTPException, match="ASSET_ADOPTED_FOUNDATION_PIN_CHANGED"):
        owner._foundation_parent(models.AssetDocumentRequirement, 1, row.id, subject, NOW)


def test_same_candidate_id_without_frozen_adoption_does_not_inherit_foundation():
    row = current_fact()
    subject = adopted_subject(row)
    subject.pop("adopted_foundation_snapshot")
    with pytest.raises(HTTPException, match="ASSET_ADOPTED_FOUNDATION_PIN_CHANGED"):
        validation_owner()._current_foundation(1, row, subject, NOW)


def test_adopted_foundation_still_requires_matching_semantic_subject():
    row = current_fact()
    subject = adopted_subject(row, class_id=99)
    with pytest.raises(HTTPException, match="ASSET_FOUNDATION_SUBJECT_CHANGED"):
        validation_owner()._current_foundation(1, row, subject, NOW)


@pytest.mark.parametrize("field,value", [("candidate_id", 99), ("asset_id", 99)])
def test_semantic_similarity_cannot_cover_another_candidate_or_asset(field, value):
    row = current_fact()
    subject = candidate_subject(**{field: value})
    with pytest.raises(HTTPException, match="ASSET_FOUNDATION_WRONG_SUBJECT"):
        validation_owner()._current_foundation(1, row, subject, NOW)


def test_collection_selects_only_frozen_candidate_ids_plus_explicit_asset_facts(monkeypatch):
    row = current_fact()
    owner = validation_owner()
    subject = adopted_subject(row)
    queries = []

    def selected_rows(query):
        queries.append(str(query.compile(compile_kwargs={"literal_binds": True})))
        return [row]

    owner.db.scalars = selected_rows
    monkeypatch.setattr(foundation_service, "FOUNDATION_COLLECTIONS", {"document-requirements": type(row)})
    data, errors = owner._foundation_collect(1, subject, NOW)
    assert data["document-requirements"] == [row]
    assert not errors
    assert "asset_document_requirements.id IN (1)" in queries[0]
    assert "asset_document_requirements.asset_id = 20" in queries[0]


def test_missing_frozen_foundation_is_broken_reference_not_silently_omitted(monkeypatch):
    row = current_fact()
    owner = validation_owner()
    owner.db.scalars = lambda _query: []
    monkeypatch.setattr(foundation_service, "FOUNDATION_COLLECTIONS", {"document-requirements": type(row)})
    data, errors = owner._foundation_collect(1, adopted_subject(row), NOW)
    assert not data["document-requirements"]
    assert errors == [
        {
            "code": "FOUNDATION:document-requirements:1",
            "state": "BROKEN_REFERENCE",
            "detail": "ASSET_ADOPTED_FOUNDATION_REFERENCE_MISSING",
            "references": [owner._foundation_pin(row)],
        }
    ]


def test_changed_frozen_foundation_is_stale_and_excluded(monkeypatch):
    row = current_fact()
    subject = adopted_subject(row)
    subject["adopted_foundation_snapshot"]["document_requirements"][0]["version"] = 2
    owner = validation_owner()
    owner.db.scalars = lambda _query: [row]
    monkeypatch.setattr(foundation_service, "FOUNDATION_COLLECTIONS", {"document-requirements": type(row)})
    data, errors = owner._foundation_collect(1, subject, NOW)
    assert not data["document-requirements"]
    assert errors[0]["state"] == "STALE"
    assert errors[0]["detail"] == "ASSET_ADOPTED_FOUNDATION_PIN_CHANGED"


@pytest.mark.parametrize("action", ["create", "approve", "ready_for_cmms"])
def test_activated_candidate_cannot_prepare_or_mutate_frozen_foundation(action):
    owner = validation_owner()
    row = models.MaintenancePlanTemplate(id=2, candidate_id=5, asset_id=None, version=1, status="APPROVED")
    calls = []

    def get(model, _workspace, _identity, *, lock=False):
        calls.append((model, lock))
        return SimpleNamespace(status="ACTIVATED") if model is AssetCandidate else row

    owner._get = get
    owner._ready = lambda *_args: (None, SimpleNamespace(content_json={}))
    owner._write = lambda _operation, _workspace, _payload, _key, apply, *_args, **_kwargs: apply()
    owner._version = lambda *_args: None
    with pytest.raises(HTTPException, match="ACTIVATED_CANDIDATE_FOUNDATION_FROZEN_USE_ASSET_ID"):
        if action == "create":
            payload = schemas.DocumentRequirementIn(**base(), category="AS_BUILT")
            owner.foundation_create(1, "document-requirements", payload, 0, "request-key")
        else:
            payload = schemas.FoundationActionIn(action=action, reason="Independent owner review")
            owner.foundation_action(1, "maintenance-plan-templates", row.id, payload, 1, "request-key")
    assert (AssetCandidate, True) in calls
    assert row.status == "APPROVED"


def test_explicit_asset_target_does_not_write_new_facts_through_adopted_candidate():
    owner = validation_owner()
    subject = {"id": 20, "subject_kind": "ASSET", "asset_id": 20}
    owner._foundation_subject = lambda *_args: subject
    assert owner._foundation_mutable_target(1, asset_id=20) is subject


def test_frozen_snapshot_includes_optional_requirement_and_draft_plan_for_exact_adoption():
    data = {key: [] for key in models.FOUNDATION_COLLECTIONS}
    data["training-requirements"] = [SimpleNamespace(id=3, mandatory=False)]
    data["maintenance-plan-templates"] = [SimpleNamespace(id=4, status="DRAFT")]
    owner = readiness_owner({}, data)
    before = deepcopy(data)
    result = owner._foundation_readiness(1, candidate_subject(), "ASSET", NOW)
    assert result["snapshot"]["training_requirements"] == [{"id": 3, "mandatory": False}]
    assert result["snapshot"]["maintenance"]["plans"] == [{"id": 4, "status": "DRAFT"}]
    assert data == before
