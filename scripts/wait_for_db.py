"""Block until PostgreSQL accepts connections (or give up after ~60s).

Run by the container entrypoint before migrations/serving so we don't race the
``db`` container's startup. Uses asyncpg directly (already a dependency) — no need
for a second driver.
"""

from __future__ import annotations

import asyncio
import sys

import asyncpg

from app.core.config import get_settings

MAX_ATTEMPTS = 60
DELAY_SECONDS = 1.0


async def main() -> int:
    settings = get_settings()
    # asyncpg wants a plain 'postgresql://' DSN, not the SQLAlchemy '+asyncpg' form.
    dsn = settings.database_url.replace("+asyncpg", "")

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            conn = await asyncpg.connect(dsn=dsn, timeout=3)
            await conn.close()
            print(f"[wait_for_db] database ready after {attempt} attempt(s)")
            return 0
        except Exception as exc:  # noqa: BLE001 - any failure means 'not ready yet'
            print(f"[wait_for_db] attempt {attempt}/{MAX_ATTEMPTS}: {exc.__class__.__name__}")
            await asyncio.sleep(DELAY_SECONDS)

    print("[wait_for_db] database did not become ready in time", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
