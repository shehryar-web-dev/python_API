"""User data-access layer (the *repository*).

The repository is the ONLY layer that constructs SQLAlchemy queries. Services
call these methods and never touch ``select()`` themselves. Benefits:

* Query logic lives in one place (easy to optimise, e.g. add eager loading).
* Services become trivially unit-testable with a fake repository.
* Swapping the persistence technology would touch only this layer.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.users.models import User


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, user_id: uuid.UUID) -> User | None:
        return await self.session.get(User, user_id)

    async def get_by_email(self, email: str) -> User | None:
        result = await self.session.execute(select(User).where(User.email == email))
        return result.scalar_one_or_none()

    async def list(
        self, *, limit: int, offset: int, search: str | None = None
    ) -> tuple[Sequence[User], int]:
        """Return a page of users plus the total count matching the filter.

        We run two queries: one for the page slice, one for the count. Both share
        the same WHERE clause so the total reflects the filter, not the whole table.
        """
        conditions = []
        if search:
            like = f"%{search}%"
            conditions.append(or_(User.email.ilike(like), User.full_name.ilike(like)))

        base = select(User)
        if conditions:
            base = base.where(*conditions)

        # Page of results, newest first.
        page_stmt = base.order_by(User.created_at.desc()).limit(limit).offset(offset)
        rows = (await self.session.execute(page_stmt)).scalars().all()

        # Total count for pagination metadata.
        count_stmt = select(func.count()).select_from(base.subquery())
        total = (await self.session.execute(count_stmt)).scalar_one()

        return rows, total

    def add(self, user: User) -> None:
        """Stage a new user for insertion (flush/commit happens in the service)."""
        self.session.add(user)
