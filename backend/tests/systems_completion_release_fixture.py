"""O3C fixtures create native upstream facts and use real APIs for every lifecycle.

Only the dedicated loopback5569/o3c database is authorized. Setup deliberately
does not pre-create any completion fact, so the same source fixture can support
an independent, real-browser authoring path.
"""

import os
from copy import deepcopy
from datetime import UTC, datetime

from tests.engineering_release_fixture import (
    TODAY,
    add_actor,
    approve,
    cde_document,
    deliverable_body,
    request,
    revision_body,
)
from tests.field_operations_release_fixture import approve_report
from tests.quality_release_fixture import create_acceptance
from tests.quality_release_fixture import setup as quality_setup
from tests.test_field_operations_consumers_release import lookup as field_lookup
from tests.test_field_operations_consumers_release import payload as field_payload
from tests.test_procurement_consumer_release import TABLES, signatures
from tests.test_procurement_o2b_release import expect

from app.core.security import hash_password
from app.domain.models import AuthCredential, ProjectMembership
from app.modules.contracts_foundation.permissions import ensure_contracts_permissions
from app.modules.systems_completion.permissions import ROLE_ACTIONS, ensure_completion_permissions
from app.modules.systems_completion.policy import DEFAULT_PROFILE

REASON = {"reason": "Controlled O3C validation using actual governed operational lifecycles"}
QA_NATIVE_TABLES = (
    *TABLES,
    "awp_work_packages",
    "awp_execution_constraints",
    "awp_readiness_assessments",
    "field_consumer_decisions",
    "engineering_deliverables",
    "engineering_revisions",
    "engineering_releases",
    "field_production_records",
    "field_daily_reports",
    "field_events",
    "field_site_instructions",
    "quality_itps",
    "quality_inspection_records",
    "quality_test_records",
    "quality_ncrs",
    "quality_acceptances",
    "procurement_material_receipt_lines",
    "procurement_material_acceptances",
    "procurement_material_allocations",
    "operational_contracts",
    "commercial_commitments",
    "schedule_versions",
    "documents",
    "document_attachments",
)


def now():
    return datetime.now(UTC).isoformat()


def root(f, workspace=None):
    return f"/api/v1/systems-completion/projects/{workspace or f.project_workspace_id}"


def call(f, method, path, *, actor="completion_preparer", payload=None, version=0, key=None, params=None):
    return request(
        f,
        method,
        path if path.startswith("/api") else root(f) + path,
        actor=actor,
        payload=payload,
        version=version if method != "GET" else None,
        key=key,
        params=params,
    )


def command(f, path, payload=None, *, actor="completion_preparer", version=0, key=None, status=201):
    response = call(f, "POST", path, actor=actor, payload=REASON | (payload or {}), version=version, key=key)
    assert response.status_code == status, f"{path}: {response.status_code}: {response.text}"
    return response.json()


def action(f, resource, row, value, *, actor, status=200, **extras):
    return command(
        f,
        f"/{resource}/{row['id']}/actions",
        {"action": value, **extras},
        actor=actor,
        version=row["version"],
        status=status,
    )


def definition(f, resource, body, *, author="completion_definer", approver="completion_approver"):
    row = command(f, "/" + resource, body, actor=author)
    row = action(f, resource, row, "submit", actor=author)
    return action(f, resource, row, "approve", actor=approver)


def pin(source):
    return {key: source[key] for key in ("source_type", "source_id", "source_version", "source_hash")}


def source(f, kind, identity, *, actor="completion_preparer", as_of=None):
    params = {"source_type": kind, "source_id": identity}
    if as_of is not None:
        params["as_of"] = as_of
    return expect(call(f, "GET", "/source", actor=actor, params=params), 200)


def target(f, package_id=None):
    return {
        "system_id": f.completion_system["id"],
        "subsystem_id": f.completion_subsystem["id"],
        **({"package_id": package_id} if package_id else {}),
    }


def readiness(f, stage="COMPLETION", package_id=None):
    package_id = package_id or f.completion_package["id"]
    return expect(call(f, "GET", "/readiness", params={"stage": stage, **target(f, package_id)}), 200)


def native_signatures(f):
    return signatures(f, QA_NATIVE_TABLES)


