import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.v1.router import router
from app.core.config import get_settings
from app.core.observability import configure_logging, request_context_middleware
from app.database.seed import seed_demo
from app.database.session import Base, SessionLocal, engine
from app.modules.asset_information.migration_schema import ASSET_MIGRATION_TABLE_NAMES
from app.modules.contracts_foundation.commercial_models import MODELS as CONTRACTS_COMMERCIAL_MODELS
from app.modules.contracts_foundation.cost_consumer_models import TABLE as CONTRACTS_ADOPTION_TABLE
from app.modules.contracts_foundation.models import CORE_MODELS as CONTRACTS_CORE_MODELS
from app.modules.cost_foundation.migration_schema import COST_MIGRATION_TABLE_NAMES
from app.modules.engineering_foundation.migration_schema import ENGINEERING_MIGRATION_TABLE_NAMES
from app.modules.field_operations.migration_schema import FIELD_MIGRATION_TABLE_NAMES
from app.modules.forecast_foundation.migration_schema import FORECAST_MIGRATION_TABLE_NAMES
from app.modules.maintenance_management.migration_schema import MAINTENANCE_MIGRATION_TABLE_NAMES
from app.modules.operational_context.legacy_boundary import require_bound_legacy_command
from app.modules.procurement_consumers.models import TABLE as PROCUREMENT_ADOPTION_TABLE
from app.modules.procurement_foundation.migration_schema import PROCUREMENT_MIGRATION_TABLE_NAMES
from app.modules.progress_foundation.migration_schema import PROGRESS_MIGRATION_TABLE_NAMES
from app.modules.quality.migration_schema import QUALITY_MIGRATION_TABLE_NAMES
from app.modules.systems_completion.migration_schema import COMPLETION_MIGRATION_TABLE_NAMES

logger = logging.getLogger(__name__)

settings = get_settings()
settings.validate_for_runtime()
configure_logging()

if settings.sentry_dsn:
    import sentry_sdk

    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.app_environment,
        release=settings.app_version,
        traces_sample_rate=settings.sentry_traces_sample_rate,
        send_default_pii=False,
    )


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    if settings.auto_create_schema:
        if settings.is_production:
            raise RuntimeError(
                "AUTO_CREATE_SCHEMA=true is not allowed in production. Use Alembic migrations ('alembic upgrade head')."
            )
        _create_schema_for_local_runtime()
    if settings.seed_demo_data:
        db = SessionLocal()
        try:
            seed_demo(db)
        finally:
            db.close()
    yield


def _create_schema_for_local_runtime() -> None:
    # These tables require their additive Alembic constraints and triggers.
    migration_only = (
        COST_MIGRATION_TABLE_NAMES
        | PROGRESS_MIGRATION_TABLE_NAMES
        | FORECAST_MIGRATION_TABLE_NAMES
        | ENGINEERING_MIGRATION_TABLE_NAMES
        | PROCUREMENT_MIGRATION_TABLE_NAMES
        | {PROCUREMENT_ADOPTION_TABLE}
        | {model.__tablename__ for model in (*CONTRACTS_CORE_MODELS, *CONTRACTS_COMMERCIAL_MODELS)}
        | {CONTRACTS_ADOPTION_TABLE}
        | FIELD_MIGRATION_TABLE_NAMES
        | QUALITY_MIGRATION_TABLE_NAMES
        | COMPLETION_MIGRATION_TABLE_NAMES
        | ASSET_MIGRATION_TABLE_NAMES
        | MAINTENANCE_MIGRATION_TABLE_NAMES
    )
    tables = [table for table in Base.metadata.sorted_tables if table.name not in migration_only]
    if engine.dialect.name == "postgresql":
        with engine.begin() as connection:
            connection.exec_driver_sql("SELECT pg_advisory_xact_lock(202606030021)")
            Base.metadata.create_all(bind=connection, tables=tables)
        return
    Base.metadata.create_all(bind=engine, tables=tables)


app = FastAPI(
    title=settings.app_name,
    description="API-first Project Controls platform based on AACE TCM.",
    version=settings.app_version,
    docs_url="/docs" if settings.docs_enabled else None,
    redoc_url="/redoc" if settings.docs_enabled else None,
    openapi_url="/openapi.json" if settings.docs_enabled else None,
    lifespan=lifespan,
)

if settings.allowed_host_list and "*" not in settings.allowed_host_list:
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_host_list)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.middleware("http")(request_context_middleware)

app.include_router(router, dependencies=[Depends(require_bound_legacy_command)])


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    request_id = getattr(request.state, "request_id", "unknown")
    logger.exception("Unhandled exception", extra={"request_id": request_id, "path": request.url.path})
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "request_id": request_id},
    )
