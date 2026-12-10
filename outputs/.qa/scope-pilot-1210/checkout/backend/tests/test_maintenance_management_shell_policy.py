"""O4B shell integration boundaries; no app startup or database writes."""

import ast
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.modules.workspace_context.navigator import DEFAULT_PROFILES, WorkspaceNavigatorService


class NavigationOwner(WorkspaceNavigatorService):
    def __init__(self, settings):
        self.settings = settings
        self.tenant_id = 1
        self.db = SimpleNamespace(scalars=lambda statement: SimpleNamespace(all=lambda: self.settings))

    def _module_definitions(self):
        return {}

    def _profile(self, type_code):
        return tuple(item for item in DEFAULT_PROFILES[type_code] if item.code == "maintenance-management"), True


def resolve(*, enabled=(), permission=True, settings=(), status="active", workspace_type="project"):
    workspace = SimpleNamespace(
        id=123, status=status, workspace_type_code=workspace_type,
        defaults_json={"enabled_modules": list(enabled)},
    )
    return NavigationOwner(settings).resolve(
        workspace, user_permissions={"maintenance_management.read"} if permission else set()
    )[0]


def test_maintenance_navigation_uses_only_project_profile_and_exact_permission():
    profile = next(item for item in DEFAULT_PROFILES["project"] if item.code == "maintenance-management")
    assert profile.permission_key == "maintenance_management.read"
    for kind, items in DEFAULT_PROFILES.items():
        if kind != "project":
            assert all(item.code != profile.code for item in items)


def test_enabled_module_and_exact_permission_are_both_required_to_show_navigation():
    items = resolve(enabled=["maintenance-management"])
    assert len(items) == 1 and items[0].route == "/workspaces/123/maintenance-management"
    assert not resolve(enabled=["maintenance-management"], permission=False)
    assert not resolve(enabled=[])
    assert not resolve(enabled=["asset-information"])


def test_explicit_module_setting_overrides_workspace_snapshot():
    disabled = [SimpleNamespace(module_key="maintenance-management", enabled=False)]
    enabled = [SimpleNamespace(module_key="maintenance-management", enabled=True)]
    assert not resolve(enabled=["maintenance-management"], settings=disabled)
    assert len(resolve(settings=enabled)) == 1
    assert not resolve(settings=enabled, permission=False)


@pytest.mark.parametrize("status", ["pending", "draft", "inactive"])
def test_inactive_project_cannot_expose_operational_maintenance(status):
    assert not resolve(enabled=["maintenance-management"], status=status)


@pytest.mark.parametrize("kind", ["enterprise", "business-unit", "portfolio", "property", "facility", "warehouse"])
def test_enabling_project_module_does_not_duplicate_it_in_other_workspace_types(kind):
    assert not resolve(enabled=["maintenance-management"], workspace_type=kind)


def test_local_runtime_create_all_excludes_maintenance_migration_owned_tables():
    # Inspect the real local-runtime selection without importing app.main, whose
    # lifespan belongs to separate PostgreSQL tests rather than pure contracts.
    path = Path(__file__).parents[1] / "app/main.py"
    tree = ast.parse(path.read_text("utf-8"))
    runtime = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "_create_schema_for_local_runtime")
    migration = next(node for node in runtime.body if isinstance(node, ast.Assign) and any(
        isinstance(target, ast.Name) and target.id == "migration_only" for target in node.targets
    ))
    assert "MAINTENANCE_MIGRATION_TABLE_NAMES" in {node.id for node in ast.walk(migration.value) if isinstance(node, ast.Name)}
    tables = next(node for node in runtime.body if isinstance(node, ast.Assign) and any(
        isinstance(target, ast.Name) and target.id == "tables" for target in node.targets
    ))
    assert isinstance(tables.value, ast.ListComp)
    assert any(isinstance(node, ast.Compare) and any(isinstance(op, ast.NotIn) for op in node.ops)
               and isinstance(node.comparators[0], ast.Name) and node.comparators[0].id == "migration_only"
               for node in ast.walk(tables.value))
