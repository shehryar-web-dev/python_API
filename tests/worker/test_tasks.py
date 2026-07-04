"""Tests for background tasks.

* The email task is exercised via ``.apply`` (synchronous execution) — no broker
  needed.
* The report/maintenance *logic* is tested by calling their inner async functions
  directly against the test session (the Celery wrappers just bridge sync->async).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.modules.auth.models import RefreshToken
from app.modules.tasks.models import TaskStatus
from app.worker.tasks.email import send_assignment_email
from app.worker.tasks.maintenance import _do_maintenance
from app.worker.tasks.reports import _aggregate_by_status
from tests.factories import create_project, create_task


def test_send_assignment_email_returns_receipt() -> None:
    # `.apply` runs the task in-process and returns an EagerResult.
    result = send_assignment_email.apply(
        kwargs={"to_email": "a@b.com", "task_title": "Ship it", "project_name": "Apollo"}
    )
    assert result.get() == {"delivered_to": "a@b.com", "task_title": "Ship it"}


async def test_aggregate_by_status(db_session, make_user) -> None:
    user = await make_user()
    project = await create_project(db_session, user)
    await create_task(db_session, project, user, status=TaskStatus.TODO)
    await create_task(db_session, project, user, status=TaskStatus.TODO)
    await create_task(db_session, project, user, status=TaskStatus.DONE)

    counts = await _aggregate_by_status(db_session, project.id)
    assert counts == {"todo": 2, "done": 1}


async def test_maintenance_purges_expired_tokens(db_session, make_user) -> None:
    user = await make_user()
    # An already-expired refresh token should be removed.
    db_session.add(
        RefreshToken(
            jti="expired-jti",
            user_id=user.id,
            expires_at=datetime.now(UTC) - timedelta(days=1),
            revoked=False,
        )
    )
    await db_session.commit()

    result = await _do_maintenance(db_session)
    assert result["expired_tokens_removed"] >= 1
