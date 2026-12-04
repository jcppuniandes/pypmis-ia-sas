"""O4A infrastructure over the existing workspace, source and command authorities."""

from copy import deepcopy

from fastapi import HTTPException
from sqlalchemy import inspect, select

from app.core.time import utc_now
from app.domain.models import AdminConfiguration, Document, SecurityEvent, WorkspaceModuleSetting
from app.modules.asset_information.base_models import asset_hash
from app.modules.asset_information.infrastructure_models import AssetHistory
from app.modules.asset_information.permissions import ACTIONS, require_asset_schema
from app.modules.asset_information.profiles import AssetProfilesMixin
from app.modules.basic_data.service import _hash, _json
from app.modules.enterprise_structure.permissions import require_enterprise_permission
from app.modules.procurement_foundation.materials_models import ProcurementMaterialItem
from app.modules.scope_foundation.service import ScopeFoundationService
from app.modules.systems_completion.facade import SystemsCompletionService

MODULE_GROUPS = (
    {"asset-information", "asset-information-manager", "asset_information"},
    {"operations-readiness", "operations-readiness-cmms", "cmms-handover"},
)


def asset_module_enabled(enabled, overrides):
    return any(
        not any(overrides.get(key) is False for key in group)
        and (bool(set(enabled).intersection(group)) or any(overrides.get(key) is True for key in group))
        for group in MODULE_GROUPS
    )


