"""Pure O4A policy checks: no engine, fixtures, seed or external system."""

import json
from copy import deepcopy
from datetime import timedelta
from hashlib import sha256
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.orm.attributes import set_committed_value

from app.core.time import utc_now
from app.modules.asset_information.operations_models import (
    APPEND_ONLY_MODELS,
    CMMSHandoverPackage,
    CMMSIntegrationProfile,
    _immutable,
    _package_snapshot_immutable,
    _published_profile_immutable,
)
from app.modules.asset_information.operations_schemas import (
    CMMSActivationDecisionIn,
    CMMSPackageIn,
    CMMSProfileRulesIn,
    OperationsAcceptanceIn,
)
from app.modules.asset_information.operations_service import (
    FOUNDATION_CHECKS,
    OperationsMixin,
    assessment_envelope,
    check,
    cmms_profile_read_query,
    controlled_json_export,
    field_issues,
    hierarchy_issues,
    readiness_state,
)
from app.modules.basic_data.service import _hash
from app.modules.operational_context.service import OperationalContextService

DIGEST = "a" * 64


def fail(code, callback):
    with pytest.raises(HTTPException) as error:
        callback()
    assert error.value.detail["code"] == code


class PureService(OperationsMixin):
    _version = staticmethod(OperationalContextService._version)

    @staticmethod
    def _error(status, code):
        raise HTTPException(status, {"code": code})


def test_readiness_evidence_hash_does_not_depend_on_clock_but_does_pin_source_versions():
    first = assessment_envelope("CMMS", 1, 3, DIGEST, [check("SOURCES", True, "Pinned")], {"source_version": 4})
    later = assessment_envelope(
        "CMMS", 1, 3, DIGEST, first["checks"], first["source_snapshot"], utc_now() + timedelta(hours=1)
    )
    assert later["evidence_hash"] == first["evidence_hash"]
    changed = assessment_envelope("CMMS", 1, 3, DIGEST, first["checks"], {"source_version": 5})
    assert changed["evidence_hash"] != first["evidence_hash"]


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
def test_readiness_aggregation_is_fail_closed(states, expected):
    assert readiness_state([{"state": value} for value in states]) == expected


@pytest.mark.parametrize(
    "value,mapping,expected",
    [
        (None, {"required": True}, "REQUIRED_FIELD"),
        (False, {"format": "INTEGER"}, "INVALID_FORMAT"),
        ("NaN", {"format": "NUMBER"}, "INVALID_FORMAT"),
        ("2026-02-30", {"format": "DATE"}, "INVALID_FORMAT"),
        ("2026-11-24T10:00:00", {"format": "DATETIME"}, "INVALID_FORMAT"),
        ("too long", {"max_length": 3}, "MAX_LENGTH"),
        ("X", {"enum_values": ["Y", "Z"]}, "INVALID_ENUM"),
        ("3", {"uom": "UNRECOGNIZED"}, "INVALID_UOM"),
        ("text", {"format": "EXECUTE"}, "INVALID_FORMAT"),
    ],
)
def test_cmms_field_compatibility_records_real_errors(value, mapping, expected):
    assert expected in field_issues(value, mapping, ["EA"])


@pytest.mark.parametrize(
    "value,mapping",
    [
        (12, {"format": "INTEGER"}),
        ("12.5", {"format": "NUMBER"}),
        (False, {"format": "BOOLEAN"}),
        ("2026-11-24", {"format": "DATE"}),
        ("2026-11-24T10:00:00Z", {"format": "DATETIME"}),
        ("EA", {"uom": "EA"}),
    ],
)
def test_valid_cmms_formats_are_not_implicitly_converted(value, mapping):
    assert field_issues(value, mapping, ["EA"]) == []


def test_hierarchy_detects_duplicate_codes_wrong_parent_and_cycles():
    issues = hierarchy_issues(
        [
            {"id": 1, "asset_code": "A", "parent_asset_id": 2},
            {"id": 2, "asset_code": "a", "parent_asset_id": 1},
            {"id": 3, "asset_code": "C", "parent_asset_id": 99},
        ]
    )
    codes = {value["code"] for value in issues}
    assert {"DUPLICATE_OR_MISSING_KEY", "MISSING_PARENT", "HIERARCHY_CYCLE"} <= codes


def test_location_hierarchy_uses_native_location_identity_and_parent():
    assert (
        hierarchy_issues(
            [
                {"id": 1, "location_code": "ROOT", "parent_location_id": None},
                {"id": 2, "location_code": "CHILD", "parent_location_id": 1},
            ]
        )
        == []
    )


