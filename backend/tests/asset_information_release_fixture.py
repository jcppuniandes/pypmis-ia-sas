"""O4A isolated evidence uses actual native commands, without mocking lifecycles.

This harness alone provisions synthetic tenants and grants their test actors.
All completion, asset, readiness and handover facts are authored through HTTP.
Only literal loopback5571/o4a is allowed; normal data and Project14 are excluded.
"""

import json
import os
import re
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

from sqlalchemy import select
from tests.engineering_release_fixture import TODAY, add_actor, cde_document, request
from tests.field_operations_release_fixture import approve_report
from tests.operational_context_fixture import fixture_headers
from tests.quality_release_fixture import create_acceptance
from tests.quality_release_fixture import setup as quality_setup
from tests.systems_completion_release_fixture import (
    QA_NATIVE_TABLES,
    create_as_built_revision,
    create_commissioning,
    create_completion,
    create_precommissioning,
    create_turnover,
    pin,
    target,
)
from tests.systems_completion_release_fixture import (
    command as completion_command,
)
from tests.systems_completion_release_fixture import (
    source as completion_source,
)
from tests.test_procurement_consumer_release import signatures
from tests.test_procurement_o2b_release import cmd as procurement_command
from tests.test_procurement_o2b_release import expect

from app.core.security import hash_password
from app.domain.models import AuthCredential, EnterpriseWorkspace, ProjectMembership, SecurityRole, Tenant, UserAccount
from app.modules.asset_information.permissions import ROLE_ACTIONS, ensure_asset_permissions
from app.modules.asset_information.policy import DEFAULT_PROFILE
from app.modules.systems_completion.migration_schema import MODELS as COMPLETION_MODELS
from app.modules.systems_completion.permissions import ROLE_ACTIONS as COMPLETION_ROLES
from app.modules.systems_completion.permissions import ensure_completion_permissions
from app.modules.systems_completion.policy import DEFAULT_PROFILE as COMPLETION_PROFILE

REASON = {"reason": "Controlled O4A validation through governed native and asset lifecycles"}
URL = "postgresql+psycopg://o4a:o4a@127.0.0.1:5571/o4a"
NATIVE_CACHE = Path(__file__).resolve().parents[2] / "outputs/.qa/wave-o4a-20261124/native-fixtures"
NATIVE_FIELDS = (
    "token",
    "tenant_id",
    "project_workspace_id",
    "legacy_project_id",
    "scope_items",
    "plan_items",
    "chain",
    "ifc",
    "engineering_revision",
    "completion_system",
    "completion_subsystem",
    "completion_package",
    "completion_document",
    "completion_as_built_revision",
    "completion_as_built_document",
    "completion_as_built_pin",
    "completion_field_pin",
    "completion_quality_pin",
    "completion_engineering_pin",
    "asset_material_id",
    "turnover_acceptance",
    "turnover_package",
    "turnover_dossier",
    "asset_native_before",
)
OPTIONAL_NATIVE_FIELDS = (
    "asset_wrong_material_id",
    "current_schedule_version",
    "field_equipment_reference",
    "asset_superseded_turnover_pin",
    "asset_stale_document_pin",
)


def now():
    return datetime.now(UTC).isoformat()


def assert_database(db):
    assert os.getenv("PYPMIS_O4A_FIXTURE") == "disposable-only"
    assert db.bind.dialect.name == "postgresql"
    assert (db.bind.url.host, db.bind.url.port, db.bind.url.database, db.bind.url.username) == (
        "127.0.0.1",
        5571,
        "o4a",
        "o4a",
    )


def root(f, workspace=None):
    return f"/api/v1/asset-information/projects/{workspace or f.project_workspace_id}"


def call(f, method, path, *, actor="asset_preparer", payload=None, version=0, key=None, params=None):
    response = request(
        f,
        method,
        path if path.startswith("/api") else root(f) + path,
        actor=actor,
        payload=payload,
        version=version if method != "GET" else None,
        key=key,
        params=params,
    )
    if hasattr(f, "asset_http"):
        f.asset_http.append(
            {
                "method": method,
                "path": path,
                "actor": actor,
                "expected_version": version,
                "status": response.status_code,
            }
        )
    return response


