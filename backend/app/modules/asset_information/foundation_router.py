"""Explicit foundation commands and pure documentation-readiness queries."""

from fastapi import APIRouter, Depends, Query, Response
from pydantic import AwareDatetime

from app.modules.asset_information import foundation_schemas as schemas
from app.modules.asset_information.dependencies import expected, out, owner
from app.modules.asset_information.foundation_service import DUTIES
from app.modules.portfolio_review.router import _idempotency_key

router = APIRouter()
ROOT = "/projects/{workspace_id}"


@router.get(ROOT + "/documents/readiness")
def documentation_readiness(
    workspace_id: int,
    subject_kind: str = Query(pattern="^(CANDIDATE|ASSET)$"),
    subject_id: int = Query(gt=0),
    as_of: AwareDatetime | None = None,
    service=Depends(owner("read")),
):
    return service._documentation_readiness(workspace_id, subject_kind, subject_id, as_of)


INPUTS = {
    "warranties": schemas.WarrantyIn,
    "document-requirements": schemas.DocumentRequirementIn,
    "documents": schemas.DocumentMappingIn,
    "spare-requirements": schemas.SpareRequirementIn,
    "spares": schemas.SpareMappingIn,
    "boms": schemas.BOMIn,
    "maintenance-strategies": schemas.StrategyIn,
    "maintenance-task-templates": schemas.TaskIn,
    "maintenance-plan-templates": schemas.PlanIn,
    "meters": schemas.MeterIn,
    "training-requirements": schemas.TrainingRequirementIn,
    "training": schemas.TrainingEvidenceIn,
    "procedures": schemas.ProcedureIn,
    "staffing-gaps": schemas.StaffingIn,
}


def _register(resource, schema):
    def collection(
        workspace_id: int,
        candidate_id: int | None = Query(None, gt=0),
        asset_id: int | None = Query(None, gt=0),
        limit: int = Query(50, ge=1, le=200),
        after_id: int = Query(0, ge=0),
        service=Depends(owner("read")),
    ):
        return service.foundation_collection(
            workspace_id, resource, candidate_id=candidate_id, asset_id=asset_id, limit=limit, after_id=after_id
        )

    def detail(workspace_id: int, identity: int, response: Response, service=Depends(owner("read"))):
        return out(response, service.foundation_detail(workspace_id, resource, identity))

    def create(
        workspace_id: int,
        payload: schema,
        response: Response,
        version=Depends(expected),
        key=Depends(_idempotency_key),
        service=Depends(owner(DUTIES[resource])),
    ):
        return out(response, service.foundation_create(workspace_id, resource, payload, version, key))

    for method, endpoint, suffix in (("GET", collection, ""), ("GET", detail, "/{identity}"), ("POST", create, "")):
        router.add_api_route(
            ROOT + "/" + resource + suffix,
            endpoint,
            methods=[method],
            name="asset_foundation_" + resource.replace("-", "_") + "_" + endpoint.__name__,
            status_code=201 if method == "POST" else 200,
        )


for _resource, _schema in INPUTS.items():
    _register(_resource, _schema)


def _register_action(resource):
    def action(
        workspace_id: int,
        identity: int,
        payload: schemas.FoundationActionIn,
        response: Response,
        version=Depends(expected),
        key=Depends(_idempotency_key),
        service=Depends(owner("maintenance.approve")),
    ):
        return out(response, service.foundation_action(workspace_id, resource, identity, payload, version, key))

    router.add_api_route(
        ROOT + "/" + resource + "/{identity}/actions",
        action,
        methods=["POST"],
        name="asset_foundation_" + resource.replace("-", "_") + "_action",
    )


for _resource in ("maintenance-strategies", "maintenance-task-templates", "maintenance-plan-templates"):
    _register_action(_resource)