def test_controlled_export_is_reproducible_and_does_not_claim_import_success():
    snapshot = {"assets": [{"id": 1}], "target_profile": {"version": 1}}
    content, manifest = controlled_json_export(snapshot, 10, 4, DIGEST)
    assert json.loads(content) == snapshot
    assert manifest["sha256"] == sha256(content).hexdigest()
    assert manifest["import_success"] is False
    assert controlled_json_export(snapshot, 10, 4, DIGEST) == (content, manifest)
    with pytest.raises(ValueError, match="CMMS_EXPORT_SIZE_LIMIT"):
        controlled_json_export(snapshot, 10, 4, DIGEST, 2)


def test_external_adoption_cannot_be_claimed_without_controlled_evidence():
    with pytest.raises(ValidationError):
        CMMSActivationDecisionIn(
            reason="External import accepted",
            status="ADOPTED",
            external_system_reference="CMMS-42",
            decided_at=utc_now(),
            document_references=[],
        )


def test_acceptance_uses_trusted_preparation_not_a_client_supplied_approver():
    assert OperationsAcceptanceIn(preparation_id=1, reason="Independent owner acceptance").preparation_id == 1
    with pytest.raises(ValidationError):
        OperationsAcceptanceIn(preparation_id=1, prepared_by=99, reason="Independent owner acceptance")


def test_package_duplicate_assets_and_disabled_mandatory_independence_fail_closed():
    with pytest.raises(ValidationError):
        CMMSPackageIn(code="PKG", title="Package", profile_id=1, asset_ids=[1, 1], reason="Prepare package")
    with pytest.raises(ValidationError):
        CMMSProfileRulesIn(maximum_export_bytes=5242881)
    with pytest.raises(ValidationError):
        CMMSProfileRulesIn(require_independent_adopter=False)


def test_every_assessment_and_business_decision_is_append_only():
    assert {model.__name__ for model in APPEND_ONLY_MODELS} >= {
        "AssetReadinessAssessment",
        "OperationsReadinessAssessment",
        "CMMSHandoverReadinessAssessment",
        "CMMSHandoverValidation",
        "CMMSExportArtifact",
        "CMMSActivationDecision",
        "OperationsAcceptance",
        "OperationsAcceptancePreparation",
    }
    with pytest.raises(ValueError, match="APPEND_ONLY"):
        _immutable(None, None, None)


def test_published_profile_and_frozen_package_snapshots_are_immutable():
    profile = CMMSIntegrationProfile()
    set_committed_value(profile, "status", "PUBLISHED")
    with pytest.raises(ValueError, match="PUBLISHED_PROFILE_IMMUTABLE"):
        _published_profile_immutable(None, None, profile)
    package = CMMSHandoverPackage()
    set_committed_value(package, "status", "EXPORTED")
    set_committed_value(package, "frozen_snapshot", {"asset": 1})
    package.frozen_snapshot = {"asset": 2}
    with pytest.raises(ValueError, match="FROZEN_PACKAGE"):
        _package_snapshot_immutable(None, None, package)


def assessment_owner(**changes):
    service = PureService()
    result = assessment_envelope("OPERATIONS", 5, 2, DIGEST, [check("READY", True, "Pinned")], {"source": 3})
    row = SimpleNamespace(
        id=11,
        asset_id=5,
        **{key: deepcopy(value) for key, value in result.items() if key not in {"stage", "subject_id"}},
    )
    for key, value in changes.items():
        setattr(row, key, value)
    service._get = lambda *_args, **_kwargs: row
    service.evaluate_readiness = lambda *_args, **_kwargs: deepcopy(result)
    service._ready = lambda *_args: (None, SimpleNamespace(content_json={}))
    return service, row


def test_fresh_ready_assessment_reuse_is_read_only_and_returns_persisted_fact():
    service, row = assessment_owner()
    assert service._require_assessment(1, 11, "OPERATIONS", 5) is row
    assert service._require_assessment(1, 11, "OPERATIONS", 5) is row


@pytest.mark.parametrize(
    "changes,code",
    [
        ({"asset_id": 9}, "ASSET_READINESS_SUBJECT_MISMATCH"),
        ({"subject_version": 1}, "ASSET_READINESS_ASSESSMENT_STALE"),
        ({"subject_hash": "b" * 64}, "ASSET_READINESS_ASSESSMENT_STALE"),
        ({"source_snapshot": {"other": 3}}, "ASSET_READINESS_ASSESSMENT_STALE"),
        ({"evidence_hash": "b" * 64}, "ASSET_READINESS_ASSESSMENT_STALE"),
        ({"state": "NOT_READY"}, "ASSET_READINESS_NOT_READY"),
        ({"observed_at": utc_now() - timedelta(days=9)}, "ASSET_READINESS_ASSESSMENT_EXPIRED"),
    ],
)
def test_assessment_freshness_cannot_be_replaced_by_stored_ready_flag(changes, code):
    service, _ = assessment_owner(**changes)
    fail(code, lambda: service._require_assessment(1, 11, "OPERATIONS", 5))


