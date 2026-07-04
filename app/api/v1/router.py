"""Aggregate every module's router under the ``/api/v1`` namespace.

Versioning the API from day one (``/api/v1``) means a future ``/api/v2`` can be
introduced side-by-side without breaking existing clients. Each module owns its
own ``APIRouter`` (with its own prefix + tags); here we simply compose them.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.modules.auth.router import router as auth_router
from app.modules.comments.router import router as comments_router
from app.modules.projects.router import router as projects_router
from app.modules.tasks.router import router as tasks_router
from app.modules.users.router import router as users_router

# The parent router; the app mounts this at settings.api_v1_prefix.
api_router = APIRouter()

api_router.include_router(auth_router)
api_router.include_router(users_router)
api_router.include_router(projects_router)
api_router.include_router(tasks_router)
api_router.include_router(comments_router)
