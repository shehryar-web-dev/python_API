"""Project-scoped RBAC (authorization).

Authentication answers "who are you?" (``get_current_user``). Authorization
answers "are you allowed to do this *to this project*?" — which needs the user's
role in the specific project. That is why this lives with the projects domain, not
in the generic ``api/deps``.

Usage — a route requires at least ADMIN in the project from the path::

    @router.post("/{project_id}/members")
    async def add_member(access: ProjectAdmin, ...):
        # access.role is guaranteed >= ADMIN here
        ...

The dependency factory ``require_project_role`` reads ``project_id`` from the path,
loads the caller's membership, and enforces the minimum role. Superusers bypass
membership checks (platform admins).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends

from app.api.deps import CurrentUser, SessionDep
from app.core.exceptions import NotFoundError, PermissionDeniedError
from app.modules.projects.models import Membership, Project, ProjectRole
from app.modules.projects.repository import ProjectRepository

# Privilege ordering: a higher number outranks a lower one.
_ROLE_RANK: dict[ProjectRole, int] = {
    ProjectRole.MEMBER: 1,
    ProjectRole.ADMIN: 2,
    ProjectRole.OWNER: 3,
}


def role_at_least(role: ProjectRole, minimum: ProjectRole) -> bool:
    """True if ``role`` is at least as privileged as ``minimum``."""
    return _ROLE_RANK[role] >= _ROLE_RANK[minimum]


@dataclass
class ProjectAccess:
    """The result of a successful authorization check, passed to the handler.

    Carries the loaded ``project`` and the caller's effective ``role`` so the
    handler doesn't have to re-query them.
    """

    project: Project
    role: ProjectRole
    membership: Membership | None  # None for superusers acting without membership


def require_project_role(minimum: ProjectRole) -> object:
    """Build a dependency enforcing a minimum role in the path's project."""

    async def dependency(
        project_id: uuid.UUID,
        current_user: CurrentUser,
        db: SessionDep,
    ) -> ProjectAccess:
        repo = ProjectRepository(db)
        project = await repo.get(project_id)
        if project is None:
            raise NotFoundError("Project not found.")

        # Superusers are allowed everywhere (treated as OWNER-equivalent).
        if current_user.is_superuser:
            return ProjectAccess(project=project, role=ProjectRole.OWNER, membership=None)

        membership = await repo.get_membership(project_id, current_user.id)
        if membership is None:
            # Don't reveal existence to non-members: 404, not 403.
            raise NotFoundError("Project not found.")
        if not role_at_least(membership.role, minimum):
            raise PermissionDeniedError(
                f"This action requires at least the '{minimum.value}' role."
            )
        return ProjectAccess(project=project, role=membership.role, membership=membership)

    return dependency


# Convenience annotated aliases for the three privilege levels.
ProjectMember = Annotated[ProjectAccess, Depends(require_project_role(ProjectRole.MEMBER))]
ProjectAdmin = Annotated[ProjectAccess, Depends(require_project_role(ProjectRole.ADMIN))]
ProjectOwner = Annotated[ProjectAccess, Depends(require_project_role(ProjectRole.OWNER))]
