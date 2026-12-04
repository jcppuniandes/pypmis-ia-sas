"""Explicit O4B duties; setup is a command, never a GET side effect."""

from fastapi import HTTPException
from sqlalchemy import inspect, select

from app.domain.models import PermissionCatalog, SecurityRole, SecurityRolePermission, Tenant
from app.modules.enterprise_structure.permissions import WORKSPACE_OPERATION_PERMISSIONS

ACTIONS = (
    "read",
    "request.prepare",
    "work.prepare",
    "work.approve",
    "work.execute",
    "work.complete",
    "return_service",
    "pm.prepare",
    "pm.approve",
    "reading.record",
    "failure.record",
    "usage.record",
)
ROLE_ACTIONS = {
    "maintenance_preparer": ["read", "request.prepare", "work.prepare", "pm.prepare", "failure.record"],
    "maintenance_approver": ["read", "work.approve", "pm.approve"],
    "maintenance_executor": [
        "read",
        "work.execute",
        "work.complete",
        "reading.record",
        "usage.record",
        "failure.record",
    ],
    "maintenance_return_acceptor": ["read", "return_service"],
    "maintenance_reader": ["read"],
    "organization_admin": list(ACTIONS),
    "operational_administrator": list(ACTIONS),
}


def require_maintenance_schema(db):
    if not inspect(db.connection()).has_table("maintenance_history"):
        raise HTTPException(409, detail={"code": "MAINTENANCE_MIGRATION_REQUIRED"})


def ensure_maintenance_permissions(db, tenant_id, actor_id):
    require_maintenance_schema(db)
    if db.scalar(select(Tenant.id).where(Tenant.id == tenant_id).with_for_update()) is None:
        raise HTTPException(404, detail={"code": "TENANT_NOT_FOUND"})
    prerequisites = {"enterprise_structure.read", "operational_context.read", *WORKSPACE_OPERATION_PERMISSIONS}
    definitions = prerequisites | {f"maintenance_management.{action}" for action in ACTIONS}
    catalog = {row.key: row for row in db.scalars(select(PermissionCatalog))}
    for key in sorted(definitions - catalog.keys()):
        resource, action = key.rsplit(".", 1)
        row = PermissionCatalog(
            key=key,
            resource=resource,
            action=action,
            description=f"Governed maintenance duty {key}",
            risk_level="high" if action in {"approve", "complete", "return_service"} else "standard",
            status="active",
        )
        db.add(row)
        db.flush()
        catalog[key] = row
    roles = {row.code: row for row in db.scalars(select(SecurityRole).where(SecurityRole.tenant_id == tenant_id))}
    for code, actions in ROLE_ACTIONS.items():
        role = roles.get(code)
        if role is None:
            if code in {"organization_admin", "operational_administrator"}:
                continue
            role = SecurityRole(
                tenant_id=tenant_id,
                code=code,
                name=code.replace("_", " ").title(),
                description="Scoped maintenance execution duty",
                is_system=True,
                status="active",
            )
            db.add(role)
            db.flush()
        existing = set(
            db.scalars(
                select(SecurityRolePermission.permission_id).where(
                    SecurityRolePermission.tenant_id == tenant_id, SecurityRolePermission.role_id == role.id
                )
            )
        )
        for key in sorted(prerequisites | {f"maintenance_management.{action}" for action in actions}):
            if catalog[key].id not in existing:
                db.add(
                    SecurityRolePermission(
                        tenant_id=tenant_id, role_id=role.id, permission_id=catalog[key].id, granted_by_user_id=actor_id
                    )
                )
    db.flush()
