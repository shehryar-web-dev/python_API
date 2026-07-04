"""Bridge for running async DB code inside synchronous Celery tasks.

The problem (a classic async gotcha):
    Celery task functions are synchronous, but our data access is async
    (asyncpg). We can't ``await`` in a sync function, and we must NOT reuse the
    web app's async engine — its pooled connections are bound to the web
    process's event loop, and asyncpg connections cannot cross event loops.

The solution:
    For each task run, spin up a **fresh** event loop (``asyncio.run``) and a
    **worker-local** engine using ``NullPool`` (no connection pooling, so nothing
    is cached across loops). We dispose it when done. This is a little heavier per
    task, but it is correct and simple — the right trade-off for background work.

Usage in a task::

    @celery_app.task
    def my_task(x):
        return run_with_session(lambda s: _do_async_work(s, x))
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import TypeVar

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings

T = TypeVar("T")


async def _run_with_session(work: Callable[[AsyncSession], Awaitable[T]]) -> T:
    """Create a throwaway engine + session, run ``work``, dispose everything."""
    settings = get_settings()
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    try:
        async with session_factory() as session:
            return await work(session)
    finally:
        await engine.dispose()


def run_with_session(work: Callable[[AsyncSession], Awaitable[T]]) -> T:
    """Synchronously run an async unit of work that needs a DB session.

    Called from inside a (sync) Celery task. Owns its own event loop for the
    duration of the task.
    """
    return asyncio.run(_run_with_session(work))


def run_async(coro: Awaitable[T]) -> T:
    """Run a bare coroutine to completion from sync code (no DB session)."""
    return asyncio.run(coro)  # type: ignore[arg-type]