def _assert_database(db):
    assert os.getenv("PYPMIS_O3C_FIXTURE") == "disposable-only"
    assert (db.bind.url.host, db.bind.url.port, db.bind.url.database, db.bind.url.username) == (
        "127.0.0.1",
        5569,
        "o3c",
        "o3c",
    )
    assert db.bind.dialect.name == "postgresql"


def create_as_built_revision(f):
    document, attachment = cde_document(f, "AS-BUILT-" + f.token, "AB")
    deliverable = expect(
        request(f, "POST", "/deliverables", payload=deliverable_body(title="Native as-built deliverable")), 201
    )
    revision = expect(
        request(
            f,
            "POST",
            f"/deliverables/{deliverable['id']}/revisions",
            payload=revision_body(purpose_of_issue="AS_BUILT", revision_code="AB"),
        ),
        201,
    )
    revision = expect(
        request(
            f,
            "POST",
            f"/revisions/{revision['id']}/document",
            version=revision["version"],
            payload=REASON | {"document_id": document["id"], "attachment_id": attachment["id"]},
        ),
        200,
    )
    f.completion_as_built_revision = approve(f, revision)
    f.completion_as_built_document = {
        "document_id": document["id"],
        "attachment_id": attachment["id"],
        "source_hash": attachment["sha256"],
    }


def setup(db, client, *, credentials=False, publish=True):
    _assert_database(db)
    f = quality_setup(db, client, credentials=credentials, publish=True)
    assert f.project_workspace_id != 14 and f.legacy_project_id != 14
    if not credentials:
        approve_report(f)
    create_acceptance(f)
    create_as_built_revision(f)
    field = field_lookup(f, "progress", "PRODUCTION", f.field_production["id"])
    f.completion_native_field_adoption = expect(
        request(
            f,
            "POST",
            f"/api/v1/progress/projects/{f.project_workspace_id}/field-adoptions",
            actor="cost_controller",
            version=0,
            payload=field_payload(
                field,
                quantity="1",
                decision="PARTIAL_ADOPT",
                period_id=f.current_period["id"],
                measurement_code="O3C-NATIVE-FIELD-PROGRESS",
            ),
        ),
        201,
    )
    f.completion_native_measurement_id = f.completion_native_field_adoption["linked_entity_id"]
    for label in ("direct", "other_project"):
        workspace = f.workspaces[label]
        workspace.defaults_json = {
            **workspace.defaults_json,
            "enabled_modules": [
                *workspace.defaults_json.get("enabled_modules", []),
                "systems-completion",
                "commissioning",
                "contracts",
            ],
        }
    ensure_completion_permissions(db, f.tenant_id, f.users["admin"].id)
    ensure_completion_permissions(db, f.foreign_tenant.id, f.users["foreign"].id)
    ensure_contracts_permissions(db, f.tenant_id, f.users["admin"].id)
    ensure_contracts_permissions(db, f.foreign_tenant.id, f.users["foreign"].id)
    role_names = {
        code: code for code in ROLE_ACTIONS if code not in {"organization_admin", "operational_administrator"}
    }
    # Independent acceptance of a check sheet is not its verification or the MC
    # decision. A second actor has the same granular verifier role, not admin.
    role_names["completion_acceptor"] = "completion_verifier"
    for label, role in role_names.items():
        organization = label in {"completion_configurator", "completion_publisher"}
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
    db.commit()
    f.completion_document = f.quality_document_pin
    f.completion_field_pin = pin(source(f, "FIELD_PRODUCTION", f.field_production["id"]))
    f.completion_quality_pin = pin(source(f, "QUALITY_ACCEPTANCE", f.quality_acceptance["id"]))
    f.completion_engineering_pin = pin(source(f, "IFC_RELEASE", f.ifc["id"]))
    f.completion_as_built_pin = pin(source(f, "ENGINEERING_REVISION", f.completion_as_built_revision["id"]))
    if publish:
        endpoint = "/api/v1/systems-completion/admin/profiles"
        draft = command(
            f,
            endpoint,
            {
                "code": "O3C-" + f.token,
                "name": "Controlled Systems Completion policy",
                "content_json": deepcopy(DEFAULT_PROFILE),
            },
            actor="completion_configurator",
        )
        f.completion_profile = command(
            f, endpoint + f"/{draft['id']}/publish", actor="completion_publisher", version=draft["version"], status=200
        )
    f.completion_native_before = native_signatures(f)
    f.completion_initial_counts = expect(call(f, "GET", "/dashboard"), 200)["counts"]
    return f


