# Background Jobs (Celery)

Slow or flaky work (sending email, generating reports, periodic cleanup) must not
happen inside a web request — it would block the event loop and make the user
wait. We offload it to **Celery** workers (`app/worker/`).

## The pieces

| Process | Role | Command |
|---|---|---|
| `worker` | executes tasks | `celery -A app.worker.celery_app.celery_app worker` |
| `beat` | schedules periodic tasks | `celery -A ... beat` |
| `flower` | monitoring dashboard | `celery -A ... flower` (→ :5555) |

The web app only **enqueues** a message to Redis (the broker) and returns
immediately; a worker pulls and runs it out-of-band.

```
request → service emits event → .delay() enqueues to Redis → worker executes
```

Tasks:
* `tasks/email.py` — send an email when a task is assigned (with retries).
* `tasks/reports.py` — aggregate a project report (touches the DB).
* `tasks/maintenance.py` — nightly (`beat`) purge of expired tokens + old
  soft-deletes.

## The async gotcha: Celery is not async-native

Celery task functions are **synchronous**, but our data access is async (asyncpg).
Two rules:

1. You can't `await` in a sync task.
2. You must **not** reuse the web app's async engine — its pooled connections are
   bound to the web process's event loop, and asyncpg connections can't cross
   event loops.

### The bridge (`app/worker/async_bridge.py`)

For each task run, we spin up a **fresh** event loop (`asyncio.run`) and a
**worker-local** engine using `NullPool` (nothing cached across loops), then
dispose it:

```python
def run_with_session(work):
    return asyncio.run(_run_with_session(work))   # own loop + own engine per task
```

It's a little heavier per task, but it's correct and simple — the right trade-off
for background work.

## Reliability settings (`celery_app.py`)

* `task_acks_late=True` + `task_reject_on_worker_lost=True` — a task is
  acknowledged only after it finishes, so a crashed worker's task is redelivered
  rather than silently lost.
* JSON serialization only — never `pickle` untrusted messages.
* `result_expires=3600` — keep results an hour for inspection in Flower.

## See it work

Seed data, log in, assign a task to a user, then watch **Flower** (:5555): the
`send_assignment_email` task appears and succeeds. The email itself is logged
(no real SMTP in this learning project) — swapping in real delivery is a localized
change to `email._deliver`.
