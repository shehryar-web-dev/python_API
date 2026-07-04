"""Health check endpoints.

Two distinct probes, matching the Kubernetes liveness/readiness split:

* **/health/live** — "is the process up?" No dependencies checked. If this fails
  the orchestrator restarts the container.
* **/health/ready** — "can it serve traffic?" Actively checks Postgres and Redis.
  If a dependency is down, the app is *live* but not *ready*, so the orchestrator
  stops routing traffic to it (returns 503) without killing it.

These live at the app root (not under ``/api/v1``) because probes should be
version-independent.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache.client import get_redis
from app.core.config import get_settings
from app.db.session import get_db

router = APIRouter(tags=["health"])


@router.get("/health/live", summary="Liveness probe")
async def live() -> dict[str, str]:
    """Return 200 if the process is running. No dependency checks."""
    return {"status": "alive"}


@router.get("/health/ready", summary="Readiness probe")
async def ready(
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> dict[str, object]:
    """Return 200 only if Postgres and Redis are both reachable, else 503.

    We probe each dependency independently and report per-dependency status so an
    operator can see *which* one is unhealthy.
    """
    checks: dict[str, str] = {}

    # --- Postgres: a trivial round-trip proves the pool + DB are alive. ---
    try:
        await db.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as exc:  # noqa: BLE001 - report, don't crash the probe
        checks["database"] = f"error: {exc.__class__.__name__}"

    # --- Redis: PING is the canonical liveness check. ---
    try:
        await redis.ping()
        checks["redis"] = "ok"
    except Exception as exc:  # noqa: BLE001
        checks["redis"] = f"error: {exc.__class__.__name__}"

    healthy = all(v == "ok" for v in checks.values())
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    settings = get_settings()
    return {
        "status": "ready" if healthy else "degraded",
        "environment": settings.environment.value,
        "checks": checks,
    }
