from dotenv import load_dotenv
load_dotenv(override=True)

import os
import asyncio
from contextlib import asynccontextmanager
from app.core.database import async_session, init_db, engine
import app.models.project  # noqa: F401
import app.models.analysis_run  # noqa: F401  ensure table creation
import app.models.audit_log  # noqa: F401  ensure table creation
import app.models.analysis_job  # noqa: F401  ensure table creation
import app.models.action_item  # noqa: F401  ensure table creation
import app.models.action_event_outbox  # noqa: F401  ensure table creation
import app.models.project_file_cleanup  # noqa: F401  ensure table creation
import app.models.ai_usage_event  # noqa: F401  ensure table creation
import app.models.business_memory  # noqa: F401  ensure table creation
import app.models.growth_event  # noqa: F401  ensure table creation
import app.models.feedback  # noqa: F401  ensure table creation
import app.models.error_report  # noqa: F401  ensure table creation
import app.models.release  # noqa: F401  ensure table creation
from app.core.logging_config import logger

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.upload import router as upload_router
from app.api.analysis import router as analysis_router
from app.api.workbook import router as workbook_router
from app.api.auth import router as auth_router
from app.api.projects import router as projects_router
from app.api.analysis_runs import router as analysis_runs_router
from app.api.analysis_jobs import router as analysis_jobs_router
from app.api.verification import router as verification_router
from app.api.action_items import router as action_items_router
from app.api.business_memory import router as business_memory_router
from app.api.growth import router as growth_router
from app.api.feedback import router as feedback_router, admin_router as feedback_admin_router
from app.api.analytics import admin_router as analytics_admin_router
from app.api.error_reports import router as error_reports_router
from app.api.config import router as config_router
from app.api.releases import admin_router as releases_admin_router
from app.api.outbox import router as outbox_admin_router
from app.api.ai_spend import admin_router as ai_spend_admin_router
from app.api.admin_ai_prices import router as admin_ai_prices_router
from app.api.admin_users import router as admin_users_router
from app.services.auth_service import validate_jwt_secret
from app.services.action_item_service import run_action_event_outbox_worker
from app.services.ai_spend import public_ai_status
from app.core.rate_limit import RateLimitMiddleware, RateLimiter
from app.core.edge_origin import EdgeOriginAuthMiddleware
from app.core.schema_startup import schema_auto_create_enabled, verify_database_schema


# Validate after dotenv loading and before the application can accept traffic.
validate_jwt_secret()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: startup and shutdown events."""
    logger.info("lytio.startup", extra={"event": "startup"})
    if schema_auto_create_enabled(os.getenv("APP_ENV")):
        await init_db()
    else:
        async with async_session() as db:
            await verify_database_schema(db)
    async with async_session() as db:
        from app.services import analysis_job_service
        await analysis_job_service.reconcile_stale_jobs(db)
    outbox_stop_event = asyncio.Event()
    outbox_worker_state = {"last_run_at": None, "last_result": None}
    outbox_task = asyncio.create_task(
        run_action_event_outbox_worker(
            async_session,
            outbox_stop_event,
            worker_state=outbox_worker_state,
        )
    )
    app.state.outbox_worker = {
        "task": outbox_task,
        "stop_event": outbox_stop_event,
        "last_run_at": outbox_worker_state["last_run_at"],
        "last_result": outbox_worker_state["last_result"],
    }
    yield
    outbox_stop_event.set()
    app.state.outbox_worker = None
    try:
        await asyncio.wait_for(asyncio.shield(outbox_task), timeout=10)
    except TimeoutError:
        outbox_task.cancel()
        await asyncio.gather(outbox_task, return_exceptions=True)
    logger.info("lytio.shutdown", extra={"event": "shutdown"})


app = FastAPI(
    title="Lytio API",
    description="AI-powered Excel analysis platform",
    version="0.1.0",
    lifespan=lifespan,
)

# Beta-only process-local limiter. Production must either run a single API
# process or configure a verified shared/edge limiter; see PRODUCTION_SETUP.md.
rate_limiter = RateLimiter()
app.state.rate_limiter = rate_limiter
app.add_middleware(RateLimitMiddleware, limiter=rate_limiter)

# CORS: always allow production frontends and local dev, even when
# CORS_ORIGINS is partially set in the environment (e.g. on Railway).
_DEFAULT_CORS_ORIGINS = [
    "https://www.lytio.co",
    "https://lytio.co",
    "http://localhost:3000",
]
_env_cors = os.getenv("CORS_ORIGINS", "")
_extra_cors = [o.strip().rstrip("/") for o in _env_cors.split(",") if o.strip()]
CORS_ORIGINS = list(dict.fromkeys(_DEFAULT_CORS_ORIGINS + _extra_cors))
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Production requests must prove Cloudflare origin before business routes run.
# Added after CORS/RateLimit, so this middleware wraps them and executes first.
if os.getenv("APP_ENV", "development").strip().lower() == "production":
    app.add_middleware(EdgeOriginAuthMiddleware)

# ── Production error handlers ──

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Catch-all handler: returns user-friendly message, never exposes stack traces."""
    logger.error("unhandled_error", extra={"event": "error", "user_id": None, "project_id": None}, exc_info=exc)
    is_debug = os.getenv("APP_DEBUG", "false").lower() == "true"
    return JSONResponse(
        status_code=500,
        content={
            "detail": str(exc) if is_debug else "An unexpected error occurred. Please try again.",
            "status": "error",
        },
    )


