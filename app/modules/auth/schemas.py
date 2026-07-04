"""Auth request/response schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class TokenPair(BaseModel):
    """The pair returned on login/refresh. ``token_type`` is always ``bearer``."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    """Body for exchanging a refresh token for a new token pair."""

    refresh_token: str = Field(description="A valid, unrevoked refresh token")


class LogoutRequest(BaseModel):
    """Body for logging out (revokes the given refresh token)."""

    refresh_token: str
