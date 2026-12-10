"""Independent operational decisions and generic, version-pinned CMMS preparation.

No CMMS connector or maintenance execution lives here. A generated export never
means import success; only an evidenced external adoption decision records that.
"""

import json
import re
from copy import deepcopy
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from hashlib import sha256

from fastapi import HTTPException
from sqlalchemy import select

from app.core.time import utc_now
from app.modules.asset_information.base_models import asset_hash
from app.modules.asset_information.operations_models import (
    AssetReadinessAssessment,
    CMMSActivationDecision,
    CMMSExportArtifact,
    CMMSFieldMapping,
    CMMSHandoverPackage,
    CMMSHandoverReadinessAssessment,
    CMMSHandoverValidation,
    CMMSIntegrationProfile,
    OperationsAcceptance,
    OperationsAcceptancePreparation,
    OperationsReadinessAssessment,
)
from app.modules.basic_data.service import _hash
from app.modules.systems_completion.readiness import STAGES as COMPLETION_STAGES
from app.modules.systems_completion.readiness import CompletionReadinessMixin

OPERATIONS_COLLECTIONS = {
    "asset-readiness-assessments": AssetReadinessAssessment,
    "operations-readiness-assessments": OperationsReadinessAssessment,
    "cmms-readiness-assessments": CMMSHandoverReadinessAssessment,
    "operations-acceptances": OperationsAcceptance,
    "operations-acceptance-preparations": OperationsAcceptancePreparation,
    "cmms-packages": CMMSHandoverPackage,
    "cmms-validations": CMMSHandoverValidation,
    "cmms-export-artifacts": CMMSExportArtifact,
    "cmms-activation-decisions": CMMSActivationDecision,
}
CMMS_SOURCE_MODELS = {
    "OPERATIONS_ACCEPTANCE": OperationsAcceptance,
    "CMMS_HANDOVER_PACKAGE": CMMSHandoverPackage,
    "CMMS_ACTIVATION_DECISION": CMMSActivationDecision,
}
ASSESSMENTS = {
    "ASSET": (AssetReadinessAssessment, "candidate_id"),
    "OPERATIONS": (OperationsReadinessAssessment, "asset_id"),
    "CMMS": (CMMSHandoverReadinessAssessment, "package_id"),
}
FOUNDATION_CHECKS = (
    "O_M_MANUAL",
    "AS_BUILT",
    "WARRANTY",
    "SPARES",
    "MAINTENANCE",
    "OPERATING_PROCEDURES",
    "TRAINING",
    "STAFFING",
)
TERMINAL_PACKAGES = {"EXPORTED", "ADOPTED", "REJECTED", "SUPERSEDED"}


def naive(value):
    return value.astimezone(UTC).replace(tzinfo=None) if value.tzinfo else value


def readiness_state(checks):
    """Missing or unknown checks fail closed; stale/broken evidence is explicit."""
    states = {check.get("state", "NOT_READY") for check in checks}
    if not states:
        return "NOT_READY"
    for state in ("BROKEN_REFERENCE", "STALE"):
        if state in states:
            return state
    if states == {"READY"}:
        return "READY"
    return "PARTIALLY_READY" if "READY" in states else "NOT_READY"


def check(code, ready, detail, *, state=None, references=None):
    return {
        "code": code,
        "state": state or ("READY" if ready else "NOT_READY"),
        "detail": detail,
        "references": references or [],
    }


def assessment_envelope(stage, subject_id, version, subject_hash, checks, snapshot, observed_at=None):
    evidence = {
        "stage": stage,
        "subject_id": subject_id,
        "subject_version": version,
        "subject_hash": subject_hash,
        "checks": checks,
        "source_snapshot": snapshot,
    }
    return {
        **evidence,
        "observed_at": observed_at or utc_now(),
        "state": readiness_state(checks),
        "evidence_hash": _hash(evidence),
    }


def _path(record, path):
    value = record
    for part in path.split("."):
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]
    return value


def field_issues(value, mapping, allowed_uoms):
    """Closed set of data formats: no dynamic regex/code evaluation or conversion."""
    issues = []
    if value is None or value == "":
        return ["REQUIRED_FIELD"] if mapping.get("required") else []
    format_ = mapping.get("format", "STRING")
    valid = True
    if format_ == "STRING":
        valid = isinstance(value, str)
    elif format_ == "INTEGER":
        valid = isinstance(value, int) and not isinstance(value, bool)
    elif format_ == "NUMBER":
        try:
            valid = not isinstance(value, bool) and Decimal(str(value)).is_finite()
        except (InvalidOperation, ValueError):
            valid = False
    elif format_ == "BOOLEAN":
        valid = isinstance(value, bool)
    elif format_ in {"DATE", "DATETIME"}:
        try:
            if not isinstance(value, str):
                valid = False
            elif format_ == "DATE":
                date.fromisoformat(value)
                valid = bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", value))
            else:
                parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
                valid = parsed.tzinfo is not None
        except ValueError:
            valid = False
    else:
        valid = False
    if not valid:
        issues.append("INVALID_FORMAT")
    if mapping.get("max_length") is not None and len(str(value)) > mapping["max_length"]:
        issues.append("MAX_LENGTH")
    if mapping.get("enum_values") and str(value) not in mapping["enum_values"]:
        issues.append("INVALID_ENUM")
    if mapping.get("uom") and mapping["uom"] not in allowed_uoms:
        issues.append("INVALID_UOM")
    return issues


def hierarchy_issues(records, *, require_parent=True):
    """Validate identity, duplicate keys and graph references without recursive overflow."""
    issues, by_id, codes = [], {}, set()
    for row in records:
        identity, code = (
            row.get("id"),
            str(row.get("asset_code", row.get("location_code", row.get("code", "")))).casefold(),
        )
        if identity is None or identity in by_id:
            issues.append({"code": "DUPLICATE_OR_MISSING_ID", "subject": identity})
        by_id[identity] = row
        if not code or code in codes:
            issues.append({"code": "DUPLICATE_OR_MISSING_KEY", "subject": identity})
        codes.add(code)
    for identity, row in by_id.items():
        parent = row.get("parent_asset_id", row.get("parent_location_id", row.get("parent_id")))
        if parent is not None and parent not in by_id and require_parent:
            issues.append({"code": "MISSING_PARENT", "subject": identity, "parent": parent})
        visited = {identity}
        while parent in by_id:
            if parent in visited:
                issues.append({"code": "HIERARCHY_CYCLE", "subject": identity})
                break
            visited.add(parent)
            ancestor = by_id[parent]
            parent = ancestor.get("parent_asset_id", ancestor.get("parent_location_id", ancestor.get("parent_id")))
    return issues


