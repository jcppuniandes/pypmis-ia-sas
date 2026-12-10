"""Typed O3C queries and explicit commands in the existing versioned API."""

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from pydantic import AwareDatetime
from sqlalchemy.orm import Session

from app.api.deps import get_tenant_id, get_user_id
from app.database.session import get_db
from app.modules.enterprise_structure.permissions import require_enterprise_permission
from app.modules.portfolio_review.router import _etag, _idempotency_key
from app.modules.systems_completion import commissioning_schemas as cs
from app.modules.systems_completion import schemas as core
from app.modules.systems_completion import turnover_schemas as ts
from app.modules.systems_completion.facade import SystemsCompletionService
from app.modules.systems_completion.service import definition_duty

router = APIRouter()
ROOT = "/projects/{workspace_id}"


def expected(value: str = Header(..., alias="If-Match")):
    normalized = value.removeprefix("W/").strip('"')
    if not normalized.isdigit():
        raise HTTPException(400, detail={"code": "COMPLETION_INVALID_IF_MATCH"})
    return int(normalized)


def owner(action="read"):
    def dependency(
        db: Session = Depends(get_db), tenant: int = Depends(get_tenant_id), actor: int = Depends(get_user_id)
    ):
        access = require_enterprise_permission(db, tenant, actor, "systems_completion." + action, bootstrap=False)
        return SystemsCompletionService(db, tenant, actor, access)

    return dependency


def out(response, value):
    if isinstance(value, dict) and "version" in value:
        _etag(response, value["version"])
    return value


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


@router.get(ROOT + "/readiness")
def readiness(
    workspace_id: int,
    stage: str = Query("COMPLETION"),
    system_id: int = Query(gt=0),
    subsystem_id: int | None = Query(None, gt=0),
    package_id: int | None = Query(None, gt=0),
    as_of: AwareDatetime | None = None,
    service=Depends(owner()),
):
    return service._redact(
        workspace_id,
        service.evaluate_readiness(
            workspace_id, stage, {"system_id": system_id, "subsystem_id": subsystem_id, "package_id": package_id}, as_of
        ),
    )


@router.get(ROOT + "/as-built/readiness")
def as_built(
    workspace_id: int,
    system_id: int = Query(gt=0),
    subsystem_id: int | None = Query(None, gt=0),
    package_id: int = Query(gt=0),
    service=Depends(owner()),
):
    return service._redact(
        workspace_id,
        service.evaluate_readiness(
            workspace_id, "AS_BUILT", {"system_id": system_id, "subsystem_id": subsystem_id, "package_id": package_id}
        ),
    )


@router.post(ROOT + "/readiness/assess", status_code=201)
def assess(
    workspace_id: int,
    payload: ts.ReadinessIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("readiness.assess")),
):
    return out(response, service.assess_readiness(workspace_id, payload, version, key))


@router.get(ROOT + "/lookahead")
def lookahead(
    workspace_id: int,
    horizon_days: int = Query(14, ge=1, le=90),
    system_id: int | None = Query(None, gt=0),
    subsystem_id: int | None = Query(None, gt=0),
    as_of: AwareDatetime | None = None,
    service=Depends(owner()),
):
    return service.lookahead(
        workspace_id, horizon_days=horizon_days, system_id=system_id, subsystem_id=subsystem_id, as_of=as_of
    )


@router.get(ROOT + "/trace")
def trace(workspace_id: int, system_id: int = Query(gt=0), service=Depends(owner())):
    return service.trace(workspace_id, system_id)


@router.get("/admin/profiles")
def profiles(service=Depends(owner("admin.configure"))):
    return service.profiles()


@router.post("/admin/profiles", status_code=201)
def create_profile(
    payload: core.ProfileIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("admin.configure")),
):
    if version != 0:
        raise HTTPException(412, detail={"code": "COMPLETION_INITIAL_VERSION_ZERO_REQUIRED"})
    return out(response, service.create_profile(payload, key))


@router.put("/admin/profiles/{identity}")
def update_profile(
    identity: int,
    payload: core.ProfileUpdateIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("admin.configure")),
):
    return out(response, service.update_profile(identity, payload, version, key))


