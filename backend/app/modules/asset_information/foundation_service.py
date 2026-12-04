"""Governed foundation preparation and side-effect-free readiness projections."""

from datetime import date, timedelta

from fastapi import HTTPException
from sqlalchemy import and_, or_, select

from app.core.time import utc_now
from app.modules.asset_information.base_models import asset_hash
from app.modules.asset_information.foundation_models import (
    FOUNDATION_COLLECTIONS,
    AssetBOM,
    AssetDocumentMapping,
    AssetDocumentRequirement,
    AssetSpareMapping,
    AssetWarranty,
    MaintenancePlanTemplate,
    MaintenanceStrategy,
    OperatingProcedureRequirement,
    SparePartRequirement,
    StaffingGap,
    TaskTemplate,
    TrainingEvidence,
    TrainingRequirement,
)
from app.modules.asset_information.models import AssetCandidate
from app.modules.basic_data.service import _hash, _json
from app.modules.procurement_foundation.materials_models import ProcurementMaterialItem
from app.modules.procurement_foundation.sourcing_models import ProcurementVendor
from app.modules.quality.sources import instant, iso

APPROVAL_MODELS = (MaintenanceStrategy, TaskTemplate, MaintenancePlanTemplate)
DUTIES = {
    "warranties": "warranty.prepare",
    "document-requirements": "documents.prepare",
    "documents": "documents.prepare",
    "spare-requirements": "spares.prepare",
    "spares": "spares.prepare",
    "boms": "spares.prepare",
    "maintenance-strategies": "maintenance.prepare",
    "maintenance-task-templates": "maintenance.prepare",
    "maintenance-plan-templates": "maintenance.prepare",
    "meters": "maintenance.prepare",
    "training-requirements": "operations.prepare",
    "training": "operations.prepare",
    "procedures": "operations.prepare",
    "staffing-gaps": "operations.prepare",
}
WARRANTY_SOURCES = {
    "TURNOVER": "TURNOVER_ACCEPTANCE",
    "RFSU": "RFSU",
    "STARTUP": "STARTUP_RECORD",
    "CONTRACT_ACCEPTANCE": "CONTRACT_ACCEPTANCE",
}
FOUNDATION_SNAPSHOT_PATHS = {
    "warranties": ("warranty",),
    "document-requirements": ("document_requirements",),
    "documents": ("documents",),
    "spare-requirements": ("spare_requirements",),
    "spares": ("spares",),
    "boms": ("boms",),
    "maintenance-strategies": ("maintenance", "strategies"),
    "maintenance-task-templates": ("maintenance", "tasks"),
    "maintenance-plan-templates": ("maintenance", "plans"),
    "meters": ("meters",),
    "training-requirements": ("training_requirements",),
    "training": ("training",),
    "procedures": ("procedures",),
    "staffing-gaps": ("staffing",),
}


def foundation_state(checks):
    """Deterministic five-state roll-up, without treating missing evidence as ready."""
    states = {row["state"] for row in checks}
    for state in ("BROKEN_REFERENCE", "STALE"):
        if state in states:
            return state
    if not states or states == {"NOT_READY"}:
        return "NOT_READY"
    if states == {"READY"}:
        return "READY"
    return "PARTIALLY_READY"


def foundation_check(code, ready, detail, references=()):
    return {"code": code, "state": "READY" if ready else "NOT_READY", "detail": detail, "references": list(references)}


def same_subject(left, right):
    return (left.candidate_id, left.asset_id) == (right.candidate_id, right.asset_id)


def exact_as_built(document, engineering):
    """An unrelated PDF, even with the right document category, is never AS_BUILT."""
    facts = engineering.get("facts", {})
    native = facts.get("document_reference") or facts.get("document_ref_json") or {}
    keys = ("document_id", "attachment_id", "sha256", "document_version", "attachment_version", "binding_id")
    return (
        engineering.get("source_type") == "ENGINEERING_REVISION"
        and facts.get("purpose_of_issue") == "AS_BUILT"
        and bool(native)
        and all(document.get(key) is not None and document.get(key) == native.get(key) for key in keys)
    )