def command(f, path, payload=None, *, actor="asset_preparer", version=0, key=None, status=201):
    response = call(f, "POST", path, actor=actor, payload=REASON | (payload or {}), version=version, key=key)
    assert response.status_code == status, f"{path}: {response.status_code}: {response.text}"
    return response.json()


def source(f, kind, identity):
    return expect(call(f, "GET", "/source", params={"source_type": kind, "source_id": identity}), 200)


def detail(f, resource, identity, *, actor="asset_preparer"):
    return expect(call(f, "GET", f"/{resource}/{identity}", actor=actor), 200)


def native_signatures(f):
    tables = tuple(dict.fromkeys((*QA_NATIVE_TABLES, *(model.__tablename__ for model in COMPLETION_MODELS))))
    return signatures(f, tables)


def _actor(db, f, label, role, *, organization=False, credentials=False):
    add_actor(db, f, label, role, organization=organization)
    user = f.users[label]
    db.add(
        ProjectMembership(
            tenant_id=f.tenant_id,
            project_id=f.legacy_project_id,
            user_id=user.id,
            role="Executive Viewer",
            can_configure=organization,
            can_capture_progress=False,
            can_capture_cost=False,
        )
    )
    if credentials:
        db.add(
            AuthCredential(
                tenant_id=f.tenant_id,
                user_id=user.id,
                provider="local",
                password_hash=hash_password(f.password),
                is_active=True,
            )
        )


def _save_native_fixture(f):
    """Private checkpoint of real upstream facts, not a replacement for their APIs."""
    NATIVE_CACHE.mkdir(parents=True, exist_ok=True)
    data = {name: getattr(f, name) for name in NATIVE_FIELDS}
    data.update({name: getattr(f, name, None) for name in OPTIONAL_NATIVE_FIELDS})
    data.update(
        user_ids={name: row.id for name, row in f.users.items()},
        workspace_ids={name: row.id for name, row in f.workspaces.items()},
        foreign_tenant_id=f.foreign_tenant.id,
        headers=f.headers,
        created_at=now(),
    )
    path = NATIVE_CACHE / ("native-fixture-" + f.token + ".json")
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2)
    return path


def _load_native_fixture(db, client, filename):
    assert re.fullmatch(r"native-fixture-[A-Za-z0-9_-]+\.json", filename)
    data = json.loads((NATIVE_CACHE / filename).read_text("utf-8"))
    f = SimpleNamespace(**{name: data[name] for name in NATIVE_FIELDS})
    for name in OPTIONAL_NATIVE_FIELDS:
        setattr(f, name, data.get(name))
    assert f.project_workspace_id != 14 and f.legacy_project_id != 14
    f.db, f.client, f.asset_http = db, client, []
    f.users = {name: db.get(UserAccount, identity) for name, identity in data["user_ids"].items()}
    assert all(row is not None for row in f.users.values())
    f.workspaces = {name: db.get(EnterpriseWorkspace, identity) for name, identity in data["workspace_ids"].items()}
    f.foreign_tenant = db.get(Tenant, data["foreign_tenant_id"])
    # The checkpoint retains identities and native facts, never bearer-token
    # lifetime. Mint the same real signed fixture credentials for this run.
    f.headers = {name: fixture_headers(row) for name, row in f.users.items()}
    f.native_reused = True
    assert native_signatures(f) == f.asset_native_before, "Native checkpoint changed; never silently rebase"
    return f


