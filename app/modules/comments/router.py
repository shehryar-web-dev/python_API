"""Comment HTTP routes, nested under a project's task.

Path: ``/projects/{project_id}/tasks/{task_id}/comments``. Project membership is
enforced via ``ProjectMember`` (it reads ``project_id`` from the path); we then
verify the task belongs to that project.
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.api.deps import CurrentUser, SessionDep
from app.core.exceptions import NotFoundError
from app.core.pagination import Page, PaginationParams
from app.modules.comments.schemas import CommentCreate, CommentRead
from app.modules.comments.service import CommentService
from app.modules.projects.permissions import ProjectAccess, ProjectMember
from app.modules.tasks.models import Task
from app.modules.tasks.service import TaskService

router = APIRouter(
    prefix="/projects/{project_id}/tasks/{task_id}/comments", tags=["comments"]
)


async def _get_task_in_project(db: SessionDep, access: ProjectAccess, task_id: uuid.UUID) -> Task:
    task = await TaskService(db).get(task_id)
    if task.project_id != access.project.id:
        raise NotFoundError("Task not found.")
    return task


@router.get("", response_model=Page[CommentRead], summary="List comments on a task")
async def list_comments(
    task_id: uuid.UUID,
    access: ProjectMember,
    db: SessionDep,
    pagination: Annotated[PaginationParams, Depends()],
) -> Page[CommentRead]:
    await _get_task_in_project(db, access, task_id)
    comments, total = await CommentService(db).list_for_task(
        task_id, limit=pagination.limit, offset=pagination.offset
    )
    items = [CommentRead.model_validate(c) for c in comments]
    return Page.create(items, total, pagination)


@router.post("", response_model=CommentRead, status_code=status.HTTP_201_CREATED)
async def create_comment(
    task_id: uuid.UUID,
    data: CommentCreate,
    access: ProjectMember,
    current_user: CurrentUser,
    db: SessionDep,
) -> object:
    task = await _get_task_in_project(db, access, task_id)
    return await CommentService(db).create(task, current_user, data.body)


@router.delete("/{comment_id}", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
async def delete_comment(
    comment_id: uuid.UUID,
    _access: ProjectMember,
    current_user: CurrentUser,
    db: SessionDep,
) -> None:
    """Delete a comment (author or superuser only)."""
    await CommentService(db).delete(comment_id, current_user)
