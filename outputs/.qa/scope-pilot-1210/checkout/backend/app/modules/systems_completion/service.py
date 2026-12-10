"""Completion commands reuse O1 scope, the operational receipt ledger and CDE."""

from copy import deepcopy
from decimal import Decimal, InvalidOperation

from fastapi import HTTPException
from sqlalchemy import inspect, select

from app.core.time import utc_now
from app.domain.models import SecurityEvent, WorkspaceModuleSetting
from app.modules.enterprise_structure.permissions import require_enterprise_permission
from app.modules.quality.service import QualityService
from app.modules.quality.sources import instant
from app.modules.scope_foundation.service import ScopeFoundationService
from app.modules.systems_completion.models import (
    CompletionCheckSheet,
    CompletionCheckSheetExecution,
    CompletionHistory,
    CompletionItem,
    CompletionMapping,
    CompletionPackage,
    CompletionPunchItem,
    CompletionRequirement,
    CompletionSubsystem,
    CompletionSystem,
    MechanicalCompletionCertificate,
    SystemBoundary,
    SystemizationPlan,
    completion_hash,
)
from app.modules.systems_completion.permissions import ACTIONS, require_completion_schema
from app.modules.systems_completion.profiles import CompletionProfilesMixin
from app.modules.systems_completion.sources import CompletionSourceMixin

COLLECTIONS = {
    "systemization-plans": SystemizationPlan,
    "systems": CompletionSystem,
    "subsystems": CompletionSubsystem,
    "boundaries": SystemBoundary,
    "mappings": CompletionMapping,
    "packages": CompletionPackage,
    "items": CompletionItem,
    "requirements": CompletionRequirement,
    "check-sheets": CompletionCheckSheet,
    "check-sheet-executions": CompletionCheckSheetExecution,
    "punch": CompletionPunchItem,
    "mechanical-completion": MechanicalCompletionCertificate,
    "history": CompletionHistory,
}
DEFINITIONS = {SystemizationPlan, CompletionSystem, CompletionSubsystem, CompletionPackage, CompletionCheckSheet}
REQUIREMENT_EVIDENCE = {
    "CONSTRUCTION": "SOURCE",
    "QUALITY_ACCEPTANCE": "SOURCE",
    "INSPECTION": "SOURCE",
    "TEST": "SOURCE",
    "CHECK_SHEET": "CHECK_SHEET",
}
MAPPING_SOURCE_KINDS = {
    "SCOPE": {"SCOPE"},
    "PLAN": {"PLAN"},
    "AWP": {"CWA", "CWP", "IWP"},
    "TAG": {"FIELD_EQUIPMENT_REFERENCE", "MATERIAL_ITEM"},
    "VENDOR_DOCUMENT": {"MATERIAL_RECEIPT_LINE", "PROCUREMENT_PO"},
}


def definition_duty(resource):
    return "completion.prepare" if resource in {"packages", "check-sheets"} else "system.edit"


def package_children_snapshot(requirements, items):
    return [{"entity_type": "CompletionItem", "snapshot": item} for item in items] + [
        {"entity_type": "CompletionRequirement", "snapshot": requirement} for requirement in requirements
    ]


def package_children_match(snapshot, requirements, items):
    if not isinstance(snapshot, list):
        return False
    if all(isinstance(entry, dict) and "entity_type" not in entry for entry in snapshot):
        # Pre-hardening isolated fixtures retain their original requirements.
        # Their items remain protected by the existing frozen-child SQL guards
        # and are now explicitly revalidated in completion readiness.
        return snapshot == requirements
    return snapshot == package_children_snapshot(requirements, items)


def uncovered_completion_items(items, requirements):
    covered = {row.item_id for row in requirements if row.mandatory and row.item_id is not None}
    return {row.id for row in items} - covered


def completion_module_enabled(enabled, settings):
    """Independent UI entry switches must not disable the other shared domain."""
    groups = (
        {"systems-completion", "systems-completion-manager", "systems_completion"},
        {"commissioning", "commissioning-manager"},
    )
    return any(
        not any(settings.get(key) is False for key in group)
        and (bool(group.intersection(enabled)) or any(settings.get(key) is True for key in group))
        for group in groups
    )


