"""Declarative base + shared column mixins.

Two teaching points live here:

1. **A metadata naming convention.** Databases auto-name constraints/indexes
   inconsistently, which makes Alembic autogenerate produce noisy, unstable
   migrations. Fixing a naming convention up front means every index/FK/unique
   constraint has a deterministic name — migrations stay clean and reviewable.

2. **Reusable mixins.** ``UUIDPrimaryKeyMixin`` and ``TimestampMixin`` give every
   table a UUID primary key and audit timestamps (``created_at``/``updated_at``)
   without repeating the columns. ``SoftDeleteMixin`` adds ``deleted_at`` so rows
   can be logically deleted (and later purged by a scheduled job) — a common
   production requirement.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, MetaData, Uuid, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Deterministic names for constraints/indexes. `%(...)s` tokens are filled by
# SQLAlchemy from the column/table/constraint being generated.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """The declarative base all ORM models inherit from.

    Its ``metadata`` (with the naming convention) is what Alembic imports to
    autogenerate migrations — so every model must be importable before autogen.
    """

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class UUIDPrimaryKeyMixin:
    """Adds a UUID ``id`` primary key generated in Python (portable across DBs)."""

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )


class TimestampMixin:
    """Adds ``created_at`` / ``updated_at`` audit columns maintained by the DB.

    Using ``server_default=func.now()`` and ``onupdate`` means the database sets
    these — correct even if a row is modified outside the app.
    """

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class SoftDeleteMixin:
    """Adds a nullable ``deleted_at``. A non-null value marks the row deleted.

    Repositories filter out soft-deleted rows by default; a Celery beat job purges
    old ones (see ``app.worker.tasks.maintenance``).
    """

    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=None,
    )
