"""Pydantic schemas for the users domain — the API contract.

Schemas are deliberately separate from ORM models:

* **Input schemas** (``UserCreate``, ``UserUpdate``) validate + constrain what a
  client may send. ``password`` appears on input only.
* **Output schemas** (``UserRead``) define exactly what we return — crucially the
  password hash is *never* included. ``from_attributes=True`` lets us build a
  ``UserRead`` straight from an ORM ``User`` object.

This separation prevents over-posting (a client can't set ``is_superuser``) and
decouples the wire format from the storage schema.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserCreate(BaseModel):
    """Payload for registering / creating a user."""

    email: EmailStr
    password: str = Field(min_length=8, max_length=128, examples=["s3cret-passw0rd"])
    full_name: str = Field(min_length=1, max_length=255, examples=["Ada Lovelace"])


class UserUpdate(BaseModel):
    """Partial update of the current user's profile (all fields optional)."""

    full_name: str | None = Field(default=None, min_length=1, max_length=255)
    password: str | None = Field(default=None, min_length=8, max_length=128)


class UserRead(BaseModel):
    """Public representation of a user (no secrets)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str
    is_active: bool
    is_superuser: bool
    created_at: datetime