class CompletionService(CompletionProfilesMixin, CompletionSourceMixin, QualityService):
    def _require_schema(self):
        require_completion_schema(self.db)

    def _project(self, workspace):
        self._require_schema()
        project = ScopeFoundationService._project(self, workspace)
        keys = {
            "systems-completion",
            "systems-completion-manager",
            "systems_completion",
            "commissioning",
            "commissioning-manager",
        }
        data = project.defaults_json or {}
        metadata = {**data, **(data.get("_enterprise") or {})}
        settings = dict(
            self.db.execute(
                select(WorkspaceModuleSetting.module_key, WorkspaceModuleSetting.enabled).where(
                    WorkspaceModuleSetting.tenant_id == self.tenant_id,
                    WorkspaceModuleSetting.workspace_id == workspace,
                    WorkspaceModuleSetting.module_key.in_(keys),
                )
            ).all()
        )
        if project.status.lower() != "active" or not completion_module_enabled(
            metadata.get("enabled_modules") or [], settings
        ):
            self._error(409, "COMPLETION_ACTIVE_ENABLED_PROJECT_REQUIRED")
        return project

    def _permission(self, action, workspace=None):
        if self.access_context is None:
            return
        if action not in self._permission_contexts:
            self._permission_contexts[action] = require_enterprise_permission(
                self.db, self.tenant_id, self.actor_id, f"systems_completion.{action}", bootstrap=False
            )
        access = self._permission_contexts[action]
        if action.startswith("admin.") and not access.organization_wide:
            self._error(403, "COMPLETION_ORGANIZATION_SCOPE_REQUIRED")
        if workspace is not None:
            self._scope(workspace, access)

    def allowed_actions(self, workspace=None):
        result = []
        for action in ACTIONS:
            try:
                self._permission(action, workspace)
                result.append(action)
            except HTTPException as error:
                if error.status_code != 403:
                    raise
        return result

    def _ready(self, workspace, action):
        project = self._read_project(workspace)
        self._permission(action, project)
        operational = self._operational()
        operational._operable(workspace)
        operational._policy_ready(project, operational._effective_profile(project))
        profile = self._completion_profile(project)
        if profile is None:
            self._error(409, "COMPLETION_PUBLISHED_PROFILE_REQUIRED")
        return project, profile

    def configuration(self, workspace):
        project = self._read_project(workspace)
        profile = self._completion_profile(project)
        return {
            "profile": self._profile_out(profile) if profile else None,
            "allowed_actions": self.allowed_actions(project),
        }

    def _out(self, row, exclude=()):
        return ScopeFoundationService._out(row, exclude)

    def _event(self, action, identity, metadata, *, outcome="success"):
        self.db.add(
            SecurityEvent(
                tenant_id=self.tenant_id,
                user_id=self.actor_id,
                event_type=f"systems_completion.{action}",
                outcome=outcome,
                target_type="SystemsCompletion",
                target_id=identity,
                metadata_json=deepcopy(metadata),
            )
        )

    def _record(self, row, event, reason, *, changed=False):
        old_version = row.version if changed else None
        old_state = inspect(row).attrs.status.history.deleted if hasattr(row, "status") else []
        if changed:
            row.version += 1
            row.updated_by, row.updated_at = self.actor_id, utc_now()
            row.source_hash = completion_hash(row)
        self.db.flush()
        data = self._out(row)
        self.db.add(
            CompletionHistory(
                **self._base(row.project_workspace_id),
                entity_type=type(row).__name__,
                entity_id=row.id,
                entity_version=row.version,
                previous_version=old_version,
                previous_state=old_state[0] if old_state else None,
                new_state=getattr(row, "status", None),
                event_type=event,
                reason=reason,
                snapshot_json=data,
            )
        )
        self._event(
            event,
            row.id,
            {
                "workspace": row.project_workspace_id,
                "version": row.version,
                "previous_version": old_version,
                "reason": reason,
                "entity": type(row).__name__,
                "source_hash": row.source_hash,
            },
        )
        return data

    def _write(self, command, workspace, payload, key, apply, identity=None, expected=None):
        self._clear_source_memo()
        project = self._project(workspace)

        def locked():
            self.db.refresh(project, with_for_update=True)
            return apply()

        try:
            result = self._command(
                f"systems_completion.{command}",
                key,
                {"workspace": workspace, "id": identity, "expected": expected, **payload.model_dump(mode="json")},
                locked,
            )
        finally:
            self._clear_source_memo()
        return self._redact(workspace, result)

    def _certificate_type(self, profile, kind):
        if kind not in profile.content_json["certificate_types"]:
            self._error(422, "COMPLETION_CERTIFICATE_TYPE_NOT_CONFIGURED")

    def _sod(self, profile, rule, *actors):
        body = profile.content_json if hasattr(profile, "content_json") else profile
        if body["separation_of_duties"].get(rule, True) and self.actor_id in actors:
            self._error(403, "COMPLETION_INDEPENDENT_DECISION_REQUIRED")

    def _target(self, workspace, system_id, subsystem_id=None):
        system = self._get(CompletionSystem, workspace, system_id)
        self._current_definition(workspace, system)
        if subsystem_id:
            subsystem = self._get(CompletionSubsystem, workspace, subsystem_id)
            self._current_definition(workspace, subsystem)
            if subsystem.system_id != system.id:
                self._error(422, "COMPLETION_SUBSYSTEM_PARENT_MISMATCH")
        return system

    def _current_definition(self, workspace, row, as_of=None):
        if (
            row.status != "APPROVED"
            or row.approved_at is None
            or row.approved_at > instant(as_of)
            or row.effective_date > instant(as_of).date()
        ):
            self._error(409, "COMPLETION_APPROVED_EFFECTIVE_DEFINITION_REQUIRED")
        self._current(workspace, row, as_of)
        if isinstance(row, CompletionSystem):
            self._current_definition(
                workspace, self._get(SystemizationPlan, workspace, row.systemization_plan_id), as_of
            )
            current, seen = row, {row.id}
            while current.parent_system_id:
                current = self._get(CompletionSystem, workspace, current.parent_system_id)
                if current.id in seen or current.status != "APPROVED":
                    self._error(409, "COMPLETION_SYSTEM_PARENT_CYCLE_OR_UNAPPROVED")
                seen.add(current.id)
                self._current(workspace, current, as_of)
        elif isinstance(row, (CompletionSubsystem, CompletionPackage)):
            self._current_definition(workspace, self._get(CompletionSystem, workspace, row.system_id), as_of)
            if isinstance(row, CompletionPackage) and row.subsystem_id:
                subsystem = self._get(CompletionSubsystem, workspace, row.subsystem_id)
                if subsystem.system_id != row.system_id:
                    self._error(409, "COMPLETION_PACKAGE_PARENT_MISMATCH")
                self._current_definition(workspace, subsystem, as_of)
        return row

    def _docs(self, workspace, pins, as_of=None):
        return [self._document(workspace, pin, as_of=as_of) for pin in pins]

    def _reference_or_source(self, workspace, value, as_of=None):
        data = value.model_dump() if hasattr(value, "model_dump") else value
        if "target_kind" not in data:
            return self._source(workspace, data, as_of)
        result = self._reference(workspace, data)
        if as_of is not None:
            self._reference_effective(workspace, result, as_of)
        return result

    def _scope_mapping_extent(self, workspace, pin, quantity, uom, as_of=None):
        from app.modules.scope_foundation.models import ScopeItem

        identity = pin.get("target_id") or pin.get("source_id")
        row = self._get(ScopeItem, workspace, identity)
        native = row.approved_quantity if row.approved_quantity is not None else row.current_quantity
        native = Decimal(str(native))
        selected = native if quantity is None else Decimal(str(quantity))
        if not native.is_finite() or not selected.is_finite() or selected <= 0 or selected > native:
            self._error(422, "COMPLETION_MAPPING_QUANTITY_EXCEEDS_CANONICAL_SCOPE")
        if quantity is not None and uom != row.unit:
            self._error(422, "COMPLETION_MAPPING_CANONICAL_UOM_REQUIRED")
        self._reference_effective(workspace, {"target_kind": "SCOPE", "target_id": identity}, as_of)
        return {"scope_id": identity, "quantity": selected, "uom": row.unit}

    def _package(self, workspace, identity, system_id=None, subsystem_id=None, *, draft=False):
        row = self._get(CompletionPackage, workspace, identity)
        if (system_id and row.system_id != system_id) or row.subsystem_id != subsystem_id:
            self._error(422, "COMPLETION_PACKAGE_TARGET_MISMATCH")
        if draft:
            if row.status != "DRAFT":
                self._error(409, "COMPLETION_PACKAGE_FROZEN")
        else:
            self._current_definition(workspace, row)
        return row

    def collection(
        self, workspace, resource, *, limit=50, after_id=0, system_id=None, subsystem_id=None, package_id=None
    ):
        self._read_project(workspace)
        model = self.collections[resource] if hasattr(self, "collections") else COLLECTIONS[resource]
        statement = self._scoped(model, workspace).where(model.id > after_id)
        for name, value in (("system_id", system_id), ("subsystem_id", subsystem_id), ("package_id", package_id)):
            if value is not None and hasattr(model, name):
                statement = statement.where(getattr(model, name) == value)
        rows = list(self.db.scalars(statement.order_by(model.id).limit(limit + 1)))
        return {
            "items": [
                self._redact(
                    workspace,
                    self._out(
                        row,
                        exclude={
                            "snapshot_json",
                            "requirements_snapshot",
                            "template_snapshot",
                            "procedure_snapshot",
                            "test_snapshot",
                            "responses",
                            "measurements",
                        },
                    ),
                )
                | {"details_available": True}
                for row in rows[:limit]
            ],
            "next_cursor": rows[limit - 1].id if len(rows) > limit else None,
        }

    def detail(self, workspace, resource, identity):
        self._read_project(workspace)
        return self._redact(workspace, self._out(self._get(self.collections[resource], workspace, identity)))

    def _definition_values(self, workspace, resource, payload):
        _, profile = self._ready(workspace, definition_duty(resource))
        model = COLLECTIONS[resource]
        data = payload.model_dump(exclude={"reason"})
        data["document_references"] = self._docs(workspace, payload.document_references)
        if model is CompletionSystem:
            self._current_definition(workspace, self._get(SystemizationPlan, workspace, payload.systemization_plan_id))
            self._catalog(profile, "system_types", payload.system_type)
            self._person(payload.responsible_user_id)
            if payload.parent_system_id:
                self._target(workspace, payload.parent_system_id)
        elif model in {CompletionSubsystem, CompletionPackage}:
            self._target(workspace, payload.system_id, getattr(payload, "subsystem_id", None))
            self._person(payload.responsible_user_id)
            if model is CompletionPackage:
                self._catalog(profile, "completion_types", payload.completion_type)
        elif model is CompletionCheckSheet:
            self._catalog(profile, "check_sheet_types", payload.sheet_type)
            data["items"] = [item.model_dump(mode="json") for item in payload.items]
        if data.get("location_reference"):
            data["location_reference"] = self._reference(workspace, payload.location_reference)
        return data, profile

    def create_definition(self, workspace, resource, payload, key):
        def apply():
            data, profile = self._definition_values(workspace, resource, payload)
            model = COLLECTIONS[resource]
            row = self._new(model, workspace, **data, **self._profile_pin(profile))
            return self._record(row, "DEFINITION_CREATED", payload.reason)

        return self._write("definition.create." + resource, workspace, payload, key, apply)

    def update_definition(self, workspace, resource, identity, payload, expected, key):
        def apply():
            row = self._get(COLLECTIONS[resource], workspace, identity, lock=True)
            self._version(row.version, expected)
            if row.status != "DRAFT":
                self._error(409, "COMPLETION_DRAFT_DEFINITION_REQUIRED")
            data, profile = self._definition_values(workspace, resource, payload)
            immutable = {
                "code",
                "system_code",
                "subsystem_code",
                "package_code",
                "systemization_plan_id",
                "system_id",
                "subsystem_id",
                "parent_system_id",
            }
            if any(key in data and data[key] != getattr(row, key) for key in immutable):
                self._error(409, "COMPLETION_DEFINITION_IDENTITY_IMMUTABLE")
            for name, value in (data | self._profile_pin(profile)).items():
                setattr(row, name, value)
            return self._record(row, "DEFINITION_UPDATED", payload.reason, changed=True)

        self._ready(workspace, definition_duty(resource))
        return self._write("definition.update." + resource, workspace, payload, key, apply, identity, expected)

    def definition_action(self, workspace, resource, identity, payload, expected, key):
        def apply():
            _, profile = self._ready(
                workspace, "system.approve" if payload.action == "approve" else definition_duty(resource)
            )
            row = self._get(COLLECTIONS[resource], workspace, identity, lock=True)
            self._version(row.version, expected)
            if payload.action == "successor":
                self._current_definition(workspace, row)
                data = {
                    column.name: deepcopy(getattr(row, column.name))
                    for column in row.__table__.columns
                    if column.name
                    not in {
                        "id",
                        "tenant_id",
                        "project_workspace_id",
                        "created_by",
                        "created_at",
                        "updated_by",
                        "updated_at",
                        "source_hash",
                        "version",
                        "configuration_id",
                        "configuration_hash",
                    }
                }
                data.update(
                    status="DRAFT",
                    revision=row.revision + 1,
                    supersedes_id=row.id,
                    submitted_by=None,
                    submitted_at=None,
                    approved_by=None,
                    approved_at=None,
                )
                if "requirements_snapshot" in data:
                    data["requirements_snapshot"] = []
                return self._record(
                    self._new(type(row), workspace, **data, **self._profile_pin(profile)),
                    "DEFINITION_SUCCESSOR",
                    payload.reason,
                )
            if payload.action == "submit" and row.status == "DRAFT":
                row.status, row.submitted_by, row.submitted_at = "SUBMITTED", self.actor_id, utc_now()
            elif payload.action == "approve" and row.status == "SUBMITTED":
                self._sod(profile, "definition_author_cannot_approve", row.created_by, row.submitted_by)
                if isinstance(row, CompletionPackage):
                    requirements = list(
                        self.db.scalars(
                            self._scoped(CompletionRequirement, workspace)
                            .where(CompletionRequirement.package_id == row.id)
                            .order_by(CompletionRequirement.sequence)
                        )
                    )
                    if not requirements:
                        self._error(409, "COMPLETION_REQUIREMENTS_REQUIRED")
                    items = list(
                        self.db.scalars(
                            self._scoped(CompletionItem, workspace)
                            .where(CompletionItem.package_id == row.id)
                            .order_by(CompletionItem.id)
                        )
                    )
                    if not items or uncovered_completion_items(items, requirements):
                        self._error(409, "COMPLETION_ITEM_MANDATORY_REQUIREMENT_COVERAGE_REQUIRED")
                    row.requirements_snapshot = package_children_snapshot(
                        [self._out(item) for item in requirements], [self._out(item) for item in items]
                    )
                if isinstance(row, CompletionSystem):
                    self._current_definition(
                        workspace, self._get(SystemizationPlan, workspace, row.systemization_plan_id)
                    )
                elif isinstance(row, (CompletionSubsystem, CompletionPackage)):
                    self._target(workspace, row.system_id, getattr(row, "subsystem_id", None))
                row.status, row.approved_by, row.approved_at = "APPROVED", self.actor_id, utc_now()
            else:
                self._error(409, "COMPLETION_DEFINITION_TRANSITION_INVALID")
            return self._record(row, "DEFINITION_" + payload.action.upper(), payload.reason, changed=True)

        return self._write("definition.action." + resource, workspace, payload, key, apply, identity, expected)

    def create_component(self, workspace, resource, payload, expected, key):
        def apply():
            _, profile = self._ready(
                workspace, "system.edit" if resource in {"boundaries", "mappings"} else "completion.prepare"
            )
            self._target(workspace, payload.system_id, payload.subsystem_id)
            data = payload.model_dump(exclude={"reason"})
            if hasattr(payload, "document_references"):
                data["document_references"] = self._docs(workspace, payload.document_references)
            if resource in {"boundaries", "mappings"}:
                data["effective_at"] = instant(payload.effective_at)
                if data["effective_at"] > utc_now():
                    self._error(422, "COMPLETION_FUTURE_FACT_FORBIDDEN")
                model = COLLECTIONS[resource]
                code_key = "boundary_code" if resource == "boundaries" else "mapping_code"
                prior = self.db.scalar(
                    self._scoped(model, workspace)
                    .where(model.system_id == payload.system_id, getattr(model, code_key) == data[code_key])
                    .order_by(model.version.desc())
                    .limit(1)
                )
                self._version(prior.version if prior else 0, expected)
                if (prior.id if prior else None) != payload.supersedes_id:
                    self._error(409, "COMPLETION_STREAM_PREDECESSOR_REQUIRED")
                data["version"] = prior.version + 1 if prior else 1
                if resource == "boundaries":
                    self._catalog(profile, "boundary_types", payload.boundary_type)
                    data["interface_references"] = [
                        self._reference_or_source(workspace, pin, payload.effective_at)
                        for pin in payload.interface_references
                    ]
                else:
                    data["target_reference"] = self._reference_or_source(
                        workspace, payload.target_reference, payload.effective_at
                    )
                    kind = data["target_reference"].get("target_kind") or data["target_reference"].get("source_type")
                    if kind not in MAPPING_SOURCE_KINDS[payload.mapping_type]:
                        self._error(422, "COMPLETION_MAPPING_PAIR_INVALID")
                    if kind == "SCOPE":
                        self._scope_mapping_extent(
                            workspace, data["target_reference"], payload.quantity, payload.uom, payload.effective_at
                        )
            else:
                self._package(workspace, payload.package_id, payload.system_id, payload.subsystem_id, draft=True)
                if resource == "items":
                    self._catalog(profile, "completion_item_types", payload.item_type)
                    data["source_references"] = [
                        self._reference_or_source(workspace, pin) for pin in payload.source_references
                    ]
                else:
                    self._catalog(profile, "completion_requirement_types", payload.requirement_type)
                    self._requirement_evidence_pair(payload.requirement_type, payload.evidence_kind)
                    if (
                        payload.item_id
                        and self._get(CompletionItem, workspace, payload.item_id).package_id != payload.package_id
                    ):
                        self._error(422, "COMPLETION_REQUIREMENT_ITEM_PARENT_MISMATCH")
                    if payload.source_reference:
                        data["source_reference"] = self._source(workspace, payload.source_reference)
                    if payload.document_reference:
                        data["document_reference"] = self._document(workspace, payload.document_reference)
                    if payload.mandatory and payload.evidence_kind == "ATTESTATION":
                        self._error(422, "COMPLETION_MANDATORY_ATTESTATION_NOT_SUFFICIENT")
            data.pop("reason", None)
            if resource == "mappings":
                data["reason"] = payload.reason
            row = self._new(COLLECTIONS[resource], workspace, **data, **self._profile_pin(profile))
            return self._record(row, "COMPONENT_CREATED", payload.reason)

        return self._write("component.create." + resource, workspace, payload, key, apply, expected=expected)

    def _requirement_evidence_pair(self, requirement_type, evidence_kind):
        expected = REQUIREMENT_EVIDENCE.get(requirement_type)
        if expected is not None and evidence_kind != expected:
            self._error(422, "COMPLETION_REQUIREMENT_EVIDENCE_KIND_MISMATCH")

    def _check_execution_evidence(self, workspace, row, as_of=None, *, accepted=True):
        """Validate the complete frozen execution, not just its top-level PDF."""
        at = instant(as_of)
        if row.created_at > at or row.executed_at > at or row.source_hash != completion_hash(row):
            self._error(409, "COMPLETION_CHECK_EXECUTION_INTEGRITY_OR_TIME_INVALID")
        self._pinned_profile(row)
        if accepted and (
            row.status != "ACCEPTED"
            or row.result != "PASS"
            or row.accepted_at is None
            or row.accepted_at > at
            or row.verified_at is None
            or row.verified_at > at
        ):
            self._error(409, "COMPLETION_INDEPENDENT_CURRENT_CHECK_ACCEPTANCE_REQUIRED")
        self._target(workspace, row.system_id, row.subsystem_id)
        self._package(workspace, row.package_id, row.system_id, row.subsystem_id)
        template = self._get(CompletionCheckSheet, workspace, row.template_id)
        self._current_definition(workspace, template, at)
        if (
            row.template_version != template.version
            or row.template_hash != template.source_hash
            or row.template_snapshot != self._out(template)
        ):
            self._error(409, "COMPLETION_CHECK_TEMPLATE_STALE")
        for pin in row.document_references:
            self._document(workspace, pin, as_of=at)
        for response in row.responses:
            for pin in response.get("evidence_references", []):
                self._document(workspace, pin, as_of=at)
        for pin in row.source_references:
            self._source(workspace, pin, at)
        for identity in row.requirement_ids:
            requirement = self._get(CompletionRequirement, workspace, identity)
            if requirement.package_id != row.package_id:
                self._error(409, "COMPLETION_CHECK_REQUIREMENT_PACKAGE_MISMATCH")
        return row

    def _punch_verification(self, workspace, row, pin, *, package_domain="COMPLETION"):
        source = self._source(workspace, pin)
        facts = source.get("facts", {})
        kind = source.get("source_type")
        if kind in {"QUALITY_INSPECTION", "QUALITY_TEST"}:
            if facts.get("status") != "CLOSED" or facts.get("result") != "PASS":
                self._error(409, "COMPLETION_PUNCH_PASS_VERIFICATION_REQUIRED")
        elif kind == "QUALITY_ACCEPTANCE":
            if facts.get("status") != "APPROVED":
                self._error(409, "COMPLETION_PUNCH_PASS_VERIFICATION_REQUIRED")
        elif kind == "CHECK_SHEET_EXECUTION":
            if facts.get("status") != "ACCEPTED" or facts.get("result") != "PASS":
                self._error(409, "COMPLETION_PUNCH_PASS_VERIFICATION_REQUIRED")
        elif kind in {"FUNCTIONAL_TEST_EXECUTION", "COMMISSIONING_EXECUTION", "PRECOMMISSIONING_EXECUTION"}:
            if facts.get("status") != "PASSED":
                self._error(409, "COMPLETION_PUNCH_PASS_VERIFICATION_REQUIRED")
        else:
            self._error(422, "COMPLETION_CONFORMITY_VERIFICATION_REQUIRED")
        if kind.startswith("QUALITY_"):
            subject = facts.get("subject_reference", {})
            scope_id = subject.get("facts", {}).get("scope_item_id")
            target = {"system_id": row.system_id, "subsystem_id": row.subsystem_id, "package_id": row.package_id}
            mappings = self._effective_mappings(workspace, target, utc_now())
            extents = self._mapping_extents(workspace, mappings, utc_now())
            if scope_id not in extents or not self._mapped_iwp(
                workspace, mappings, subject.get("facts", {}).get("iwp_id")
            ):
                self._error(409, "COMPLETION_PUNCH_VERIFICATION_TARGET_MISMATCH")
            original = (getattr(row, "quality_reference", None) or {}).get("facts", {}).get("subject_reference", {})
            if original and tuple(
                original.get(key) for key in ("source_type", "source_id", "source_version", "source_hash")
            ) != tuple(subject.get(key) for key in ("source_type", "source_id", "source_version", "source_hash")):
                self._error(409, "COMPLETION_PUNCH_VERIFICATION_SUBJECT_MISMATCH")
        elif (facts.get("system_id"), facts.get("subsystem_id")) != (row.system_id, row.subsystem_id):
            self._error(409, "COMPLETION_PUNCH_VERIFICATION_TARGET_MISMATCH")
        elif (
            row.package_id
            and (
                kind == "CHECK_SHEET_EXECUTION"
                and package_domain == "COMPLETION"
                or kind in {"FUNCTIONAL_TEST_EXECUTION", "COMMISSIONING_EXECUTION"}
                and package_domain == "COMMISSIONING"
                or kind == "PRECOMMISSIONING_EXECUTION"
                and package_domain == "PRECOMMISSIONING"
            )
            and facts.get("package_id") != row.package_id
        ):
            self._error(409, "COMPLETION_PUNCH_VERIFICATION_TARGET_MISMATCH")
        return source

    def issue_mc(self, workspace, payload, expected, key):
        def apply():
            _, profile = self._ready(workspace, "mc.approve")
            self._certificate_type(profile, "MC")
            target = {
                "system_id": payload.system_id,
                "subsystem_id": payload.subsystem_id,
                "package_id": payload.package_id,
            }
            snapshot = self.evaluate_readiness(workspace, "COMPLETION", target, as_of=payload.effective_at)
            if snapshot["state"] != "READY":
                self._error(409, "COMPLETION_MC_READINESS_REQUIRED")
            self._sod(profile, "mc_preparer_cannot_approve", *snapshot.get("preparer_ids", []))
            previous = (
                self._get(MechanicalCompletionCertificate, workspace, payload.supersedes_id)
                if payload.supersedes_id
                else None
            )
            self._version(previous.version if previous else 0, expected)
            if previous and (previous.system_id, previous.subsystem_id, previous.package_id) != (
                payload.system_id,
                payload.subsystem_id,
                payload.package_id,
            ):
                self._error(422, "COMPLETION_CERTIFICATE_SUCCESSOR_TARGET_MISMATCH")
            row = self._new(
                MechanicalCompletionCertificate,
                workspace,
                system_id=payload.system_id,
                subsystem_id=payload.subsystem_id,
                package_id=payload.package_id,
                certificate_code=payload.certificate_code,
                effective_at=instant(payload.effective_at),
                scope_boundary=snapshot.get("boundaries", []),
                snapshot_json=snapshot,
                document_references=self._docs(workspace, payload.document_references, payload.effective_at),
                approved_by=self.actor_id,
                approved_at=utc_now(),
                supersedes_id=payload.supersedes_id,
                **self._profile_pin(profile),
            )
            return self._record(row, "MECHANICAL_COMPLETION_ISSUED", payload.reason)

        return self._write("mc.issue", workspace, payload, key, apply, expected=expected)

    def create_check_execution(self, workspace, payload, key):
        def apply():
            _, profile = self._ready(workspace, "completion.prepare")
            self._target(workspace, payload.system_id, payload.subsystem_id)
            self._package(workspace, payload.package_id, payload.system_id, payload.subsystem_id)
            template = self._get(CompletionCheckSheet, workspace, payload.template_id)
            self._current_definition(workspace, template, payload.executed_at)
            if payload.template_version not in {None, template.version} or payload.template_hash not in {
                None,
                template.source_hash,
            }:
                self._error(409, "COMPLETION_FROZEN_TEMPLATE_PIN_CHANGED")
            if instant(payload.executed_at) > utc_now():
                self._error(422, "COMPLETION_FUTURE_OBSERVATION_FORBIDDEN")
            responses = {row.code: row for row in payload.responses}
            if len(responses) != len(payload.responses) or set(responses) - {row["code"] for row in template.items}:
                self._error(422, "COMPLETION_CHECK_RESPONSE_CODES_INVALID")
            captured, passed = [], True
            for criterion in template.items:
                response = responses.get(criterion["code"])
                if response is None:
                    if criterion["required"]:
                        self._error(422, "COMPLETION_REQUIRED_CHECK_RESPONSE_MISSING")
                    continue
                if criterion["evidence_required"] and not response.evidence_references:
                    self._error(422, "COMPLETION_CHECK_EVIDENCE_REQUIRED")
                value = response.value
                kind = criterion["response_type"]
                if kind == "NUMERIC":
                    try:
                        number = Decimal(str(value))
                    except (InvalidOperation, ValueError):
                        self._error(422, "COMPLETION_FINITE_NUMERIC_RESPONSE_REQUIRED")
                    if not number.is_finite():
                        self._error(422, "COMPLETION_FINITE_NUMERIC_RESPONSE_REQUIRED")
                    valid = (criterion["lower_limit"] is None or number >= Decimal(str(criterion["lower_limit"]))) and (
                        criterion["upper_limit"] is None or number <= Decimal(str(criterion["upper_limit"]))
                    )
                elif kind == "BOOLEAN":
                    if not isinstance(value, bool):
                        self._error(422, "COMPLETION_BOOLEAN_RESPONSE_REQUIRED")
                    valid = value
                elif kind == "PASS_FAIL":
                    if value not in {"PASS", "FAIL"}:
                        self._error(422, "COMPLETION_PASS_FAIL_RESPONSE_REQUIRED")
                    valid = value == "PASS"
                else:
                    valid = isinstance(value, str) and bool(value.strip())
                if criterion["required"]:
                    passed = passed and valid
                captured.append(
                    response.model_dump(mode="json")
                    | {"evidence_references": self._docs(workspace, response.evidence_references, payload.executed_at)}
                )
            for identity in payload.requirement_ids:
                if self._get(CompletionRequirement, workspace, identity).package_id != payload.package_id:
                    self._error(422, "COMPLETION_CHECK_REQUIREMENT_PACKAGE_MISMATCH")
            if payload.supersedes_id:
                old = self._get(CompletionCheckSheetExecution, workspace, payload.supersedes_id)
                if old.status not in {"ACCEPTED", "REJECTED"} or (old.package_id, old.template_id) != (
                    payload.package_id,
                    payload.template_id,
                ):
                    self._error(409, "COMPLETION_CHECK_SUCCESSOR_INVALID")
            row = self._new(
                CompletionCheckSheetExecution,
                workspace,
                system_id=payload.system_id,
                subsystem_id=payload.subsystem_id,
                package_id=payload.package_id,
                template_id=template.id,
                template_version=template.version,
                template_hash=template.source_hash,
                template_snapshot=self._out(template),
                execution_code=payload.execution_code,
                executed_at=instant(payload.executed_at),
                responses=captured,
                requirement_ids=list(payload.requirement_ids),
                source_references=[
                    self._source(workspace, pin, payload.executed_at) for pin in payload.source_references
                ],
                document_references=self._docs(workspace, payload.document_references, payload.executed_at),
                result="PASS" if passed else "FAIL",
                supersedes_id=payload.supersedes_id,
                **self._profile_pin(profile),
            )
            return self._record(row, "CHECK_EXECUTION_CREATED", payload.reason)

        return self._write("check.create", workspace, payload, key, apply)

    def check_action(self, workspace, identity, payload, expected, key):
        def apply():
            _, profile = self._ready(
                workspace,
                "completion.verify" if payload.action in {"verify", "accept", "reject"} else "completion.prepare",
            )
            row = self._get(CompletionCheckSheetExecution, workspace, identity, lock=True)
            self._version(row.version, expected)
            self._check_execution_evidence(workspace, row, accepted=False)
            transitions = {
                "ready": ("DRAFT", "READY"),
                "start": ("READY", "IN_PROGRESS"),
                "submit": ("IN_PROGRESS", "SUBMITTED"),
                "verify": ("SUBMITTED", "VERIFIED"),
                "accept": ("VERIFIED", "ACCEPTED"),
            }
            if payload.action == "reject" and row.status in {"SUBMITTED", "VERIFIED"}:
                self._sod(profile, "completion_executor_cannot_verify", row.created_by)
                row.status = "REJECTED"
            else:
                if payload.action not in transitions:
                    self._error(409, "COMPLETION_CHECK_TRANSITION_INVALID")
                old, new = transitions[payload.action]
                if row.status != old:
                    self._error(409, "COMPLETION_CHECK_TRANSITION_INVALID")
                if payload.action == "verify":
                    self._sod(profile, "completion_executor_cannot_verify", row.created_by)
                    row.verified_by, row.verified_at = self.actor_id, utc_now()
                if payload.action == "accept":
                    self._sod(profile, "completion_verifier_cannot_accept", row.created_by, row.verified_by)
                    if row.result != "PASS":
                        self._error(409, "COMPLETION_PASSED_CHECK_REQUIRED")
                    row.accepted_by, row.accepted_at = self.actor_id, utc_now()
                row.status = new
            return self._record(row, "CHECK_" + payload.action.upper(), payload.reason, changed=True)

        return self._write("check.action", workspace, payload, key, apply, identity, expected)

    def create_punch(self, workspace, payload, key):
        def apply():
            _, profile = self._ready(workspace, "completion.prepare")
            self._target(workspace, payload.system_id, payload.subsystem_id)
            if payload.package_id:
                self._package(workspace, payload.package_id, payload.system_id, payload.subsystem_id)
            if payload.category not in profile.content_json["punch_categories"]:
                self._error(422, "COMPLETION_PUNCH_CATEGORY_NOT_CONFIGURED")
            self._person(payload.responsible_user_id)
            data = payload.model_dump(exclude={"reason", "document_references", "quality_reference"})
            if payload.quality_reference and payload.quality_reference.source_type not in {
                "QUALITY_PUNCH",
                "QUALITY_NCR",
            }:
                self._error(422, "COMPLETION_TYPED_QUALITY_PUNCH_REFERENCE_REQUIRED")
            row = self._new(
                CompletionPunchItem,
                workspace,
                **data,
                quality_reference=self._source(workspace, payload.quality_reference)
                if payload.quality_reference
                else None,
                document_references=self._docs(workspace, payload.document_references),
                **self._profile_pin(profile),
            )
            return self._record(row, "COMPLETION_PUNCH_CREATED", payload.reason)

        return self._write("punch.create", workspace, payload, key, apply)

    def punch_action(self, workspace, identity, payload, expected, key):
        def apply():
            _, profile = self._ready(
                workspace, "completion.verify" if payload.action == "close" else "completion.prepare"
            )
            row = self._get(CompletionPunchItem, workspace, identity, lock=True)
            self._version(row.version, expected)
            if payload.action == "start" and row.status == "OPEN":
                row.status = "IN_PROGRESS"
            elif payload.action == "complete" and row.status == "IN_PROGRESS" and payload.document_references:
                row.completion_document_references = self._docs(workspace, payload.document_references)
                row.status, row.completed_by, row.completed_at = "READY_FOR_VERIFICATION", self.actor_id, utc_now()
            elif (
                payload.action == "close" and row.status == "READY_FOR_VERIFICATION" and payload.verification_reference
            ):
                self._sod(profile, "punch_owner_cannot_verify", row.responsible_user_id)
                self._sod(profile, "punch_completer_cannot_verify", row.completed_by)
                if payload.verification_reference.source_type not in {
                    "QUALITY_ACCEPTANCE",
                    "QUALITY_INSPECTION",
                    "QUALITY_TEST",
                    "CHECK_SHEET_EXECUTION",
                    "FUNCTIONAL_TEST_EXECUTION",
                }:
                    self._error(422, "COMPLETION_CONFORMITY_VERIFICATION_REQUIRED")
                row.verification_reference = self._punch_verification(workspace, row, payload.verification_reference)
                row.status, row.closed_by, row.closed_at = "CLOSED", self.actor_id, utc_now()
            else:
                self._error(409, "COMPLETION_PUNCH_TRANSITION_INVALID")
            return self._record(row, "COMPLETION_PUNCH_" + payload.action.upper(), payload.reason, changed=True)

        return self._write("punch.action", workspace, payload, key, apply, identity, expected)
