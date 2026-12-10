"""Negative real-HTTP probes for the caller-owned, disposable O4A fixture.

This module never opens a session or provisions native records. The release
runner calls each group after activate_asset, prepare_operations and prepare_cmms
respectively. Positive setup commands below create only isolated O4A probe facts;
the original asset, accepted operations and adopted package are not revised.
"""

from copy import deepcopy
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from tests.asset_information_release_fixture import REASON, call, command, detail, now, root, source
from tests.systems_completion_release_fixture import pin

NEGATIVE_FAMILIES = {
    1: ("cross tenant", {"cross_tenant_project", "cross_tenant_class"}),
    2: ("cross workspace", {"cross_workspace_row", "cross_workspace_authorization"}),
    3: ("turnover source stale", {"turnover_source_stale_pin"}),
    4: ("turnover source superseded", {"turnover_source_superseded"}),
    5: ("asset candidate missing required class", {"missing_class"}),
    6: ("duplicate asset code", {"duplicate_asset_code"}),
    7: ("duplicate serial when policy forbids", {"duplicate_serial"}),
    8: ("functional location cycle", {"location_hierarchy_cycle"}),
    9: ("asset hierarchy cycle", {"asset_hierarchy_cycle"}),
    10: ("invalid UOM", {"invalid_canonical_uom"}),
    11: ("missing required attribute", {"mandatory_attributes_blocks_activation"}),
    12: ("conflicting source values unresolved", {"technical_conflicts_blocks_activation"}),
    13: ("stale CDE document", {"stale_cde_document"}),
    14: ("wrong Engineering tag mapping", {"engineering_revision_is_not_an_equipment_tag"}),
    15: ("wrong Procurement equipment mapping", {"wrong_procurement_physical_subject"}),
    16: ("criticality self-approval", {"criticality_same_author_with_both_duties"}),
    17: ("asset self-activation violating SoD", {"activation_same_author_with_both_duties"}),
    18: ("CMMS mapping missing required field", {"cmms_missing_required_field_blocks_ready"}),
    19: ("invalid target enumeration", {"cmms_invalid_target_enum_blocks_ready"}),
    20: ("CMMS export with duplicate hierarchy key", {"duplicate_asset_code", "cmms_duplicate_hierarchy_input"}),
    21: ("stale ETag", {"stale_etag"}),
    22: (
        "idempotency misuse",
        {"idempotency_changed_payload", "idempotency_changed_version", "idempotency_changed_author"},
    ),
    23: ("Asset actor writing Procurement", {"asset_actor_cannot_write_procurement"}),
    24: ("Asset actor writing Cost", {"asset_actor_cannot_write_cost"}),
    25: ("Asset actor writing P6", {"asset_actor_cannot_write_schedule"}),
    26: ("Asset actor creating Work Order", {"asset_actor_has_no_work_order_authority"}),
}


def _record(f, name, status, code):
    if not hasattr(f, "asset_api_negatives"):
        f.asset_api_negatives = []
    family = next((identity for identity, (_title, cases) in NEGATIVE_FAMILIES.items() if name in cases), None)
    f.asset_api_negatives.append({"case": name, "family": family, "status": status, "code": code})


def negative_coverage(f):
    """Report only actually asserted cases; absent families are never inferred PASS."""
    recorded = getattr(f, "asset_api_negatives", [])
    return [
        {
            "family": identity,
            "requirement": title,
            "status": "PASS" if cases.issubset({row["case"] for row in recorded}) else "PENDING",
            "evidence": [row for row in recorded if row["case"] in cases],
            "boundary": (
                "Duplicate asset IDs are rejected by the real HTTP input boundary before any package/export; "
                "the canonical unique asset key and pure hierarchy-validator guard are complementary evidence."
                if identity == 20
                else "O4A exposes no work-order command (404). At 0084, the separate O4B command must deny the asset actor (403) without changing orders."
                if identity == 26
                else "Real HTTP rejection or real persisted readiness validation against isolated PostgreSQL."
            ),
        }
        for identity, (title, cases) in NEGATIVE_FAMILIES.items()
    ]


def _invalid_input(f, name, path, body, field, *, actor="asset_preparer"):
    response = call(f, "POST", path, actor=actor, payload=REASON | body, version=0)
    assert response.status_code == 422, (name, response.status_code, response.text)
    errors = response.json().get("detail")
    assert isinstance(errors, list) and any(field in row.get("loc", []) for row in errors), (name, errors)
    _record(f, name, 422, "TYPED_INPUT_REJECTED")


def _denied(f, name, response, status, code):
    assert response.status_code == status, (name, response.status_code, response.text)
    body = response.json()
    assert isinstance(body.get("detail"), dict), (name, body)
    assert body["detail"].get("code") == code, (name, body)
    _record(f, name, status, code)
    return body["detail"]


def _post_denied(f, name, path, body, status, code, *, actor="asset_preparer", version=0, key=None):
    return _denied(
        f,
        name,
        call(f, "POST", path, actor=actor, payload=REASON | body, version=version, key=key),
        status,
        code,
    )