def setup(db, client, *, credentials=False, publish=True):
    assert_database(db)
    reuse = os.getenv("PYPMIS_O4A_REUSE_NATIVE", "")
    if reuse:
        assert not credentials, "Fresh credentials/browser fixture must not use a debug checkpoint"
        f = _load_native_fixture(db, client, reuse)
        if publish:
            publish_profile(f)
        return f
    f = quality_setup(db, client, credentials=credentials, publish=True)
    f.asset_http = []
    assert f.project_workspace_id != 14 and f.legacy_project_id != 14
    if not credentials:
        approve_report(f)
    create_acceptance(f)
    create_as_built_revision(f)
    for label in ("direct", "other_project"):
        workspace = f.workspaces[label]
        workspace.defaults_json = workspace.defaults_json | {
            "enabled_modules": [
                *workspace.defaults_json.get("enabled_modules", []),
                "systems-completion",
                "commissioning",
                "asset-information",
                "operations-readiness-cmms",
            ]
        }
    ensure_completion_permissions(db, f.tenant_id, f.users["admin"].id)
    ensure_completion_permissions(db, f.foreign_tenant.id, f.users["foreign"].id)
    ensure_asset_permissions(db, f.tenant_id, f.users["admin"].id)
    ensure_asset_permissions(db, f.foreign_tenant.id, f.users["foreign"].id)
    for label in COMPLETION_ROLES:
        if label not in {"organization_admin", "operational_administrator"}:
            _actor(
                db,
                f,
                label,
                label,
                organization=label in {"completion_configurator", "completion_publisher"},
                credentials=credentials,
            )
    _actor(db, f, "completion_acceptor", "completion_verifier", credentials=credentials)
    for label in ROLE_ACTIONS:
        if label not in {"organization_admin", "operational_administrator"}:
            _actor(
                db,
                f,
                label,
                label,
                organization=label in {"asset_configurator", "asset_publisher"},
                credentials=credentials,
            )
    # Validation and activation are different independent owner decisions.
    _actor(db, f, "asset_validator", "asset_preparer", credentials=credentials)
    db.commit()
    f.completion_document = f.quality_document_pin
    f.completion_field_pin = pin(completion_source(f, "FIELD_PRODUCTION", f.field_production["id"]))
    f.completion_quality_pin = pin(completion_source(f, "QUALITY_ACCEPTANCE", f.quality_acceptance["id"]))
    f.completion_engineering_pin = pin(completion_source(f, "IFC_RELEASE", f.ifc["id"]))
    f.completion_as_built_pin = pin(completion_source(f, "ENGINEERING_REVISION", f.completion_as_built_revision["id"]))
    admin = "/api/v1/systems-completion/admin/profiles"
    draft = completion_command(
        f,
        admin,
        {
            "code": "O3C-" + f.token,
            "name": "O4A native completion policy",
            "content_json": deepcopy(COMPLETION_PROFILE),
        },
        actor="completion_configurator",
    )
    f.completion_profile = completion_command(
        f, f"{admin}/{draft['id']}/publish", actor="completion_publisher", version=draft["version"], status=200
    )
    # A valid native material in the same project but absent from the exact
    # O3C TAG mapping distinguishes semantic lineage rejection from missing-ID
    # or tenant isolation. Author it before freezing the native checkpoint.
    wrong_material = procurement_command(
        f,
        "/material-items",
        {
            "material_code": "O4A-UNMAPPED-" + f.token,
            "description": "Controlled negative: real material outside this subsystem TAG lineage",
            "uom": "EA",
            "category": "GENERAL",
        },
        actor="material",
    )
    f.asset_wrong_material_id = wrong_material["id"]
    old_document, old_attachment = cde_document(f, "O4A-STALE-DOC-" + f.token, "OLD")
    f.asset_stale_document_pin = {"document_id": old_document["id"], "attachment_id": old_attachment["id"]}
    # Upload is itself a collaborative document revision; read its current
    # optimistic version instead of submitting the pre-upload version.
    current_documents = expect(
        request(f, "GET", f"/api/v1/projects/{f.legacy_project_id}/documents", actor="admin"), 200
    )
    old_document = next(row for row in current_documents if row["id"] == old_document["id"])
    expect(
        request(
            f,
            "PATCH",
            f"/api/v1/projects/{f.legacy_project_id}/documents/{old_document['id']}",
            actor="admin",
            payload={"expected_version": old_document["version"], "status": "superseded"},
        ),
        200,
    )
    create_completion(f)
    material_id = f.chain["material_requirement"]["material_item_id"]
    f.asset_material_id = material_id
    completion_command(
        f,
        "/mappings",
        target(f)
        | {
            "mapping_code": "ASSET-MATERIAL-TAG",
            "mapping_type": "TAG",
            "target_reference": pin(completion_source(f, "MATERIAL_ITEM", material_id)),
            "effective_at": now(),
            "document_references": [f.completion_document],
        },
        actor="completion_definer",
    )
    # Explicit native mapping, not matching a document name or inventing a Tag master.
    for revision in (f.engineering_revision, f.completion_as_built_revision):
        mappings = expect(request(f, "GET", f"/revisions/{revision['id']}/mappings"), 200)
        response = request(
            f,
            "POST",
            f"/revisions/{revision['id']}/mappings",
            actor="preparer",
            version=mappings["version"],
            payload=REASON | {"target_kind": "SCOPE", "target_id": f.scope_items[0]["id"]},
        )
        expect(response, 201)
    # Mapping changes invalidate the old MC basis. A real successor is required.
    prior_mc = f.mc
    f.mc = completion_command(
        f,
        "/mechanical-completion",
        target(f, f.completion_package["id"])
        | {
            "certificate_code": "MC-O4A-MAPPING-REVISION",
            "effective_at": now(),
            "supersedes_id": prior_mc["id"],
            "document_references": [f.completion_document],
        },
        actor="completion_approver",
        version=prior_mc["version"],
    )
    create_precommissioning(f)
    create_commissioning(f)
    create_turnover(f)
    previous_acceptance = f.turnover_acceptance
    f.asset_superseded_turnover_pin = pin(completion_source(f, "TURNOVER_ACCEPTANCE", previous_acceptance["id"]))
    f.turnover_acceptance = completion_command(
        f,
        "/turnover-acceptances",
        {
            "package_id": f.turnover_package["id"],
            "dossier_id": f.turnover_dossier["id"],
            "acceptance_code": "TURNOVER-O4A-SUCCESSOR",
            "effective_at": now(),
            "from_party": "Synthetic constructor",
            "to_party": "Synthetic asset owner",
            "conditions": "Governed successor for source supersession validation; no automatic activation",
            "open_punch_ids": [],
            "document_references": [f.completion_document],
            "supersedes_id": previous_acceptance["id"],
        },
        actor="turnover_acceptor",
        version=previous_acceptance["version"],
    )
    f.asset_native_before = native_signatures(f)
    f.native_manifest = str(_save_native_fixture(f))
    if publish:
        publish_profile(f)
    return f


