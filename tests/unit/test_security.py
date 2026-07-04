"""Unit tests for the security primitives (no DB, no network)."""

from __future__ import annotations

from datetime import timedelta

import jwt
import pytest

from app.core.security import (
    TokenType,
    _create_token,
    create_access_token,
    decode_token,
    hash_password,
    verify_password,
)


def test_password_hash_roundtrip() -> None:
    hashed = hash_password("s3cret-password")
    # The hash must not equal the plaintext and must verify correctly.
    assert hashed != "s3cret-password"
    assert verify_password("s3cret-password", hashed) is True
    assert verify_password("wrong", hashed) is False


def test_password_hashes_are_salted() -> None:
    # Two hashes of the same password differ (random salt), yet both verify.
    h1 = hash_password("same")
    h2 = hash_password("same")
    assert h1 != h2
    assert verify_password("same", h1)
    assert verify_password("same", h2)


def test_access_token_encodes_expected_claims() -> None:
    token, jti, _ = create_access_token("user-123", extra_claims={"email": "a@b.com"})
    payload = decode_token(token, expected_type=TokenType.ACCESS)
    assert payload["sub"] == "user-123"
    assert payload["type"] == "access"
    assert payload["jti"] == jti
    assert payload["email"] == "a@b.com"


def test_decode_rejects_wrong_token_type() -> None:
    token, _, _ = create_access_token("user-123")
    # Access token presented where a refresh token is expected -> error.
    with pytest.raises(jwt.InvalidTokenError):
        decode_token(token, expected_type=TokenType.REFRESH)


def test_expired_token_is_rejected() -> None:
    # Build a token that expired one second ago.
    token, _, _ = _create_token("user-123", TokenType.ACCESS, timedelta(seconds=-1))
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_token(token)


def test_tampered_token_is_rejected() -> None:
    token, _, _ = create_access_token("user-123")
    with pytest.raises(jwt.PyJWTError):
        decode_token(token + "tampered")
