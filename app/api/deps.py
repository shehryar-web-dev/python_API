"""Shared FastAPI dependencies (dependency injection hub).

FastAPI's ``Depends`` system is how we wire request-scoped resources (DB session,
Redis, the authenticated user) into handlers without global state. Defining the
common ones here — as reusable ``Annotated`` aliases — keeps route signatures
short and consistent, e.g.::

    async def handler(user: CurrentUser, db: SessionDep): ...

Authentication lives here because *every* protected route needs
``get_current_user``. Project-scoped authorization (RBAC) lives with the projects
domain (``app.modules.projects.permissions``) because it needs project data.
"""

from __future__ import annotations

import uuid
from typing import Annotated

import jwt
from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache.client import get_redis
from app.core.config import Settings, get_settings
from app.core.exceptions import AuthenticationError, PermissionDeniedError
from app.core.security import TokenType, decode_token
from app.db.session import get_db
from app.modules.users.models import User
from app.modules.users.repository import UserRepository

# --- Primitive resource dependencies ----------------------------------------
SessionDep = Annotated[AsyncSession, Depends(get_db)]
RedisDep = Annotated[Redis, Depends(get_redis)]
SettingsDep = Annotated[Settings, Depends(get_settings)]

# The OAuth2 "password" flow: Swagger UI will POST username/password to this URL
# to obtain a bearer token, then send it as `Authorization: Bearer <token>`.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{get_settings().api_v1_prefix}/auth/login")


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    db: SessionDep,
) -> User:
    """Resolve the authenticated user from a bearer **access** token.

    Any failure (bad signature, expired, wrong token type, unknown/inactive user)
    results in a 401 via ``AuthenticationError``. We intentionally keep the error
    message generic so we don't leak which part failed.
    """
    credentials_error = AuthenticationError("Could not validate credentials.")
    try:
        payload = decode_token(token, expected_type=TokenType.ACCESS)
    except jwt.PyJWTError as exc:  # expired, bad signature, wrong type, ...
        raise credentials_error from exc

    subject = payload.get("sub")
    if not subject:
        raise credentials_error
    try:
        user_id = uuid.UUID(subject)
    except (ValueError, TypeError) as exc:
        raise credentials_error from exc

    user = await UserRepository(db).get(user_id)
    if user is None or not user.is_active:
        raise credentials_error
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def get_current_superuser(user: CurrentUser) -> User:
    """Require the caller to be a platform superuser (403 otherwise)."""
    if not user.is_superuser:
        raise PermissionDeniedError("Superuser privileges required.")
    return user


CurrentSuperuser = Annotated[User, Depends(get_current_superuser)]
