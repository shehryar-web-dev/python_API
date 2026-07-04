"""Refresh-token persistence for rotation + revocation.

Access tokens are stateless (we just verify the signature). Refresh tokens are
long-lived, so we track them server-side to support:

* **Rotation** — each time a refresh token is used, it is revoked and a new one
  issued. If an attacker replays a stolen (already-rotated) token we can detect
  it because the ``jti`` is already revoked.
* **Revocation** — logout revokes the current refresh token immediately.

We store the token's ``jti`` (not the token string itself), which is all we need
to match a presented token against our records.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.modules.users.models import User


class RefreshToken(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "refresh_tokens"

    # The unique JWT id embedded in the refresh token (indexed for fast lookup).
    jti: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    user: Mapped[User] = relationship(back_populates="refresh_tokens")

    def __repr__(self) -> str:
        return f"<RefreshToken jti={self.jti} revoked={self.revoked}>"
