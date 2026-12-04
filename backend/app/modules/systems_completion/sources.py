"""Read-only, exact, temporally scoped adapters to existing operational authorities."""

from copy import deepcopy
from hmac import compare_digest

from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from app.core.time import utc_now
from app.modules.basic_data.service import _hash, _json
from app.modules.quality.sources import SOURCE_MODELS as QUALITY_UPSTREAM_MODELS
from app.modules.quality.sources import QualitySourceMixin, instant, iso

QUALITY_KINDS = {
    "QUALITY_ACCEPTANCE": "ACCEPTANCE",
    "QUALITY_INSPECTION": "INSPECTION",
    "QUALITY_TEST": "TEST",
    "QUALITY_NCR": "NCR",
    "QUALITY_READINESS": "READINESS",
}


def values(value):
    return value.model_dump() if isinstance(value, BaseModel) else value


def terminal_successor_states(model):
    from app.modules.systems_completion.commissioning_models import (
        CommissioningExecution,
        FunctionalTestExecution,
        PreCommissioningExecution,
    )
    from app.modules.systems_completion.models import CompletionCheckSheetExecution
    from app.modules.systems_completion.turnover_models import TurnoverDossier

    if model in {CommissioningExecution, FunctionalTestExecution, PreCommissioningExecution}:
        return {"PASSED", "FAILED", "CONDITIONAL"}
    if model is CompletionCheckSheetExecution:
        return {"ACCEPTED", "REJECTED"}
    if model is TurnoverDossier:
        return {"VERIFIED", "REJECTED"}
    return {"APPROVED", "ACCEPTED", "ISSUED", "PASSED", "VERIFIED"}


