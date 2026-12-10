"""Governed maintenance execution; no native writes, inventory, costing or CMMS IO."""

from copy import deepcopy

from fastapi import HTTPException
from sqlalchemy import func, inspect, select, text

from app.core.time import utc_now
from app.domain.models import SecurityEvent, UserAccount, WorkspaceModuleSetting
from app.modules.asset_information.base import BaseAssetService
from app.modules.asset_information.foundation_models import MaintenancePlanTemplate, MeterDefinition, TaskTemplate
from app.modules.asset_information.models import AssetEquipment, AssetVersion, FunctionalLocation
from app.modules.asset_information.service import AssetInformationService
from app.modules.basic_data.service import _hash
from app.modules.enterprise_structure.permissions import require_enterprise_permission
from app.modules.maintenance_management.models import (
    COLLECTIONS,
    ConditionReading,
    FailureEvent,
    MaintenanceHistory,
    MaintenanceRequest,
    MeterReading,
    PMDueEvent,
    PreventiveMaintenanceSchedule,
    ResourceUsage,
    ServiceReturn,
    TaskExecution,
    WorkCompletion,
    WorkOrder,
)
from app.modules.maintenance_management.permissions import ACTIONS, require_maintenance_schema
from app.modules.maintenance_management.policy import assert_independent, next_work_status, pm_compliance
from app.modules.operational_context.service import OperationalContextService
from app.modules.procurement_foundation.materials_models import ProcurementMaterialItem

MODULE_KEYS = {"maintenance", "maintenance-management", "maintenance_management"}