def create_completion(f, *, exercise_negatives=False):
    docs = [f.completion_document]
    base = {"title": "Governed synthetic system", "effective_date": TODAY.isoformat(), "document_references": docs}
    f.systemization = definition(
        f,
        "systemization-plans",
        base
        | {
            "code": "SYSTEMIZATION",
            "mapping_strategy": "Canonical Scope and IWP references partition verified physical installation",
        },
    )
    f.completion_system = definition(
        f,
        "systems",
        base
        | {
            "systemization_plan_id": f.systemization["id"],
            "system_code": "SYSTEM-01",
            "system_type": "PROCESS",
            "responsible_user_id": f.users["completion_definer"].id,
            "discipline": "CIVIL",
            "planned_completion_date": TODAY.isoformat(),
        },
    )
    f.completion_subsystem = definition(
        f,
        "subsystems",
        base
        | {
            "system_id": f.completion_system["id"],
            "subsystem_code": "SUBSYSTEM-01",
            "responsible_user_id": f.users["completion_definer"].id,
            "discipline": "CIVIL",
        },
    )
    f.completion_boundary = command(
        f,
        "/boundaries",
        target(f)
        | {
            "boundary_code": "PHYSICAL-01",
            "boundary_type": "PHYSICAL",
            "description": "Explicit physical construction boundary for the synthetic subsystem",
            "effective_at": now(),
            "document_references": docs,
        },
        actor="completion_definer",
    )
    f.completion_scope_mapping = command(
        f,
        "/mappings",
        target(f)
        | {
            "mapping_code": "SCOPE-01",
            "mapping_type": "SCOPE",
            "target_reference": {"target_kind": "SCOPE", "target_id": f.scope_items[0]["id"]},
            "quantity": "1",
            "uom": f.scope_items[0]["unit"],
            "effective_at": now(),
            "document_references": docs,
        },
        actor="completion_definer",
    )
    f.completion_iwp_mapping = command(
        f,
        "/mappings",
        target(f)
        | {
            "mapping_code": "IWP-01",
            "mapping_type": "AWP",
            "target_reference": {"target_kind": "IWP", "target_id": f.field_released_iwp["id"]},
            "effective_at": now(),
            "document_references": docs,
        },
        actor="completion_definer",
    )
    package = command(
        f,
        "/packages",
        base
        | target(f)
        | {
            "package_code": "COMPLETION-01",
            "completion_type": "MECHANICAL",
            "responsible_user_id": f.users["completion_preparer"].id,
            "discipline": "CIVIL",
            "planned_date": TODAY.isoformat(),
        },
    )
    f.completion_item = command(
        f,
        "/items",
        target(f, package["id"])
        | {
            "item_code": "PHYSICAL-ITEM",
            "title": "Canonical constructed scope item",
            "item_type": "STRUCTURE",
            "source_references": [f.completion_field_pin],
            "document_references": docs,
        },
    )
    f.completion_requirements = []
    for index, (kind, evidence, source_pin) in enumerate(
        (
            ("CONSTRUCTION", "SOURCE", f.completion_field_pin),
            ("QUALITY_ACCEPTANCE", "SOURCE", f.completion_quality_pin),
            ("CHECK_SHEET", "CHECK_SHEET", None),
            ("DOCUMENT", "DOCUMENT", None),
        ),
        1,
    ):
        body = target(f, package["id"]) | {
            "item_id": f.completion_item["id"],
            "requirement_code": "REQUIREMENT-" + str(index),
            "title": "Mandatory " + kind,
            "requirement_type": kind,
            "acceptance_criterion": "Current governed evidence and independent conformity decision required",
            "evidence_kind": evidence,
            "responsible_role": "completion_preparer",
            "sequence": index * 10,
            "mandatory": True,
        }
        if source_pin:
            body |= {"source_reference": source_pin, "quantity": "1", "uom": f.scope_items[0]["unit"]}
        if evidence == "DOCUMENT":
            body["document_reference"] = f.completion_document
        f.completion_requirements.append(command(f, "/requirements", body))
    package = action(f, "packages", package, "submit", actor="completion_preparer")
    f.completion_package = action(f, "packages", package, "approve", actor="completion_approver")
    f.completion_before_check = readiness(f)
    if exercise_negatives:
        command(
            f,
            "/mechanical-completion",
            target(f, package["id"])
            | {"certificate_code": "MC-NOT-READY", "effective_at": now(), "document_references": docs},
            actor="completion_approver",
            status=409,
        )
    template = definition(
        f,
        "check-sheets",
        base
        | {
            "code": "MC-CHECKS",
            "sheet_type": "MECHANICAL",
            "items": [
                {
                    "code": "VISUAL",
                    "label": "Verified installation matches governed boundary",
                    "response_type": "PASS_FAIL",
                    "required": True,
                    "evidence_required": True,
                }
            ],
        },
        author="completion_preparer",
    )
    f.completion_template = template
    execution = command(
        f,
        "/check-sheet-executions",
        target(f, package["id"])
        | {
            "template_id": template["id"],
            "template_version": template["version"],
            "template_hash": template["source_hash"],
            "execution_code": "MC-CHECK-EXECUTION",
            "executed_at": now(),
            "requirement_ids": [f.completion_requirements[2]["id"]],
            "responses": [{"code": "VISUAL", "value": "PASS", "evidence_references": docs}],
            "source_references": [f.completion_field_pin, f.completion_quality_pin],
            "document_references": docs,
        },
    )
    for value in ("ready", "start", "submit"):
        execution = action(f, "check-sheet-executions", execution, value, actor="completion_preparer")
    execution = action(f, "check-sheet-executions", execution, "verify", actor="completion_verifier")
    f.completion_execution = action(f, "check-sheet-executions", execution, "accept", actor="completion_acceptor")
    punch = command(
        f,
        "/punch",
        target(f, package["id"])
        | {
            "punch_code": "COMPLETION-PUNCH",
            "title": "Independent boundary label verification",
            "description": "Temporary label defect to verify controlled completion punch lifecycle",
            "category": "BLOCKING",
            "responsible_user_id": f.users["completion_preparer"].id,
            "due_date": TODAY.isoformat(),
            "document_references": docs,
        },
    )
    f.completion_with_punch = readiness(f)
    if exercise_negatives:
        command(
            f,
            "/mechanical-completion",
            target(f, package["id"])
            | {"certificate_code": "MC-OPEN-PUNCH", "effective_at": now(), "document_references": docs},
            actor="completion_approver",
            status=409,
        )
    punch = action(f, "punch", punch, "start", actor="completion_preparer")
    punch = action(f, "punch", punch, "complete", actor="completion_preparer", document_references=docs)
    f.completion_punch = action(
        f, "punch", punch, "close", actor="completion_verifier", verification_reference=f.completion_quality_pin
    )
    f.completion_ready = readiness(f)
    assert f.completion_ready["state"] == "READY", f.completion_ready
    f.completion_counts_before_mc = expect(call(f, "GET", "/dashboard"), 200)["counts"]
    f.mc = command(
        f,
        "/mechanical-completion",
        target(f, package["id"])
        | {"certificate_code": "MC-ISSUED", "effective_at": now(), "document_references": docs},
        actor="completion_approver",
    )
    return f.mc


