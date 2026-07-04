"""Tests for the realtime layer.

We test two robust slices:
* the ``ConnectionManager`` in isolation (connect / broadcast / disconnect), and
* the WebSocket endpoint's auth handshake rejecting missing/invalid tokens.

The full cross-worker pub/sub fan-out is verified manually (see the README's
WebSocket section) because it inherently needs multiple running processes.
"""

from __future__ import annotations

import uuid

import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.realtime.manager import ConnectionManager


class _FakeWebSocket:
    """Minimal stand-in recording what the manager sends."""

    def __init__(self) -> None:
        self.accepted = False
        self.sent: list[dict] = []

    async def accept(self) -> None:
        self.accepted = True

    async def send_json(self, data: dict) -> None:
        self.sent.append(data)


async def test_connection_manager_broadcasts_to_room() -> None:
    manager = ConnectionManager()
    ws = _FakeWebSocket()

    await manager.connect("room-1", ws)  # type: ignore[arg-type]
    assert ws.accepted

    await manager.broadcast_local("room-1", {"event": "hello"})
    assert ws.sent == [{"event": "hello"}]

    # After disconnect the socket no longer receives broadcasts.
    await manager.disconnect("room-1", ws)  # type: ignore[arg-type]
    await manager.broadcast_local("room-1", {"event": "again"})
    assert ws.sent == [{"event": "hello"}]


def test_ws_rejects_missing_and_invalid_token(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.db.session import get_db
    from app.main import app
    from app.realtime.pubsub import bridge

    # Keep the lifespan from touching Redis, and the auth-reject path from
    # touching the DB (rejection happens before any query).
    async def _anoop() -> None:
        return None

    async def _no_db():  # type: ignore[no-untyped-def]
        yield None

    monkeypatch.setattr(bridge, "start", lambda: None)
    monkeypatch.setattr(bridge, "stop", _anoop)
    app.dependency_overrides[get_db] = _no_db

    try:
        with TestClient(app) as tc:
            pid = uuid.uuid4()
            # No token -> handshake closes with our custom 4401 code.
            with (
                pytest.raises(WebSocketDisconnect) as no_token,
                tc.websocket_connect(f"/ws/projects/{pid}"),
            ):
                pass
            assert no_token.value.code == 4401

            # Garbage token -> also 4401.
            with (
                pytest.raises(WebSocketDisconnect) as bad_token,
                tc.websocket_connect(f"/ws/projects/{pid}?token=not-a-jwt"),
            ):
                pass
            assert bad_token.value.code == 4401
    finally:
        app.dependency_overrides.clear()
