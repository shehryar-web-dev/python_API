"""Exception handlers that turn errors into a uniform JSON envelope.

Registered on the app in ``app.main``. Three layers are covered:

1. ``AppError`` — our own domain errors (mapped by their ``status_code``/``code``).
2. ``RequestValidationError`` — Pydantic/FastAPI request validation failures.
3. ``Exception`` — the safety net for anything unexpected (logged, returned 500).

Every response has the same shape so clients can rely on it:
``{"error": {"code": str, "message": str, "detail": Any}}``.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.exceptions import AppError
from app.core.logging import get_logger

log = get_logger(__name__)


def _error_body(code: str, message: str, detail: Any = None) -> dict[str, Any]:
    """Build the standard error envelope (omitting ``detail`` when empty)."""
    body: dict[str, Any] = {"error": {"code": code, "message": message}}
    if detail is not None:
        body["error"]["detail"] = detail
    return body


async def _app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    """Handle our own ``AppError`` subclasses."""
    # 5xx errors are unexpected enough to warrant a log line; 4xx are client faults.
    if exc.status_code >= 500:
        log.error("app_error", code=exc.code, message=exc.message)
    return JSONResponse(
        status_code=exc.status_code,
        content=_error_body(exc.code, exc.message, exc.detail),
    )


async def _validation_error_handler(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Handle FastAPI/Pydantic request validation errors (bad input shapes)."""
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=_error_body(
            "validation_error",
            "Request validation failed.",
            # `errors()` is a list of {loc, msg, type} — very useful to clients.
            detail=exc.errors(),
        ),
    )


async def _unhandled_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    """Safety net: never leak internals; log the real error, return a generic 500."""
    log.exception("unhandled_exception", error=str(exc))
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=_error_body("internal_error", "An unexpected error occurred."),
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Attach all handlers to the FastAPI app. Called from the app factory."""
    app.add_exception_handler(AppError, _app_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, _validation_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, _unhandled_error_handler)
