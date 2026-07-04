"""Integration tests for tasks: CRUD, filtering, assignment, status."""

from __future__ import annotations

from tests.conftest import API


async def _project_for(client, owner, auth_headers, name="Tasks Project"):
    resp = await client.post(f"{API}/projects", json={"name": name}, headers=auth_headers(owner))
    return resp.json()["id"]


async def test_task_crud_and_filtering(client, make_user, auth_headers) -> None:
    owner = await make_user(email="towner@example.com")
    headers = auth_headers(owner)
    pid = await _project_for(client, owner, auth_headers)

    # Create two tasks with different priorities.
    t1 = await client.post(
        f"{API}/projects/{pid}/tasks",
        json={"title": "High task", "priority": "high"},
        headers=headers,
    )
    assert t1.status_code == 201, t1.text
    await client.post(
        f"{API}/projects/{pid}/tasks",
        json={"title": "Low task", "priority": "low"},
        headers=headers,
    )

    # List all -> 2 items.
    all_tasks = await client.get(f"{API}/projects/{pid}/tasks", headers=headers)
    assert all_tasks.json()["total"] == 2

    # Filter by priority -> 1 item.
    filtered = await client.get(
        f"{API}/projects/{pid}/tasks?priority=high", headers=headers
    )
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["title"] == "High task"

    # Search by text.
    searched = await client.get(
        f"{API}/projects/{pid}/tasks?search=Low", headers=headers
    )
    assert searched.json()["total"] == 1


async def test_change_status_and_assign(client, make_user, auth_headers) -> None:
    owner = await make_user(email="sowner@example.com")
    member = await make_user(email="smember@example.com")
    headers = auth_headers(owner)
    pid = await _project_for(client, owner, auth_headers)

    # Add member so they can be assigned.
    await client.post(
        f"{API}/projects/{pid}/members",
        json={"user_id": str(member.id), "role": "member"},
        headers=headers,
    )
    task = await client.post(
        f"{API}/projects/{pid}/tasks", json={"title": "Do it"}, headers=headers
    )
    tid = task.json()["id"]

    # Change status.
    status_resp = await client.post(
        f"{API}/projects/{pid}/tasks/{tid}/status",
        json={"status": "in_progress"},
        headers=headers,
    )
    assert status_resp.status_code == 200
    assert status_resp.json()["status"] == "in_progress"
    # Updating bumps the optimistic-concurrency version.
    assert status_resp.json()["version"] == 2

    # Assign to member.
    assign_resp = await client.post(
        f"{API}/projects/{pid}/tasks/{tid}/assign",
        json={"assignee_id": str(member.id)},
        headers=headers,
    )
    assert assign_resp.status_code == 200
    assert assign_resp.json()["assignee_id"] == str(member.id)

    # Unassign (explicit null).
    unassign = await client.post(
        f"{API}/projects/{pid}/tasks/{tid}/assign",
        json={"assignee_id": None},
        headers=headers,
    )
    assert unassign.json()["assignee_id"] is None


async def test_optimistic_concurrency_conflict(client, make_user, auth_headers) -> None:
    owner = await make_user(email="cowner@example.com")
    headers = auth_headers(owner)
    pid = await _project_for(client, owner, auth_headers)
    task = await client.post(
        f"{API}/projects/{pid}/tasks", json={"title": "Racy"}, headers=headers
    )
    tid = task.json()["id"]

    # Supplying a stale expected_version is rejected as a conflict.
    resp = await client.patch(
        f"{API}/projects/{pid}/tasks/{tid}",
        json={"title": "New", "expected_version": 999},
        headers=headers,
    )
    assert resp.status_code == 409
