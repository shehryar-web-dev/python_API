"""WebSocket endpoint for live project updates.

Clients connect to ``/ws/projects/{project_id}?token=<access_token>`` and receive
a live stream of task/comment events for that project. The flow:

1. **Authenticate** — WebSockets can't send an ``Authorization`` header from the
   browser API, so the access token is passed as a query parameter and validated
   during the handshake.
2. **Authorize** — verify the user is a member of the project (superusers bypass).
3. **Join the room** — register the socket in the local ``ConnectionManager``.
   Events published to Redis (by any worker) are fanned out to this socket by the
   pub/sub bridge.

We use custom close codes (4401/4403/4404) so a client can tell *why* it was
rejected. Inbound messages are ignored — this is a one-way notification channel —
but reading keeps the connection alive and detects disconnects.
"""

from __future__ import annotations

import uuid

import jwt
from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.core.security import TokenType, decode_token
from app.db.session import get_db
from app.modules.projects.repository import ProjectRepository
from app.modules.users.repository import UserRepository
from app.realtime.manager import manager

log = get_logger(__name__)
router = APIRouter(tags=["realtime"])

# Custom WebSocket close codes (4000-4999 is the app-defined range).
WS_UNAUTHORIZED = 4401
WS_FORBIDDEN = 4403
WS_NOT_FOUND = 4404


@router.websocket("/ws/projects/{project_id}")
async def project_ws(
    websocket: WebSocket,
    project_id: uuid.UUID,
    token: str | None = Query(default=None, description="A valid access token"),
    db: AsyncSession = Depends(get_db),
) -> None:
    # --- 1. Authenticate ----------------------------------------------------
    if not token:
        await websocket.close(code=WS_UNAUTHORIZED)
        return
    try:
        payload = decode_token(token, expected_type=TokenType.ACCESS)
        user_id = uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        await websocket.close(code=WS_UNAUTHORIZED)
        return

    user = await UserRepository(db).get(user_id)
    if user is None or not user.is_active:
        await websocket.close(code=WS_UNAUTHORIZED)
        return

    # --- 2. Authorize (project membership) ----------------------------------
    repo = ProjectRepository(db)
    project = await repo.get(project_id)
    if project is None:
        await websocket.close(code=WS_NOT_FOUND)
        return
    if not user.is_superuser and await repo.get_membership(project_id, user_id) is None:
        await websocket.close(code=WS_FORBIDDEN)
        return

    # --- 3. Join the room ---------------------------------------------------
    room = str(project_id)
    await manager.connect(room, websocket)
    try:
        await websocket.send_json({"type": "connected", "room": room})
        # We don't expect inbound messages, but receiving keeps the socket open
        # and lets us detect a disconnect promptly.
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await manager.disconnect(room, websocket)
