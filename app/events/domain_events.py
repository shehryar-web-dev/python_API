"""Domain events + a single ``dispatch`` fan-out point.

This is a lightweight take on the **observer / outbox** idea. Instead of a service
directly calling "send email" and "broadcast websocket" (tightly coupling it to
those subsystems), it emits a *domain event* describing what happened. ``dispatch``
then fans that event out to the interested subsystems:

* **Real-time** — every event is published to Redis pub/sub so subscribed
  WebSocket clients get a live update.
* **Background jobs** — specific events trigger Celery tasks (e.g. a task being
  assigned sends an email).

The service stays ignorant of *how* notifications happen; new reactions can be
added here without touching business logic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.core.logging import get_logger
from app.realtime.pubsub import publish_event

log = get_logger(__name__)


@dataclass
class DomainEvent:
    """Base event. ``room`` is the project id (the WebSocket room key)."""

    type: str
    room: str
    data: dict[str, Any] = field(default_factory=dict)

    def to_payload(self) -> dict[str, Any]:
        return {"type": self.type, "room": self.room, "data": self.data}


@dataclass
class TaskCreated(DomainEvent):
    pass


@dataclass
class TaskUpdated(DomainEvent):
    pass


@dataclass
class TaskDeleted(DomainEvent):
    pass


@dataclass
class TaskAssigned(DomainEvent):
    # Extra context needed to send the assignment email.
    assignee_email: str = ""
    task_title: str = ""
    project_name: str = ""


@dataclass
class CommentAdded(DomainEvent):
    pass


async def dispatch(event: DomainEvent) -> None:
    """Fan an event out to all interested subsystems.

    Kept resilient: a failure notifying one subsystem is logged but does not
    propagate, so a websocket hiccup can't fail the user's write.
    """
    # 1) Real-time broadcast (across all workers via Redis).
    try:
        await publish_event(event.to_payload())
    except Exception:  # noqa: BLE001
        log.exception("event_publish_failed", type=event.type)

    # 2) Background side effects for specific event types.
    if isinstance(event, TaskAssigned) and event.assignee_email:
        # Imported lazily so the web process doesn't import task code at startup.
        from app.worker.tasks.email import send_assignment_email

        # ``.delay`` enqueues the task to Redis and returns immediately.
        send_assignment_email.delay(
            to_email=event.assignee_email,
            task_title=event.task_title,
            project_name=event.project_name,
        )
