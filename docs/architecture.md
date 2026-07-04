# Architecture

## The shape: a modular monolith

One deployable application, internally split into **cross-cutting infrastructure**
and **business domains**. This gives most of the clarity of microservices
(clear boundaries, testable units) without the operational cost (network calls,
distributed transactions, many deployments) — the right default until scale
forces a split.

```
app/
  core/       config, security, logging, errors, middleware, rate-limit, pagination
  db/         async engine + session, declarative base + mixins
  cache/      redis client + cache-aside helpers
  realtime/   websocket manager + redis pub/sub bridge
  worker/     celery app + tasks + async bridge
  events/     domain events (fan-out)
  api/        dependency injection + versioned router aggregation
  modules/    users · auth · projects · tasks · comments  (the business domains)
  health/     liveness + readiness probes
```

## The layers (and why they're separate)

For every domain: **router → service → repository → model**, with **schemas** as
the API contract.

| Layer | Knows about | Must NOT |
|---|---|---|
| `router` | HTTP, schemas, dependencies | contain business logic or SQL |
| `schemas` | request/response shapes | expose ORM objects or secrets |
| `service` | business rules, transactions, events | build SQL queries or import FastAPI |
| `repository` | SQLAlchemy queries | contain business rules |
| `model` | table structure | leak to the API |

**Why bother?**

* **Testability** — services are plain async classes; you can test rules without a
  web server, and swap a fake repository to test without a DB.
* **Change isolation** — a query optimization touches only the repository; a new
  business rule touches only the service; an API field rename touches only schemas.
* **Readability** — each file has one job and stays small enough to hold in your head.

The separation of **schemas from models** specifically prevents two classic bugs:
*over-posting* (a client setting `is_superuser` via the create body) and *leaking*
(returning the password hash). Input and output shapes are declared explicitly.

## Data model

```
User 1───* Membership *───1 Project 1───* Task 1───* Comment
                                   │            │
                                   └─ owner_id ──┘ (assignee_id / created_by_id → User)
```

* **Membership** is an *association object* (not a bare join table) because it
  carries a `role` (owner/admin/member) — the basis of project RBAC.
* **Task** has two FKs to `users` (assignee + creator), a `version` column for
  optimistic concurrency, and `deleted_at` for soft deletes.

## Cross-cutting patterns

* **Unit of work** — a request gets one `AsyncSession` (`get_db`); services decide
  the commit points. One logical change = one commit.
* **Domain events** — services emit events (`app/events`) instead of calling the
  email/websocket subsystems directly, keeping business logic decoupled from
  side effects.
* **N+1 avoidance** — relationships are loaded explicitly with `selectinload` in
  the repository. In async SQLAlchemy, lazy loading outside the session raises —
  so eager loading is both a performance rule *and* a correctness rule.

## Trade-offs deliberately left simple

* **Offset pagination** (not keyset/cursor) — easier to learn; degrades on very
  large offsets. See `app/core/pagination.py`.
* **ILIKE search** (not Postgres `tsvector` full-text) — portable and simple; a
  production upgrade would add a `tsvector` column + GIN index.
* **In-request event dispatch** (not a durable outbox table) — a true outbox would
  survive a crash between commit and publish; noted where it matters.