def _future():
    return (datetime.now(UTC) + timedelta(days=1)).isoformat()


def _has_duties(f, actor, *duties):
    response = call(f, "GET", "/configuration", actor=actor)
    assert response.status_code == 200, response.text
    assert set(duties).issubset(response.json()["allowed_actions"]), response.json()
    _record(f, "authorized_duties_" + "_".join(duties), 200, "BOTH_DUTIES_AUTHORIZED_BEFORE_SOD_PROBE")


def _candidate_body(f, suffix=None):
    original = detail(f, "candidates", f.asset_candidate["id"])
    suffix = suffix or uuid4().hex[:12]
    keys = (
        "title",
        "asset_class_id",
        "functional_location_id",
        "manufacturer",
        "model",
        "scope_id",
        "system_id",
        "subsystem_id",
        "document_references",
    )
    body = {key: deepcopy(original[key]) for key in keys if original.get(key) is not None}
    # Detail responses contain server-resolved CDE metadata. Public command
    # inputs accept only the strict typed identity pin; never send read-model
    # fields back as an update or mistake their 422 for lineage validation.
    body["document_references"] = [
        {key: pin[key] for key in ("document_id", "attachment_id", "source_hash") if key in pin}
        for pin in body.get("document_references", [])
    ]
    return body | {
        "candidate_code": "NEG-CAND-" + suffix,
        "asset_code": "NEG-ASSET-" + suffix,
        "serial_number": "NEG-SERIAL-" + suffix,
        "turnover_acceptance_reference": pin(source(f, "TURNOVER_ACCEPTANCE", f.turnover_acceptance["id"])),
        "source_references": [
            pin(source(f, "IFC_RELEASE", f.ifc["id"])),
            pin(source(f, "MATERIAL_ITEM", f.asset_material_id)),
        ],
    }


def _validated(f, candidate):
    submitted = command(
        f, f"/candidates/{candidate['id']}/actions", {"action": "submit"}, version=candidate["version"], status=200
    )
    return command(
        f,
        f"/candidates/{candidate['id']}/actions",
        {"action": "validate"},
        actor="asset_validator",
        version=submitted["version"],
        status=200,
    )


def _readiness_block(f, candidate, check_code, *, missing_attribute=None):
    response = call(f, "GET", f"/readiness/ASSET/{candidate['id']}")
    assert response.status_code == 200, response.text
    readiness = response.json()
    assert readiness["state"] != "READY", readiness
    check = next(item for item in readiness["checks"] if item["code"] == check_code)
    assert check["state"] == "NOT_READY", check
    if missing_attribute:
        assert any(missing_attribute in ref.get("missing_attribute_codes", []) for ref in check["references"]), check
    _record(f, check_code.lower(), 200, check_code)
    assessment = command(f, f"/readiness/ASSET/{candidate['id']}", version=candidate["version"])
    assert assessment["state"] != "READY", assessment
    _post_denied(
        f,
        check_code.lower() + "_blocks_activation",
        f"/candidates/{candidate['id']}/activate",
        {"assessment_id": assessment["id"], "effective_at": now()},
        409,
        "ASSET_READINESS_NOT_READY",
        actor="asset_approver",
        version=candidate["version"],
    )
    assert detail(f, "candidates", candidate["id"])["status"] == "VALIDATED"
    return assessment


