"""Application exception hierarchy.

Instead of raising ``HTTPException`` all over the service layer (which couples
business logic to the web framework), services raise these **framework-agnostic**
exceptions. A single set of handlers (``core.error_handlers``) maps them to
consistent JSON responses. This keeps the service layer testable without a web
context and gives clients a uniform error shape.

The error body follows the spirit of RFC 7807 ("Problem Details"):
``{"error": {"code": ..., "message": ..., "detail": ...}}``.
"""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    """Base class for all expected/handled application errors.

    :param message: human-readable summary safe to show a client.
    :param detail: optional machine-readable extra context (dict/list/str).
    """

    status_code: int = 500
    code: str = "internal_error"

    def __init__(self, message: str | None = None, *, detail: Any = None) -> None:
        self.message = message or self.__class__.__doc__ or "Application error"
        self.detail = detail
        super().__init__(self.message)


class NotFoundError(AppError):
    """The requested resource does not exist."""

    status_code = 404
    code = "not_found"


class ConflictError(AppError):
    """The request conflicts with current state (e.g. duplicate unique value)."""

    status_code = 409
    code = "conflict"


class ValidationError(AppError):
    """The request was syntactically valid but semantically wrong."""

    status_code = 422
    code = "validation_error"


class AuthenticationError(AppError):
    """Authentication is required or the provided credentials are invalid."""

    status_code = 401
    code = "authentication_error"


class PermissionDeniedError(AppError):
    """The caller is authenticated but not allowed to perform this action."""

    status_code = 403
    code = "permission_denied"


class RateLimitError(AppError):
    """The caller has exceeded the allowed request rate."""

    status_code = 429
    code = "rate_limited"
