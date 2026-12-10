"""HTTP owners always supply real authorization and optimistic command headers."""

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import get_tenant_id, get_user_id
from app.database.session import get_db
from app.modules.enterprise_structure.permissions import require_enterprise_permission
from app.modules.maintenance_management.service import MaintenanceManagementService
from app.modules.portfolio_review.router import _etag


def expected(value: str = Header(..., alias="If-Match")):
    normalized = value.removeprefix("W/").strip('"')
    if not normalized.isdigit():
        raise HTTPException(400, detail={"code": "MAINTENANCE_INVALID_IF_MATCH"})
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
                raise HTTPException(428, detail={"code": "MAINTENANCE_IF_MATCH_REQUIRED"})
            expected(value)
        access = require_enterprise_permission(db, tenant, actor, f"maintenance_management.{action}", bootstrap=False)
        return MaintenanceManagementService(db, tenant, actor, access)

    return dependency


def out(response, value):
    if isinstance(value, dict) and "version" in value:
        _etag(response, value["version"])
    return value