def profile_action(action):
    def command(
        identity: int,
        payload: core.ReasonIn,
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

    router.post("/admin/profiles/{identity}/" + action, status_code=200 if action == "publish" else 201)(command)


for _action in ("publish", "successor"):
    profile_action(_action)


def queries(resource):
    def listing(
        workspace_id: int,
        limit: int = Query(50, ge=1, le=200),
        after_id: int = Query(0, ge=0),
        system_id: int | None = Query(None, gt=0),
        subsystem_id: int | None = Query(None, gt=0),
        package_id: int | None = Query(None, gt=0),
        service=Depends(owner()),
    ):
        return service.collection(
            workspace_id,
            resource,
            limit=limit,
            after_id=after_id,
            system_id=system_id,
            subsystem_id=subsystem_id,
            package_id=package_id,
        )

    def detail(workspace_id: int, identity: int, service=Depends(owner())):
        return service.detail(workspace_id, resource, identity)

    router.get(ROOT + "/" + resource)(listing)
    router.get(ROOT + "/" + resource + "/{identity}")(detail)


for _resource in SystemsCompletionService.collections:
    queries(_resource)


def commands(resource, schema, method, duty, *, stream=False, action_schema=None, action_method=None, action_duty=None):
    def create(
        workspace_id: int,
        payload: schema,
        response: Response,
        version=Depends(expected),
        key=Depends(_idempotency_key),
        service=Depends(owner(duty)),
    ):
        if not stream and version != 0:
            raise HTTPException(412, detail={"code": "COMPLETION_INITIAL_VERSION_ZERO_REQUIRED"})
        args = (
            (workspace_id, resource, payload)
            if method
            in {
                "create_definition",
                "create_component",
                "create_commission_definition",
                "create_commission_execution",
                "create_commission_event",
            }
            else (workspace_id, payload)
        )
        if method in {
            "create_commission_definition",
            "create_component",
            "issue_mc",
            "create_turnover_package",
            "accept_turnover",
            "authorize_energization",
        }:
            args += (version, key)
        else:
            args += (key,)
        return out(response, getattr(service, method)(*args))

    router.post(ROOT + "/" + resource, status_code=201)(create)
    if action_schema:

        def transition(
            workspace_id: int,
            identity: int,
            payload: action_schema,
            response: Response,
            version=Depends(expected),
            key=Depends(_idempotency_key),
            service=Depends(owner(action_duty or duty)),
        ):
            args = (
                (workspace_id, resource, identity, payload, version, key)
                if action_method in {"definition_action", "commission_definition_action", "commission_execution_action"}
                else (workspace_id, identity, payload, version, key)
            )
            return out(response, getattr(service, action_method)(*args))

        router.post(ROOT + "/" + resource + "/{identity}/actions")(transition)


for _resource, _schema in {
    "systemization-plans": core.SystemizationIn,
    "systems": core.SystemIn,
    "subsystems": core.SubsystemIn,
    "packages": core.PackageIn,
    "check-sheets": core.CheckSheetIn,
}.items():
    commands(
        _resource,
        _schema,
        "create_definition",
        definition_duty(_resource),
        action_schema=core.DefinitionActionIn,
        action_method="definition_action",
        action_duty="read",
    )


def update_definition(resource, schema):
    def command(
        workspace_id: int,
        identity: int,
        payload: schema,
        response: Response,
        version=Depends(expected),
        key=Depends(_idempotency_key),
        service=Depends(owner(definition_duty(resource))),
    ):
        return out(response, service.update_definition(workspace_id, resource, identity, payload, version, key))

    router.put(ROOT + "/" + resource + "/{identity}")(command)


for _resource, _schema in {
    "systemization-plans": core.SystemizationIn,
    "systems": core.SystemIn,
    "subsystems": core.SubsystemIn,
    "packages": core.PackageIn,
    "check-sheets": core.CheckSheetIn,
}.items():
    update_definition(_resource, _schema)


for _resource, _schema in {
    "boundaries": core.BoundaryIn,
    "mappings": core.MappingIn,
    "items": core.ItemIn,
    "requirements": core.RequirementIn,
}.items():
    commands(
        _resource,
        _schema,
        "create_component",
        "system.edit" if _resource in {"boundaries", "mappings"} else "completion.prepare",
        stream=_resource in {"boundaries", "mappings"},
    )
commands(
    "check-sheet-executions",
    core.CheckExecutionIn,
    "create_check_execution",
    "completion.prepare",
    action_schema=core.CheckActionIn,
    action_method="check_action",
    action_duty="read",
)
commands(
    "punch",
    core.PunchIn,
    "create_punch",
    "completion.prepare",
    action_schema=core.PunchActionIn,
    action_method="punch_action",
    action_duty="read",
)
commands("mechanical-completion", core.CertificateIn, "issue_mc", "mc.approve", stream=True)
for _resource, _schema in {
    "precommissioning-packages": cs.PreCommissioningPackageIn,
    "precommissioning-procedures": cs.PreCommissioningProcedureIn,
    "commissioning-packages": cs.CommissioningPackageIn,
    "commissioning-procedures": cs.CommissioningProcedureIn,
    "tests": cs.FunctionalTestIn,
}.items():
    commands(
        _resource,
        _schema,
        "create_commission_definition",
        "commissioning.prepare",
        stream=True,
        action_schema=cs.DefinitionActionIn,
        action_method="commission_definition_action",
        action_duty="read",
    )
for _resource, _schema in {
    "precommissioning-executions": cs.CommissioningExecutionIn,
    "commissioning-executions": cs.CommissioningExecutionIn,
    "test-executions": cs.FunctionalTestExecutionIn,
}.items():
    commands(
        _resource,
        _schema,
        "create_commission_execution",
        "commissioning.execute",
        action_schema=cs.CommissioningExecutionActionIn,
        action_method="commission_execution_action",
        action_duty="read",
    )
commands("events", cs.CommissioningEventIn, "create_commission_event", "commissioning.execute")
commands(
    "deficiencies",
    cs.CommissioningDeficiencyIn,
    "create_commission_event",
    "commissioning.execute",
    action_schema=cs.CommissioningDeficiencyActionIn,
    action_method="deficiency_action",
    action_duty="read",
)
commands(
    "energization-authorizations",
    cs.EnergizationAuthorizationIn,
    "authorize_energization",
    "energization.authorize",
    stream=True,
)
commands(
    "turnover-packages",
    ts.TurnoverPackageIn,
    "create_turnover_package",
    "turnover.prepare",
    stream=True,
    action_schema=ts.TurnoverActionIn,
    action_method="turnover_package_action",
    action_duty="read",
)
commands(
    "dossiers",
    ts.DossierIn,
    "create_dossier",
    "turnover.prepare",
    action_schema=ts.TurnoverActionIn,
    action_method="dossier_action",
    action_duty="read",
)
commands("vendor-document-requirements", ts.VendorDocumentIn, "create_vendor_document", "turnover.prepare")
commands("turnover-acceptances", ts.TurnoverAcceptanceIn, "accept_turnover", "turnover.accept", stream=True)


def certificate(stage):
    def command(
        workspace_id: int,
        payload: cs.CommissioningCertificateIn,
        response: Response,
        version=Depends(expected),
        key=Depends(_idempotency_key),
        service=Depends(owner("rfc.approve" if stage == "RFC" else "rfsu.approve")),
    ):
        return out(response, service.issue_commission_certificate(workspace_id, stage, payload, version, key))

    router.post(ROOT + "/" + stage.lower(), status_code=201)(command)


for _stage in ("RFC", "RFSU"):
    certificate(_stage)


def physical_event(resource, schema):
    def command(
        workspace_id: int,
        payload: schema,
        response: Response,
        version=Depends(expected),
        key=Depends(_idempotency_key),
        service=Depends(owner("startup.record" if resource == "startup" else "energization.record")),
    ):
        if version != 0:
            raise HTTPException(412, detail={"code": "COMPLETION_INITIAL_VERSION_ZERO_REQUIRED"})
        return out(response, service.record_start_event(workspace_id, resource, payload, key))

    router.post(ROOT + "/" + resource, status_code=201)(command)


physical_event("startup", cs.SystemStartUpEventIn)
physical_event("energization-events", cs.EnergizationEventIn)
