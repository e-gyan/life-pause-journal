"""Server-side client for Neon Functions and Neon Realtime query sealing."""

from __future__ import annotations

import hashlib
import hmac
import time
from typing import Any

import httpx

from app.config import get_settings


def _sign_pulse_request(user_id: str, secret: str) -> dict[str, str]:
    ts = str(int(time.time()))
    payload = f"{ts}.{user_id}".encode("utf-8")
    sig = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    return {
        "X-Pulse-Timestamp": ts,
        "X-Pulse-User-Id": user_id,
        "X-Pulse-Signature": sig,
    }


async def check_neon_function_health() -> dict[str, Any]:
    """Check live health of the deployed Neon Function."""
    settings = get_settings()
    fn_url = settings.neon_function_url()
    if not fn_url:
        return {"enabled": False, "status": "unconfigured"}
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            res = await client.get(f"{fn_url}/health")
            if res.status_code != 200:
                return {"enabled": True, "status": "error", "url": fn_url, "http_status": res.status_code}
            body = res.json()
            return {"enabled": True, "status": "ready", "url": fn_url, "details": body}
    except Exception as exc:
        return {"enabled": True, "status": "error", "url": fn_url, "detail": str(exc)[:180]}


async def fetch_neon_user_pulse(user_id: str) -> dict[str, Any]:
    """Invoke the deployed Neon Function for direct in-region Postgres pulse aggregation."""
    settings = get_settings()
    fn_url = settings.neon_function_url()
    secret = settings.neon_realtime_secret.strip()
    if not fn_url or not secret:
        return {"enabled": False, "status": "unconfigured"}

    headers = {
        "Content-Type": "application/json",
        **_sign_pulse_request(user_id, secret),
    }
    async with httpx.AsyncClient(timeout=8.0) as client:
        res = await client.post(
            f"{fn_url}/insights/pulse",
            headers=headers,
            json={"userId": user_id},
        )
        res.raise_for_status()
        return res.json()


async def seal_neon_realtime_query(user_id: str, scope: str = "captures") -> dict[str, Any] | None:
    """Request a user-scoped SealedLiveQuery from the deployed Neon Function."""
    settings = get_settings()
    fn_url = settings.neon_function_url()
    realtime_url = settings.neon_realtime_url.strip()
    secret = settings.neon_realtime_secret.strip()
    if not fn_url or not realtime_url or not secret:
        return None

    safe_scope = "chapters" if scope == "chapters" else "captures"
    headers = {
        "Content-Type": "application/json",
        **_sign_pulse_request(user_id, secret),
    }
    async with httpx.AsyncClient(timeout=8.0) as client:
        res = await client.post(
            f"{fn_url}/realtime/seal",
            headers=headers,
            json={"userId": user_id, "scope": safe_scope},
        )
        res.raise_for_status()
        sealed = res.json()
        return {
            "realtime_url": realtime_url,
            "scope": safe_scope,
            "sealed_query": sealed,
        }
