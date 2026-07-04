"""Shared pytest fixtures.

Design decisions (see ``docs/testing.md`` for the full rationale):

* **Real Postgres, rolled back per test.** Each test opens a connection, begins an
  outer transaction, and runs the session in ``join_transaction_mode="create_savepoint"``
  so the app's ``commit()`` calls become savepoints. At the end we roll back the
  outer transaction — every test starts from a clean slate, fast, with real DB
  fidelity. (Requires the schema to exist: ``make test`` runs migrations first.)
* **Fake Redis.** ``fakeredis`` replaces the real client so caching/pub-sub tests
  are deterministic and need no Redis server.
* **In-process ASGI client.** ``httpx.ASGITransport`` drives the app without a
  network socket. We override the ``get_db``/``get_redis`` dependencies so requests
  use the test session + fake Redis.

The DB URL comes from ``settings.database_url`` — inside the compose network that
resolves to the ``db`` service, which is why tests are run with ``make test``
(i.e. ``docker compose run --rm api pytest``).
"""

from __future__ import annotations

from collections.abc import AsyncGenerator, Callable

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

import app.db.registry  # noqa: F401  (register all ORM models before any query)
from app.core.config import get_settings
from app.core.security import create_access_token
from app.modules.users.models import User

settings = get_settings()


# --- Database: one rolled-back transaction per test -------------------------
@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    connection = await engine.connect()
    transaction = await connection.begin()
    # `create_savepoint` makes the session's commits nest inside our outer
    # transaction, which we roll back below — perfect per-test isolation.
    maker = async_sessionmaker(
        bind=connection,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    session = maker()
    try:
        yield session
    finally:
        await session.close()
        await transaction.rollback()
        await connection.close()
        await engine.dispose()


# --- Fake Redis (patched everywhere the real client is referenced) ----------
@pytest.fixture
async def fake_redis(monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    import fakeredis.aioredis

    client = fakeredis.aioredis.FakeRedis(decode_responses=True)
    # These modules did `from app.cache.client import redis_client`, binding the
    # name at import time — so we patch each binding, not just the source.
    monkeypatch.setattr("app.cache.client.redis_client", client)
    monkeypatch.setattr("app.cache.decorators.redis_client", client)
    monkeypatch.setattr("app.realtime.pubsub.redis_client", client)
    yield client
    await client.aclose()


# --- In-process HTTP client with overridden dependencies --------------------
@pytest.fixture
async def client(
    db_session: AsyncSession, fake_redis
) -> AsyncGenerator[httpx.AsyncClient, None]:
    from app.cache.client import get_redis
    from app.core.rate_limit import limiter
    from app.db.session import get_db
    from app.main import app

    # Rate limiting would otherwise reach for a real Redis; disable it in tests.
    limiter.enabled = False

    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_redis] = lambda: fake_redis

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c

    app.dependency_overrides.clear()


# --- Convenience factories ---------------------------------------------------
@pytest.fixture
def make_user(db_session: AsyncSession) -> Callable:
    """Return an async factory that creates a persisted user."""
    from app.modules.users.schemas import UserCreate
    from app.modules.users.service import UserService

    _counter = {"n": 0}

    async def _make(
        email: str | None = None,
        password: str = "password123",
        full_name: str = "Test User",
        is_superuser: bool = False,
    ) -> User:
        _counter["n"] += 1
        email = email or f"user{_counter['n']}@example.com"
        return await UserService(db_session).create(
            UserCreate(email=email, password=password, full_name=full_name),
            is_superuser=is_superuser,
        )

    return _make


@pytest.fixture
def auth_headers() -> Callable[[User], dict[str, str]]:
    """Return a helper building an ``Authorization`` header for a user.

    Uses ``create_access_token`` directly so tests don't have to go through the
    (rate-limited) login endpoint just to authenticate a request.
    """

    def _headers(user: User) -> dict[str, str]:
        token, _, _ = create_access_token(str(user.id), extra_claims={"email": user.email})
        return {"Authorization": f"Bearer {token}"}

    return _headers


API = settings.api_v1_prefix  # convenience for building URLs in tests
