"""Explicit O4A owner commands, conservative readiness and frozen adoption."""

from copy import deepcopy
from datetime import date
from decimal import Decimal, InvalidOperation
from hmac import compare_digest

from fastapi import HTTPException
from sqlalchemy import select

from app.core.time import utc_now
from app.domain.models import EnterpriseWorkspace
from app.modules.asset_information.base_models import asset_hash
from app.modules.asset_information.models import (
    AssetAttributeValue,
    AssetCandidate,
    AssetClass,
    AssetClassAttributeDefinition,
    AssetCriticalityAssessment,
    AssetDataConflict,
    AssetEquipment,
    AssetSourceMapping,
    AssetTechnicalData,
    AssetVersion,
    FunctionalLocation,
    FunctionalLocationVersion,
)
from app.modules.basic_data.service import _hash, _json
from app.modules.enterprise_structure.models import EnterpriseWorkspaceLink
from app.modules.quality.schemas import DocumentPinIn, SourcePinIn
from app.modules.quality.sources import instant, iso

MAPPING_SOURCE_KINDS = {
    "ENGINEERING": {"ENGINEERING_MAPPING", "ENGINEERING_REVISION", "IFC_RELEASE", "SCOPE_BIM_OBJECT"},
    "PROCUREMENT": {"MATERIAL_ITEM", "MATERIAL_REQUIREMENT", "PROCUREMENT_PO"},
    "SYSTEM": {"SYSTEM_TARGET", "SUBSYSTEM"},
    "TURNOVER": {"TURNOVER_ACCEPTANCE"},
    "TAG": {"SCOPE_BIM_OBJECT", "FIELD_EQUIPMENT_REFERENCE", "MATERIAL_ITEM"},
    "SCOPE": {"SCOPE"},
}


def source_relationship_allowed(relationship, source_type):
    """Document/revision evidence never acquires the identity of an installed tag."""
    return source_type in MAPPING_SOURCE_KINDS.get(relationship, set())


def normalized_code(value, policy=None):
    """Administrative code normalization; no domain taxonomy is inferred."""
    value = value.strip()
    if not value:
        raise ValueError("ASSET_NONEMPTY_CODE_REQUIRED")
    return value if (policy or {}).get("case_sensitive", False) else value.casefold()


def assert_acyclic(identity, parent, parents):
    """Evaluate the complete proposed chain, including pre-existing corruption."""
    seen = {identity} if identity is not None else set()
    while parent is not None:
        if parent in seen:
            raise ValueError("ASSET_HIERARCHY_CYCLE")
        seen.add(parent)
        if parent not in parents:
            raise ValueError("ASSET_HIERARCHY_PARENT_NOT_FOUND")
        parent = parents[parent]


def validated_attribute(definition, value, unit=None):
    """Validate without coercing boolean, numeric, reference or date identities."""
    kind = definition["data_type"]
    if kind in {"INTEGER", "DECIMAL", "UNIT_NUMERIC"}:
        if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
            raise ValueError("ASSET_NUMERIC_ATTRIBUTE_REQUIRED")
        try:
            number = Decimal(str(value))
        except InvalidOperation as error:
            raise ValueError("ASSET_NUMERIC_ATTRIBUTE_REQUIRED") from error
        if not number.is_finite() or abs(number) >= Decimal("1e16") or number.as_tuple().exponent < -8:
            raise ValueError("ASSET_NUMERIC_ATTRIBUTE_PRECISION")
        if kind == "INTEGER" and number != number.to_integral_value():
            raise ValueError("ASSET_INTEGER_ATTRIBUTE_REQUIRED")
        for field, lower in (("lower_limit", True), ("upper_limit", False)):
            bound = definition.get(field)
            if bound is not None and (number < Decimal(str(bound)) if lower else number > Decimal(str(bound))):
                raise ValueError("ASSET_ATTRIBUTE_OUTSIDE_LIMITS")
        if kind == "UNIT_NUMERIC" and (not unit or unit != definition.get("unit_code")):
            raise ValueError("ASSET_ATTRIBUTE_CONFIGURED_UNIT_REQUIRED")
        if kind != "UNIT_NUMERIC" and unit is not None:
            raise ValueError("ASSET_ATTRIBUTE_UNEXPECTED_UNIT")
        return {"value": int(number) if kind == "INTEGER" else format(number, "f")}
    if unit is not None:
        raise ValueError("ASSET_ATTRIBUTE_UNEXPECTED_UNIT")
    if kind == "BOOLEAN":
        if type(value) is not bool:
            raise ValueError("ASSET_BOOLEAN_ATTRIBUTE_REQUIRED")
    elif kind in {"TEXT", "ENUM", "DATE"}:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("ASSET_TEXT_ATTRIBUTE_REQUIRED")
        if kind == "ENUM" and value not in definition.get("enum_values", []):
            raise ValueError("ASSET_ATTRIBUTE_ENUM_NOT_CONFIGURED")
        if kind == "DATE":
            try:
                if date.fromisoformat(value).isoformat() != value:
                    raise ValueError("ASSET_ISO_DATE_ATTRIBUTE_REQUIRED")
            except ValueError as error:
                raise ValueError("ASSET_ISO_DATE_ATTRIBUTE_REQUIRED") from error
    elif kind == "REFERENCE":
        if not isinstance(value, dict):
            raise ValueError("ASSET_EXACT_REFERENCE_ATTRIBUTE_REQUIRED")
        pin = SourcePinIn.model_validate(value)
        if pin.source_type not in definition.get("reference_types", []):
            raise ValueError("ASSET_ATTRIBUTE_REFERENCE_TYPE_NOT_CONFIGURED")
        return {"value": pin.model_dump(mode="json")}
    elif kind == "DOCUMENT_REFERENCE":
        if not isinstance(value, dict):
            raise ValueError("ASSET_DOCUMENT_ATTRIBUTE_REQUIRED")
        return {"value": DocumentPinIn.model_validate(value).model_dump(mode="json")}
    else:
        raise ValueError("ASSET_ATTRIBUTE_TYPE_NOT_CONFIGURED")
    return {"value": value}


def weighted_criticality(configuration, scores):
    """Weighted average from an administered rubric and unambiguous bands."""
    criteria = configuration.get("criteria") or []
    if not criteria or len({row["code"] for row in criteria}) != len(criteria):
        raise ValueError("ASSET_CRITICALITY_CRITERIA_REQUIRED")
    if set(scores) != {row["code"] for row in criteria}:
        raise ValueError("ASSET_CRITICALITY_EXACT_CRITERIA_REQUIRED")
    numerator, denominator = Decimal(0), Decimal(0)
    for row in criteria:
        weight, score = Decimal(str(row["weight"])), Decimal(str(scores[row["code"]]))
        lower, upper = Decimal(str(row["min"])), Decimal(str(row["max"]))
        if not all(value.is_finite() for value in (weight, score, lower, upper)) or weight <= 0 or lower > upper:
            raise ValueError("ASSET_CRITICALITY_INVALID_RUBRIC")
        if score < lower or score > upper:
            raise ValueError("ASSET_CRITICALITY_SCORE_OUTSIDE_LIMITS")
        numerator += score * weight
        denominator += weight
    result = numerator / denominator
    bands = configuration.get("bands", [])
    highest = max((Decimal(str(row["max"])) for row in bands), default=Decimal(0))
    matches = [
        row["code"]
        for row in bands
        if Decimal(str(row["min"])) <= result
        and (result < Decimal(str(row["max"])) or result == Decimal(str(row["max"])) == highest)
    ]
    if len(matches) != 1:
        raise ValueError("ASSET_CRITICALITY_UNAMBIGUOUS_BAND_REQUIRED")
    return result.quantize(Decimal("0.00000001")), matches[0]


