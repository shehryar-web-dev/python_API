"""Project + Membership ORM models.

Demonstrates:

* A one-to-many (Project -> Tasks) and a **many-to-many with attributes**
  (User <-> Project via ``Membership``, where the extra attribute is ``role``).
  ``Membership`` is an *association object* (not a bare association table) because
  it carries data (the role) beyond the two foreign keys.
* An **enum column** (``ProjectRole``) that becomes a native Postgres enum type.
* A **composite unique constraint** so a user can't join the same project twice.
* **Soft delete** on projects (``deleted_at``).
"""

from __future__ import annotations

import uuid
from enum import Enum
from typing import TYPE_CHECKING

from sqlalchemy import Enum as SAEnum
from sqlalchemy import ForeignKey, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.modules.tasks.models import Task
    from app.modules.users.models import User


class ProjectRole(str, Enum):
    """A member's role within a single project (drives RBAC in ``permissions.py``).

    Order matters for the privilege comparison in ``permissions.role_at_least``:
    OWNER > ADMIN > MEMBER.
    """

    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"


class Project(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "projects"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Denormalised convenience pointer to the creator/owner. The authoritative
    # role data lives in Membership, but owner_id makes "who created this" trivial.
    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    memberships: Mapped[list[Membership]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    tasks: Mapped[list[Task]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Project {self.name}>"


class Membership(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "memberships"
    __table_args__ = (
        # A user may belong to a project only once.
        UniqueConstraint("project_id", "user_id", name="uq_membership_project_user"),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[ProjectRole] = mapped_column(
        # `values_callable` makes SQLAlchemy persist the enum *value* ("owner")
        # rather than its *name* ("OWNER") — matching the Postgres enum type our
        # migration created. Without this, inserts fail with "invalid input value".
        SAEnum(ProjectRole, name="project_role", values_callable=lambda e: [m.value for m in e]),
        default=ProjectRole.MEMBER,
        nullable=False,
    )

    project: Mapped[Project] = relationship(back_populates="memberships")
    user: Mapped[User] = relationship(back_populates="memberships")

    def __repr__(self) -> str:
        return f"<Membership user={self.user_id} project={self.project_id} role={self.role}>"
