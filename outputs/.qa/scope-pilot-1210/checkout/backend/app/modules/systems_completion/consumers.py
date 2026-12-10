"""Explicit scoped adoption and read-only milestone evidence for native owners."""

from typing import Literal

from fastapi import APIRouter, Depends, Header, Query, Response
from pydantic import Field
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from app.api.deps import get_tenant_id, get_user_id
from app.core.time import utc_now
from app.database.session import get_db
from app.modules.enterprise_structure.permissions import require_enterprise_permission
from app.modules.portfolio_review.router import _etag, _idempotency_key
from app.modules.quality.sources import instant
from app.modules.systems_completion.consumer_models import CompletionConsumerDecision
from app.modules.systems_completion.facade import SystemsCompletionService
from app.modules.systems_completion.schemas import ReasonIn, SourcePinIn

KINDS = {"MC", "RFC", "RFSU", "TURNOVER_ACCEPTANCE", "PRECOMMISSIONING_EXECUTION", "COMMISSIONING_EXECUTION"}
FORECAST_KINDS = KINDS | {
    "COMPLETION_TARGET",
    "SYSTEM_TARGET",
    "PRECOMMISSIONING_TARGET",
    "COMMISSIONING_TARGET",
    "TURNOVER_TARGET",
}
PERMISSIONS = {
    "progress": "progress.capture",
    "forecast": "forecast.assumption.edit",
    "contracts": "contracts.read",
    "cost": "cost.read",
    "schedule": "schedule_foundation.read",
}


class AdoptionIn(ReasonIn):
    source_reference: SourcePinIn
    decision: Literal["ADOPT", "REJECT", "RECONCILE"]
    linked_entity_id: int = Field(gt=0)


def _scoped_owner(db, tenant, actor, domain, workspace, *, write=False):
    from app.modules.forecast_foundation.service import ForecastFoundationService
    from app.modules.quality.consumer_router import OWNERS

    permission = (
        PERMISSIONS[domain] if write else ("schedule_foundation.read" if domain == "schedule" else domain + ".read")
    )
    access = require_enterprise_permission(db, tenant, actor, permission, bootstrap=False)
    native_class = ForecastFoundationService if domain == "forecast" else OWNERS[domain.upper()][0]
    owner = native_class(db, tenant, actor, access)
    project = owner._project(workspace)
    owner._scope(project, access)
    return SystemsCompletionService(db, tenant, actor, None)


def bind_native(owner, workspace, domain, identity, source, *, require_pending=True):
    from app.modules.forecast_foundation.models import ForecastVersion
    from app.modules.progress_foundation.models import ProgressMeasurement

    row = owner._get(ProgressMeasurement if domain == "progress" else ForecastVersion, workspace, identity)
    if require_pending and row.status not in {"DRAFT", "SUBMITTED", "UNDER_REVIEW"}:
        owner._error(409, "COMPLETION_PENDING_NATIVE_RECORD_REQUIRED")
    if domain == "progress":
        target = {
            "system_id": source["facts"]["system_id"],
            "subsystem_id": source["facts"].get("subsystem_id"),
        }
        at = utc_now()
        mappings = owner._effective_mappings(workspace, target, at)
        extents = owner._mapping_extents(workspace, mappings, at)
        iwps = {row.work_package_id} if row.work_package_id is not None else set()
        # Scope-first native measurements intentionally keep work_package_id
        # empty. Reuse their governed Field provenance; never rewrite the
        # measurement or infer an IWP from a name or a matching Scope alone.
        for pin in (getattr(row, "source_snapshot", None) or {}).get("field_operations", []):
            from app.modules.field_operations.consumer_sources import read_field_source

            current = read_field_source(
                owner.db,
                owner.tenant_id,
                workspace,
                pin["source_entity_type"],
                pin["source_entity_id"],
                pin["source_version"],
                pin["source_hash"],
            )
            if current != pin:
                owner._error(409, "COMPLETION_NATIVE_FIELD_PROVENANCE_CHANGED")
            if current["facts"].get("scope_item_id") != row.scope_item_id:
                owner._error(422, "COMPLETION_NATIVE_PROGRESS_SCOPE_MISMATCH")
            if current["facts"].get("iwp_id") is not None:
                iwps.add(current["facts"]["iwp_id"])
        if row.scope_item_id not in extents or not all(
            owner._mapped_iwp(workspace, mappings, identity) for identity in iwps or {None}
        ):
            owner._error(422, "COMPLETION_NATIVE_PROGRESS_SCOPE_MISMATCH")
    return row


def progress_completion_gate(owner, workspace, measurement):
    if not inspect(owner.db.connection()).has_table("completion_consumer_decisions"):
        return []
    rows = list(
        owner.db.scalars(
            select(CompletionConsumerDecision)
            .where(
                CompletionConsumerDecision.tenant_id == owner.tenant_id,
                CompletionConsumerDecision.project_workspace_id == workspace,
                CompletionConsumerDecision.consumer == "PROGRESS",
                CompletionConsumerDecision.linked_entity_type == "ProgressMeasurement",
                CompletionConsumerDecision.linked_entity_id == measurement.id,
            )
            .order_by(CompletionConsumerDecision.id)
        )
    )
    latest = {(row.source_entity_type, row.source_root_id): row for row in rows}
    facade = SystemsCompletionService(owner.db, owner.tenant_id, owner.actor_id, None)
    for row in latest.values():
        if row.decision == "REJECT":
            continue
        current = facade.source_lookup(workspace, row.source_entity_type, row.source_entity_id)
        if current != row.source_snapshot:
            owner._error(409, "PROGRESS_COMPLETION_EVIDENCE_REQUIRES_RECONCILIATION")
        bind_native(facade, workspace, "progress", measurement.id, current, require_pending=False)
    return list(latest.values())


