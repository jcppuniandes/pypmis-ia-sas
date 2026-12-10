"""Focused O3C authority and temporal regressions; not a replacement for PostgreSQL UAT."""

from copy import deepcopy
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.core.time import utc_now
from app.modules.basic_data.service import _hash
from app.modules.systems_completion import service as core
from app.modules.systems_completion.models import CompletionCheckSheet, CompletionSystem
from app.modules.systems_completion.policy import DEFAULT_PROFILE
from app.modules.systems_completion.readiness import CompletionReadinessMixin, mapped_quantities_cover
from app.modules.systems_completion.service import CompletionService, completion_module_enabled, definition_duty
from app.modules.systems_completion.sources import CompletionSourceMixin


def failure(code, callback):
    with pytest.raises(HTTPException) as error:
        callback()
    assert error.value.detail["code"] == code


def owner(**values):
    result = SimpleNamespace(_error=CompletionService._error, **values)
    if not hasattr(result, "_observed_record"):
        result._observed_record = lambda row, at: CompletionSourceMixin._observed_record(result, row, at)
    return result


@pytest.mark.parametrize(
    "kind,evidence",
    [
        ("CONSTRUCTION", "DOCUMENT"),
        ("QUALITY_ACCEPTANCE", "CHECK_SHEET"),
        ("CHECK_SHEET", "DOCUMENT"),
        ("INSPECTION", "ATTESTATION"),
        ("TEST", "CHECK_SHEET"),
    ],
)
def test_a_document_or_another_authority_cannot_satisfy_a_mandatory_typed_control(kind, evidence):
    failure(
        "COMPLETION_REQUIREMENT_EVIDENCE_KIND_MISMATCH",
        lambda: CompletionService._requirement_evidence_pair(owner(), kind, evidence),
    )


@pytest.mark.parametrize(
    "kind,evidence",
    [
        ("CONSTRUCTION", "SOURCE"),
        ("QUALITY_ACCEPTANCE", "SOURCE"),
        ("CHECK_SHEET", "CHECK_SHEET"),
        ("INSPECTION", "SOURCE"),
        ("TEST", "SOURCE"),
    ],
)
def test_each_mandatory_control_accepts_its_correct_evidence_family(kind, evidence):
    CompletionService._requirement_evidence_pair(owner(), kind, evidence)


@pytest.mark.parametrize("quantity,uom,expected", [(None, None, "4"), ("1", "EA", "1"), ("4", "EA", "4")])
def test_mapping_null_means_actual_whole_scope_and_explicit_slice_is_preserved(quantity, uom, expected):
    native = SimpleNamespace(approved_quantity=Decimal("4"), current_quantity=Decimal("4"), unit="EA")
    service = owner(_get=lambda *_args: native, _reference_effective=lambda *_args: None)
    value = CompletionService._scope_mapping_extent(service, 8, {"target_id": 11}, quantity, uom)
    assert value == {"scope_id": 11, "quantity": Decimal(expected), "uom": "EA"}


@pytest.mark.parametrize(
    "quantity,uom,code",
    [
        ("5", "EA", "COMPLETION_MAPPING_QUANTITY_EXCEEDS_CANONICAL_SCOPE"),
        ("NaN", "EA", "COMPLETION_MAPPING_QUANTITY_EXCEEDS_CANONICAL_SCOPE"),
        ("1", "m3", "COMPLETION_MAPPING_CANONICAL_UOM_REQUIRED"),
    ],
)
def test_mapping_cannot_exceed_scope_or_change_its_unit(quantity, uom, code):
    native = SimpleNamespace(approved_quantity=Decimal("4"), current_quantity=Decimal("4"), unit="EA")
    service = owner(_get=lambda *_args: native, _reference_effective=lambda *_args: None)
    failure(code, lambda: CompletionService._scope_mapping_extent(service, 8, {"target_id": 11}, quantity, uom))


def test_distinct_production_sum_cannot_exceed_the_mapped_scope_slice_or_borrow_another_scope():
    extents = {11: {"quantity": Decimal("1"), "uom": "EA"}, 12: {"quantity": Decimal("99"), "uom": "EA"}}
    assert mapped_quantities_cover(extents, {(11, "EA"): Decimal("1")})
    assert not mapped_quantities_cover(extents, {(11, "EA"): Decimal("2")})
    assert not mapped_quantities_cover(extents, {(11, "kg"): Decimal("1")})


