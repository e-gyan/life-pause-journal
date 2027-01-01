"""Privacy-first Google OAuth 2.0 + PKCE sign-in fetching strictly the user's Full Name only."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any
from urllib.parse import urlencode

import httpx

from app.config import get_settings

GOOGLE_AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_ENDPOINT = "https://openidconnect.googleapis.com/v1/userinfo"

# Strictly minimal OIDC scope: NEVER requests 'email'
GOOGLE_MINIMAL_SCOPES = ("openid", "profile")
GOOGLE_STATE_COOKIE_NAME = "lpj_google_oauth"
GOOGLE_STATE_TTL_SEC = 600


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64url_decode(val: str) -> bytes:
    padded = val + "=" * (-len(val) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii"))


def _sign_state_payload(payload: dict[str, Any]) -> str:
    settings = get_settings()
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    body = _b64url_encode(raw)
    sig = hmac.new(settings.resolved_session_secret(), body.encode("ascii"), hashlib.sha256).digest()
    return f"{body}.{_b64url_encode(sig)}"


def _verify_state_payload(token: str) -> dict[str, Any] | None:
    try:
        body, sig_b64 = token.split(".", 1)
        settings = get_settings()
        expected = hmac.new(settings.resolved_session_secret(), body.encode("ascii"), hashlib.sha256).digest()
        if not hmac.compare_digest(sig_b64, _b64url_encode(expected)):
            return None
        payload = json.loads(_b64url_decode(body).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def google_oauth_status() -> dict[str, Any]:
    """Report whether Google Sign-In is ready via Direct OAuth or Neon Managed Better Auth."""
    settings = get_settings()
    if settings.is_google_oauth_enabled():
        return {
            "configured": True,
            "mode": "direct",
            "neon_auth_base_url": None,
            "scopes": list(GOOGLE_MINIMAL_SCOPES),
            "fields": ["full_name"],
        }
    if settings.is_neon_auth_enabled():
        return {
            "configured": True,
            "mode": "neon_auth",
            "neon_auth_base_url": settings.neon_auth_base_url.strip().rstrip("/"),
            "scopes": list(GOOGLE_MINIMAL_SCOPES),
            "fields": ["full_name"],
        }
    return {
        "configured": False,
        "mode": "unconfigured",
        "neon_auth_base_url": None,
        "scopes": list(GOOGLE_MINIMAL_SCOPES),
        "fields": ["full_name"],
    }


def build_google_authorize_request(*, redirect_uri: str) -> tuple[str, str]:
    """Build Google OAuth 2.0 + PKCE (S256) redirect URL and signed HttpOnly state cookie value."""
    settings = get_settings()
    if not settings.is_google_oauth_enabled():
        raise RuntimeError(
            "Google Sign-In is not configured yet. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in environment settings."
        )

    state = secrets.token_urlsafe(24)
    code_verifier = secrets.token_urlsafe(48)
    code_challenge = _b64url_encode(hashlib.sha256(code_verifier.encode("ascii")).digest())

    cookie_val = _sign_state_payload(
        {
            "state": state,
            "verifier": code_verifier,
            "redirect_uri": redirect_uri,
            "exp": int(time.time()) + GOOGLE_STATE_TTL_SEC,
        }
    )

    params = {
        "client_id": settings.google_client_id.strip(),
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(GOOGLE_MINIMAL_SCOPES),
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    return f"{GOOGLE_AUTH_ENDPOINT}?{urlencode(params)}", cookie_val


def _extract_name_only_from_claims(claims: dict[str, Any]) -> tuple[str, str]:
    """Extract ONLY opaque subject ID and Full Name; explicitly discard email, photo, and every other field."""
    google_sub = str(claims.get("sub") or "").strip()
    if not google_sub:
        raise ValueError("Google response did not include a valid account identifier.")
    raw_name = str(claims.get("name") or "").strip()
    if not raw_name:
        given = str(claims.get("given_name") or "").strip()
        family = str(claims.get("family_name") or "").strip()
        raw_name = f"{given} {family}".strip()
    full_name = " ".join(raw_name.split())[:120] or "Google Member"
    return google_sub, full_name


async def exchange_google_code_for_name_only(
    *,
    code: str,
    state: str,
    signed_state_cookie: str,
) -> tuple[str, str]:
    """Validate PKCE state, exchange code with Google, and return strictly (google_sub, full_name)."""
    settings = get_settings()
    if not settings.is_google_oauth_enabled():
        raise ValueError("Google Sign-In is not configured on this server.")

    saved = _verify_state_payload(signed_state_cookie or "")
    if not saved or not hmac.compare_digest(str(saved.get("state", "")), str(state or "")):
        raise ValueError("Google sign-in session expired or failed verification. Please try again.")

    redirect_uri = str(saved.get("redirect_uri") or "")
    code_verifier = str(saved.get("verifier") or "")
    if not redirect_uri or not code_verifier:
        raise ValueError("Invalid Google sign-in state.")

    async with httpx.AsyncClient(timeout=12.0) as client:
        token_res = await client.post(
            GOOGLE_TOKEN_ENDPOINT,
            data={
                "code": code,
                "client_id": settings.google_client_id.strip(),
                "client_secret": settings.google_client_secret.strip(),
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
                "code_verifier": code_verifier,
            },
            headers={"Accept": "application/json"},
        )
        if token_res.status_code != 200:
            raise ValueError("Google token exchange failed. Please try signing in again.")
        token_data = token_res.json()

        access_token = str(token_data.get("access_token") or "").strip()
        if not access_token:
            raise ValueError("Google did not return an access token.")

        userinfo_res = await client.get(
            GOOGLE_USERINFO_ENDPOINT,
            headers={"Authorization": f"Bearer {access_token}", "Accept": "application/json"},
        )
        if userinfo_res.status_code != 200:
            raise ValueError("Unable to retrieve your name from Google.")
        profile_claims = userinfo_res.json()

    return _extract_name_only_from_claims(profile_claims)
