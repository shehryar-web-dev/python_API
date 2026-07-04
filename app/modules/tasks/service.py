"""Task business logic — the busiest service.

Ties several concepts together:
* **Unit of work / transactions** — each mutation is one commit.
* **Optimistic concurrency** — the ``version`` column (managed by SQLAlchemy)
  makes racing updates raise ``StaleDataError``, which we surface as a 409. We
  also support a client-supplied ``expected_version`` for an explicit check.
* **Domain events** — create/update/assign/delete emit events (``dispatch``) that
  fan out to WebSockets + Celery.
* **Cache invalidation** — any write invalidates the project's cached dashboard.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.exc import StaleDataError

from app.cache.decorators import cache_get, cache_set, invalidate
from app.core.exceptions import ConflictError, NotFoundError
from app.events.domain_events import (
    TaskAssigned,
    TaskCreated,
    TaskDeleted,
    TaskUpdated,
    dispatch,
)
from app.modules.projects.models import Project
from app.modules.tasks.models import Task
from app.modules.tasks.repository import TaskRepository
from app.modules.tasks.schemas import TaskCreate, TaskFilters, TaskUpdate
from app.modules.users.models import User
from app.modules.users.repository import UserRepository

# Cache key for the (expensive) per-project dashboard aggregate.
_DASHBOARD_KEY = "dashboard:project:{project_id}"
_DASHBOARD_TTL = 60  # seconds


class TaskService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = TaskRepository(session)
        self.users = UserRepository(session)

    async def get(self, task_id: uuid.UUID) -> Task:
        task = await self.repo.get(task_id)
        if task is None:
            raise NotFoundError("Task not found.")
        return task

    async def list(
        self, project_id: uuid.UUID, filters: TaskFilters, *, limit: int, offset: int
    ) -> tuple[Sequence[Task], int]:
        return await self.repo.list_for_project(
            project_id, filters, limit=limit, offset=offset
        )

    async def create(self, project: Project, data: TaskCreate, creator: User) -> Task:
        task = Task(
            project_id=project.id,
            title=data.title,
            description=data.description,
            priority=data.priority,
            due_date=data.due_date,
            assignee_id=data.assignee_id,
            created_by_id=creator.id,
        )
        self.repo.add(task)
        await self.session.commit()
        await self.session.refresh(task)

        await self._invalidate_dashboard(project.id)
        await dispatch(
            TaskCreated(
                type="task.created",
                room=str(project.id),
                data={"id": str(task.id), "title": task.title, "status": task.status.value},
            )
        )
        # If created already assigned, notify the assignee.
        if task.assignee_id:
            await self._emit_assignment(project, task)
        return task

    async def update(self, project: Project, task: Task, data: TaskUpdate) -> Task:
        # Explicit optimistic-concurrency check (in addition to the version column).
        if data.expected_version is not None and data.expected_version != task.version:
            raise ConflictError(
                "The task was modified by someone else.",
                detail={"expected": data.expected_version, "actual": task.version},
            )

        assignee_changed = (
            data.assignee_id is not None and data.assignee_id != task.assignee_id
        )

        if data.title is not None:
            task.title = data.title
        if data.description is not None:
            task.description = data.description
        if data.priority is not None:
            task.priority = data.priority
        if data.status is not None:
            task.status = data.status
        if data.due_date is not None:
            task.due_date = data.due_date
        if data.assignee_id is not None:
            task.assignee_id = data.assignee_id

        try:
            await self.session.commit()
        except StaleDataError as exc:
            # Two writers raced; the version guard rejected our stale write.
            await self.session.rollback()
            raise ConflictError("The task was modified concurrently.") from exc
        await self.session.refresh(task)

        await self._invalidate_dashboard(project.id)
        await dispatch(
            TaskUpdated(
                type="task.updated",
                room=str(project.id),
                data={"id": str(task.id), "status": task.status.value},
            )
        )
        if assignee_changed and task.assignee_id:
            await self._emit_assignment(project, task)
        return task

    async def assign(
        self, project: Project, task: Task, assignee_id: uuid.UUID | None
    ) -> Task:
        """Set (or clear, with ``None``) the assignee.

        This is a *dedicated* path rather than reusing ``update`` because for
        assignment ``None`` means "unassign" — an explicit value — whereas in the
        partial ``TaskUpdate`` ``None`` means "field omitted". Conflating the two
        is a classic PATCH bug, so we keep them separate.
        """
        task.assignee_id = assignee_id
        await self.session.commit()
        await self.session.refresh(task)
        await self._invalidate_dashboard(project.id)
        await dispatch(
            TaskUpdated(
                type="task.updated",
                room=str(project.id),
                data={"id": str(task.id), "assignee_id": str(assignee_id) if assignee_id else None},
            )
        )
        if assignee_id:
            await self._emit_assignment(project, task)
        return task

    async def soft_delete(self, project: Project, task: Task) -> None:
        from datetime import UTC, datetime

        task.deleted_at = datetime.now(UTC)
        await self.session.commit()
        await self._invalidate_dashboard(project.id)
        await dispatch(
            TaskDeleted(type="task.deleted", room=str(project.id), data={"id": str(task.id)})
        )

    async def get_dashboard(self, project_id: uuid.UUID) -> dict:
        """Return the per-status task breakdown, using cache-aside.

        First call computes from the DB and caches; subsequent calls (within TTL)
        are served from Redis. Any write to the project invalidates this key.
        """
        key = _DASHBOARD_KEY.format(project_id=project_id)
        cached = await cache_get(key)
        if cached is not None:
            return {"project_id": str(project_id), "counts": cached, "cached": True}

        counts = await self.repo.count_by_status(project_id)
        await cache_set(key, counts, _DASHBOARD_TTL)
        return {"project_id": str(project_id), "counts": counts, "cached": False}

    # --- helpers -------------------------------------------------------------
    async def _invalidate_dashboard(self, project_id: uuid.UUID) -> None:
        await invalidate(_DASHBOARD_KEY.format(project_id=project_id))

    async def _emit_assignment(self, project: Project, task: Task) -> None:
        """Load the assignee and emit a TaskAssigned event (triggers email)."""
        assignee = await self.users.get(task.assignee_id) if task.assignee_id else None
        if assignee is None:
            return
        await dispatch(
            TaskAssigned(
                type="task.assigned",
                room=str(project.id),
                data={"id": str(task.id), "assignee_id": str(assignee.id)},
                assignee_email=assignee.email,
                task_title=task.title,
                project_name=project.name,
            )
        )