def test_duplicate_mapping_aliases_are_not_independent_physical_portions():
    rows = [
        SimpleNamespace(target_reference={"target_kind": "SCOPE", "target_id": 11}, quantity=Decimal("1"), uom="EA")
        for _ in range(2)
    ]
    service = owner(
        _current=lambda *_args: None,
        _scope_mapping_extent=lambda _ws, _pin, qty, unit, _at: {"scope_id": 11, "quantity": qty, "uom": unit},
    )
    extents = CompletionReadinessMixin._mapping_extents(service, 8, rows, utc_now())
    assert extents[11]["quantity"] == Decimal("1")


@pytest.mark.parametrize(
    "kind,identity,actual,expected",
    [
        ("IWP", 41, 41, True),
        ("IWP", 41, 42, False),
        ("CWP", 41, 42, False),
        ("CWA", 5, 42, True),
        ("CWA", 6, 42, False),
    ],
)
def test_canonical_awp_mapping_does_not_borrow_an_unmapped_iwp_or_infer_a_cwp_parent(kind, identity, actual, expected):
    service = owner(_get=lambda *_args: SimpleNamespace(package_type="IWP", cwa_id=5))
    mapping = SimpleNamespace(mapping_type="AWP", target_reference={"target_kind": kind, "target_id": identity})
    assert CompletionReadinessMixin._mapped_iwp(service, 8, [mapping], actual) is expected


class CheckHarness(CompletionService):
    def __init__(self, monkeypatch):
        super().__init__(None, 2, 5)
        monkeypatch.setattr(core, "completion_hash", lambda _row: "digest")
        self.template = SimpleNamespace(id=4, version=3, source_hash="template", body={"id": 4, "version": 3})
        self.seen_sources = []

    def _get(self, model, _workspace, _identity):
        assert model is CompletionCheckSheet
        return self.template

    @staticmethod
    def _out(row, exclude=()):
        return row.body

    @staticmethod
    def _pinned_profile(_row):
        return DEFAULT_PROFILE

    @staticmethod
    def _target(*_args):
        return None

    @staticmethod
    def _package(*_args):
        return None

    @staticmethod
    def _current_definition(*_args):
        return None

    def _document(self, _workspace, pin, as_of=None):
        if pin.get("document_id") == 99:
            self._error(403, "CDE_ACCESS_REVOKED")
        return pin

    def _source(self, _workspace, pin, _at):
        self.seen_sources.append(pin)
        if pin.get("source_id") == 99:
            self._error(409, "COMPLETION_SOURCE_PIN_CHANGED")
        return pin


def execution():
    at = utc_now() - timedelta(minutes=10)
    return SimpleNamespace(
        id=10,
        created_at=at,
        executed_at=at,
        source_hash="digest",
        status="ACCEPTED",
        result="PASS",
        verified_at=at,
        accepted_at=at,
        system_id=1,
        subsystem_id=2,
        package_id=3,
        template_id=4,
        template_version=3,
        template_hash="template",
        template_snapshot={"id": 4, "version": 3},
        document_references=[{"document_id": 1}],
        responses=[{"code": "VERIFY", "value": "PASS", "evidence_references": [{"document_id": 2}]}],
        source_references=[{"source_id": 1}],
        requirement_ids=[],
    )


def test_check_acceptance_revalidates_nested_cde_evidence_not_only_the_cover_document(monkeypatch):
    service, row = CheckHarness(monkeypatch), execution()
    row.responses[0]["evidence_references"] = [{"document_id": 99}]
    failure("CDE_ACCESS_REVOKED", lambda: service._check_execution_evidence(8, row))


def test_check_acceptance_revalidates_actual_upstream_sources(monkeypatch):
    service, row = CheckHarness(monkeypatch), execution()
    row.source_references = [{"source_id": 99}]
    failure("COMPLETION_SOURCE_PIN_CHANGED", lambda: service._check_execution_evidence(8, row))