def prerequisites(f):
    pin_value = f.completion_document
    return {
        "temporary_systems_identified": True,
        "temporary_system_references": [pin_value],
        "isolation_reference": pin_value,
        "operating_procedure_references": [pin_value],
        "vendor_reference": pin_value,
        "safety_reference": pin_value,
        "permit_reference": pin_value,
        "training_references": [pin_value],
        "vendor_document_references": [pin_value],
        "configuration_reference": pin_value,
        "configuration_frozen": True,
        "dossier_minimum_reference": pin_value,
    }


def procedure_body(f, package_id, code):
    return {
        "code": code,
        "title": "Governed controlled commissioning procedure",
        "package_id": package_id,
        "purpose": "Validate the synthetic subsystem in its approved technical configuration",
        "method": "Structured observations against approved acceptance limits",
        "steps": [
            {
                "code": "STEP-1",
                "instruction": "Perform and record the controlled synthetic verification",
                "mandatory": True,
            }
        ],
        "criteria": [
            {
                "code": "VALUE-1",
                "label": "Observed calibrated response",
                "kind": "NUMERIC",
                "uom": "bar",
                "lower_limit": "1",
                "upper_limit": "10",
                "mandatory": True,
            }
        ],
        "engineering_references": [f.completion_engineering_pin],
        "vendor_document_references": [f.completion_document],
        "safety_references": [f.completion_document],
        "instrument_references": [],
        "document_references": [f.completion_document],
        "mandatory": True,
    }