def assert_asset_api_negatives(f):
    """Invoke after activate_asset(f); creates distinct, never-activated probes."""
    asset = detail(f, "assets", f.active_asset["id"])
    candidate = detail(f, "candidates", f.asset_candidate["id"])
    _denied(
        f,
        "cross_tenant_project",
        call(f, "GET", f"/assets/{asset['id']}", actor="foreign"),
        404,
        "PROJECT_WORKSPACE_NOT_FOUND",
    )
    other = root(f, f.workspaces["other_project"].id) + f"/assets/{asset['id']}"
    _denied(f, "cross_workspace_row", call(f, "GET", other, actor="admin"), 404, "ASSET_RECORD_NOT_FOUND")
    _denied(
        f,
        "cross_workspace_authorization",
        call(f, "GET", other),
        403,
        "OPERATIONAL_PROJECT_CONTEXT_UNAUTHORIZED",
    )
    _denied(
        f,
        "cross_tenant_class",
        call(f, "GET", f"/api/v1/asset-information/admin/asset-classes/{f.asset_class['id']}", actor="foreign"),
        404,
        "ASSET_RECORD_NOT_FOUND",
    )
    # There is no native ContractAcceptance authority to project. This typed
    # sentinel probes the closed adapter, not an assertion that a contractual
    # acceptance, payment certificate or executed contract exists/is equivalent.
    _denied(
        f,
        "contract_native_acceptance_authority_unavailable",
        call(
            f,
            "GET",
            "/source",
            params={"source_type": "CONTRACT_ACCEPTANCE", "source_id": 2147483647},
        ),
        422,
        "ASSET_NATIVE_CONTRACT_ACCEPTANCE_AUTHORITY_UNAVAILABLE",
    )
    body = _candidate_body(f)
    stale_turnover = deepcopy(body["turnover_acceptance_reference"])
    stale_turnover["source_version"] += 99
    _post_denied(
        f,
        "turnover_source_stale_pin",
        "/candidates",
        body | {"turnover_acceptance_reference": stale_turnover},
        409,
        "ASSET_CANDIDATE_LINEAGE_NOT_READY",
    )
    old_turnover = getattr(f, "asset_superseded_turnover_pin", None)
    assert old_turnover, "Fresh native fixture must retain the real pre-successor TurnoverAcceptance pin"
    _denied(
        f,
        "turnover_source_superseded",
        call(
            f,
            "GET",
            "/source",
            params={"source_type": "TURNOVER_ACCEPTANCE", "source_id": old_turnover["source_id"]},
        ),
        409,
        "COMPLETION_SOURCE_SUPERSEDED",
    )
    _post_denied(
        f,
        "superseded_turnover_cannot_create_candidate",
        "/candidates",
        body | {"turnover_acceptance_reference": old_turnover},
        409,
        "ASSET_CANDIDATE_LINEAGE_NOT_READY",
    )
    _post_denied(
        f,
        "duplicate_asset_code",
        "/candidates",
        body | {"asset_code": asset["asset_code"]},
        409,
        "ASSET_CODE_ALREADY_ACTIVE",
    )
    assert asset["serial_number"], "The fixture must provide a governed active serial"
    _post_denied(
        f,
        "duplicate_serial",
        "/candidates",
        body | {"serial_number": asset["serial_number"]},
        409,
        "ASSET_SERIAL_ALREADY_ACTIVE",
    )
    _post_denied(
        f, "missing_class", "/candidates", body | {"asset_class_id": 2147483647}, 404, "ASSET_RECORD_NOT_FOUND"
    )
    _post_denied(
        f,
        "asset_hierarchy_cycle",
        "/candidates",
        body
        | {
            "asset_code": asset["asset_code"],
            "successor_of_asset_id": asset["id"],
            "supersedes_candidate_id": asset["activated_candidate_id"],
            "parent_asset_id": asset["id"],
        },
        422,
        "ASSET_HIERARCHY_CYCLE",
        actor="asset_approver",
        version=asset["version"],
    )
    location = detail(f, "functional-locations", f.asset_location["id"])
    location_body = {
        key: location[key]
        for key in ("location_code", "title", "location_type", "system_id", "subsystem_id", "scope_id")
        if location.get(key) is not None
    }
    _post_denied(
        f,
        "location_hierarchy_cycle",
        f"/functional-locations/{location['id']}/revisions",
        location_body | {"parent_location_id": location["id"], "effective_at": now()},
        422,
        "ASSET_HIERARCHY_CYCLE",
        version=location["version"],
    )
    assert detail(f, "functional-locations", location["id"])["current_version_id"] == location["current_version_id"]
    assert getattr(f, "asset_wrong_material_id", None), "Fresh fixture must provision a real unmapped native material"
    wrong = source(f, "MATERIAL_ITEM", f.asset_wrong_material_id)
    _post_denied(
        f,
        "wrong_procurement_physical_subject",
        "/boms",
        {
            "asset_id": asset["id"],
            "code": "NEG-WRONG-BOM-" + uuid4().hex[:12],
            "description": "A same-project material without the equipment TAG mapping",
            "effective_from": now(),
            "components": [
                {
                    "material_item_id": f.asset_wrong_material_id,
                    "part_number": "WRONG-TAG",
                    "quantity": "1",
                    "uom": wrong["facts"]["uom"],
                }
            ],
        },
        422,
        "ASSET_EQUIPMENT_MATERIAL_WRONG_SYSTEM_SUBJECT",
    )
    probe = command(f, "/candidates", body)
    _post_denied(
        f,
        "invalid_canonical_uom",
        "/spare-requirements",
        {
            "asset_id": asset["id"],
            "code": "NEG-UOM-" + uuid4().hex[:12],
            "description": "Unknown canonical unit must not create a spare requirement",
            "effective_from": now(),
            "part_number": "NEG-UNKNOWN-UNIT",
            "spare_type": "OPERATING",
            "recommended_quantity": "1",
            "uom": "UNREGISTERED-" + uuid4().hex[:8],
            "technical_references": [f.completion_document],
        },
        422,
        "ASSET_CANONICAL_UOM_REQUIRED",
    )
    stale_document = getattr(f, "asset_stale_document_pin", None)
    assert stale_document, "Fresh native fixture must retain a CDE pin whose native document is superseded"
    # Reuse the real native-obsolete pin; do not manufacture a hash mismatch.
    _post_denied(
        f,
        "stale_cde_document",
        "/procedures",
        {
            "asset_id": asset["id"],
            "code": "NEG-CDE-" + uuid4().hex[:12],
            "description": "A superseded native CDE document cannot justify operational preparation",
            "effective_from": now(),
            "target_role_reference": f.asset_skill_role_id,
            "required_date": datetime.now(UTC).date().isoformat(),
            "document_references": [stale_document],
        },
        409,
        "ASSET_CDE_DOCUMENT_NOT_CURRENT",
        actor="operations_preparer",
    )
    _post_denied(
        f,
        "engineering_revision_is_not_an_equipment_tag",
        "/source-mappings",
        {
            "candidate_id": probe["id"],
            "mapping_code": "NEG-WRONG-TAG",
            "relationship": "TAG",
            "source_reference": body["source_references"][0],
        },
        422,
        "ASSET_SOURCE_MAPPING_RELATIONSHIP_MISMATCH",
    )
    future = _future()
    _denied(
        f,
        "future_source",
        call(f, "GET", "/source", params={"source_type": "IFC_RELEASE", "source_id": f.ifc["id"], "as_of": future}),
        422,
        "COMPLETION_FUTURE_SOURCE_FORBIDDEN",
    )
    _denied(
        f,
        "future_asset_readiness",
        call(f, "GET", f"/readiness/ASSET/{candidate['id']}", params={"as_of": future}),
        422,
        "ASSET_FUTURE_READINESS_FORBIDDEN",
    )
    _post_denied(
        f,
        "future_foundation_fact",
        "/document-requirements",
        {
            "asset_id": asset["id"],
            "code": "NEG-FUTURE-" + uuid4().hex[:12],
            "description": "A future fact cannot enter current readiness",
            "effective_from": future,
            "category": "O_M_MANUAL",
        },
        422,
        "ASSET_FUTURE_FOUNDATION_FACT_FORBIDDEN",
    )
    endpoint = f"/readiness/ASSET/{candidate['id']}"
    stale = _post_denied(f, "stale_etag", endpoint, {}, 412, "ETAG_MISMATCH", version=candidate["version"] + 99)
    assert stale["actual"] == candidate["version"] and stale["expected"] == candidate["version"] + 99, stale
    _post_denied(f, "missing_if_match", endpoint, {}, 428, "ASSET_IF_MATCH_REQUIRED", version=None)
    _post_denied(f, "invalid_if_match", endpoint, {}, 400, "ASSET_INVALID_IF_MATCH", version="not-a-version")
    _post_denied(
        f,
        "invalid_idempotency_key",
        endpoint,
        {},
        400,
        "INVALID_IDEMPOTENCY_KEY",
        version=candidate["version"],
        key="short",
    )
    key = "o4a-neg-" + uuid4().hex
    assessment = command(f, endpoint, version=candidate["version"], key=key)
    replay = command(f, endpoint, version=candidate["version"], key=key)
    assert replay == assessment, (assessment, replay)
    _record(f, "idempotent_exact_replay", 201, "EXACT_RESULT_REPLAYED")
    _post_denied(
        f,
        "idempotency_changed_payload",
        endpoint,
        {"reason": "Different governance reason using an already consumed key"},
        409,
        "IDEMPOTENCY_KEY_REUSED",
        version=candidate["version"],
        key=key,
    )
    _post_denied(
        f,
        "idempotency_changed_version",
        endpoint,
        {},
        409,
        "IDEMPOTENCY_KEY_REUSED",
        version=candidate["version"] + 1,
        key=key,
    )
    _post_denied(
        f,
        "idempotency_changed_author",
        endpoint,
        {},
        409,
        "IDEMPOTENCY_KEY_REUSED",
        actor="asset_validator",
        version=candidate["version"],
        key=key,
    )
    missing = _validated(f, probe)
    missing_assessment = _readiness_block(f, missing, "MANDATORY_ATTRIBUTES", missing_attribute="SERVICE")
    _post_denied(
        f,
        "future_activation",
        f"/candidates/{missing['id']}/activate",
        {"assessment_id": missing_assessment["id"], "effective_at": future},
        422,
        "ASSET_ACTIVATION_FUTURE_EFFECTIVITY_NOT_ALLOWED",
        actor="asset_approver",
        version=missing["version"],
    )
    conflict_body = _candidate_body(f)
    conflict_candidate = command(f, "/candidates", conflict_body)
    data_body = {"candidate_id": conflict_candidate["id"], "source_reference": conflict_body["source_references"][0]}
    first = command(
        f,
        "/technical-data",
        data_body
        | {
            "data_code": "NEG-FIRST-" + uuid4().hex[:12],
            "attributes": [{"attribute_code": "SERVICE", "value": "Cooling"}],
        },
    )
    first = command(
        f, f"/technical-data/{first['id']}/adopt", actor="asset_approver", version=first["version"], status=200
    )
    assert first["status"] == "ADOPTED", first
    second = command(
        f,
        "/technical-data",
        data_body
        | {
            "data_code": "NEG-CONFLICT-" + uuid4().hex[:12],
            "attributes": [{"attribute_code": "SERVICE", "value": "Heating"}],
        },
    )
    blocked = command(
        f, f"/technical-data/{second['id']}/adopt", actor="asset_approver", version=second["version"], status=200
    )
    assert blocked["adoption_state"] == "CONFLICT_REVIEW_REQUIRED" and blocked["status"] == "PROPOSED", blocked
    assert blocked["conflict_ids"], blocked
    for identity in blocked["conflict_ids"]:
        conflict = detail(f, "data-conflicts", identity)
        assert conflict["status"] == "OPEN" and conflict["candidate_id"] == conflict_candidate["id"], conflict
    _record(f, "unresolved_conflict_blocks_adoption", 200, "CONFLICT_REVIEW_REQUIRED")
    _readiness_block(f, _validated(f, conflict_candidate), "TECHNICAL_CONFLICTS")
    # Validation freezes the candidate's preparation. Preserve the negative
    # case and prove it cannot be rewritten; exercise resolution in a distinct
    # draft, in the real prepare -> resolve -> adopt -> validate order.
    frozen_conflict = detail(f, "data-conflicts", blocked["conflict_ids"][0])
    _post_denied(
        f,
        "validated_candidate_conflict_resolution_frozen",
        f"/data-conflicts/{frozen_conflict['id']}/resolve",
        {"resolution": "ADOPT_PROPOSED"},
        409,
        "ASSET_CANDIDATE_FROZEN",
        actor="asset_approver",
        version=frozen_conflict["version"],
    )
    assert detail(f, "data-conflicts", frozen_conflict["id"])["status"] == "OPEN"
    conflict_body = _candidate_body(f)
    conflict_candidate = command(f, "/candidates", conflict_body)
    data_body = {"candidate_id": conflict_candidate["id"], "source_reference": conflict_body["source_references"][0]}
    first = command(
        f,
        "/technical-data",
        data_body
        | {
            "data_code": "POS-FIRST-" + uuid4().hex[:12],
            "attributes": [{"attribute_code": "SERVICE", "value": "Cooling"}],
        },
    )
    first = command(
        f, f"/technical-data/{first['id']}/adopt", actor="asset_approver", version=first["version"], status=200
    )
    second = command(
        f,
        "/technical-data",
        data_body
        | {
            "data_code": "POS-SECOND-" + uuid4().hex[:12],
            "attributes": [{"attribute_code": "SERVICE", "value": "Heating"}],
        },
    )
    blocked = command(
        f, f"/technical-data/{second['id']}/adopt", actor="asset_approver", version=second["version"], status=200
    )
    assert blocked["adoption_state"] == "CONFLICT_REVIEW_REQUIRED", blocked
    second = _assert_positive_conflict_resolution(
        f, conflict_candidate, first, blocked, "ADOPT_PROPOSED", "Cooling", "Heating"
    )
    third = command(
        f,
        "/technical-data",
        data_body
        | {
            "data_code": "POS-KEEP-EXISTING-" + uuid4().hex[:12],
            "attributes": [{"attribute_code": "SERVICE", "value": "Ventilation"}],
        },
    )
    third_blocked = command(
        f, f"/technical-data/{third['id']}/adopt", actor="asset_approver", version=third["version"], status=200
    )
    assert third_blocked["adoption_state"] == "CONFLICT_REVIEW_REQUIRED", third_blocked
    _assert_positive_conflict_resolution(
        f, conflict_candidate, second, third_blocked, "KEEP_EXISTING", "Heating", "Heating"
    )
    assert detail(f, "technical-data", first["id"]) == first
    _assert_asset_sod_negatives(f)
    assert detail(f, "assets", asset["id"])["current_version_id"] == asset["current_version_id"]