def test_check_acceptance_rejects_changed_frozen_template_or_future_independent_acceptance(monkeypatch):
    service, row = CheckHarness(monkeypatch), execution()
    row.template_version = 2
    failure("COMPLETION_CHECK_TEMPLATE_STALE", lambda: service._check_execution_evidence(8, row))
    row.template_version, row.accepted_at = 3, utc_now() + timedelta(hours=1)
    failure(
        "COMPLETION_INDEPENDENT_CURRENT_CHECK_ACCEPTANCE_REQUIRED", lambda: service._check_execution_evidence(8, row)
    )


class Where:
    def where(self, *_args):
        return self


def punch(at, **updates):
    return SimpleNamespace(
        **(
            {
                "id": 5,
                "version": 2,
                "source_hash": "punch",
                "created_at": at - timedelta(days=1),
                "closed_at": at + timedelta(hours=1),
                "status": "CLOSED",
                "category": "BLOCKING",
            }
            | updates
        )
    )


def test_a_blocking_punch_closed_later_still_blocks_a_backdated_certificate():
    at = utc_now()
    row = punch(at)
    service = owner(
        db=SimpleNamespace(scalars=lambda _query: [row]),
        _target_rows=lambda *_args: Where(),
        _pinned_profile=lambda _row: DEFAULT_PROFILE,
    )
    assert CompletionReadinessMixin._punch_checks(service, 8, {}, at)[0]["state"] == "NOT_READY"
    row.closed_at = at - timedelta(hours=1)
    assert CompletionReadinessMixin._punch_checks(service, 8, {}, at) == []


def test_nonblocking_but_not_handover_eligible_category_blocks_turnover():
    at, policy = utc_now(), deepcopy(DEFAULT_PROFILE)
    policy["punch_categories"]["B"] = {"blocking": False, "allow_open_turnover": False}
    row = punch(at, status="OPEN", category="B", closed_at=None)
    service = owner(
        db=SimpleNamespace(scalars=lambda _query: [row]),
        _target_rows=lambda *_args: Where(),
        _pinned_profile=lambda _row: policy,
    )
    assert CompletionReadinessMixin._punch_checks(service, 8, {}, at)[0]["state"] == "READY"
    assert CompletionReadinessMixin._punch_checks(service, 8, {}, at, stage="TURNOVER")[0]["state"] == "NOT_READY"


def punch_owner(source):
    return owner(
        _source=lambda *_args: source,
        _effective_mappings=lambda *_args: [],
        _mapping_extents=lambda *_args: {11: {"quantity": Decimal(1), "uom": "EA"}},
        _mapped_iwp=lambda *_args: True,
    )


def punch_target():
    return SimpleNamespace(system_id=1, subsystem_id=2, package_id=3, quality_reference=None)


def test_a_current_closed_quality_fail_cannot_close_a_completion_punch():
    source = {"source_type": "QUALITY_INSPECTION", "facts": {"status": "CLOSED", "result": "FAIL"}}
    failure(
        "COMPLETION_PUNCH_PASS_VERIFICATION_REQUIRED",
        lambda: CompletionService._punch_verification(punch_owner(source), 8, punch_target(), {}),
    )


def test_a_pass_on_an_unmapped_scope_or_another_system_cannot_close_a_completion_punch():
    source = {
        "source_type": "QUALITY_INSPECTION",
        "facts": {"status": "CLOSED", "result": "PASS", "subject_reference": {"facts": {"scope_item_id": 999}}},
    }
    failure(
        "COMPLETION_PUNCH_VERIFICATION_TARGET_MISMATCH",
        lambda: CompletionService._punch_verification(punch_owner(source), 8, punch_target(), {}),
    )
    source = {
        "source_type": "FUNCTIONAL_TEST_EXECUTION",
        "facts": {"status": "PASSED", "system_id": 999, "subsystem_id": 2},
    }
    failure(
        "COMPLETION_PUNCH_VERIFICATION_TARGET_MISMATCH",
        lambda: CompletionService._punch_verification(punch_owner(source), 8, punch_target(), {}),
    )


