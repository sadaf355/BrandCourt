import asyncio
import logging
import re
import time
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from app.api.health import router as health_router
from app.core.config import settings
from app.core.ip_rate_limit import ip_limiter
from app.core.observability import init_sentry, request_id_var, setup_logging
from app.db.session import engine
from app.api.auth import router as auth_router
from app.api.knowledge import router as knowledge_router
from app.api.workspace import router as workspace_router
from app.api.content import router as content_router
from app.api.workflow import router as workflow_router
from app.api.intelligence import router as intelligence_router
from app.api.release import router as release_router
from app.api.notifications import router as notifications_router
from app.api.insights import router as insights_router
from app.api.team import router as team_router
from app.api.integrations import router as integrations_router
from app.db.base import Base
import app.models.entities  # Register ORM models before migrations/tests

setup_logging()
init_sentry()
logger = logging.getLogger("brandcourt.http")
_SAFE_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
_DOC_PATHS = {"/docs", "/redoc", "/openapi.json"}
_WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


@asynccontextmanager
async def lifespan(_: FastAPI):
    worker_task: asyncio.Task[None] | None = None
    demo_task: asyncio.Task[None] | None = None
    reset_task: asyncio.Task[None] | None = None
    if settings.job_worker_enabled:
        from app.core.job_worker import worker_loop

        worker_task = asyncio.create_task(worker_loop(), name="brandcourt-review-worker")
    if settings.demo_login_enabled:
        from app.services.demo_workspace import run_demo_startup_provisioning

        demo_task = asyncio.create_task(run_demo_startup_provisioning(), name="brandcourt-demo-provisioning")
        if settings.demo_reset_interval_hours > 0:
            from app.services.demo_workspace import run_demo_periodic_reset

            reset_task = asyncio.create_task(
                run_demo_periodic_reset(settings.demo_reset_interval_hours), name="brandcourt-demo-reset"
            )
    try:
        yield
    finally:
        if reset_task is not None:
            reset_task.cancel()
            try:
                await reset_task
            except asyncio.CancelledError:
                pass
        if demo_task is not None:
            demo_task.cancel()
            try:
                await demo_task
            except asyncio.CancelledError:
                pass
        if worker_task is not None:
            worker_task.cancel()
            try:
                await worker_task
            except asyncio.CancelledError:
                pass
        if engine is not None:
            await engine.dispose()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="BrandCourt API: foundation, brand knowledge, content analysis, image intelligence, reporting and review workflow.",
    docs_url="/docs" if settings.docs_enabled else None,
    redoc_url="/redoc" if settings.docs_enabled else None,
    openapi_url="/openapi.json" if settings.docs_enabled else None,
    lifespan=lifespan,
)


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _ip_limit_response(request: Request) -> JSONResponse | None:
    """Coarse per-IP guard on write requests. Disabled unless the limits are configured."""
    if request.method not in _WRITE_METHODS:
        return None
    path = request.url.path
    auth_prefix = f"{settings.api_prefix}/auth/"
    is_credential_route = path.startswith(auth_prefix) and path.rsplit("/", 1)[-1] in {
        "login", "register-workspace", "demo-login", "accept-invite", "forgot-password", "reset-password",
    }
    ip = _client_ip(request)
    checks = []
    if is_credential_route and settings.ip_auth_limit_per_minute:
        checks.append((f"auth:{ip}", settings.ip_auth_limit_per_minute))
    if settings.ip_write_limit_per_minute:
        checks.append((f"write:{ip}", settings.ip_write_limit_per_minute))
    for key, limit in checks:
        allowed, retry_after = ip_limiter.hit(key, limit)
        if not allowed:
            return JSONResponse(
                {"detail": "Too many requests from this network. Please wait a moment and try again."},
                status_code=429,
                headers={"Retry-After": str(retry_after)},
            )
    return None


@app.middleware("http")
async def request_pipeline(request: Request, call_next):
    """Request ID, per-IP write limit, access log and security headers in one place."""
    supplied = request.headers.get("x-request-id", "")
    request_id = supplied if _SAFE_REQUEST_ID.match(supplied) else uuid4().hex
    token = request_id_var.set(request_id)
    started = time.perf_counter()
    path = request.url.path
    try:
        response = _ip_limit_response(request)
        if response is None:
            response = await call_next(request)
    except Exception:
        logger.exception("request.unhandled", extra={"method": request.method, "path": path})
        raise
    else:
        if path != f"{settings.api_prefix}/health":
            logger.info(
                "request",
                extra={
                    "method": request.method,
                    "path": path,
                    "status": response.status_code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                },
            )
    finally:
        request_id_var.reset(token)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if path not in _DOC_PATHS:
        # The API only returns JSON, files and PDFs, so nothing it serves may run script or be framed.
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    if settings.is_production:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept", "X-BrandCourt-CSRF", "X-Request-ID"],
    expose_headers=["X-Request-ID"],
)
app.include_router(health_router, prefix=settings.api_prefix)
app.include_router(auth_router, prefix=settings.api_prefix)
app.include_router(knowledge_router, prefix=settings.api_prefix)
app.include_router(workspace_router, prefix=settings.api_prefix)
app.include_router(content_router, prefix=settings.api_prefix)
app.include_router(workflow_router, prefix=settings.api_prefix)
app.include_router(intelligence_router, prefix=settings.api_prefix)
app.include_router(release_router, prefix=settings.api_prefix)
app.include_router(notifications_router, prefix=settings.api_prefix)
app.include_router(insights_router, prefix=settings.api_prefix)
app.include_router(team_router, prefix=settings.api_prefix)
app.include_router(integrations_router, prefix=settings.api_prefix)


@app.get("/", tags=["root"], summary="API landing endpoint")
async def root() -> dict[str, str | None]:
    return {"service": settings.app_name, "version": settings.app_version, "docs": "/docs" if settings.docs_enabled else None, "health": f"{settings.api_prefix}/health"}
