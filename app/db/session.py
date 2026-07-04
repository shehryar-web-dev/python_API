"""Async engine, session factory, and the ``get_db`` FastAPI dependency.

This is the async database backbone. The key rules (see ``docs/architecture.md``
and the async-gotchas in the plan):

* **One engine per process.** The engine owns a connection pool; it is created
  once and disposed on shutdown (lifespan in ``app.main``).
* **One ``AsyncSession`` per request.** ``get_db`` yields a fresh session and
  guarantees it is closed. Sessions are *not* safe to share across concurrent
  tasks — never stash one on a global.
* **``expire_on_commit=False``.** After a commit SQLAlchemy would normally expire
  loaded attributes, and the next access triggers a lazy reload — which explodes
  in async code. Disabling it lets us safely read attributes post-commit (we
  eager-load everything we need in the repository layer).
"""

from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings

settings = get_settings()

# The async engine + its connection pool. `pool_pre_ping` transparently checks a
# connection is alive before handing it out (avoids "server closed the connection"
# after idle periods). `echo` mirrors SQL to the log when DEBUG is on — great for
# learning what the ORM actually emits.
engine: AsyncEngine = create_async_engine(
    settings.database_url,
    echo=settings.debug,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
    pool_recycle=1800,  # recycle connections every 30 min
)

# A factory that produces AsyncSession objects bound to the engine.
SessionFactory = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding a request-scoped ``AsyncSession``.

    The ``async with`` block guarantees the session (and its connection) are
    returned to the pool even if the handler raises. We do NOT auto-commit here:
    services own transaction boundaries explicitly (unit of work), which makes
    the commit points obvious and testable.
    """
    async with SessionFactory() as session:
        yield session


async def dispose_engine() -> None:
    """Close all pooled connections. Called on application shutdown."""
    await engine.dispose()


# Import the model registry so that ANY entrypoint touching the DB (web app,
# scripts) has every ORM model registered. This is required for SQLAlchemy to
# resolve cross-module string relationships (e.g. User -> "Comment") at mapper
# configuration time. Placed at the end to avoid import-order surprises.
from app.db import registry as _registry  # noqa: E402,F401
