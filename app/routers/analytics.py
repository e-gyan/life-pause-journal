"""Analytics Hub, Business Cockpit, and Ask My Year search endpoints."""

from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import User
from app.routers.deps import get_current_user
from app.schemas import SemanticAskRequest
from app.services.analytics import compute_business_cockpit, compute_personal_analytics, search_my_year
from app.services.memory import semantic_ask_my_year

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


def _validate_range(start_date: Optional[date], end_date: Optional[date]) -> None:
    if start_date is not None and end_date is not None and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Start date must be on or before end date.",
        )


@router.get("/personal")
async def personal_analytics(
    days: int = Query(default=30, ge=1, le=365),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    _validate_range(start_date, end_date)
    return await compute_personal_analytics(db, user, days=days, start_date=start_date, end_date=end_date)


@router.get("/business")
async def business_analytics(
    days: int = Query(default=30, ge=1, le=365),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    _validate_range(start_date, end_date)
    return await compute_business_cockpit(db, user, days=days, start_date=start_date, end_date=end_date)


@router.get("/search")
async def ask_my_year(
    q: str = Query(min_length=1, max_length=120),
    domain: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await search_my_year(db, user, query=q, domain_filter=domain)


@router.post("/ask")
async def semantic_ask_my_year_endpoint(
    payload: SemanticAskRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Hybrid pgvector/cosine semantic retrieval plus grounded Gemini synthesis for Ask My Year."""
    return await semantic_ask_my_year(db, user, query=payload.query, limit=payload.limit)
