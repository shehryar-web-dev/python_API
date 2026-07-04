"""Integration tests for the full authentication lifecycle."""

from __future__ import annotations

import httpx

from tests.conftest import API


async def test_register_login_me_flow(client: httpx.AsyncClient) -> None:
    # Register
    resp = await client.post(
        f"{API}/auth/register",
        json={"email": "ada@example.com", "password": "password123", "full_name": "Ada"},
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["email"] == "ada@example.com"
    assert "hashed_password" not in resp.json()  # secret never leaks

    # Duplicate registration -> 409 conflict
    dup = await client.post(
        f"{API}/auth/register",
        json={"email": "ada@example.com", "password": "password123", "full_name": "Ada"},
    )
    assert dup.status_code == 409

    # Login (OAuth2 password form)
    login = await client.post(
        f"{API}/auth/login",
        data={"username": "ada@example.com", "password": "password123"},
    )
    assert login.status_code == 200, login.text
    tokens = login.json()
    assert tokens["token_type"] == "bearer"

    # Access a protected route with the access token
    me = await client.get(
        f"{API}/users/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == "ada@example.com"


async def test_login_with_wrong_password_is_401(client: httpx.AsyncClient) -> None:
    await client.post(
        f"{API}/auth/register",
        json={"email": "grace@example.com", "password": "password123", "full_name": "Grace"},
    )
    resp = await client.post(
        f"{API}/auth/login",
        data={"username": "grace@example.com", "password": "WRONG"},
    )
    assert resp.status_code == 401


async def test_protected_route_requires_token(client: httpx.AsyncClient) -> None:
    resp = await client.get(f"{API}/users/me")
    assert resp.status_code == 401


async def test_refresh_rotates_and_revokes_old_token(client: httpx.AsyncClient) -> None:
    await client.post(
        f"{API}/auth/register",
        json={"email": "linus@example.com", "password": "password123", "full_name": "Linus"},
    )
    login = await client.post(
        f"{API}/auth/login",
        data={"username": "linus@example.com", "password": "password123"},
    )
    old_refresh = login.json()["refresh_token"]

    # First refresh succeeds and returns a new pair.
    r1 = await client.post(f"{API}/auth/refresh", json={"refresh_token": old_refresh})
    assert r1.status_code == 200
    assert r1.json()["refresh_token"] != old_refresh

    # Reusing the now-rotated (revoked) refresh token fails.
    r2 = await client.post(f"{API}/auth/refresh", json={"refresh_token": old_refresh})
    assert r2.status_code == 401


async def test_logout_revokes_refresh_token(client: httpx.AsyncClient) -> None:
    await client.post(
        f"{API}/auth/register",
        json={"email": "dennis@example.com", "password": "password123", "full_name": "Dennis"},
    )
    login = await client.post(
        f"{API}/auth/login",
        data={"username": "dennis@example.com", "password": "password123"},
    )
    refresh = login.json()["refresh_token"]

    logout = await client.post(f"{API}/auth/logout", json={"refresh_token": refresh})
    assert logout.status_code == 204

    # The refresh token no longer works.
    after = await client.post(f"{API}/auth/refresh", json={"refresh_token": refresh})
    assert after.status_code == 401
