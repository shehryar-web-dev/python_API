# =============================================================================
# Multi-stage Dockerfile
# -----------------------------------------------------------------------------
# Stage 1 (builder): install dependencies into an isolated virtualenv. Build
# tools (gcc, etc.) live here and are thrown away.
# Stage 2 (runtime): a slim image that only copies the finished virtualenv +
# source. Smaller, fewer packages = smaller attack surface.
#
# The same image serves the API, the Celery worker, and beat — they differ only
# by the command they run (see docker-compose.yml).
# =============================================================================

# ---- base -------------------------------------------------------------------
FROM python:3.12-slim AS base
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

# ---- builder ----------------------------------------------------------------
FROM base AS builder
# Build tools needed to compile some wheels (e.g. argon2 bindings if no wheel).
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*

# Copy only what pip needs to resolve/install, so this layer caches unless deps
# change. `INSTALL_DEV=true` also pulls in test/lint tooling (used by compose).
COPY pyproject.toml README.md ./
COPY app ./app
ARG INSTALL_DEV=false
RUN python -m venv /opt/venv \
    && . /opt/venv/bin/activate \
    && pip install --upgrade pip \
    && if [ "$INSTALL_DEV" = "true" ]; then pip install -e ".[dev]"; else pip install -e "."; fi

# ---- runtime ----------------------------------------------------------------
FROM base AS runtime
# libpq isn't required (asyncpg is pure-driver), so runtime stays minimal.
# Run as a non-root user — never run app processes as root.
RUN useradd --create-home --uid 1000 appuser

COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy the full project (source, migrations, scripts).
COPY . .
RUN chmod +x scripts/entrypoint.sh && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000
# The entrypoint waits for the DB (and optionally migrates) before exec-ing CMD.
# Invoked via `sh` (not as an executable) so it works even when a bind mount on
# Windows/macOS drops the file's execute bit.
ENTRYPOINT ["sh", "./scripts/entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
