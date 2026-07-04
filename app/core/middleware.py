"""Custom ASGI/HTTP middleware.

Middleware wraps every request/response. We add three concerns here, each a
common production requirement:

* **Request ID** — assign (or accept) an ``X-Request-ID`` and bind it into the
  logging context so all logs for this request are correlated. Echoed back in
  the response header so clients/proxies can report it in bug reports.
* **Timing** — measure handler duration and expose it as ``X-Process-Time-ms``.
* **Security headers** — sensible defaults (nosniff, frame-deny, referrer policy)
  applied to every response.

We use ``BaseHTTPMiddleware`` for readability. In extreme-throughput services you
might drop to raw ASGI middleware, but for learning this is the clearest form.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Awaitable, Callable

import structlog
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.core.logging import get_logger, request_id_ctx

log = get_logger(__name__)

RequestResponseCall = Callable[[Request], Awaitable[Response]]

# Security headers applied to every response. Kept conservative and API-friendly.
_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "X-XSS-Protection": "0",  # modern browsers ignore this; explicit disable is safest
}


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Assign a request id, bind logging context, time the request, add headers."""

    async def dispatch(self, request: Request, call_next: RequestResponseCall) -> Response:
        # Reuse an inbound id (from a proxy/client) or mint a new one.
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex

        # Bind into BOTH the structlog contextvars (so `log` calls include it) and
        # our dedicated contextvar (read by the logging processor + Celery bridge).
        token = request_id_ctx.set(request_id)
        structlog.contextvars.bind_contextvars(request_id=request_id)

        start = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            structlog.contextvars.clear_contextvars()
            request_id_ctx.reset(token)

        elapsed_ms = (time.perf_counter() - start) * 1000
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Process-Time-ms"] = f"{elapsed_ms:.2f}"
        for key, value in _SECURITY_HEADERS.items():
            response.headers.setdefault(key, value)

        log.info(
            "request",
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            duration_ms=round(elapsed_ms, 2),
        )
        return response
