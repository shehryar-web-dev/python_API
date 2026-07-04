"""Low-level security primitives: password hashing and JWT encode/decode.

This module is deliberately **pure** (no DB, no FastAPI) so it is trivial to unit
test and reason about. The auth *flow* (register/login/refresh) lives in
``app.modules.auth.service`` and builds on these primitives.

Password hashing
----------------
We use **Argon2id** (via ``pwdlib``), the current password-hashing recommendation
(winner of the Password Hashing Competition). Argon2 is memory-hard, which makes
GPU/ASIC brute-forcing expensive. We never store plaintext; we store the hash,
which embeds the salt + parameters.

JWT
---
Two token types, both signed (HS256) with ``SECRET_KEY``:

* **access** — short-lived (minutes), sent on every request.
* **refresh** — long-lived (days), used only to obtain a new access token. Each
  refresh token carries a unique ``jti`` so it can be rotated + revoked
  server-side (see the auth module).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from enum import Enum
from typing import Any

import jwt
from pwdlib import PasswordHash

from app.core.config import get_settings

# A PasswordHash preconfigured with the Argon2 recommended settings.
_password_hash = PasswordHash.recommended()


# --- Password hashing --------------------------------------------------------
def hash_password(plain: str) -> str:
    """Hash a plaintext password with Argon2id. Returns the encoded hash string."""
    return _password_hash.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    """Verify a plaintext password against a stored hash (constant-time)."""
    return _password_hash.verify(plain, hashed)


# --- JWT ---------------------------------------------------------------------
class TokenType(str, Enum):
    ACCESS = "access"
    REFRESH = "refresh"


def _create_token(
    subject: str,
    token_type: TokenType,
    expires_delta: timedelta,
    extra_claims: dict[str, Any] | None = None,
) -> tuple[str, str, datetime]:
    """Encode a signed JWT.

    :returns: ``(encoded_token, jti, expires_at)``. The ``jti`` (JWT ID) uniquely
        identifies this token so refresh tokens can be tracked/revoked.
    """
    settings = get_settings()
    now = datetime.now(UTC)
    expires_at = now + expires_delta
    jti = uuid.uuid4().hex
    payload: dict[str, Any] = {
        "sub": subject,           # who the token is about (user id)
        "type": token_type.value,  # access vs refresh — checked on decode
        "jti": jti,               # unique id for rotation/revocation
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    if extra_claims:
        payload.update(extra_claims)
    token = jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)
    return token, jti, expires_at


def create_access_token(
    subject: str, extra_claims: dict[str, Any] | None = None
) -> tuple[str, str, datetime]:
    settings = get_settings()
    return _create_token(
        subject,
        TokenType.ACCESS,
        timedelta(minutes=settings.access_token_expire_minutes),
        extra_claims,
    )


def create_refresh_token(subject: str) -> tuple[str, str, datetime]:
    settings = get_settings()
    return _create_token(
        subject,
        TokenType.REFRESH,
        timedelta(days=settings.refresh_token_expire_days),
    )


def decode_token(token: str, *, expected_type: TokenType | None = None) -> dict[str, Any]:
    """Decode + verify a JWT. Raises ``jwt.PyJWTError`` on any problem.

    :param expected_type: if given, also assert the token's ``type`` claim matches
        (prevents using a refresh token where an access token is required, etc.).
    """
    settings = get_settings()
    payload: dict[str, Any] = jwt.decode(
        token, settings.secret_key, algorithms=[settings.jwt_algorithm]
    )
    if expected_type is not None and payload.get("type") != expected_type.value:
        raise jwt.InvalidTokenError(
            f"Expected {expected_type.value} token, got {payload.get('type')!r}"
        )
    return payload
