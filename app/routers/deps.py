"""Authentication, tenant isolation, and CSRF verification dependencies."""

from __future__ import annotations

import hmac
from typing import Optional

from fastapi import Cookie, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import User
from app.security import verify_session_token

SESSION_COOKIE_NAME = "lpj_session"
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


async def get_current_auth(
    request: Request,
    db: AsyncSession = Depends(get_db),
    lpj_session: Optional[str] = Cookie(default=None),
    authorization: Optional[str] = Header(default=None),
    x_csrf_token: Optional[str] = Header(default=None),
) -> tuple[User, dict]:
    """Authenticate caller, enforce CSRF on cookie sessions, and return tenant User."""
    token: Optional[str] = None
    via_cookie = False

    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    elif lpj_session:
        token = lpj_session
        via_cookie = True

    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")

    payload = verify_session_token(token)
    if not payload or not payload.get("sub"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired or invalid.")

    if via_cookie and request.method.upper() in UNSAFE_METHODS:
        expected_csrf = str(payload.get("csrf", ""))
        if not x_csrf_token or not hmac.compare_digest(x_csrf_token, expected_csrf):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid CSRF token.")

    result = await db.execute(select(User).where(User.id == payload["sub"]))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account not found.")
    return user, payload


async def get_current_user(auth: tuple[User, dict] = Depends(get_current_auth)) -> User:
    return auth[0]