def test_operations_readiness_covers_all_fourteen_dimensions_without_writes():
    service = PureService()
    service._ready = lambda *_args: (None, SimpleNamespace(id=1, content_json={}, content_hash=DIGEST))
    service._get = lambda *_args: SimpleNamespace(
        id=5, version=2, source_hash=DIGEST, status="ACTIVE", activated_candidate_id=9
    )
    service._asset_operations_snapshot = lambda *_args: {
        "location": {"id": 4},
        "class": {"id": 2},
        "criticality": {"id": 2, "status": "APPROVED"},
    }
    service._operations_foundation_snapshot = lambda *_args, **_kwargs: {
        "checks": [check(code, True, "Current") for code in FOUNDATION_CHECKS],
        "snapshot": {"subject": 5},
    }
    service._evaluate_asset_readiness = lambda *_args, **_kwargs: assessment_envelope(
        "ASSET", 9, 3, DIGEST, [check("SOURCE_TURNOVER", True, "Current exact O3C subject")], {"candidate": 9}
    )
    result = service._evaluate_operations_readiness(1, 5)
    assert result["state"] == "READY"
    assert len(result["checks"]) == 14
    assert {item["code"] for item in result["checks"]} == {
        "ASSET_ACTIVE_COMPLETE",
        "FUNCTIONAL_LOCATION",
        "CLASS_ATTRIBUTES",
        "CRITICALITY_APPROVED",
        *FOUNDATION_CHECKS,
        "GAPS_PUNCH",
        "CMMS_READINESS",
    }


def target_snapshot():
    return {
        "target_profile": {
            "id": 7,
            "version": 2,
            "revision": 1,
            "target_system": "Generic owner system",
            "hash": DIGEST,
            "mapping_hash": DIGEST,
            "published_at": "2026-11-20T12:00:00",
            "rules": {"allowed_uoms": ["EA"], "required_document_types": ["O_M_MANUAL"]},
            "mappings": [
                {
                    "entity": "ASSET",
                    "source_path": "asset_code",
                    "target_field": "ownerEquipmentNumber",
                    "required": True,
                    "format": "STRING",
                    "max_length": 12,
                },
                {
                    "entity": "LOCATION",
                    "source_path": "location_code",
                    "target_field": "ownerLocation",
                    "required": True,
                    "format": "STRING",
                },
            ],
        },
        "assets": [
            {
                "asset_id": 1,
                "core": {
                    "equipment": {
                        "id": 1,
                        "version": 3,
                        "asset_code": "EQ-1",
                        "status": "ACTIVE",
                        "functional_location_id": 10,
                    },
                    "location": {"id": 10, "version": 2, "location_code": "LOC-1", "parent_location_id": None},
                    "technical": {"attributes": {}},
                },
                "foundation": {
                    "documents": [
                        {"id": 20, "requirement_id": 30, "document_reference": {"document_id": 50, "attachment_id": 60}}
                    ],
                    "document_requirements": [{"id": 30, "category": "O_M_MANUAL"}],
                    "spares": [{"id": 41, "uom": "EA"}],
                    "maintenance": {"strategies": [], "tasks": [], "plans": []},
                },
                "foundation_checks": [check(code, True, "Current") for code in FOUNDATION_CHECKS],
                "upstream": {"state": "READY"},
            }
        ],
    }


def test_cmms_compatibility_uses_real_foundation_document_and_maintenance_shapes():
    service = PureService()
    service._unit = lambda *_args: None
    snapshot = target_snapshot()
    assert service._cmms_snapshot_issues(1, snapshot) == []
    snapshot["assets"][0]["foundation"]["maintenance"]["tasks"].append({"id": 51, "code": "SERVICE_1"})
    assert service._cmms_entity_records(snapshot["assets"][0], "MAINTENANCE") == [
        {"id": 51, "code": "SERVICE_1", "template_kind": "tasks"}
    ]
    assert service._cmms_entity_records(snapshot["assets"][0], "DOCUMENT")[0]["category"] == "O_M_MANUAL"