def publish_profile(f):
    role = f.db.scalar(
        select(SecurityRole).where(
            SecurityRole.tenant_id == f.tenant_id, SecurityRole.code == "asset_maintenance_preparer"
        )
    )
    content = deepcopy(DEFAULT_PROFILE) | {"skill_role_references": [role.id]}
    endpoint = "/api/v1/asset-information/admin/profiles"
    existing = expect(call(f, "GET", endpoint, actor="asset_configurator"), 200)["items"]
    current = next((row for row in existing if row["code"] == ("O4A-" + f.token).upper()), None)
    draft = current or command(
        f,
        endpoint,
        {"code": "O4A-" + f.token, "name": "Governed asset and operations policy", "content_json": content},
        actor="asset_configurator",
    )
    f.asset_profile = (
        draft
        if draft["status"] == "published"
        else command(
            f, f"{endpoint}/{draft['id']}/publish", actor="asset_publisher", version=draft["version"], status=200
        )
    )
    f.asset_skill_role_id = role.id
    return f.asset_profile


def prepare_asset(f, suffix="01"):
    classes = "/api/v1/asset-information/admin/asset-classes"
    cls = command(
        f,
        classes,
        {"class_code": "PUMP-" + suffix, "title": "Governed synthetic pump", "asset_type": "ROTATING"},
        actor="asset_configurator",
    )
    attribute = command(
        f,
        f"{classes}/{cls['id']}/attributes",
        {"attribute_code": "SERVICE", "title": "Service", "data_type": "TEXT", "required": True},
        actor="asset_configurator",
        version=cls["version"],
    )
    cls = command(
        f, f"{classes}/{cls['id']}/publish", actor="asset_publisher", version=attribute["class_version"], status=200
    )
    f.asset_class = cls
    location = command(
        f,
        "/functional-locations",
        {
            "location_code": "AREA-" + suffix,
            "title": "Native subsystem equipment position",
            "location_type": "EQUIPMENT_POSITION",
            "effective_at": now(),
            "system_id": f.completion_system["id"],
            "subsystem_id": f.completion_subsystem["id"],
            "scope_id": f.scope_items[0]["id"],
            "document_references": [f.completion_document],
        },
    )
    # The identity points at its draft version only after independent approval.
    versions = expect(call(f, "GET", "/functional-location-versions"), 200)["items"]
    version = next(row for row in versions if row["functional_location_id"] == location["id"])
    command(
        f,
        f"/functional-location-versions/{version['id']}/approve",
        actor="asset_approver",
        version=version["version"],
        status=200,
    )
    f.asset_location = detail(f, "functional-locations", location["id"])
    f.asset_engineering_pin = pin(source(f, "IFC_RELEASE", f.ifc["id"]))
    f.asset_material_pin = pin(source(f, "MATERIAL_ITEM", f.asset_material_id))
    f.asset_turnover_pin = pin(source(f, "TURNOVER_ACCEPTANCE", f.turnover_acceptance["id"]))
    candidate = command(
        f,
        "/candidates",
        {
            "candidate_code": "CANDIDATE-" + suffix,
            "asset_code": "ASSET-" + suffix,
            "title": "Governed pump with native technical evidence",
            "asset_class_id": cls["id"],
            "functional_location_id": location["id"],
            "manufacturer": "Synthetic manufacturer",
            "model": "PUMP-A",
            "serial_number": "SERIAL-" + suffix,
            "scope_id": f.scope_items[0]["id"],
            "system_id": f.completion_system["id"],
            "subsystem_id": f.completion_subsystem["id"],
            "turnover_acceptance_reference": f.asset_turnover_pin,
            "source_references": [f.asset_engineering_pin, f.asset_material_pin],
            "document_references": [f.completion_document],
        },
    )
    f.asset_candidate = candidate
    for relation, ref in (("ENGINEERING", f.asset_engineering_pin), ("PROCUREMENT", f.asset_material_pin)):
        command(
            f,
            "/source-mappings",
            {
                "candidate_id": candidate["id"],
                "mapping_code": relation + "-" + suffix,
                "relationship": relation,
                "source_reference": ref,
            },
        )
    data = command(
        f,
        "/technical-data",
        {
            "candidate_id": candidate["id"],
            "data_code": "TECH-" + suffix,
            "source_reference": f.asset_engineering_pin,
            "attributes": [{"attribute_code": "SERVICE", "value": "Cooling"}],
        },
    )
    f.asset_technical = command(
        f, f"/technical-data/{data['id']}/adopt", actor="asset_approver", version=data["version"], status=200
    )
    crit = command(
        f,
        "/criticality-assessments",
        {
            "candidate_id": candidate["id"],
            "assessment_code": "CRIT-" + suffix,
            "scores": [{"criterion_code": code, "score": "2"} for code in ("SAFETY", "ENVIRONMENT", "SERVICE")],
            "document_references": [f.completion_document],
        },
    )
    f.asset_criticality = command(
        f,
        f"/criticality-assessments/{crit['id']}/approve",
        actor="asset_criticality_approver",
        version=crit["version"],
        status=200,
    )
    for category in ("O_M_MANUAL", "AS_BUILT"):
        base = {
            "candidate_id": candidate["id"],
            "code": category + "-" + suffix,
            "description": "Controlled native " + category,
            "effective_from": now(),
        }
        requirement = command(f, "/document-requirements", base | {"category": category})
        mapping = base | {
            "code": "DOC-" + category + "-" + suffix,
            "requirement_id": requirement["id"],
            "document_reference": f.completion_as_built_document if category == "AS_BUILT" else f.completion_document,
        }
        if category == "AS_BUILT":
            mapping["engineering_reference"] = pin(
                source(f, "ENGINEERING_REVISION", f.completion_as_built_revision["id"])
            )
        command(f, "/documents", mapping)
    candidate = command(
        f, f"/candidates/{candidate['id']}/actions", {"action": "submit"}, version=candidate["version"], status=200
    )
    f.asset_candidate = command(
        f,
        f"/candidates/{candidate['id']}/actions",
        {"action": "validate"},
        actor="asset_validator",
        version=candidate["version"],
        status=200,
    )
    return f.asset_candidate


