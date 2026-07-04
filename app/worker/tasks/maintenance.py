"""Scheduled maintenance task (run nightly by Celery beat).

Demonstrates **scheduled** background work: housekeeping that should happen
periodically without any user triggering it. Here we:

* purge expired refresh tokens (dead rows that would otherwise accumulate), and
* hard-delete projects that were soft-deleted long enough ago.

Beat enqueues ``run_maintenance`` on the schedule defined in ``celery_app``.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.modules.auth.repository import RefreshTokenRepository
from app.modules.projects.models import Project
from app.worker.async_bridge import run_with_session
from app.worker.celery_app import celery_app

log = get_logger(__name__)

# How long a soft-deleted row lingers before being physically removed.
SOFT_DELETE_GRACE_DAYS = 30


@celery_app.task(name="app.worker.tasks.maintenance.run_maintenance")
def run_maintenance() -> dict:
    """Purge expired tokens + old soft-deleted projects. Returns counts removed."""
    result = run_with_session(_do_maintenance)
    log.info("maintenance_completed", **result)
    return result


async def _do_maintenance(session: AsyncSession) -> dict[str, int]:
    tokens_removed = await RefreshTokenRepository(session).purge_expired()

    cutoff = datetime.now(UTC) - timedelta(days=SOFT_DELETE_GRACE_DAYS)
    projects_result = await session.execute(
        delete(Project).where(
            Project.deleted_at.is_not(None), Project.deleted_at < cutoff
        )
    )
    await session.commit()
    return {
        "expired_tokens_removed": tokens_removed,
        # DML CursorResult has rowcount; base Result type (per mypy) does not.
        "old_projects_removed": projects_result.rowcount or 0,  # type: ignore[attr-defined]
    }