def test_cmms_validation_never_invents_ready_for_incompatible_required_fields_or_stale_sources():
    service = PureService()
    service._unit = lambda *_args: None
    snapshot = target_snapshot()
    snapshot["assets"][0]["core"]["equipment"]["asset_code"] = "EXCEEDS_OWNER_MAX_LENGTH"
    snapshot["assets"][0]["foundation_checks"][0]["state"] = "STALE"
    snapshot["assets"][0]["upstream"]["state"] = "STALE"
    snapshot["target_profile"]["rules"]["required_document_types"].append("AS_BUILT")
    codes = {item["code"] for item in service._cmms_snapshot_issues(1, snapshot)}
    assert {"MAX_LENGTH", "FOUNDATION_NOT_READY", "ASSET_UPSTREAM_NOT_READY", "REQUIRED_DOCUMENT_TYPE_MISSING"} <= codes


def test_cmms_checks_meter_bom_and_maintenance_time_units_not_only_spare_units():
    service = PureService()
    service._unit = lambda *_args: None
    snapshot = target_snapshot()
    foundation = snapshot["assets"][0]["foundation"]
    foundation["meters"] = [{"id": 60, "uom": "HOURS"}]
    foundation["boms"] = [{"id": 61, "components_json": [{"uom": "KG"}]}]
    foundation["maintenance"]["tasks"] = [{"id": 62, "time_uom": "month", "duration_uom": "h"}]
    units = {item["uom"] for item in service._cmms_snapshot_issues(1, snapshot) if item["code"] == "INVALID_UOM"}
    assert units == {"HOURS", "KG", "month", "h"}


def test_cmms_circular_acceptance_policy_is_an_error_without_recursing():
    service = PureService()
    service._unit = lambda *_args: None
    snapshot = target_snapshot()
    snapshot["target_profile"]["rules"]["require_operations_acceptance"] = True
    snapshot["asset_configuration"] = {"require_cmms_readiness_for_operations": True}
    assert "CMMS_OPERATIONS_CIRCULAR_POLICY" in {item["code"] for item in service._cmms_snapshot_issues(1, snapshot)}


def test_cmms_export_projects_published_target_fields_and_deduplicates_shared_locations():
    service = PureService()
    snapshot = target_snapshot()
    second = deepcopy(snapshot["assets"][0])
    second["asset_id"] = 2
    second["core"]["equipment"].update(id=2, asset_code="EQ-2")
    snapshot["assets"].append(second)
    package = SimpleNamespace(id=9, version=4, snapshot_hash=DIGEST, frozen_snapshot=deepcopy(snapshot))
    payload = service._cmms_export_payload(package)
    assert [record["values"] for record in payload["records"] if record["entity"] == "ASSET"] == [
        {"ownerEquipmentNumber": "EQ-1"},
        {"ownerEquipmentNumber": "EQ-2"},
    ]
    assert len([record for record in payload["records"] if record["entity"] == "LOCATION"]) == 1
    assert payload["mapping_hash"] == DIGEST
    assert payload["import_success"] is False
    assert package.frozen_snapshot == snapshot


def test_terminal_package_is_revalidated_against_exact_live_source_without_rewriting_frozen_snapshot():
    service = PureService()
    service._unit = lambda *_args: None
    current = target_snapshot()
    original = deepcopy(current)
    package = SimpleNamespace(
        id=9,
        version=4,
        source_hash=DIGEST,
        status="EXPORTED",
        frozen_snapshot=deepcopy(current),
        snapshot_hash=_hash(current),
    )
    service._get = lambda *_args: package
    service._cmms_current_snapshot = lambda *_args, **_kwargs: deepcopy(current)
    assert service._require_cmms_fresh(1, package)["state"] == "READY"
    current["assets"][0]["core"]["equipment"]["version"] = 4
    assert service._evaluate_cmms_readiness(1, 9)["state"] == "STALE"
    fail("CMMS_PACKAGE_SOURCE_STALE_OR_INVALID", lambda: service._require_cmms_fresh(1, package))
    assert package.frozen_snapshot == original


def test_stale_external_import_can_be_rejected_but_never_adopted_without_overwriting_original_snapshot():
    service = PureService()
    service._unit = lambda *_args: None
    current = target_snapshot()
    frozen = deepcopy(current)
    package = SimpleNamespace(
        id=9,
        version=4,
        source_hash=DIGEST,
        status="EXPORTED",
        frozen_snapshot=deepcopy(frozen),
        snapshot_hash=_hash(frozen),
    )
    service._get = lambda *_args: package
    service._cmms_current_snapshot = lambda *_args, **_kwargs: deepcopy(current)
    current["assets"][0]["core"]["equipment"]["version"] = 5
    rejection = service._cmms_external_decision_observation(1, package, "REJECTED")
    assert rejection["state"] == "STALE"
    fail(
        "CMMS_PACKAGE_SOURCE_STALE_OR_INVALID",
        lambda: service._cmms_external_decision_observation(1, package, "ADOPTED"),
    )
    assert package.frozen_snapshot == frozen
    assert package.status == "EXPORTED"  # Observation itself does not decide anything.


