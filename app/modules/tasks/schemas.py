"""Task schemas + a filter/sort params dependency.

Note: this module intentionally does NOT use ``from __future__ import annotations``.
``TaskFilters`` is a FastAPI query-param dependency whose ``Annotated[..., Query()]``
fields must be *real* objects at import time; deferred (string) annotations break
Pydantic's resolution of them.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Annotated

from fastapi import Query
from pydantic import BaseModel, ConfigDict, Field

from app.modules.tasks.models import TaskPriority, TaskStatus


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300, examples=["Write the API docs"])
    description: str | None = Field(default=None, max_length=10000)
    priority: TaskPriority = TaskPriority.MEDIUM
    due_date: datetime | None = None
    assignee_id: uuid.UUID | None = None


class TaskUpdate(BaseModel):
    """Partial update. ``expected_version`` enables optimistic concurrency: if set
    and it doesn't match the stored version, the update is rejected as a conflict."""

    title: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=10000)
    priority: TaskPriority | None = None
    status: TaskStatus | None = None
    due_date: datetime | None = None
    assignee_id: uuid.UUID | None = None
    expected_version: int | None = Field(
        default=None, description="If provided, must equal the task's current version"
    )


class TaskAssign(BaseModel):
    assignee_id: uuid.UUID | None = Field(description="User to assign, or null to unassign")


class TaskStatusUpdate(BaseModel):
    status: TaskStatus


class TaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    title: str
    description: str | None
    status: TaskStatus
    priority: TaskPriority
    due_date: datetime | None
    assignee_id: uuid.UUID | None
    created_by_id: uuid.UUID
    version: int
    created_at: datetime
    updated_at: datetime


class TaskSortField(str, Enum):
    CREATED_AT = "created_at"
    DUE_DATE = "due_date"
    PRIORITY = "priority"
    STATUS = "status"
    TITLE = "title"


@dataclass
class TaskFilters:
    """Query params for filtering + sorting a task list. Used as a dependency so
    every filter is documented in OpenAPI and validated by FastAPI."""

    status: Annotated[TaskStatus | None, Query(description="Filter by status")] = None
    priority: Annotated[TaskPriority | None, Query(description="Filter by priority")] = None
    assignee_id: Annotated[uuid.UUID | None, Query(description="Filter by assignee")] = None
    search: Annotated[str | None, Query(description="Match title/description")] = None
    sort_by: Annotated[TaskSortField, Query(description="Sort field")] = TaskSortField.CREATED_AT
    descending: Annotated[bool, Query(description="Sort descending")] = True
