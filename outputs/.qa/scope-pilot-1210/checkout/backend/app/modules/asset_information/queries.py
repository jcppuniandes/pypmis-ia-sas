"""Bounded read projections, without provisioning or changes of authority."""

from sqlalchemy import func, or_, select

from app.core.time import utc_now
from app.domain.models import EnterpriseWorkspace, SecurityRole
from app.modules.asset_information.infrastructure_models import AssetHistory
from app.modules.asset_information.models import AssetCandidate, AssetClass, AssetEquipment, FunctionalLocation
from app.modules.asset_information.operations_models import CMMSHandoverPackage, CMMSIntegrationProfile
from app.modules.basic_data.service import _hash
from app.modules.enterprise_structure.models import EnterpriseWorkspaceLink
from app.modules.procurement_foundation.materials_models import ProcurementMaterialItem
from app.modules.procurement_foundation.sourcing_models import ProcurementVendor


class AssetQueriesMixin:
    def dashboard(self, workspace):
        self._read_project(workspace)
        return {
            "counts": {
                resource: self.db.scalar(self._scoped(model, workspace).with_only_columns(func.count(model.id)))
                for resource, model in self.collections.items()
                if resource != "history"
            },
            "authority": "ASSET_INFORMATION_NOT_MAINTENANCE_EXECUTION_OR_EXTERNAL_CMMS",
            "automatic_native_writes": False,
        }

    def collection(self, workspace, resource, *, limit=50, after_id=0, candidate_id=None, asset_id=None):
        self._read_project(workspace)
        if resource not in self.collections:
            self._error(404, "ASSET_COLLECTION_NOT_FOUND")
        model = self.collections[resource]
        statement = self._scoped(model, workspace).where(model.id > after_id)
        for key, value in (("candidate_id", candidate_id), ("asset_id", asset_id)):
            if value is not None and hasattr(model, key):
                statement = statement.where(getattr(model, key) == value)
        items = list(self.db.scalars(statement.order_by(model.id).limit(limit + 1)))
        return {
            "items": [self._out(row) for row in items[:limit]],
            "next_cursor": items[limit - 1].id if len(items) > limit else None,
        }

    def detail(self, workspace, resource, identity):
        self._read_project(workspace)
        if resource not in self.collections:
            self._error(404, "ASSET_COLLECTION_NOT_FOUND")
        return self._out(self._get(self.collections[resource], workspace, identity))

    def history(self, workspace, *, entity_type=None, entity_id=None, limit=50, after_id=0):
        self._read_project(workspace)
        query = self._scoped(AssetHistory, workspace).where(AssetHistory.id > after_id)
        if entity_type is not None:
            query = query.where(AssetHistory.entity_type == entity_type)
        if entity_id is not None:
            model = next((value for value in self.collections.values() if value.__name__ == entity_type), None)
            if model is None:
                self._error(422, "ASSET_HISTORY_TYPED_SUBJECT_REQUIRED")
            self._get(model, workspace, entity_id)
            query = query.where(AssetHistory.entity_id == entity_id)
        rows = list(self.db.scalars(query.order_by(AssetHistory.id).limit(limit + 1)))
        return {
            "items": [self._out(row) for row in rows[:limit]],
            "next_cursor": rows[limit - 1].id if len(rows) > limit else None,
        }

    def trace(self, workspace, entity_type, identity):
        self._read_project(workspace)
        models = {model.__name__: model for model in self.collections.values()}
        if entity_type not in models or models[entity_type] is AssetHistory:
            self._error(422, "ASSET_TRACE_TYPED_SUBJECT_REQUIRED")
        row = self._get(models[entity_type], workspace, identity)
        result = {
            "subject": self._out(row),
            "history": self.history(workspace, entity_type=entity_type, entity_id=identity, limit=200),
            "authority": "READ_ONLY_VERSION_PINNED_TRACE",
        }
        if isinstance(row, AssetCandidate):
            result["upstream"] = self._validate_candidate_lineage(workspace, row)
        elif isinstance(row, AssetEquipment):
            candidate = self._get(AssetCandidate, workspace, row.activated_candidate_id)
            result["upstream"] = self._validate_candidate_lineage(workspace, candidate)
            result["current_version_id"] = row.current_version_id
        elif isinstance(row, CMMSHandoverPackage):
            result["snapshot_hash"] = row.snapshot_hash
        return result

    def reference_targets(self, workspace, target_kind, limit=100, after_id=0):
        self._read_project(workspace)
        definitions = {
            "ASSET_CLASS": (AssetClass, "PUBLISHED"),
            "CMMS_PROFILE": (CMMSIntegrationProfile, "PUBLISHED"),
            "ASSET": (AssetEquipment, "ACTIVE"),
            "FUNCTIONAL_LOCATION": (FunctionalLocation, "APPROVED"),
            "PROCUREMENT_VENDOR": (ProcurementVendor, "ACTIVE"),
            "MATERIAL_ITEM": (ProcurementMaterialItem, None),
            "ENTERPRISE_ROLE": (SecurityRole, "active"),
            "FACILITY": (EnterpriseWorkspace, "active"),
            "GEOGRAPHIC_WORKSPACE": (EnterpriseWorkspace, "active"),
        }
        if target_kind not in definitions:
            return super().reference_targets(workspace, target_kind, limit, after_id)
        model, state = definitions[target_kind]
        query = select(model).where(model.tenant_id == self.tenant_id, model.id > after_id)
        if hasattr(model, "project_workspace_id"):
            query = query.where(model.project_workspace_id == workspace)
        if state:
            query = query.where(model.status == state)
        if model is EnterpriseWorkspace:
            now = utc_now()
            linked = select(EnterpriseWorkspaceLink.id).where(
                EnterpriseWorkspaceLink.target_workspace_id == model.id,
                EnterpriseWorkspaceLink.tenant_id == self.tenant_id,
                EnterpriseWorkspaceLink.source_workspace_id == workspace,
                EnterpriseWorkspaceLink.relationship_type == "LOCATED_AT",
                EnterpriseWorkspaceLink.status == "active",
                EnterpriseWorkspaceLink.created_at <= now,
                or_(EnterpriseWorkspaceLink.valid_from.is_(None), EnterpriseWorkspaceLink.valid_from <= now),
                or_(EnterpriseWorkspaceLink.valid_to.is_(None), EnterpriseWorkspaceLink.valid_to > now),
            )
            # EXISTS is a semijoin: duplicate canonical links do not duplicate
            # workspaces, and PostgreSQL never compares the workspace JSON fields.
            query = query.where(
                model.workspace_type_code.in_(
                    ["facility"] if target_kind == "FACILITY" else ["region", "district", "site", "linear-asset"]
                ),
                linked.exists(),
            )
        rows = list(self.db.scalars(query.order_by(model.id).limit(limit + 1)))
        return {
            "items": [
                {
                    "id": row.id,
                    "target_id": row.id,
                    "target_kind": target_kind,
                    "version": getattr(row, "version", 1),
                    "source_hash": getattr(row, "source_hash", None) or _hash(self._out(row)),
                    "code": next(
                        (
                            getattr(row, key)
                            for key in (
                                "class_code",
                                "code",
                                "asset_code",
                                "location_code",
                                "vendor_code",
                                "material_code",
                            )
                            if getattr(row, key, None)
                        ),
                        str(row.id),
                    ),
                    "title": next(
                        (
                            getattr(row, key)
                            for key in ("title", "name", "legal_name", "description")
                            if getattr(row, key, None)
                        ),
                        str(row.id),
                    ),
                }
                for row in rows[:limit]
            ],
            "next_cursor": rows[limit - 1].id if len(rows) > limit else None,
        }
