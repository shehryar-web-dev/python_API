"""User ORM model.

Demonstrates: a declarative model built from mixins, a unique indexed column,
and the "one side" of several relationships (a user has many memberships,
assigned tasks, comments, and refresh tokens).

Note the ``TYPE_CHECKING`` imports + string-based ``relationship`` targets: this
avoids runtime circular imports between modules while still giving the type
checker real types for the related collections.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:  # imported only for type hints -> no circular import at runtime
    from app.modules.auth.models import RefreshToken
    from app.modules.comments.models import Comment
    from app.modules.projects.models import Membership
    from app.modules.tasks.models import Task


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"

    # `index=True` + `unique=True` -> a unique index; email is our login handle.
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True, nullable=False)
    # We NEVER store the plaintext password — only the Argon2 hash.
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    # Deactivated users keep their data but cannot authenticate.
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Superusers bypass project-level RBAC (platform admins).
    is_superuser: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # --- Relationships (all lazy by default; repositories eager-load explicitly) ---
    memberships: Mapped[list[Membership]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    assigned_tasks: Mapped[list[Task]] = relationship(
        back_populates="assignee", foreign_keys="Task.assignee_id"
    )
    comments: Mapped[list[Comment]] = relationship(
        back_populates="author", cascade="all, delete-orphan"
    )
    refresh_tokens: Mapped[list[RefreshToken]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:  # helpful in logs/debugger
        return f"<User {self.email}>"