def activate_asset(f):
    if getattr(f, "active_asset", None):
        return f.active_asset
    candidate = detail(f, "candidates", f.asset_candidate["id"])
    f.asset_assessment = command(f, f"/readiness/ASSET/{candidate['id']}", version=candidate["version"])
    assert f.asset_assessment["state"] == "READY", f.asset_assessment
    f.active_asset = command(
        f,
        f"/candidates/{candidate['id']}/activate",
        {"assessment_id": f.asset_assessment["id"], "effective_at": now()},
        actor="asset_approver",
        version=candidate["version"],
    )
    return f.active_asset


def prepare_operations(f):
    if getattr(f, "operations_acceptance", None):
        return f.operations_acceptance
    asset = activate_asset(f)
    docs = [f.completion_document]

    def base(code):
        return {
            "asset_id": asset["id"],
            "code": code,
            "description": "Governed O4A synthetic " + code,
            "effective_from": now(),
        }

    f.asset_warranty = command(
        f,
        "/warranties",
        base("WARRANTY")
        | {
            "vendor_id": f.chain["po"]["vendor_id"],
            "start_basis": "TURNOVER",
            "start_reference": f.asset_turnover_pin,
            "duration_days": 365,
            "terms": "Synthetic scoped vendor warranty with exact native turnover date",
            "document_references": docs,
        },
    )
    spare = command(
        f,
        "/spare-requirements",
        base("SPARE")
        | {
            "part_number": "SPARE-01",
            "spare_type": "OPERATING",
            "critical": True,
            "recommended_quantity": "1",
            "uom": "EA",
            "technical_references": docs,
        },
    )
    f.asset_spare = command(
        f,
        "/spares",
        base("SPARE-MAPPING") | {"requirement_id": spare["id"], "material_item_id": f.asset_material_id, "uom": "EA"},
    )
    f.asset_bom = command(
        f,
        "/boms",
        base("BOM")
        | {
            "components": [
                {"material_item_id": f.asset_material_id, "part_number": "SPARE-01", "quantity": "1", "uom": "EA"}
            ]
        },
    )
    strategy = command(
        f,
        "/maintenance-strategies",
        base("STRATEGY") | {"strategy_code": "PREVENTIVE"},
        actor="asset_maintenance_preparer",
    )
    strategy = command(
        f,
        f"/maintenance-strategies/{strategy['id']}/actions",
        {"action": "approve"},
        actor="asset_maintenance_approver",
        version=strategy["version"],
        status=200,
    )
    task = command(
        f,
        "/maintenance-task-templates",
        base("TASK")
        | {
            "strategy_id": strategy["id"],
            "frequency_basis": "CALENDAR",
            "frequency_interval": "1",
            "time_uom": "month",
            "skill_role_reference": f.asset_skill_role_id,
            "duration": "2",
            "duration_uom": "h",
            "safety_procedure_references": docs,
        },
        actor="asset_maintenance_preparer",
    )
    task = command(
        f,
        f"/maintenance-task-templates/{task['id']}/actions",
        {"action": "approve"},
        actor="asset_maintenance_approver",
        version=task["version"],
        status=200,
    )
    plan = command(
        f,
        "/maintenance-plan-templates",
        base("PLAN") | {"task_references": [{key: task[key] for key in ("id", "version", "source_hash")}]},
        actor="asset_maintenance_preparer",
    )
    plan = command(
        f,
        f"/maintenance-plan-templates/{plan['id']}/actions",
        {"action": "approve"},
        actor="asset_maintenance_approver",
        version=plan["version"],
        status=200,
    )
    f.asset_maintenance = command(
        f,
        f"/maintenance-plan-templates/{plan['id']}/actions",
        {"action": "ready_for_cmms"},
        actor="asset_maintenance_approver",
        version=plan["version"],
        status=200,
    )
    req = command(
        f,
        "/training-requirements",
        base("TRAINING-REQ") | {"target_role_reference": f.asset_skill_role_id, "required_date": TODAY.isoformat()},
        actor="operations_preparer",
    )
    f.asset_training = command(
        f,
        "/training",
        base("TRAINING")
        | {
            "requirement_id": req["id"],
            "target_role_reference": f.asset_skill_role_id,
            "completed_date": TODAY.isoformat(),
            "evidence_status": "VERIFIED",
            "document_references": docs,
        },
        actor="operations_preparer",
    )
    f.asset_procedure = command(
        f,
        "/procedures",
        base("PROCEDURE")
        | {
            "target_role_reference": f.asset_skill_role_id,
            "required_date": TODAY.isoformat(),
            "document_references": docs,
        },
        actor="operations_preparer",
    )
    f.operations_assessment = command(
        f, f"/readiness/OPERATIONS/{asset['id']}", actor="operations_preparer", version=asset["version"]
    )
    assert f.operations_assessment["state"] == "READY", f.operations_assessment
    prep = command(
        f,
        "/operations-acceptance-preparations",
        {
            "asset_id": asset["id"],
            "assessment_id": f.operations_assessment["id"],
            "from_party": "Synthetic construction owner",
            "to_party": "Synthetic operations owner",
            "accepted_at": now(),
            "document_references": docs,
        },
        actor="operations_preparer",
    )
    f.operations_preparation = prep
    f.operations_acceptance = command(
        f,
        "/operations-acceptances",
        {"preparation_id": prep["id"]},
        actor="operations_acceptor",
        version=prep["version"],
    )
    return f.operations_acceptance


