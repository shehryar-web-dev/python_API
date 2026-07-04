"""Task HTTP routes, nested under a project.

The path is ``/projects/{project_id}/tasks/...`` so authorization naturally reuses
the project RBAC dependencies (``ProjectMember`` / ``ProjectAdmin``). The
``project_id`` in the path is consumed by those dependencies.

Route ordering note: the literal ``/dashboard`` route is declared *before*
``/{task_id}`` so it isn't swallowed by the dynamic segment.
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.api.deps import CurrentUser, SessionDep
from app.core.exceptions import NotFoundError
from app.core.pagination import Page, PaginationParams
from app.modules.projects.permissions import ProjectAccess, ProjectAdmin, ProjectMember
from app.modules.tasks.models import Task
from app.modules.tasks.schemas import (
    TaskAssign,
    TaskCreate,
    TaskFilters,
    TaskRead,
    TaskStatusUpdate,
    TaskUpdate,
)
from app.modules.tasks.service import TaskService

router = APIRouter(prefix="/projects/{project_id}/tasks", tags=["tasks"])


async def _get_task_in_project(db: SessionDep, access: ProjectAccess, task_id: uuid.UUID) -> Task:
    """Fetch a task and ensure it belongs to the authorized project (else 404)."""
    task = await TaskService(db).get(task_id)
    if task.project_id != access.project.id:
        raise NotFoundError("Task not found.")
    return task


@router.get("", response_model=Page[TaskRead], summary="List tasks (filter/sort/paginate)")
async def list_tasks(
    access: ProjectMember,
    db: SessionDep,
    filters: Annotated[TaskFilters, Depends()],
    pagination: Annotated[PaginationParams, Depends()],
) -> Page[TaskRead]:
    tasks, total = await TaskService(db).list(
        access.project.id, filters, limit=pagination.limit, offset=pagination.offset
    )
    items = [TaskRead.model_validate(t) for t in tasks]
    return Page.create(items, total, pagination)


@router.post("", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
async def create_task(
    data: TaskCreate, access: ProjectMember, current_user: CurrentUser, db: SessionDep
) -> object:
    return await TaskService(db).create(access.project, data, current_user)


@router.get("/dashboard", summary="Cached per-status task breakdown")
async def project_dashboard(access: ProjectMember, db: SessionDep) -> dict:
    """Return counts of tasks by status. Cached in Redis (cache-aside)."""
    return await TaskService(db).get_dashboard(access.project.id)


@router.get("/{task_id}", response_model=TaskRead)
async def get_task(task_id: uuid.UUID, access: ProjectMember, db: SessionDep) -> object:
    return await _get_task_in_project(db, access, task_id)


@router.patch("/{task_id}", response_model=TaskRead)
async def update_task(
    task_id: uuid.UUID, data: TaskUpdate, access: ProjectMember, db: SessionDep
) -> object:
    task = await _get_task_in_project(db, access, task_id)
    return await TaskService(db).update(access.project, task, data)


@router.post("/{task_id}/assign", response_model=TaskRead, summary="Assign / unassign")
async def assign_task(
    task_id: uuid.UUID, data: TaskAssign, access: ProjectMember, db: SessionDep
) -> object:
    task = await _get_task_in_project(db, access, task_id)
    return await TaskService(db).assign(access.project, task, data.assignee_id)


@router.post("/{task_id}/status", response_model=TaskRead, summary="Change status")
async def change_status(
    task_id: uuid.UUID, data: TaskStatusUpdate, access: ProjectMember, db: SessionDep
) -> object:
    task = await _get_task_in_project(db, access, task_id)
    return await TaskService(db).update(access.project, task, TaskUpdate(status=data.status))


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
async def delete_task(task_id: uuid.UUID, access: ProjectAdmin, db: SessionDep) -> None:
    """Soft-delete a task (admin or owner)."""
    task = await _get_task_in_project(db, access, task_id)
    await TaskService(db).soft_delete(access.project, task)