def test_as_built_requires_the_actual_engineering_document_not_an_arbitrary_pdf():
    native = {"document_id": 1, "attachment_id": 2, "sha256": "native"}
    source = {
        "source_type": "ENGINEERING_REVISION",
        "facts": {"purpose_of_issue": "AS_BUILT", "document_reference": native},
    }
    service = owner(_source=lambda *_args: source, _document=lambda _ws, pin, **_kwargs: pin)
    failure(
        "COMPLETION_AS_BUILT_DOCUMENT_IDENTITY_MISMATCH",
        lambda: CompletionReadinessMixin._as_built_document(
            service,
            8,
            {"source_reference": {}, "document_reference": {"document_id": 3, "attachment_id": 4, "sha256": "other"}},
            utc_now(),
        ),
    )
    assert (
        CompletionReadinessMixin._as_built_document(
            service, 8, {"source_reference": {}, "document_reference": native}, utc_now()
        )
        == native
    )


@pytest.mark.parametrize("resource", ["packages", "check-sheets"])
def test_completion_preparation_does_not_require_system_definition_permission(resource):
    assert definition_duty(resource) == "completion.prepare"


def test_independent_commissioning_disable_does_not_disable_enabled_completion():
    assert completion_module_enabled({"systems-completion"}, {"commissioning": False})
    assert completion_module_enabled({"commissioning"}, {"systems-completion": False})
    assert not completion_module_enabled({"systems-completion"}, {"systems-completion": False, "commissioning": False})


@pytest.mark.parametrize(
    "field", ["updated_at", "verified_at", "accepted_at", "executed_at", "approved_at", "closed_at"]
)
def test_a_later_actual_decision_cannot_justify_a_historical_source_version(field):
    at = utc_now()
    row = SimpleNamespace(created_at=at - timedelta(days=1), **{field: at + timedelta(minutes=1)})
    failure(
        "COMPLETION_SOURCE_DECISION_NOT_YET_RECORDED", lambda: CompletionSourceMixin._observed_record(owner(), row, at)
    )


def test_a_future_planned_date_is_not_a_fabricated_actual_observation():
    at = utc_now()
    row = SimpleNamespace(created_at=at - timedelta(days=1), planned_for=at + timedelta(days=20))
    CompletionSourceMixin._observed_record(owner(), row, at)


def test_scope_approval_after_the_observation_cannot_be_backdated_as_a_mapping():
    at = utc_now()
    row = SimpleNamespace(created_at=at - timedelta(days=2), updated_at=at - timedelta(days=1))
    service = owner(
        _get=lambda *_args: row,
        _current_baseline=lambda *_args: SimpleNamespace(
            created_at=at - timedelta(days=1), approved_at=at + timedelta(minutes=1)
        ),
    )
    failure(
        "COMPLETION_SCOPE_BASELINE_NOT_EFFECTIVE",
        lambda: CompletionSourceMixin._reference_effective(service, 8, {"target_kind": "SCOPE", "target_id": 1}, at),
    )


def definition_editor(row, data):
    profile = SimpleNamespace(id=5, content_hash="configuration")
    calls = []

    def record(observed, _event, _reason, *, changed=False):
        assert changed
        observed.version += 1
        return vars(observed)

    service = owner(
        _get=lambda *_args, **_kwargs: row,
        _ready=lambda _ws, duty: calls.append(duty),
        _version=CompletionService._version,
        _definition_values=lambda *_args: (deepcopy(data), profile),
        _profile_pin=CompletionService._profile_pin,
        _record=record,
        _write=lambda _command, _ws, _payload, _key, apply, *_args: apply(),
    )
    return service, calls


def test_a_draft_successor_can_be_edited_with_its_own_etag_and_preparation_duty():
    row = SimpleNamespace(status="DRAFT", version=2, code="CHECK-1", title="Old")
    service, calls = definition_editor(row, {"code": "CHECK-1", "title": "Updated criterion"})
    result = CompletionService.update_definition(
        service, 8, "check-sheets", 3, SimpleNamespace(reason="Controlled correction"), 2, "idempotent-key"
    )
    assert result["title"] == "Updated criterion" and result["version"] == 3
    assert calls == ["completion.prepare"]


