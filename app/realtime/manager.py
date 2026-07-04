"""In-process WebSocket connection registry.

A ``ConnectionManager`` tracks the live WebSocket connections **in this process**,
grouped into "rooms" (here, one room per project id). It can broadcast a message
to every socket in a room that this process owns.

Crucially, this only knows about sockets connected to *this* worker. With multiple
workers, a change handled by worker A must still reach a client connected to
worker B — that cross-process fan-out is what ``pubsub.py`` adds on top.
"""

from __future__ import annotations

import asyncio
from collections import defaultdict

from starlette.websockets import WebSocket

from app.core.logging import get_logger

log = get_logger(__name__)


class ConnectionManager:
    def __init__(self) -> None:
        # room (project id string) -> set of connected sockets
        self._rooms: dict[str, set[WebSocket]] = defaultdict(set)
        # Guards mutation of the room map from concurrent connect/disconnect.
        self._lock = asyncio.Lock()

    async def connect(self, room: str, websocket: WebSocket) -> None:
        """Accept the socket and add it to the room."""
        await websocket.accept()
        async with self._lock:
            self._rooms[room].add(websocket)
        log.info("ws_connected", room=room, size=len(self._rooms[room]))

    async def disconnect(self, room: str, websocket: WebSocket) -> None:
        async with self._lock:
            self._rooms[room].discard(websocket)
            if not self._rooms[room]:
                self._rooms.pop(room, None)
        log.info("ws_disconnected", room=room)

    async def broadcast_local(self, room: str, message: dict) -> None:
        """Send ``message`` (as JSON) to every socket of ``room`` in this process.

        Dead sockets are collected and removed so a broken client can't wedge the
        broadcast loop.
        """
        sockets = list(self._rooms.get(room, set()))
        dead: list[WebSocket] = []
        for ws in sockets:
            try:
                await ws.send_json(message)
            except Exception:  # noqa: BLE001 - client vanished mid-send
                dead.append(ws)
        if dead:
            async with self._lock:
                for ws in dead:
                    self._rooms.get(room, set()).discard(ws)


# A single shared manager instance for the process (imported by the router + bridge).
manager = ConnectionManager()
