"""Read-only readiness projections and explicit, audited O4A handover commands."""

from typing import Literal

from fastapi import APIRouter, Depends, Response
from pydantic import AwareDatetime

from app.modules.asset_information.contracts import ReasonIn
from app.modules.asset_information.dependencies import expected, out, owner
from app.modules.asset_information.operations_schemas import (
    AssessmentIn,
    CMMSActivationDecisionIn,
    CMMSApproveIn,
    CMMSFieldMappingIn,
    CMMSPackageIn,
    CMMSProfileIn,
    CMMSReadyIn,
    OperationsAcceptanceIn,
    OperationsAcceptancePreparationIn,
)
from app.modules.portfolio_review.router import _idempotency_key

router = APIRouter()
PROJECT = "/projects/{workspace_id}"


@router.get(PROJECT + "/readiness/{stage}/{subject_id}")
def readiness(
    workspace_id: int,
    stage: Literal["ASSET", "OPERATIONS", "CMMS"],
    subject_id: int,
    as_of: AwareDatetime | None = None,
    service=Depends(owner("read")),
):
    return service.evaluate_readiness(workspace_id, stage, subject_id, as_of=as_of)


@router.post(PROJECT + "/readiness/{stage}/{subject_id}", status_code=201)
def assess(
    workspace_id: int,
    stage: Literal["ASSET", "OPERATIONS", "CMMS"],
    subject_id: int,
    payload: AssessmentIn,
    response: Response,
    key=Depends(_idempotency_key),
    version=Depends(expected),
    service=Depends(owner("read")),
):
    return out(response, service.assess_readiness(workspace_id, stage, subject_id, payload, key, version))


@router.post(PROJECT + "/operations-acceptance-preparations", status_code=201)
def prepare_operations(
    workspace_id: int,
    payload: OperationsAcceptancePreparationIn,
    response: Response,
    key=Depends(_idempotency_key),
    version=Depends(expected),
    service=Depends(owner("operations.prepare")),
):
    return out(response, service.prepare_operations_acceptance(workspace_id, payload, key, version))


@router.post(PROJECT + "/operations-acceptances", status_code=201)
def accept_operations(
    workspace_id: int,
    payload: OperationsAcceptanceIn,
    response: Response,
    key=Depends(_idempotency_key),
    version=Depends(expected),
    service=Depends(owner("operations.accept")),
):
    return out(response, service.accept_operations(workspace_id, payload, key, version))


@router.get("/admin/cmms-profiles")
def profiles(service=Depends(owner("read"))):
    return service.cmms_profiles()


@router.post("/admin/cmms-profiles", status_code=201)
def profile_create(
    payload: CMMSProfileIn,
    response: Response,
    key=Depends(_idempotency_key),
    version=Depends(expected),
    service=Depends(owner("admin.configure")),
):
    return out(response, service.save_cmms_profile(payload, key, version))


@router.get("/admin/cmms-profiles/{identity}/field-mappings")
def mappings(identity: int, service=Depends(owner("read"))):
    return service.cmms_profile_mappings(identity)


@router.post("/admin/cmms-profiles/{identity}/field-mappings", status_code=201)
def mapping_create(
    identity: int,
    payload: CMMSFieldMappingIn,
    response: Response,
    key=Depends(_idempotency_key),
    version=Depends(expected),
    service=Depends(owner("admin.configure")),
):
    return out(response, service.add_cmms_mapping(identity, payload, key, version))


@router.post("/admin/cmms-profiles/{identity}/publish")
def profile_publish(
    identity: int,
    payload: ReasonIn,
    response: Response,
    key=Depends(_idempotency_key),
    version=Depends(expected),
    service=Depends(owner("admin.publish")),
):
    return out(response, service.publish_cmms_profile(identity, payload, key, version))


@router.post(PROJECT + "/cmms-packages", status_code=201)
def package_create(
    workspace_id: int,
    payload: CMMSPackageIn,
    response: Response,
    key=Depends(_idempotency_key),
    version=Depends(expected),
    service=Depends(owner("cmms.prepare")),
):
    return out(response, service.create_cmms_package(workspace_id, payload, key, version))


def action_route(action, dto, duty):
    def command(
        workspace_id: int,
        identity: int,
        payload: dto,
        response: Response,
        key=Depends(_idempotency_key),
        version=Depends(expected),
        service=Depends(owner(duty)),
    ):
        return out(response, service.cmms_package_action(workspace_id, identity, action, payload, key, version))

    router.add_api_route(
        PROJECT + f"/cmms-packages/{{identity}}/{action}", command, methods=["POST"], name=f"asset_cmms_{action}"
    )


for _action, _dto, _duty in (
    ("validate", ReasonIn, "cmms.validate"),
    ("evaluate", ReasonIn, "cmms.validate"),
    ("ready", CMMSReadyIn, "cmms.validate"),
    ("approve", CMMSApproveIn, "cmms.approve"),
    ("export", ReasonIn, "cmms.export"),
    ("adoption-decisions", CMMSActivationDecisionIn, "cmms.adopt"),
    ("supersede", ReasonIn, "cmms.prepare"),
):
    action_route(_action, _dto, _duty)


@router.get(PROJECT + "/cmms-export-artifacts/{identity}/content")
def export_content(workspace_id: int, identity: int, service=Depends(owner("read"))):
    artifact = service.cmms_export_content(workspace_id, identity)
    return Response(
        artifact.content,
        media_type=artifact.media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{artifact.filename}"',
            "ETag": f'"{artifact.sha256}"',
            "X-Content-Type-Options": "nosniff",
        },
    )