def _assert_positive_conflict_resolution(f, candidate, existing, proposed, resolution, before_value, after_value):
    """Independent resolution selects a stream, without silently adopting its data."""
    _has_duties(f, "asset_approver", "conflict.resolve", "technical.adopt")
    decider = f.users["asset_approver"].id
    assert decider not in {existing["created_by"], proposed["created_by"]}
    assert proposed["status"] == "PROPOSED" and proposed.get("conflict_ids"), proposed
    resolved_conflicts = []
    for identity in proposed["conflict_ids"]:
        conflict = detail(f, "data-conflicts", identity)
        assert conflict["status"] == "OPEN", conflict
        assert conflict["candidate_id"] == candidate["id"]
        assert conflict["existing_data_id"] == existing["id"] and conflict["proposed_data_id"] == proposed["id"]
        decided = command(
            f,
            f"/data-conflicts/{identity}/resolve",
            {"resolution": resolution},
            actor="asset_approver",
            version=conflict["version"],
            status=200,
        )
        assert decided["status"] == "RESOLVED" and decided["resolution"] == resolution, decided
        assert decided["resolved_by"] == decider and decided["version"] == conflict["version"] + 1
        resolved_conflicts.append(decided)
    current = detail(f, "technical-data", proposed["id"])
    assert current["status"] == "PROPOSED", "Resolving a conflict must not implicitly adopt the proposed stream"
    before_adoption = call(f, "GET", f"/readiness/ASSET/{candidate['id']}")
    assert before_adoption.status_code == 200, before_adoption.text
    before = before_adoption.json()
    assert before["source_snapshot"]["technical"]["attributes"]["SERVICE"]["value"] == before_value
    assert next(row for row in before["checks"] if row["code"] == "TECHNICAL_CONFLICTS")["state"] == "READY"
    adopted = command(
        f, f"/technical-data/{current['id']}/adopt", actor="asset_approver", version=current["version"], status=200
    )
    assert adopted["status"] == "ADOPTED" and adopted["adopted_by"] == decider, adopted
    assert detail(f, "technical-data", existing["id"]) == existing, "Resolution cannot rewrite the previous source fact"
    after_adoption = call(f, "GET", f"/readiness/ASSET/{candidate['id']}")
    assert after_adoption.status_code == 200, after_adoption.text
    after = after_adoption.json()
    selected = after["source_snapshot"]["technical"]["attributes"]["SERVICE"]
    assert selected["value"] == after_value, selected
    expected_selected = adopted if resolution == "ADOPT_PROPOSED" else existing
    assert selected["technical_data_id"] == expected_selected["id"]
    assert selected["technical_hash"] == expected_selected["source_hash"]
    for code in ("TECHNICAL_CONFLICTS", "MANDATORY_ATTRIBUTES"):
        assert next(row for row in after["checks"] if row["code"] == code)["state"] == "READY", after
    histories = []
    for entity_type, identity, required_event in (
        ("AssetTechnicalData", existing["id"], "TECHNICAL_DATA_EXPLICITLY_ADOPTED"),
        ("AssetTechnicalData", adopted["id"], "TECHNICAL_DATA_EXPLICITLY_ADOPTED"),
        *(("AssetDataConflict", row["id"], "TECHNICAL_CONFLICT_RESOLVED") for row in resolved_conflicts),
    ):
        response = call(f, "GET", "/history", params={"entity_type": entity_type, "entity_id": identity})
        assert response.status_code == 200, response.text
        rows = response.json()["items"]
        assert any(row["event_type"] == required_event for row in rows), rows
        histories.extend(
            {key: row[key] for key in ("id", "entity_type", "entity_id", "entity_version", "event_type", "source_hash")}
            for row in rows
        )
    _record(f, "positive_conflict_resolution_" + resolution.lower(), 200, "EXPLICIT_RESOLUTION_AND_SEPARATE_ADOPTION")
    f.asset_api_negatives[-1]["evidence"] = {
        "candidate_id": candidate["id"],
        "resolution": resolution,
        "decider_id": decider,
        "existing_data": {key: existing[key] for key in ("id", "version", "source_hash", "created_by", "status")},
        "adopted_data": {key: adopted[key] for key in ("id", "version", "source_hash", "created_by", "status")},
        "resolved_conflicts": [
            {key: row[key] for key in ("id", "version", "source_hash", "resolution", "resolved_by", "status")}
            for row in resolved_conflicts
        ],
        "before_adoption_value": before_value,
        "after_adoption_value": after_value,
        "selected_attribute": selected,
        "readiness_evidence_hash": after["evidence_hash"],
        "history": histories,
        "full_asset_readiness_claimed": False,
    }
    return adopted