def run_execution(
    f, resource, procedure, code, *, actor, test=None, passed=True, supersedes_id=None, exercise_negatives=False
):
    body = {
        "code": code,
        "procedure_id": procedure["id"],
        "planned_for": now(),
        "participants": [f.users[actor].id],
        "conditions": "Approved safe synthetic test conditions; no real industrial equipment operated",
        "source_references": [f.completion_engineering_pin],
        "document_references": [f.completion_document],
    }
    if test:
        body["test_id"] = test["id"]
    if supersedes_id:
        body["supersedes_id"] = supersedes_id
    row = command(f, "/" + resource, body, actor=actor)
    row = action(f, resource, row, "ready", actor=actor)
    row = action(f, resource, row, "start", actor=actor)
    row = action(
        f,
        resource,
        row,
        "submit",
        actor=actor,
        executed_at=now(),
        completed_step_codes=["STEP-1"],
        measurements=[{"code": "VALUE-1", "value": "5" if passed else "20", "uom": "bar"}],
        document_references=[f.completion_document],
    )
    if exercise_negatives:
        action(f, resource, row, "pass", actor=actor, status=403)
        if not passed:
            action(f, resource, row, "pass", actor="commissioning_verifier", status=409)
    return action(f, resource, row, "pass" if passed else "fail", actor="commissioning_verifier")


def create_precommissioning(f, *, exercise_negatives=False):
    docs = [f.completion_document]
    package_body = target(f) | {
        "code": "PRE-COMMISSIONING",
        "title": "Governed pre-commissioning package",
        "responsible_user_id": f.users["precommissioning_executor"].id,
        "mechanical_completion_id": f.mc["id"],
        "activity_types": ["CLEANING"],
        "prerequisites": prerequisites(f),
        "planned_start": TODAY.isoformat(),
        "planned_finish": TODAY.isoformat(),
        "document_references": docs,
    }
    if exercise_negatives:
        command(
            f,
            "/precommissioning-packages",
            package_body | {"code": "PRE-WITHOUT-MC", "mechanical_completion_id": 999999999},
            actor="precommissioning_executor",
            status=404,
        )
    package = definition(
        f,
        "precommissioning-packages",
        package_body,
        author="precommissioning_executor",
        approver="commissioning_verifier",
    )
    f.precommissioning_package = package
    if exercise_negatives:
        command(
            f,
            "/rfc",
            target(f, package["id"]) | {"code": "RFC-NOT-READY", "effective_at": now(), "document_references": docs},
            actor="startup_approver",
            status=409,
        )
    procedure = definition(
        f,
        "precommissioning-procedures",
        procedure_body(f, package["id"], "PRE-CLEANING") | {"activity_type": "CLEANING"},
        author="precommissioning_executor",
        approver="commissioning_verifier",
    )
    f.precommissioning_procedure = procedure
    failed = None
    if exercise_negatives:
        failed = run_execution(
            f,
            "precommissioning-executions",
            procedure,
            "PRE-FAILED",
            actor="precommissioning_executor",
            passed=False,
            exercise_negatives=True,
        )
        f.failed_precommissioning_execution = failed
        f.rfc_failed = readiness(f, "RFC", package["id"])
        command(
            f,
            "/rfc",
            target(f, package["id"])
            | {"code": "RFC-FAILED-PRECOMMISSIONING", "effective_at": now(), "document_references": docs},
            actor="startup_approver",
            status=409,
        )
    f.precommissioning_execution = run_execution(
        f,
        "precommissioning-executions",
        procedure,
        "PRE-EXECUTION",
        actor="precommissioning_executor",
        supersedes_id=failed["id"] if failed else None,
        exercise_negatives=exercise_negatives,
    )
    f.rfc_ready = readiness(f, "RFC", package["id"])
    assert f.rfc_ready["state"] == "READY", f.rfc_ready
    f.completion_counts_before_rfc = expect(call(f, "GET", "/dashboard"), 200)["counts"]
    f.rfc = command(
        f,
        "/rfc",
        target(f, package["id"]) | {"code": "RFC-ISSUED", "effective_at": now(), "document_references": docs},
        actor="startup_approver",
    )
    return f.rfc


