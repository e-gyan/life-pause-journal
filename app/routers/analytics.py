"""Analytics Hub, Business Cockpit, and Ask My Year search endpoints."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import User
from app.routers.deps import get_current_user
from app.services.analytics import compute_business_cockpit, compute_personal_analytics, search_my_year

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/personal")
async def personal_analytics(
    days: int = Query(default=30, ge=7, le=365),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await compute_personal_analytics(db, user, days=days)


@router.get("/business")
async def business_analytics(
    days: int = Query(default=30, ge=7, le=365),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await compute_business_cockpit(db, user, days=days)


@router.get("/search")
async def ask_my_year(
    q: str = Query(min_length=1, max_length=120),
    domain: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await search_my_year(db, user, query=q, domain_filter=domain)
