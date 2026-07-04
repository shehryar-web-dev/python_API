"""Email-sending background tasks.

For a learning project we don't ship a real SMTP integration; the task *logs* the
email it would send. Swapping in real delivery (aiosmtplib to MailHog, SES, etc.)
is a localized change to ``_deliver`` — the enqueue side stays identical.

The important lesson: **the web request returns immediately** after enqueuing;
the (potentially slow, flaky) email send happens out-of-band with automatic
retries.
"""

from __future__ import annotations

from app.core.config import get_settings
from app.core.logging import get_logger
from app.worker.celery_app import celery_app

log = get_logger(__name__)


@celery_app.task(
    name="app.worker.tasks.email.send_assignment_email",
    bind=True,
    max_retries=3,
    default_retry_delay=10,  # seconds between retries
)
def send_assignment_email(self, *, to_email: str, task_title: str, project_name: str) -> dict:  # type: ignore[no-untyped-def]
    """Notify a user that a task was assigned to them.

    ``bind=True`` gives us ``self`` so we can call ``self.retry(...)`` on transient
    failures. Here delivery can't really fail, but the structure shows the pattern.
    """
    settings = get_settings()
    try:
        _deliver(
            sender=settings.email_from,
            to=to_email,
            subject=f"You were assigned: {task_title}",
            body=f"You have been assigned a task in project '{project_name}': {task_title}.",
        )
    except Exception as exc:  # noqa: BLE001 - demonstrate retry on transient errors
        raise self.retry(exc=exc) from exc
    return {"delivered_to": to_email, "task_title": task_title}


def _deliver(*, sender: str, to: str, subject: str, body: str) -> None:
    """Stand-in for real email delivery — logs the message."""
    log.info("email_sent", sender=sender, to=to, subject=subject, body=body)
