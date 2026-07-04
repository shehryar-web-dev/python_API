"""Report-generation background task.

Demonstrates a background task that **touches the database** via the async bridge.
It aggregates a project's tasks by status — the kind of potentially expensive
computation you'd never want to run inline in a request. The result is cached in
Redis so the API can serve it instantly (see ``tasks`` service dashboard).
"""

from __future__ import annotations

import json
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.modules.tasks.models import Task
from app.worker.async_bridge import run_async, run_with_session
from app.worker.celery_app import celery_app

log = get_logger(__name__)

# Cache key template shared with the read side (see tasks/service.py).
REPORT_CACHE_KEY = "report:project:{project_id}"
REPORT_CACHE_TTL = 300  # seconds


@celery_app.task(name="app.worker.tasks.reports.generate_project_report")
def generate_project_report(*, project_id: str) -> dict:
    """Compute a per-status task breakdown for a project and cache it."""
    pid = uuid.UUID(project_id)
    counts = run_with_session(lambda s: _aggregate_by_status(s, pid))
    payload = {"project_id": project_id, "counts": counts}

    # Cache the result so the API can serve it without recomputing.
    run_async(_cache_report(project_id, payload))
    log.info("report_generated", project_id=project_id, counts=counts)
    return payload


async def _aggregate_by_status(session: AsyncSession, project_id: uuid.UUID) -> dict[str, int]:
    """GROUP BY status COUNT(*) for non-deleted tasks in the project."""
    stmt = (
        select(Task.status, func.count())
        .where(Task.project_id == project_id, Task.deleted_at.is_(None))
        .group_by(Task.status)
    )
    rows = (await session.execute(stmt)).all()
    return {status.value: count for status, count in rows}


async def _cache_report(project_id: str, payload: dict) -> None:
    # Imported here to avoid importing the Redis client at worker module load.
    from app.cache.client import redis_client

    await redis_client.set(
        REPORT_CACHE_KEY.format(project_id=project_id),
        json.dumps(payload),
        ex=REPORT_CACHE_TTL,
    )
