# Testing

Run the suite (inside the stack, so it can reach Postgres + Redis):

```bash
make test        # docker compose run --rm api pytest
```

Layout:

```
tests/
  unit/         pure logic — no I/O (security, pagination, permissions)
  integration/  real DB + in-process HTTP client (auth, projects, tasks, caching, ws)
  worker/       background-task logic
  conftest.py   the fixtures that make it all isolated
  factories.py  small async data builders
```

## Isolation: one rolled-back transaction per test

The core fixture (`conftest.py::db_session`):

1. opens a connection and begins an **outer transaction**,
2. binds an `AsyncSession` with `join_transaction_mode="create_savepoint"`, so the
   app's `commit()` calls become **savepoints** inside that outer transaction,
3. at teardown, **rolls back** the outer transaction.

Result: every test starts from a clean database, tests can call the real
`commit()` paths, and nothing persists between tests — fast *and* isolated, with
real Postgres fidelity (enum types, constraints, concurrency behave like prod).

> This needs the schema to already exist. `make test` runs migrations first
> (the api container's entrypoint applies `alembic upgrade head`).

## Async testing

* `asyncio_mode = "auto"` (in `pyproject.toml`) lets us write `async def test_...`
  without decorating every test/fixture.
* The **in-process HTTP client** uses `httpx.ASGITransport` — requests hit the app
  directly, no network socket. `get_db`/`get_redis` are overridden so requests use
  the test session and `fakeredis`.
* Authentication in tests uses `create_access_token` directly (via the
  `auth_headers` fixture) so we don't go through the rate-limited login endpoint
  just to authenticate a request.

## Fake Redis

`fakeredis` replaces the real client everywhere it's referenced (the fixture
patches each module binding, because they imported the client by name). Caching
and rate-limit code therefore runs unmodified against an in-memory Redis — the
caching test asserts a real hit/miss/invalidate cycle.

## What each layer covers

* **unit** — Argon2 hashing, JWT encode/decode/expiry/type checks, pagination math,
  RBAC role comparison.
* **integration** — the full auth lifecycle (register → login → refresh rotation →
  logout), project CRUD + RBAC (member vs admin vs owner, non-member 404), task
  CRUD + filtering + assignment + optimistic-concurrency conflict, and the
  cache-aside dashboard hit/invalidate cycle, plus WebSocket auth rejection.
* **worker** — the email task receipt, and the report/maintenance *logic* tested by
  calling their inner async functions directly against the test session.

## Coverage

`pytest` runs with `--cov=app`. See `pyproject.toml` for the config; `app/main.py`
and migrations are excluded from the coverage target as thin glue.
