from datetime import datetime, timezone
from typing import Literal
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from app.core.config import settings
from app.db.session import database_status

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    service: str
    version: str
    timestamp: datetime
    database: Literal["connected", "not_configured", "unavailable"]


@router.get("/health", response_model=HealthResponse, summary="Check API and database readiness")
async def health_check() -> HealthResponse:
    db_status = await database_status()
    return HealthResponse(
        status="ok" if db_status == "connected" else "degraded",
        service=settings.app_name,
        version=settings.app_version,
        timestamp=datetime.now(timezone.utc),
        database=db_status,
    )


@router.get("/health/ready", summary="Readiness probe with review-queue depth for monitoring")
async def readiness():
    """Database reachability plus queue depth, for uptime monitors and alerting."""
    from sqlalchemy import func, select
    from app.db.session import SessionLocal
    from app.models.entities import ReviewJob

    db_status = await database_status()
    payload: dict = {
        "status": "ok" if db_status == "connected" else "degraded",
        "database": db_status,
        "version": settings.app_version,
        "worker_in_api_process": settings.job_worker_enabled,
        "queue": None,
    }
    if db_status == "connected":
        try:
            async with SessionLocal() as db:
                rows = (await db.execute(select(ReviewJob.status, func.count()).group_by(ReviewJob.status))).all()
                oldest = await db.scalar(
                    select(func.min(ReviewJob.created_at)).where(ReviewJob.status == "queued")
                )
            counts = {status: int(count) for status, count in rows}
            age = None
            if oldest is not None:
                if oldest.tzinfo is None:
                    oldest = oldest.replace(tzinfo=timezone.utc)
                age = max(0, int((datetime.now(timezone.utc) - oldest).total_seconds()))
            payload["queue"] = {
                "queued": counts.get("queued", 0),
                "running": counts.get("running", 0),
                "failed": counts.get("failed", 0),
                "oldest_queued_age_seconds": age,
            }
        except Exception:
            payload["status"] = "degraded"
            payload["queue"] = "unavailable"
    return JSONResponse(payload, status_code=200 if payload["status"] == "ok" else 503)
