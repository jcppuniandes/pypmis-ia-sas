"""Read-only O4A adapters to existing identities, with exact subject lineage."""

from copy import deepcopy

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import defer

from app.core.time import utc_now
from app.domain.models import EnterpriseWorkspace
from app.modules.asset_information.base_models import asset_hash
from app.modules.asset_information.native_subjects import source_scope_id
from app.modules.basic_data.service import _hash, _json
from app.modules.engineering_foundation.integration import _effective, _mapping_content
from app.modules.engineering_foundation.integration_models import EngineeringMapping
from app.modules.enterprise_structure.models import EnterpriseWorkspaceLink
from app.modules.procurement_foundation.integration import effective_mappings, mapping_content
from app.modules.procurement_foundation.integration_models import ProcurementMapping
from app.modules.procurement_foundation.materials_models import ProcurementMaterialRequirement
from app.modules.procurement_foundation.sourcing_models import ProcurementPurchaseOrderLine, ProcurementVendor
from app.modules.quality.execution_models import QualityNCR
from app.modules.quality.sources import instant
from app.modules.scope_foundation.models import PlanItemScopeLink, ScopeBimObject, ScopeModelMapping, ScopeModelVersion
from app.modules.systems_completion.commissioning_models import SystemStartUpEvent
from app.modules.systems_completion.models import (
    CompletionMapping,
    CompletionPunchItem,
    CompletionSubsystem,
    CompletionSystem,
)
from app.modules.systems_completion.sources import CompletionSourceMixin, values
from app.modules.systems_completion.turnover_models import TurnoverAcceptance, TurnoverDossier, TurnoverPackage


def lineage_check(code, ready, detail, references=None, *, state=None):
    return {
        "code": code,
        "state": state or ("READY" if ready else "NOT_READY"),
        "detail": detail,
        "references": references or [],
    }


def exact_subject(expected, actual):
    return all(expected.get(key) == actual.get(key) for key in ("system_id", "subsystem_id"))


def source_identity(pin):
    return {key: pin[key] for key in ("source_type", "source_id", "source_version", "source_hash")}


