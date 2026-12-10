"""Permission-specific API owners; every write requires optimistic concurrency."""

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import get_tenant_id, get_user_id
from app.database.session import get_db
from app.modules.asset_information.service import AssetInformationService
from app.modules.enterprise_structure.permissions import require_enterprise_permission
from app.modules.portfolio_review.router import _etag


def expected(value: str = Header(..., alias="If-Match")):
    normalized = value.removeprefix("W/").strip('"')
    if not normalized.isdigit():
        raise HTTPException(400, detail={"code": "ASSET_INVALID_IF_MATCH"})
    return int(normalized)


def owner(action="read"):
    def dependency(
        request: Request,
        db: Session = Depends(get_db),
        tenant: int = Depends(get_tenant_id),
        actor: int = Depends(get_user_id),
    ):
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            value = request.headers.get("If-Match")
            if value is None:
                raise HTTPException(428, detail={"code": "ASSET_IF_MATCH_REQUIRED"})
            expected(value)
        access = require_enterprise_permission(db, tenant, actor, f"asset_information.{action}", bootstrap=False)
        return AssetInformationService(db, tenant, actor, access)

    return dependency


def out(response, value):
    if isinstance(value, dict) and "version" in value:
        _etag(response, value["version"])
    return value
