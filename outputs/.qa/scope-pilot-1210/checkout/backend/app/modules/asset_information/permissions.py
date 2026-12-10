"""Explicit asset duties; no native-domain write privilege is provisioned."""

from fastapi import HTTPException
from sqlalchemy import inspect, select

from app.domain.models import PermissionCatalog, SecurityRole, SecurityRolePermission, Tenant
from app.modules.enterprise_structure.permissions import WORKSPACE_OPERATION_PERMISSIONS

ACTIONS = (
    "read",
    "location.prepare",
    "location.approve",
    "candidate.prepare",
    "asset.activate",
    "asset.revise",
    "technical.prepare",
    "technical.adopt",
    "conflict.resolve",
    "criticality.prepare",
    "criticality.approve",
    "documents.prepare",
    "warranty.prepare",
    "spares.prepare",
    "maintenance.prepare",
    "maintenance.approve",
    "operations.prepare",
    "operations.assess",
    "operations.accept",
    "cmms.prepare",
    "cmms.validate",
    "cmms.approve",
    "cmms.export",
    "cmms.adopt",
    "readiness.assess",
    "admin.configure",
    "admin.publish",
)
ROLE_ACTIONS = {
    "asset_preparer": [
        "read",
        "location.prepare",
        "candidate.prepare",
        "technical.prepare",
        "criticality.prepare",
        "documents.prepare",
        "warranty.prepare",
        "spares.prepare",
        "readiness.assess",
    ],
    "asset_approver": [
        "read",
        "location.approve",
        "asset.activate",
        "asset.revise",
        "technical.adopt",
        "conflict.resolve",
        "readiness.assess",
    ],
    "asset_criticality_approver": ["read", "criticality.approve"],
    "asset_maintenance_preparer": ["read", "maintenance.prepare", "documents.prepare"],
    "asset_maintenance_approver": ["read", "maintenance.approve"],
    "operations_preparer": ["read", "operations.prepare", "operations.assess", "readiness.assess", "documents.prepare"],
    "operations_acceptor": ["read", "operations.accept"],
    "cmms_preparer": ["read", "cmms.prepare", "cmms.validate", "cmms.export", "readiness.assess"],
    "cmms_approver": ["read", "cmms.approve", "readiness.assess"],
    "cmms_adopter": ["read", "cmms.adopt"],
    "asset_configurator": ["read", "admin.configure"],
    "asset_publisher": ["read", "admin.configure", "admin.publish"],
    "organization_admin": list(ACTIONS),
    "operational_administrator": list(ACTIONS),
}


def require_asset_schema(db):
    if not inspect(db.connection()).has_table("asset_history"):
        raise HTTPException(409, detail={"code": "ASSET_INFORMATION_MIGRATION_REQUIRED"})


def ensure_asset_permissions(db, tenant_id, actor_id):
    """Provision catalogs only through an explicit setup command, never a query."""
    require_asset_schema(db)
    if db.scalar(select(Tenant.id).where(Tenant.id == tenant_id).with_for_update()) is None:
        raise HTTPException(404, detail={"code": "TENANT_NOT_FOUND"})
    prerequisites = {"enterprise_structure.read", "operational_context.read", *WORKSPACE_OPERATION_PERMISSIONS}
    definitions = prerequisites | {f"asset_information.{action}" for action in ACTIONS}
    permissions = {row.key: row for row in db.scalars(select(PermissionCatalog))}
    for key in sorted(definitions):
        if key not in permissions:
            resource, action = key.rsplit(".", 1)
            row = PermissionCatalog(
                key=key,
                resource=resource,
                action=action,
                description=f"Governed asset duty {key}",
                risk_level="high" if action in {"activate", "approve", "accept", "publish", "adopt"} else "standard",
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
                description="Scoped asset information duty",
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
        for key in sorted(prerequisites | {f"asset_information.{action}" for action in actions}):
            if permissions[key].id not in existing:
                db.add(
                    SecurityRolePermission(
                        tenant_id=tenant_id,
                        role_id=role.id,
                        permission_id=permissions[key].id,
                        granted_by_user_id=actor_id,
                    )
                )
    db.flush()