def _assert_asset_sod_negatives(f):
    """Admin has both duties; its own preparation succeeds before its decision fails."""
    _has_duties(f, "admin", "candidate.prepare", "asset.activate", "criticality.prepare", "criticality.approve")
    candidate = command(f, "/candidates", _candidate_body(f), actor="admin")
    criticality = command(
        f,
        "/criticality-assessments",
        {
            "candidate_id": candidate["id"],
            "assessment_code": "NEG-SELF-CRIT-" + uuid4().hex[:12],
            "scores": [{"criterion_code": code, "score": "2"} for code in ("SAFETY", "ENVIRONMENT", "SERVICE")],
            "document_references": [f.completion_document],
        },
        actor="admin",
    )
    _post_denied(
        f,
        "criticality_same_author_with_both_duties",
        f"/criticality-assessments/{criticality['id']}/approve",
        {},
        403,
        "ASSET_INDEPENDENT_DECISION_REQUIRED",
        actor="admin",
        version=criticality["version"],
    )
    assert detail(f, "criticality-assessments", criticality["id"])["status"] == "DRAFT"
    candidate = command(
        f,
        f"/candidates/{candidate['id']}/actions",
        {"action": "submit"},
        actor="admin",
        version=candidate["version"],
        status=200,
    )
    candidate = command(
        f,
        f"/candidates/{candidate['id']}/actions",
        {"action": "validate"},
        actor="asset_validator",
        version=candidate["version"],
        status=200,
    )
    assessment = command(f, f"/readiness/ASSET/{candidate['id']}", version=candidate["version"])
    _post_denied(
        f,
        "activation_same_author_with_both_duties",
        f"/candidates/{candidate['id']}/activate",
        {"assessment_id": assessment["id"], "effective_at": now()},
        403,
        "ASSET_INDEPENDENT_DECISION_REQUIRED",
        actor="admin",
        version=candidate["version"],
    )
    assert detail(f, "candidates", candidate["id"])["status"] == "VALIDATED"


