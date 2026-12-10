"""Specific O3C duties; provisioning never assigns an actor or native-domain rights."""

from fastapi import HTTPException
from sqlalchemy import inspect, select

from app.domain.models import PermissionCatalog, SecurityRole, SecurityRolePermission, Tenant
from app.modules.enterprise_structure.permissions import WORKSPACE_OPERATION_PERMISSIONS

ACTIONS = (
    "read",
    "system.edit",
    "system.approve",
    "completion.prepare",
    "completion.verify",
    "mc.approve",
    "commissioning.prepare",
    "commissioning.approve",
    "commissioning.execute",
    "commissioning.verify",
    "rfc.approve",
    "rfsu.approve",
    "turnover.prepare",
    "turnover.accept",
    "energization.authorize",
    "energization.record",
    "startup.record",
    "readiness.assess",
    "admin.configure",
    "admin.publish",
)
ROLE_ACTIONS = {
    "completion_definer": ["read", "system.edit"],
    "completion_preparer": ["read", "completion.prepare", "readiness.assess"],
    "completion_verifier": ["read", "completion.verify"],
    "completion_approver": ["read", "system.approve", "mc.approve", "completion.verify"],
    "precommissioning_executor": ["read", "commissioning.prepare", "commissioning.execute"],
    "commissioning_executor": ["read", "commissioning.prepare", "commissioning.execute", "readiness.assess"],
    "commissioning_verifier": ["read", "commissioning.verify", "commissioning.approve"],
    "startup_approver": ["read", "rfc.approve", "rfsu.approve", "energization.authorize"],
    "startup_operator": ["read", "energization.record", "startup.record"],
    "turnover_preparer": ["read", "turnover.prepare", "readiness.assess"],
    "turnover_acceptor": ["read", "turnover.accept"],
    "completion_configurator": ["read", "admin.configure"],
    "completion_publisher": ["read", "admin.configure", "admin.publish"],
    "organization_admin": list(ACTIONS),
    "operational_administrator": list(ACTIONS),
}


def require_completion_schema(db):
    if not inspect(db.connection()).has_table("completion_history"):
        raise HTTPException(409, detail={"code": "COMPLETION_MIGRATION_REQUIRED"})


def ensure_completion_permissions(db, tenant_id, actor_id):
    require_completion_schema(db)
    if db.scalar(select(Tenant.id).where(Tenant.id == tenant_id).with_for_update()) is None:
        raise HTTPException(404, detail={"code": "TENANT_NOT_FOUND"})
    keys = {f"systems_completion.{action}" for action in ACTIONS}
    prerequisites = {"enterprise_structure.read", "operational_context.read", *WORKSPACE_OPERATION_PERMISSIONS}
    permissions = {row.key: row for row in db.scalars(select(PermissionCatalog))}
    for key in sorted(keys | prerequisites):
        if key not in permissions:
            resource, action = key.rsplit(".", 1)
            row = PermissionCatalog(
                key=key,
                resource=resource,
                action=action,
                description=f"Governed Systems Completion duty {key}",
                risk_level="high" if action in {"approve", "accept", "authorize", "publish"} else "standard",
                status="active",
            )
            db.add(row)
            db.flush()
            permissions[key] = row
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
                description="Governed Systems Completion duty",
                is_system=True,
                status="active",
            )
            db.add(role)
            db.flush()
        assigned = set(
            db.scalars(
                select(SecurityRolePermission.permission_id).where(
                    SecurityRolePermission.tenant_id == tenant_id, SecurityRolePermission.role_id == role.id
                )
            )
        )
        for key in sorted(prerequisites | {f"systems_completion.{action}" for action in actions}):
            if permissions[key].id not in assigned:
                db.add(
                    SecurityRolePermission(
                        tenant_id=tenant_id,
                        role_id=role.id,
                        permission_id=permissions[key].id,
                        granted_by_user_id=actor_id,
                    )
                )
    db.flush()
