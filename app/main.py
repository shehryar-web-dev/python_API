"""Application factory + wiring.

``create_app()`` builds and returns the FastAPI application. Using a factory (not
a module-level ``app = FastAPI()``) makes the app easy to construct with different
settings in tests and keeps all wiring in one readable place.

The **lifespan** context manager owns process-wide resources: it starts the Redis
pub/sub bridge on startup and, on shutdown, cleanly stops the bridge, closes the
Redis pool, and disposes the DB engine. This is graceful shutdown — no leaked
connections, no half-delivered work.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi.errors import RateLimitExceeded
from slowapi.extension import _rate_limit_exceeded_handler

from app.api.v1.router import api_router
from app.cache.client import close_redis
from app.core.config import Environment, get_settings
from app.core.error_handlers import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.middleware import RequestContextMiddleware
from app.core.rate_limit import limiter
from app.db.session import dispose_engine
from app.health.router import router as health_router
from app.realtime.pubsub import bridge
from app.realtime.router import router as ws_router

log = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    """Manage startup/shutdown of process-wide resources."""
    settings = get_settings()
    log.info("startup", environment=settings.environment.value, app=settings.app_name)

    # Start the Redis -> local WebSocket fan-out subscriber.
    bridge.start()
    try:
        yield
    finally:
        # Graceful shutdown, in reverse order of acquisition.
        log.info("shutdown")
        await bridge.stop()
        await close_redis()
        await dispose_engine()


def create_app() -> FastAPI:
    settings = get_settings()

    # Configure logging before anything logs.
    configure_logging(level=settings.log_level, json_logs=settings.log_json)

    # Hide interactive docs in production (they can leak schema details).
    docs_url = None if settings.environment is Environment.PROD else "/docs"
    redoc_url = None if settings.environment is Environment.PROD else "/redoc"

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        summary="A learning-focused, full-featured FastAPI backend.",
        lifespan=lifespan,
        docs_url=docs_url,
        redoc_url=redoc_url,
    )

    # --- Rate limiting -------------------------------------------------------
    # slowapi reads the limiter from app.state and needs its exception handler.
    app.state.limiter = limiter
    # slowapi's handler signature is narrower than Starlette's generic type.
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)  # type: ignore[arg-type]

    # --- Middleware (executed bottom-up on the request path) -----------------
    app.add_middleware(RequestContextMiddleware)  # request id, timing, security headers
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID", "X-Process-Time-ms"],
    )

    # --- Error handling ------------------------------------------------------
    register_exception_handlers(app)

    # --- Routes --------------------------------------------------------------
    app.include_router(health_router)  # /health/live, /health/ready (unversioned)
    app.include_router(ws_router)  # /ws/projects/{id}
    app.include_router(api_router, prefix=settings.api_v1_prefix)  # /api/v1/...

    @app.get("/", tags=["root"], summary="API root")
    async def root() -> dict[str, str]:
        return {
            "name": settings.app_name,
            "docs": docs_url or "disabled in production",
            "health": "/health/ready",
            "api": settings.api_v1_prefix,
        }

    return app


# The ASGI application object uvicorn/gunicorn import as ``app.main:app``.
app = create_app()
