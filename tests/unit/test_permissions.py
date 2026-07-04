"""Unit tests for the RBAC role comparison."""

from __future__ import annotations

from app.modules.projects.models import ProjectRole
from app.modules.projects.permissions import role_at_least


def test_owner_outranks_everyone() -> None:
    assert role_at_least(ProjectRole.OWNER, ProjectRole.MEMBER)
    assert role_at_least(ProjectRole.OWNER, ProjectRole.ADMIN)
    assert role_at_least(ProjectRole.OWNER, ProjectRole.OWNER)


def test_member_is_lowest() -> None:
    assert role_at_least(ProjectRole.MEMBER, ProjectRole.MEMBER)
    assert not role_at_least(ProjectRole.MEMBER, ProjectRole.ADMIN)
    assert not role_at_least(ProjectRole.MEMBER, ProjectRole.OWNER)


def test_admin_is_middle() -> None:
    assert role_at_least(ProjectRole.ADMIN, ProjectRole.MEMBER)
    assert role_at_least(ProjectRole.ADMIN, ProjectRole.ADMIN)
    assert not role_at_least(ProjectRole.ADMIN, ProjectRole.OWNER)
