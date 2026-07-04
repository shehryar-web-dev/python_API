# TaskMan — a full-fledged FastAPI backend (learning project)

A complete, runnable **Task / Project Manager API** built to teach the modern
Python backend stack end-to-end. It's a *modular monolith*: one deployable app,
cleanly split into layers and domains, demonstrating each backend concept once,
in a realistic place, with generous comments and per-topic docs.

> **Why this exists:** rather than a dozen tiny tutorials, this is one coherent
> codebase where auth, the ORM, caching, background jobs, WebSockets, testing and
> containerization all fit together the way they do in production.

---

## Tech stack

| Concern | Choice |
|---|---|
| Web framework | **FastAPI** (async), Pydantic v2 |
| Database | **PostgreSQL** + SQLAlchemy 2.0 (async) + Alembic |
| Cache / broker / pub-sub | **Redis** |
| Background jobs | **Celery** (+ beat + Flower) |
| Realtime | **WebSockets** with Redis pub/sub fan-out |
| Auth | JWT access + refresh (rotation), Argon2, RBAC, rate limiting |
| Testing | pytest, httpx, per-test rollback isolation, fakeredis |
| Tooling | ruff, black, isort, mypy, pre-commit |
| Runtime | Docker + docker-compose |

---

## Quick start

You only need **Docker** (Desktop or Engine + Compose). No local Python required.

```bash
# 1. Configure (defaults work out of the box)
cp .env.example .env

# 2. Build + start the whole stack (api, db, redis, worker, beat, flower)
docker compose up --build        # or: make up

# 3. In another terminal, load demo data
docker compose run --rm api python -m scripts.seed     # or: make seed
```

Then open:

| URL | What |
|---|---|
| http://localhost:8000/docs | Interactive OpenAPI (Swagger UI) |
| http://localhost:8000/redoc | ReDoc API reference |
| http://localhost:8000/health/ready | Readiness (checks DB + Redis) |
| http://localhost:5555 | Flower — Celery task dashboard |

**Demo logins** (after seeding): `alice@example.com` / `password123` (owner +
superuser) and `bob@example.com` / `password123` (member).

### Try it in 30 seconds
In Swagger UI, call `POST /api/v1/auth/login` with the demo credentials, click
**Authorize**, paste the `access_token`, then create a project and some tasks.

---

## Common commands

With `make` (Git Bash / WSL on Windows), or the raw `docker compose` equivalents:

| Task | make | raw |
|---|---|---|
| Start stack | `make up` | `docker compose up --build` |
| Stop | `make down` | `docker compose down` |
| Reset DB volume | `make down-v` | `docker compose down -v` |
| Run migrations | `make migrate` | `docker compose run --rm api alembic upgrade head` |
| New migration | `make revision m="msg"` | `docker compose run --rm api alembic revision --autogenerate -m "msg"` |
| Seed demo data | `make seed` | `docker compose run --rm api python -m scripts.seed` |
| Run tests | `make test` | `docker compose run --rm api pytest` |
| Lint + type-check | `make lint` | `docker compose run --rm api sh -c "ruff check app tests && mypy app"` |
| Format | `make format` | `docker compose run --rm api sh -c "isort app tests && black app tests"` |

---

## Architecture at a glance

```
Request → Middleware (request-id, timing, security headers)
        → Router      (HTTP only: validate + shape)          app/modules/*/router.py
        → Service     (business logic, transactions, events)  app/modules/*/service.py
        → Repository  (all SQL / queries)                     app/modules/*/repository.py
        → Model       (ORM persistence)                       app/modules/*/models.py

Cross-cutting infra:  app/core (config, security, logging, errors, rate-limit, pagination)
                      app/db (engine + session), app/cache (redis), app/realtime (ws + pubsub),
                      app/worker (celery), app/events (domain events)
```

Each domain (`users`, `auth`, `projects`, `tasks`, `comments`) is a self-contained
package. See [docs/architecture.md](docs/architecture.md) for the layering rules
and *why* they exist.

---

## Concept index — where to look

Every important backend concept, mapped to the file that demonstrates it:

