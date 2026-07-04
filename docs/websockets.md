# WebSockets & Realtime

Clients get live project updates over a WebSocket at
`/ws/projects/{project_id}?token=<access_token>` (`app/realtime/`).

## The handshake (`realtime/router.py`)

1. **Authenticate** — browsers can't set an `Authorization` header on a WebSocket,
   so the access token is passed as a query parameter and validated during the
   handshake. Missing/invalid → close with code `4401`.
2. **Authorize** — the user must be a member of the project (superusers bypass).
   Not a member → `4403`; unknown project → `4404`.
3. **Join a room** — the socket is registered in the local `ConnectionManager`
   under `room = project_id`.

Inbound messages are ignored (this is a one-way notification channel), but reading
keeps the connection alive and detects disconnects.

## The distributed-systems problem

A `ConnectionManager` (`realtime/manager.py`) only knows about sockets **in its own
process**. Run two app workers and a client connected to worker B would miss an
event produced on worker A. Purely in-process broadcasting doesn't scale past one
worker.

## The fix: Redis pub/sub fan-out (`realtime/pubsub.py`)

```
event → publish_event() → Redis channel "taskman:realtime"
                              │
        ┌─────────────────────┼─────────────────────┐
     worker A sub          worker B sub          worker C sub
        │                     │                     │
   broadcast_local       broadcast_local       broadcast_local
   (its sockets)         (its sockets)         (its sockets)
```

* Every domain event is **published** to one Redis channel (each message carries
  its target `room`).
* Every app process runs a **subscriber** (a background task started in the app
  lifespan) that listens on that channel and re-broadcasts to *its* local sockets.

So an event reaches the right clients no matter which worker they're connected to.
The subscriber is cancelled cleanly on shutdown (graceful shutdown).

## How events get there

Task/comment changes go through `app/events/domain_events.py`'s `dispatch`, which
publishes to Redis (for realtime) and, for some events, also enqueues a Celery task
(e.g. assignment email). The service that changed the data doesn't know or care how
notifications happen.

## Verify it end-to-end

Because this needs multiple processes, verify manually:

```bash
docker compose up --scale api=2 --build   # two app workers behind... (see note)
# Connect a WS client to /ws/projects/{id}?token=... on one connection,
# mutate a task via the REST API, and observe the live event arrive.
```

A quick client (e.g. `websocat`, or the browser console `new WebSocket(url)`)
connected to a seeded project will receive `task.created` / `task.updated` /
`comment.added` messages as you hit the REST API. (For `--scale`, remove the
host port mapping on `api` or put it behind a load balancer; a single `api` is
enough to see events, two proves the Redis fan-out.)
