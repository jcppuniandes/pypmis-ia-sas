"""Existing versioned API entry for the O4A asset foundation."""

from fastapi import APIRouter, Depends, Query, Response
from pydantic import AwareDatetime

from app.modules.asset_information.contracts import ReasonIn
from app.modules.asset_information.core_router import router as core_router
from app.modules.asset_information.dependencies import expected, out, owner
from app.modules.asset_information.foundation_router import router as foundation_router
from app.modules.asset_information.models import CORE_COLLECTIONS
from app.modules.asset_information.operations_router import router as operations_router
from app.modules.asset_information.operations_service import OPERATIONS_COLLECTIONS
from app.modules.asset_information.profiles import AssetProfileIn, AssetProfileUpdateIn
from app.modules.portfolio_review.router import _idempotency_key

router = APIRouter()
ROOT = "/projects/{workspace_id}"


@router.get(ROOT + "/configuration")
def configuration(workspace_id: int, service=Depends(owner())):
    return service.configuration(workspace_id)


@router.get(ROOT + "/dashboard")
def dashboard(workspace_id: int, service=Depends(owner())):
    return service.dashboard(workspace_id)


@router.get(ROOT + "/source")
def source(
    workspace_id: int,
    source_type: str = Query(min_length=2, max_length=80),
    source_id: int = Query(gt=0),
    as_of: AwareDatetime | None = None,
    service=Depends(owner()),
):
    return service.source_lookup(workspace_id, source_type, source_id, as_of)


@router.get(ROOT + "/document-targets")
def documents(
    workspace_id: int, limit: int = Query(100, ge=1, le=200), after: int = Query(0, ge=0), service=Depends(owner())
):
    service._read_project(workspace_id)
    return service.document_targets(workspace_id, limit, after)


@router.get(ROOT + "/reference-targets")
def references(
    workspace_id: int,
    target_kind: str = Query(min_length=2, max_length=80),
    limit: int = Query(100, ge=1, le=200),
    after_id: int = Query(0, ge=0),
    service=Depends(owner()),
):
    return service.reference_targets(workspace_id, target_kind, limit, after_id)


@router.get(ROOT + "/trace")
def trace(workspace_id: int, entity_type: str, identity: int = Query(gt=0), service=Depends(owner())):
    return service.trace(workspace_id, entity_type, identity)


@router.get(ROOT + "/history")
def history(
    workspace_id: int,
    entity_type: str | None = None,
    entity_id: int | None = Query(None, gt=0),
    limit: int = Query(50, ge=1, le=200),
    after_id: int = Query(0, ge=0),
    service=Depends(owner()),
):
    return service.history(workspace_id, entity_type=entity_type, entity_id=entity_id, limit=limit, after_id=after_id)


@router.get("/admin/profiles")
def profiles(service=Depends(owner("admin.configure"))):
    return service.profiles()


@router.post("/admin/profiles", status_code=201)
def create_profile(
    payload: AssetProfileIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("admin.configure")),
):
    return out(response, service.create_profile(payload, key, version))


@router.put("/admin/profiles/{identity}")
def update_profile(
    identity: int,
    payload: AssetProfileUpdateIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("admin.configure")),
):
    return out(response, service.update_profile(identity, payload, version, key))


def profile_action(action):
    def command(
        identity: int,
        payload: ReasonIn,
        response: Response,
        version=Depends(expected),
        key=Depends(_idempotency_key),
        service=Depends(owner("admin.publish" if action == "publish" else "admin.configure")),
    ):
        return out(
            response,
            getattr(service, "publish_profile" if action == "publish" else "successor_profile")(
                identity, payload, version, key
            ),
        )

    router.add_api_route(
        "/admin/profiles/{identity}/" + action, command, methods=["POST"], name="asset_profile_" + action
    )


for _action in ("publish", "successor"):
    profile_action(_action)


def collection_routes(resource):
    def listing(
        workspace_id: int,
        limit: int = Query(50, ge=1, le=200),
        after_id: int = Query(0, ge=0),
        candidate_id: int | None = Query(None, gt=0),
        asset_id: int | None = Query(None, gt=0),
        service=Depends(owner()),
    ):
        return service.collection(
            workspace_id, resource, limit=limit, after_id=after_id, candidate_id=candidate_id, asset_id=asset_id
        )

    def detail(workspace_id: int, identity: int, response: Response, service=Depends(owner())):
        return out(response, service.detail(workspace_id, resource, identity))

    router.add_api_route(ROOT + "/" + resource, listing, methods=["GET"], name="asset_list_" + resource)
    router.add_api_route(
        ROOT + "/" + resource + "/{identity}", detail, methods=["GET"], name="asset_detail_" + resource
    )


router.include_router(core_router)
router.include_router(foundation_router)
router.include_router(operations_router)
for _resource in CORE_COLLECTIONS | OPERATIONS_COLLECTIONS:
    collection_routes(_resource)
