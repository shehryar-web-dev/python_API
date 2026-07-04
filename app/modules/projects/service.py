"""Project + membership business logic."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.modules.projects.models import Membership, Project, ProjectRole
from app.modules.projects.repository import ProjectRepository
from app.modules.projects.schemas import ProjectCreate, ProjectUpdate
from app.modules.users.models import User
from app.modules.users.repository import UserRepository


class ProjectService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = ProjectRepository(session)
        self.users = UserRepository(session)

    async def create(self, data: ProjectCreate, owner: User) -> Project:
        """Create a project and make the creator its OWNER member atomically.

        Both the project row and the owner membership are committed together — a
        unit of work. If either fails, neither is persisted.
        """
        project = Project(name=data.name, description=data.description, owner_id=owner.id)
        self.repo.add(project)
        # Flush to obtain project.id before creating the membership FK.
        await self.session.flush()
        self.repo.add_membership(
            Membership(project_id=project.id, user_id=owner.id, role=ProjectRole.OWNER)
        )
        await self.session.commit()
        await self.session.refresh(project)
        return project

    async def get(self, project_id: uuid.UUID) -> Project:
        project = await self.repo.get(project_id)
        if project is None:
            raise NotFoundError("Project not found.")
        return project

    async def list_for_user(
        self, user: User, *, limit: int, offset: int
    ) -> tuple[Sequence[Project], int]:
        return await self.repo.list_for_user(user.id, limit=limit, offset=offset)

    async def update(self, project: Project, data: ProjectUpdate) -> Project:
        if data.name is not None:
            project.name = data.name
        if data.description is not None:
            project.description = data.description
        await self.session.commit()
        await self.session.refresh(project)
        return project

    async def soft_delete(self, project: Project) -> None:
        """Mark the project deleted. A beat job later purges old soft-deletes."""
        from datetime import UTC, datetime

        project.deleted_at = datetime.now(UTC)
        await self.session.commit()

    # --- membership management ----------------------------------------------
    async def list_members(self, project_id: uuid.UUID) -> Sequence[Membership]:
        return await self.repo.get_members(project_id)

    async def add_member(
        self, project: Project, user_id: uuid.UUID, role: ProjectRole
    ) -> Membership:
        user = await self.users.get(user_id)
        if user is None:
            raise NotFoundError("User to add was not found.")
        if await self.repo.get_membership(project.id, user_id) is not None:
            raise ConflictError("User is already a member of this project.")
        membership = Membership(project_id=project.id, user_id=user_id, role=role)
        self.repo.add_membership(membership)
        await self.session.commit()
        await self.session.refresh(membership)
        return membership

    async def update_member_role(
        self, project: Project, user_id: uuid.UUID, role: ProjectRole
    ) -> Membership:
        membership = await self.repo.get_membership(project.id, user_id)
        if membership is None:
            raise NotFoundError("Membership not found.")
        membership.role = role
        await self.session.commit()
        await self.session.refresh(membership)
        return membership

    async def remove_member(self, project: Project, user_id: uuid.UUID) -> None:
        membership = await self.repo.get_membership(project.id, user_id)
        if membership is None:
            raise NotFoundError("Membership not found.")
        # Business rule: don't allow removing the last owner (would orphan the project).
        if membership.role is ProjectRole.OWNER and project.owner_id == user_id:
            raise ConflictError("Cannot remove the project owner.")
        await self.repo.delete_membership(membership)
        await self.session.commit()