class MaintenanceManagementService(BaseAssetService):
    collections = COLLECTIONS

    def _require_schema(self):
        if not getattr(self, "_maintenance_schema_confirmed", False):
            require_maintenance_schema(self.db)
            self._maintenance_schema_confirmed = True

    def _permission(self, action, workspace=None):
        if action not in ACTIONS:
            self._error(403, "MAINTENANCE_DUTY_NOT_GRANTED")
        if self.access_context is None:
            return  # Trusted in-process tests only; HTTP owners always supply RBAC context.
        if action not in self._permission_contexts:
            self._permission_contexts[action] = require_enterprise_permission(
                self.db, self.tenant_id, self.actor_id, f"maintenance_management.{action}", bootstrap=False
            )
        if workspace is not None:
            self._scope(workspace, self._permission_contexts[action])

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

    def _project(self, workspace):
        self._require_schema()
        project = OperationalContextService._project(self, workspace)
        settings = dict(
            self.db.execute(
                select(WorkspaceModuleSetting.module_key, WorkspaceModuleSetting.enabled).where(
                    WorkspaceModuleSetting.tenant_id == self.tenant_id,
                    WorkspaceModuleSetting.workspace_id == workspace,
                    WorkspaceModuleSetting.module_key.in_(MODULE_KEYS),
                )
            ).all()
        )
        metadata = project.defaults_json or {}
        enabled = set(metadata.get("enabled_modules", [])) | set(
            (metadata.get("_enterprise") or {}).get("enabled_modules", [])
        )
        if (
            project.status.lower() != "active"
            or any(value is False for value in settings.values())
            or not (enabled.intersection(MODULE_KEYS) or any(value is True for value in settings.values()))
        ):
            self._error(409, "MAINTENANCE_ACTIVE_ENABLED_PROJECT_REQUIRED")
        return project

    def _ready(self, workspace, action):
        project = self._read_project(workspace)
        self._permission(action, project)
        operational = self._operational()
        operational._operable(workspace)
        operational._policy_ready(project, operational._effective_profile(project))
        profile = self._asset_profile(project)
        if profile is None:
            self._error(409, "MAINTENANCE_PUBLISHED_ASSET_PROFILE_REQUIRED")
        return project, profile

    def _event(self, action, identity, metadata, *, outcome="success"):
        self.db.add(
            SecurityEvent(
                tenant_id=self.tenant_id,
                user_id=self.actor_id,
                event_type=f"maintenance_management.{action}",
                outcome=outcome,
                target_type="MaintenanceManagement",
                target_id=identity,
                metadata_json=deepcopy(metadata),
            )
        )

    def _append_history(self, row, event, reason, old_version=None, old_state=None):
        history = MaintenanceHistory(
            **self._new(
                row.project_workspace_id,
                self._asset_configuration(row.configuration_id),
                asset_id=getattr(row, "asset_id", None),
                functional_location_id=getattr(row, "functional_location_id", None),
                work_order_id=row.id if isinstance(row, WorkOrder) else getattr(row, "work_order_id", None),
                entity_type=type(row).__name__,
                entity_id=row.id,
                entity_version=row.version,
                event_type=event,
                reason=reason,
                snapshot_json=self._out(row),
            )
        )
        # Child work facts inherit canonical subject references from their work order.
        if history.work_order_id and history.asset_id is None:
            work = self._get(WorkOrder, row.project_workspace_id, history.work_order_id)
            history.asset_id, history.functional_location_id = work.asset_id, work.functional_location_id
        self._materialize(history)
        self.db.add(history)
        self._event(
            event,
            row.id,
            {
                "workspace": row.project_workspace_id,
                "entity": type(row).__name__,
                "reason": reason,
                "version": row.version,
                "previous_version": old_version,
            },
        )

    def _write(self, command, workspace, payload, key, apply, identity=None, expected=None):
        project = self._read_project(workspace)

        def locked():
            self.db.refresh(project, with_for_update=True)
            return apply()

        return self._command(
            f"maintenance_management.{command}",
            key,
            {"workspace": workspace, "id": identity, "expected": expected, **payload.model_dump(mode="json")},
            locked,
        )

    def _run(self, command, workspace, payload, key, expected, apply, identity=None):
        def authorized():
            _, profile = self._ready(workspace, command)
            return apply(profile)

        return self._write(command, workspace, payload, key, authorized, identity, expected)

    @staticmethod
    def _pin(row):
        return {"id": row.id, "version": row.version, "source_hash": row.source_hash}

    def _subject(self, workspace, asset_id=None, location_id=None):
        asset = self._get(AssetEquipment, workspace, asset_id) if asset_id else None
        if asset:
            if asset.status != "ACTIVE" or not asset.current_version_id:
                self._error(409, "MAINTENANCE_ACTIVE_ASSET_REQUIRED")
            if location_id and location_id != asset.functional_location_id:
                self._error(422, "MAINTENANCE_ASSET_LOCATION_MISMATCH")
            location_id = asset.functional_location_id
        if location_id is None:
            self._error(422, "MAINTENANCE_CANONICAL_SUBJECT_REQUIRED")
        location = self._get(FunctionalLocation, workspace, location_id)
        if location.status != "APPROVED" or not location.current_version_id:
            self._error(409, "MAINTENANCE_APPROVED_LOCATION_REQUIRED")
        snapshot = {"location": self._pin(location), "asset": self._pin(asset) if asset else None}
        if asset:
            version = self._get(AssetVersion, workspace, asset.current_version_id)
            if version.asset_id != asset.id:
                self._error(409, "MAINTENANCE_ASSET_VERSION_MISMATCH")
            snapshot["asset_version"] = self._pin(version)
        return asset_id, location_id, snapshot

    def _subject_values(self, workspace, asset_id=None, location_id=None):
        asset, location, snapshot = self._subject(workspace, asset_id, location_id)
        return {"asset_id": asset, "functional_location_id": location, "subject_snapshot": snapshot}

    def _fresh_subject(self, row):
        snapshot = self._subject(row.project_workspace_id, row.asset_id, row.functional_location_id)[2]
        if snapshot != row.subject_snapshot:
            self._error(409, "MAINTENANCE_SUBJECT_STALE")

    def _user(self, identity, workspace):
        user = self.db.scalar(
            select(UserAccount).where(
                UserAccount.tenant_id == self.tenant_id, UserAccount.id == identity, UserAccount.status == "active"
            )
        )
        if user is None:
            self._error(422, "MAINTENANCE_ACTIVE_TENANT_USER_REQUIRED")
        access = require_enterprise_permission(
            self.db, self.tenant_id, identity, "operational_context.read", bootstrap=False
        )
        self._scope(self._read_project(workspace), access)
        return user

    def _observed(self, value, earliest=None):
        value = self._instant(value)
        if value > utc_now() or (earliest and value < earliest):
            self._error(422, "MAINTENANCE_INVALID_OBSERVATION_TIME")
        return value

    def _documents(self, workspace, documents):
        return [self._document(workspace, document) for document in documents]

    def _foundation_for_asset(self, workspace, model, identity, asset):
        fact = self._get(model, workspace, identity)
        # Reuse the native read provider, including exact adopted candidate pins,
        # applicability, configuration hash, supersession and document currency.
        # The O4B command has already authorized actor and project before here.
        native = AssetInformationService(self.db, self.tenant_id, self.actor_id)
        subject = native._foundation_target(workspace, asset_id=asset.id)
        native._current_foundation(workspace, fact, subject)
        return fact

    def _fresh_work_origins(self, row):
        recurring = row.origin_snapshot.get("recurrence_due_id")
        occurrence = row.origin_snapshot.get("occurrence_id")
        if (recurring or occurrence) and self._recurring_origin(row.project_workspace_id, recurring, row.asset_id, None if recurring else occurrence) != row.origin_snapshot:
            self._error(409, "MAINTENANCE_RECURRING_ORIGIN_STALE")
        for field, model in (
            ("request_id", MaintenanceRequest),
            ("due_event_id", PMDueEvent),
            ("failure_event_id", FailureEvent),
        ):
            identity = getattr(row, field)
            if identity is not None:
                source = self._get(model, row.project_workspace_id, identity)
                self._fresh_subject(source)
                if self._pin(source) != row.origin_snapshot.get(field):
                    self._error(409, "MAINTENANCE_ORIGIN_STALE")
                if isinstance(source, PMDueEvent):
                    schedule = self._get(PreventiveMaintenanceSchedule, row.project_workspace_id, source.schedule_id)
                    asset = self._get(AssetEquipment, row.project_workspace_id, row.asset_id)
                    if self._template(row.project_workspace_id, schedule.template_id, asset) != row.origin_snapshot.get(
                        "job_plan"
                    ):
                        self._error(409, "MAINTENANCE_JOB_PLAN_STALE")

    def _template(self, workspace, identity, asset):
        template = self._foundation_for_asset(workspace, MaintenancePlanTemplate, identity, asset)
        if template.status not in {"APPROVED", "READY_FOR_CMMS"}:
            self._error(409, "MAINTENANCE_APPROVED_TEMPLATE_REQUIRED")
        tasks = []
        for pin in template.task_references:
            task = self._foundation_for_asset(workspace, TaskTemplate, pin.get("id") or pin.get("source_id"), asset)
            if (
                task.status != "APPROVED"
                or task.version != pin.get("version", pin.get("source_version"))
                or task.source_hash != pin.get("source_hash")
            ):
                self._error(409, "MAINTENANCE_TEMPLATE_TASK_STALE")
            tasks.append(self._out(task))
        if not tasks:
            self._error(409, "MAINTENANCE_TEMPLATE_TASKS_REQUIRED")
        return {"template": self._pin(template), "tasks": tasks}

    def configuration(self, workspace):
        project = self._read_project(workspace)
        profile = self._asset_profile(project)
        return {
            "recurrence_available": inspect(self.db.connection()).has_table("maintenance_counter_segments"),
            "recovery_available": inspect(self.db.connection()).has_table("maintenance_task_successors"),
            "allowed_actions": self.allowed_actions(project),
            "profile": self._profile_out(profile) if profile else None,
            "profile_authority": "O4A_PROVENANCE_ONLY",
            "sod_waivable": False,
            "automatic_actual_cost": False,
            "automatic_inventory_transactions": False,
            "external_cmms_writeback": False,
        }

    def dashboard(self, workspace):
        self._read_project(workspace)
        return {
            "counts": {
                name: self.db.scalar(self._scoped(model, workspace).with_only_columns(func.count(model.id)))
                for name, model in COLLECTIONS.items()
            },
            "authority": "MAINTENANCE_WORK_EXECUTION_NOT_COST_INVENTORY_P6_OR_EXTERNAL_CMMS",
            "automatic_native_writes": False,
        }

    def targets(self, workspace, limit=100, after_user_id=0):
        self._read_project(workspace)
        models = {
            "assets": AssetEquipment,
            "locations": FunctionalLocation,
            "plan_templates": MaintenancePlanTemplate,
            "meters": MeterDefinition,
            "materials": ProcurementMaterialItem,
        }
        data = {
            name: [
                self._out(row)
                for row in self.db.scalars(self._scoped(model, workspace).order_by(model.id).limit(limit))
            ]
            for name, model in models.items()
        }
        users = self.db.scalars(
            select(UserAccount).where(UserAccount.tenant_id == self.tenant_id, UserAccount.status == "active",
                                      UserAccount.id > after_user_id).order_by(UserAccount.id).limit(limit + 1)
        ).all()
        data["users"] = [{"id": row.id, "full_name": row.full_name} for row in users[:limit]]
        data["next_user_id"] = users[limit - 1].id if len(users) > limit else None
        data["documents"] = self.document_targets(workspace, limit, 0)
        return data

    def collection(self, workspace, resource, limit=50, after_id=0, asset_id=None, work_order_id=None):
        self._read_project(workspace)
        model = COLLECTIONS.get(resource)
        if model is None:
            self._error(404, "MAINTENANCE_COLLECTION_NOT_FOUND")
        query = self._scoped(model, workspace).where(model.id > after_id)
        for field, identity in (("asset_id", asset_id), ("work_order_id", work_order_id)):
            if identity is not None and hasattr(model, field):
                query = query.where(getattr(model, field) == identity)
        rows = list(self.db.scalars(query.order_by(model.id).limit(limit + 1)))
        return {
            "items": [self._out(row) for row in rows[:limit]],
            "next_after_id": rows[limit - 1].id if len(rows) > limit else None,
        }

    def detail(self, workspace, resource, identity):
        self._read_project(workspace)
        model = COLLECTIONS.get(resource)
        if model is None:
            self._error(404, "MAINTENANCE_COLLECTION_NOT_FOUND")
        return self._out(self._get(model, workspace, identity))

    def create_request(self, workspace, payload, key, expected):
        def apply(profile):
            self._version(0, expected)
            row = MaintenanceRequest(
                **self._new(
                    workspace,
                    profile,
                    code=payload.code.upper(),
                    description=payload.description,
                    priority=payload.priority,
                    **self._subject_values(workspace, payload.asset_id, payload.functional_location_id),
                )
            )
            return self._record(row, "request.recorded", payload.reason)

        return self._run("request.prepare", workspace, payload, key, expected, apply)

    def create_schedule(self, workspace, payload, key, expected):
        def apply(profile):
            self._version(0, expected)
            subject = self._subject_values(workspace, payload.asset_id)
            asset = self._get(AssetEquipment, workspace, payload.asset_id)
            row = PreventiveMaintenanceSchedule(
                **self._new(
                    workspace,
                    profile,
                    code=payload.code.upper(),
                    description=payload.description,
                    template_id=payload.template_id,
                    template_snapshot=self._template(workspace, payload.template_id, asset),
                    due_at=self._instant(payload.due_at),
                    **subject,
                )
            )
            return self._record(row, "pm.prepared", payload.reason)

        return self._run("pm.prepare", workspace, payload, key, expected, apply)

    def schedule_action(self, workspace, identity, action, payload, key, expected):
        duty = "pm.approve" if action == "approve" else "pm.prepare"

        def apply(profile):
            row = self._get(PreventiveMaintenanceSchedule, workspace, identity, lock=True)
            self._version(row.version, expected)
            self._fresh_subject(row)
            asset = self._get(AssetEquipment, workspace, row.asset_id)
            if self._template(workspace, row.template_id, asset) != row.template_snapshot:
                self._error(409, "MAINTENANCE_TEMPLATE_STALE")
            if action == "approve":
                if row.status != "DRAFT":
                    self._error(409, "MAINTENANCE_DRAFT_SCHEDULE_REQUIRED")
                self._independent(row.created_by)
                row.status, row.approved_by, row.approved_at = "APPROVED", self.actor_id, utc_now()
                return self._record(row, "pm.approved", payload.reason, changed=True)
            if action != "generate-due-event" or row.status != "APPROVED":
                self._error(409, "MAINTENANCE_APPROVED_SCHEDULE_REQUIRED")
            if row.due_at > utc_now():
                self._error(409, "MAINTENANCE_SCHEDULE_NOT_DUE")
            event = PMDueEvent(
                **self._new(
                    workspace,
                    profile,
                    schedule_id=row.id,
                    schedule_reference=self._pin(row),
                    due_at=row.due_at,
                    asset_id=row.asset_id,
                    functional_location_id=row.functional_location_id,
                    subject_snapshot=deepcopy(row.subject_snapshot),
                )
            )
            return self._record(event, "pm.due_explicitly_generated", payload.reason)

        return self._run(duty, workspace, payload, key, expected, apply, identity)

    def _recurring_origin(self, workspace, due_id, asset_id, occurrence_id=None):
        if not inspect(self.db.connection()).has_table("maintenance_recurrence_dues"):
            self._error(409, "PM_RECURRENCE_MIGRATION_REQUIRED")
        if occurrence_id and not self.db.scalar(text("SELECT to_regclass('uq_o4b1_occurrence_order') IS NOT NULL")):
            self._error(409, "PM_ADVANCE_MIGRATION_REQUIRED")
        lookup = "o.id=:id" if occurrence_id else "d.id=:id"
        row = self.db.execute(text("SELECT r.schedule_id,r.source_version,r.source_hash,r.id rule_id,o.id occurrence_id "
            "FROM maintenance_recurrence_occurrences o LEFT JOIN maintenance_recurrence_dues d ON o.id=d.occurrence_id "
            "JOIN maintenance_recurrence_rules r ON r.id=o.rule_id WHERE r.version=2 AND "+lookup+" AND o.tenant_id=:tenant "
            "AND o.workspace_id=:w"), {"id": occurrence_id or due_id, "tenant": self.tenant_id, "w": workspace}).mappings().first()
        if not row:
            self._error(404, "PM_RECURRING_DUE_NOT_FOUND")
        source = self._get(PreventiveMaintenanceSchedule, workspace, row["schedule_id"])
        self._fresh_subject(source)
        if source.asset_id != asset_id or (source.version, source.source_hash) != (row["source_version"], row["source_hash"]):
            self._error(409, "PM_RECURRING_SOURCE_MISMATCH")
        job = self._template(workspace, source.template_id, self._get(AssetEquipment, workspace, asset_id))
        if job != source.template_snapshot:
            self._error(409, "MAINTENANCE_TEMPLATE_STALE")
        return {**({"recurrence_due_id": due_id} if due_id else {}), "recurrence_rule_id": row["rule_id"],
                "occurrence_id": row["occurrence_id"], "job_plan": job}

    def create_work_order(self, workspace, payload, key, expected):
        def apply(profile):
            self._version(0, expected)
            subject = self._subject_values(workspace, payload.asset_id, payload.functional_location_id)
            self._user(payload.responsible_user_id, workspace)
            origins = self._recurring_origin(workspace, payload.recurrence_due_id, payload.asset_id, payload.recurrence_occurrence_id) if payload.recurrence_due_id or payload.recurrence_occurrence_id else {}
            for field, model in (
                ("request_id", MaintenanceRequest),
                ("due_event_id", PMDueEvent),
                ("failure_event_id", FailureEvent),
            ):
                identity = getattr(payload, field)
                if identity is not None:
                    source = self._get(model, workspace, identity)
                    self._fresh_subject(source)
                    if (
                        source.asset_id != subject["asset_id"]
                        or source.functional_location_id != subject["functional_location_id"]
                    ):
                        self._error(422, "MAINTENANCE_ORIGIN_SUBJECT_MISMATCH")
                    origins[field] = self._pin(source)
                    if isinstance(source, PMDueEvent):
                        schedule = self._get(PreventiveMaintenanceSchedule, workspace, source.schedule_id)
                        origins["job_plan"] = deepcopy(schedule.template_snapshot)
            row = WorkOrder(
                **self._new(
                    workspace,
                    profile,
                    code=payload.code.upper(),
                    description=payload.description,
                    priority=payload.priority,
                    request_id=payload.request_id,
                    due_event_id=payload.due_event_id,
                    failure_event_id=payload.failure_event_id,
                    responsible_user_id=payload.responsible_user_id,
                    planned_start=self._instant(payload.planned_start),
                    planned_finish=self._instant(payload.planned_finish),
                    origin_snapshot=origins,
                    **subject,
                )
            )
            return self._record(row, "work.prepared", payload.reason)

        return self._run("work.prepare", workspace, payload, key, expected, apply)

    def _independent(self, *actors):
        try:
            assert_independent(self.actor_id, *actors)
        except ValueError as error:
            self._error(403, str(error))

    def work_action(self, workspace, identity, action, payload, key, expected):
        duty = {
            "approve": "work.approve",
            "start": "work.execute",
            "complete": "work.complete",
            "return-service": "return_service",
            "cancel": "work.approve",
        }.get(action)
        if duty is None:
            self._error(404, "MAINTENANCE_WORK_ACTION_NOT_FOUND")

        def apply(profile):
            row = self._get(WorkOrder, workspace, identity, lock=True)
            self._version(row.version, expected)
            self._fresh_subject(row)
            self._fresh_work_origins(row)
            try:
                status = next_work_status(row.status, action)
            except ValueError as error:
                self._error(409, str(error))
            now = utc_now()
            if action == "approve":
                self._independent(row.created_by)
                row.approved_by, row.approved_at = self.actor_id, now
            elif action == "start":
                self._user(row.responsible_user_id, workspace)
                row.started_by, row.started_at = self.actor_id, now
            elif action == "complete":
                tasks = list(
                    self.db.scalars(self._scoped(TaskExecution, workspace).where(TaskExecution.work_order_id == row.id))
                )
                from app.modules.maintenance_management.recovery import history

                recoveries = {str(task.id): history(self, task) for task in tasks if task.result == "FAIL"}
                if not tasks or any(not events or events[-1]["kind"] != "PASS" for events in recoveries.values()):
                    self._error(409, "MAINTENANCE_SUCCESSFUL_TASK_EXECUTION_REQUIRED")
                planned = row.origin_snapshot.get("job_plan", {}).get("tasks", [])
                if planned and not {item["code"] for item in planned}.issubset({task.task_code for task in tasks}):
                    self._error(409, "MAINTENANCE_JOB_PLAN_TASKS_INCOMPLETE")
                evidence = self._documents(workspace, payload.evidence_documents)
                usage = list(
                    self.db.scalars(self._scoped(ResourceUsage, workspace).where(ResourceUsage.work_order_id == row.id))
                )
                for fact in [*tasks, *usage]:
                    self._documents(workspace, fact.evidence_documents)
                for events in recoveries.values():
                    for event in events:
                        self._documents(workspace, event["evidence"])
                        event["recorded_at"] = event["recorded_at"].isoformat()
                completion = WorkCompletion(
                    **self._new(
                        workspace,
                        profile,
                        work_order_id=row.id,
                        work_order_reference=self._pin(row),
                        observed_at=now,
                        completion_summary=payload.completion_summary,
                        evidence_documents=evidence,
                        execution_snapshot={
                            **({"task_recovery": recoveries} if recoveries else {}),
                            "tasks": [self._out(task) for task in tasks],
                            "usages": [self._out(item) for item in usage],
                            "subject": deepcopy(row.subject_snapshot),
                        },
                    )
                )
                self._record(completion, "work.completion_recorded", payload.reason)
                row.completed_by, row.completed_at = self.actor_id, now
            elif action == "return-service":
                self._independent(row.started_by, row.completed_by)
                completion = self.db.scalar(
                    self._scoped(WorkCompletion, workspace).where(WorkCompletion.work_order_id == row.id)
                )
                if completion is None:
                    self._error(409, "MAINTENANCE_COMPLETION_REQUIRED")
                self._documents(workspace, completion.evidence_documents)
                for events in completion.execution_snapshot.get("task_recovery", {}).values():
                    for event in events:
                        self._documents(workspace, event["evidence"])
                for fact in [
                    *completion.execution_snapshot.get("tasks", []),
                    *completion.execution_snapshot.get("usages", []),
                ]:
                    self._documents(workspace, fact.get("evidence_documents", []))
                returned = ServiceReturn(
                    **self._new(
                        workspace,
                        profile,
                        work_order_id=row.id,
                        work_order_reference=self._pin(row),
                        completion_id=completion.id,
                        completion_reference=self._pin(completion),
                        observed_at=now,
                        service_observation=payload.service_observation,
                        evidence_documents=self._documents(workspace, payload.evidence_documents),
                    )
                )
                self._record(returned, "work.service_return_recorded", payload.reason)
                row.returned_by, row.returned_at = self.actor_id, now
            row.status = status
            return self._record(row, "work." + action, payload.reason, changed=True)

        return self._run(duty, workspace, payload, key, expected, apply, identity)

    def record_meter_reading(self, workspace, payload, key, expected):
        def apply(profile):
            self._version(0, expected)
            subject = self._subject_values(workspace, payload.asset_id)
            asset = self._get(AssetEquipment, workspace, payload.asset_id)
            definition = self._foundation_for_asset(workspace, MeterDefinition, payload.meter_definition_id, asset)
            if definition.uom != payload.uom:
                self._error(422, "MAINTENANCE_METER_UNIT_MISMATCH")
            observed = self._observed(payload.observed_at, asset.activated_at)
            previous = self.db.scalar(
                self._scoped(MeterReading, workspace)
                .where(MeterReading.asset_id == asset.id, MeterReading.meter_definition_id == definition.id)
                .order_by(MeterReading.observed_at.desc())
                .limit(1)
            )
            if previous and (observed <= previous.observed_at or payload.reading_value < previous.reading_value):
                self._error(409, "MAINTENANCE_METER_READING_NOT_MONOTONIC")
            row = MeterReading(
                **self._new(
                    workspace,
                    profile,
                    meter_definition_id=definition.id,
                    definition_snapshot=self._pin(definition),
                    observed_at=observed,
                    reading_value=payload.reading_value,
                    uom=payload.uom,
                    evidence_documents=self._documents(workspace, payload.evidence_documents),
                    **subject,
                )
            )
            return self._record(row, "meter.observed", payload.reason)

        return self._run("reading.record", workspace, payload, key, expected, apply)

    def record_condition_reading(self, workspace, payload, key, expected):
        def apply(profile):
            self._version(0, expected)
            subject = self._subject_values(workspace, payload.asset_id)
            row = ConditionReading(
                **self._new(
                    workspace,
                    profile,
                    observed_at=self._observed(payload.observed_at),
                    condition_code=payload.condition_code,
                    severity=payload.severity,
                    observation=payload.observation,
                    measured_value=payload.measured_value,
                    uom=payload.uom,
                    evidence_documents=self._documents(workspace, payload.evidence_documents),
                    **subject,
                )
            )
            return self._record(row, "condition.observed", payload.reason)

        return self._run("reading.record", workspace, payload, key, expected, apply)

    def record_failure_event(self, workspace, payload, key, expected):
        def apply(profile):
            self._version(0, expected)
            row = FailureEvent(
                **self._new(
                    workspace,
                    profile,
                    code=payload.code.upper(),
                    occurred_at=self._observed(payload.occurred_at),
                    symptom=payload.symptom,
                    failure_mode=payload.failure_mode,
                    effect=payload.effect,
                    evidence_documents=self._documents(workspace, payload.evidence_documents),
                    **self._subject_values(workspace, payload.asset_id),
                )
            )
            return self._record(row, "failure.recorded", payload.reason)

        return self._run("failure.record", workspace, payload, key, expected, apply)

    def _executing(self, workspace, identity):
        work = self._get(WorkOrder, workspace, identity, lock=True)
        if work.status != "IN_PROGRESS":
            self._error(409, "MAINTENANCE_IN_PROGRESS_WORK_REQUIRED")
        self._fresh_subject(work)
        return work

    def record_task_execution(self, workspace, payload, key, expected):
        def apply(profile):
            work = self._executing(workspace, payload.work_order_id)
            self._version(work.version, expected)
            tasks = work.origin_snapshot.get("job_plan", {}).get("tasks", [])
            if tasks and payload.task_code not in {item["code"] for item in tasks}:
                self._error(422, "MAINTENANCE_TASK_NOT_IN_FROZEN_JOB_PLAN")
            row = TaskExecution(
                **self._new(
                    workspace,
                    profile,
                    work_order_id=work.id,
                    work_order_reference=self._pin(work),
                    task_code=payload.task_code,
                    sequence=payload.sequence,
                    result=payload.result,
                    observed_at=self._observed(payload.observed_at, work.started_at),
                    observation=payload.observation,
                    evidence_documents=self._documents(workspace, payload.evidence_documents),
                )
            )
            return self._record(row, "task.executed", payload.reason)

        return self._run("work.execute", workspace, payload, key, expected, apply, payload.work_order_id)

    def record_resource_usage(self, workspace, payload, key, expected):
        def apply(profile):
            work = self._executing(workspace, payload.work_order_id)
            self._version(work.version, expected)
            if payload.usage_kind == "LABOR":
                user = self._user(payload.resource_user_id, workspace)
                if payload.uom != "h":
                    self._error(422, "MAINTENANCE_LABOR_HOURS_REQUIRED")
                resource = {"user_id": user.id, "full_name": user.full_name}
            elif payload.usage_kind == "EQUIPMENT":
                equipment = self._get(AssetEquipment, workspace, payload.equipment_asset_id)
                self._subject(workspace, equipment.id)
                if payload.uom != "h":
                    self._error(422, "MAINTENANCE_EQUIPMENT_HOURS_REQUIRED")
                resource = self._pin(equipment)
            else:
                material = self._get(ProcurementMaterialItem, workspace, payload.material_item_id)
                if material.uom != payload.uom:
                    self._error(422, "MAINTENANCE_MATERIAL_UNIT_MISMATCH")
                resource = {"id": material.id, "version": material.version, "source_hash": _hash(self._out(material))}
            row = ResourceUsage(
                **self._new(
                    workspace,
                    profile,
                    work_order_id=work.id,
                    work_order_reference=self._pin(work),
                    usage_kind=payload.usage_kind,
                    quantity=payload.quantity,
                    uom=payload.uom,
                    observed_at=self._observed(payload.observed_at, work.started_at),
                    resource_user_id=payload.resource_user_id,
                    equipment_asset_id=payload.equipment_asset_id,
                    material_item_id=payload.material_item_id,
                    resource_snapshot=resource,
                    evidence_documents=self._documents(workspace, payload.evidence_documents),
                )
            )
            return self._record(row, "resource.usage_recorded", payload.reason)

        return self._run("usage.record", workspace, payload, key, expected, apply, payload.work_order_id)

    def backlog(self, workspace, limit=100):
        self._read_project(workspace)
        rows = self.db.scalars(
            self._scoped(WorkOrder, workspace)
            .where(WorkOrder.status.in_(["DRAFT", "APPROVED", "IN_PROGRESS"]))
            .order_by(WorkOrder.planned_start, WorkOrder.id)
            .limit(limit)
        )
        return {
            "items": [self._out(row) for row in rows],
            "authority": "LOCAL_MAINTENANCE_LOOK_AHEAD_NOT_P6",
            "bounded": True,
        }

    def signals(self, workspace):
        self._read_project(workspace)
        now = utc_now()
        events = self.db.scalar(
            self._scoped(PMDueEvent, workspace)
            .with_only_columns(func.count(PMDueEvent.id))
            .where(PMDueEvent.due_at <= now)
        )
        completed = self.db.scalar(
            self._scoped(WorkOrder, workspace)
            .with_only_columns(func.count(WorkOrder.id))
            .join(PMDueEvent, PMDueEvent.id == WorkOrder.due_event_id)
            .where(
                PMDueEvent.tenant_id == self.tenant_id,
                PMDueEvent.project_workspace_id == workspace,
                PMDueEvent.due_at <= now,
                WorkOrder.status.in_(["COMPLETED", "RETURNED_TO_SERVICE"]),
            )
        )
        return pm_compliance(events, completed) | {
            "failure_events": self.db.scalar(
                self._scoped(FailureEvent, workspace).with_only_columns(func.count(FailureEvent.id))
            ),
            "basis": "EXPLICIT_RECORDED_DUE_EVENTS_ONLY",
            "advanced_reliability": False,
            "automatic_work_orders": False,
        }
