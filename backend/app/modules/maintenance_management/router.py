"""O4B typed routes; commands are explicit, scoped and concurrency controlled."""

from fastapi import APIRouter, Depends, Query, Response

from app.modules.asset_information.contracts import ReasonIn
from app.modules.maintenance_management.dependencies import expected, out, owner
from app.modules.maintenance_management.counter import router as counter_router
from app.modules.maintenance_management.recurrence_api import router as recurrence_router
from app.modules.maintenance_management.recovery import router as recovery_router
from app.modules.maintenance_management.schemas import (
    CompleteIn,
    ConditionReadingIn,
    FailureEventIn,
    MeterReadingIn,
    RequestIn,
    ResourceUsageIn,
    ReturnServiceIn,
    ScheduleIn,
    TaskExecutionIn,
    WorkOrderIn,
)
from app.modules.portfolio_review.router import _idempotency_key

router = APIRouter()
router.include_router(recurrence_router)
router.include_router(recovery_router)
router.include_router(counter_router)
ROOT = "/projects/{workspace_id}"


@router.get(ROOT + "/configuration")
def configuration(workspace_id: int, service=Depends(owner())):
    return service.configuration(workspace_id)


@router.get(ROOT + "/dashboard")
def dashboard(workspace_id: int, service=Depends(owner())):
    return service.dashboard(workspace_id)


@router.get(ROOT + "/targets")
def targets(workspace_id: int, limit: int = Query(100, ge=1, le=200),
            after_user_id: int = Query(0, ge=0), service=Depends(owner())):
    return service.targets(workspace_id, limit, after_user_id)


@router.get(ROOT + "/backlog")
def backlog(workspace_id: int, limit: int = Query(100, ge=1, le=200), service=Depends(owner())):
    return service.backlog(workspace_id, limit)


@router.get(ROOT + "/signals")
def signals(workspace_id: int, service=Depends(owner())):
    return service.signals(workspace_id)


@router.post(ROOT + "/requests", status_code=201)
def create_request(
    workspace_id: int,
    payload: RequestIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("request.prepare")),
):
    return out(response, service.create_request(workspace_id, payload, key, version))


@router.post(ROOT + "/work-orders", status_code=201)
def create_work_order(
    workspace_id: int,
    payload: WorkOrderIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("work.prepare")),
):
    return out(response, service.create_work_order(workspace_id, payload, key, version))


@router.post(ROOT + "/schedules", status_code=201)
def create_schedule(
    workspace_id: int,
    payload: ScheduleIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("pm.prepare")),
):
    return out(response, service.create_schedule(workspace_id, payload, key, version))


@router.post(ROOT + "/meter-readings", status_code=201)
def record_meter_reading(
    workspace_id: int,
    payload: MeterReadingIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("reading.record")),
):
    return out(response, service.record_meter_reading(workspace_id, payload, key, version))


@router.post(ROOT + "/condition-readings", status_code=201)
def record_condition_reading(
    workspace_id: int,
    payload: ConditionReadingIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("reading.record")),
):
    return out(response, service.record_condition_reading(workspace_id, payload, key, version))


@router.post(ROOT + "/failure-events", status_code=201)
def record_failure_event(
    workspace_id: int,
    payload: FailureEventIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("failure.record")),
):
    return out(response, service.record_failure_event(workspace_id, payload, key, version))


@router.post(ROOT + "/task-executions", status_code=201)
def record_task_execution(
    workspace_id: int,
    payload: TaskExecutionIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("work.execute")),
):
    return out(response, service.record_task_execution(workspace_id, payload, key, version))


@router.post(ROOT + "/resource-usages", status_code=201)
def record_resource_usage(
    workspace_id: int,
    payload: ResourceUsageIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("usage.record")),
):
    return out(response, service.record_resource_usage(workspace_id, payload, key, version))


@router.post(ROOT + "/work-orders/{identity}/approve")
def approve_work(
    workspace_id: int,
    identity: int,
    payload: ReasonIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("work.approve")),
):
    return out(response, service.work_action(workspace_id, identity, "approve", payload, key, version))


@router.post(ROOT + "/work-orders/{identity}/start")
def start_work(
    workspace_id: int,
    identity: int,
    payload: ReasonIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("work.execute")),
):
    return out(response, service.work_action(workspace_id, identity, "start", payload, key, version))


@router.post(ROOT + "/work-orders/{identity}/complete")
def complete_work(
    workspace_id: int,
    identity: int,
    payload: CompleteIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("work.complete")),
):
    return out(response, service.work_action(workspace_id, identity, "complete", payload, key, version))


@router.post(ROOT + "/work-orders/{identity}/return-service")
def return_service(
    workspace_id: int,
    identity: int,
    payload: ReturnServiceIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("return_service")),
):
    return out(response, service.work_action(workspace_id, identity, "return-service", payload, key, version))


@router.post(ROOT + "/work-orders/{identity}/cancel")
def cancel_work(
    workspace_id: int,
    identity: int,
    payload: ReasonIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("work.approve")),
):
    return out(response, service.work_action(workspace_id, identity, "cancel", payload, key, version))


@router.post(ROOT + "/schedules/{identity}/approve")
def approve_schedule(
    workspace_id: int,
    identity: int,
    payload: ReasonIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("pm.approve")),
):
    return out(response, service.schedule_action(workspace_id, identity, "approve", payload, key, version))


@router.post(ROOT + "/schedules/{identity}/generate-due-event", status_code=201)
def generate_due_event(
    workspace_id: int,
    identity: int,
    payload: ReasonIn,
    response: Response,
    version=Depends(expected),
    key=Depends(_idempotency_key),
    service=Depends(owner("pm.prepare")),
):
    return out(response, service.schedule_action(workspace_id, identity, "generate-due-event", payload, key, version))


@router.get(ROOT + "/{resource}")
def collection(
    workspace_id: int,
    resource: str,
    limit: int = Query(50, ge=1, le=200),
    after_id: int = Query(0, ge=0),
    asset_id: int | None = Query(None, gt=0),
    work_order_id: int | None = Query(None, gt=0),
    service=Depends(owner()),
):
    return service.collection(workspace_id, resource, limit, after_id, asset_id, work_order_id)


@router.get(ROOT + "/{resource}/{identity}")
def detail(workspace_id: int, resource: str, identity: int, response: Response, service=Depends(owner())):
    return out(response, service.detail(workspace_id, resource, identity))
