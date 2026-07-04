"""Integration test for the cache-aside dashboard + write invalidation."""

from __future__ import annotations

from tests.conftest import API


async def test_dashboard_caches_then_invalidates(client, make_user, auth_headers) -> None:
    owner = await make_user(email="dash@example.com")
    headers = auth_headers(owner)
    project = await client.post(
        f"{API}/projects", json={"name": "Dash"}, headers=headers
    )
    pid = project.json()["id"]

    # First read computes from the DB (cache miss).
    first = await client.get(f"{API}/projects/{pid}/tasks/dashboard", headers=headers)
    assert first.status_code == 200
    assert first.json()["cached"] is False

    # Second read within TTL is served from the cache (cache hit).
    second = await client.get(f"{API}/projects/{pid}/tasks/dashboard", headers=headers)
    assert second.json()["cached"] is True

    # A write (creating a task) must invalidate the cached dashboard...
    await client.post(
        f"{API}/projects/{pid}/tasks", json={"title": "New task"}, headers=headers
    )
    # ...so the next read is a miss again and reflects the new task.
    third = await client.get(f"{API}/projects/{pid}/tasks/dashboard", headers=headers)
    assert third.json()["cached"] is False
    assert third.json()["counts"] == {"todo": 1}