@pytest.mark.parametrize(
    "state,expected,code,data",
    [
        ("APPROVED", 2, "COMPLETION_DRAFT_DEFINITION_REQUIRED", {"code": "CHECK-1"}),
        ("DRAFT", 1, "ETAG_MISMATCH", {"code": "CHECK-1"}),
        ("DRAFT", 2, "COMPLETION_DEFINITION_IDENTITY_IMMUTABLE", {"code": "ANOTHER-CODE"}),
    ],
)
def test_definition_updates_cannot_overwrite_a_published_revision_or_reparent_it(state, expected, code, data):
    row = SimpleNamespace(status=state, version=2, code="CHECK-1", title="Old")
    service, _calls = definition_editor(row, data)
    failure(
        code,
        lambda: CompletionService.update_definition(
            service, 8, "check-sheets", 3, SimpleNamespace(reason="Controlled correction"), expected, "idempotent-key"
        ),
    )
    assert row.title == "Old" and row.version == 2


def test_quality_punch_verification_cannot_use_an_unmapped_iwp_even_on_the_same_scope():
    source = {
        "source_type": "QUALITY_INSPECTION",
        "facts": {
            "status": "CLOSED",
            "result": "PASS",
            "subject_reference": {"facts": {"scope_item_id": 11, "iwp_id": 99}},
        },
    }
    service = punch_owner(source)
    service._mapped_iwp = lambda *_args: False
    failure(
        "COMPLETION_PUNCH_VERIFICATION_TARGET_MISMATCH",
        lambda: CompletionService._punch_verification(service, 8, punch_target(), {}),
    )


def test_readiness_explicitly_revalidates_the_subsystem_not_only_its_parent_system():
    system = SimpleNamespace(id=1, created_by=3, status="APPROVED")
    subsystem = SimpleNamespace(id=2, system_id=1, created_by=4, status="SUPERSEDED")
    profile = SimpleNamespace(id=5, content_hash="configuration")
    service = owner(
        _read_project=lambda *_args: object(),
        _get=lambda model, *_args: system if model is CompletionSystem else subsystem,
        _completion_profile=lambda *_args: profile,
        _out=lambda row: {"id": row.id},
        _completion_evidence=lambda *_args: {"checks": [{"code": "EVIDENCE", "state": "READY"}]},
        _punch_checks=lambda *_args, **_kwargs: [],
        _profile_pin=CompletionService._profile_pin,
    )

    def current(_ws, row, _at):
        if row.status != "APPROVED":
            service._error(409, "COMPLETION_SOURCE_SUPERSEDED")
        return row

    service._current_definition = current
    service._capture_check = lambda code, callback: CompletionReadinessMixin._capture_check(service, code, callback)
    result = CompletionReadinessMixin.evaluate_readiness(service, 8, "COMPLETION", {"system_id": 1, "subsystem_id": 2})
    assert result["state"] == "STALE" and "SUBSYSTEM" in result["missing"]


@pytest.mark.parametrize("kind", ["MC", "RFC", "RFSU", "TURNOVER_ACCEPTANCE"])
def test_certificate_source_projection_preserves_identity_and_full_hash_without_copying_nested_proofs(kind):
    row = SimpleNamespace(
        id=9, version=1, project_workspace_id=8, supersedes_id=None, snapshot_json={"basis_hash": "full-proof-basis"}
    )
    facts = {
        "system_id": 1,
        "subsystem_id": 2,
        "package_id": 3,
        "effective_at": "2026-11-23",
        "status": "ISSUED",
        "snapshot_json": {"deep": ["proof"]},
        "document_references": [{"document_id": 1}],
    }
    value = CompletionSourceMixin._source_projection(owner(), kind, row, "full-immutable-row-hash", utc_now(), facts)
    assert value["source_hash"] == "full-immutable-row-hash" and value["source_id"] == 9
    assert value["facts"]["system_id"] == 1 and value["facts"]["package_id"] == 3
    assert value["facts"]["readiness_basis_hash"] == "full-proof-basis"
    assert "snapshot_json" not in value["facts"] and "document_references" not in value["facts"]


