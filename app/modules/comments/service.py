"""Comment business logic."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError, PermissionDeniedError
from app.events.domain_events import CommentAdded, dispatch
from app.modules.comments.models import Comment
from app.modules.comments.repository import CommentRepository
from app.modules.tasks.models import Task
from app.modules.users.models import User


class CommentService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = CommentRepository(session)

    async def list_for_task(
        self, task_id: uuid.UUID, *, limit: int, offset: int
    ) -> tuple[Sequence[Comment], int]:
        return await self.repo.list_for_task(task_id, limit=limit, offset=offset)

    async def create(self, task: Task, author: User, body: str) -> Comment:
        comment = Comment(task_id=task.id, author_id=author.id, body=body)
        self.repo.add(comment)
        await self.session.commit()
        await self.session.refresh(comment)
        await dispatch(
            CommentAdded(
                type="comment.added",
                room=str(task.project_id),
                data={"task_id": str(task.id), "comment_id": str(comment.id)},
            )
        )
        return comment

    async def delete(self, comment_id: uuid.UUID, current_user: User) -> None:
        comment = await self.repo.get(comment_id)
        if comment is None:
            raise NotFoundError("Comment not found.")
        # Only the author (or a superuser) may delete a comment.
        if comment.author_id != current_user.id and not current_user.is_superuser:
            raise PermissionDeniedError("You can only delete your own comments.")
        await self.repo.delete(comment)
        await self.session.commit()
