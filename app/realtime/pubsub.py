"""Redis pub/sub bridge — fans events out across all app worker processes.

Why this exists (a core distributed-systems lesson):
    ``ConnectionManager`` only sees sockets in its own process. If a task is
    updated by worker A, but the interested client is connected to worker B, a
    purely in-process broadcast would miss them.

Solution:
    * **Publish** every domain event to a single Redis channel.
    * Every app process runs a **subscriber** (started in the app lifespan) that
      listens on that channel and re-broadcasts each event to its *local* sockets.

So the flow is: event -> ``publish_event`` -> Redis -> every process's subscriber
-> ``manager.broadcast_local`` -> the right clients, wherever they're connected.
"""

from __future__ import annotations

import asyncio
import contextlib
import json

from redis.asyncio import Redis

from app.cache.client import redis_client
from app.core.logging import get_logger
from app.realtime.manager import manager

log = get_logger(__name__)

# Single channel; each message carries its own target room.
CHANNEL = "taskman:realtime"


async def publish_event(payload: dict) -> None:
    """Publish an event to Redis so every worker's subscriber receives it.

    ``payload`` must contain a ``"room"`` key (the project id) identifying who
    should receive it.
    """
    await redis_client.publish(CHANNEL, json.dumps(payload))


class PubSubBridge:
    """Long-lived subscriber that relays Redis messages to local WebSockets.

    Started/stopped by the application lifespan (``app.main``). Runs as a single
    background task per process.
    """

    def __init__(self, redis: Redis | None = None) -> None:
        self._redis = redis or redis_client
        self._task: asyncio.Task | None = None

    async def _run(self) -> None:
        pubsub = self._redis.pubsub()
        await pubsub.subscribe(CHANNEL)
        log.info("pubsub_subscribed", channel=CHANNEL)
        try:
            async for message in pubsub.listen():
                if message.get("type") != "message":
                    continue  # ignore subscribe/unsubscribe confirmations
                try:
                    payload = json.loads(message["data"])
                    room = payload.get("room")
                    if room:
                        await manager.broadcast_local(room, payload)
                except Exception:  # noqa: BLE001 - one bad message must not kill the loop
                    log.exception("pubsub_message_error")
        finally:
            await pubsub.unsubscribe(CHANNEL)
            await pubsub.aclose()

    def start(self) -> None:
        """Launch the subscriber loop as a background task."""
        if self._task is None:
            self._task = asyncio.create_task(self._run(), name="pubsub-bridge")

    async def stop(self) -> None:
        """Cancel the subscriber loop (called on shutdown)."""
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None


# Shared bridge instance managed by the app lifespan.
bridge = PubSubBridge()
