# Authentication & Authorization

Two different questions:

* **Authentication** — *who are you?* (`app/core/security.py`, `app/api/deps.py`)
* **Authorization** — *are you allowed to do this?* (`app/modules/projects/permissions.py`)

## Passwords

Hashed with **Argon2id** via `pwdlib` (`app/core/security.py`). Argon2 is
memory-hard, making brute-force expensive, and won the Password Hashing
Competition. We store only the hash (which embeds a random salt + parameters) —
never plaintext. Two hashes of the same password differ; both verify.

## Tokens: access + refresh

| Token | Lifetime | Stored server-side? | Used for |
|---|---|---|---|
| access | minutes | no (stateless) | every API request |
| refresh | days | yes (its `jti`) | getting a new access token |

Access tokens are stateless: we trust a valid signature. Keeping them short-lived
limits the damage of a leak. Refresh tokens are long-lived, so we track them to
allow **rotation** and **revocation**.

### Refresh-token rotation (`app/modules/auth/service.py`)

1. On **login**, issue an access + refresh pair; persist the refresh token's `jti`.
2. On **refresh**, verify the token, check its `jti` is stored + not revoked + not
   expired, then **revoke it and issue a brand-new pair**.
3. On **logout**, revoke the presented refresh token.

Because each refresh token is single-use, a stolen-then-rotated token is useless,
and reuse is detectable (its `jti` is already revoked). Try it:

```
login → refresh (ok) → refresh with the SAME old token (401 revoked)
```

## Authorizing requests

`get_current_user` (`app/api/deps.py`) decodes the bearer **access** token
(rejecting expired/tampered/wrong-type tokens with 401), loads the user, and
checks they're active. Routes declare `CurrentUser` to require authentication.

## Project RBAC (`app/modules/projects/permissions.py`)

Authorization needs the user's role *in a specific project*, so it lives with the
projects domain. `require_project_role(minimum)` is a dependency factory that:

1. loads the project from the path's `project_id` (404 if missing),
2. finds the caller's `Membership` (non-members get 404, not 403 — we don't reveal
   existence),
3. enforces the minimum role (owner > admin > member), else 403.

Routes then just declare the level they need:

```python
async def add_member(access: ProjectAdmin, ...): ...   # guaranteed admin+
```

Superusers (`is_superuser`) bypass membership checks — platform administrators.

## Hardening included

* **Rate limiting** on auth endpoints (stricter than the global default) to blunt
  brute-force — `app/core/rate_limit.py`.
* **Security headers** + CORS — `app/core/middleware.py`, `app/main.py`.
* **Generic auth errors** — we don't reveal whether the email or the password was
  wrong.
