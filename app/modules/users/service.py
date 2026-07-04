"""User business logic (the *service* layer).

Services own:
* business rules (e.g. "email must be unique"),
* transaction boundaries (``commit``/``rollback``),
* orchestration across repositories.

They are framework-agnostic: no FastAPI types leak in. Errors are raised as
``AppError`` subclasses, which the web layer maps to HTTP responses.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.core.security import hash_password
from app.modules.users.models import User
from app.modules.users.repository import UserRepository
from app.modules.users.schemas import UserCreate, UserUpdate


class UserService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = UserRepository(session)

    async def get(self, user_id: uuid.UUID) -> User:
        user = await self.repo.get(user_id)
        if user is None:
            raise NotFoundError("User not found.")
        return user

    async def list(
        self, *, limit: int, offset: int, search: str | None = None
    ) -> tuple[Sequence[User], int]:
        return await self.repo.list(limit=limit, offset=offset, search=search)

    async def create(self, data: UserCreate, *, is_superuser: bool = False) -> User:
        # Business rule: emails are unique. Check first for a clean 409 rather
        # than relying solely on the DB constraint (which we still keep as a
        # backstop against races).
        if await self.repo.get_by_email(data.email):
            raise ConflictError("A user with this email already exists.")

        user = User(
            email=data.email,
            hashed_password=hash_password(data.password),
            full_name=data.full_name,
            is_superuser=is_superuser,
        )
        self.repo.add(user)
        await self.session.commit()
        await self.session.refresh(user)
        return user

    async def update(self, user: User, data: UserUpdate) -> User:
        if data.full_name is not None:
            user.full_name = data.full_name
        if data.password is not None:
            user.hashed_password = hash_password(data.password)
        await self.session.commit()
        await self.session.refresh(user)
        return user