def assert_operations_api_negatives(f):
    """Invoke after prepare_operations(f); distinguish real SoD from RBAC."""
    _has_duties(f, "admin", "operations.prepare", "operations.accept")
    asset = detail(f, "assets", f.active_asset["id"])
    future = _future()
    _denied(
        f,
        "future_operations_readiness",
        call(f, "GET", f"/readiness/OPERATIONS/{asset['id']}", params={"as_of": future}),
        422,
        "ASSET_FUTURE_READINESS_FORBIDDEN",
    )
    _denied(
        f,
        "future_documentation_readiness",
        call(
            f,
            "GET",
            "/documents/readiness",
            params={"subject_kind": "ASSET", "subject_id": asset["id"], "as_of": future},
        ),
        422,
        "ASSET_FUTURE_READINESS_FORBIDDEN",
    )
    assessment = command(
        f, f"/readiness/OPERATIONS/{asset['id']}", actor="operations_preparer", version=asset["version"]
    )
    assert assessment["state"] == "READY", assessment
    body = {
        "asset_id": asset["id"],
        "assessment_id": assessment["id"],
        "from_party": "Synthetic construction owner",
        "to_party": "Synthetic operations owner",
        "accepted_at": now(),
        "document_references": [f.completion_document],
    }
    _post_denied(
        f,
        "future_operations_acceptance",
        "/operations-acceptance-preparations",
        body | {"accepted_at": future},
        422,
        "OPERATIONS_ACCEPTANCE_FUTURE_DATE",
        actor="operations_preparer",
    )
    _post_denied(
        f,
        "operations_acceptance_cannot_backdate_readiness",
        "/operations-acceptance-preparations",
        body | {"accepted_at": "2000-01-01T00:00:00+00:00"},
        422,
        "OPERATIONS_ACCEPTANCE_PREDATES_READINESS",
        actor="operations_preparer",
    )
    prepared = command(f, "/operations-acceptance-preparations", body, actor="admin")
    _post_denied(
        f,
        "operations_same_author_has_both_duties_but_cannot_accept",
        "/operations-acceptances",
        {"preparation_id": prepared["id"]},
        409,
        "OPERATIONS_ACCEPTANCE_INDEPENDENT_ACCEPTOR_REQUIRED",
        actor="admin",
        version=prepared["version"],
    )
    original = detail(f, "operations-acceptance-preparations", f.operations_preparation["id"])
    _post_denied(
        f,
        "operations_acceptance_already_decided",
        "/operations-acceptances",
        {"preparation_id": original["id"]},
        409,
        "OPERATIONS_ACCEPTANCE_ALREADY_DECIDED",
        actor="operations_acceptor",
        version=original["version"],
    )
    _post_denied(
        f,
        "operations_acceptance_stale_etag",
        "/operations-acceptances",
        {"preparation_id": prepared["id"]},
        412,
        "ETAG_MISMATCH",
        actor="operations_acceptor",
        version=prepared["version"] + 99,
    )