def create_commissioning(f, *, exercise_negatives=False):
    docs = [f.completion_document]
    package_body = target(f) | {
        "code": "COMMISSIONING",
        "title": "Governed commissioning package",
        "responsible_user_id": f.users["commissioning_executor"].id,
        "rfc_id": f.rfc["id"],
        "scope": "Explicit synthetic subsystem functional testing boundary",
        "system_targets": [target(f)],
        "prerequisites": prerequisites(f),
        "planned_start": TODAY.isoformat(),
        "planned_finish": TODAY.isoformat(),
        "document_references": docs,
    }
    if exercise_negatives:
        command(
            f,
            "/commissioning-packages",
            package_body | {"code": "COMMISSIONING-WITHOUT-RFC", "rfc_id": 999999999},
            actor="commissioning_executor",
            status=404,
        )
    package = definition(
        f,
        "commissioning-packages",
        package_body,
        author="commissioning_executor",
        approver="commissioning_verifier",
    )
    f.commissioning_package = package
    procedure = definition(
        f,
        "commissioning-procedures",
        procedure_body(f, package["id"], "COMM-PROCEDURE") | {"procedure_type": "FUNCTIONAL"},
        author="commissioning_executor",
        approver="commissioning_verifier",
    )
    f.commissioning_procedure = procedure
    test = definition(
        f,
        "tests",
        {
            "code": "FUNCTIONAL-TEST",
            "title": "Independent synthetic functional test",
            "package_id": package["id"],
            "procedure_id": procedure["id"],
            "test_kind": "FUNCTIONAL",
            "mandatory": True,
            "criteria": procedure_body(f, package["id"], "IGNORE")["criteria"],
            "document_references": docs,
        },
        author="commissioning_executor",
        approver="commissioning_verifier",
    )
    f.functional_test = test
    f.commissioning_execution = run_execution(
        f,
        "commissioning-executions",
        procedure,
        "COMM-EXECUTION",
        actor="commissioning_executor",
        exercise_negatives=exercise_negatives,
    )
    failed = run_execution(
        f,
        "test-executions",
        procedure,
        "FUNCTIONAL-FAIL",
        actor="commissioning_executor",
        test=test,
        passed=False,
        exercise_negatives=exercise_negatives,
    )
    f.failed_functional_test_execution = failed
    f.rfsu_failed = readiness(f, "RFSU", package["id"])
    if exercise_negatives:
        command(
            f,
            "/rfsu",
            target(f, package["id"]) | {"code": "RFSU-FAILED-TEST", "effective_at": now(), "document_references": docs},
            actor="startup_approver",
            status=409,
        )
    f.functional_test_execution = run_execution(
        f,
        "test-executions",
        procedure,
        "FUNCTIONAL-PASS",
        actor="commissioning_executor",
        test=test,
        supersedes_id=failed["id"],
        exercise_negatives=exercise_negatives,
    )
    deficiency = command(
        f,
        "/deficiencies",
        target(f, package["id"])
        | {
            "code": "FUNCTIONAL-DEFICIENCY",
            "title": "Observed functional response requires independent verification",
            "description": "Synthetic deficiency is not a Quality NCR or Field Event",
            "deficiency_type": "FUNCTIONAL",
            "blocking": True,
            "responsible_user_id": f.users["commissioning_executor"].id,
            "due_date": TODAY.isoformat(),
            "source_references": [],
            "document_references": docs,
        },
        actor="commissioning_executor",
    )
    f.rfsu_with_deficiency = readiness(f, "RFSU", package["id"])
    if exercise_negatives:
        command(
            f,
            "/rfsu",
            target(f, package["id"])
            | {"code": "RFSU-OPEN-DEFICIENCY", "effective_at": now(), "document_references": docs},
            actor="startup_approver",
            status=409,
        )
    deficiency = action(f, "deficiencies", deficiency, "start", actor="commissioning_executor")
    deficiency = action(
        f, "deficiencies", deficiency, "complete", actor="commissioning_executor", document_references=docs
    )
    verification = pin(source(f, "FUNCTIONAL_TEST_EXECUTION", f.functional_test_execution["id"]))
    f.commissioning_deficiency = action(
        f,
        "deficiencies",
        deficiency,
        "verify",
        actor="commissioning_verifier",
        document_references=docs,
        verification_reference=verification,
    )
    f.rfsu_ready = readiness(f, "RFSU", package["id"])
    assert f.rfsu_ready["state"] == "READY", f.rfsu_ready
    f.completion_counts_before_rfsu = expect(call(f, "GET", "/dashboard"), 200)["counts"]
    f.rfsu = command(
        f,
        "/rfsu",
        target(f, package["id"]) | {"code": "RFSU-ISSUED", "effective_at": now(), "document_references": docs},
        actor="startup_approver",
    )
    return f.rfsu


