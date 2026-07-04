"""Auth HTTP routes: register, login, refresh, logout.

Two teaching points visible here:

* **OAuth2 password flow** — ``/login`` consumes an ``OAuth2PasswordRequestForm``
  (``username``/``password`` form fields) so it plugs straight into Swagger UI's
  "Authorize" button. We treat ``username`` as the email.
* **Rate limiting** — the auth endpoints get a *stricter* limit than the global
  default (brute-force protection). The ``@limiter.limit`` decorator requires the
  endpoint to accept ``request: Request``.

Note: this module deliberately avoids ``from __future__ import annotations``. The
slowapi ``@limiter.limit`` wrapper stops FastAPI from resolving *deferred* (string)
annotations, which would make it misread the ``data: UserCreate`` body as a query
parameter. Concrete annotations keep body detection working.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from fastapi.security import OAuth2PasswordRequestForm

from app.api.deps import SessionDep
from app.core.config import get_settings
from app.core.rate_limit import limiter
from app.modules.auth.schemas import LogoutRequest, RefreshRequest, TokenPair
from app.modules.auth.service import AuthService
from app.modules.users.schemas import UserCreate, UserRead

router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()


@router.post(
    "/register",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new account",
)
@limiter.limit(settings.rate_limit_auth)
async def register(request: Request, data: UserCreate, db: SessionDep) -> object:
    """Create a new user account. Returns the public user representation."""
    return await AuthService(db).register(data)


@router.post("/login", response_model=TokenPair, summary="Log in (OAuth2 password flow)")
@limiter.limit(settings.rate_limit_auth)
async def login(
    request: Request,
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: SessionDep,
) -> TokenPair:
    """Exchange email + password for an access/refresh token pair."""
    return await AuthService(db).login(form.username, form.password)


@router.post("/refresh", response_model=TokenPair, summary="Rotate tokens")
@limiter.limit(settings.rate_limit_auth)
async def refresh(request: Request, body: RefreshRequest, db: SessionDep) -> TokenPair:
    """Exchange a valid refresh token for a new pair (old refresh token revoked)."""
    return await AuthService(db).refresh(body.refresh_token)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,  # 204 responses carry no body
    summary="Log out",
)
async def logout(body: LogoutRequest, db: SessionDep) -> None:
    """Revoke the given refresh token."""
    await AuthService(db).logout(body.refresh_token)