def test_document_revision_is_not_an_equipment_or_tag_identity():
    assert core.MAPPING_SOURCE_KINDS["TAG"] == {"FIELD_EQUIPMENT_REFERENCE", "MATERIAL_ITEM"}
    assert "ENGINEERING_REVISION" not in core.MAPPING_SOURCE_KINDS["TAG"]


def technical_decision_owner(at, **updates):
    row = SimpleNamespace(
        **(
            {
                "id": 9,
                "version": 2,
                "project_workspace_id": 8,
                "created_at": at - timedelta(hours=2),
                "status": "APPROVED",
                "decision": "APPROVED",
                "decision_at": at - timedelta(minutes=1),
                "revision_id": 3,
                "submitted_hash": "revision-hash",
            }
            | updates
        )
    )
    service = owner(
        _read_project=lambda *_args: None,
        _get=lambda *_args: row,
        _out=lambda observed: vars(observed),
        source_lookup=lambda *_args: {
            "source_type": "ENGINEERING_REVISION",
            "source_id": 3,
            "source_version": 4,
            "source_hash": "revision-hash",
            "source_state": "CURRENT",
            "facts": {"status": "APPROVED"},
        },
    )
    service._observed_record = lambda observed, when: CompletionSourceMixin._observed_record(service, observed, when)
    service._source_projection = lambda *args, **kwargs: CompletionSourceMixin._source_projection(
        service, *args, **kwargs
    )
    return service


@pytest.mark.parametrize(
    "updates,code",
    [
        ({"status": "ACCEPTED", "decision": None}, "COMPLETION_APPROVED_TECHNICAL_DECISION_REQUIRED"),
        ({"status": "CLOSED", "decision": "REJECTED"}, "COMPLETION_APPROVED_TECHNICAL_DECISION_REQUIRED"),
        ({"submitted_hash": "another-revision-content"}, "COMPLETION_TECHNICAL_DECISION_CONTENT_CHANGED"),
    ],
)
def test_engineering_review_is_not_technical_approval_without_actual_matching_approved_decision(updates, code):
    at = utc_now()
    service = technical_decision_owner(at, **updates)
    failure(code, lambda: CompletionSourceMixin._source_lookup(service, 8, "ENGINEERING_REVIEW", 9, at))


def test_an_approved_technical_decision_remains_engineering_owned_and_exposes_exact_revision_proof():
    at = utc_now()
    service = technical_decision_owner(at, status="CLOSED")
    source = CompletionSourceMixin._source_lookup(service, 8, "ENGINEERING_REVIEW", 9, at)
    assert source["source_domain"] == "ENGINEERING" and source["source_id"] == 9
    assert source["facts"]["decision"] == "APPROVED"
    assert source["facts"]["revision_reference"]["source_hash"] == "revision-hash"


def test_a_future_engineering_technical_decision_cannot_support_a_historical_execution():
    at = utc_now()
    service = technical_decision_owner(at, decision_at=at + timedelta(hours=1))
    failure(
        "COMPLETION_SOURCE_DECISION_NOT_YET_RECORDED",
        lambda: CompletionSourceMixin._source_lookup(service, 8, "ENGINEERING_REVIEW", 9, at),
    )


def test_every_completion_item_requires_its_own_mandatory_requirement_not_global_scope_inheritance():
    items = [SimpleNamespace(id=1), SimpleNamespace(id=2)]
    requirements = [
        SimpleNamespace(item_id=1, mandatory=True),
        SimpleNamespace(item_id=2, mandatory=False),
        SimpleNamespace(item_id=None, mandatory=True),
    ]
    assert core.uncovered_completion_items(items, requirements) == {2}
    requirements[1].mandatory = True
    assert core.uncovered_completion_items(items, requirements) == set()


def test_package_freezes_exact_items_and_requirements_without_another_table():
    items = [{"id": 1, "source_hash": "item-proof"}]
    requirements = [{"id": 2, "item_id": 1, "source_hash": "requirement-proof"}]
    snapshot = core.package_children_snapshot(requirements, items)
    assert snapshot[0]["entity_type"] == "CompletionItem"
    assert snapshot[1]["entity_type"] == "CompletionRequirement"
    assert core.package_children_match(snapshot, requirements, items)
    assert not core.package_children_match(snapshot, requirements, [{"id": 1, "source_hash": "changed-item"}])
    assert not core.package_children_match(snapshot, requirements, items + [{"id": 3}])
    assert core.package_children_match(requirements, requirements, items), (
        "Legacy requirement lists remain readable; live item evidence is independently revalidated"
    )