def assert_cmms_api_negatives(f):
    """Invoke after prepare_cmms(f), leaving its adopted package untouched."""
    _has_duties(f, "admin", "cmms.prepare", "cmms.validate", "cmms.approve")
    package = detail(f, "cmms-packages", f.cmms_package["id"])
    _denied(
        f,
        "future_cmms_readiness",
        call(f, "GET", f"/readiness/CMMS/{package['id']}", params={"as_of": _future()}),
        422,
        "ASSET_FUTURE_READINESS_FORBIDDEN",
    )
    _post_denied(
        f,
        "cmms_stale_etag",
        f"/cmms-packages/{package['id']}/validate",
        {},
        412,
        "ETAG_MISMATCH",
        actor="cmms_preparer",
        version=package["version"] + 99,
    )
    _post_denied(
        f,
        "cmms_adopted_package_cannot_export_again",
        f"/cmms-packages/{package['id']}/export",
        {},
        409,
        "CMMS_PACKAGE_NOT_APPROVED",
        actor="cmms_preparer",
        version=package["version"],
    )
    _post_denied(
        f,
        "cmms_adoption_already_decided",
        f"/cmms-packages/{package['id']}/adoption-decisions",
        {
            "status": "ADOPTED",
            "external_system_reference": "urn:synthetic:negative:duplicate-decision",
            "decided_at": now(),
            "document_references": [f.completion_document],
        },
        409,
        "CMMS_PACKAGE_NOT_EXTERNALLY_DECIDABLE",
        actor="cmms_adopter",
        version=package["version"],
    )
    probe = command(
        f,
        "/cmms-packages",
        {
            "code": "NEG-HANDOVER-" + uuid4().hex[:12],
            "title": "Independent approval probe",
            "profile_id": f.cmms_profile["id"],
            "asset_ids": [f.active_asset["id"]],
        },
        actor="admin",
    )
    probe = command(f, f"/cmms-packages/{probe['id']}/validate", actor="admin", version=probe["version"], status=200)
    validation = command(
        f, f"/cmms-packages/{probe['id']}/evaluate", actor="admin", version=probe["version"], status=200
    )
    assert validation["state"] == "READY", validation
    probe = command(
        f,
        f"/cmms-packages/{probe['id']}/ready",
        {"validation_id": validation["id"]},
        actor="admin",
        version=probe["version"],
        status=200,
    )
    assessment = command(f, f"/readiness/CMMS/{probe['id']}", actor="cmms_preparer", version=probe["version"])
    assert assessment["state"] == "READY", assessment
    _post_denied(
        f,
        "cmms_same_author_has_both_duties_but_cannot_approve",
        f"/cmms-packages/{probe['id']}/approve",
        {"assessment_id": assessment["id"]},
        409,
        "CMMS_PACKAGE_INDEPENDENT_APPROVER_REQUIRED",
        actor="admin",
        version=probe["version"],
    )
    _assert_cmms_contract_negatives(f)
    assert detail(f, "cmms-packages", package["id"])["status"] == "ADOPTED"


