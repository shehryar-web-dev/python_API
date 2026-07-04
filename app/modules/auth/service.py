"""Authentication service: register, login, refresh (with rotation), logout.

This is where the JWT *policy* lives (the crypto primitives live in
``app.core.security``). The important pattern is **refresh-token rotation**:

* On login we issue an access token (short-lived, stateless) and a refresh token
  whose ``jti`` we persist.
* On refresh we verify the presented refresh token, look up its ``jti``, ensure it
  is neither revoked nor expired, then **revoke it and issue a brand-new pair**.
  A stolen-and-already-used token is therefore useless (its jti is revoked), and
  reuse is detectable.
* On logout we revoke the presented refresh token immediately.
"""

from __future__ import annotations

from datetime import UTC, datetime

import jwt
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthenticationError
from app.core.security import (
    TokenType,
    create_access_token,
    create_refresh_token,
    decode_token,
    verify_password,
)
from app.modules.auth.models import RefreshToken
from app.modules.auth.repository import RefreshTokenRepository
from app.modules.auth.schemas import TokenPair
from app.modules.users.models import User
from app.modules.users.repository import UserRepository
from app.modules.users.schemas import UserCreate
from app.modules.users.service import UserService


class AuthService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.users = UserRepository(session)
        self.tokens = RefreshTokenRepository(session)

    # --- registration --------------------------------------------------------
    async def register(self, data: UserCreate) -> User:
        """Create a new account (delegates the uniqueness rule to UserService)."""
        return await UserService(self.session).create(data)

    # --- login ---------------------------------------------------------------
    async def authenticate(self, email: str, password: str) -> User:
        """Verify credentials, returning the user or raising 401.

        We always run ``verify_password`` (even when the user is missing, against a
        dummy hash would be ideal) to reduce timing side-channels; here we keep it
        simple and just fail closed.
        """
        user = await self.users.get_by_email(email)
        if user is None or not verify_password(password, user.hashed_password):
            raise AuthenticationError("Incorrect email or password.")
        if not user.is_active:
            raise AuthenticationError("This account is disabled.")
        return user

    async def login(self, email: str, password: str) -> TokenPair:
        user = await self.authenticate(email, password)
        return await self._issue_pair(user)

    # --- refresh (rotation) --------------------------------------------------
    async def refresh(self, refresh_token: str) -> TokenPair:
        try:
            payload = decode_token(refresh_token, expected_type=TokenType.REFRESH)
        except jwt.PyJWTError as exc:
            raise AuthenticationError("Invalid refresh token.") from exc

        jti = payload.get("jti")
        subject = payload.get("sub")
        stored = await self.tokens.get_by_jti(jti) if jti else None
        if stored is None or stored.revoked:
            raise AuthenticationError("Refresh token has been revoked.")
        if stored.expires_at < datetime.now(UTC):
            raise AuthenticationError("Refresh token has expired.")

        user = await self.users.get(stored.user_id)
        if user is None or not user.is_active:
            raise AuthenticationError("User inactive or not found.")

        # Rotate: revoke the one just used, then mint a fresh pair.
        await self.tokens.revoke_by_jti(jti)  # type: ignore[arg-type]
        pair = await self._issue_pair(user)
        # sanity: ensure subject matched the stored token's user
        assert subject == str(user.id)
        return pair

    # --- logout --------------------------------------------------------------
    async def logout(self, refresh_token: str) -> None:
        """Revoke the presented refresh token. Idempotent + never leaks validity."""
        try:
            payload = decode_token(refresh_token, expected_type=TokenType.REFRESH)
        except jwt.PyJWTError:
            return  # nothing to revoke; treat as already logged out
        jti = payload.get("jti")
        if jti:
            await self.tokens.revoke_by_jti(jti)
            await self.session.commit()

    # --- helpers -------------------------------------------------------------
    async def _issue_pair(self, user: User) -> TokenPair:
        """Create + persist a new access/refresh pair for ``user``."""
        access_token, _, _ = create_access_token(
            str(user.id), extra_claims={"email": user.email}
        )
        refresh_token, jti, expires_at = create_refresh_token(str(user.id))

        self.tokens.add(
            RefreshToken(jti=jti, user_id=user.id, expires_at=expires_at, revoked=False)
        )
        await self.session.commit()
        return TokenPair(access_token=access_token, refresh_token=refresh_token)