def applicability_matches(applicability, subject):
    aliases = {"scope_item_id": "scope_id"}
    return all(
        value is None or value == subject.get(key, subject.get(aliases.get(key, key)))
        for key, value in applicability.items()
    )


def foundation_subject_identity(subject):
    """Workflow versions can advance, but evidence cannot silently change its subject."""
    return (
        subject.get("scope_id", subject.get("scope_item_id")),
        subject.get("system_id"),
        subject.get("subsystem_id"),
        subject.get("class_id"),
    )


class FoundationMixin:
    def _foundation_choice(self, profile, key, value):
        values = profile.content_json.get(key, [])
        if value not in values:
            self._error(422, "ASSET_FOUNDATION_VALUE_NOT_GOVERNED:" + key)
        return value

    def _foundation_target(self, workspace, candidate_id=None, asset_id=None, asof=None):
        if (candidate_id is None) == (asset_id is None):
            self._error(422, "ASSET_EXACTLY_ONE_FOUNDATION_SUBJECT_REQUIRED")
        return self._foundation_subject(
            workspace, "CANDIDATE" if candidate_id else "ASSET", candidate_id or asset_id, asof
        )

    def _foundation_mutable_target(self, workspace, candidate_id=None, asset_id=None):
        if candidate_id is not None:
            candidate = self._get(AssetCandidate, workspace, candidate_id, lock=True)
            if candidate.status == "ACTIVATED":
                self._error(409, "ASSET_ACTIVATED_CANDIDATE_FOUNDATION_FROZEN_USE_ASSET_ID")
        return self._foundation_target(workspace, candidate_id, asset_id)

    def _foundation_adopted_pins(self, subject, resource):
        rows = subject.get("adopted_foundation_snapshot", {})
        for key in FOUNDATION_SNAPSHOT_PATHS[resource]:
            rows = rows.get(key, {}) if isinstance(rows, dict) else {}
        if not isinstance(rows, list):
            return {}
        return {
            row["id"]: {key: row.get(key) for key in ("id", "version", "source_hash")}
            for row in rows
            if isinstance(row, dict) and row.get("id") is not None
        }

    def _foundation_row_subject(self, row, subject):
        target = (subject.get("candidate_id"), subject.get("asset_id"))
        if target != (row.candidate_id, row.asset_id):
            if not (
                subject.get("subject_kind") == "ASSET"
                and row.candidate_id is not None
                and subject.get("adopted_candidate_id") == row.candidate_id
                and row.asset_id is None
            ):
                self._error(422, "ASSET_FOUNDATION_WRONG_SUBJECT")
            resource = next(key for key, model in FOUNDATION_COLLECTIONS.items() if isinstance(row, model))
            if self._foundation_adopted_pins(subject, resource).get(row.id) != self._foundation_pin(row):
                self._error(409, "ASSET_ADOPTED_FOUNDATION_PIN_CHANGED")
        if foundation_subject_identity(row.subject_snapshot) != foundation_subject_identity(subject):
            self._error(409, "ASSET_FOUNDATION_SUBJECT_CHANGED")

    def _foundation_vendor(self, identity):
        if identity is None:
            return None
        row = self.db.scalar(
            select(ProcurementVendor).where(
                ProcurementVendor.tenant_id == self.tenant_id, ProcurementVendor.id == identity
            )
        )
        if row is None:
            self._error(404, "ASSET_CANONICAL_VENDOR_NOT_FOUND")
        if row.status != "ACTIVE":
            self._error(409, "ASSET_CANONICAL_VENDOR_INACTIVE")
        return row

    def _foundation_material(self, workspace, identity, uom, subject, asof=None):
        row = self._get(ProcurementMaterialItem, workspace, identity)
        if row.uom != uom:
            self._error(422, "ASSET_NATIVE_MATERIAL_UOM_MUST_MATCH")
        source = self._source(
            workspace,
            {
                "source_type": "MATERIAL_ITEM",
                "source_id": identity,
                "source_version": row.version,
                "source_hash": _hash(self._out(row)),
            },
            asof,
        )
        return self._foundation_source_subject(workspace, source, subject, asof)

    def _foundation_document(self, workspace, pin, asof=None):
        return self._docs(workspace, [pin], asof)[0]

    def _foundation_exact_source(self, workspace, pin, subject, asof=None):
        return self._foundation_source_subject(workspace, pin, subject, asof)

    def _foundation_parent(self, model, workspace, identity, subject, asof=None, *, approved=False):
        row = self._get(model, workspace, identity)
        self._current_foundation(workspace, row, subject, asof)
        if approved and row.status not in {"APPROVED", "READY_FOR_CMMS"}:
            self._error(409, "ASSET_APPROVED_FOUNDATION_REFERENCE_REQUIRED")
        return row

    def _foundation_pin(self, row):
        return {"id": row.id, "version": row.version, "source_hash": row.source_hash}

    def _foundation_task(self, workspace, pin, subject, asof=None):
        values = pin.model_dump() if hasattr(pin, "model_dump") else pin
        row = self._foundation_parent(TaskTemplate, workspace, values["id"], subject, asof, approved=True)
        if self._foundation_pin(row) != values:
            self._error(409, "ASSET_MAINTENANCE_TASK_PIN_CHANGED")
        return self._foundation_pin(row)

    def foundation_create(self, workspace, resource, payload, expected, key):
        model = FOUNDATION_COLLECTIONS.get(resource)
        if model is None:
            self._error(404, "ASSET_FOUNDATION_RESOURCE_NOT_FOUND")

        def apply():
            _, profile = self._ready(workspace, DUTIES[resource])
            subject = self._foundation_mutable_target(workspace, payload.candidate_id, payload.asset_id)
            applicability = payload.applicability.model_dump()
            if not applicability_matches(applicability, subject):
                self._error(422, "ASSET_FOUNDATION_APPLICABILITY_MISMATCH")
            values = payload.model_dump(exclude={"reason", "applicability"})
            start, finish = (
                instant(payload.effective_from),
                instant(payload.effective_to) if payload.effective_to else None,
            )
            if start > utc_now():
                self._error(422, "ASSET_FUTURE_FOUNDATION_FACT_FORBIDDEN")
            prior = self.db.scalar(
                self._scoped(model, workspace)
                .where(
                    model.candidate_id == payload.candidate_id,
                    model.asset_id == payload.asset_id,
                    model.code == payload.code,
                )
                .order_by(model.version.desc())
                .limit(1)
            )
            self._version(prior.version if prior else 0, expected)
            if (prior.id if prior else None) != payload.supersedes_id:
                self._error(409, "ASSET_FOUNDATION_EXACT_SUCCESSOR_REQUIRED")
            values.update(
                applicability=applicability,
                subject_snapshot=subject,
                effective_from=start,
                effective_to=finish,
                status="DRAFT" if model in APPROVAL_MODELS else "RECORDED",
                version=prior.version + 1 if prior else 1,
            )
            if hasattr(payload, "vendor_id"):
                self._foundation_vendor(payload.vendor_id)
            if model is AssetWarranty:
                self._prepare_warranty(workspace, values, profile, subject)
            elif model is AssetDocumentRequirement:
                self._foundation_choice(profile, "document_categories", payload.category)
            elif model is AssetDocumentMapping:
                requirement = self._foundation_parent(
                    AssetDocumentRequirement, workspace, payload.requirement_id, subject
                )
                values["document_reference"] = self._foundation_document(workspace, payload.document_reference)
                values["engineering_reference"] = (
                    self._foundation_exact_source(workspace, payload.engineering_reference, subject)
                    if payload.engineering_reference
                    else None
                )
                if requirement.category == "AS_BUILT" and not exact_as_built(
                    values["document_reference"], values["engineering_reference"] or {}
                ):
                    self._error(422, "ASSET_EXACT_SUBJECT_ENGINEERING_AS_BUILT_REQUIRED")
            elif model is SparePartRequirement:
                self._foundation_choice(profile, "spare_types", payload.spare_type)
                self._unit(workspace, payload.uom)
                values["technical_references"] = self._docs(workspace, payload.technical_references)
            elif model is AssetSpareMapping:
                requirement = self._foundation_parent(SparePartRequirement, workspace, payload.requirement_id, subject)
                if payload.uom != requirement.uom:
                    self._error(422, "ASSET_SPARE_REQUIREMENT_UOM_MISMATCH")
                values["material_reference"] = self._foundation_material(
                    workspace, payload.material_item_id, payload.uom, subject
                )
            elif model is AssetBOM:
                values.pop("components")
                values["revision"] = prior.revision + 1 if prior else 1
                values["components_json"] = [
                    component.model_dump(mode="json")
                    | {
                        "material_reference": self._foundation_material(
                            workspace, component.material_item_id, component.uom, subject
                        )
                    }
                    for component in payload.components
                ]
            elif model is MaintenanceStrategy:
                self._foundation_choice(profile, "maintenance_strategies", payload.strategy_code)
                self._foundation_strategy(workspace, values, subject)
            elif model is TaskTemplate:
                strategy = self._foundation_parent(
                    MaintenanceStrategy, workspace, payload.strategy_id, subject, approved=True
                )
                values["strategy_reference"] = self._foundation_pin(strategy)
                self._foundation_choice(profile, "maintenance_frequency_bases", payload.frequency_basis)
                self._foundation_choice(profile, "skill_role_references", payload.skill_role_reference)
                for unit in (payload.time_uom, payload.duration_uom):
                    self._foundation_choice(profile, "time_units", unit)
                values["safety_procedure_references"] = self._docs(workspace, payload.safety_procedure_references)
            elif model is MaintenancePlanTemplate:
                values["task_references"] = [
                    self._foundation_task(workspace, pin, subject) for pin in payload.task_references
                ]
            elif model is TrainingEvidence:
                requirement = self._foundation_parent(TrainingRequirement, workspace, payload.requirement_id, subject)
                if (
                    payload.target_role_reference != requirement.target_role_reference
                    or payload.vendor_id != requirement.vendor_id
                ):
                    self._error(422, "ASSET_TRAINING_REQUIREMENT_ROLE_VENDOR_MISMATCH")
                if payload.completed_date > utc_now().date():
                    self._error(422, "ASSET_FUTURE_TRAINING_EVIDENCE_FORBIDDEN")
                self._foundation_choice(profile, "training_statuses", payload.evidence_status)
                values["document_references"] = self._docs(workspace, payload.document_references)
            elif model is OperatingProcedureRequirement:
                self._foundation_choice(profile, "skill_role_references", payload.target_role_reference)
                values["document_references"] = self._docs(workspace, payload.document_references)
            elif model is TrainingRequirement:
                self._foundation_choice(profile, "skill_role_references", payload.target_role_reference)
            elif model is StaffingGap:
                self._foundation_choice(profile, "skill_role_references", payload.role_reference)
                self._foundation_choice(profile, "capacity_units", payload.capacity_uom)
            elif resource == "meters":
                self._unit(workspace, payload.uom)
            row = model(**self._new(workspace, profile, **values))
            self.db.add(row)
            return self._record(row, "FOUNDATION_PREPARED", payload.reason)

        return self._write("foundation.create." + resource, workspace, payload, key, apply, expected=expected)

    def _prepare_warranty(self, workspace, values, profile, subject):
        self._foundation_choice(profile, "warranty_start_bases", values["start_basis"])
        values["document_references"] = self._docs(workspace, values["document_references"])
        basis = values["start_basis"]
        if basis != "EXPLICIT_DATE":
            source = self._foundation_exact_source(workspace, values["start_reference"], subject)
            expected_type = profile.content_json.get("warranty_start_source_types", {}).get(
                basis, WARRANTY_SOURCES.get(basis)
            )
            if not expected_type or source["source_type"] != expected_type:
                self._error(422, "ASSET_WARRANTY_START_AUTHORITY_MISMATCH")
            facts = source.get("facts", {})
            event_date = next(
                (
                    facts.get(field)
                    for field in ("effective_at", "actual_at", "startup_at", "accepted_at", "effective_date", "date")
                    if facts.get(field)
                ),
                None,
            )
            if event_date is None:
                self._error(409, "ASSET_WARRANTY_NATIVE_EVENT_DATE_REQUIRED")
            values["start_date"] = (
                instant(event_date).date()
                if "T" in str(event_date) or " " in str(event_date)
                else date.fromisoformat(str(event_date))
            )
            values["start_reference"] = source
        if values["start_date"] > utc_now().date():
            self._error(422, "ASSET_WARRANTY_FUTURE_START_FORBIDDEN")
        calculated = (
            values["start_date"] + timedelta(days=values["duration_days"]) if values.get("duration_days") else None
        )
        if values.get("end_date") and calculated and values["end_date"] != calculated:
            self._error(422, "ASSET_WARRANTY_END_DURATION_MISMATCH")
        values["end_date"] = values.get("end_date") or calculated
        if values["end_date"] < values["start_date"]:
            self._error(422, "ASSET_WARRANTY_END_BEFORE_START")

    def _foundation_strategy(self, workspace, values, subject, asof=None):
        class_ref = values.get("class_reference")
        if class_ref:
            cls = self._core_class(class_ref["class_id"], pin=class_ref)
            if subject.get("class_id") != cls.id:
                self._error(422, "ASSET_MAINTENANCE_CLASS_APPLICABILITY_MISMATCH")
        scope_ref = values.get("scope_reference")
        if scope_ref:
            source = self._foundation_exact_source(workspace, scope_ref, subject, asof)
            values["scope_reference"] = source

    def foundation_action(self, workspace, resource, identity, payload, expected, key):
        model = FOUNDATION_COLLECTIONS.get(resource)
        if model not in APPROVAL_MODELS:
            self._error(422, "ASSET_FOUNDATION_APPROVAL_RESOURCE_INVALID")

        def apply():
            _, profile = self._ready(workspace, "maintenance.approve")
            row = self._get(model, workspace, identity, lock=True)
            self._version(row.version, expected)
            subject = self._foundation_mutable_target(workspace, row.candidate_id, row.asset_id)
            self._current_foundation(workspace, row, subject)
            self._sod(profile, "maintenance_author_cannot_approve", row.created_by)
            if payload.action == "approve" and row.status == "DRAFT":
                row.status, row.approved_by, row.approved_at = "APPROVED", self.actor_id, utc_now()
            elif payload.action == "ready_for_cmms" and model is MaintenancePlanTemplate and row.status == "APPROVED":
                for pin in row.task_references:
                    self._foundation_task(workspace, pin, subject)
                row.status = "READY_FOR_CMMS"
            else:
                self._error(409, "ASSET_FOUNDATION_TRANSITION_INVALID")
            return self._record(row, "FOUNDATION_" + payload.action.upper(), payload.reason, changed=True)

        return self._write("foundation.action." + resource, workspace, payload, key, apply, identity, expected)

    def _current_foundation(self, workspace, row, subject, asof=None):
        at = instant(asof)
        self._asset_pinned_profile(row)
        if row.source_hash != asset_hash(row):
            self._error(409, "ASSET_FOUNDATION_INTEGRITY_CHANGED")
        self._foundation_row_subject(row, subject)
        if any(instant(value) > at for value in (row.created_at, row.updated_at, row.effective_from)):
            self._error(409, "ASSET_FOUNDATION_NOT_EFFECTIVE_AT_OBSERVATION")
        if row.effective_to and instant(row.effective_to) <= at:
            self._error(409, "ASSET_FOUNDATION_EXPIRED")
        if not applicability_matches(row.applicability, subject):
            self._error(409, "ASSET_FOUNDATION_APPLICABILITY_CHANGED")
        newer = self.db.scalar(
            self._scoped(type(row), workspace)
            .where(type(row).supersedes_id == row.id, type(row).created_at <= at, type(row).effective_from <= at)
            .limit(1)
        )
        if newer is not None:
            self._error(409, "ASSET_FOUNDATION_SUPERSEDED")
        if getattr(row, "approved_at", None) and instant(row.approved_at) > at:
            self._error(409, "ASSET_FOUNDATION_APPROVAL_NOT_YET_RECORDED")
        if getattr(row, "vendor_id", None):
            self._foundation_vendor(row.vendor_id)
        for field in ("document_references", "technical_references", "safety_procedure_references"):
            refs = getattr(row, field, None)
            if refs:
                self._docs(workspace, refs, at)
        if isinstance(row, AssetDocumentMapping):
            requirement = self._foundation_parent(AssetDocumentRequirement, workspace, row.requirement_id, subject, at)
            document = self._foundation_document(workspace, row.document_reference, at)
            engineering = (
                self._foundation_exact_source(workspace, row.engineering_reference, subject, at)
                if row.engineering_reference
                else {}
            )
            if requirement.category == "AS_BUILT" and not exact_as_built(document, engineering):
                self._error(409, "ASSET_AS_BUILT_REVISION_OR_SUBJECT_CHANGED")
        if isinstance(row, AssetWarranty) and row.start_reference:
            self._foundation_exact_source(workspace, row.start_reference, subject, at)
        if isinstance(row, AssetSpareMapping):
            requirement = self._foundation_parent(SparePartRequirement, workspace, row.requirement_id, subject, at)
            self._foundation_exact_source(workspace, row.material_reference, subject, at)
            material = self._get(ProcurementMaterialItem, workspace, row.material_item_id)
            if not (row.uom == material.uom == requirement.uom):
                self._error(409, "ASSET_SPARE_NATIVE_UOM_CHANGED")
        if isinstance(row, AssetBOM):
            for component in row.components_json:
                self._foundation_exact_source(workspace, component["material_reference"], subject, at)
                material = self._get(ProcurementMaterialItem, workspace, component["material_item_id"])
                if material.uom != component["uom"]:
                    self._error(409, "ASSET_BOM_NATIVE_UOM_CHANGED")
        if isinstance(row, MaintenanceStrategy):
            self._foundation_strategy(
                workspace, {"class_reference": row.class_reference, "scope_reference": row.scope_reference}, subject, at
            )
        if isinstance(row, TaskTemplate):
            strategy = self._foundation_parent(
                MaintenanceStrategy, workspace, row.strategy_id, subject, at, approved=True
            )
            if row.strategy_reference != self._foundation_pin(strategy):
                self._error(409, "ASSET_MAINTENANCE_STRATEGY_PIN_CHANGED")
        if isinstance(row, MaintenancePlanTemplate):
            for pin in row.task_references:
                self._foundation_task(workspace, pin, subject, at)
        if isinstance(row, TrainingEvidence):
            requirement = self._foundation_parent(TrainingRequirement, workspace, row.requirement_id, subject, at)
            if row.target_role_reference != requirement.target_role_reference or row.vendor_id != requirement.vendor_id:
                self._error(409, "ASSET_TRAINING_SUBJECT_ROLE_VENDOR_CHANGED")
        return row

    def foundation_collection(self, workspace, resource, *, candidate_id=None, asset_id=None, limit=50, after_id=0):
        self._ready(workspace, "read")
        model = FOUNDATION_COLLECTIONS.get(resource)
        if model is None:
            self._error(404, "ASSET_FOUNDATION_RESOURCE_NOT_FOUND")
        query = self._scoped(model, workspace)
        if candidate_id is not None or asset_id is not None:
            self._foundation_target(workspace, candidate_id, asset_id)
            query = query.where(model.candidate_id == candidate_id, model.asset_id == asset_id)
        rows = list(self.db.scalars(query.where(model.id > after_id).order_by(model.id).limit(limit + 1)))
        return {
            "items": [self._out(row) for row in rows[:limit]],
            "next_cursor": rows[limit - 1].id if len(rows) > limit else None,
        }

    def foundation_detail(self, workspace, resource, identity):
        self._ready(workspace, "read")
        if resource not in FOUNDATION_COLLECTIONS:
            self._error(404, "ASSET_FOUNDATION_RESOURCE_NOT_FOUND")
        return self._out(self._get(FOUNDATION_COLLECTIONS[resource], workspace, identity))

    def _foundation_collect(self, workspace, subject, asof):
        data, errors = {}, []
        candidate = (
            subject.get("candidate_id")
            if subject.get("subject_kind") != "ASSET"
            else subject.get("adopted_candidate_id")
        )
        asset = subject.get("asset_id") or (subject.get("id") if subject.get("subject_kind") == "ASSET" else None)
        for resource, model in FOUNDATION_COLLECTIONS.items():
            targets = []
            adopted_pins = self._foundation_adopted_pins(subject, resource) if asset else {}
            if candidate:
                targets.append(
                    and_(model.candidate_id == candidate, model.id.in_(adopted_pins))
                    if asset
                    else model.candidate_id == candidate
                )
            if asset:
                targets.append(model.asset_id == asset)
            if not targets:
                data[resource] = []
                continue
            rows = list(
                self.db.scalars(
                    self._scoped(model, workspace)
                    .where(or_(*targets), model.created_at <= asof, model.effective_from <= asof)
                    .order_by(model.version, model.id)
                )
            )
            latest = {}
            for row in rows:
                latest[(row.candidate_id, row.asset_id, row.code)] = row
            found = {row.id for row in rows if row.candidate_id == candidate and row.asset_id is None}
            for identity in adopted_pins.keys() - found:
                errors.append(
                    {
                        "code": f"FOUNDATION:{resource}:{identity}",
                        "state": "BROKEN_REFERENCE",
                        "detail": "ASSET_ADOPTED_FOUNDATION_REFERENCE_MISSING",
                        "references": [adopted_pins[identity]],
                    }
                )
            data[resource] = []
            for row in latest.values():
                try:
                    self._current_foundation(workspace, row, subject, asof)
                    data[resource].append(row)
                except HTTPException as error:
                    if error.status_code not in {403, 404, 409, 422}:
                        raise
                    errors.append(
                        {
                            "code": f"FOUNDATION:{resource}:{row.id}",
                            "state": "BROKEN_REFERENCE" if error.status_code == 404 else "STALE",
                            "detail": str(error.detail),
                            "references": [self._foundation_pin(row)],
                        }
                    )
        return data, errors

    def _documentation_checks(self, data, profile):
        requirements = data["document-requirements"]
        mappings = data["documents"]
        mapped = {row.requirement_id for row in mappings}
        checks = []
        required_categories = set(profile.content_json.get("required_document_categories", []))
        required_categories.update(row.category for row in requirements if row.mandatory)
        for category in sorted(required_categories | {"O_M_MANUAL", "AS_BUILT"}):
            selected = [row for row in requirements if row.category == category and row.mandatory]
            ready = bool(selected) and all(row.id in mapped for row in selected)
            if category not in required_categories:
                ready = True
            checks.append(
                foundation_check(
                    category,
                    ready,
                    "Exact applicable CDE revisions required"
                    if category in required_categories
                    else "Not mandatory in published profile",
                    [self._foundation_pin(row) for row in selected],
                )
            )
        for requirement in requirements:
            if requirement.mandatory:
                checks.append(
                    foundation_check(f"DOCUMENT:{requirement.id}", requirement.id in mapped, requirement.category)
                )
        return checks

    def _documentation_readiness(self, workspace, subjectkind, identity, asof=None):
        _, profile = self._ready(workspace, "read")
        at = instant(asof)
        if at > utc_now():
            self._error(422, "ASSET_FUTURE_READINESS_FORBIDDEN")
        subject = self._foundation_subject(workspace, subjectkind, identity, at)
        data, errors = self._foundation_collect(workspace, subject, at)
        document_errors = [
            row
            for row in errors
            if row["code"].startswith(("FOUNDATION:documents:", "FOUNDATION:document-requirements:"))
        ]
        checks = self._documentation_checks(data, profile) + document_errors
        snapshot = _json(
            {
                "subject": subject,
                "documents": [self._out(row) for row in data["documents"]],
                "requirements": [self._out(row) for row in data["document-requirements"]],
            }
        )
        return {
            "state": foundation_state(checks),
            "observed_at": iso(at),
            "checks": checks,
            "snapshot": snapshot,
            "basis_hash": _hash(snapshot),
            "authority": "DOCUMENTATION_PREPARATION_ONLY",
        }

    def _foundation_readiness(self, workspace, subject, stage, asof=None):
        _, profile = self._ready(workspace, "read")
        at = instant(asof)
        if at > utc_now():
            self._error(422, "ASSET_FUTURE_READINESS_FORBIDDEN")
        if stage not in {"ASSET", "DOCUMENTATION", "OPERATIONS", "CMMS"}:
            self._error(422, "ASSET_FOUNDATION_STAGE_INVALID")
        if not isinstance(subject, dict):
            subject = self._foundation_target(
                workspace, getattr(subject, "candidate_id", None), getattr(subject, "asset_id", None), at
            )
        subject = dict(subject)
        if not subject.get("candidate_id") and subject.get("subject_kind") == "CANDIDATE":
            subject["candidate_id"] = subject["id"]
        if not subject.get("asset_id") and subject.get("subject_kind") == "ASSET":
            subject["asset_id"] = subject["id"]
        data, errors = self._foundation_collect(workspace, subject, at)
        checks = self._documentation_checks(data, profile) + errors
        required = profile.content_json.get("foundation_required_stages", {})
        mandatory = set(required.get(stage, [])) if isinstance(required, dict) else set(required)
        if stage in {"OPERATIONS", "CMMS"}:
            mandatory.update(profile.content_json.get("required_operations_foundation", []))
            for policy, code in (
                ("warranty_required", "WARRANTY"),
                ("spares_required", "SPARES"),
                ("required_operating_procedures", "OPERATING_PROCEDURES"),
                ("required_training", "TRAINING"),
                ("required_staffing", "STAFFING"),
            ):
                if profile.content_json.get(policy) is True:
                    mandatory.add(code)
        warrant = [row for row in data["warranties"] if row.end_date and row.end_date >= at.date()]
        spare_requirements = data["spare-requirements"]
        spare_ids = {row.requirement_id for row in data["spares"]}
        spares = bool(spare_requirements) and all(row.id in spare_ids for row in spare_requirements)
        plans = [row for row in data["maintenance-plan-templates"] if row.status in {"APPROVED", "READY_FOR_CMMS"}]
        training_requirements = [row for row in data["training-requirements"] if row.mandatory]
        completed = {
            row.requirement_id
            for row in data["training"]
            if row.evidence_status in profile.content_json.get("training_complete_statuses", ["COMPLETED", "VERIFIED"])
        }
        training = bool(training_requirements) and all(row.id in completed for row in training_requirements)
        procedures = [row for row in data["procedures"] if row.mandatory]
        staffing = data["staffing-gaps"]
        outcomes = {
            "WARRANTY": bool(warrant),
            "SPARES": spares,
            "MAINTENANCE": bool(plans),
            "OPERATING_PROCEDURES": bool(procedures),
            "TRAINING": training,
            "STAFFING": bool(staffing) and all(row.available_capacity >= row.required_capacity for row in staffing),
        }
        for code, ready in outcomes.items():
            checks.append(
                foundation_check(
                    code,
                    ready if code in mandatory else True,
                    "Governed current foundation evidence required"
                    if code in mandatory
                    else "Not mandatory in published stage profile",
                )
            )
        snapshot = _json(
            {
                "subject": subject,
                "stage": stage,
                "documents": [self._out(row) for row in data["documents"]],
                "document_requirements": [self._out(row) for row in data["document-requirements"]],
                "warranty": [self._out(row) for row in data["warranties"]],
                "spares": [self._out(row) for row in data["spares"]],
                "spare_requirements": [self._out(row) for row in spare_requirements],
                "maintenance": {
                    "strategies": [self._out(row) for row in data["maintenance-strategies"]],
                    "tasks": [self._out(row) for row in data["maintenance-task-templates"]],
                    "plans": [self._out(row) for row in data["maintenance-plan-templates"]],
                },
                "boms": [self._out(row) for row in data["boms"]],
                "meters": [self._out(row) for row in data["meters"]],
                "training": [self._out(row) for row in data["training"]],
                "training_requirements": [self._out(row) for row in data["training-requirements"]],
                "procedures": [self._out(row) for row in procedures],
                "staffing": [self._out(row) for row in staffing],
            }
        )
        return {
            "state": foundation_state(checks),
            "observed_at": iso(at),
            "checks": checks,
            "snapshot": snapshot,
            "basis_hash": _hash(snapshot),
            "authority": "FOUNDATION_PREPARATION_NOT_MAINTENANCE_OR_CMMS",
        }

    def _operations_foundation_snapshot(self, workspace, asset_id, as_of=None):
        subject = self._foundation_subject(workspace, "ASSET", asset_id, as_of)
        return self._foundation_readiness(workspace, subject, "OPERATIONS", as_of)
