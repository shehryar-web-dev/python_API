"""Comment data access."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.comments.models import Comment


class CommentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, comment_id: uuid.UUID) -> Comment | None:
        return await self.session.get(Comment, comment_id)

    async def list_for_task(
        self, task_id: uuid.UUID, *, limit: int, offset: int
    ) -> tuple[Sequence[Comment], int]:
        base = select(Comment).where(Comment.task_id == task_id)
        page_stmt = base.order_by(Comment.created_at.asc()).limit(limit).offset(offset)
        rows = (await self.session.execute(page_stmt)).scalars().all()

        count_stmt = select(func.count()).select_from(base.subquery())
        total = (await self.session.execute(count_stmt)).scalar_one()
        return rows, total

    def add(self, comment: Comment) -> None:
        self.session.add(comment)

    async def delete(self, comment: Comment) -> None:
        await self.session.delete(comment)