@pytest.mark.parametrize("source_type,expected_kind", [("QUALITY_INSPECTION", "INSPECTION"), ("QUALITY_TEST", "TEST")])
def test_native_quality_result_validator_receives_its_typed_kind_not_an_orm_class(
    monkeypatch, source_type, expected_kind
):
    from app.modules.quality import consumer_sources, execution_service

    at = utc_now()
    row = SimpleNamespace(created_at=at - timedelta(minutes=5))
    seen = []
    native = SimpleNamespace(
        _get=lambda *_args: row,
        _execution_result=lambda ws, kind, identity, **kwargs: seen.append((ws, kind, identity, kwargs)),
    )
    monkeypatch.setattr(execution_service, "QualityExecutionService", lambda *_args: native)
    monkeypatch.setattr(
        consumer_sources,
        "read_quality_source",
        lambda *_args: {
            "observed_at": (at - timedelta(minutes=1)).isoformat(),
            "source_state": "CURRENT",
            "facts": {"result": "PASS"},
        },
    )
    service = owner(db=None, tenant_id=2, actor_id=3, _read_project=lambda *_args: None)
    service._observed_record = lambda observed, when: CompletionSourceMixin._observed_record(service, observed, when)
    source = CompletionSourceMixin._source_lookup(service, 8, source_type, 7, at)
    assert source["source_type"] == source_type
    assert seen == [(8, expected_kind, 7, {"current": True})]


@pytest.mark.parametrize(
    "kind,status", [("CONTRACT", "EXECUTED"), ("CONTRACT", "EFFECTIVE"), ("PROCUREMENT_PO", "ISSUED")]
)
def test_native_commercial_source_is_current_bounded_metadata_not_disclosure_of_money_or_counterparty(kind, status):
    at = utc_now()
    row = SimpleNamespace(id=9, version=1, project_workspace_id=8, created_at=at - timedelta(days=2), status=status)
    full = {
        "id": 9,
        "version": 1,
        "contract_number": "CON-1",
        "po_number": "PO-1",
        "status": status,
        "original_contract_value": "999",
        "original_value": "999",
        "current_value": "1000",
        "counterparty": {"private": "value"},
        "execution_document": {"private": "document"},
        "supporting_documents": {"private": "evidence"},
    }
    service = owner(_read_project=lambda *_args: None, _get=lambda *_args: row, _out=lambda _row: full)
    service._source_projection = lambda *args, **kwargs: CompletionSourceMixin._source_projection(
        service, *args, **kwargs
    )
    source = CompletionSourceMixin._source_lookup(service, 8, kind, 9, at)
    assert source["facts"]["status"] == status
    assert not {
        "original_contract_value",
        "original_value",
        "current_value",
        "counterparty",
        "execution_document",
        "supporting_documents",
    } & set(source["facts"])
    assert source["source_hash"] == _hash(full), (
        "Full native record remains hash-bound despite the bounded metadata projection"
    )


def test_completion_item_can_revalidate_canonical_scope_links_without_treating_them_as_source_pins(monkeypatch):
    from app.modules.systems_completion import models

    monkeypatch.setattr(models, "completion_hash", lambda _row: "item-hash")
    at, seen = utc_now(), []
    row = SimpleNamespace(
        created_at=utc_now() - timedelta(minutes=2),
        source_hash="item-hash",
        status="ACTIVE",
        source_references=[{"target_kind": "SCOPE", "target_id": 1}],
    )
    service = owner(
        _pinned_profile=lambda _row: DEFAULT_PROFILE,
        _observed_record=lambda *_args: None,
        _reference_or_source=lambda *args: seen.append(args),
        _source=lambda *_args: pytest.fail("A canonical reference is not a SourcePinIn"),
    )
    assert CompletionSourceMixin._current(service, 8, row, at) is row
    assert seen == [(8, {"target_kind": "SCOPE", "target_id": 1}, at)]