def forecast_completion_gate(owner, workspace, version):
    """An adopted signal must remain current before a native Forecast decision."""
    if not inspect(owner.db.connection()).has_table("completion_consumer_decisions"):
        return []
    rows = owner.db.scalars(
        select(CompletionConsumerDecision)
        .where(
            CompletionConsumerDecision.tenant_id == owner.tenant_id,
            CompletionConsumerDecision.project_workspace_id == workspace,
            CompletionConsumerDecision.consumer == "FORECAST",
            CompletionConsumerDecision.linked_entity_type == "ForecastVersion",
            CompletionConsumerDecision.linked_entity_id == version.id,
        )
        .order_by(CompletionConsumerDecision.id)
    )
    latest = {(row.source_entity_type, row.source_root_id): row for row in rows}
    facade = SystemsCompletionService(owner.db, owner.tenant_id, owner.actor_id, None)
    for row in latest.values():
        if row.decision == "REJECT":
            continue
        current = facade.source_lookup(workspace, row.source_entity_type, row.source_entity_id)
        if current != row.source_snapshot:
            owner._error(409, "FORECAST_COMPLETION_EVIDENCE_REQUIRES_RECONCILIATION")
    return list(latest.values())


def router_for(domain):
    router = APIRouter()
    path = "/projects/{workspace_id}/completion-adoptions"

    @router.get(path + "/lookup")
    def lookup(
        workspace_id: int,
        source_type: str = Query(min_length=2, max_length=60),
        source_id: int = Query(gt=0),
        db: Session = Depends(get_db),
        tenant: int = Depends(get_tenant_id),
        actor: int = Depends(get_user_id),
    ):
        owner = _scoped_owner(db, tenant, actor, domain, workspace_id)
        if source_type not in (FORECAST_KINDS if domain == "forecast" else KINDS):
            owner._error(422, "COMPLETION_CONSUMER_MILESTONE_KIND_INVALID")
        return owner.source_lookup(workspace_id, source_type, source_id)

    if domain not in {"progress", "forecast"}:
        return router

    @router.post(path, status_code=201)
    def adopt(
        workspace_id: int,
        payload: AdoptionIn,
        response: Response,
        if_match: str = Header(..., alias="If-Match"),
        key=Depends(_idempotency_key),
        db: Session = Depends(get_db),
        tenant: int = Depends(get_tenant_id),
        actor: int = Depends(get_user_id),
    ):
        from app.modules.systems_completion.router import expected

        version = expected(if_match)
        owner = _scoped_owner(db, tenant, actor, domain, workspace_id, write=True)

        def apply():
            if payload.source_reference.source_type not in (FORECAST_KINDS if domain == "forecast" else KINDS):
                owner._error(422, "COMPLETION_CONSUMER_MILESTONE_KIND_INVALID")
            source = owner._source(workspace_id, payload.source_reference)
            linked = bind_native(owner, workspace_id, domain, payload.linked_entity_id, source)
            previous = db.scalar(
                owner._scoped(CompletionConsumerDecision, workspace_id)
                .where(
                    CompletionConsumerDecision.consumer == domain.upper(),
                    CompletionConsumerDecision.linked_entity_type == type(linked).__name__,
                    CompletionConsumerDecision.linked_entity_id == linked.id,
                    CompletionConsumerDecision.source_entity_type == source["source_type"],
                    CompletionConsumerDecision.source_root_id == source["source_root_id"],
                )
                .order_by(CompletionConsumerDecision.version.desc())
                .limit(1)
            )
            owner._version(previous.version if previous else 0, version)
            if payload.decision == "RECONCILE" and previous is None:
                owner._error(409, "COMPLETION_RECONCILIATION_PREDECESSOR_REQUIRED")
            row = CompletionConsumerDecision(
                **owner._base(workspace_id),
                consumer=domain.upper(),
                source_entity_type=source["source_type"],
                source_entity_id=source["source_id"],
                source_root_id=source["source_root_id"],
                source_version=source["source_version"],
                source_hash=source["source_hash"],
                observed_at=instant(source["observed_at"]),
                decision=payload.decision,
                linked_entity_type=type(linked).__name__,
                linked_entity_id=linked.id,
                source_snapshot=source,
                previous_decision_id=previous.id if previous else None,
                reason=payload.reason,
            )
            row.version = previous.version + 1 if previous else 1
            db.add(row)
            db.flush()
            owner._event("consumer.decision", row.id, {"consumer": domain, "reason": payload.reason, "source": source})
            return owner._out(row)

        result = owner._write("consumer." + domain, workspace_id, payload, key, apply, expected=version)
        _etag(response, result["version"])
        return result

    return router
