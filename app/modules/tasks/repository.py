"""Task data access — filtering, sorting, pagination, and eager loading.

This repository is where the **N+1 avoidance** lesson is most concrete:
``get_with_relations`` uses ``selectinload`` so fetching a task and its assignee /
creator / comments costs a bounded number of queries, not one-per-relationship.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.tasks.models import Task
from app.modules.tasks.schemas import TaskFilters, TaskSortField

# Map the public sort field enum to the actual ORM column.
_SORT_COLUMNS = {
    TaskSortField.CREATED_AT: Task.created_at,
    TaskSortField.DUE_DATE: Task.due_date,
    TaskSortField.PRIORITY: Task.priority,
    TaskSortField.STATUS: Task.status,
    TaskSortField.TITLE: Task.title,
}


class TaskRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, task_id: uuid.UUID) -> Task | None:
        result = await self.session.execute(
            select(Task).where(Task.id == task_id, Task.deleted_at.is_(None))
        )
        return result.scalar_one_or_none()

    async def get_with_relations(self, task_id: uuid.UUID) -> Task | None:
        """Load a task WITH assignee, creator, and comments (no lazy loading)."""
        result = await self.session.execute(
            select(Task)
            .where(Task.id == task_id, Task.deleted_at.is_(None))
            .options(
                selectinload(Task.assignee),
                selectinload(Task.created_by),
                selectinload(Task.comments),
            )
        )
        return result.scalar_one_or_none()

    def _apply_filters(self, stmt: Select, project_id: uuid.UUID, filters: TaskFilters) -> Select:
        """Attach WHERE clauses shared by the page + count queries."""
        stmt = stmt.where(Task.project_id == project_id, Task.deleted_at.is_(None))
        if filters.status is not None:
            stmt = stmt.where(Task.status == filters.status)
        if filters.priority is not None:
            stmt = stmt.where(Task.priority == filters.priority)
        if filters.assignee_id is not None:
            stmt = stmt.where(Task.assignee_id == filters.assignee_id)
        if filters.search:
            like = f"%{filters.search}%"
            stmt = stmt.where(or_(Task.title.ilike(like), Task.description.ilike(like)))
        return stmt

    async def list_for_project(
        self, project_id: uuid.UUID, filters: TaskFilters, *, limit: int, offset: int
    ) -> tuple[Sequence[Task], int]:
        # Base filtered query (no ordering/paging yet) so it can be reused for count.
        filtered = self._apply_filters(select(Task), project_id, filters)

        sort_col = _SORT_COLUMNS[filters.sort_by]
        order = sort_col.desc() if filters.descending else sort_col.asc()
        page_stmt = filtered.order_by(order).limit(limit).offset(offset)
        rows = (await self.session.execute(page_stmt)).scalars().all()

        count_stmt = select(func.count()).select_from(filtered.subquery())
        total = (await self.session.execute(count_stmt)).scalar_one()
        return rows, total

    async def count_by_status(self, project_id: uuid.UUID) -> dict[str, int]:
        """Aggregate used by the (cached) project dashboard."""
        stmt = (
            select(Task.status, func.count())
            .where(Task.project_id == project_id, Task.deleted_at.is_(None))
            .group_by(Task.status)
        )
        rows = (await self.session.execute(stmt)).all()
        return {status.value: count for status, count in rows}

    def add(self, task: Task) -> None:
        self.session.add(task)

    async def delete(self, task: Task) -> None:
        await self.session.delete(task)
