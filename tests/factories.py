"""Lightweight async data factories used by integration tests.

We keep these as plain helper functions (rather than ``factory-boy`` classes)
because our models are created through an async session — simple, explicit, and
easy to follow for a learning project. ``factory-boy`` is still listed as a dev
dependency so you can compare the approaches.
"""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.projects.models import Membership, Project, ProjectRole
from app.modules.tasks.models import Task, TaskPriority, TaskStatus
from app.modules.users.models import User


async def create_project(
    session: AsyncSession, owner: User, name: str = "Demo Project"
) -> Project:
    """Create a project and add ``owner`` as its OWNER member."""
    project = Project(name=name, description=None, owner_id=owner.id)
    session.add(project)
    await session.flush()
    session.add(Membership(project_id=project.id, user_id=owner.id, role=ProjectRole.OWNER))
    await session.commit()
    await session.refresh(project)
    return project


async def add_member(
    session: AsyncSession, project: Project, user: User, role: ProjectRole = ProjectRole.MEMBER
) -> Membership:
    membership = Membership(project_id=project.id, user_id=user.id, role=role)
    session.add(membership)
    await session.commit()
    await session.refresh(membership)
    return membership


async def create_task(
    session: AsyncSession,
    project: Project,
    creator: User,
    *,
    title: str = "A task",
    status: TaskStatus = TaskStatus.TODO,
    priority: TaskPriority = TaskPriority.MEDIUM,
    assignee_id: uuid.UUID | None = None,
) -> Task:
    task = Task(
        project_id=project.id,
        title=title,
        status=status,
        priority=priority,
        assignee_id=assignee_id,
        created_by_id=creator.id,
    )
    session.add(task)
    await session.commit()
    await session.refresh(task)
    return task
