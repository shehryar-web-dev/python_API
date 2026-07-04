"""Refresh-token data access."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import RefreshToken


class RefreshTokenRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def add(self, token: RefreshToken) -> None:
        self.session.add(token)

    async def get_by_jti(self, jti: str) -> RefreshToken | None:
        result = await self.session.execute(
            select(RefreshToken).where(RefreshToken.jti == jti)
        )
        return result.scalar_one_or_none()

    async def revoke_by_jti(self, jti: str) -> None:
        await self.session.execute(
            update(RefreshToken).where(RefreshToken.jti == jti).values(revoked=True)
        )

    async def purge_expired(self) -> int:
        """Delete tokens that are already expired (used by the cleanup beat job).

        Returns the number of rows removed. This keeps the table from growing
        unbounded with dead tokens.
        """
        from sqlalchemy import delete

        result = await self.session.execute(
            delete(RefreshToken).where(RefreshToken.expires_at < datetime.now(UTC))
        )
        # DML statements return a CursorResult which has `rowcount`; the base
        # Result type mypy infers does not, hence the narrow ignore.
        return result.rowcount or 0  # type: ignore[attr-defined]