class CompletionSourceMixin(QualitySourceMixin):
    def _clear_source_memo(self):
        self._completion_source_memo = {}
        self._completion_source_now = None
        self._completion_source_transaction = None

    def _observed_record(self, row, at):
        for field in (
            "created_at",
            "updated_at",
            "effective_at",
            "approved_at",
            "accepted_at",
            "verified_at",
            "executed_at",
            "issued_at",
            "closed_at",
            "decision_at",
            "reviewed_at",
        ):
            value = getattr(row, field, None)
            if value is not None and instant(value) > at:
                self._error(409, "COMPLETION_SOURCE_DECISION_NOT_YET_RECORDED")

    def _reference_effective(self, workspace, reference, as_of):
        """A current canonical identity is not proof that it existed historically."""
        at = instant(as_of)
        kind = reference.get("target_kind")
        if kind in {"SCOPE", "PLAN", "CWA", "CWP", "IWP"}:
            from app.modules.procurement_foundation.integration import TARGET_MODELS

            row = self._get(TARGET_MODELS[kind], workspace, reference["target_id"])
            if kind == "SCOPE":
                baseline = self._current_baseline(workspace)
                if baseline is None or baseline.created_at > at or baseline.approved_at > at:
                    self._error(409, "COMPLETION_SCOPE_BASELINE_NOT_EFFECTIVE")
        elif kind in {"WBS", "ACTIVITY", "MILESTONE"}:
            from app.modules.schedule_foundation.models import ScheduleVersion

            row = self._get(ScheduleVersion, workspace, reference["schedule_version_id"])
            if row.accepted_at is None or row.accepted_at > at:
                self._error(409, "COMPLETION_SCHEDULE_NOT_EFFECTIVE")
        elif kind == "GEOGRAPHIC_WORKSPACE":
            from app.domain.models import EnterpriseWorkspace

            row = self.db.scalar(
                select(EnterpriseWorkspace).where(
                    EnterpriseWorkspace.tenant_id == self.tenant_id, EnterpriseWorkspace.id == reference["target_id"]
                )
            )
            if row is None:
                self._error(404, "COMPLETION_REFERENCE_NOT_FOUND")
        else:
            self._error(422, "COMPLETION_CANONICAL_REFERENCE_KIND_UNSUPPORTED")
        if any(
            instant(getattr(row, field)) > at
            for field in ("created_at", "updated_at", "approved_at", "published_at", "released_at", "effective_from")
            if getattr(row, field, None)
        ):
            self._error(409, "COMPLETION_REFERENCE_NOT_EFFECTIVE_AT_OBSERVATION")
        return reference

    def _document(self, workspace, pin, as_of=None):
        from app.domain.models import Document, DocumentAttachment

        data = values(pin)
        result = QualitySourceMixin._document(self, workspace, pin)
        for key in ("document_version", "attachment_version", "binding_id", "revision"):
            if key in data and data[key] != result.get(key):
                self._error(409, "COMPLETION_CDE_REVISION_CHANGED")
        at = instant(as_of or getattr(self, "_completion_source_time", None))
        document = self.db.scalar(
            select(Document).where(Document.id == result["document_id"], Document.tenant_id == self.tenant_id)
        )
        if document is None:
            self._error(404, "COMPLETION_DOCUMENT_NOT_FOUND")
        attachment = self.db.scalar(
            select(DocumentAttachment).where(
                DocumentAttachment.id == result["attachment_id"],
                DocumentAttachment.document_id == document.id,
                DocumentAttachment.tenant_id == self.tenant_id,
            )
        )
        if attachment is None:
            self._error(404, "COMPLETION_ATTACHMENT_NOT_FOUND")
        if any(
            instant(getattr(row, name)) > at
            for row in (document, attachment)
            for name in ("created_at", "updated_at")
            if getattr(row, name, None)
        ) or (document.revision_date and document.revision_date > at.date()):
            self._error(409, "COMPLETION_CDE_NOT_EFFECTIVE_AT_OBSERVATION")
        return result

    def _reference(self, workspace, reference):
        return self.resolve_reference(workspace, reference)

    def _source(self, workspace, pin, as_of=None):
        data = values(pin)
        if not isinstance(data, dict):
            self._error(422, "COMPLETION_TYPED_SOURCE_REQUIRED")
        current = self.source_lookup(workspace, data.get("source_type"), data.get("source_id"), as_of)
        if current["source_version"] != data.get("source_version") or not compare_digest(
            current["source_hash"], data.get("source_hash") or ""
        ):
            self._error(409, "COMPLETION_SOURCE_PIN_CHANGED")
        if data.get("facts") is not None and current != data:
            self._error(409, "COMPLETION_SOURCE_PROJECTION_CHANGED")
        if current.get("source_state", "CURRENT") != "CURRENT":
            self._error(409, "COMPLETION_CURRENT_SOURCE_REQUIRED")
        return current

    def source_lookup(self, workspace, kind, identity, as_of=None):
        # Owners are created by the route dependency for a single request.
        # Recheck scope before every hit, and never share proofs across a
        # transaction, actor, tenant, observation instant or command boundary.
        self._read_project(workspace)
        transaction = self.db.get_transaction() if hasattr(self.db, "get_transaction") else None
        if getattr(self, "_completion_source_transaction", None) is not transaction:
            self._clear_source_memo()
            self._completion_source_transaction = transaction
        previous = getattr(self, "_completion_source_time", None)
        if getattr(self, "_completion_source_now", None) is None:
            self._completion_source_now = instant()
        at = instant(as_of or previous or self._completion_source_now)
        if at > utc_now():
            self._error(422, "COMPLETION_FUTURE_SOURCE_FORBIDDEN")
        key = (self.tenant_id, self.actor_id, workspace, kind, identity, at)
        memo = self.__dict__.setdefault("_completion_source_memo", {})
        if key in memo:
            return deepcopy(memo[key])
        self._completion_source_time = at
        try:
            result = self._source_lookup(workspace, kind, identity, at)
            if result.get("source_state", "CURRENT") == "CURRENT":
                if len(memo) >= 128:
                    memo.pop(next(iter(memo)))
                memo[key] = deepcopy(result)
            return deepcopy(result)
        finally:
            self._completion_source_time = previous

    def _source_lookup(self, workspace, kind, identity, as_of=None):
        self._read_project(workspace)
        at = instant(as_of)
        if at > utc_now():
            self._error(422, "COMPLETION_FUTURE_SOURCE_FORBIDDEN")
        if kind in QUALITY_UPSTREAM_MODELS:
            result = QualitySourceMixin.source_lookup(self, workspace, kind, identity, at)
            if kind == "ENGINEERING_REVISION":
                from app.modules.engineering_foundation.models import EngineeringRevision

                revision = self._get(EngineeringRevision, workspace, identity)
                self._observed_record(revision, at)
                if self.db.scalar(
                    self._scoped(EngineeringRevision, workspace)
                    .where(
                        EngineeringRevision.deliverable_id == revision.deliverable_id,
                        EngineeringRevision.revision_sequence > revision.revision_sequence,
                        EngineeringRevision.status == "APPROVED",
                        EngineeringRevision.approved_at <= at,
                    )
                    .limit(1)
                ):
                    self._error(409, "COMPLETION_ENGINEERING_REVISION_SUPERSEDED")
                result["facts"] = result["facts"] | {
                    "purpose_of_issue": revision.purpose_of_issue,
                    "document_reference": revision.document_ref_json,
                }
            return result | {"source_state": "CURRENT"}
        if kind == "ENGINEERING_REVIEW":
            from app.modules.engineering_foundation.models import EngineeringReview

            row = self._get(EngineeringReview, workspace, identity)
            self._observed_record(row, at)
            if row.status not in {"APPROVED", "CLOSED"} or row.decision != "APPROVED" or row.decision_at is None:
                self._error(409, "COMPLETION_APPROVED_TECHNICAL_DECISION_REQUIRED")
            revision = self.source_lookup(workspace, "ENGINEERING_REVISION", row.revision_id, at)
            if row.submitted_hash != revision["source_hash"]:
                self._error(409, "COMPLETION_TECHNICAL_DECISION_CONTENT_CHANGED")
            facts = self._out(row) | {"revision_reference": revision}
            return self._source_projection(kind, row, _hash(facts), row.decision_at, facts, domain="ENGINEERING")
        if kind in QUALITY_KINDS:
            from app.modules.quality.consumer_sources import SOURCES, read_quality_source
            from app.modules.quality.execution_service import QualityExecutionService

            source_kind = QUALITY_KINDS[kind]
            result = read_quality_source(self.db, self.tenant_id, workspace, self.actor_id, source_kind, identity)
            owner = QualityExecutionService(self.db, self.tenant_id, self.actor_id, None)
            row = owner._get(SOURCES[source_kind], workspace, identity)
            self._observed_record(row, at)
            if row.created_at > at or instant(result["observed_at"]) > at:
                self._error(409, "COMPLETION_QUALITY_NOT_EFFECTIVE_AT_OBSERVATION")
            if source_kind in {"INSPECTION", "TEST"}:
                # Reuse the full O3B result validator, including IFC/checklist/equipment.
                owner._execution_result(workspace, source_kind, identity, current=True)
            result = result | {"source_type": kind, "source_id": identity}
            return _json(result)
        if kind in {"QUALITY_PUNCH", "QUALITY_CORRECTIVE_ACTION"}:
            from app.modules.quality.execution_models import QualityCorrectiveAction, QualityPunchItem
            from app.modules.quality.execution_service import QualityExecutionService

            owner = QualityExecutionService(self.db, self.tenant_id, self.actor_id, None)
            row = owner._get(
                QualityPunchItem if kind == "QUALITY_PUNCH" else QualityCorrectiveAction, workspace, identity
            )
            owner._execution_integrity(row)
            self._observed_record(row, at)
            if row.created_at > at:
                self._error(409, "COMPLETION_SOURCE_NOT_YET_RECORDED")
            owner._source_current(workspace, row.subject_reference, as_of=at)
            for field in ("document_reference", "completion_document_reference", "verification_document_reference"):
                if getattr(row, field, None):
                    owner._check_document(workspace, getattr(row, field))
            return self._source_projection(
                kind, row, row.source_hash, row.created_at, owner._out(row), domain="QUALITY"
            )
        if kind in {"SCOPE", "PLAN", "CWA", "CWP", "IWP"}:
            ref = self._reference(workspace, {"target_kind": kind, "target_id": identity})
            self._reference_effective(workspace, ref, at)
            from app.modules.procurement_foundation.integration import TARGET_MODELS

            row = self._get(TARGET_MODELS[kind], workspace, identity)
            if row.created_at > at or getattr(row, "updated_at", row.created_at) > at:
                self._error(409, "COMPLETION_REFERENCE_NOT_YET_RECORDED")
            return self._source_projection(kind, row, ref["source_hash"], row.created_at, ref, domain="REFERENCE")
        if kind == "MATERIAL_ITEM":
            result = self.source_pin(workspace, kind, identity, as_of=at)
            if instant(result["observed_at"]) > at:
                self._error(409, "COMPLETION_SOURCE_NOT_YET_RECORDED")
            return result | {"source_state": "CURRENT"}
        if kind in {"ENGINEERING_DESIGN_PACKAGE", "PROCUREMENT_PO", "CONTRACT"}:
            from app.modules.contracts_foundation.models import OperationalContract
            from app.modules.engineering_foundation.models import EngineeringDesignPackage
            from app.modules.procurement_foundation.sourcing_models import ProcurementPurchaseOrder

            model, eligible = {
                "ENGINEERING_DESIGN_PACKAGE": (EngineeringDesignPackage, {"ISSUED"}),
                "PROCUREMENT_PO": (ProcurementPurchaseOrder, {"ISSUED"}),
                "CONTRACT": (OperationalContract, {"EXECUTED", "EFFECTIVE"}),
            }[kind]
            row = self._get(model, workspace, identity)
            self._observed_record(row, at)
            if row.status not in eligible or any(
                instant(getattr(row, field)) > at
                for field in ("created_at", "updated_at", "approved_at", "issued_at")
                if getattr(row, field, None)
            ):
                self._error(409, "COMPLETION_ELIGIBLE_NATIVE_SOURCE_REQUIRED")
            for field in ("document_reference", "execution_document"):
                document = getattr(row, field, None)
                if document:
                    self._document(workspace, document, as_of=at)
            data = self._out(row)
            digest = _hash(data)
            if kind in {"CONTRACT", "PROCUREMENT_PO"}:
                keys = {
                    "id",
                    "version",
                    "contract_number",
                    "po_number",
                    "code",
                    "title",
                    "status",
                    "effective_date",
                    "commencement_date",
                    "planned_completion_date",
                    "execution_date",
                    "vendor_id",
                    "contract_package_id",
                    "package_id",
                    "purchase_requisition_id",
                    "issued_at",
                    "executed_at",
                }
                data = {key: value for key, value in data.items() if key in keys}
            return self._source_projection(kind, row, digest, row.created_at, data, domain=kind.split("_")[0])
        from app.modules.systems_completion.facade import SOURCE_MODELS

        if kind not in SOURCE_MODELS:
            self._error(422, "COMPLETION_SOURCE_TYPE_UNSUPPORTED")
        row = self._get(SOURCE_MODELS[kind], workspace, identity)
        if getattr(row, "effective_date", None) is not None:
            self._current_definition(workspace, row, as_of=at)
        else:
            self._current(workspace, row, as_of=at)
        eligible = {"APPROVED", "ACCEPTED", "ISSUED", "PASSED", "VERIFIED"}
        if hasattr(row, "status") and row.status not in eligible:
            self._error(409, "COMPLETION_ACCEPTED_SOURCE_REQUIRED")
        return self._source_projection(
            kind,
            row,
            row.source_hash,
            getattr(row, "effective_at", None)
            or getattr(row, "accepted_at", None)
            or getattr(row, "approved_at", None)
            or getattr(row, "verified_at", None)
            or getattr(row, "executed_at", None)
            or row.created_at,
            self._out(row),
        )

    def _source_projection(self, kind, row, digest, observed, facts, *, domain="SYSTEMS_COMPLETION"):
        root, seen = row, set()
        while getattr(root, "supersedes_id", None):
            if root.id in seen:
                self._error(409, "COMPLETION_SOURCE_LINEAGE_CYCLE")
            seen.add(root.id)
            root = self._get(type(row), row.project_workspace_id, root.supersedes_id)
        if kind in {"MC", "RFC", "RFSU", "TURNOVER_ACCEPTANCE"}:
            # The immutable hash still binds the full source fact. Carry only its
            # scalar envelope downstream, not exponentially nested proof trees.
            facts = {key: value for key, value in facts.items() if not isinstance(value, (dict, list))}
            facts["readiness_basis_hash"] = (row.snapshot_json or {}).get("basis_hash")
        return _json(
            {
                "source_type": kind,
                "source_id": row.id,
                "source_version": row.version,
                "source_hash": digest,
                "source_domain": domain,
                "source_entity_type": kind,
                "source_entity_id": row.id,
                "source_root_id": root.id,
                "observed_at": iso(observed),
                "source_state": "CURRENT",
                "facts": facts,
            }
        )

    def _current(self, workspace, row, as_of=None):
        from app.modules.systems_completion.models import completion_hash

        self._pinned_profile(row)
        at = instant(as_of)
        self._observed_record(row, at)
        if row.created_at > at or row.source_hash != completion_hash(row):
            self._error(409, "COMPLETION_SOURCE_INTEGRITY_OR_TEMPORAL_INVALID")
        effective = getattr(row, "effective_at", None) or getattr(row, "approved_at", None)
        if effective and instant(effective) > at:
            self._error(409, "COMPLETION_SOURCE_NOT_EFFECTIVE")
        if getattr(row, "expires_at", None) and at >= instant(row.expires_at):
            self._error(409, "COMPLETION_SOURCE_EXPIRED")
        if hasattr(type(row), "supersedes_id"):
            query = self._scoped(type(row), workspace).where(
                type(row).supersedes_id == row.id, type(row).created_at <= at
            )
            if hasattr(type(row), "status"):
                query = query.where(type(row).status.in_(terminal_successor_states(type(row))))
            if hasattr(type(row), "updated_at"):
                query = query.where(type(row).updated_at <= at)
            for field in ("approved_at", "accepted_at", "effective_at", "verified_at"):
                if hasattr(type(row), field):
                    column = getattr(type(row), field)
                    query = query.where(column.is_(None) | (column <= at))
            if self.db.scalar(query.limit(1)):
                self._error(409, "COMPLETION_SOURCE_SUPERSEDED")
        if getattr(row, "status", None) in {"DRAFT", "REJECTED", "CANCELLED", "FAILED", "SUPERSEDED"}:
            self._error(409, "COMPLETION_SOURCE_NOT_ACCEPTED")
        for field in ("document_reference", "document_references", "evidence_references"):
            references = getattr(row, field, None)
            for pin in references if isinstance(references, list) else [references] if references else []:
                self._document(workspace, pin, as_of=at)
        for field in (
            "vendor_document_references",
            "safety_references",
            "completion_document_references",
            "verification_document_references",
        ):
            for pin in getattr(row, field, None) or []:
                self._document(workspace, pin, as_of=at)
        for field in ("source_references", "engineering_references", "instrument_references"):
            for pin in getattr(row, field, None) or []:
                if isinstance(pin, dict) and "target_kind" in pin:
                    self._reference_or_source(workspace, pin, at)
                else:
                    self._source(workspace, pin, at)
        for field in ("procedure_reference", "test_reference", "rfsu_reference", "authorization_reference"):
            if getattr(row, field, None):
                self._source(workspace, getattr(row, field), at)
        from app.modules.systems_completion.models import (
            CompletionCheckSheetExecution,
            CompletionMapping,
            SystemBoundary,
        )

        if isinstance(row, CompletionMapping):
            self._reference_or_source(workspace, row.target_reference, at)
        if isinstance(row, SystemBoundary):
            for pin in row.interface_references:
                self._reference_or_source(workspace, pin, at)
        if isinstance(row, CompletionCheckSheetExecution):
            self._check_execution_evidence(workspace, row, at)
        snapshot = getattr(row, "snapshot_json", None) or {}
        if snapshot.get("stage"):
            current = self.evaluate_readiness(workspace, snapshot["stage"], snapshot["target"], as_of=at)
            if current["state"] != "READY" or current["basis_hash"] != snapshot.get("basis_hash"):
                self._error(409, "COMPLETION_CERTIFICATE_BASIS_STALE")
        return row

    def source_targets(self, workspace, kind, limit=100, after_id=0):
        self._read_project(workspace)
        from app.modules.systems_completion.facade import SOURCE_MODELS

        model = SOURCE_MODELS.get(kind) or QUALITY_UPSTREAM_MODELS.get(kind)
        if kind == "ENGINEERING_REVIEW":
            from app.modules.engineering_foundation.models import EngineeringReview

            model = EngineeringReview
        if model is None:
            return {"items": [], "next_cursor": None}
        rows = list(
            self.db.scalars(
                self._scoped(model, workspace).where(model.id > after_id).order_by(model.id).limit(limit + 1)
            )
        )
        items = []
        for row in rows[:limit]:
            try:
                items.append(self.source_lookup(workspace, kind, row.id))
            except HTTPException as error:
                if error.status_code not in {403, 404, 409, 422}:
                    raise
        return {"items": items, "next_cursor": rows[limit - 1].id if len(rows) > limit else None}
