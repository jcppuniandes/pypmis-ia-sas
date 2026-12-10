"""O4B tests on an existing real O4A chain in the literal isolated database.

The fixture reads O4A identities but never creates or modifies O4A facts. Only
test users, explicit O4B duty assignments, module enablement and O4B commands
may be authored here. Normal runtime data and Project 14 are excluded.
"""

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from tests.asset_information_release_fixture import native_signatures
from tests.engineering_release_fixture import add_actor, request
from tests.operational_context_fixture import fixture_headers
from tests.test_procurement_consumer_release import signatures

from app.core.security import hash_password
from app.domain.models import AuthCredential, EnterpriseWorkspace, ProjectMembership, Tenant, UserAccount
from app.modules.asset_information.migration_schema import MODELS as ASSET_MODELS

URL = "postgresql+psycopg://o4a:o4a@127.0.0.1:5571/o4a"
CHECKPOINT = "native-fixture-ea83d70e208f.json"
QA = Path(__file__).resolve().parents[2] / "outputs/.qa/wave-o4b-20261129"
REASON = {"reason": "Explicit governed O4B isolated maintenance validation"}


def assert_database(db):
    assert os.getenv("PYPMIS_O4B_FIXTURE") == "disposable-only"
    assert db.bind.dialect.name == "postgresql"
    assert str(db.bind.url) == URL.replace(":o4a@", ":***@")
    assert (db.bind.url.host, db.bind.url.port, db.bind.url.database, db.bind.url.username) == (
        "127.0.0.1", 5571, "o4a", "o4a"
    )


def setup(db, client):
    """Reconstruct test access to the preserved chain without O4A setup calls."""
    from app.modules.maintenance_management.permissions import ROLE_ACTIONS, ensure_maintenance_permissions

    assert_database(db)
    source = QA.parent / "wave-o4a-20261124/native-fixtures" / CHECKPOINT
    data = json.loads(source.read_text("utf-8"))
    assert (data["tenant_id"], data["project_workspace_id"], data["legacy_project_id"]) == (
        11, 177375994, 47877674
    )
    assert data["project_workspace_id"] != 14 and data["legacy_project_id"] != 14
    f = SimpleNamespace(**data, db=db, client=client)
    f.token = "o4b-" + uuid4().hex[:12]
    f.users = {name: db.get(UserAccount, identity) for name, identity in data["user_ids"].items()}
    f.headers = {name: fixture_headers(actor) for name, actor in f.users.items()}
    f.workspaces = {name: db.get(EnterpriseWorkspace, identity) for name, identity in data["workspace_ids"].items()}
    f.foreign_tenant = db.get(Tenant, data["foreign_tenant_id"])
    assert all(f.users.values()) and all(f.workspaces.values())
    assert native_signatures(f) == data["asset_native_before"], "Never silently rebase a native checkpoint"
    # This is explicit isolated test setup, not provisioning triggered by GET.
    ensure_maintenance_permissions(db, f.tenant_id, f.users["admin"].id)
    browser_credentials = os.getenv("O4B_BROWSER_CREDENTIALS") == "explicit-isolated-only"
    f.browser_password = "O4b-disposable-only!" if browser_credentials else None
    for role in ROLE_ACTIONS:
        if role in {"organization_admin", "operational_administrator"}:
            continue
        add_actor(db, f, role, role, organization=role.endswith(("configurator", "publisher")))
        db.add(ProjectMembership(
            tenant_id=f.tenant_id, project_id=f.legacy_project_id,
            user_id=f.users[role].id, role="Executive Viewer",
            can_configure=False, can_capture_progress=False, can_capture_cost=False,
        ))
        if browser_credentials:
            db.add(AuthCredential(
                tenant_id=f.tenant_id, user_id=f.users[role].id, provider="local",
                password_hash=hash_password(f.browser_password), is_active=True,
            ))
    workspace = f.workspaces["direct"]
    enabled = workspace.defaults_json.get("enabled_modules", [])
    if "maintenance-management" not in enabled:
        workspace.defaults_json = workspace.defaults_json | {"enabled_modules": [*enabled, "maintenance-management"]}
    db.commit()
    f.maintenance_http = []
    f.native_before = native_signatures(f)
    f.asset_before = signatures(f, tuple(model.__tablename__ for model in ASSET_MODELS))
    f.asset_id, f.location_id, f.template_id = 9, 13, 6
    if browser_credentials:
        cut = os.getenv("O4B_CUT", "")
        assert cut and cut.replace("-", "").replace("_", "").isalnum()
        target = QA / cut
        target.mkdir(parents=True, exist_ok=True)
        manifest = {
            "database": URL, "ordinary_database_used": False, "tenant_id": f.tenant_id,
            "project_workspace_id": f.project_workspace_id, "legacy_project_id": f.legacy_project_id,
            "asset_id": f.asset_id, "location_id": f.location_id, "password": f.browser_password,
            "users": {role: f.users[role].email for role in ROLE_ACTIONS if role in f.users},
            "user_ids": {role: f.users[role].id for role in ROLE_ACTIONS if role in f.users},
            "o4a_chain_reused": True, "o4b_business_facts_precreated": True,
        }
        with (target / "browser-fixture.json").open("x", encoding="utf-8") as stream:
            json.dump(manifest, stream, indent=2)
    return f


