"""Integration tests for projects + membership + RBAC."""

from __future__ import annotations

from tests.conftest import API


async def test_create_and_list_projects(client, make_user, auth_headers) -> None:
    owner = await make_user(email="owner@example.com")
    headers = auth_headers(owner)

    created = await client.post(
        f"{API}/projects",
        json={"name": "Apollo", "description": "Moon mission"},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    assert created.json()["name"] == "Apollo"

    listing = await client.get(f"{API}/projects", headers=headers)
    assert listing.status_code == 200
    body = listing.json()
    assert body["total"] == 1
    assert body["items"][0]["name"] == "Apollo"


async def test_non_member_cannot_see_project(client, make_user, auth_headers) -> None:
    owner = await make_user(email="o1@example.com")
    outsider = await make_user(email="out@example.com")

    project = await client.post(
        f"{API}/projects", json={"name": "Secret"}, headers=auth_headers(owner)
    )
    pid = project.json()["id"]

    # Outsider is not a member -> 404 (we don't reveal existence).
    resp = await client.get(f"{API}/projects/{pid}", headers=auth_headers(outsider))
    assert resp.status_code == 404


async def test_member_cannot_add_members_but_admin_can(client, make_user, auth_headers) -> None:
    owner = await make_user(email="o2@example.com")
    member = await make_user(email="m2@example.com")
    newbie = await make_user(email="n2@example.com")

    project = await client.post(
        f"{API}/projects", json={"name": "Gemini"}, headers=auth_headers(owner)
    )
    pid = project.json()["id"]

    # Owner adds `member` as a plain MEMBER.
    add_member = await client.post(
        f"{API}/projects/{pid}/members",
        json={"user_id": str(member.id), "role": "member"},
        headers=auth_headers(owner),
    )
    assert add_member.status_code == 201

    # A MEMBER lacks the ADMIN role required to add others -> 403.
    forbidden = await client.post(
        f"{API}/projects/{pid}/members",
        json={"user_id": str(newbie.id), "role": "member"},
        headers=auth_headers(member),
    )
    assert forbidden.status_code == 403


async def test_owner_can_update_and_delete_project(client, make_user, auth_headers) -> None:
    owner = await make_user(email="o3@example.com")
    headers = auth_headers(owner)
    project = await client.post(f"{API}/projects", json={"name": "Old"}, headers=headers)
    pid = project.json()["id"]

    updated = await client.patch(
        f"{API}/projects/{pid}", json={"name": "New"}, headers=headers
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "New"

    deleted = await client.delete(f"{API}/projects/{pid}", headers=headers)
    assert deleted.status_code == 204

    # Soft-deleted project is no longer retrievable.
    gone = await client.get(f"{API}/projects/{pid}", headers=headers)
    assert gone.status_code == 404