def create_turnover(f, *, exercise_negatives=False):
    docs = [f.completion_document]
    f.turnover_package = definition(
        f,
        "turnover-packages",
        target(f)
        | {
            "package_code": "TURNOVER-PACKAGE",
            "title": "Governed system turnover",
            "effective_date": TODAY.isoformat(),
            "rfsu_id": f.rfsu["id"],
            "required_document_types": list(DEFAULT_PROFILE["required_turnover_document_types"]),
            "as_built_required": True,
            "planned_date": TODAY.isoformat(),
            "document_references": docs,
        },
        author="turnover_preparer",
        approver="turnover_acceptor",
    )
    package = f.turnover_package
    if exercise_negatives:
        f.turnover_without_dossier = readiness(f, "TURNOVER", package["id"])
        assert f.turnover_without_dossier["state"] != "READY"
    entries = [
        {
            "document_type": kind,
            "document_reference": f.completion_as_built_document if kind == "AS_BUILT" else f.completion_document,
            "source_reference": f.completion_as_built_pin if kind == "AS_BUILT" else None,
            "description": "Controlled native evidence for " + kind,
        }
        for kind in package["required_document_types"]
    ]
    if exercise_negatives:
        wrong = deepcopy(entries)
        next(row for row in wrong if row["document_type"] == "AS_BUILT")["document_reference"] = f.completion_document
        command(
            f,
            "/dossiers",
            {"package_id": package["id"], "dossier_code": "WRONG-AS-BUILT-DOCUMENT", "document_entries": wrong},
            actor="turnover_preparer",
            status=422,
        )
        partial = command(
            f,
            "/dossiers",
            {
                "package_id": package["id"],
                "dossier_code": "INCOMPLETE-TURNOVER-DOSSIER",
                "document_entries": [entry for entry in entries if entry["document_type"] == "AS_BUILT"],
            },
            actor="turnover_preparer",
        )
        partial = action(f, "dossiers", partial, "submit", actor="turnover_preparer")
        action(f, "dossiers", partial, "verify", actor="turnover_acceptor", status=409)
        command(
            f,
            "/turnover-acceptances",
            {
                "package_id": package["id"],
                "dossier_id": partial["id"],
                "acceptance_code": "TURNOVER-INCOMPLETE-DOSSIER",
                "effective_at": now(),
                "from_party": "Synthetic constructor",
                "to_party": "Synthetic owner",
                "conditions": "This acceptance must fail because required evidence is incomplete",
                "document_references": docs,
            },
            actor="turnover_acceptor",
            status=409,
        )
        f.rejected_incomplete_dossier = action(f, "dossiers", partial, "reject", actor="turnover_acceptor")
    dossier = command(
        f,
        "/dossiers",
        {
            "package_id": package["id"],
            "dossier_code": "TURNOVER-DOSSIER",
            "document_entries": entries,
            "source_references": [f.completion_quality_pin],
            "supersedes_id": f.rejected_incomplete_dossier["id"] if exercise_negatives else None,
        },
        actor="turnover_preparer",
    )
    dossier = action(f, "dossiers", dossier, "submit", actor="turnover_preparer")
    f.turnover_dossier = action(f, "dossiers", dossier, "verify", actor="turnover_acceptor")
    f.turnover_ready = readiness(f, "TURNOVER", package["id"])
    assert f.turnover_ready["state"] == "READY", f.turnover_ready
    f.completion_counts_before_acceptance = expect(call(f, "GET", "/dashboard"), 200)["counts"]
    f.turnover_acceptance = command(
        f,
        "/turnover-acceptances",
        {
            "package_id": package["id"],
            "dossier_id": f.turnover_dossier["id"],
            "acceptance_code": "TURNOVER-ACCEPTED",
            "effective_at": now(),
            "from_party": "Synthetic constructor",
            "to_party": "Synthetic asset owner",
            "conditions": "Explicit technical handover; no CMMS asset or financial consequence created",
            "open_punch_ids": [],
            "document_references": docs,
        },
        actor="turnover_acceptor",
    )
    return f.turnover_acceptance
