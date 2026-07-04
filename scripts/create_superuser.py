"""Create (or promote) a superuser from the command line.

Usage:
    python -m scripts.create_superuser <email> <password> [full_name]

Idempotent-ish: if the email already exists, it is promoted to superuser instead
of failing. Handy for bootstrapping an admin without exposing a registration
backdoor in the API.
"""

from __future__ import annotations

import asyncio
import sys

from app.core.security import hash_password
from app.db.session import SessionFactory
from app.modules.users.models import User
from app.modules.users.repository import UserRepository


async def main(email: str, password: str, full_name: str) -> int:
    async with SessionFactory() as session:
        repo = UserRepository(session)
        existing = await repo.get_by_email(email)
        if existing:
            existing.is_superuser = True
            existing.is_active = True
            await session.commit()
            print(f"[create_superuser] promoted existing user {email} to superuser.")
            return 0

        user = User(
            email=email,
            hashed_password=hash_password(password),
            full_name=full_name,
            is_superuser=True,
        )
        repo.add(user)
        await session.commit()
        print(f"[create_superuser] created superuser {email}.")
        return 0


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("usage: python -m scripts.create_superuser <email> <password> [full_name]")
        raise SystemExit(2)
    _email, _password = sys.argv[1], sys.argv[2]
    _name = sys.argv[3] if len(sys.argv) > 3 else "Administrator"
    raise SystemExit(asyncio.run(main(_email, _password, _name)))