def test_broken_cmms_references_are_assessable_failures_not_mock_ready_or_uncaught_not_found():
    service = PureService()
    service._get = lambda *_args: SimpleNamespace(id=9, version=4, source_hash=DIGEST)

    def broken(*_args, **_kwargs):
        raise HTTPException(404, {"code": "UPSTREAM_SOURCE_MISSING"})

    service._cmms_current_snapshot = broken
    result = service._evaluate_cmms_readiness(1, 9)
    assert result["state"] == "BROKEN_REFERENCE"
    assert result["checks"][0]["code"] == "SOURCE_REFERENCES"


def test_future_readiness_is_not_a_prediction_of_adoption_or_activation():
    service = PureService()
    service._ready = lambda *_args: (None, None)
    fail(
        "ASSET_FUTURE_READINESS_FORBIDDEN",
        lambda: service.evaluate_readiness(1, "CMMS", 9, as_of=utc_now() + timedelta(days=1)),
    )


@pytest.mark.parametrize(
    "stage,duty", [("ASSET", "readiness.assess"), ("OPERATIONS", "operations.assess"), ("CMMS", "cmms.validate")]
)
def test_explicit_assessment_checks_subject_etag_and_stage_duty_before_any_insert(stage, duty):
    service, duties = PureService(), []
    service._write = lambda *_args, **_kwargs: _args[4]()
    service._ready = lambda _workspace, action: duties.append(action) or (None, None)
    service.evaluate_readiness = lambda *_args: {"subject_version": 7}
    fail(
        "ETAG_MISMATCH",
        lambda: service.assess_readiness(1, stage, 9, SimpleNamespace(reason="Evaluate explicitly"), "key", 0),
    )
    assert duties == [duty]


@pytest.mark.parametrize("method", ["prepare_operations_acceptance", "create_cmms_package", "save_cmms_profile"])
def test_new_entities_reject_nonzero_etag_instead_of_ignoring_creation_header(method):
    service = PureService()
    service._write = lambda *_args, **_kwargs: _args[4]()
    service._global_write = lambda *_args, **_kwargs: _args[3]()
    service._ready = lambda *_args: (None, None)
    service._permission = lambda *_args: None
    payload = SimpleNamespace(reason="Prepare explicitly")
    callback = (
        (lambda: getattr(service, method)(payload, "key", 1))
        if method == "save_cmms_profile"
        else (lambda: getattr(service, method)(1, payload, "key", 1))
    )
    fail("ETAG_MISMATCH", callback)


def test_operational_acceptance_checks_preparation_etag_before_freshness_or_decision():
    service = PureService()
    service._write = lambda *_args, **_kwargs: _args[4]()
    service._ready = lambda *_args: (None, None)
    service._get = lambda *_args, **_kwargs: SimpleNamespace(id=2, version=3)
    payload = SimpleNamespace(reason="Accept independently", preparation_id=2)
    fail("ETAG_MISMATCH", lambda: service.accept_operations(1, payload, "key", 1))


def test_read_only_profile_query_excludes_draft_admin_configuration_with_tenant_boundary():
    compiled = cmms_profile_read_query(17).compile()
    assert compiled.params == {"tenant_id_1": 17, "status_1": "PUBLISHED"}
    assert "cmms_integration_profiles.status =" in str(compiled)
    admin = cmms_profile_read_query(17, include_drafts=True).compile()
    assert admin.params == {"tenant_id_1": 17}
    assert "cmms_integration_profiles.tenant_id =" in str(admin)


def test_draft_profile_mapping_read_requires_org_admin_configuration_before_querying_rows():
    service = PureService()
    calls = []

    def permission(action):
        calls.append(action)
        if action == "admin.configure":
            raise HTTPException(403, {"code": "ASSET_ORGANIZATION_SCOPE_REQUIRED"})

    service._permission = permission
    service._global_get = lambda *_args: SimpleNamespace(status="DRAFT")
    fail("ASSET_ORGANIZATION_SCOPE_REQUIRED", lambda: service.cmms_profile_mappings(2))
    assert calls == ["read", "admin.configure"]