@app.exception_handler(404)
async def not_found_handler(request: Request, exc):
    return JSONResponse(
        status_code=404,
        content={"detail": "The requested resource was not found.", "status": "error"},
    )


app.include_router(upload_router)
app.include_router(analysis_router)
app.include_router(workbook_router)
app.include_router(auth_router)
app.include_router(projects_router)
app.include_router(analysis_runs_router)
app.include_router(analysis_jobs_router)
app.include_router(verification_router)
app.include_router(action_items_router)
app.include_router(business_memory_router)
app.include_router(growth_router)
app.include_router(feedback_router)
app.include_router(feedback_admin_router)
app.include_router(analytics_admin_router)
app.include_router(error_reports_router)
app.include_router(config_router)
app.include_router(releases_admin_router)
app.include_router(outbox_admin_router)
app.include_router(ai_spend_admin_router)
app.include_router(admin_ai_prices_router)
app.include_router(admin_users_router)


@app.get("/")
async def root():
    return {
        "name": "Lytio API",
        "version": "0.1.0",
        "status": "running",
    }


@app.get("/health")
async def health():
    """Health check with database connectivity verification."""
    db_status = "ok"
    db_error = None
    try:
        from sqlalchemy import text
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
            await conn.commit()
    except Exception as e:
        db_status = "error"
        db_error = str(e) if os.getenv("APP_DEBUG", "false").lower() == "true" else "Database unavailable"

    return {
        "status": "ok" if db_status == "ok" else "degraded",
        "api": "ok",
        "database": db_status,
        "version": "0.1.0",
        **({"database_error": db_error} if db_error else {}),
    }


@app.get("/api/config/ai-policy")
async def ai_policy():
    """Central AI data policy 鈥?read by frontend, not hardcoded."""
    return {
        "version": "1.0",
        "data_usage": "Uploaded data is NEVER used for model training.",
        "retention": "Project data is retained while the project exists. Verification uploads and related feedback, error, growth, or audit records may be retained under Beta retention rules.",
        "deletion": "Deleting a project removes project data, the project workbook, and analysis records. Verification uploads and some related feedback, error, growth, or audit records may be retained under Beta retention rules.",
        "privacy": "All projects are private to their owner. No cross-account access.",
        "encryption": "Files are stored securely and accessed only through authenticated APIs.",
        "ai_enabled": public_ai_status()["ai_enabled"],
    }
