"""Structured logging with ``structlog``.

Why structured logs?
--------------------
Plain string logs are hard to search and aggregate. Structured logs emit each
event as a dict (rendered as JSON in prod) so a log aggregator can filter by
fields like ``request_id`` or ``user_id``. That is the difference between
"grep and pray" and actually querying your logs.

We bind a **request id** into a ``contextvar`` so every log line produced while
handling a request automatically carries that id — end-to-end correlation from
the HTTP layer down through services (see ``core.middleware``). The same id is
also propagated into Celery tasks and WebSocket handlers.
"""

from __future__ import annotations

import logging
import sys
from contextvars import ContextVar

import structlog

# A context variable holding the current request/correlation id. ContextVars are
# task-local: each async request gets its own value without threading it through
# every function signature.
request_id_ctx: ContextVar[str | None] = ContextVar("request_id", default=None)


def _add_request_id(
    _logger: structlog.types.WrappedLogger,
    _name: str,
    event_dict: structlog.types.EventDict,
) -> structlog.types.EventDict:
    """structlog processor: inject the current request id into every event."""
    rid = request_id_ctx.get()
    if rid is not None:
        event_dict["request_id"] = rid
    return event_dict


def configure_logging(*, level: str = "INFO", json_logs: bool = False) -> None:
    """Configure ``structlog`` + stdlib logging once, at startup.

    :param level: log level name (e.g. ``"INFO"``, ``"DEBUG"``).
    :param json_logs: if True emit JSON (prod); otherwise a colourful console
        renderer (dev). This is the only place output format is decided.
    """
    # Shared processors run for every event regardless of the final renderer.
    shared_processors: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        _add_request_id,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

    renderer: structlog.types.Processor = (
        structlog.processors.JSONRenderer()
        if json_logs
        else structlog.dev.ConsoleRenderer(colors=True)
    )

    structlog.configure(
        processors=[*shared_processors, renderer],
        wrapper_class=structlog.make_filtering_bound_logger(
            logging.getLevelNamesMapping().get(level.upper(), logging.INFO)
        ),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stdout),
        cache_logger_on_first_use=True,
    )

    # Route stdlib logging (uvicorn, sqlalchemy, etc.) through the same handler so
    # everything shares one format. We keep it simple: a single stream handler.
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=level.upper(),
    )
    # Quiet noisy libraries a touch; SQLAlchemy echo is controlled by the engine.
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    """Return a bound structlog logger. Prefer module-level: ``log = get_logger(__name__)``."""
    return structlog.get_logger(name)
