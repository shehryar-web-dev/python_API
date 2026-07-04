# Caching

Redis is used for caching, the rate-limit store, and pub/sub. This doc covers the
**cache-aside** pattern (`app/cache/decorators.py`, used in
`app/modules/tasks/service.py`).

## Cache-aside

```
read:   cache hit?  → return cached
        cache miss? → compute from DB → store in cache → return
write:  mutate DB → invalidate affected cache keys
```

The app owns the caching logic (the cache is "aside" the database, not in front of
it). The example is the per-project **dashboard** (task counts by status), an
aggregate that's relatively expensive and read often.

```python
# read (app/modules/tasks/service.py)
cached = await cache_get(key)
if cached is not None:
    return {..., "cached": True}
counts = await self.repo.count_by_status(project_id)   # source of truth
await cache_set(key, counts, ttl=60)
```

Every mutating task operation calls `_invalidate_dashboard(project_id)` so the
next read recomputes. You can see this live: `GET .../tasks/dashboard` twice
(second is `cached: true`), then create a task, then read again (`cached: false`).

## Invalidation — the hard part

> "There are only two hard things in Computer Science: cache invalidation and
> naming things."

We keep it correct by:

* **Namespaced, predictable keys** — `dashboard:project:{id}` — so we know exactly
  what to invalidate.
* **Invalidating on every write path** — creation, update, assignment, deletion all
  clear the key. A cache that's never wrong is one that's aggressively invalidated.
* **A TTL as a safety net** — even if we ever miss an invalidation, stale data
  self-heals within 60s.

`invalidate_prefix` uses `SCAN` (not `KEYS`) so clearing a group of keys never
blocks Redis on a large keyspace.

## Why Redis (not in-process)?

With multiple app workers, an in-memory cache would be inconsistent (each worker
has its own copy) and the rate limiter would under-count. A shared Redis store
keeps caching *and* limits correct across the whole fleet. In tests we swap Redis
for `fakeredis` so caching behaviour is deterministic without a server.

## Values

Everything cached is JSON-encoded — human-readable and language-neutral. Don't
cache non-JSON-serializable objects (e.g. ORM instances); cache plain dicts/lists.
