"""Project + membership data access.

Highlights the **N+1 avoidance** lesson: ``list_for_user`` eager-loads via a join
and ``get_members`` uses ``selectinload`` so we never trigger a lazy load per row.
Soft-deleted projects (``deleted_at IS NOT NULL``) are filtered out everywhere by
default.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.projects.models import Membership, Project


class ProjectRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # --- projects ------------------------------------------------------------
    async def get(self, project_id: uuid.UUID) -> Project | None:
        result = await self.session.execute(
            select(Project).where(Project.id == project_id, Project.deleted_at.is_(None))
        )
        return result.scalar_one_or_none()

    async def list_for_user(
        self, user_id: uuid.UUID, *, limit: int, offset: int
    ) -> tuple[Sequence[Project], int]:
        """Projects the user is a member of (via a join on memberships)."""
        base = (
            select(Project)
            .join(Membership, Membership.project_id == Project.id)
            .where(Membership.user_id == user_id, Project.deleted_at.is_(None))
        )
        page_stmt = base.order_by(Project.created_at.desc()).limit(limit).offset(offset)
        rows = (await self.session.execute(page_stmt)).scalars().all()

        count_stmt = select(func.count()).select_from(base.subquery())
        total = (await self.session.execute(count_stmt)).scalar_one()
        return rows, total

    def add(self, project: Project) -> None:
        self.session.add(project)

    # --- memberships ---------------------------------------------------------
    async def get_membership(
        self, project_id: uuid.UUID, user_id: uuid.UUID
    ) -> Membership | None:
        result = await self.session.execute(
            select(Membership).where(
                Membership.project_id == project_id, Membership.user_id == user_id
            )
        )
        return result.scalar_one_or_none()

    async def get_members(self, project_id: uuid.UUID) -> Sequence[Membership]:
        """All memberships of a project WITH their user loaded (no N+1)."""
        result = await self.session.execute(
            select(Membership)
            .where(Membership.project_id == project_id)
            .options(selectinload(Membership.user))  # eager-load user in one extra query
            .order_by(Membership.created_at.asc())
        )
        return result.scalars().all()

    def add_membership(self, membership: Membership) -> None:
        self.session.add(membership)

    async def delete_membership(self, membership: Membership) -> None:
        await self.session.delete(membership)
