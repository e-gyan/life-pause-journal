"""Authentication, tenant isolation, Neon Auth JWKS verification, and CSRF dependencies."""

from __future__ import annotations

import hmac
import secrets
from typing import Optional

from fastapi import Cookie, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.models import User
from app.security import generate_wrapped_dek, get_vault, hash_password, verify_session_token
from app.services.defaults import default_privacy_config, default_user_studio_config, load_default_pillars
from app.services.legal import CURRENT_TERMS_VERSION, user_needs_terms_acceptance
from app.services.neon_auth import verify_neon_jwt

SESSION_COOKIE_NAME = "lpj_session"
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


async def _resolve_user_from_neon_claims(db: AsyncSession, claims: dict) -> User | None:
    """Resolve or provision the encrypted tenant User record from verified Neon Auth JWT claims."""
    sub = str(claims.get("sub", "")).strip()
    email = str(claims.get("email", "")).strip().lower()
    name = str(claims.get("name", "")).strip() or "Journal Member"
    if not sub:
        return None

    vault = get_vault()
    if email:
        email_hash = vault.blind_index(email)
        res = await db.execute(select(User).where(User.email_hash == email_hash))
        user = res.scalar_one_or_none()
        if user is not None:
            return user

    res = await db.execute(select(User).where(User.id == sub))
    user = res.scalar_one_or_none()
    if user is not None:
        return user

    if not email:
        return None

    # Auto-provision tenant profile with per-user envelope encryption DEK
    _, wrapped_dek = generate_wrapped_dek()
    user_vault = vault.for_user_dek(wrapped_dek)
    user = User(
        id=sub[:36],
        email_hash=vault.blind_index(email),
        email_encrypted=user_vault.encrypt(email) or "",
        full_name_encrypted=user_vault.encrypt(name) or "",
        password_hash=hash_password(secrets.token_urlsafe(32)),
        timezone="UTC",
        business_role="Builder and Strategist",
        studio_config=default_user_studio_config(),
        pillars_config=load_default_pillars(),
        privacy_config=default_privacy_config(),
        token_version=1,
        dek_wrapped=wrapped_dek,
        encryption_version=2,
    )
    db.add(user)
    await db.commit()
    return user


async def get_current_auth(
    request: Request,
    db: AsyncSession = Depends(get_db),
    lpj_session: Optional[str] = Cookie(default=None),
    authorization: Optional[str] = Header(default=None),
    x_csrf_token: Optional[str] = Header(default=None),
) -> tuple[User, dict]:
    """Authenticate caller via session cookie, HMAC token, or Neon Auth JWKS JWT."""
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
    if payload and payload.get("sub"):
        if via_cookie and request.method.upper() in UNSAFE_METHODS:
            expected_csrf = str(payload.get("csrf", ""))
            if not x_csrf_token or not hmac.compare_digest(x_csrf_token, expected_csrf):
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid CSRF token.")

        result = await db.execute(select(User).where(User.id == payload["sub"]))
        user = result.scalar_one_or_none()
        if user is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account not found.")
        token_ver = int(payload.get("ver", 1))
        if token_ver != int(getattr(user, "token_version", 1) or 1):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session revoked. Please sign in again.",
            )
        # Force existing pre-policy active cookies to sign out and re-authenticate to read and agree to updated terms
        if user_needs_terms_acceptance(user) and int(payload.get("lg", 0)) != 1:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Our Terms of Service and Privacy Policy (v{CURRENT_TERMS_VERSION}) have been updated. Please sign in again to review and agree.",
                headers={"X-Reauth-Reason": "legal_policy_update"},
            )
        return user, payload

    # Fall through to Neon Managed Auth JWKS JWT verification for Bearer tokens
    if not via_cookie and get_settings().is_neon_auth_enabled():
        neon_claims = await verify_neon_jwt(token)
        if neon_claims:
            user = await _resolve_user_from_neon_claims(db, neon_claims)
            if user is not None:
                return user, {"sub": user.id, "auth_provider": "neon_auth", "csrf": ""}

    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired or invalid.")


async def get_current_user_allow_unaccepted(auth: tuple[User, dict] = Depends(get_current_auth)) -> User:
    """Allow authenticated access to legal consent, logout, and account erasure before terms are accepted."""
    return auth[0]


async def get_current_user(auth: tuple[User, dict] = Depends(get_current_auth)) -> User:
    """Enforce active Legal Terms and Privacy Policy consent across all workspace endpoints."""
    user = auth[0]
    if user_needs_terms_acceptance(user):
        raise HTTPException(
            status_code=status.HTTP_451_UNAVAILABLE_FOR_LEGAL_REASONS,
            detail=f"Please review and agree to the Terms of Service and Privacy Policy (v{CURRENT_TERMS_VERSION}) before continuing.",
        )
    return user