def prepare_cmms(f):
    if getattr(f, "cmms_adoption", None):
        return f.cmms_adoption
    prepare_operations(f)
    admin = "/api/v1/asset-information/admin/cmms-profiles"
    profile = command(
        f,
        admin,
        {
            "code": "CMMS-" + f.token + "-" + str(f.active_asset["id"]),
            "title": "Governed generic CMMS target",
            "target_system": "SYNTHETIC_EXTERNAL_CMMS",
            "rules": {
                "allowed_uoms": ["EA", "month", "h"],
                "required_document_types": ["AS_BUILT", "O_M_MANUAL"],
                "require_operations_acceptance": True,
            },
        },
        actor="asset_configurator",
    )
    command(
        f,
        f"{admin}/{profile['id']}/field-mappings",
        {
            "entity": "ASSET",
            "source_path": "asset_code",
            "target_field": "ASSET_CODE",
            "required": True,
            "format": "STRING",
            "max_length": 120,
        },
        actor="asset_configurator",
        version=profile["version"],
    )
    profile = next(
        row for row in expect(call(f, "GET", admin, actor="asset_configurator"), 200) if row["id"] == profile["id"]
    )
    profile = command(
        f, f"{admin}/{profile['id']}/publish", actor="asset_publisher", version=profile["version"], status=200
    )
    f.cmms_profile = profile
    package = command(
        f,
        "/cmms-packages",
        {
            "code": "HANDOVER-" + str(f.active_asset["id"]),
            "title": "Controlled synthetic handover",
            "profile_id": profile["id"],
            "asset_ids": [f.active_asset["id"]],
        },
        actor="cmms_preparer",
    )
    package = command(
        f, f"/cmms-packages/{package['id']}/validate", actor="cmms_preparer", version=package["version"], status=200
    )
    validation = command(
        f, f"/cmms-packages/{package['id']}/evaluate", actor="cmms_preparer", version=package["version"], status=200
    )
    assert validation["state"] == "READY", validation
    f.cmms_validation = validation
    package = command(
        f,
        f"/cmms-packages/{package['id']}/ready",
        {"validation_id": validation["id"]},
        actor="cmms_preparer",
        version=package["version"],
        status=200,
    )
    assessment = command(f, f"/readiness/CMMS/{package['id']}", actor="cmms_preparer", version=package["version"])
    package = command(
        f,
        f"/cmms-packages/{package['id']}/approve",
        {"assessment_id": assessment["id"]},
        actor="cmms_approver",
        version=package["version"],
        status=200,
    )
    f.cmms_export = command(
        f, f"/cmms-packages/{package['id']}/export", actor="cmms_preparer", version=package["version"], status=200
    )
    package = detail(f, "cmms-packages", package["id"])
    assert package["status"] == "EXPORTED"
    f.cmms_adoption = command(
        f,
        f"/cmms-packages/{package['id']}/adoption-decisions",
        {
            "status": "ADOPTED",
            "external_system_reference": "urn:synthetic:external-acceptance:01",
            "decided_at": now(),
            "document_references": [f.completion_document],
        },
        actor="cmms_adopter",
        version=package["version"],
        status=200,
    )
    f.cmms_package = detail(f, "cmms-packages", package["id"])
    return f.cmms_adoption