| Concept | File |
|---|---|
| App factory + lifespan (graceful shutdown) | [app/main.py](app/main.py) |
| Config / secrets (12-factor) | [app/core/config.py](app/core/config.py) |
| Async engine + `get_db` session | [app/db/session.py](app/db/session.py) |
| ORM models, relationships, mixins | [app/db/base.py](app/db/base.py), [app/modules/tasks/models.py](app/modules/tasks/models.py) |
| Migrations (async Alembic) | [migrations/env.py](migrations/env.py), [migrations/versions/0001_initial.py](migrations/versions/0001_initial.py) |
| Password hashing + JWT | [app/core/security.py](app/core/security.py) |
| Auth flow + refresh rotation | [app/modules/auth/service.py](app/modules/auth/service.py) |
| Dependency injection | [app/api/deps.py](app/api/deps.py) |
| RBAC / authorization | [app/modules/projects/permissions.py](app/modules/projects/permissions.py) |
| Pagination / filtering / sorting | [app/core/pagination.py](app/core/pagination.py), [app/modules/tasks/repository.py](app/modules/tasks/repository.py) |
| N+1 avoidance (eager loading) | [app/modules/tasks/repository.py](app/modules/tasks/repository.py) |
| Optimistic concurrency | [app/modules/tasks/models.py](app/modules/tasks/models.py), [app/modules/tasks/service.py](app/modules/tasks/service.py) |
| Caching + invalidation | [app/cache/decorators.py](app/cache/decorators.py), [app/modules/tasks/service.py](app/modules/tasks/service.py) |
| Rate limiting | [app/core/rate_limit.py](app/core/rate_limit.py) |
| Background jobs + scheduling | [app/worker/](app/worker/) |
| Async-in-Celery bridge | [app/worker/async_bridge.py](app/worker/async_bridge.py) |
| Domain events (decoupling) | [app/events/domain_events.py](app/events/domain_events.py) |
| WebSockets + pub/sub fan-out | [app/realtime/](app/realtime/) |
| Error handling (uniform JSON) | [app/core/exceptions.py](app/core/exceptions.py), [app/core/error_handlers.py](app/core/error_handlers.py) |
| Structured logging + request id | [app/core/logging.py](app/core/logging.py), [app/core/middleware.py](app/core/middleware.py) |
| Health checks (live/ready) | [app/health/router.py](app/health/router.py) |
| Testing (isolation, fixtures) | [tests/conftest.py](tests/conftest.py) |
| Containerization | [Dockerfile](Dockerfile), [docker-compose.yml](docker-compose.yml) |
| Seeding | [scripts/seed.py](scripts/seed.py) |

Deep-dive docs: [architecture](docs/architecture.md) ·
[auth](docs/auth.md) · [caching](docs/caching.md) ·
[background-jobs](docs/background-jobs.md) · [websockets](docs/websockets.md) ·
[testing](docs/testing.md).

---

## API surface (v1)

All under `/api/v1`. Auth is `Authorization: Bearer <access_token>`.

* `POST /auth/register` · `POST /auth/login` · `POST /auth/refresh` · `POST /auth/logout`
* `GET /users/me` · `PATCH /users/me` · `GET /users` · `GET /users/{id}`
* `GET/POST /projects` · `GET/PATCH/DELETE /projects/{id}`
* `GET/POST /projects/{id}/members` · `PATCH/DELETE /projects/{id}/members/{user_id}`
* `GET/POST /projects/{id}/tasks` · `GET /projects/{id}/tasks/dashboard`
* `GET/PATCH/DELETE /projects/{id}/tasks/{task_id}` · `.../assign` · `.../status`
* `GET/POST /projects/{id}/tasks/{task_id}/comments` · `DELETE .../comments/{id}`
* `WS /ws/projects/{id}?token=<access_token>` — live project events

---

## Notes

* This is a **learning** project: it favours clarity and breadth over squeezing
  out every last optimization. Places where a production system would go further
  (keyset pagination, Postgres full-text search, tracing) are called out in the
  code and docs.
* Secrets: never commit a real `.env`. Generate a strong `SECRET_KEY` for
  anything beyond local play: `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
