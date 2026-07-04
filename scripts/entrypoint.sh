#!/usr/bin/env sh
# =============================================================================
# Container entrypoint.
# -----------------------------------------------------------------------------
# Runs before every service command. It:
#   1. Waits for Postgres to accept connections (avoids racing the db container).
#   2. Optionally applies Alembic migrations (only the API service sets
#      RUN_MIGRATIONS=true, so worker/beat don't each try to migrate).
# Then it hands control to the container's CMD via `exec "$@"`, so signals
# (SIGTERM on `docker stop`) reach the real process for graceful shutdown.
# =============================================================================
set -e

echo "[entrypoint] waiting for database..."
python scripts/wait_for_db.py

if [ "${RUN_MIGRATIONS:-false}" = "true" ]; then
    echo "[entrypoint] applying migrations..."
    alembic upgrade head
fi

echo "[entrypoint] starting: $*"
exec "$@"
