"""Alembic migration environment — **async-aware**.

Alembic itself is synchronous, but our engine is async (asyncpg). The bridge is
``connection.run_sync(...)``: we open an async connection and hand a sync
callable to Alembic to run against it.

Key choices:

* The DB URL and target metadata come from the app (``get_settings()`` and
  ``app.db.registry.Base``) so migrations and the app never disagree.
* ``compare_type=True`` makes autogenerate notice column type changes.
* ``render_as_batch=False`` — we target Postgres which supports proper ALTERs
  (batch mode is only needed for SQLite).
"""

from __future__ import annotations

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.ext.asyncio import async_engine_from_config
from sqlalchemy.pool import NullPool

from app.core.config import get_settings

# Importing the registry registers every model on Base.metadata (needed for
# autogenerate to "see" the full schema).
from app.db.registry import Base

# Alembic Config object (reads alembic.ini).
config = context.config

# Inject the runtime database URL from application settings.
config.set_main_option("sqlalchemy.url", get_settings().database_url)

# Configure Python logging from the ini file.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# The metadata autogenerate diffs against.
target_metadata = Base.metadata


def do_run_migrations(connection) -> None:  # type: ignore[no-untyped-def]
    """Configure the migration context on an open connection and run it."""
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    """Create an async engine, open a connection, and run migrations through it."""
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=NullPool,  # short-lived; no pool needed for a migration run
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_offline() -> None:
    """Emit SQL without a DB connection (``alembic upgrade --sql``)."""
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
