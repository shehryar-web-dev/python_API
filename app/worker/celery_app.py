"""Celery application: the background job engine.

Celery runs in **separate worker processes** from the web app. The web app only
*enqueues* messages (to Redis, our broker); workers pull and execute them. This
decoupling is why slow work (emails, reports, cleanup) must never run inline in a
request — it would block the event loop and the user.

Two process types run against this app (see docker-compose):
* ``celery worker`` — executes tasks.
* ``celery beat``   — a scheduler that periodically enqueues the maintenance task.

Note: Celery itself is **not** async-native. Tasks are plain sync functions. When
a task needs the database we bridge to async via ``app.worker.async_bridge``,
using *worker-local* resources (never the web app's engine/event loop).
"""

from __future__ import annotations

from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings

# Register every ORM model in the worker process too, so tasks that query the DB
# can resolve cross-module relationships (e.g. Task -> "Comment").
from app.db import registry as _registry  # noqa: F401

settings = get_settings()

celery_app = Celery(
    "taskman",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=[
        "app.worker.tasks.email",
        "app.worker.tasks.reports",
        "app.worker.tasks.maintenance",
    ],
)

celery_app.conf.update(
    # JSON is a safe, language-neutral serialization format (never pickle untrusted).
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    # Acknowledge a task only AFTER it finishes, so a crashed worker's task is
    # redelivered rather than lost.
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    # Keep results for an hour; plenty for demo/inspection via Flower.
    result_expires=3600,
)

# --- Scheduled (beat) tasks --------------------------------------------------
# `beat` enqueues these on a schedule. Here: purge expired tokens + old
# soft-deleted rows every night at 03:00 UTC.
celery_app.conf.beat_schedule = {
    "nightly-maintenance": {
        "task": "app.worker.tasks.maintenance.run_maintenance",
        "schedule": crontab(hour="3", minute="0"),
    },
}