class AssetSourcesMixin(CompletionSourceMixin):
    def _plan_covers_scope(self, workspace, plan_id, scope_id, at):
        self.source_lookup(workspace, "PLAN", plan_id, at)
        return (
            self.db.scalar(
                self._scoped(PlanItemScopeLink, workspace)
                .where(
                    PlanItemScopeLink.plan_item_id == plan_id,
                    PlanItemScopeLink.scope_item_id == scope_id,
                    PlanItemScopeLink.created_at <= at,
                )
                .limit(1)
            )
            is not None
        )

    def _source_lookup(self, workspace, kind, identity, as_of=None):
        self._read_project(workspace)
        at = instant(as_of)
        if at > utc_now():
            self._error(422, "ASSET_FUTURE_SOURCE_FORBIDDEN")
        if kind == "ENGINEERING_MAPPING":
            row = self._get(EngineeringMapping, workspace, identity)
            rows = self.db.scalars(
                self._scoped(EngineeringMapping, workspace).where(
                    EngineeringMapping.revision_id == row.revision_id,
                    EngineeringMapping.design_package_id == row.design_package_id,
                    EngineeringMapping.created_at <= at,
                )
            )
            if row.id not in {current.id for current in _effective(rows)} or row.content_hash != _hash(
                _mapping_content(row)
            ):
                self._error(409, "ASSET_ENGINEERING_MAPPING_NOT_CURRENT")
            if row.revision_id is None or row.target_kind not in {"SCOPE", "PLAN"}:
                self._error(422, "ASSET_ENGINEERING_SCOPE_LINEAGE_REQUIRED")
            revision = self.source_lookup(workspace, "ENGINEERING_REVISION", row.revision_id, at)
            target = self.source_lookup(workspace, row.target_kind, row.target_id, at)
            if row.target_snapshot_json.get("target_version") != target["source_version"]:
                self._error(409, "ASSET_ENGINEERING_MAPPING_TARGET_CHANGED")
            return self._source_projection(
                kind,
                row,
                row.content_hash,
                row.created_at,
                self._out(row)
                | {"revision_reference": source_identity(revision), "target_reference": source_identity(target)},
                domain="ENGINEERING",
            )
        if kind == "PROCUREMENT_MAPPING":
            row = self._get(ProcurementMapping, workspace, identity)
            current = effective_mappings(self.db, self.tenant_id, workspace, source_kind=row.source_kind, as_of=at)
            if row.id not in {value.id for value in current} or row.content_hash != _hash(mapping_content(row)):
                self._error(409, "ASSET_PROCUREMENT_MAPPING_NOT_CURRENT")
            return self._source_projection(
                kind, row, row.content_hash, row.created_at, self._out(row), domain="PROCUREMENT"
            )
        if kind == "MATERIAL_REQUIREMENT":
            row = self._get(ProcurementMaterialRequirement, workspace, identity)
            self._observed_record(row, at)
            parent = self.source_lookup(workspace, "MATERIAL_ITEM", row.material_item_id, at)
            return self._source_projection(
                kind,
                row,
                _hash(self._out(row)),
                row.created_at,
                self._out(row) | {"material_reference": source_identity(parent)},
                domain="PROCUREMENT",
            )
        if kind == "PROCUREMENT_VENDOR":
            row = self._global_get(ProcurementVendor, identity)
            self._observed_record(row, at)
            if row.status != "ACTIVE":
                self._error(409, "ASSET_ACTIVE_VENDOR_REQUIRED")
            data = {
                key: self._out(row).get(key)
                for key in ("id", "version", "vendor_code", "legal_name", "status", "country_code")
            }
            return self._source_projection(kind, row, _hash(self._out(row)), row.created_at, data, domain="PROCUREMENT")
        if kind == "SUBSYSTEM":
            row = self._get(CompletionSubsystem, workspace, identity)
            self._current_definition(workspace, row, at)
            return self._source_projection(kind, row, row.source_hash, row.approved_at, self._out(row))
        if kind == "STARTUP_RECORD":
            row = self._get(SystemStartUpEvent, workspace, identity)
            self._current(workspace, row, at)
            if row.actual_at > at:
                self._error(409, "ASSET_STARTUP_NOT_YET_OBSERVED")
            self._source(workspace, row.rfsu_reference, at)
            self._docs(workspace, row.document_references, at)
            return self._source_projection(kind, row, row.source_hash, row.actual_at, self._out(row))
        if kind == "SCOPE_BIM_OBJECT":
            row = self._get(ScopeBimObject, workspace, identity)
            self._observed_record(row, at)
            model = self.db.scalar(
                self._scoped(ScopeModelVersion, workspace)
                .where(ScopeModelVersion.id == row.model_version_id)
                .options(defer(ScopeModelVersion.source_content))
            )
            if (
                model is None
                or model.status != "ACCEPTED"
                or not model.is_current
                or model.accepted_at is None
                or model.accepted_at > at
            ):
                self._error(409, "ASSET_CURRENT_ACCEPTED_BIM_IDENTITY_REQUIRED")
            return self._source_projection(
                kind,
                row,
                _hash(self._out(row) | {"model_hash": model.source_hash}),
                row.created_at,
                self._out(row) | {"model_hash": model.source_hash},
                domain="SCOPE",
            )
        if kind == "CONTRACT_ACCEPTANCE":
            self._error(422, "ASSET_NATIVE_CONTRACT_ACCEPTANCE_AUTHORITY_UNAVAILABLE")
        return super()._source_lookup(workspace, kind, identity, at)

    def _target_completion_mappings(self, workspace, system_id, subsystem_id, at):
        rows = list(
            self.db.scalars(
                self._scoped(CompletionMapping, workspace)
                .where(
                    CompletionMapping.system_id == system_id,
                    CompletionMapping.subsystem_id == subsystem_id,
                    CompletionMapping.created_at <= at,
                    CompletionMapping.effective_at <= at,
                )
                .order_by(CompletionMapping.id)
            )
        )
        superseded = {row.supersedes_id for row in rows if row.supersedes_id}
        result = []
        for row in rows:
            if row.id in superseded or row.action != "SET":
                continue
            self._current(workspace, row, at)
            self._reference_or_source(workspace, row.target_reference, at)
            result.append(row)
        return result

    def _engineering_subject(self, workspace, pin, scope_id, at):
        kind, identity = pin["source_type"], pin["source_id"]
        facts = pin.get("facts", {})
        if kind == "ENGINEERING_MAPPING":
            if facts["target_kind"] == "SCOPE":
                found = facts["target_id"] == scope_id
            else:
                found = self._plan_covers_scope(workspace, facts["target_id"], scope_id, at)
            if not found:
                self._error(422, "ASSET_ENGINEERING_WRONG_SCOPE")
            return
        revision = identity if kind == "ENGINEERING_REVISION" else facts.get("revision_id")
        if not revision:
            self._error(422, "ASSET_ENGINEERING_TYPED_REVISION_REQUIRED")
        history = self.db.scalars(
            self._scoped(EngineeringMapping, workspace).where(
                EngineeringMapping.revision_id == revision,
                EngineeringMapping.created_at <= at,
            )
        )
        matching = [
            row
            for row in _effective(history)
            if (row.target_kind == "SCOPE" and row.target_id == scope_id)
            or (row.target_kind == "PLAN" and self._plan_covers_scope(workspace, row.target_id, scope_id, at))
        ]
        if not matching:
            self._error(422, "ASSET_ENGINEERING_WRONG_SCOPE")
        for link in matching:
            self.source_lookup(workspace, "ENGINEERING_MAPPING", link.id, at)

    def _foundation_source_subject(self, workspace, pin, target, asof=None):
        at = instant(asof)
        data = values(pin)
        if "target_kind" in data:
            if data["target_kind"] not in {"SCOPE", "PLAN", "CWA", "CWP", "IWP"}:
                self._error(422, "ASSET_FOUNDATION_CANONICAL_REFERENCE_KIND_INVALID")
            current = self.source_lookup(workspace, data["target_kind"], data["target_id"], at)
            if data.get("source_hash") and data["source_hash"] != current["source_hash"]:
                self._error(409, "ASSET_FOUNDATION_CANONICAL_REFERENCE_CHANGED")
        else:
            current = self._source(workspace, data, at)
        kind, identity, facts = current["source_type"], current["source_id"], current.get("facts", {})
        scope_id = target.get("scope_id", target.get("scope_item_id"))
        if kind in {"ENGINEERING_REVISION", "ENGINEERING_MAPPING", "IFC_RELEASE"}:
            self._engineering_subject(workspace, current, scope_id, at)
        elif kind in {"MATERIAL_ITEM", "MATERIAL_REQUIREMENT", "FIELD_EQUIPMENT_REFERENCE"}:
            allowed = self._target_completion_mappings(workspace, target["system_id"], target.get("subsystem_id"), at)
            native_kind = "MATERIAL_ITEM" if kind == "MATERIAL_REQUIREMENT" else kind
            native_id = facts.get("material_item_id") if kind == "MATERIAL_REQUIREMENT" else identity
            if not any(
                row.mapping_type == "TAG"
                and row.target_reference.get("source_type") == native_kind
                and row.target_reference.get("source_id") == native_id
                for row in allowed
            ):
                self._error(422, "ASSET_EQUIPMENT_MATERIAL_WRONG_SYSTEM_SUBJECT")
            scopes = {
                row.target_reference.get("target_id", row.target_reference.get("source_id"))
                for row in allowed
                if row.mapping_type == "SCOPE"
            }
            if len(scopes) > 1 and native_kind == "MATERIAL_ITEM":
                requirements = self.db.scalars(
                    self._scoped(ProcurementMaterialRequirement, workspace).where(
                        ProcurementMaterialRequirement.material_item_id == native_id,
                        ProcurementMaterialRequirement.created_at <= at,
                    )
                )
                requirement_ids = {row.id for row in requirements}
                direct = [
                    row
                    for row in effective_mappings(
                        self.db, self.tenant_id, workspace, source_kind="MATERIAL_REQUIREMENT", as_of=at
                    )
                    if row.source_id in requirement_ids
                ]
                matching = [
                    row
                    for row in direct
                    if (row.target_kind == "SCOPE" and row.target_id == scope_id)
                    or (row.target_kind == "PLAN" and self._plan_covers_scope(workspace, row.target_id, scope_id, at))
                ]
                if not matching:
                    self._error(422, "ASSET_AMBIGUOUS_MATERIAL_REQUIRES_EXPLICIT_SCOPE_MAPPING")
                for row in matching:
                    self.source_lookup(workspace, "PROCUREMENT_MAPPING", row.id, at)
        elif kind == "PROCUREMENT_MAPPING":
            if facts.get("source_kind") not in {"MATERIAL_ITEM", "MATERIAL_REQUIREMENT"}:
                self._error(422, "ASSET_PROCUREMENT_MATERIAL_MAPPING_REQUIRED")
            if facts.get("target_kind") == "SCOPE":
                matches = facts.get("target_id") == scope_id
            elif facts.get("target_kind") == "PLAN":
                matches = self._plan_covers_scope(workspace, facts["target_id"], scope_id, at)
            else:
                system_maps = self._target_completion_mappings(
                    workspace, target["system_id"], target.get("subsystem_id"), at
                )
                matches = any(
                    row.mapping_type == "AWP"
                    and row.target_reference.get("target_kind") == facts.get("target_kind")
                    and row.target_reference.get("target_id") == facts.get("target_id")
                    for row in system_maps
                )
            if not matches:
                self._error(422, "ASSET_PROCUREMENT_MAPPING_WRONG_SCOPE")
            parent = self.source_lookup(workspace, facts["source_kind"], facts["source_id"], at)
            self._foundation_source_subject(workspace, source_identity(parent), target, at)
        elif kind == "PROCUREMENT_PO":
            # A PO in the same project is not automatically this equipment's PO.
            # Follow its real demand line to a current, explicitly tagged material.
            requirement_ids = set(
                self.db.scalars(
                    self._scoped(ProcurementPurchaseOrderLine, workspace)
                    .where(
                        ProcurementPurchaseOrderLine.purchase_order_id == identity,
                        ProcurementPurchaseOrderLine.created_at <= at,
                    )
                    .with_only_columns(ProcurementPurchaseOrderLine.requirement_id)
                )
            )
            materials = (
                list(
                    self.db.scalars(
                        self._scoped(ProcurementMaterialRequirement, workspace).where(
                            ProcurementMaterialRequirement.procurement_requirement_id.in_(requirement_ids),
                            ProcurementMaterialRequirement.created_at <= at,
                        )
                    )
                )
                if requirement_ids
                else []
            )
            linked = False
            for material in materials:
                try:
                    parent = self.source_lookup(workspace, "MATERIAL_REQUIREMENT", material.id, at)
                    self._foundation_source_subject(workspace, source_identity(parent), target, at)
                    linked = True
                except HTTPException as error:
                    if error.status_code == 403:
                        raise
                    if error.status_code not in {404, 409, 422}:
                        raise
            if not linked:
                self._error(422, "ASSET_PURCHASE_ORDER_WRONG_EQUIPMENT_SUBJECT")
        elif kind == "SCOPE":
            if identity != scope_id:
                self._error(422, "ASSET_FOUNDATION_WRONG_SCOPE")
        elif kind == "PLAN":
            if not self._plan_covers_scope(workspace, identity, scope_id, at):
                self._error(422, "ASSET_FOUNDATION_WRONG_PLAN_SCOPE")
        elif kind == "SCOPE_BIM_OBJECT":
            link = self.db.scalar(
                self._scoped(ScopeModelMapping, workspace)
                .where(
                    ScopeModelMapping.scope_item_id == scope_id,
                    ScopeModelMapping.model_object_id == identity,
                    ScopeModelMapping.created_at <= at,
                )
                .limit(1)
            )
            if link is None:
                self._error(422, "ASSET_BIM_TAG_WRONG_SCOPE")
        elif kind == "TURNOVER_ACCEPTANCE":
            acceptance = self._get(TurnoverAcceptance, workspace, identity)
            package = self._get(TurnoverPackage, workspace, acceptance.package_id)
            if not exact_subject(target, self._out(package)):
                self._error(422, "ASSET_TURNOVER_WRONG_SUBJECT")
        elif kind in {"MC", "RFC", "RFSU", "STARTUP_RECORD", "SYSTEM_TARGET", "SUBSYSTEM"}:
            source_target = facts
            if kind == "SYSTEM_TARGET":
                source_target = {"system_id": identity, "subsystem_id": target.get("subsystem_id")}
            elif kind == "SUBSYSTEM":
                source_target = {"system_id": facts.get("system_id"), "subsystem_id": identity}
            if not exact_subject(target, source_target):
                self._error(422, "ASSET_OPERATIONAL_SOURCE_WRONG_SUBJECT")
        elif kind in {"QUALITY_ACCEPTANCE", "QUALITY_INSPECTION", "QUALITY_TEST", "FIELD_PRODUCTION", "FIELD_REWORK"}:
            try:
                native_scope = source_scope_id(facts)
            except ValueError:
                self._error(422, "ASSET_NATIVE_SUBJECT_PROJECTION_INVALID")
            if native_scope != scope_id:
                self._error(422, "ASSET_TECHNICAL_SOURCE_WRONG_SCOPE")
        elif kind not in {"PROCUREMENT_VENDOR", "CONTRACT"}:
            self._error(422, "ASSET_SOURCE_SUBJECT_ADAPTER_REQUIRED")
        return current

    def _candidate_sources(self, workspace, candidate, asof=None):
        target = {
            "scope_id": candidate.scope_id,
            "system_id": candidate.system_id,
            "subsystem_id": candidate.subsystem_id,
        }
        return {
            f"{pin['source_type']}:{pin['source_id']}": self._foundation_source_subject(workspace, pin, target, asof)
            for pin in candidate.source_references
        }

    def _validate_candidate_lineage(self, workspace, candidate, asof=None):
        at, checks, snapshot = instant(asof), [], {}
        try:
            if candidate.turnover_acceptance_reference.get("source_type") != "TURNOVER_ACCEPTANCE":
                self._error(422, "ASSET_TYPED_TURNOVER_ACCEPTANCE_REQUIRED")
            turnover = self._source(workspace, candidate.turnover_acceptance_reference, at)
            acceptance = self._get(TurnoverAcceptance, workspace, turnover["source_id"])
            package = self._get(TurnoverPackage, workspace, acceptance.package_id)
            dossier = self._get(TurnoverDossier, workspace, acceptance.dossier_id)
            target = {"system_id": candidate.system_id, "subsystem_id": candidate.subsystem_id}
            if (
                dossier.package_id != package.id
                or not exact_subject(target, self._out(package))
                or not exact_subject(target, self._out(dossier))
            ):
                self._error(422, "ASSET_EXACT_TURNOVER_PACKAGE_DOSSIER_SUBJECT_REQUIRED")
            self._source(
                workspace, source_identity(self.source_lookup(workspace, "TURNOVER_DOSSIER", dossier.id, at)), at
            )
            self._current_definition(workspace, self._get(CompletionSystem, workspace, candidate.system_id), at)
            if candidate.subsystem_id:
                subsystem = self._get(CompletionSubsystem, workspace, candidate.subsystem_id)
                self._current_definition(workspace, subsystem, at)
                if subsystem.system_id != candidate.system_id:
                    self._error(422, "ASSET_SUBSYSTEM_PARENT_MISMATCH")
            mappings = self._target_completion_mappings(workspace, candidate.system_id, candidate.subsystem_id, at)
            if not any(
                row.mapping_type == "SCOPE"
                and row.target_reference.get("target_id", row.target_reference.get("source_id")) == candidate.scope_id
                for row in mappings
            ):
                self._error(422, "ASSET_EXACT_SYSTEM_SCOPE_MAPPING_REQUIRED")
            scope = self.source_lookup(workspace, "SCOPE", candidate.scope_id, at)
            sources = self._candidate_sources(workspace, candidate, at)
            if not any(
                pin["source_type"]
                in {"MATERIAL_ITEM", "MATERIAL_REQUIREMENT", "FIELD_EQUIPMENT_REFERENCE", "SCOPE_BIM_OBJECT"}
                for pin in sources.values()
            ):
                self._error(422, "ASSET_CANONICAL_PHYSICAL_IDENTITY_REQUIRED")
            snapshot = {
                "turnover": turnover,
                "dossier": {"id": dossier.id, "version": dossier.version, "source_hash": dossier.source_hash},
                "scope": scope,
                "sources": sources,
                "system_mappings": [self._out(row) for row in mappings],
            }
            checks.append(
                lineage_check(
                    "O3C_TURNOVER_SOURCE_LINEAGE",
                    True,
                    "Exact current turnover, system, subsystem, Scope and equipment/material lineage validated",
                )
            )
            # A current immutable certificate is not proof that no later punch
            # or NCR was opened. Re-read native facts, scoped to the exact target.
            punch = list(
                self.db.scalars(
                    self._target_rows(CompletionPunchItem, workspace, target).where(
                        CompletionPunchItem.created_at <= at,
                    )
                )
            )
            open_punch = [
                row
                for row in punch
                if not (row.status == "CLOSED" and row.closed_at is not None and row.closed_at <= at)
            ]
            accepted_punch = {row["id"]: row for row in acceptance.open_punch_accepted}
            punch_checks = self._punch_checks(workspace, target, at, stage="TURNOVER")
            controlled = all(row["state"] == "READY" for row in punch_checks) and all(
                row.id in accepted_punch
                and accepted_punch[row.id].get("version") == row.version
                and accepted_punch[row.id].get("source_hash") == row.source_hash
                for row in open_punch
            )
            open_ncr = []
            for ncr in self.db.scalars(self._scoped(QualityNCR, workspace).where(QualityNCR.created_at <= at)):
                terminal_at = ncr.closed_at if ncr.status == "CLOSED" else ncr.updated_at
                if ncr.status in {"CLOSED", "CANCELLED", "REJECTED"} and terminal_at and terminal_at <= at:
                    continue
                try:
                    same_scope = source_scope_id(ncr.subject_reference.get("facts", {})) == candidate.scope_id
                except ValueError:
                    same_scope = True  # Contradictory native evidence cannot clear readiness.
                if same_scope:
                    open_ncr.append(ncr.id)
            checks.append(
                lineage_check(
                    "O3C_PUNCH_CONTROLLED",
                    controlled and not open_ncr,
                    "Current punch must be nonblocking and explicitly accepted; current scoped Quality NCRs must be closed",
                    [
                        {
                            "acceptance_id": acceptance.id,
                            "open_punch_ids": [row.id for row in open_punch],
                            "open_quality_ncr_ids": open_ncr,
                            "snapshot_hash": _hash(acceptance.snapshot_json),
                        }
                    ],
                )
            )
        except HTTPException as error:
            if error.status_code == 403:
                raise
            checks.append(
                lineage_check(
                    "O3C_TURNOVER_SOURCE_LINEAGE",
                    False,
                    str(error.detail),
                    state="BROKEN_REFERENCE"
                    if error.status_code == 404
                    else "STALE"
                    if error.status_code == 409
                    else "NOT_READY",
                )
            )
        return {"snapshot": _json(snapshot), "checks": checks}

    def _foundation_subject(self, workspace, kind, identity, asof=None):
        from app.modules.asset_information.models import AssetCandidate, AssetEquipment, AssetVersion

        self._read_project(workspace)
        at = instant(asof)
        if at > utc_now():
            self._error(422, "ASSET_FUTURE_SUBJECT_FORBIDDEN")
        if kind == "CANDIDATE":
            row = self._get(AssetCandidate, workspace, identity)
            asset, version = None, None
        elif kind == "ASSET":
            asset = self._get(AssetEquipment, workspace, identity)
            version = self._get(AssetVersion, workspace, asset.current_version_id)
            if (
                asset.status != "ACTIVE"
                or asset.activated_at > at
                or version.effective_at > at
                or version.asset_id != asset.id
                or version.candidate_id != asset.activated_candidate_id
            ):
                self._error(409, "ASSET_ACTIVE_EFFECTIVE_SUBJECT_REQUIRED")
            self._asset_pinned_profile(asset)
            if asset.source_hash != asset_hash(asset) or version.source_hash != asset_hash(version):
                self._error(409, "ASSET_SUBJECT_VERSION_INTEGRITY_INVALID")
            row = self._get(AssetCandidate, workspace, asset.activated_candidate_id)
        else:
            self._error(422, "ASSET_FOUNDATION_SUBJECT_KIND_INVALID")
        self._observed_record(row, at)
        self._asset_pinned_profile(row)
        if row.source_hash != asset_hash(row):
            self._error(409, "ASSET_CANDIDATE_INTEGRITY_INVALID")
        result = {
            "subject_kind": kind,
            "id": identity,
            "candidate_id": row.id if kind == "CANDIDATE" else None,
            "asset_id": asset.id if asset is not None else None,
            "scope_id": row.scope_id,
            "scope_item_id": row.scope_id,
            "system_id": row.system_id,
            "subsystem_id": row.subsystem_id,
            "class_id": row.asset_class_id,
            "version": asset.version if asset is not None else row.version,
            "source_hash": asset.source_hash if asset is not None else row.source_hash,
        }
        if version is not None and version.source_snapshot.get("adopted_candidate_id") == row.id:
            result["adopted_candidate_id"] = row.id
            result["asset_version_id"] = version.id
            result["asset_version_hash"] = version.source_hash
            result["adopted_foundation_snapshot"] = deepcopy(version.source_snapshot.get("adopted_foundation", {}))
        return result

    def _asset_location_reference(self, workspace, identity, asof=None):
        at = instant(asof)
        facility = self._global_get(EnterpriseWorkspace, identity)
        if (
            facility.workspace_type_code != "facility"
            or facility.status.lower() != "active"
            or facility.created_at > at
        ):
            self._error(422, "ASSET_CANONICAL_ACTIVE_FACILITY_REQUIRED")
        links = self.db.scalars(
            select(EnterpriseWorkspaceLink).where(
                EnterpriseWorkspaceLink.tenant_id == self.tenant_id,
                EnterpriseWorkspaceLink.source_workspace_id == workspace,
                EnterpriseWorkspaceLink.target_workspace_id == identity,
                EnterpriseWorkspaceLink.relationship_type == "LOCATED_AT",
                EnterpriseWorkspaceLink.status == "active",
                EnterpriseWorkspaceLink.created_at <= at,
            )
        )
        if not any(
            (row.valid_from is None or row.valid_from <= at) and (row.valid_to is None or at < row.valid_to)
            for row in links
        ):
            self._error(422, "ASSET_EXPLICIT_PROJECT_FACILITY_LINK_REQUIRED")
        return {"workspace_id": facility.id, "version": facility.version, "source_hash": _hash(self._out(facility))}