def call(f, method, path, *, actor="admin", payload=None, version=0, key=None, params=None, workspace=None):
    base = f"/api/v1/maintenance-management/projects/{workspace or f.project_workspace_id}"
    response = request(
        f, method, path if path.startswith("/api/") else base + path,
        actor=actor, payload=payload, version=None if method == "GET" else version,
        key=key, params=params,
    )
    f.maintenance_http.append({
        "method": method, "path": path, "actor": actor,
        "expected_version": None if method == "GET" else version,
        "status": response.status_code,
        "code": response.json().get("detail", {}) if response.status_code >= 400 else None,
    })
    return response


def command(f, path, payload=None, *, actor="admin", version=0, key=None, status=201):
    response = call(f, "POST", path, actor=actor, payload=REASON | (payload or {}), version=version, key=key)
    assert response.status_code == status, f"{path}: {response.status_code}: {response.text}"
    return response.json()


def get(f, path, *, actor="admin", status=200, params=None):
    response = call(f, "GET", path, actor=actor, params=params)
    assert response.status_code == status, f"{path}: {response.status_code}: {response.text}"
    return response.json()


def preserve(f):
    after = native_signatures(f)
    asset_after = signatures(f, tuple(model.__tablename__ for model in ASSET_MODELS))
    return {
        "native_before": f.native_before, "native_after": after, "native_unchanged": after == f.native_before,
        "asset_before": f.asset_before, "asset_after": asset_after, "asset_unchanged": asset_after == f.asset_before,
    }


def save_proof(f, selection):
    preservation = preserve(f)
    cut = os.getenv("O4B_CUT", os.getenv("O4B_CORE_CUT", ""))
    assert cut and cut.replace("-", "").replace("_", "").isalnum()
    target = QA / cut
    target.mkdir(parents=True, exist_ok=True)
    proof = {
        "observed_at": datetime.now(UTC).isoformat(), "tenant_id": f.tenant_id,
        "workspace_id": f.project_workspace_id, "asset_id": f.asset_id,
        "source_checkpoint": CHECKPOINT, "upstream_chain_reused": True,
        "project_14_used": False, "external_cmms_integration_exercised": False,
        "commands": f.maintenance_http, "selected": selection, **preservation,
    }
    with (target / "lifecycle-evidence.json").open("x", encoding="utf-8") as stream:
        json.dump(proof, stream, ensure_ascii=False, indent=2)
    assert preservation["native_unchanged"] and preservation["asset_unchanged"]
    return proof


def setup_meter(db, client):
    """Reuse an existing canonical meter in another disposable tenant, unchanged."""
    from app.modules.maintenance_management.permissions import ensure_maintenance_permissions

    assert_database(db)
    paths = list((QA.parent / "wave-o4a-20261124/native-fixtures").glob("native-fixture-b7429d8e4*.json"))
    assert len(paths) == 1
    data = json.loads(paths[0].read_text("utf-8"))
    assert (data["tenant_id"], data["project_workspace_id"]) == (5, 115095529)
    assert data["legacy_project_id"] != 14
    f = SimpleNamespace(**data, db=db, client=client)
    f.token = "o4b-meter-" + uuid4().hex[:12]
    f.users = {name: db.get(UserAccount, identity) for name, identity in data["user_ids"].items()}
    f.headers = {name: fixture_headers(actor) for name, actor in f.users.items()}
    f.workspaces = {name: db.get(EnterpriseWorkspace, identity) for name, identity in data["workspace_ids"].items()}
    # This is explicitly isolated authority setup, not a query side effect.
    ensure_maintenance_permissions(db, f.tenant_id, f.users["admin"].id)
    add_actor(db, f, "maintenance_executor", "maintenance_executor")
    db.add(ProjectMembership(
        tenant_id=f.tenant_id, project_id=f.legacy_project_id,
        user_id=f.users["maintenance_executor"].id, role="Executive Viewer",
        can_configure=False, can_capture_progress=False, can_capture_cost=False,
    ))
    workspace = db.get(EnterpriseWorkspace, f.project_workspace_id)
    enabled = workspace.defaults_json.get("enabled_modules", [])
    if "maintenance-management" not in enabled:
        workspace.defaults_json = workspace.defaults_json | {"enabled_modules": [*enabled, "maintenance-management"]}
    db.commit()
    f.maintenance_http = []
    f.native_before = native_signatures(f)
    f.asset_before = signatures(f, tuple(model.__tablename__ for model in ASSET_MODELS))
    f.asset_id, f.location_id, f.meter_definition_id = 3, 5, 1
    return f
