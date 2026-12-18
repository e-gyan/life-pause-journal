"""Neon Managed Better Auth HTTP bridge and JWKS JWT verification."""

from __future__ import annotations

import asyncio
from functools import lru_cache
from typing import Any
from urllib.parse import urlsplit

import httpx
import jwt
from jwt import PyJWKClient

from app.config import get_settings


@lru_cache(maxsize=2)
def _jwk_client(jwks_url: str) -> PyJWKClient:
    return PyJWKClient(jwks_url, cache_keys=True, lifespan=300)


def reset_jwks_cache() -> None:
    _jwk_client.cache_clear()


def _origin_for(url: str) -> str:
    parsed = urlsplit(url)
    return f"{parsed.scheme}://{parsed.netloc}"


def _auth_headers(origin: str | None = None) -> dict[str, str]:
    settings = get_settings()
    resolved_origin = origin or _origin_for(settings.neon_auth_base_url)
    return {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Origin": resolved_origin,
    }


async def verify_neon_jwt(token: str) -> dict[str, Any] | None:
    """Verify a Neon Managed Better Auth JWT cryptographically against NEON_AUTH_JWKS_URL."""
    settings = get_settings()
    if not settings.is_neon_auth_enabled():
        return None
    jwks_url = settings.neon_auth_jwks_url.strip()
    expected_origin = _origin_for(settings.neon_auth_base_url.strip())

    def _decode() -> dict[str, Any]:
        client = _jwk_client(jwks_url)
        signing_key = client.get_signing_key_from_jwt(token)
        return jwt.decode(
            token,
            signing_key.key,
            algorithms=["EdDSA", "RS256", "ES256"],
            issuer=expected_origin,
            audience=expected_origin,
        )

    try:
        return await asyncio.to_thread(_decode)
    except Exception:
        return None


async def neon_auth_sign_up(
    *,
    email: str,
    password: str,
    name: str,
    origin: str | None = None,
) -> dict[str, Any]:
    """Create a user in Neon Managed Better Auth and return user info and JWT when available."""
    settings = get_settings()
    if not settings.is_neon_auth_enabled():
        return {"enabled": False, "ok": False}

    base = settings.neon_auth_base_url.strip().rstrip("/")
    headers = _auth_headers(origin)

    try:
        async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
            res = await client.post(
                f"{base}/sign-up/email",
                headers=headers,
                json={"email": email.strip().lower(), "password": password, "name": name.strip()},
            )
            if res.status_code not in {200, 201}:
                return {"enabled": True, "ok": False, "status_code": res.status_code, "detail": res.text[:240]}

            data = res.json() if res.content else {}
            token_val = await _fetch_jwt_with_cookies(client, base, headers)
            return {
                "enabled": True,
                "ok": True,
                "user": data.get("user") or {},
                "token": token_val,
            }
    except Exception as exc:
        return {"enabled": True, "ok": False, "detail": str(exc)[:200]}


async def neon_auth_sign_in(
    *,
    email: str,
    password: str,
    origin: str | None = None,
) -> dict[str, Any]:
    """Authenticate credentials against Neon Managed Better Auth and retrieve a signed JWT."""
    settings = get_settings()
    if not settings.is_neon_auth_enabled():
        return {"enabled": False, "ok": False}

    base = settings.neon_auth_base_url.strip().rstrip("/")
    headers = _auth_headers(origin)

    try:
        async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
            res = await client.post(
                f"{base}/sign-in/email",
                headers=headers,
                json={"email": email.strip().lower(), "password": password},
            )
            if res.status_code != 200:
                return {"enabled": True, "ok": False, "status_code": res.status_code, "detail": res.text[:240]}

            data = res.json() if res.content else {}
            token_val = await _fetch_jwt_with_cookies(client, base, headers)
            return {
                "enabled": True,
                "ok": True,
                "user": data.get("user") or {},
                "token": token_val,
            }
    except Exception as exc:
        return {"enabled": True, "ok": False, "detail": str(exc)[:200]}


async def _fetch_jwt_with_cookies(client: httpx.AsyncClient, base: str, headers: dict[str, str]) -> str | None:
    """Exchange the active Better Auth session cookie for a short-lived signed JWT."""
    try:
        token_res = await client.get(
            f"{base}/token",
            headers={"Origin": headers["Origin"], "Accept": "application/json"},
        )
        if token_res.status_code == 200 and token_res.content:
            body = token_res.json()
            token = body.get("token")
            if isinstance(token, str) and token:
                return token
    except Exception:
        return None
    return None


async def check_neon_auth_health() -> dict[str, Any]:
    """Verify Neon Auth JWKS endpoint reachability."""
    settings = get_settings()
    if not settings.is_neon_auth_enabled():
        return {"enabled": False, "status": "local_only"}
    jwks_url = settings.neon_auth_jwks_url.strip()
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            res = await client.get(jwks_url)
            if res.status_code != 200:
                return {"enabled": True, "status": "error", "http_status": res.status_code}
            keys = res.json().get("keys", [])
            return {
                "enabled": True,
                "status": "ready",
                "base_url": settings.neon_auth_base_url.strip(),
                "jwks_keys": len(keys),
            }
    except Exception as exc:
        return {"enabled": True, "status": "error", "detail": str(exc)[:180]}
