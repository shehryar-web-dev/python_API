"""Task ORM model — the richest entity in the domain.

Demonstrates:

* Two enum columns (``TaskStatus``, ``TaskPriority``).
* **Multiple foreign keys to the same table** (``assignee_id`` and
  ``created_by_id`` both reference ``users``), which is why the relationships must
  specify ``foreign_keys`` explicitly.
* An **optimistic-concurrency version column** (``version``) via SQLAlchemy's
  ``version_id_col`` — concurrent updates that raced on stale data raise
  ``StaleDataError`` instead of silently overwriting each other.
* Soft delete.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.modules.comments.models import Comment
    from app.modules.projects.models import Project
    from app.modules.users.models import User


class TaskStatus(str, Enum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    IN_REVIEW = "in_review"
    DONE = "done"


class TaskPriority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class Task(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "tasks"

    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # `values_callable` persists enum *values* ("todo") not names ("TODO"), to
    # match the Postgres enum types created by the migration.
    status: Mapped[TaskStatus] = mapped_column(
        SAEnum(TaskStatus, name="task_status", values_callable=lambda e: [m.value for m in e]),
        default=TaskStatus.TODO,
        nullable=False,
        index=True,
    )
    priority: Mapped[TaskPriority] = mapped_column(
        SAEnum(
            TaskPriority, name="task_priority", values_callable=lambda e: [m.value for m in e]
        ),
        default=TaskPriority.MEDIUM,
        nullable=False,
        index=True,
    )
    due_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Who the task is assigned to (nullable = unassigned).
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    # Who created it (never null; RESTRICT so a used creator can't be hard-deleted).
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    # Optimistic concurrency: SQLAlchemy increments this on each UPDATE and adds
    # `WHERE version = :old` — a racing writer that read a stale version fails.
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    project: Mapped[Project] = relationship(back_populates="tasks")
    assignee: Mapped[User | None] = relationship(
        back_populates="assigned_tasks", foreign_keys=[assignee_id]
    )
    created_by: Mapped[User] = relationship(foreign_keys=[created_by_id])
    comments: Mapped[list[Comment]] = relationship(
        back_populates="task", cascade="all, delete-orphan"
    )

    # Tells SQLAlchemy which column carries the optimistic-lock version.
    __mapper_args__ = {"version_id_col": version}

    def __repr__(self) -> str:
        return f"<Task {self.title!r} status={self.status}>"
