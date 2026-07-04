"""Users HTTP routes.

Routes are thin: parse/validate input (via schemas + dependencies), delegate to
the service, and return a schema. No SQL, no business rules here.

Note ``response_model=`` on each route — FastAPI uses it to serialize the return
value and to document the response in OpenAPI. Returning an ORM ``User`` is fine
because ``UserRead`` has ``from_attributes=True``.
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import CurrentSuperuser, CurrentUser, SessionDep
from app.core.pagination import Page, PaginationParams
from app.modules.users.schemas import UserRead, UserUpdate
from app.modules.users.service import UserService

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserRead, summary="Get my profile")
async def read_me(current_user: CurrentUser) -> object:
    """Return the currently authenticated user."""
    return current_user


@router.patch("/me", response_model=UserRead, summary="Update my profile")
async def update_me(
    data: UserUpdate,
    current_user: CurrentUser,
    db: SessionDep,
) -> object:
    """Update the current user's name and/or password."""
    return await UserService(db).update(current_user, data)


@router.get("", response_model=Page[UserRead], summary="List users")
async def list_users(
    _current_user: CurrentUser,  # any authenticated user may browse the directory
    db: SessionDep,
    pagination: Annotated[PaginationParams, Depends()],
    search: Annotated[str | None, Query(description="Match email or name")] = None,
) -> Page[UserRead]:
    """Paginated, searchable user directory."""
    users, total = await UserService(db).list(
        limit=pagination.limit, offset=pagination.offset, search=search
    )
    items = [UserRead.model_validate(u) for u in users]
    return Page.create(items, total, pagination)


@router.get("/{user_id}", response_model=UserRead, summary="Get a user by id")
async def get_user(
    user_id: uuid.UUID,
    _current_user: CurrentUser,
    db: SessionDep,
) -> object:
    return await UserService(db).get(user_id)


@router.delete(
    "/{user_id}",
    status_code=204,
    response_model=None,
    summary="Deactivate a user (superuser)",
)
async def deactivate_user(
    user_id: uuid.UUID,
    _admin: CurrentSuperuser,
    db: SessionDep,
) -> None:
    """Soft-disable a user's ability to log in (superuser only).

    We deactivate rather than hard-delete to preserve referential history
    (tasks they created, comments they wrote).
    """
    service = UserService(db)
    user = await service.get(user_id)
    user.is_active = False
    await db.commit()
