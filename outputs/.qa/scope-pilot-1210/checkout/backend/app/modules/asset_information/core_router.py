"""Typed asset identity, governance, adoption and activation commands."""

from fastapi import APIRouter, Depends, Query, Response
from pydantic import AwareDatetime

from app.modules.asset_information import schemas as s
from app.modules.asset_information.contracts import ReasonIn
from app.modules.asset_information.dependencies import expected, out, owner
from app.modules.portfolio_review.router import _idempotency_key

router = APIRouter()
ROOT = "/projects/{workspace_id}"


@router.get("/admin/asset-classes")
def classes(
    limit: int = Query(50, ge=1, le=200), after_id: int = Query(0, ge=0), service=Depends(owner("admin.configure"))
):
    return service.core_classes(limit=limit, after_id=after_id)


@router.get("/admin/asset-classes/{class_id}")
def class_detail(class_id: int, service=Depends(owner("admin.configure"))):
    return service.core_class_detail(class_id)


@router.post("/admin/asset-classes", status_code=201)
def create_class(
    payload: s.ClassIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("admin.configure")),
):
    return out(response, service.core_create_class(payload, key, version))


@router.post("/admin/asset-classes/{class_id}/attributes", status_code=201)
def define_attribute(
    class_id: int,
    payload: s.AttributeDefinitionIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("admin.configure")),
):
    return out(response, service.core_define_attribute(class_id, payload, version, key))


@router.post("/admin/asset-classes/{class_id}/publish")
def publish_class(
    class_id: int,
    payload: ReasonIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("admin.publish")),
):
    return out(response, service.core_publish_class(class_id, payload, version, key))


@router.post(ROOT + "/functional-locations", status_code=201)
def create_location(
    workspace_id: int,
    payload: s.LocationIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("location.prepare")),
):
    return out(response, service.core_create_location(workspace_id, payload, key, version))


@router.post(ROOT + "/functional-locations/{location_id}/revisions", status_code=201)
def revise_location(
    workspace_id: int,
    location_id: int,
    payload: s.LocationIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("location.prepare")),
):
    return out(response, service.core_revise_location(workspace_id, location_id, payload, version, key))


@router.post(ROOT + "/functional-location-versions/{version_id}/approve")
def approve_location(
    workspace_id: int,
    version_id: int,
    payload: ReasonIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("location.approve")),
):
    return out(response, service.core_approve_location(workspace_id, version_id, payload, version, key))


@router.post(ROOT + "/candidates", status_code=201)
def create_candidate(
    workspace_id: int,
    payload: s.CandidateIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("read")),
):
    return out(response, service.core_create_candidate(workspace_id, payload, key, version))


@router.post(ROOT + "/candidates/{candidate_id}/actions")
def candidate_action(
    workspace_id: int,
    candidate_id: int,
    payload: s.CandidateActionIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("candidate.prepare")),
):
    return out(response, service.core_candidate_action(workspace_id, candidate_id, payload, version, key))


@router.get(ROOT + "/candidates/{candidate_id}/readiness")
def candidate_readiness(
    workspace_id: int, candidate_id: int, as_of: AwareDatetime | None = None, service=Depends(owner())
):
    return service._evaluate_asset_readiness(workspace_id, candidate_id, as_of)


@router.post(ROOT + "/candidates/{candidate_id}/activate", status_code=201)
def activate(
    workspace_id: int,
    candidate_id: int,
    payload: s.ActivateAssetIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("asset.activate")),
):
    return out(response, service.core_activate_asset(workspace_id, candidate_id, payload, version, key))


@router.post(ROOT + "/source-mappings", status_code=201)
def map_source(
    workspace_id: int,
    payload: s.MappingIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("candidate.prepare")),
):
    return out(response, service.core_map_source(workspace_id, payload, key, version))


@router.post(ROOT + "/technical-data", status_code=201)
def propose_technical(
    workspace_id: int,
    payload: s.TechnicalDataIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("technical.prepare")),
):
    return out(response, service.core_propose_technical(workspace_id, payload, key, version))


@router.post(ROOT + "/technical-data/{data_id}/adopt")
def adopt_technical(
    workspace_id: int,
    data_id: int,
    payload: ReasonIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("technical.adopt")),
):
    return out(response, service.core_adopt_technical(workspace_id, data_id, payload, version, key))


@router.post(ROOT + "/data-conflicts/{conflict_id}/resolve")
def resolve_conflict(
    workspace_id: int,
    conflict_id: int,
    payload: s.ConflictResolutionIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("conflict.resolve")),
):
    return out(response, service.core_resolve_conflict(workspace_id, conflict_id, payload, version, key))


@router.post(ROOT + "/criticality-assessments", status_code=201)
def assess_criticality(
    workspace_id: int,
    payload: s.CriticalityIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("criticality.prepare")),
):
    return out(response, service.core_assess_criticality(workspace_id, payload, key, version))


@router.post(ROOT + "/criticality-assessments/{assessment_id}/approve")
def approve_criticality(
    workspace_id: int,
    assessment_id: int,
    payload: ReasonIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("criticality.approve")),
):
    return out(response, service.core_approve_criticality(workspace_id, assessment_id, payload, version, key))
