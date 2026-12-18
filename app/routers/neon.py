"""Neon cloud services endpoints: unified health, Function pulse, and Realtime query sealing."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.models import User
from app.routers.deps import get_current_user
from app.services.automation import run_scheduled_weekly_reviews
from app.services.extractor import check_neon_ai_gateway_status, get_ai_engine_status
from app.services.neon_auth import check_neon_auth_health
from app.services.neon_services import (
    check_neon_function_health,
    fetch_neon_user_pulse,
    seal_neon_realtime_query,
    verify_neon_cron_signature,
)
from app.services.storage import check_object_storage_health

router = APIRouter(prefix="/api/neon", tags=["neon"])


class RealtimeSealRequest(BaseModel):
    scope: Literal["captures", "chapters"] = "captures"


@router.get("/status")
async def neon_services_status(db: AsyncSession = Depends(get_db)) -> dict:
    """Return live readiness status for all six Neon services without exposing secrets."""
    settings = get_settings()

    pg_status: dict = {"enabled": settings.is_postgres(), "status": "sqlite_local"}
    if settings.is_postgres():
        try:
            row = (await db.execute(text("SELECT current_database(), version()"))).first()
            pg_status = {
                "enabled": True,
                "status": "ready",
                "database": row[0] if row else "neondb",
                "branch": settings.neon_branch or "production",
            }
        except Exception as exc:
            pg_status = {"enabled": True, "status": "error", "detail": str(exc)[:180]}

    auth_status = await check_neon_auth_health()
    storage_status = await check_object_storage_health()
    ai_status = await check_neon_ai_gateway_status()
    fn_status = await check_neon_function_health()
    realtime_status = {
        "enabled": settings.is_neon_realtime_enabled(),
        "status": "ready" if settings.is_neon_realtime_enabled() else "unconfigured",
        "url": settings.neon_realtime_url.strip() if settings.is_neon_realtime_enabled() else None,
    }

    return {
        "branch": settings.neon_branch or None,
        "branch_id": settings.neon_branch_id or None,
        "ai_engine": get_ai_engine_status(),
        "services": {
            "postgres": pg_status,
            "auth": auth_status,
            "object_storage": storage_status,
            "ai_gateway": ai_status,
            "functions": fn_status,
            "realtime": realtime_status,
        },
    }


@router.get("/pulse")
async def neon_user_pulse(user: User = Depends(get_current_user)) -> dict:
    """Return in-region Postgres pulse metrics computed by the deployed Neon Function."""
    settings = get_settings()
    if not settings.neon_function_url():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Neon Function is not configured in this environment.",
        )
    try:
        return await fetch_neon_user_pulse(user.id)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Neon Function request failed: {str(exc)[:160]}",
        )


@router.post("/realtime/seal")
async def neon_realtime_seal(
    payload: RealtimeSealRequest,
    user: User = Depends(get_current_user),
) -> dict:
    """Seal an authenticated, user-scoped live SQL query for Neon Realtime."""
    settings = get_settings()
    if not settings.is_neon_realtime_enabled() or not settings.neon_function_url():
        return {"enabled": False, "realtime_url": None, "sealed_query": None}
    try:
        result = await seal_neon_realtime_query(user.id, scope=payload.scope)
        if result is None:
            return {"enabled": False, "realtime_url": None, "sealed_query": None}
        return {"enabled": True, **result}
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Unable to seal live query: {str(exc)[:160]}",
        )


@router.post("/cron/weekly-review")
async def neon_cron_weekly_review(
    x_pulse_timestamp: str | None = Header(default=None),
    x_pulse_user_id: str | None = Header(default=None),
    x_pulse_signature: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Webhook invoked by the Neon Function weekly cron schedule to generate encrypted weekly reviews."""
    if not verify_neon_cron_signature(
        timestamp=x_pulse_timestamp,
        user_id=x_pulse_user_id,
        signature=x_pulse_signature,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Neon cron signature.",
        )
    return await run_scheduled_weekly_reviews(db)
