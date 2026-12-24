"""Analytics Hub, Business Cockpit, and Ask My Year search endpoints."""

from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import User
from app.routers.deps import get_current_user
from app.schemas import SemanticAskRequest
from app.services.analytics import compute_business_cockpit, compute_personal_analytics, search_my_year
from app.services.automation import (
    compute_burnout_early_warning,
    compute_due_decision_reminders,
    generate_weekly_executive_review,
    list_weekly_reviews,
)
from app.services.companion import build_chapters_book, build_person_dossier
from app.services.fast_cache import cache_get, cache_set, invalidate_user_cache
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
    ckey = f"analytics_personal:{days}:{start_date}:{end_date}"
    cached = cache_get(user.id, ckey)
    if cached is not None:
        return cached
    data = await compute_personal_analytics(db, user, days=days, start_date=start_date, end_date=end_date)
    cache_set(user.id, ckey, data)
    return data


@router.get("/business")
async def business_analytics(
    days: int = Query(default=30, ge=1, le=365),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    _validate_range(start_date, end_date)
    ckey = f"analytics_business:{days}:{start_date}:{end_date}"
    cached = cache_get(user.id, ckey)
    if cached is not None:
        return cached
    data = await compute_business_cockpit(db, user, days=days, start_date=start_date, end_date=end_date)
    cache_set(user.id, ckey, data)
    return data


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


@router.get("/weekly-reviews")
async def get_weekly_reviews(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return encrypted weekly executive review history, due decision reminders, and burnout warning."""
    from datetime import timedelta
    from sqlalchemy import select
    from app.models import DailyChapter

    reviews = await list_weekly_reviews(db, user, limit=8)
    reminders = await compute_due_decision_reminders(db, user)
    recent_chapters = (
        await db.execute(
            select(DailyChapter)
            .where(
                DailyChapter.user_id == user.id,
                DailyChapter.entry_date >= date.today() - timedelta(days=13),
            )
            .order_by(DailyChapter.entry_date.asc())
        )
    ).scalars().all()
    burnout = compute_burnout_early_warning(recent_chapters)
    return {
        "latest": reviews[0] if reviews else None,
        "history": reviews,
        "decision_reminders": reminders,
        "burnout_warning": burnout,
    }


@router.post("/weekly-reviews/generate")
async def trigger_weekly_review(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Generate or refresh the authenticated user's 7-day Weekly Executive Review."""
    latest = await generate_weekly_executive_review(db, user, trigger_source="manual")
    invalidate_user_cache(user.id)
    history = await list_weekly_reviews(db, user, limit=8)
    reminders = await compute_due_decision_reminders(db, user)
    return {
        "latest": latest,
        "history": history,
        "decision_reminders": reminders,
    }


@router.get("/chapters-book")
async def get_chapters_book(
    year: int = Query(default=2027, ge=2020, le=2099),
    period: str = Query(default="YEAR", max_length=12),
    download: str = Query(default="json"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Compile a monthly, quarterly, or annual Chapters Book memoir in JSON or downloadable Markdown."""
    book = await build_chapters_book(db, user, year=year, period=period)
    if download.strip().lower() in {"md", "markdown"}:
        safe_period = str(book["period"]).lower()
        return Response(
            content=book["markdown"],
            media_type="text/markdown; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="chapters-{year}-{safe_period}.md"',
            },
        )
    return book


@router.get("/people/{person_name}")
async def get_person_memory_card(
    person_name: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return a private Relationship Memory Card dossier for any @Name or tracked entity."""
    clean = person_name.strip()
    if not clean or len(clean) > 80:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Provide a valid person name.")
    return await build_person_dossier(db, user, person_name=clean)