def controlled_json_export(snapshot, package_id, package_version, snapshot_hash, max_bytes=5242880):
    """Small, deterministic JSON stored in a controlled DB entity, never repository binaries."""
    content = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode(
        "utf-8"
    )
    if not content or len(content) > min(max_bytes, 5242880):
        raise ValueError("CMMS_EXPORT_SIZE_LIMIT")
    digest = sha256(content).hexdigest()
    manifest = {
        "package_id": package_id,
        "package_version": package_version,
        "snapshot_hash": snapshot_hash,
        "sha256": digest,
        "byte_count": len(content),
        "media_type": "application/json",
        "import_success": False,
    }
    return content, manifest


def cmms_profile_read_query(tenant_id, *, include_drafts=False):
    """Tenant read projection never discloses draft administrative configuration."""
    query = select(CMMSIntegrationProfile).where(CMMSIntegrationProfile.tenant_id == tenant_id)
    if not include_drafts:
        query = query.where(CMMSIntegrationProfile.status == "PUBLISHED")
    return query.order_by(CMMSIntegrationProfile.id)


class OperationsMixin:
    @staticmethod
    def _ops_defaults(model, values):
        for column in model.__table__.columns:
            if column.key not in values and column.default is not None:
                default = column.default
                if default.is_scalar:
                    values[column.key] = deepcopy(default.arg)
                elif default.is_callable:
                    values[column.key] = default.arg(None)
        return values

    def _ops_add(self, model, workspace, profile, **values):
        row = model(**self._ops_defaults(model, self._new(workspace, profile, **values)))
        row.source_hash = asset_hash(row)
        self.db.add(row)
        self.db.flush()
        return row

    def _ops_global_add(self, model, profile, **values):
        row = model(**self._ops_defaults(model, self._new_global(profile, **values)))
        row.source_hash = asset_hash(row)
        self.db.add(row)
        self.db.flush()
        return row

    def _ops_policy(self, profile):
        return (profile.content_json if hasattr(profile, "content_json") else profile) or {}

    def evaluate_readiness(self, workspace, stage, subject_id, as_of=None):
        # Native immutable O3C sources revalidate their certificate basis through
        # this internal method name. Preserve that read protocol without routing
        # an O3C command or confusing its target dictionary with an asset ID.
        if stage in COMPLETION_STAGES and isinstance(subject_id, dict):
            return CompletionReadinessMixin.evaluate_readiness(self, workspace, stage, subject_id, as_of)
        self._ready(workspace, "read")
        if as_of is not None and naive(as_of) > utc_now():
            self._error(422, "ASSET_FUTURE_READINESS_FORBIDDEN")
        stage = stage.upper()
        if stage == "ASSET":
            return self._evaluate_asset_readiness(workspace, subject_id, as_of=as_of)
        if stage == "OPERATIONS":
            return self._evaluate_operations_readiness(workspace, subject_id, as_of=as_of)
        if stage == "CMMS":
            return self._evaluate_cmms_readiness(workspace, subject_id, as_of=as_of)
        self._error(422, "ASSET_READINESS_STAGE_INVALID")

    def assess_readiness(self, workspace, stage, subject_id, payload, key, expected):
        stage = stage.upper()
        if stage not in ASSESSMENTS:
            self._error(422, "ASSET_READINESS_STAGE_INVALID")

        def apply():
            duty = {"ASSET": "readiness.assess", "OPERATIONS": "operations.assess", "CMMS": "cmms.validate"}[stage]
            _, profile = self._ready(workspace, duty)
            result = self.evaluate_readiness(workspace, stage, subject_id)
            self._version(result["subject_version"], expected)
            model, field = ASSESSMENTS[stage]
            values = {
                name: deepcopy(result[name])
                for name in (
                    "subject_version",
                    "subject_hash",
                    "observed_at",
                    "state",
                    "checks",
                    "source_snapshot",
                    "evidence_hash",
                )
            }
            if isinstance(values["observed_at"], str):
                values["observed_at"] = naive(datetime.fromisoformat(values["observed_at"].replace("Z", "+00:00")))
            row = self._ops_add(model, workspace, profile, **{field: subject_id}, reason=payload.reason, **values)
            return self._record(row, f"{stage.lower()}.readiness_assessed", payload.reason)

        return self._write(
            f"{stage.lower()}.assess", workspace, payload, key, apply, identity=subject_id, expected=expected
        )

    def _require_assessment(self, workspace, identity, stage, subject_id):
        if stage not in ASSESSMENTS:
            self._error(422, "ASSET_READINESS_STAGE_INVALID")
        model, field = ASSESSMENTS[stage]
        row = self._get(model, workspace, identity)
        if getattr(row, field) != subject_id:
            self._error(409, "ASSET_READINESS_SUBJECT_MISMATCH")
        current = self.evaluate_readiness(workspace, stage, subject_id)
        _, profile = self._ready(workspace, "read")
        maximum_age = self._ops_policy(profile).get("operations_assessment_max_age_hours", 168)
        if naive(row.observed_at) > utc_now() or naive(row.observed_at) < utc_now() - timedelta(hours=maximum_age):
            self._error(409, "ASSET_READINESS_ASSESSMENT_EXPIRED")
        if (
            row.subject_version != current["subject_version"]
            or row.subject_hash != current["subject_hash"]
            or row.evidence_hash != current["evidence_hash"]
            or row.source_snapshot != current["source_snapshot"]
            or row.checks != current["checks"]
        ):
            self._error(409, "ASSET_READINESS_ASSESSMENT_STALE")
        if row.state != "READY" or current["state"] != "READY":
            self._error(409, "ASSET_READINESS_NOT_READY")
        return row

    def _evaluate_operations_readiness(self, workspace, asset_id, as_of=None):
        from app.modules.asset_information.models import AssetEquipment

        _, profile = self._ready(workspace, "read")
        if as_of is not None and naive(as_of) > utc_now():
            self._error(422, "ASSET_FUTURE_READINESS_FORBIDDEN")
        policy = self._ops_policy(profile)
        asset = self._get(AssetEquipment, workspace, asset_id)
        try:
            core = self._asset_operations_snapshot(workspace, asset_id)
            foundation = self._operations_foundation_snapshot(workspace, asset_id, as_of=as_of)
            candidate = self._evaluate_asset_readiness(workspace, asset.activated_candidate_id, as_of=as_of)
        except HTTPException as error:
            if error.status_code not in {404, 409, 422}:
                raise
            state = "BROKEN_REFERENCE" if error.status_code == 404 else "STALE"
            dimensions = (
                "ASSET_ACTIVE_COMPLETE",
                "FUNCTIONAL_LOCATION",
                "CLASS_ATTRIBUTES",
                "CRITICALITY_APPROVED",
                *FOUNDATION_CHECKS,
                "GAPS_PUNCH",
                "CMMS_READINESS",
            )
            checks = [
                check(code, False, "Current source graph could not be resolved", state=state) for code in dimensions
            ]
            return assessment_envelope(
                "OPERATIONS",
                asset_id,
                asset.version,
                asset.source_hash,
                checks,
                {"asset_id": asset_id, "reference_error": error.detail},
                as_of,
            )
        checks = [
            check(
                "ASSET_ACTIVE_COMPLETE",
                asset.status == "ACTIVE" and candidate["state"] == "READY",
                "Active canonical asset with a complete, currently valid activation chain",
                state=candidate["state"] if asset.status == "ACTIVE" else "NOT_READY",
            ),
            check("FUNCTIONAL_LOCATION", bool(core.get("location")), "Valid current functional location"),
            check(
                "CLASS_ATTRIBUTES",
                bool(core.get("class")) and candidate["state"] == "READY",
                "Published class and required typed attributes remain valid",
            ),
            check(
                "CRITICALITY_APPROVED",
                not policy.get("criticality_required", True)
                or (bool(core.get("criticality")) and core["criticality"].get("status") == "APPROVED"),
                "Current approved criticality assessment",
            ),
        ]
        foundations = {item["code"]: item for item in foundation["checks"]}
        checks += [
            foundations.get(code) or check(code, False, "Required foundation dimension has no evaluated result")
            for code in FOUNDATION_CHECKS
        ]
        checks.extend(item for item in foundation["checks"] if item["code"] not in FOUNDATION_CHECKS)
        upstream_checks = [
            item
            for item in candidate["checks"]
            if any(part in item["code"].upper() for part in ("PUNCH", "GAP", "TURNOVER", "SOURCE", "O3C"))
        ]
        checks.append(
            check(
                "GAPS_PUNCH",
                bool(upstream_checks) and all(c["state"] == "READY" for c in upstream_checks),
                "Controlled residual gaps and punch must remain accepted in the exact O3C chain",
            )
        )
        cmms_snapshots = []
        cmms_ready = not policy.get("require_cmms_readiness_for_operations", False)
        if not cmms_ready:
            packages = self.db.scalars(
                self._scoped(CMMSHandoverPackage, workspace).where(
                    CMMSHandoverPackage.status.in_(["READY", "APPROVED", "EXPORTED", "ADOPTED"])
                )
            ).all()
            for package in packages:
                if asset_id in package.asset_ids:
                    result = self._evaluate_cmms_readiness(workspace, package.id, as_of=as_of)
                    cmms_snapshots.append({"package_id": package.id, "evidence_hash": result["evidence_hash"]})
                    cmms_ready = cmms_ready or result["state"] == "READY"
        checks.append(check("CMMS_READINESS", cmms_ready, "CMMS readiness required only by explicit policy"))
        snapshot = {
            "core": core,
            "foundation": foundation["snapshot"],
            "upstream": candidate["source_snapshot"],
            "upstream_evidence_hash": candidate["evidence_hash"],
            "cmms": cmms_snapshots,
            "configuration": {"id": profile.id, "hash": profile.content_hash},
        }
        return assessment_envelope("OPERATIONS", asset_id, asset.version, asset.source_hash, checks, snapshot, as_of)

    def prepare_operations_acceptance(self, workspace, payload, key, expected):
        def apply():
            _, profile = self._ready(workspace, "operations.prepare")
            self._version(0, expected)
            assessment = self._require_assessment(workspace, payload.assessment_id, "OPERATIONS", payload.asset_id)
            if naive(payload.accepted_at) > utc_now():
                self._error(422, "OPERATIONS_ACCEPTANCE_FUTURE_DATE")
            if naive(payload.accepted_at) < naive(assessment.created_at):
                self._error(422, "OPERATIONS_ACCEPTANCE_PREDATES_READINESS")
            if payload.conditions and not self._ops_policy(profile).get("acceptance_conditions_allowed", True):
                self._error(409, "OPERATIONS_ACCEPTANCE_CONDITIONS_NOT_ALLOWED")
            documents = self._docs(workspace, payload.document_references, utc_now())
            conditions = []
            for condition in payload.conditions:
                self._person(condition.responsible_user_id)
                if naive(condition.due_at) <= naive(payload.accepted_at):
                    self._error(422, "OPERATIONS_CONDITION_DUE_DATE_INVALID")
                conditions.append(
                    {
                        **condition.model_dump(mode="json"),
                        "resolved_evidence": self._docs(workspace, condition.evidence, utc_now()),
                    }
                )
            snapshot = {
                "assessment_id": assessment.id,
                "assessment_hash": assessment.evidence_hash,
                "source_snapshot": deepcopy(assessment.source_snapshot),
                "documents": documents,
                "document_pins": [pin.model_dump(mode="json") for pin in payload.document_references],
                "conditions": conditions,
                "from_party": payload.from_party,
                "to_party": payload.to_party,
                "accepted_at": payload.accepted_at.isoformat(),
                "prepared_by": self.actor_id,
            }
            row = self._ops_add(
                OperationsAcceptancePreparation,
                workspace,
                profile,
                asset_id=payload.asset_id,
                assessment_id=assessment.id,
                from_party=payload.from_party,
                to_party=payload.to_party,
                accepted_at=naive(payload.accepted_at),
                conditions=conditions,
                document_references=documents,
                source_snapshot=snapshot,
                evidence_hash=_hash(snapshot),
                reason=payload.reason,
            )
            return self._record(row, "operations.acceptance_prepared", payload.reason)

        return self._write("operations.acceptance.prepare", workspace, payload, key, apply, expected=expected)

    def accept_operations(self, workspace, payload, key, expected):
        from app.modules.asset_information.contracts import DocumentPinIn

        def apply():
            _, profile = self._ready(workspace, "operations.accept")
            prepared = self._get(OperationsAcceptancePreparation, workspace, payload.preparation_id, lock=True)
            self._version(prepared.version, expected)
            assessment = self._require_assessment(workspace, prepared.assessment_id, "OPERATIONS", prepared.asset_id)
            if prepared.created_by == self.actor_id:
                self._error(409, "OPERATIONS_ACCEPTANCE_INDEPENDENT_ACCEPTOR_REQUIRED")
            if self.db.scalar(
                self._scoped(OperationsAcceptance, workspace).where(OperationsAcceptance.preparation_id == prepared.id)
            ):
                self._error(409, "OPERATIONS_ACCEPTANCE_ALREADY_DECIDED")
            pins = [DocumentPinIn.model_validate(pin) for pin in prepared.source_snapshot["document_pins"]]
            documents = self._docs(workspace, pins, utc_now())
            if documents != prepared.document_references:
                self._error(409, "OPERATIONS_ACCEPTANCE_EVIDENCE_STALE")
            for condition in prepared.conditions:
                evidence = self._docs(
                    workspace, [DocumentPinIn.model_validate(pin) for pin in condition["evidence"]], utc_now()
                )
                if (
                    evidence != condition["resolved_evidence"]
                    or naive(datetime.fromisoformat(condition["due_at"].replace("Z", "+00:00"))) <= utc_now()
                ):
                    self._error(409, "OPERATIONS_ACCEPTANCE_CONDITION_STALE_OR_OVERDUE")
            snapshot = {
                "preparation_id": prepared.id,
                "preparation_hash": prepared.evidence_hash,
                "assessment_id": assessment.id,
                "assessment_hash": assessment.evidence_hash,
                "source_snapshot": deepcopy(assessment.source_snapshot),
                "documents": documents,
                "conditions": deepcopy(prepared.conditions),
                "from_party": prepared.from_party,
                "to_party": prepared.to_party,
                "accepted_at": prepared.accepted_at.isoformat(),
                "prepared_by": prepared.created_by,
                "accepted_by": self.actor_id,
            }
            row = self._ops_add(
                OperationsAcceptance,
                workspace,
                profile,
                asset_id=prepared.asset_id,
                assessment_id=assessment.id,
                preparation_id=prepared.id,
                from_party=prepared.from_party,
                to_party=prepared.to_party,
                accepted_at=prepared.accepted_at,
                prepared_by=prepared.created_by,
                accepted_by=self.actor_id,
                conditions=deepcopy(prepared.conditions),
                document_references=documents,
                source_snapshot=snapshot,
                evidence_hash=_hash(snapshot),
                reason=payload.reason,
            )
            return self._record(row, "operations.accepted", payload.reason)

        return self._write(
            "operations.accept", workspace, payload, key, apply, identity=payload.preparation_id, expected=expected
        )

    def cmms_profiles(self):
        self._require_schema()
        self._permission("read")
        include_drafts = False
        try:
            self._permission("admin.configure")
            include_drafts = True
        except HTTPException as error:
            if error.status_code != 403:
                raise
        return [
            self._out(row)
            for row in self.db.scalars(cmms_profile_read_query(self.tenant_id, include_drafts=include_drafts)).all()
        ]

    def cmms_profile_mappings(self, identity):
        self._permission("read")
        profile = self._global_get(CMMSIntegrationProfile, identity)
        if profile.status != "PUBLISHED":
            self._permission("admin.configure")
        return [
            self._out(row)
            for row in self.db.scalars(
                select(CMMSFieldMapping)
                .where(CMMSFieldMapping.tenant_id == self.tenant_id, CMMSFieldMapping.profile_id == identity)
                .order_by(CMMSFieldMapping.id)
            ).all()
        ]

    def save_cmms_profile(self, payload, key, expected):
        def apply():
            self._permission("admin.configure")
            self._version(0, expected)
            profile = self._asset_admin_profile()
            if profile is None:
                self._error(409, "ASSET_PUBLISHED_PROFILE_REQUIRED")
            revision = 1
            if payload.supersedes_id:
                prior = self._global_get(CMMSIntegrationProfile, payload.supersedes_id, lock=True)
                if prior.status != "PUBLISHED" or prior.code != payload.code:
                    self._error(409, "CMMS_PROFILE_SUPERSESSION_INVALID")
                revision = prior.revision + 1
            row = self._ops_global_add(
                CMMSIntegrationProfile,
                profile,
                code=payload.code,
                title=payload.title,
                target_system=payload.target_system,
                revision=revision,
                status="DRAFT",
                rules=payload.rules.model_dump(mode="json"),
                mapping_snapshot=[],
                content_hash="",
                supersedes_id=payload.supersedes_id,
            )
            return self._record(row, "cmms.profile_prepared", payload.reason)

        return self._global_write("cmms.profile.create", payload, key, apply, expected=expected)

    def add_cmms_mapping(self, profile_id, payload, key, expected):
        def apply():
            self._permission("admin.configure")
            profile = self._global_get(CMMSIntegrationProfile, profile_id, lock=True)
            self._version(profile.version, expected)
            if profile.status != "DRAFT":
                self._error(409, "CMMS_PUBLISHED_PROFILE_IMMUTABLE")
            self._asset_pinned_profile(profile)
            row = self._ops_global_add(
                CMMSFieldMapping,
                self._asset_configuration(profile.configuration_id),
                profile_id=profile.id,
                **payload.model_dump(exclude={"reason"}),
            )
            self._record(profile, "cmms.profile_mapping_added", payload.reason, changed=True)
            return self._record(row, "cmms.mapping_prepared", payload.reason)

        return self._global_write("cmms.mapping.create", payload, key, apply, identity=profile_id, expected=expected)

    def publish_cmms_profile(self, profile_id, payload, key, expected):
        def apply():
            self._permission("admin.publish")
            profile = self._global_get(CMMSIntegrationProfile, profile_id, lock=True)
            self._version(profile.version, expected)
            if profile.status != "DRAFT":
                self._error(409, "CMMS_PROFILE_NOT_DRAFT")
            mappings = self.db.scalars(
                select(CMMSFieldMapping)
                .where(CMMSFieldMapping.tenant_id == self.tenant_id, CMMSFieldMapping.profile_id == profile.id)
                .order_by(CMMSFieldMapping.id)
            ).all()
            if not mappings:
                self._error(409, "CMMS_PROFILE_MAPPINGS_REQUIRED")
            if not any(row.entity == "ASSET" and row.required and row.source_path == "asset_code" for row in mappings):
                self._error(409, "CMMS_PROFILE_REQUIRED_ASSET_IDENTITY_MAPPING")
            if self.actor_id == profile.created_by or any(row.created_by == self.actor_id for row in mappings):
                self._error(409, "CMMS_PROFILE_INDEPENDENT_PUBLISHER_REQUIRED")
            asset_policy = self._ops_policy(self._asset_pinned_profile(profile))
            if profile.rules.get("require_operations_acceptance") and asset_policy.get(
                "require_cmms_readiness_for_operations"
            ):
                self._error(409, "CMMS_OPERATIONS_CIRCULAR_POLICY")
            for mapping in mappings:
                if mapping.uom and mapping.uom not in profile.rules.get("allowed_uoms", []):
                    self._error(409, "CMMS_PROFILE_MAPPING_UOM_NOT_ALLOWED")
            profile.mapping_snapshot = [self._out(row) for row in mappings]
            profile.content_hash = _hash(
                {
                    "code": profile.code,
                    "revision": profile.revision,
                    "target_system": profile.target_system,
                    "rules": profile.rules,
                    "mappings": profile.mapping_snapshot,
                }
            )
            profile.status, profile.published_by, profile.published_at = "PUBLISHED", self.actor_id, utc_now()
            return self._record(profile, "cmms.profile_published", payload.reason, changed=True)

        return self._global_write("cmms.profile.publish", payload, key, apply, identity=profile_id, expected=expected)

    def _cmms_profile(self, identity):
        profile = self._global_get(CMMSIntegrationProfile, identity)
        if profile.status != "PUBLISHED" or not profile.mapping_snapshot:
            self._error(409, "CMMS_PUBLISHED_TARGET_PROFILE_REQUIRED")
        content_hash = _hash(
            {
                "code": profile.code,
                "revision": profile.revision,
                "target_system": profile.target_system,
                "rules": profile.rules,
                "mappings": profile.mapping_snapshot,
            }
        )
        if content_hash != profile.content_hash:
            self._error(409, "CMMS_PROFILE_INTEGRITY_FAILED")
        return profile

    def create_cmms_package(self, workspace, payload, key, expected):
        def apply():
            _, profile = self._ready(workspace, "cmms.prepare")
            self._version(0, expected)
            target = self._cmms_profile(payload.profile_id)
            if (
                target.rules.get("require_operations_acceptance")
                or self._ops_policy(profile).get("require_operations_acceptance_for_cmms")
            ) and self._ops_policy(profile).get("require_cmms_readiness_for_operations"):
                self._error(409, "CMMS_OPERATIONS_CIRCULAR_POLICY")
            from app.modules.asset_information.models import AssetEquipment

            for asset_id in payload.asset_ids:
                self._get(AssetEquipment, workspace, asset_id)
            if payload.supersedes_id:
                prior = self._get(CMMSHandoverPackage, workspace, payload.supersedes_id)
                if prior.status not in TERMINAL_PACKAGES | {"APPROVED"}:
                    self._error(409, "CMMS_PACKAGE_SUPERSESSION_INVALID")
            row = self._ops_add(
                CMMSHandoverPackage,
                workspace,
                profile,
                **payload.model_dump(exclude={"reason"}),
                status="DRAFT",
                prepared_by=self.actor_id,
                frozen_snapshot={},
                snapshot_hash="",
            )
            return self._record(row, "cmms.package_prepared", payload.reason)

        return self._write("cmms.package.create", workspace, payload, key, apply, expected=expected)

    def _cmms_current_snapshot(self, workspace, package, as_of=None):
        from app.modules.asset_information.models import AssetEquipment

        target = self._cmms_profile(package.profile_id)
        _, governance = self._ready(workspace, "read")
        policy = self._ops_policy(governance)
        assets = []
        for asset_id in sorted(package.asset_ids):
            equipment = self._get(AssetEquipment, workspace, asset_id)
            core = self._asset_operations_snapshot(workspace, asset_id)
            subject = self._foundation_subject(workspace, "ASSET", asset_id, as_of)
            foundation = self._foundation_readiness(workspace, subject, "CMMS", as_of)
            upstream = self._evaluate_asset_readiness(workspace, equipment.activated_candidate_id, as_of=as_of)
            assets.append(
                {
                    "asset_id": asset_id,
                    "core": core,
                    "foundation": foundation["snapshot"],
                    "foundation_checks": deepcopy(foundation["checks"]),
                    "upstream": {
                        key: deepcopy(upstream[key])
                        for key in (
                            "subject_id",
                            "subject_version",
                            "subject_hash",
                            "state",
                            "checks",
                            "source_snapshot",
                            "evidence_hash",
                        )
                    },
                }
            )
            if target.rules.get("require_operations_acceptance") or policy.get(
                "require_operations_acceptance_for_cmms"
            ):
                acceptance = self.db.scalar(
                    self._scoped(OperationsAcceptance, workspace)
                    .where(OperationsAcceptance.asset_id == asset_id)
                    .order_by(OperationsAcceptance.id.desc())
                )
                assets[-1]["operations_acceptance"] = self._out(acceptance) if acceptance else None
        return {
            "assets": assets,
            "asset_configuration": {
                "id": governance.id,
                "hash": governance.content_hash,
                "require_operations_acceptance_for_cmms": policy.get("require_operations_acceptance_for_cmms", False),
                "require_cmms_readiness_for_operations": policy.get("require_cmms_readiness_for_operations", False),
                "cmms_adoption_independent_from_approver": policy.get("cmms_adoption_independent_from_approver", False),
            },
            "target_profile": {
                "id": target.id,
                "version": target.version,
                "revision": target.revision,
                "published_at": target.published_at.isoformat(),
                "hash": target.content_hash,
                "source_hash": target.source_hash,
                "configuration_id": target.configuration_id,
                "configuration_hash": target.configuration_hash,
                "target_system": target.target_system,
                "rules": deepcopy(target.rules),
                "mappings": deepcopy(target.mapping_snapshot),
                "mapping_hash": _hash(target.mapping_snapshot),
            },
        }

    @staticmethod
    def _cmms_entity_records(asset, entity):
        core, foundation = asset["core"], asset["foundation"]
        if entity == "ASSET":
            return [core.get("equipment") or core.get("asset") or {}]
        if entity == "LOCATION":
            return [core.get("location") or {}]
        if entity == "ATTRIBUTE":
            value = core.get("attributes", core.get("technical", {}))
            if isinstance(value, dict) and "attributes" in value:
                return [
                    {"attribute_code": code, **(item if isinstance(item, dict) else {"value": item})}
                    for code, item in sorted(value["attributes"].items())
                ]
            return value if isinstance(value, list) else [value]
        key = {"SPARE": "spares", "DOCUMENT": "documents", "MAINTENANCE": "maintenance", "WARRANTY": "warranty"}[entity]
        values = foundation.get(key, [])
        if entity == "MAINTENANCE" and isinstance(values, dict):
            return [
                {"template_kind": kind, **row}
                for kind in ("strategies", "tasks", "plans")
                for row in values.get(kind, [])
            ]
        if entity == "DOCUMENT":
            requirements = {row["id"]: row for row in foundation.get("document_requirements", [])}
            return [
                {**row, "category": requirements.get(row.get("requirement_id"), {}).get("category")} for row in values
            ]
        return values if isinstance(values, list) else [values]

    def _cmms_snapshot_issues(self, workspace, snapshot):
        issues, records, locations = [], [], {}
        target = snapshot["target_profile"]
        rules, mappings = target["rules"], target["mappings"]
        governance = snapshot.get("asset_configuration", {})
        require_acceptance = rules.get("require_operations_acceptance") or governance.get(
            "require_operations_acceptance_for_cmms"
        )
        circular = require_acceptance and governance.get("require_cmms_readiness_for_operations")
        if circular:
            issues.append({"code": "CMMS_OPERATIONS_CIRCULAR_POLICY"})
        for asset in snapshot["assets"]:
            record = self._cmms_entity_records(asset, "ASSET")[0]
            records.append(record)
            if record.get("status") != "ACTIVE":
                issues.append({"code": "ASSET_NOT_ACTIVE", "asset_id": asset["asset_id"]})
            if asset["upstream"]["state"] != "READY":
                issues.append(
                    {
                        "code": "ASSET_UPSTREAM_NOT_READY",
                        "asset_id": asset["asset_id"],
                        "state": asset["upstream"]["state"],
                    }
                )
            location = self._cmms_entity_records(asset, "LOCATION")[0]
            if not location.get("id") or record.get("functional_location_id") != location.get("id"):
                issues.append({"code": "FUNCTIONAL_LOCATION_REFERENCE_INVALID", "asset_id": asset["asset_id"]})
            elif location.get("id"):
                locations[location["id"]] = location
            for result in asset["foundation_checks"]:
                if result["state"] != "READY":
                    issues.append(
                        {
                            "code": "FOUNDATION_NOT_READY",
                            "asset_id": asset["asset_id"],
                            "check": result["code"],
                            "state": result["state"],
                        }
                    )
            for mapping in mappings:
                entities = self._cmms_entity_records(asset, mapping["entity"])
                if mapping.get("required") and not entities:
                    issues.append(
                        {"code": "REQUIRED_ENTITY_MISSING", "asset_id": asset["asset_id"], "entity": mapping["entity"]}
                    )
                for index, entity in enumerate(entities):
                    if mapping.get("uom") and entity.get("uom") and mapping["uom"] != entity["uom"]:
                        issues.append(
                            {
                                "code": "UOM_MISMATCH",
                                "asset_id": asset["asset_id"],
                                "entity": mapping["entity"],
                                "target_field": mapping["target_field"],
                            }
                        )
                    for code in field_issues(
                        _path(entity, mapping["source_path"]), mapping, rules.get("allowed_uoms", [])
                    ):
                        issues.append(
                            {
                                "code": code,
                                "asset_id": asset["asset_id"],
                                "entity": mapping["entity"],
                                "index": index,
                                "target_field": mapping["target_field"],
                            }
                        )
            unit_rows = [
                (kind, row)
                for kind in ("SPARE", "MAINTENANCE", "ATTRIBUTE")
                for row in self._cmms_entity_records(asset, kind)
            ]
            unit_rows += [
                (kind.upper(), row)
                for kind in ("meters", "spare_requirements")
                for row in asset["foundation"].get(kind, [])
            ]
            unit_rows += [
                ("BOM", component)
                for bom in asset["foundation"].get("boms", [])
                for component in bom.get("components_json", [])
            ]
            canonical_units = set()
            for entity_type, row in unit_rows:
                for field in ("uom", "time_uom", "duration_uom"):
                    uom = row.get(field)
                    if not uom:
                        continue
                    if uom not in rules.get("allowed_uoms", []):
                        issues.append(
                            {
                                "code": "INVALID_UOM",
                                "asset_id": asset["asset_id"],
                                "entity": entity_type,
                                "field": field,
                                "uom": uom,
                            }
                        )
                    if field == "uom":
                        canonical_units.add(uom)
            for uom in sorted(canonical_units):
                try:
                    self._unit(workspace, uom)
                except HTTPException:
                    issues.append({"code": "INVALID_CANONICAL_UOM", "asset_id": asset["asset_id"], "uom": uom})
            documents = self._cmms_entity_records(asset, "DOCUMENT")
            categories = {row.get("category", row.get("document_type")) for row in documents}
            for category in rules.get("required_document_types", []):
                if category not in categories:
                    issues.append(
                        {"code": "REQUIRED_DOCUMENT_TYPE_MISSING", "asset_id": asset["asset_id"], "category": category}
                    )
            if require_acceptance and not circular:
                acceptance = asset.get("operations_acceptance")
                if acceptance is None:
                    issues.append({"code": "OPERATIONS_ACCEPTANCE_REQUIRED", "asset_id": asset["asset_id"]})
                else:
                    try:
                        self._require_assessment(
                            workspace, acceptance["assessment_id"], "OPERATIONS", asset["asset_id"]
                        )
                    except HTTPException:
                        issues.append({"code": "OPERATIONS_ACCEPTANCE_STALE", "asset_id": asset["asset_id"]})
        issues.extend(hierarchy_issues(records, require_parent=rules.get("require_parent_in_package", True)))
        issues.extend(
            {**item, "entity": "LOCATION"} for item in hierarchy_issues(list(locations.values()), require_parent=False)
        )
        return issues

    def _evaluate_cmms_readiness(self, workspace, package_id, as_of=None):
        if as_of is not None and naive(as_of) > utc_now():
            self._error(422, "ASSET_FUTURE_READINESS_FORBIDDEN")
        package = self._get(CMMSHandoverPackage, workspace, package_id)
        try:
            snapshot = self._cmms_current_snapshot(workspace, package, as_of=as_of)
        except HTTPException as error:
            if error.status_code not in {404, 409, 422}:
                raise
            checks = [
                check(
                    "SOURCE_REFERENCES",
                    False,
                    "Current source graph could not be resolved",
                    state="BROKEN_REFERENCE" if error.status_code == 404 else "STALE",
                )
            ]
            return assessment_envelope(
                "CMMS",
                package_id,
                package.version,
                package.source_hash,
                checks,
                {"package_id": package_id, "reference_error": error.detail},
                as_of,
            )
        issues = self._cmms_snapshot_issues(workspace, snapshot)
        issue_states = {issue.get("state") for issue in issues}
        checks = [
            check(
                "TARGET_COMPATIBILITY",
                not issues,
                "Generic target fields, hierarchy, units, documents and references",
                references=issues,
                state="BROKEN_REFERENCE"
                if "BROKEN_REFERENCE" in issue_states
                else "STALE"
                if "STALE" in issue_states
                else None,
            )
        ]
        if as_of is not None:
            published = datetime.fromisoformat(snapshot["target_profile"]["published_at"])
            checks.append(
                check(
                    "OBSERVED_PACKAGE_TARGET",
                    package.created_at <= naive(as_of)
                    and package.updated_at <= naive(as_of)
                    and naive(published) <= naive(as_of),
                    "No future package state or target configuration enters a historical projection",
                )
            )
        if package.frozen_snapshot:
            checks.append(
                check(
                    "FROZEN_SOURCE_FRESH",
                    package.frozen_snapshot == snapshot and package.snapshot_hash == _hash(snapshot),
                    "Frozen source versions, hashes and target mappings must exactly match current sources",
                    state=(
                        "READY"
                        if package.frozen_snapshot == snapshot and package.snapshot_hash == _hash(snapshot)
                        else "STALE"
                    ),
                )
            )
        checks.append(
            check(
                "PACKAGE_LIFECYCLE",
                package.status in {"VALIDATING", "READY", "APPROVED", "EXPORTED", "ADOPTED"},
                "Explicit validation lifecycle; no readiness inferred from generated files",
            )
        )
        return assessment_envelope("CMMS", package_id, package.version, package.source_hash, checks, snapshot, as_of)

    def _require_cmms_fresh(self, workspace, package):
        result = self._evaluate_cmms_readiness(workspace, package.id)
        if (
            result["state"] != "READY"
            or not package.frozen_snapshot
            or package.snapshot_hash != _hash(result["source_snapshot"])
        ):
            self._error(409, "CMMS_PACKAGE_SOURCE_STALE_OR_INVALID")
        return result

    def _cmms_external_decision_observation(self, workspace, package, status):
        """A stale export cannot be adopted, but its evidenced failure can be recorded."""
        if status == "ADOPTED":
            return self._require_cmms_fresh(workspace, package)
        if status == "REJECTED":
            return self._evaluate_cmms_readiness(workspace, package.id)
        self._error(422, "CMMS_EXTERNAL_DECISION_STATUS_INVALID")

    def _cmms_export_payload(self, package):
        snapshot = package.frozen_snapshot
        target, records, seen = snapshot["target_profile"], [], set()
        for asset in snapshot["assets"]:
            for entity in ("ASSET", "LOCATION", "ATTRIBUTE", "SPARE", "DOCUMENT", "MAINTENANCE", "WARRANTY"):
                mappings = [item for item in target["mappings"] if item["entity"] == entity]
                if not mappings:
                    continue
                for index, source in enumerate(self._cmms_entity_records(asset, entity)):
                    source_id = source.get("id", source.get("technical_data_id"))
                    identity = (
                        (entity, source_id)
                        if entity == "LOCATION" and source_id
                        else (entity, asset["asset_id"], index)
                    )
                    if identity in seen:
                        continue
                    seen.add(identity)
                    values = {
                        mapping["target_field"]: _path(source, mapping["source_path"])
                        for mapping in mappings
                        if _path(source, mapping["source_path"]) is not None
                    }
                    records.append(
                        {"entity": entity, "asset_id": asset["asset_id"], "source_id": source_id, "values": values}
                    )
        return {
            "schema": "O4A_CMMS_HANDOVER_JSON_V1",
            "package_id": package.id,
            "package_version": package.version,
            "snapshot_hash": package.snapshot_hash,
            "target_system": target["target_system"],
            "target_profile_id": target["id"],
            "target_profile_hash": target["hash"],
            "mapping_hash": target["mapping_hash"],
            "records": records,
            "source_snapshot": deepcopy(snapshot),
            "import_success": False,
        }

    def cmms_package_action(self, workspace, identity, action, payload, key, expected):
        duty = {
            "validate": "cmms.validate",
            "evaluate": "cmms.validate",
            "ready": "cmms.validate",
            "approve": "cmms.approve",
            "export": "cmms.export",
            "adoption-decisions": "cmms.adopt",
            "supersede": "cmms.prepare",
        }.get(action)
        if duty is None:
            self._error(422, "CMMS_PACKAGE_ACTION_INVALID")

        def apply():
            _, profile = self._ready(workspace, duty)
            package = self._get(CMMSHandoverPackage, workspace, identity, lock=True)
            self._version(package.version, expected)
            if action == "validate":
                if package.status != "DRAFT":
                    self._error(409, "CMMS_PACKAGE_NOT_DRAFT")
                package.status = "VALIDATING"
                return self._record(package, "cmms.validation_started", payload.reason, changed=True)
            if action == "evaluate":
                if package.status != "VALIDATING":
                    self._error(409, "CMMS_PACKAGE_NOT_VALIDATING")
                result = self._evaluate_cmms_readiness(workspace, identity)
                target = self._cmms_profile(package.profile_id)
                values = {
                    name: deepcopy(result[name])
                    for name in (
                        "subject_version",
                        "subject_hash",
                        "observed_at",
                        "state",
                        "checks",
                        "source_snapshot",
                        "evidence_hash",
                    )
                }
                row = self._ops_add(
                    CMMSHandoverValidation,
                    workspace,
                    profile,
                    package_id=identity,
                    profile_id=package.profile_id,
                    profile_hash=target.content_hash,
                    mapping_hash=_hash(target.mapping_snapshot),
                    issues=[
                        {
                            "code": item["code"],
                            "state": item["state"],
                            "detail": item["detail"],
                            "references": item.get("references", []),
                        }
                        for item in result["checks"]
                        if item["state"] != "READY"
                    ],
                    reason=payload.reason,
                    **values,
                )
                return self._record(row, "cmms.validation_registered", payload.reason)
            if action == "ready":
                if package.status != "VALIDATING":
                    self._error(409, "CMMS_PACKAGE_NOT_VALIDATING")
                validation = self._get(CMMSHandoverValidation, workspace, payload.validation_id)
                current = self._evaluate_cmms_readiness(workspace, identity)
                if (
                    validation.package_id != identity
                    or validation.subject_version != package.version
                    or validation.evidence_hash != current["evidence_hash"]
                    or validation.state != "READY"
                    or current["state"] != "READY"
                ):
                    self._error(409, "CMMS_VALIDATION_STALE_OR_INVALID")
                package.frozen_snapshot = deepcopy(validation.source_snapshot)
                package.snapshot_hash, package.latest_validation_id = _hash(package.frozen_snapshot), validation.id
                package.status = "READY"
                return self._record(package, "cmms.package_ready", payload.reason, changed=True)
            if action == "approve":
                if package.status != "READY":
                    self._error(409, "CMMS_PACKAGE_NOT_READY")
                if self.actor_id == package.prepared_by:
                    self._error(409, "CMMS_PACKAGE_INDEPENDENT_APPROVER_REQUIRED")
                self._require_assessment(workspace, payload.assessment_id, "CMMS", identity)
                self._require_cmms_fresh(workspace, package)
                package.readiness_assessment_id = payload.assessment_id
                package.status, package.approved_by, package.approved_at = "APPROVED", self.actor_id, utc_now()
                return self._record(package, "cmms.package_approved", payload.reason, changed=True)
            if action == "export":
                if package.status != "APPROVED":
                    self._error(409, "CMMS_PACKAGE_NOT_APPROVED")
                self._require_cmms_fresh(workspace, package)
                target = self._cmms_profile(package.profile_id)
                try:
                    content, manifest = controlled_json_export(
                        self._cmms_export_payload(package),
                        identity,
                        package.version,
                        package.snapshot_hash,
                        target.rules.get("maximum_export_bytes", 5242880),
                    )
                except ValueError:
                    self._error(409, "CMMS_EXPORT_SIZE_LIMIT")
                manifest.update(
                    {
                        "schema": "O4A_CMMS_HANDOVER_JSON_V1",
                        "profile_id": target.id,
                        "profile_hash": target.content_hash,
                        "mapping_hash": _hash(target.mapping_snapshot),
                    }
                )
                artifact = self._ops_add(
                    CMMSExportArtifact,
                    workspace,
                    profile,
                    package_id=identity,
                    package_version=package.version,
                    snapshot_hash=package.snapshot_hash,
                    media_type="application/json",
                    filename=f"cmms-package-{identity}-v{package.version}.json",
                    byte_count=len(content),
                    sha256=manifest["sha256"],
                    manifest=manifest,
                    content=content,
                )
                package.status = "EXPORTED"
                self._record(package, "cmms.package_export_generated_not_imported", payload.reason, changed=True)
                return self._record(artifact, "cmms.export_artifact_created", payload.reason)
            if action == "adoption-decisions":
                if package.status not in {"APPROVED", "EXPORTED"}:
                    self._error(409, "CMMS_PACKAGE_NOT_EXTERNALLY_DECIDABLE")
                current_readiness = self._cmms_external_decision_observation(workspace, package, payload.status)
                target = self._cmms_profile(package.profile_id)
                if self.actor_id == package.prepared_by or (
                    (
                        target.rules.get("adopter_must_differ_from_approver")
                        or self._ops_policy(profile).get("cmms_adoption_independent_from_approver")
                    )
                    and self.actor_id == package.approved_by
                ):
                    self._error(409, "CMMS_INDEPENDENT_EXTERNAL_DECIDER_REQUIRED")
                if naive(payload.decided_at) > utc_now():
                    self._error(422, "CMMS_ADOPTION_FUTURE_DATE")
                if package.approved_at and naive(payload.decided_at) < naive(package.approved_at):
                    self._error(422, "CMMS_ADOPTION_PREDATES_APPROVAL")
                documents = self._docs(workspace, payload.document_references, utc_now())
                snapshot = {
                    "package_snapshot": deepcopy(package.frozen_snapshot),
                    "package_version": package.version,
                    "package_snapshot_hash": package.snapshot_hash,
                    "documents": documents,
                    "external_system_reference": payload.external_system_reference,
                    "status": payload.status,
                    "decided_at": payload.decided_at.isoformat(),
                    "decided_by": self.actor_id,
                    "current_readiness": {
                        key: deepcopy(current_readiness[key])
                        for key in ("state", "subject_id", "subject_version", "subject_hash", "evidence_hash", "checks")
                    },
                }
                row = self._ops_add(
                    CMMSActivationDecision,
                    workspace,
                    profile,
                    package_id=identity,
                    package_version=package.version,
                    package_snapshot_hash=package.snapshot_hash,
                    profile_id=target.id,
                    profile_hash=target.content_hash,
                    status=payload.status,
                    external_system_reference=payload.external_system_reference,
                    decided_at=naive(payload.decided_at),
                    document_references=documents,
                    source_snapshot=snapshot,
                    evidence_hash=_hash(snapshot),
                    reason=payload.reason,
                )
                package.status = payload.status
                self._record(package, f"cmms.package_{payload.status.lower()}", payload.reason, changed=True)
                return self._record(row, "cmms.external_adoption_decided", payload.reason)
            if package.status not in TERMINAL_PACKAGES | {"APPROVED"} or package.status == "SUPERSEDED":
                self._error(409, "CMMS_PACKAGE_CANNOT_SUPERSEDE")
            successor = self.db.scalar(
                self._scoped(CMMSHandoverPackage, workspace).where(CMMSHandoverPackage.supersedes_id == package.id)
            )
            if successor is None:
                self._error(409, "CMMS_PACKAGE_SUCCESSOR_REQUIRED")
            if successor.status not in {"APPROVED", "EXPORTED", "ADOPTED"}:
                self._error(409, "CMMS_PACKAGE_APPROVED_SUCCESSOR_REQUIRED")
            package.status = "SUPERSEDED"
            return self._record(package, "cmms.package_superseded", payload.reason, changed=True)

        return self._write(
            f"cmms.package.{action}", workspace, payload, key, apply, identity=identity, expected=expected
        )

    def cmms_export_content(self, workspace, identity):
        self._ready(workspace, "read")
        row = self._get(CMMSExportArtifact, workspace, identity)
        if sha256(row.content).hexdigest() != row.sha256 or len(row.content) != row.byte_count:
            self._error(409, "CMMS_EXPORT_INTEGRITY_FAILED")
        return row
