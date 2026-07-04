"""Central import point that registers every ORM model on ``Base.metadata``.

SQLAlchemy only knows about a model once its module has been imported. Alembic's
autogenerate compares the live database against ``Base.metadata``, so every model
must be imported before autogen runs. Importing this one module pulls them all
in. It is also imported by the seed script and anywhere the full metadata is
needed.

The ``# noqa: F401`` comments silence "imported but unused" — the import itself
is the point (it triggers registration).
"""

from __future__ import annotations

from app.db.base import Base
from app.modules.auth.models import RefreshToken  # noqa: F401
from app.modules.comments.models import Comment  # noqa: F401
from app.modules.projects.models import Membership, Project  # noqa: F401
from app.modules.tasks.models import Task  # noqa: F401
from app.modules.users.models import User  # noqa: F401

__all__ = [
    "Base",
    "Comment",
    "Membership",
    "Project",
    "RefreshToken",
    "Task",
    "User",
]
