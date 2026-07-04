"""Projects + membership HTTP routes.

Authorization is expressed declaratively through the dependency aliases
``ProjectMember`` / ``ProjectAdmin`` / ``ProjectOwner``. If a route lists
``access: ProjectAdmin`` as a parameter, the request is guaranteed to be from an
admin-or-higher member of that project by the time the body runs.
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.api.deps import CurrentUser, SessionDep
from app.core.pagination import Page, PaginationParams
from app.modules.projects.models import Membership
from app.modules.projects.permissions import ProjectAdmin, ProjectMember, ProjectOwner
from app.modules.projects.schemas import (
    MemberAdd,
    MemberRead,
    MemberRoleUpdate,
    ProjectCreate,
    ProjectRead,
    ProjectUpdate,
)
from app.modules.projects.service import ProjectService

router = APIRouter(prefix="/projects", tags=["projects"])


def _to_member_read(membership: Membership) -> MemberRead:
    """Flatten a Membership (+ its loaded user) into the API shape."""
    return MemberRead(
        user_id=membership.user_id,
        email=membership.user.email,
        full_name=membership.user.full_name,
        role=membership.role,
    )


@router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
async def create_project(
    data: ProjectCreate, current_user: CurrentUser, db: SessionDep
) -> object:
    """Create a project. The caller automatically becomes its OWNER."""
    return await ProjectService(db).create(data, current_user)


@router.get("", response_model=Page[ProjectRead], summary="List my projects")
async def list_my_projects(
    current_user: CurrentUser,
    db: SessionDep,
    pagination: Annotated[PaginationParams, Depends()],
) -> Page[ProjectRead]:
    projects, total = await ProjectService(db).list_for_user(
        current_user, limit=pagination.limit, offset=pagination.offset
    )
    items = [ProjectRead.model_validate(p) for p in projects]
    return Page.create(items, total, pagination)


@router.get("/{project_id}", response_model=ProjectRead)
async def get_project(access: ProjectMember) -> object:
    """Fetch a single project (any member may read)."""
    return access.project


@router.patch("/{project_id}", response_model=ProjectRead)
async def update_project(
    data: ProjectUpdate, access: ProjectAdmin, db: SessionDep
) -> object:
    """Update project fields (admin or owner)."""
    return await ProjectService(db).update(access.project, data)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
async def delete_project(access: ProjectOwner, db: SessionDep) -> None:
    """Soft-delete a project (owner only)."""
    await ProjectService(db).soft_delete(access.project)


# --- membership sub-resource ------------------------------------------------
@router.get("/{project_id}/members", response_model=list[MemberRead])
async def list_members(access: ProjectMember, db: SessionDep) -> list[MemberRead]:
    members = await ProjectService(db).list_members(access.project.id)
    return [_to_member_read(m) for m in members]


@router.post(
    "/{project_id}/members", response_model=MemberRead, status_code=status.HTTP_201_CREATED
)
async def add_member(data: MemberAdd, access: ProjectAdmin, db: SessionDep) -> MemberRead:
    membership = await ProjectService(db).add_member(access.project, data.user_id, data.role)
    # Reload with the user relationship so we can flatten it.
    members = await ProjectService(db).list_members(access.project.id)
    match = next(m for m in members if m.user_id == membership.user_id)
    return _to_member_read(match)


@router.patch("/{project_id}/members/{user_id}", response_model=MemberRead)
async def update_member_role(
    user_id: uuid.UUID, data: MemberRoleUpdate, access: ProjectAdmin, db: SessionDep
) -> MemberRead:
    await ProjectService(db).update_member_role(access.project, user_id, data.role)
    members = await ProjectService(db).list_members(access.project.id)
    match = next(m for m in members if m.user_id == user_id)
    return _to_member_read(match)


@router.delete(
    "/{project_id}/members/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
)
async def remove_member(user_id: uuid.UUID, access: ProjectAdmin, db: SessionDep) -> None:
    await ProjectService(db).remove_member(access.project, user_id)