class BaseAssetService(AssetProfilesMixin, SystemsCompletionService):
    """Subclass only infrastructure; native completion commands are not routed."""

    def _document(self, workspace, pin, as_of=None):
        # Reuse the canonical CDE access, binding, hash and temporal checks,
        # then enforce operational currency without changing native authority.
        # A matching attachment hash cannot revive a void/superseded document.
        result = super()._document(workspace, pin, as_of=as_of)
        document = self.db.scalar(
            select(Document).where(Document.id == result["document_id"], Document.tenant_id == self.tenant_id)
        )
        if document is None:
            self._error(404, "ASSET_CDE_DOCUMENT_NOT_FOUND")
        if document.status not in {"current", "approved", "issued"}:
            self._error(409, "ASSET_CDE_DOCUMENT_NOT_CURRENT")
        return result

    def _require_schema(self):
        if not getattr(self, "_asset_schema_confirmed", False):
            require_asset_schema(self.db)
            self._asset_schema_confirmed = True

    def _project(self, workspace):
        self._require_schema()
        project = ScopeFoundationService._project(self, workspace)
        keys = set().union(*MODULE_GROUPS)
        settings = dict(
            self.db.execute(
                select(WorkspaceModuleSetting.module_key, WorkspaceModuleSetting.enabled).where(
                    WorkspaceModuleSetting.tenant_id == self.tenant_id,
                    WorkspaceModuleSetting.workspace_id == workspace,
                    WorkspaceModuleSetting.module_key.in_(keys),
                )
            ).all()
        )
        data = project.defaults_json or {}
        metadata = data | (data.get("_enterprise") or {})
        if project.status.lower() != "active" or not asset_module_enabled(
            metadata.get("enabled_modules") or [], settings
        ):
            self._error(409, "ASSET_ACTIVE_ENABLED_PROJECT_REQUIRED")
        return project

    def _permission(self, action, workspace=None):
        if action not in ACTIONS:
            self._error(403, "ASSET_DUTY_NOT_GRANTED")
        if self.access_context is None:
            return  # Trusted in-process policy tests; API dependencies always provide a context.
        if action not in self._permission_contexts:
            self._permission_contexts[action] = require_enterprise_permission(
                self.db, self.tenant_id, self.actor_id, f"asset_information.{action}", bootstrap=False
            )
        access = self._permission_contexts[action]
        if action.startswith("admin.") and not access.organization_wide:
            self._error(403, "ASSET_ORGANIZATION_SCOPE_REQUIRED")
        if workspace is not None:
            self._scope(workspace, access)

    def allowed_actions(self, workspace=None):
        actions = []
        for action in ACTIONS:
            try:
                self._permission(action, workspace)
                actions.append(action)
            except HTTPException as error:
                if error.status_code != 403:
                    raise
        return actions

    def _ready(self, workspace, action):
        project = self._read_project(workspace)
        self._permission(action, project)
        operational = self._operational()
        operational._operable(workspace)
        operational._policy_ready(project, operational._effective_profile(project))
        profile = self._asset_profile(project)
        if profile is None:
            self._error(409, "ASSET_PUBLISHED_PROFILE_REQUIRED")
        return project, profile

    def configuration(self, workspace):
        project = self._read_project(workspace)
        profile = self._asset_profile(project)
        return {
            "profile": self._profile_out(profile) if profile else None,
            "allowed_actions": self.allowed_actions(project),
        }

    def _global_get(self, model, identity, *, lock=False):
        self._require_schema()
        query = select(model).where(model.tenant_id == self.tenant_id, model.id == identity)
        row = self.db.scalar(query.with_for_update().execution_options(populate_existing=True) if lock else query)
        if row is None:
            self._error(404, "ASSET_RECORD_NOT_FOUND")
        return row

    def _get(self, model, workspace, identity, *, lock=False):
        if not hasattr(model, "project_workspace_id"):
            return self._global_get(model, identity, lock=lock)
        query = self._scoped(model, workspace).where(model.id == identity)
        row = self.db.scalar(query.with_for_update().execution_options(populate_existing=True) if lock else query)
        if row is None:
            self._error(404, "ASSET_RECORD_NOT_FOUND")
        return row

    @staticmethod
    def _out(row, exclude=()):
        return ScopeFoundationService._out(row, exclude={"content", "source_content", *exclude})

    def _new_global(self, profile, **values):
        now = utc_now()
        return (
            {"version": 1}
            | values
            | {
                "tenant_id": self.tenant_id,
                "created_by": self.actor_id,
                "created_at": now,
                "updated_by": self.actor_id,
                "updated_at": now,
                "configuration_id": profile.id,
                "configuration_hash": profile.content_hash,
                "source_hash": "",
            }
        )

    def _new(self, workspace, profile, **values):
        return self._new_global(profile, **values) | {"project_workspace_id": workspace}

    @staticmethod
    def _materialize(row):
        for column in row.__table__.columns:
            if getattr(row, column.key, None) is None and column.default is not None:
                if column.default.is_scalar:
                    setattr(row, column.key, deepcopy(column.default.arg))
                elif column.default.is_callable:
                    setattr(row, column.key, column.default.arg(None))
        if hasattr(row, "source_hash"):
            calculated = asset_hash(row)
            if row.source_hash != calculated:
                row.source_hash = calculated

    def _event(self, action, identity, metadata, *, outcome="success"):
        self.db.add(
            SecurityEvent(
                tenant_id=self.tenant_id,
                user_id=self.actor_id,
                event_type=f"asset_information.{action}",
                outcome=outcome,
                target_type="AssetInformation",
                target_id=identity,
                metadata_json=deepcopy(metadata),
            )
        )

    def _append_history(self, row, event, reason, old_version=None, old_state=None):
        profile_id = row.configuration_id if hasattr(row, "configuration_id") else row.id
        profile_hash = row.configuration_hash if hasattr(row, "configuration_hash") else row.content_hash
        now = utc_now()
        history = AssetHistory(
            tenant_id=self.tenant_id,
            project_workspace_id=getattr(row, "project_workspace_id", None),
            version=1,
            created_by=self.actor_id,
            created_at=now,
            updated_by=self.actor_id,
            updated_at=now,
            configuration_id=profile_id,
            configuration_hash=profile_hash,
            source_hash="",
            entity_type=type(row).__name__,
            entity_id=row.id,
            entity_version=row.version,
            previous_version=old_version,
            previous_state=old_state,
            new_state=getattr(row, "status", None),
            event_type=event,
            reason=reason,
            snapshot_json=self._out(row),
        )
        self._materialize(history)
        self.db.add(history)
        self._event(
            event,
            row.id,
            {
                "workspace": getattr(row, "project_workspace_id", None),
                "entity": type(row).__name__,
                "version": row.version,
                "previous_version": old_version,
                "reason": reason,
                "source_hash": getattr(row, "source_hash", getattr(row, "content_hash", None)),
            },
        )

    def _profile_audit(self, row, event, reason):
        self._append_history(row, event, reason)

    def _record(self, row, event, reason, *, changed=False):
        if row.tenant_id != self.tenant_id:
            self._error(404, "ASSET_RECORD_NOT_FOUND")
        state = inspect(row)
        previous = state.attrs.status.history.deleted if hasattr(row, "status") else []
        old_version = row.version if changed else None
        if changed:
            row.version += 1
            row.updated_by, row.updated_at = self.actor_id, utc_now()
        self._materialize(row)
        self.db.add(row)
        self.db.flush()
        self._append_history(row, event, reason, old_version, previous[0] if previous else None)
        self.db.flush()
        return self._out(row)

    def _write(self, command, workspace, payload, key, apply, identity=None, expected=None):
        self._clear_source_memo()
        project = self._read_project(workspace)

        def locked():
            self.db.refresh(project, with_for_update=True)
            return apply()

        try:
            return self._command(
                f"asset_information.{command}",
                key,
                {"workspace": workspace, "id": identity, "expected": expected, **payload.model_dump(mode="json")},
                locked,
            )
        finally:
            self._clear_source_memo()

    def _global_write(self, command, payload, key, apply, identity=None, expected=None):
        self._require_schema()
        self._clear_source_memo()
        try:
            return self._command(
                f"asset_information.{command}",
                key,
                {"id": identity, "expected": expected, **payload.model_dump(mode="json")},
                apply,
            )
        finally:
            self._clear_source_memo()

    def _sod(self, profile, rule, *actors):
        body = profile.content_json if hasattr(profile, "content_json") else profile
        if body.get("separation_of_duties", {}).get(rule, True) is not True:
            self._error(422, "ASSET_CRITICAL_SOD_NOT_WAIVABLE")
        if self.actor_id in {actor for actor in actors if actor is not None}:
            self._error(403, "ASSET_INDEPENDENT_DECISION_REQUIRED")

    def _unit_global(self, code):
        known = set(
            self.db.scalars(
                select(ProcurementMaterialItem.uom).where(ProcurementMaterialItem.tenant_id == self.tenant_id)
            )
        )
        for content in self.db.scalars(
            select(AdminConfiguration.content_json).where(
                AdminConfiguration.tenant_id == self.tenant_id,
                AdminConfiguration.kind == "scope_profile",
                AdminConfiguration.status == "published",
            )
        ):
            known.update(content.get("units", []))
        if code not in known:
            self._error(422, "ASSET_CANONICAL_UOM_REQUIRED")
        return code

    def _unit(self, workspace, code):
        project = self._read_project(workspace)
        profile = ScopeFoundationService._scope_profile(self, project)
        known = set(profile.content_json.get("units", [])) if profile else set()
        known.update(
            self.db.scalars(
                select(ProcurementMaterialItem.uom).where(
                    ProcurementMaterialItem.tenant_id == self.tenant_id,
                    ProcurementMaterialItem.project_workspace_id == workspace,
                )
            )
        )
        if code not in known:
            self._error(422, "ASSET_CANONICAL_UOM_REQUIRED")
        return code

    def _assessment_digest(self, value):
        return _hash(
            _json({key: item for key, item in value.items() if key not in {"observed_at", "as_of", "evidence_hash"}})
        )
