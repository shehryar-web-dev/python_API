"""Idempotent demo-data seeder.

Populates a small, realistic dataset so you can explore the API immediately:
two users, a shared project with memberships, a few tasks, and a comment.

**Idempotent**: running it twice won't create duplicates — it checks for the
demo users first and exits early if they already exist. Run with ``make seed``
(or ``docker compose run --rm api python -m scripts.seed``).

Demo credentials:
    alice@example.com / password123   (project owner)
    bob@example.com   / password123   (project member)
"""

from __future__ import annotations

import asyncio

from app.core.security import hash_password
from app.db.session import SessionFactory
from app.modules.comments.models import Comment
from app.modules.projects.models import Membership, Project, ProjectRole
from app.modules.tasks.models import Task, TaskPriority, TaskStatus
from app.modules.users.models import User
from app.modules.users.repository import UserRepository

DEMO_PASSWORD = "password123"


async def seed() -> None:
    async with SessionFactory() as session:
        users = UserRepository(session)

        if await users.get_by_email("alice@example.com"):
            print("[seed] demo data already present — nothing to do.")
            return

        # --- users -----------------------------------------------------------
        alice = User(
            email="alice@example.com",
            hashed_password=hash_password(DEMO_PASSWORD),
            full_name="Alice Owner",
            is_superuser=True,  # also a platform superuser for exploring admin routes
        )
        bob = User(
            email="bob@example.com",
            hashed_password=hash_password(DEMO_PASSWORD),
            full_name="Bob Member",
        )
        session.add_all([alice, bob])
        await session.flush()  # assign ids

        # --- project + memberships ------------------------------------------
        project = Project(
            name="Website Redesign",
            description="Demo project seeded for exploration.",
            owner_id=alice.id,
        )
        session.add(project)
        await session.flush()
        session.add_all(
            [
                Membership(project_id=project.id, user_id=alice.id, role=ProjectRole.OWNER),
                Membership(project_id=project.id, user_id=bob.id, role=ProjectRole.MEMBER),
            ]
        )

        # --- tasks -----------------------------------------------------------
        task1 = Task(
            project_id=project.id,
            title="Design the landing page",
            description="Hero section + call to action.",
            status=TaskStatus.IN_PROGRESS,
            priority=TaskPriority.HIGH,
            assignee_id=bob.id,
            created_by_id=alice.id,
        )
        task2 = Task(
            project_id=project.id,
            title="Set up CI pipeline",
            status=TaskStatus.TODO,
            priority=TaskPriority.MEDIUM,
            created_by_id=alice.id,
        )
        session.add_all([task1, task2])
        await session.flush()

        # --- comment ---------------------------------------------------------
        session.add(
            Comment(
                task_id=task1.id,
                author_id=alice.id,
                body="Let's use the new brand colours here.",
            )
        )

        await session.commit()
        print("[seed] created demo users, project, tasks, and a comment.")
        print("[seed] login: alice@example.com / password123 (owner + superuser)")
        print("[seed] login: bob@example.com   / password123 (member)")


if __name__ == "__main__":
    asyncio.run(seed())