def _cmms_probe_profile(f, suffix, extra_mapping):
    endpoint = "/api/v1/asset-information/admin/cmms-profiles"
    profile = command(
        f,
        endpoint,
        {
            "code": "NEG-CMMS-" + suffix,
            "title": "Actual target contract incompatibility probe",
            "target_system": "SYNTHETIC_NEGATIVE_TARGET",
            "rules": {"allowed_uoms": ["EA", "month", "h"]},
        },
        actor="asset_configurator",
    )
    for mapping in (
        {"entity": "ASSET", "source_path": "asset_code", "target_field": "ASSET_CODE", "required": True},
        extra_mapping,
    ):
        command(
            f,
            f"{endpoint}/{profile['id']}/field-mappings",
            mapping,
            actor="asset_configurator",
            version=profile["version"],
        )
        profile = next(
            row for row in call(f, "GET", endpoint, actor="asset_configurator").json() if row["id"] == profile["id"]
        )
    return command(
        f,
        f"{endpoint}/{profile['id']}/publish",
        actor="asset_publisher",
        version=profile["version"],
        status=200,
    )


def _assert_cmms_contract_negatives(f):
    """Bad target contracts are persisted/validated, never written to native sources."""
    for case, mapping, issue_code in (
        (
            "cmms_missing_required_field_blocks_ready",
            {
                "entity": "ASSET",
                "source_path": "not_an_authoritative_asset_field",
                "target_field": "MANDATORY_NONEXISTENT_FIELD",
                "required": True,
            },
            "REQUIRED_FIELD",
        ),
        (
            "cmms_invalid_target_enum_blocks_ready",
            {
                "entity": "ASSET",
                "source_path": "status",
                "target_field": "INCOMPATIBLE_STATUS",
                "required": True,
                "enum_values": ["NOT_A_VALID_ACTIVE_ASSET_STATE"],
            },
            "INVALID_ENUM",
        ),
    ):
        suffix = uuid4().hex[:12]
        profile = _cmms_probe_profile(f, suffix, mapping)
        package = command(
            f,
            "/cmms-packages",
            {
                "code": "NEG-CONTRACT-" + suffix,
                "title": "Incompatible target contract must block the real handover lifecycle",
                "profile_id": profile["id"],
                "asset_ids": [f.active_asset["id"]],
            },
            actor="cmms_preparer",
        )
        package = command(
            f,
            f"/cmms-packages/{package['id']}/validate",
            actor="cmms_preparer",
            version=package["version"],
            status=200,
        )
        validation = command(
            f,
            f"/cmms-packages/{package['id']}/evaluate",
            actor="cmms_preparer",
            version=package["version"],
            status=200,
        )
        assert validation["state"] != "READY", validation
        check = next(row for row in validation["checks"] if row["code"] == "TARGET_COMPATIBILITY")
        assert any(row.get("code") == issue_code for row in check["references"]), check
        _post_denied(
            f,
            case,
            f"/cmms-packages/{package['id']}/ready",
            {"validation_id": validation["id"]},
            409,
            "CMMS_VALIDATION_STALE_OR_INVALID",
            actor="cmms_preparer",
            version=package["version"],
        )
        _post_denied(
            f,
            case + "_export_forbidden",
            f"/cmms-packages/{package['id']}/export",
            {},
            409,
            "CMMS_PACKAGE_NOT_APPROVED",
            actor="cmms_preparer",
            version=package["version"],
        )
        assert detail(f, "cmms-packages", package["id"])["status"] == "VALIDATING"
    packages_before = call(f, "GET", "/cmms-packages")
    exports_before = call(f, "GET", "/cmms-export-artifacts")
    assert packages_before.status_code == exports_before.status_code == 200
    _invalid_input(
        f,
        "cmms_duplicate_hierarchy_input",
        "/cmms-packages",
        {
            "code": "NEG-DUPLICATE-HIERARCHY-" + uuid4().hex[:12],
            "title": "Duplicate hierarchy nodes must be refused before a package/export exists",
            "profile_id": f.cmms_profile["id"],
            "asset_ids": [f.active_asset["id"], f.active_asset["id"]],
        },
        "body",
        actor="cmms_preparer",
    )
    assert call(f, "GET", "/cmms-packages").json() == packages_before.json()
    assert call(f, "GET", "/cmms-export-artifacts").json() == exports_before.json()
