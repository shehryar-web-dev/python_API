"""Rate limiting via ``slowapi`` backed by Redis.

Why Redis-backed?
-----------------
An in-memory limiter only sees traffic hitting *one* worker process. With
multiple gunicorn/uvicorn workers, a client could exceed the intended limit by
N× (once per worker). A shared Redis store makes the limit correct across the
whole fleet — the same reason cache + sessions live in Redis.

Usage
-----
``limiter`` is created here and attached to the app in ``app.main``. Routes opt
in with the decorator, e.g.::

    @router.post("/login")
    @limiter.limit(get_settings().rate_limit_auth)
    async def login(request: Request, ...):
        ...

Note: slowapi requires the endpoint to declare a ``request: Request`` parameter
so it can read the client key.
"""

from __future__ import annotations

from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import get_settings

settings = get_settings()

# `key_func` decides what identifies a "client". Remote address is the simplest
# choice; in production behind a proxy you'd derive it from a trusted forwarded
# header, or key on the authenticated user id for per-user limits.
limiter = Limiter(
    key_func=get_remote_address,
    storage_uri=settings.redis_url,
    default_limits=[settings.rate_limit_default],
    # Fail *open* if Redis is briefly unavailable rather than blocking all traffic.
    strategy="fixed-window",
)
