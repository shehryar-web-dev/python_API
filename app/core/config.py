"""Application configuration — the single source of truth for all settings.

Why pydantic-settings?
----------------------
This follows the **12-factor** principle: configuration comes from the
environment, never hard-coded. ``Settings`` reads environment variables (and a
local ``.env`` file), validates + coerces their types, and exposes them as a
typed object. Anything that needs config imports ``get_settings()`` — no module
reaches into ``os.environ`` directly.

``get_settings()`` is cached with ``lru_cache`` so the ``.env`` file is parsed
once per process and the same instance is reused everywhere (also makes it easy
to override in tests via dependency injection).
"""

from __future__ import annotations

from enum import Enum
from functools import lru_cache

from pydantic import Field, PostgresDsn, RedisDsn, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(str, Enum):
    """Deployment environment. Drives behaviour like docs exposure + log format."""

    DEV = "dev"
    TEST = "test"
    PROD = "prod"


class Settings(BaseSettings):
    """Typed application settings, loaded from environment / ``.env``.

    Field names are UPPER_CASE-insensitive: ``POSTGRES_HOST`` env var maps to the
    ``postgres_host`` field. Complex values (URLs) are *computed* from parts so an
    operator only sets simple pieces (host/user/password) and we assemble the DSN.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",  # ignore unrelated env vars instead of erroring
    )

    # --- Application ---------------------------------------------------------
    app_name: str = "TaskMan API"
    environment: Environment = Environment.DEV
    debug: bool = True
    api_v1_prefix: str = "/api/v1"

    # --- Security / JWT ------------------------------------------------------
    secret_key: str = "change-me-in-production-please-use-a-long-random-string"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    # --- Database (parts -> DSN) --------------------------------------------
    postgres_host: str = "db"
    postgres_port: int = 5432
    postgres_user: str = "taskman"
    postgres_password: str = "taskman"
    postgres_db: str = "taskman"

    # --- Redis (parts -> DSN) ------------------------------------------------
    redis_host: str = "redis"
    redis_port: int = 6379
    redis_db: int = 0

    # --- CORS ----------------------------------------------------------------
    # Accepts a comma-separated string in the env; parsed into a list below.
    cors_origins: str = "http://localhost:3000,http://localhost:8080"

    # --- Rate limiting -------------------------------------------------------
    rate_limit_default: str = "100/minute"
    rate_limit_auth: str = "5/minute"

    # --- Logging -------------------------------------------------------------
    log_level: str = "INFO"
    log_json: bool = False

    # --- Email (demo) --------------------------------------------------------
    smtp_host: str = ""
    smtp_port: int = 1025
    email_from: str = "no-reply@taskman.local"

    # -- Optional explicit overrides for URLs (tests inject these directly) ---
    database_url_override: str | None = Field(default=None, alias="DATABASE_URL")
    redis_url_override: str | None = Field(default=None, alias="REDIS_URL")

    # ------------------------------------------------------------------------
    # Computed / derived values
    # ------------------------------------------------------------------------
    @computed_field  # type: ignore[prop-decorator]
    @property
    def database_url(self) -> str:
        """Async SQLAlchemy URL (``postgresql+asyncpg://...``).

        Used by the app's async engine. A test can set ``DATABASE_URL`` directly
        (e.g. to point at a testcontainers instance) which takes precedence.
        """
        if self.database_url_override:
            return self.database_url_override
        return str(
            PostgresDsn.build(
                scheme="postgresql+asyncpg",
                username=self.postgres_user,
                password=self.postgres_password,
                host=self.postgres_host,
                port=self.postgres_port,
                path=self.postgres_db,
            )
        )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def sync_database_url(self) -> str:
        """Sync URL (``postgresql+psycopg://...``)  — handy for tooling that is not
        async-aware. Alembic here uses the *async* engine, but this is provided
        for completeness and for any sync utility scripts."""
        return self.database_url.replace("+asyncpg", "+psycopg")

    @computed_field  # type: ignore[prop-decorator]
    @property
    def redis_url(self) -> str:
        """Redis URL used for cache, rate limiting and Celery broker/backend."""
        if self.redis_url_override:
            return self.redis_url_override
        return str(
            RedisDsn.build(
                scheme="redis",
                host=self.redis_host,
                port=self.redis_port,
                path=str(self.redis_db),
            )
        )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def celery_broker_url(self) -> str:
        return self.redis_url

    @computed_field  # type: ignore[prop-decorator]
    @property
    def celery_result_backend(self) -> str:
        return self.redis_url

    @property
    def cors_origins_list(self) -> list[str]:
        """Split the comma-separated origins string into a clean list."""
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_prod(self) -> bool:
        return self.environment is Environment.PROD


@lru_cache
def get_settings() -> Settings:
    """Return a cached ``Settings`` instance.

    Cached so the ``.env`` file is read once. In tests you can clear the cache
    (``get_settings.cache_clear()``) or override the FastAPI dependency.
    """
    return Settings()