def readiness_state(checks):
    states = {check["state"] for check in checks}
    for state in ("BROKEN_REFERENCE", "STALE", "NOT_READY", "PARTIALLY_READY"):
        if state in states:
            return state
    return "READY" if states == {"READY"} else "NOT_READY"


class CoreServiceMixin:
    def core_classes(self, *, limit=50, after_id=0):
        self._permission("admin.configure")
        statement = (
            select(AssetClass)
            .where(AssetClass.tenant_id == self.tenant_id, AssetClass.id > after_id)
            .order_by(AssetClass.id)
            .limit(limit + 1)
        )
        rows = list(self.db.scalars(statement))
        return {
            "items": [self._out(row) for row in rows[:limit]],
            "next_cursor": rows[limit - 1].id if len(rows) > limit else None,
        }

    def core_class_detail(self, identity):
        self._permission("admin.configure")
        row = self._global_get(AssetClass, identity)
        return self._out(row) | {"attributes": [self._out(item) for item in self._core_definitions(row.id)]}

    def _core_policy(self, profile):
        return profile.content_json if hasattr(profile, "content_json") else profile

    def _core_code(self, value, profile):
        return normalized_code(value, self._core_policy(profile).get("code_policy"))

    def _core_check(self, condition, code, status=409):
        if not condition:
            self._error(status, code)

    def _core_class(self, identity, pin=None):
        row = self._global_get(AssetClass, identity)
        self._core_check(row.status == "PUBLISHED", "ASSET_PUBLISHED_CLASS_REQUIRED")
        if pin is not None:
            self._core_check(
                pin.get("class_id", pin.get("id")) == row.id
                and pin.get("version") == row.version
                and compare_digest(pin.get("source_hash", ""), row.source_hash or asset_hash(row)),
                "ASSET_CLASS_PIN_STALE",
            )
        return row

    def _core_definitions(self, asset_class_id):
        return list(
            self.db.scalars(
                select(AssetClassAttributeDefinition)
                .where(
                    AssetClassAttributeDefinition.tenant_id == self.tenant_id,
                    AssetClassAttributeDefinition.asset_class_id == asset_class_id,
                )
                .order_by(AssetClassAttributeDefinition.id)
            )
        )

    def _core_hierarchy(self, workspace, model, identity, parent_id, parent_field):
        rows = list(self.db.scalars(self._scoped(model, workspace)))
        parents = {row.id: getattr(row, parent_field) for row in rows}
        try:
            assert_acyclic(identity, parent_id, parents)
        except ValueError as error:
            self._error(422, str(error))

    def _core_location(self, workspace, identity, as_of=None):
        row = self._get(FunctionalLocation, workspace, identity)
        self._core_check(
            row.status == "APPROVED" and row.current_version_id is not None, "ASSET_APPROVED_LOCATION_REQUIRED"
        )
        revision = self._get(FunctionalLocationVersion, workspace, row.current_version_id)
        self._core_check(revision.functional_location_id == row.id, "ASSET_LOCATION_VERSION_SUBJECT_MISMATCH")
        self._core_check(
            revision.status == "APPROVED"
            and revision.effective_at <= instant(as_of)
            and revision.approved_at is not None
            and revision.approved_at <= instant(as_of),
            "ASSET_EFFECTIVE_LOCATION_REQUIRED",
        )
        self._core_hierarchy(workspace, FunctionalLocation, row.id, row.parent_location_id, "parent_location_id")
        self._core_location_sources(workspace, row, as_of)
        return row

    def _core_location_sources(self, workspace, row, as_of=None):
        at = instant(as_of)
        result = {}
        if row.facility_workspace_id:
            result["facility"] = self._asset_location_reference(workspace, row.facility_workspace_id, at)
        if row.geographic_workspace_id:
            geographic = self._global_get(EnterpriseWorkspace, row.geographic_workspace_id)
            self._core_check(
                geographic.workspace_type_code in {"region", "district", "site", "linear-asset"}
                and geographic.status.lower() == "active"
                and geographic.created_at <= at
                and geographic.updated_at <= at,
                "ASSET_CANONICAL_GEOGRAPHIC_WORKSPACE_REQUIRED",
                422,
            )
            links = self.db.scalars(
                select(EnterpriseWorkspaceLink).where(
                    EnterpriseWorkspaceLink.tenant_id == self.tenant_id,
                    EnterpriseWorkspaceLink.source_workspace_id == workspace,
                    EnterpriseWorkspaceLink.target_workspace_id == geographic.id,
                    EnterpriseWorkspaceLink.relationship_type == "LOCATED_AT",
                    EnterpriseWorkspaceLink.status == "active",
                    EnterpriseWorkspaceLink.created_at <= at,
                )
            )
            self._core_check(
                any(
                    (link.valid_from is None or link.valid_from <= at) and (link.valid_to is None or at < link.valid_to)
                    for link in links
                ),
                "ASSET_EXPLICIT_PROJECT_GEOGRAPHIC_LINK_REQUIRED",
                422,
            )
            result["geography"] = self.resolve_reference(
                workspace, {"target_kind": "GEOGRAPHIC_WORKSPACE", "target_id": geographic.id}
            )
        for field, kind in (("system_id", "SYSTEM_TARGET"), ("subsystem_id", "SUBSYSTEM"), ("scope_id", "SCOPE")):
            if getattr(row, field, None):
                result[field] = self._source_lookup(workspace, kind, getattr(row, field), at)
        if row.subsystem_id:
            from app.modules.systems_completion.models import CompletionSubsystem

            subsystem = self._get(CompletionSubsystem, workspace, row.subsystem_id)
            self._core_check(subsystem.system_id == row.system_id, "ASSET_LOCATION_SUBSYSTEM_PARENT_MISMATCH", 422)
        return result

    def _core_location_target(self, workspace, location, candidate, as_of=None):
        current = location
        while current is not None:
            self._core_check(
                current.system_id is None or current.system_id == candidate.system_id,
                "ASSET_LOCATION_SYSTEM_MISMATCH",
                422,
            )
            self._core_check(
                current.subsystem_id is None or current.subsystem_id == candidate.subsystem_id,
                "ASSET_LOCATION_SUBSYSTEM_MISMATCH",
                422,
            )
            self._core_check(
                current.scope_id is None or current.scope_id == candidate.scope_id, "ASSET_LOCATION_SCOPE_MISMATCH", 422
            )
            current = (
                self._core_location(workspace, current.parent_location_id, as_of)
                if current.parent_location_id
                else None
            )

    def _core_location_values(self, workspace, payload, profile, identity=None):
        self._core_check(
            payload.location_type in self._core_policy(profile).get("functional_location_types", []),
            "ASSET_LOCATION_TYPE_NOT_CONFIGURED",
            422,
        )
        self._core_hierarchy(workspace, FunctionalLocation, identity, payload.parent_location_id, "parent_location_id")
        if payload.parent_location_id:
            self._core_location(workspace, payload.parent_location_id)
        self._core_location_sources(workspace, payload)
        if payload.scope_id:
            self.resolve_reference(workspace, {"target_kind": "SCOPE", "target_id": payload.scope_id})
        if payload.system_id:
            from app.modules.systems_completion.models import CompletionSystem

            system = self._get(CompletionSystem, workspace, payload.system_id)
            self._core_check(system.status == "APPROVED", "ASSET_APPROVED_SYSTEM_REQUIRED")
        values = payload.model_dump(exclude={"reason", "location_code", "effective_at", "document_references"})
        values["effective_at"] = instant(payload.effective_at)
        values["document_references"] = self._docs(workspace, payload.document_references)
        return values

    def core_create_location(self, workspace, payload, key, expected=0):
        def apply():
            self._version(0, expected)
            _, profile = self._ready(workspace, "location.prepare")
            values = self._core_location_values(workspace, payload, profile)
            key_value = self._core_code(payload.location_code, profile)
            statement = self._scoped(FunctionalLocation, workspace).where(FunctionalLocation.code_key == key_value)
            self._core_check(self.db.scalar(statement) is None, "ASSET_LOCATION_CODE_EXISTS")
            row = FunctionalLocation(
                **self._new(
                    workspace,
                    profile,
                    location_code=payload.location_code,
                    code_key=key_value,
                    title=payload.title,
                    location_type=payload.location_type,
                    discipline=payload.discipline,
                    area=payload.area,
                    parent_location_id=payload.parent_location_id,
                    facility_workspace_id=payload.facility_workspace_id,
                    geographic_workspace_id=payload.geographic_workspace_id,
                    system_id=payload.system_id,
                    subsystem_id=payload.subsystem_id,
                    scope_id=payload.scope_id,
                )
            )
            self.db.add(row)
            self.db.flush()
            version = FunctionalLocationVersion(
                **self._new(workspace, profile, functional_location_id=row.id, revision=1, **values)
            )
            self.db.add(version)
            self._record(version, "LOCATION_VERSION_PROPOSED", payload.reason)
            return self._record(row, "LOCATION_CREATED", payload.reason) | {"proposed_version_id": version.id}

        return self._write("location.create", workspace, payload, key, apply, expected=expected)

    def core_revise_location(self, workspace, identity, payload, expected, key):
        def apply():
            _, profile = self._ready(workspace, "location.prepare")
            row = self._get(FunctionalLocation, workspace, identity, lock=True)
            self._version(row.version, expected)
            self._core_check(row.location_code == payload.location_code, "ASSET_STABLE_LOCATION_CODE_IMMUTABLE", 422)
            previous = self.db.scalar(
                self._scoped(FunctionalLocationVersion, workspace)
                .where(FunctionalLocationVersion.functional_location_id == row.id)
                .order_by(FunctionalLocationVersion.revision.desc())
            )
            self._core_check(
                previous is not None and previous.status == "APPROVED", "ASSET_LOCATION_OPEN_PROPOSAL_EXISTS"
            )
            values = self._core_location_values(workspace, payload, profile, identity)
            version = FunctionalLocationVersion(
                **self._new(
                    workspace,
                    profile,
                    functional_location_id=row.id,
                    revision=previous.revision + 1,
                    supersedes_id=previous.id,
                    **values,
                )
            )
            self.db.add(version)
            return self._record(version, "LOCATION_VERSION_PROPOSED", payload.reason)

        return self._write("location.revise", workspace, payload, key, apply, identity, expected)

    def core_approve_location(self, workspace, identity, payload, expected, key):
        def apply():
            _, profile = self._ready(workspace, "location.approve")
            revision = self._get(FunctionalLocationVersion, workspace, identity, lock=True)
            self._version(revision.version, expected)
            self._core_check(revision.status == "DRAFT", "ASSET_LOCATION_VERSION_FROZEN")
            self._sod(profile, "definition_author_cannot_approve", revision.created_by)
            self._core_check(self.actor_id != revision.created_by, "ASSET_INDEPENDENT_LOCATION_APPROVAL_REQUIRED", 403)
            row = self._get(FunctionalLocation, workspace, revision.functional_location_id, lock=True)
            self._core_hierarchy(
                workspace, FunctionalLocation, row.id, revision.parent_location_id, "parent_location_id"
            )
            if revision.parent_location_id:
                self._core_location(workspace, revision.parent_location_id)
            self._docs(workspace, revision.document_references)
            self._core_location_sources(workspace, revision)
            self._core_check(revision.effective_at <= utc_now(), "ASSET_LOCATION_FUTURE_APPROVAL_NOT_EFFECTIVE")
            revision.status, revision.approved_by, revision.approved_at = "APPROVED", self.actor_id, utc_now()
            self._record(revision, "LOCATION_VERSION_APPROVED", payload.reason, changed=True)
            for field in (
                "title",
                "location_type",
                "discipline",
                "area",
                "parent_location_id",
                "facility_workspace_id",
                "geographic_workspace_id",
                "system_id",
                "subsystem_id",
                "scope_id",
            ):
                setattr(row, field, getattr(revision, field))
            row.current_version_id, row.status = revision.id, "APPROVED"
            return self._record(row, "LOCATION_APPROVED", payload.reason, changed=True)

        return self._write("location.approve", workspace, payload, key, apply, identity, expected)

    def core_create_class(self, payload, key, expected=0):
        def apply():
            self._permission("admin.configure")
            profile = self._asset_admin_profile()
            self._core_check(
                payload.asset_type in self._core_policy(profile).get("asset_types", []),
                "ASSET_TYPE_NOT_CONFIGURED",
                422,
            )
            values = payload.model_dump(exclude={"reason"})
            values["code_key"], values["revision"] = self._core_code(payload.class_code, profile), 1
            if payload.supersedes_id:
                previous = self._core_class(payload.supersedes_id)
                self._version(previous.version, expected)
                self._core_check(previous.class_code == payload.class_code, "ASSET_CLASS_SUCCESSOR_CODE_MISMATCH", 422)
                values["revision"] = previous.revision + 1
            else:
                self._version(0, expected)
            row = AssetClass(**self._new_global(profile, **values))
            self.db.add(row)
            return self._record(row, "CLASS_CREATED", payload.reason)

        return self._global_write("class.create", payload, key, apply, expected=expected)

    def core_define_attribute(self, identity, payload, expected, key):
        def apply():
            self._permission("admin.configure")
            row = self._global_get(AssetClass, identity, lock=True)
            self._version(row.version, expected)
            self._core_check(row.status == "DRAFT", "ASSET_PUBLISHED_CLASS_FROZEN")
            self._asset_pinned_profile(row)
            profile = self._asset_configuration(row.configuration_id)
            if payload.unit_code:
                # Administrative unit codes are tenant authority, not candidate defaults.
                self._core_check(payload.data_type == "UNIT_NUMERIC", "ASSET_ATTRIBUTE_UNIT_TYPE_MISMATCH", 422)
                self._unit_global(payload.unit_code)
            definition = AssetClassAttributeDefinition(
                **self._new_global(profile, asset_class_id=row.id, **payload.model_dump(exclude={"reason"}))
            )
            self.db.add(definition)
            result = self._record(definition, "CLASS_ATTRIBUTE_DEFINED", payload.reason)
            self._record(row, "CLASS_DEFINITION_CHANGED", payload.reason, changed=True)
            return result | {"class_version": row.version}

        return self._global_write("class.attribute.define", payload, key, apply, identity, expected)

    def core_publish_class(self, identity, payload, expected, key):
        def apply():
            self._permission("admin.publish")
            row = self._global_get(AssetClass, identity, lock=True)
            self._version(row.version, expected)
            self._core_check(row.status == "DRAFT", "ASSET_PUBLISHED_CLASS_FROZEN")
            profile = self._asset_pinned_profile(row)
            authors = {row.created_by, *(item.created_by for item in self._core_definitions(row.id))}
            self._sod(profile, "author_cannot_publish", *authors)
            self._core_check(self.actor_id not in authors, "ASSET_INDEPENDENT_CLASS_PUBLISH_REQUIRED", 403)
            row.status, row.published_by, row.published_at = "PUBLISHED", self.actor_id, utc_now()
            return self._record(row, "CLASS_PUBLISHED", payload.reason, changed=True)

        return self._global_write("class.publish", payload, key, apply, identity, expected)

    def _core_candidate(self, workspace, identity, *, editable=False, lock=False):
        row = self._get(AssetCandidate, workspace, identity, lock=lock)
        if editable:
            self._core_check(row.status in {"DRAFT", "SUBMITTED"}, "ASSET_CANDIDATE_FROZEN")
        return row

    def _core_uniqueness(self, workspace, candidate, profile, exclude_asset_id=None):
        policy = self._core_policy(profile).get("code_policy", {})
        code_scope = policy.get("uniqueness_scope", "WORKSPACE")
        statement = select(AssetEquipment).where(AssetEquipment.tenant_id == self.tenant_id)
        if code_scope == "WORKSPACE":
            statement = statement.where(AssetEquipment.project_workspace_id == workspace)
        if exclude_asset_id:
            statement = statement.where(AssetEquipment.id != exclude_asset_id)
        existing = list(self.db.scalars(statement))
        key = self._core_code(candidate.asset_code, profile)
        self._core_check(
            not any(self._core_code(row.asset_code, profile) == key for row in existing), "ASSET_CODE_ALREADY_ACTIVE"
        )
        serial_policy = policy.get("serial_uniqueness", "WORKSPACE")
        if candidate.serial_number and serial_policy != "ALLOW":
            statement = select(AssetEquipment).where(
                AssetEquipment.tenant_id == self.tenant_id, AssetEquipment.serial_number.is_not(None)
            )
            if serial_policy == "WORKSPACE":
                statement = statement.where(AssetEquipment.project_workspace_id == workspace)
            if exclude_asset_id:
                statement = statement.where(AssetEquipment.id != exclude_asset_id)
            existing = list(self.db.scalars(statement))
            key = self._core_code(candidate.serial_number, profile)
            self._core_check(
                not any(self._core_code(row.serial_number, profile) == key for row in existing),
                "ASSET_SERIAL_ALREADY_ACTIVE",
            )

    def core_create_candidate(self, workspace, payload, key, expected=0):
        def apply():
            _, profile = self._ready(
                workspace, "asset.revise" if payload.successor_of_asset_id else "candidate.prepare"
            )
            self._core_class(payload.asset_class_id)
            location = self._core_location(workspace, payload.functional_location_id)
            self._core_location_target(workspace, location, payload)
            self._core_hierarchy(
                workspace, AssetEquipment, payload.successor_of_asset_id, payload.parent_asset_id, "parent_asset_id"
            )
            values = payload.model_dump(mode="json", exclude={"reason"})
            values["code_key"] = self._core_code(payload.asset_code, profile)
            values["document_references"] = self._docs(workspace, payload.document_references)
            row = AssetCandidate(**self._new(workspace, profile, **values))
            if payload.successor_of_asset_id:
                existing = self._get(AssetEquipment, workspace, payload.successor_of_asset_id, lock=True)
                self._version(existing.version, expected)
                self._core_check(existing.asset_code == payload.asset_code, "ASSET_SUCCESSOR_STABLE_CODE_REQUIRED", 422)
                self._core_check(
                    payload.supersedes_candidate_id == existing.activated_candidate_id,
                    "ASSET_SUCCESSOR_CURRENT_CANDIDATE_REQUIRED",
                    422,
                )
            elif payload.supersedes_candidate_id:
                previous = self._core_candidate(workspace, payload.supersedes_candidate_id)
                self._version(previous.version, expected)
                self._core_check(
                    previous.status != "ACTIVATED" and previous.asset_code == payload.asset_code,
                    "ASSET_CANDIDATE_SUCCESSOR_MISMATCH",
                    422,
                )
            else:
                self._version(0, expected)
            self._core_uniqueness(workspace, row, profile, payload.successor_of_asset_id)
            lineage = self._validate_candidate_lineage(workspace, row, None)
            self._core_check(readiness_state(lineage["checks"]) == "READY", "ASSET_CANDIDATE_LINEAGE_NOT_READY")
            row.source_snapshot = lineage["snapshot"]
            self.db.add(row)
            return self._record(row, "CANDIDATE_CREATED", payload.reason)

        return self._write("candidate.create", workspace, payload, key, apply, expected=expected)

    def core_candidate_action(self, workspace, identity, payload, expected, key):
        def apply():
            _, profile = self._ready(workspace, "candidate.prepare")
            row = self._core_candidate(workspace, identity, editable=True, lock=True)
            self._version(row.version, expected)
            if payload.action == "submit":
                self._core_check(row.status == "DRAFT", "ASSET_CANDIDATE_TRANSITION_INVALID")
                row.status, row.submitted_by, row.submitted_at = "SUBMITTED", self.actor_id, utc_now()
            else:
                self._core_check(row.status == "SUBMITTED", "ASSET_CANDIDATE_TRANSITION_INVALID")
                self._sod(profile, "definition_author_cannot_approve", row.created_by, row.submitted_by)
                self._core_check(
                    self.actor_id not in {row.created_by, row.submitted_by},
                    "ASSET_INDEPENDENT_CANDIDATE_VALIDATION_REQUIRED",
                    403,
                )
                self._core_class(row.asset_class_id)
                self._core_location(workspace, row.functional_location_id)
                lineage = self._validate_candidate_lineage(workspace, row, None)
                self._core_check(readiness_state(lineage["checks"]) == "READY", "ASSET_CANDIDATE_LINEAGE_NOT_READY")
                row.source_snapshot = lineage["snapshot"]
                row.status, row.validated_by, row.validated_at = "VALIDATED", self.actor_id, utc_now()
            return self._record(row, "CANDIDATE_" + row.status, payload.reason, changed=True)

        return self._write("candidate.action", workspace, payload, key, apply, identity, expected)

    def core_map_source(self, workspace, payload, key, expected=0):
        def apply():
            self._version(0, expected)
            _, profile = self._ready(workspace, "candidate.prepare")
            candidate = self._core_candidate(workspace, payload.candidate_id, editable=True)
            pin = payload.source_reference.model_dump(mode="json")
            self._core_check(pin in candidate.source_references, "ASSET_MAPPING_MUST_PIN_CANDIDATE_SOURCE", 422)
            self._core_check(
                source_relationship_allowed(payload.relationship, pin["source_type"]),
                "ASSET_SOURCE_MAPPING_RELATIONSHIP_MISMATCH",
                422,
            )
            self._source(workspace, payload.source_reference)
            row = AssetSourceMapping(
                **self._new(
                    workspace,
                    profile,
                    candidate_id=candidate.id,
                    asset_id=candidate.successor_of_asset_id,
                    mapping_code=payload.mapping_code,
                    relationship=payload.relationship,
                    source_type=pin["source_type"],
                    source_id=pin["source_id"],
                    source_version=pin["source_version"],
                    pinned_source_hash=pin["source_hash"],
                    source_reference=pin,
                    document_references=self._docs(workspace, payload.document_references),
                )
            )
            self.db.add(row)
            return self._record(row, "SOURCE_EXPLICITLY_MAPPED", payload.reason)

        return self._write("source.map", workspace, payload, key, apply, expected=expected)

    def _core_values(self, workspace, data_id):
        return list(
            self.db.scalars(
                self._scoped(AssetAttributeValue, workspace)
                .where(AssetAttributeValue.technical_data_id == data_id)
                .order_by(AssetAttributeValue.id)
            )
        )

    def _core_adopted_values(self, workspace, candidate_id):
        rows = list(
            self.db.scalars(
                self._scoped(AssetTechnicalData, workspace)
                .where(AssetTechnicalData.candidate_id == candidate_id, AssetTechnicalData.status == "ADOPTED")
                .order_by(AssetTechnicalData.id)
            )
        )
        result = {}
        for row in rows:
            for value in self._core_values(workspace, row.id):
                result[value.attribute_code] = {
                    "technical_data_id": row.id,
                    "technical_hash": row.source_hash,
                    "value_id": value.id,
                    "value_hash": value.source_hash,
                    **deepcopy(value.value_json),
                    "unit_code": value.unit_code,
                    "effective_date": value.effective_date.isoformat() if value.effective_date else None,
                    "data_type": value.data_type,
                }
        # An explicit independent conflict decision controls conflicting adopted streams.
        resolutions = self.db.scalars(
            self._scoped(AssetDataConflict, workspace)
            .where(AssetDataConflict.candidate_id == candidate_id, AssetDataConflict.status == "RESOLVED")
            .order_by(AssetDataConflict.id)
        )
        for conflict in resolutions:
            current = result.get(conflict.attribute_code)
            if current is not None and current["technical_data_id"] not in {
                conflict.proposed_data_id,
                conflict.existing_data_id,
            }:
                continue
            selected_id = (
                conflict.proposed_data_id if conflict.resolution == "ADOPT_PROPOSED" else conflict.existing_data_id
            )
            data = self._get(AssetTechnicalData, workspace, selected_id)
            if data.status != "ADOPTED":
                continue
            value = next(
                (
                    item
                    for item in self._core_values(workspace, selected_id)
                    if item.attribute_code == conflict.attribute_code
                ),
                None,
            )
            if value:
                result[value.attribute_code] = {
                    "technical_data_id": data.id,
                    "technical_hash": data.source_hash,
                    "value_id": value.id,
                    "value_hash": value.source_hash,
                    **deepcopy(value.value_json),
                    "unit_code": value.unit_code,
                    "effective_date": value.effective_date.isoformat() if value.effective_date else None,
                    "data_type": value.data_type,
                }
        return result

    def _core_detect_conflicts(self, workspace, candidate_id, proposed_data_id, proposed_values, profile, reason):
        """Recheck while the workspace command lock is held, including late adoption races."""
        existing = self._core_adopted_values(workspace, candidate_id)
        conflicts = []
        for code, proposed in proposed_values.items():
            old = existing.get(code)
            if old is None or old["technical_data_id"] == proposed_data_id:
                continue
            if {"value": old["value"], "unit_code": old["unit_code"]} == proposed:
                continue
            conflict = self.db.scalar(
                self._scoped(AssetDataConflict, workspace).where(
                    AssetDataConflict.candidate_id == candidate_id,
                    AssetDataConflict.proposed_data_id == proposed_data_id,
                    AssetDataConflict.existing_data_id == old["technical_data_id"],
                    AssetDataConflict.attribute_code == code,
                )
            )
            if conflict is None:
                conflict = AssetDataConflict(
                    **self._new(
                        workspace,
                        profile,
                        candidate_id=candidate_id,
                        attribute_code=code,
                        proposed_data_id=proposed_data_id,
                        existing_data_id=old["technical_data_id"],
                        competing_values={"existing": old, "proposed": proposed},
                    )
                )
                self.db.add(conflict)
                self._record(conflict, "TECHNICAL_CONFLICT_IDENTIFIED", reason)
            conflicts.append(conflict)
        return conflicts

    def core_propose_technical(self, workspace, payload, key, expected=0):
        def apply():
            _, profile = self._ready(workspace, "technical.prepare")
            candidate = self._core_candidate(workspace, payload.candidate_id, editable=True)
            definitions = {row.attribute_code: row for row in self._core_definitions(candidate.asset_class_id)}
            if payload.source_reference:
                self._core_check(
                    payload.source_reference.model_dump(mode="json") in candidate.source_references,
                    "ASSET_TECHNICAL_SOURCE_MUST_MATCH_CANDIDATE",
                    422,
                )
                self._source(workspace, payload.source_reference)
            if payload.supersedes_id:
                prior = self._get(AssetTechnicalData, workspace, payload.supersedes_id)
                self._version(prior.version, expected)
                self._core_check(prior.candidate_id == candidate.id, "ASSET_TECHNICAL_SUCCESSOR_SUBJECT_MISMATCH", 422)
            else:
                self._version(0, expected)
            row = AssetTechnicalData(
                **self._new(
                    workspace,
                    profile,
                    candidate_id=candidate.id,
                    data_code=payload.data_code,
                    source_reference=payload.source_reference.model_dump(mode="json")
                    if payload.source_reference
                    else None,
                    document_references=self._docs(workspace, payload.document_references),
                    supersedes_id=payload.supersedes_id,
                )
            )
            self.db.add(row)
            self.db.flush()
            proposed_values = {}
            for item in payload.attributes:
                definition = definitions.get(item.attribute_code)
                self._core_check(definition is not None, "ASSET_ATTRIBUTE_NOT_DEFINED_FOR_CLASS", 422)
                try:
                    validated = validated_attribute(self._out(definition), item.value, item.unit_code)
                except ValueError as error:
                    self._error(422, str(error))
                if definition.data_type == "REFERENCE":
                    self._source(workspace, validated["value"])
                elif definition.data_type == "DOCUMENT_REFERENCE":
                    validated["value"] = self._docs(workspace, [validated["value"]])[0]
                elif definition.data_type == "UNIT_NUMERIC":
                    self._unit(workspace, item.unit_code)
                attribute = AssetAttributeValue(
                    **self._new(
                        workspace,
                        profile,
                        technical_data_id=row.id,
                        attribute_definition_id=definition.id,
                        attribute_code=item.attribute_code,
                        data_type=definition.data_type,
                        value_json=validated,
                        unit_code=item.unit_code,
                        effective_date=item.effective_date,
                    )
                )
                self.db.add(attribute)
                self._record(attribute, "ATTRIBUTE_VALUE_PROPOSED", payload.reason)
                proposed_values[item.attribute_code] = validated | {"unit_code": item.unit_code}
            self._core_detect_conflicts(workspace, candidate.id, row.id, proposed_values, profile, payload.reason)
            return self._record(row, "TECHNICAL_DATA_PROPOSED", payload.reason)

        return self._write("technical.propose", workspace, payload, key, apply, expected=expected)

    def core_adopt_technical(self, workspace, identity, payload, expected, key):
        def apply():
            _, profile = self._ready(workspace, "technical.adopt")
            row = self._get(AssetTechnicalData, workspace, identity, lock=True)
            self._version(row.version, expected)
            self._core_candidate(workspace, row.candidate_id, editable=True)
            self._core_check(row.status == "PROPOSED", "ASSET_TECHNICAL_ADOPTION_TRANSITION_INVALID")
            self._sod(profile, "technical_preparer_cannot_adopt", row.created_by)
            self._core_check(self.actor_id != row.created_by, "ASSET_INDEPENDENT_TECHNICAL_ADOPTION_REQUIRED", 403)
            proposed = {
                value.attribute_code: deepcopy(value.value_json) | {"unit_code": value.unit_code}
                for value in self._core_values(workspace, row.id)
            }
            self._core_detect_conflicts(workspace, row.candidate_id, row.id, proposed, profile, payload.reason)
            conflicts = list(
                self.db.scalars(
                    self._scoped(AssetDataConflict, workspace).where(AssetDataConflict.proposed_data_id == row.id)
                )
            )
            unresolved = [item.id for item in conflicts if item.status != "RESOLVED"]
            if unresolved:
                # Persist the newly discovered conflict; no technical fact is adopted.
                return self._record(row, "TECHNICAL_ADOPTION_REQUIRES_CONFLICT_REVIEW", payload.reason) | {
                    "adoption_state": "CONFLICT_REVIEW_REQUIRED",
                    "conflict_ids": unresolved,
                }
            if row.source_reference:
                self._source(workspace, row.source_reference)
            self._docs(workspace, row.document_references)
            row.status, row.adopted_by, row.adopted_at = "ADOPTED", self.actor_id, utc_now()
            return self._record(row, "TECHNICAL_DATA_EXPLICITLY_ADOPTED", payload.reason, changed=True)

        return self._write("technical.adopt", workspace, payload, key, apply, identity, expected)

    def core_resolve_conflict(self, workspace, identity, payload, expected, key):
        def apply():
            _, profile = self._ready(workspace, "conflict.resolve")
            row = self._get(AssetDataConflict, workspace, identity, lock=True)
            self._version(row.version, expected)
            self._core_candidate(workspace, row.candidate_id, editable=True)
            self._core_check(row.status == "OPEN", "ASSET_CONFLICT_ALREADY_RESOLVED")
            proposed = self._get(AssetTechnicalData, workspace, row.proposed_data_id)
            existing = self._get(AssetTechnicalData, workspace, row.existing_data_id)
            self._sod(profile, "conflict_preparer_cannot_resolve", proposed.created_by, existing.created_by)
            self._core_check(
                self.actor_id not in {proposed.created_by, existing.created_by},
                "ASSET_INDEPENDENT_CONFLICT_RESOLUTION_REQUIRED",
                403,
            )
            row.status, row.resolution = "RESOLVED", payload.resolution
            row.resolved_by, row.resolved_at, row.resolution_reason = self.actor_id, utc_now(), payload.reason
            return self._record(row, "TECHNICAL_CONFLICT_RESOLVED", payload.reason, changed=True)

        return self._write("conflict.resolve", workspace, payload, key, apply, identity, expected)

    def core_assess_criticality(self, workspace, payload, key, expected=0):
        def apply():
            _, profile = self._ready(workspace, "criticality.prepare")
            candidate = self._core_candidate(workspace, payload.candidate_id, editable=True)
            configuration = self._core_policy(profile).get("criticality", {})
            scores = {item.criterion_code: item.score for item in payload.scores}
            try:
                result, band = weighted_criticality(configuration, scores)
            except (ValueError, KeyError, InvalidOperation) as error:
                self._error(422, str(error))
            if payload.supersedes_id:
                prior = self._get(AssetCriticalityAssessment, workspace, payload.supersedes_id)
                self._version(prior.version, expected)
                self._core_check(
                    prior.candidate_id == candidate.id, "ASSET_CRITICALITY_SUCCESSOR_SUBJECT_MISMATCH", 422
                )
            else:
                self._version(0, expected)
            row = AssetCriticalityAssessment(
                **self._new(
                    workspace,
                    profile,
                    candidate_id=candidate.id,
                    assessment_code=payload.assessment_code,
                    criteria_snapshot=deepcopy(configuration),
                    scores=_json(scores),
                    weighted_score=result,
                    band=band,
                    document_references=self._docs(workspace, payload.document_references),
                    supersedes_id=payload.supersedes_id,
                )
            )
            self.db.add(row)
            return self._record(row, "CRITICALITY_ASSESSED", payload.reason)

        return self._write("criticality.assess", workspace, payload, key, apply, expected=expected)

    def core_approve_criticality(self, workspace, identity, payload, expected, key):
        def apply():
            _, profile = self._ready(workspace, "criticality.approve")
            row = self._get(AssetCriticalityAssessment, workspace, identity, lock=True)
            self._version(row.version, expected)
            self._core_candidate(workspace, row.candidate_id, editable=True)
            self._core_check(row.status == "DRAFT", "ASSET_CRITICALITY_APPROVAL_TRANSITION_INVALID")
            self._sod(profile, "criticality_preparer_cannot_approve", row.created_by)
            self._core_check(self.actor_id != row.created_by, "ASSET_INDEPENDENT_CRITICALITY_APPROVAL_REQUIRED", 403)
            score, band = weighted_criticality(row.criteria_snapshot, row.scores)
            self._core_check(score == row.weighted_score and band == row.band, "ASSET_CRITICALITY_CALCULATION_MISMATCH")
            self._docs(workspace, row.document_references)
            row.status, row.approved_by, row.approved_at = "APPROVED", self.actor_id, utc_now()
            return self._record(row, "CRITICALITY_APPROVED", payload.reason, changed=True)

        return self._write("criticality.approve", workspace, payload, key, apply, identity, expected)

    def _core_technical_snapshot(self, workspace, candidate):
        values = self._core_adopted_values(workspace, candidate.id)
        conflicts = list(
            self.db.scalars(
                self._scoped(AssetDataConflict, workspace)
                .where(AssetDataConflict.candidate_id == candidate.id)
                .order_by(AssetDataConflict.id)
            )
        )
        criticalities = list(
            self.db.scalars(
                self._scoped(AssetCriticalityAssessment, workspace)
                .where(
                    AssetCriticalityAssessment.candidate_id == candidate.id,
                    AssetCriticalityAssessment.status == "APPROVED",
                )
                .order_by(AssetCriticalityAssessment.id)
            )
        )
        superseded = {row.supersedes_id for row in criticalities if row.supersedes_id}
        current = [row for row in criticalities if row.id not in superseded]
        return {
            "attributes": values,
            "conflicts": [self._out(row) for row in conflicts],
            "criticality": self._out(current[0]) if len(current) == 1 else None,
            "criticality_ambiguous": len(current) > 1,
        }

    def _evaluate_asset_readiness(self, workspace, candidate_id, as_of=None):
        _, profile = self._ready(workspace, "read")
        candidate = self._core_candidate(workspace, candidate_id)
        at = instant(as_of)
        self._core_check(at <= utc_now(), "ASSET_FUTURE_READINESS_FORBIDDEN", 422)
        checks, snapshot = (
            [],
            {"candidate": self._out(candidate), "profile": {"id": profile.id, "source_hash": profile.content_hash}},
        )

        def add(code, ready, detail, references=None):
            checks.append(
                {
                    "code": code,
                    "state": "READY" if ready else "NOT_READY",
                    "detail": detail,
                    "references": references or [],
                }
            )

        add(
            "CANDIDATE_VALIDATED",
            candidate.status in {"VALIDATED", "ACTIVATED"}
            and candidate.validated_at is not None
            and candidate.validated_at <= at,
            "Owner candidate must be independently validated at the assessment instant",
        )
        add(
            "CANDIDATE_OBSERVED",
            candidate.created_at <= at and candidate.updated_at <= at,
            "No future candidate facts may enter a historical assessment",
        )
        try:
            asset_class = self._core_class(candidate.asset_class_id)
            snapshot["class"] = self._out(asset_class)
            snapshot["class_attributes"] = [self._out(row) for row in self._core_definitions(asset_class.id)]
            add(
                "CLASS_PUBLISHED",
                asset_class.published_at is not None and asset_class.published_at <= at,
                "Published, independently governed class is required",
            )
            location = self._core_location(workspace, candidate.functional_location_id, at)
            self._core_location_target(workspace, location, candidate, at)
            snapshot["location"] = self._out(location)
            snapshot["location_sources"] = self._core_location_sources(workspace, location, at)
            snapshot["location_version"] = self._out(
                self._get(FunctionalLocationVersion, workspace, location.current_version_id)
            )
            add("LOCATION_APPROVED", True, "Approved effective functional location is resolved")
        except HTTPException as error:
            checks.append(
                {
                    "code": "CLASS_LOCATION_REFERENCE",
                    "state": "BROKEN_REFERENCE" if error.status_code == 404 else "NOT_READY",
                    "detail": str(error.detail),
                    "references": [],
                }
            )
        lineage = self._validate_candidate_lineage(workspace, candidate, at)
        checks.extend(lineage["checks"])
        snapshot["lineage"] = lineage["snapshot"]
        mappings = list(
            self.db.scalars(
                self._scoped(AssetSourceMapping, workspace)
                .where(AssetSourceMapping.candidate_id == candidate.id)
                .order_by(AssetSourceMapping.id)
            )
        )
        snapshot["source_mappings"] = [self._out(row) for row in mappings]
        required_mappings = set(self._core_policy(profile).get("required_source_mappings", []))
        add(
            "MANDATORY_SOURCE_MAPPINGS",
            required_mappings.issubset({row.relationship for row in mappings}),
            "Required engineering and procurement relationships must be explicitly mapped",
            [{"missing_relationships": sorted(required_mappings - {row.relationship for row in mappings})}],
        )
        for mapping in mappings:
            try:
                self._core_check(
                    source_relationship_allowed(mapping.relationship, mapping.source_type),
                    "ASSET_SOURCE_MAPPING_RELATIONSHIP_MISMATCH",
                    422,
                )
                self._source(workspace, mapping.source_reference, as_of=at)
                self._docs(workspace, mapping.document_references, as_of=at)
                add(
                    "SOURCE_MAPPING_" + str(mapping.id),
                    mapping.created_at <= at,
                    "Exact mapped native source remains current",
                )
            except HTTPException as error:
                checks.append(
                    {
                        "code": "SOURCE_MAPPING_" + str(mapping.id),
                        "state": "STALE" if error.status_code != 404 else "BROKEN_REFERENCE",
                        "detail": str(error.detail),
                        "references": [mapping.source_reference],
                    }
                )
        technical = self._core_technical_snapshot(workspace, candidate)
        snapshot["technical"] = technical
        required = {row.attribute_code for row in self._core_definitions(candidate.asset_class_id) if row.required}
        required.update(self._core_policy(profile).get("required_attribute_codes", []))
        add(
            "MANDATORY_ATTRIBUTES",
            required.issubset(technical["attributes"]),
            "Required class values must have explicit owner adoption",
            [{"missing_attribute_codes": sorted(required - set(technical["attributes"]))}],
        )
        add(
            "TECHNICAL_CONFLICTS",
            not any(row["status"] == "OPEN" for row in technical["conflicts"]),
            "Unresolved technical conflicts block activation",
        )
        criticality = technical["criticality"]
        add(
            "CRITICALITY_APPROVED",
            not self._core_policy(profile).get("criticality_required", True)
            or (
                criticality is not None
                and not technical["criticality_ambiguous"]
                and instant(criticality["approved_at"]) <= at
            ),
            "One independently approved criticality assessment is required",
        )
        if criticality:
            add(
                "CRITICALITY_CURRENT_RUBRIC",
                criticality["criteria_snapshot"] == self._core_policy(profile).get("criticality"),
                "Approved criticality must use the current configured rubric",
            )
            try:
                self._docs(workspace, criticality["document_references"], as_of=at)
            except HTTPException as error:
                checks.append(
                    {
                        "code": "CRITICALITY_DOCUMENTS",
                        "state": "STALE" if error.status_code != 404 else "BROKEN_REFERENCE",
                        "detail": str(error.detail),
                        "references": criticality["document_references"],
                    }
                )
        for code, value in technical["attributes"].items():
            row = self._get(AssetTechnicalData, workspace, value["technical_data_id"])
            add(
                "TECHNICAL_OBSERVED_" + code,
                row.adopted_at is not None and row.adopted_at <= at and row.updated_at <= at,
                "Adopted technical fact must exist at assessment time",
            )
            add(
                "ATTRIBUTE_EFFECTIVE_" + code,
                value.get("effective_date") is None or date.fromisoformat(value["effective_date"]) <= at.date(),
                "Adopted attribute must be effective at the assessment instant",
            )
            try:
                if value["data_type"] == "REFERENCE":
                    self._source(workspace, value["value"], as_of=at)
                elif value["data_type"] == "DOCUMENT_REFERENCE":
                    self._docs(workspace, [value["value"]], as_of=at)
                elif value["data_type"] == "UNIT_NUMERIC":
                    self._unit(workspace, value["unit_code"])
            except HTTPException as error:
                checks.append(
                    {
                        "code": "ATTRIBUTE_REFERENCE_" + code,
                        "state": "STALE" if error.status_code != 404 else "BROKEN_REFERENCE",
                        "detail": str(error.detail),
                        "references": [value],
                    }
                )
            if row.source_reference:
                try:
                    self._source(workspace, row.source_reference, as_of=at)
                except HTTPException as error:
                    checks.append(
                        {
                            "code": "TECHNICAL_SOURCE_" + code,
                            "state": "STALE" if error.status_code != 404 else "BROKEN_REFERENCE",
                            "detail": str(error.detail),
                            "references": [row.source_reference],
                        }
                    )
            try:
                self._docs(workspace, row.document_references, as_of=at)
            except HTTPException as error:
                checks.append(
                    {
                        "code": "TECHNICAL_DOCUMENT_" + code,
                        "state": "STALE" if error.status_code != 404 else "BROKEN_REFERENCE",
                        "detail": str(error.detail),
                        "references": row.document_references,
                    }
                )
        required_fields = self._core_policy(profile).get("candidate_required_fields", [])
        add(
            "MANDATORY_IDENTITY_FIELDS",
            all(bool(getattr(candidate, field, None)) for field in required_fields),
            "Profile-mandated owner identity fields must be populated",
        )
        for field in ("manufacturer", "model", "serial"):
            if self._core_policy(profile).get(field + "_required", False):
                add(
                    "MANDATORY_" + field.upper(),
                    bool(getattr(candidate, "serial_number" if field == "serial" else field)),
                    "Published profile mandates this owner identity field",
                )
        try:
            self._core_uniqueness(
                workspace, candidate, profile, candidate.successor_of_asset_id or candidate.activated_asset_id
            )
            add("IDENTITY_UNIQUENESS", True, "Asset code and serial number comply with configured uniqueness")
            self._docs(workspace, candidate.document_references, as_of=at)
            add("CANDIDATE_DOCUMENTS", True, "Candidate CDE pins remain exact and eligible")
        except HTTPException as error:
            checks.append(
                {
                    "code": "IDENTITY_DOCUMENT_REFERENCES",
                    "state": "STALE" if error.status_code != 404 else "BROKEN_REFERENCE",
                    "detail": str(error.detail),
                    "references": [],
                }
            )
        subject = self._foundation_subject(workspace, "CANDIDATE", candidate.id, at)
        foundation = self._foundation_readiness(workspace, subject, "ASSET", at)
        checks.extend(foundation["checks"])
        snapshot["foundation"] = foundation["snapshot"]
        evidence = _hash(
            {
                "stage": "ASSET",
                "subject_id": candidate.id,
                "subject_version": candidate.version,
                "subject_hash": candidate.source_hash,
                "checks": checks,
                "source_snapshot": snapshot,
            }
        )
        return {
            "stage": "ASSET",
            "subject_id": candidate.id,
            "subject_version": candidate.version,
            "subject_hash": candidate.source_hash or asset_hash(candidate),
            "observed_at": iso(at),
            "state": readiness_state(checks),
            "checks": checks,
            "source_snapshot": _json(snapshot),
            "evidence_hash": evidence,
        }

    def core_activate_asset(self, workspace, identity, payload, expected, key):
        def apply():
            _, profile = self._ready(workspace, "asset.activate")
            candidate = self._core_candidate(workspace, identity, lock=True)
            self._version(candidate.version, expected)
            self._core_check(candidate.status == "VALIDATED", "ASSET_EXPLICIT_VALIDATED_CANDIDATE_REQUIRED")
            self._core_check(
                instant(payload.effective_at) <= utc_now(), "ASSET_ACTIVATION_FUTURE_EFFECTIVITY_NOT_ALLOWED", 422
            )
            self._sod(profile, "candidate_preparer_cannot_activate", candidate.created_by, candidate.submitted_by)
            self._core_check(
                self.actor_id not in {candidate.created_by, candidate.submitted_by},
                "ASSET_INDEPENDENT_ACTIVATION_REQUIRED",
                403,
            )
            assessment = self._require_assessment(workspace, payload.assessment_id, "ASSET", candidate.id)
            readiness = self._evaluate_asset_readiness(workspace, candidate.id)
            self._core_check(readiness["state"] == "READY", "ASSET_CURRENT_READY_ASSESSMENT_REQUIRED")
            self._core_check(
                instant(payload.effective_at) >= candidate.validated_at
                and instant(payload.effective_at) >= assessment.created_at,
                "ASSET_ACTIVATION_CANNOT_BACKDATE_APPROVAL",
                422,
            )
            self._core_uniqueness(workspace, candidate, profile, candidate.successor_of_asset_id)
            self._core_hierarchy(
                workspace, AssetEquipment, candidate.successor_of_asset_id, candidate.parent_asset_id, "parent_asset_id"
            )
            fields = {
                name: getattr(candidate, name)
                for name in (
                    "asset_code",
                    "code_key",
                    "title",
                    "asset_class_id",
                    "functional_location_id",
                    "parent_asset_id",
                    "manufacturer",
                    "model",
                    "serial_number",
                )
            }
            fields.update(
                asset_type=readiness["source_snapshot"]["class"]["asset_type"],
                serial_key=self._core_code(candidate.serial_number, profile) if candidate.serial_number else None,
                activated_candidate_id=candidate.id,
                activated_by=self.actor_id,
                activated_at=utc_now(),
            )
            if candidate.successor_of_asset_id:
                asset = self._get(AssetEquipment, workspace, candidate.successor_of_asset_id, lock=True)
                self._core_check(
                    asset.activated_candidate_id == candidate.supersedes_candidate_id, "ASSET_SUCCESSOR_STALE"
                )
                previous = self._get(AssetVersion, workspace, asset.current_version_id)
                revision, supersedes_id = previous.revision + 1, previous.id
            else:
                asset = AssetEquipment(**self._new(workspace, profile, **fields))
                self.db.add(asset)
                self.db.flush()
                revision, supersedes_id = 1, None
            source_snapshot = deepcopy(readiness["source_snapshot"])
            source_snapshot["adopted_candidate_id"] = candidate.id
            source_snapshot["adopted_foundation"] = deepcopy(source_snapshot.get("foundation", {}))
            version = AssetVersion(
                **self._new(
                    workspace,
                    profile,
                    asset_id=asset.id,
                    candidate_id=candidate.id,
                    revision=revision,
                    effective_at=instant(payload.effective_at),
                    approved_by=self.actor_id,
                    class_snapshot={
                        "class": source_snapshot["class"],
                        "attributes": source_snapshot["class_attributes"],
                    },
                    technical_snapshot=source_snapshot["technical"],
                    source_snapshot=source_snapshot,
                    identity_snapshot=_json(fields),
                    assessment_reference={
                        "id": assessment.id,
                        "version": assessment.version,
                        "source_hash": assessment.source_hash,
                    },
                    supersedes_id=supersedes_id,
                )
            )
            self.db.add(version)
            self._record(version, "ASSET_VERSION_ACTIVATED", payload.reason)
            for name, value in fields.items():
                setattr(asset, name, value)
            asset.current_version_id = version.id
            result = self._record(
                asset,
                "ASSET_REVISED" if supersedes_id else "ASSET_ACTIVATED",
                payload.reason,
                changed=bool(supersedes_id),
            )
            candidate.status, candidate.activated_asset_id = "ACTIVATED", asset.id
            self._record(candidate, "CANDIDATE_EXPLICITLY_ACTIVATED", payload.reason, changed=True)
            return result | {"asset_version_id": version.id}

        return self._write("asset.activate", workspace, payload, key, apply, identity, expected)

    def _asset_operations_snapshot(self, workspace, asset_id):
        self._ready(workspace, "read")
        asset = self._get(AssetEquipment, workspace, asset_id)
        version = self._get(AssetVersion, workspace, asset.current_version_id)
        self._core_check(asset.status == "ACTIVE", "ASSET_ACTIVE_EQUIPMENT_REQUIRED")
        self._core_check(
            version.asset_id == asset.id and version.candidate_id == asset.activated_candidate_id,
            "ASSET_CURRENT_VERSION_SUBJECT_MISMATCH",
        )
        location = self._core_location(workspace, asset.functional_location_id)
        location_version = self._get(FunctionalLocationVersion, workspace, location.current_version_id)
        candidate = self._core_candidate(workspace, asset.activated_candidate_id)
        live_technical = self._core_technical_snapshot(workspace, candidate)
        self._core_check(live_technical == version.technical_snapshot, "ASSET_FROZEN_TECHNICAL_SNAPSHOT_MISMATCH")
        return {
            "equipment": self._out(asset),
            "current_version": self._out(version),
            "location": self._out(location),
            "location_version": self._out(location_version),
            "location_sources": self._core_location_sources(workspace, location),
            "class": deepcopy(version.class_snapshot),
            "criticality": deepcopy(version.technical_snapshot.get("criticality")),
            "technical": deepcopy(version.technical_snapshot),
        }
