"""Swift journaling endpoints for daily chapters, captures, signals, and decisions."""

from __future__ import annotations

import secrets
from datetime import date, timedelta
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.database import get_db
from app.models import Capture, DailyChapter, Decision, Entity, EntityMention, LifeSignal, User, utc_now
from app.routers.deps import get_current_user
from app.schemas import (
    CaptureCreateRequest,
    CaptureOut,
    CaptureSuggestRequest,
    CaptureUpdateRequest,
    ChapterCheckinRequest,
    DailyChapterOut,
    DecisionCreateRequest,
    DecisionReviewRequest,
    SignalOut,
    SignalStatusUpdateRequest,
)
from app.security import get_vault
from app.services.extractor import extract_intelligence, suggest_for_draft

router = APIRouter(prefix="/api/journal", tags=["journal"])

ALLOWED_MEDIA_EXT = {".png", ".jpg", ".jpeg", ".webp", ".webm", ".ogg", ".mp3", ".wav", ".m4a"}


def _serialize_signal(s: LifeSignal) -> SignalOut:
    vault = get_vault()
    return SignalOut(
        id=s.id,
        capture_id=s.capture_id,
        entry_date=s.entry_date,
        pillar=s.pillar,
        domain=s.domain,
        signal_type=s.signal_type,
        title=vault.decrypt(s.title_encrypted) or "",
        detail=vault.decrypt(s.detail_encrypted),
        sentiment=s.sentiment,
        energy_impact=s.energy_impact,
        business_value_score=s.business_value_score,
        status=s.status,
        tags=s.tags or [],
    )


def _serialize_capture(c: Capture, signals_override: Optional[list[LifeSignal]] = None) -> CaptureOut:
    vault = get_vault()
    sigs = signals_override if signals_override is not None else (c.signals or [])
    return CaptureOut(
        id=c.id,
        entry_date=c.entry_date,
        captured_at=c.captured_at,
        modality=c.modality,
        raw_text=vault.decrypt(c.raw_text_encrypted),
        transcript=vault.decrypt(c.transcript_encrypted),
        media_url=c.media_url,
        audio_duration_sec=c.audio_duration_sec,
        domain=c.domain,
        visibility=c.visibility,
        sentiment_score=c.sentiment_score,
        signals=[_serialize_signal(s) for s in sigs],
    )


def _serialize_chapter(chapter: DailyChapter) -> DailyChapterOut:
    vault = get_vault()
    ordered_captures = sorted(chapter.captures or [], key=lambda x: x.captured_at, reverse=True)
    return DailyChapterOut(
        id=chapter.id,
        entry_date=chapter.entry_date,
        sleep_hours=chapter.sleep_hours,
        energy_am=chapter.energy_am,
        clarity_am=chapter.clarity_am,
        mood_pm=chapter.mood_pm,
        focus_pm=chapter.focus_pm,
        stress_pm=chapter.stress_pm,
        fulfillment_pm=chapter.fulfillment_pm,
        deep_work_hours=chapter.deep_work_hours,
        top_outcomes=chapter.top_outcomes or [],
        headline=vault.decrypt(chapter.headline_encrypted),
        cover_image_url=chapter.cover_image_url,
        sentiment_avg=chapter.sentiment_avg,
        dominant_pillar=chapter.dominant_pillar,
        captures=[_serialize_capture(cap) for cap in ordered_captures],
    )


async def _get_or_create_chapter(db: AsyncSession, user_id: str, entry_date: date) -> DailyChapter:
    res = await db.execute(
        select(DailyChapter)
        .options(selectinload(DailyChapter.captures).selectinload(Capture.signals))
        .where(DailyChapter.user_id == user_id, DailyChapter.entry_date == entry_date)
    )
    chapter = res.scalar_one_or_none()
    if chapter is None:
        chapter = DailyChapter(user_id=user_id, entry_date=entry_date, top_outcomes=[], captures=[])
        db.add(chapter)
        await db.flush()
    return chapter


@router.get("/chapter/{entry_date}", response_model=DailyChapterOut)
async def get_daily_chapter(
    entry_date: date,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DailyChapterOut:
    res = await db.execute(
        select(DailyChapter)
        .options(selectinload(DailyChapter.captures).selectinload(Capture.signals))
        .where(DailyChapter.user_id == user.id, DailyChapter.entry_date == entry_date)
    )
    chapter = res.scalar_one_or_none()
    if chapter is None:
        return DailyChapterOut(id="", entry_date=entry_date, top_outcomes=[], captures=[])
    return _serialize_chapter(chapter)


@router.post("/suggest")
async def suggest_capture_metadata(
    payload: CaptureSuggestRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Suggest relevant #tags, @mentions, and Life Theme for an unsaved Quick Capture draft."""
    vault = get_vault()
    people_res = await db.execute(
        select(Entity)
        .where(Entity.user_id == user.id, Entity.entity_type == "person")
        .order_by(Entity.mention_count.desc())
        .limit(12)
    )
    topics_res = await db.execute(
        select(Entity)
        .where(Entity.user_id == user.id, Entity.entity_type == "topic")
        .order_by(Entity.mention_count.desc())
        .limit(20)
    )
    known_people = [
        (vault.decrypt(e.name_encrypted) or "", e.domain)
        for e in people_res.scalars().all()
    ]
    known_topics = [vault.decrypt(e.name_encrypted) or "" for e in topics_res.scalars().all()]
    return suggest_for_draft(
        payload.raw_text,
        requested_domain=payload.domain,
        known_people=known_people,
        known_topics=known_topics,
    )


@router.get("/stream")
async def list_journal_stream(
    pillar: Optional[str] = Query(default=None),
    domain: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None, max_length=120),
    limit: int = Query(default=150, ge=1, le=500),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return full reference stream of documented entries across dates, filterable by Life Theme."""
    stmt = (
        select(Capture)
        .options(selectinload(Capture.signals))
        .where(Capture.user_id == user.id)
        .order_by(Capture.entry_date.desc(), Capture.captured_at.desc())
        .limit(limit)
    )
    if domain in {"personal", "business", "both"}:
        stmt = stmt.where(Capture.domain == domain)

    rows = (await db.execute(stmt)).scalars().all()
    serialized_all = [_serialize_capture(c) for c in rows]

    theme_counts: dict[str, int] = {}
    filtered: list[dict] = []
    q_low = (q or "").strip().lower()

    for cap_out in serialized_all:
        primary_pillar = (
            cap_out.signals[0].pillar
            if cap_out.signals
            else ("work_business" if cap_out.domain == "business" else "mind")
        )
        theme_counts[primary_pillar] = theme_counts.get(primary_pillar, 0) + 1

        if pillar and pillar != "all" and primary_pillar != pillar:
            continue
        if q_low:
            haystack = f"{cap_out.raw_text or ''} {cap_out.transcript or ''}".lower()
            if q_low not in haystack:
                continue
        filtered.append(cap_out.model_dump(mode="json"))

    return {
        "total": len(filtered),
        "all_count": len(serialized_all),
        "theme_counts": theme_counts,
        "captures": filtered,
    }


@router.get("/chapters")
async def list_chapters(
    limit: int = Query(default=60, ge=1, le=366),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    vault = get_vault()
    res = await db.execute(
        select(DailyChapter)
        .where(DailyChapter.user_id == user.id)
        .order_by(DailyChapter.entry_date.desc())
        .limit(limit)
    )
    items = res.scalars().all()
    return {
        "chapters": [
            {
                "entry_date": c.entry_date.isoformat(),
                "headline": vault.decrypt(c.headline_encrypted),
                "dominant_pillar": c.dominant_pillar,
                "energy_am": c.energy_am,
                "mood_pm": c.mood_pm,
                "focus_pm": c.focus_pm,
                "deep_work_hours": c.deep_work_hours,
                "sentiment_avg": c.sentiment_avg,
            }
            for c in items
        ]
    }


@router.put("/chapter", response_model=DailyChapterOut)
async def upsert_daily_chapter(
    payload: ChapterCheckinRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DailyChapterOut:
    vault = get_vault()
    chapter = await _get_or_create_chapter(db, user.id, payload.entry_date)

    for field_name in [
        "sleep_hours",
        "energy_am",
        "clarity_am",
        "mood_pm",
        "focus_pm",
        "stress_pm",
        "fulfillment_pm",
        "deep_work_hours",
        "cover_image_url",
    ]:
        val = getattr(payload, field_name)
        if val is not None:
            setattr(chapter, field_name, val)

    if payload.top_outcomes is not None:
        chapter.top_outcomes = [item.model_dump() for item in payload.top_outcomes]
    if payload.headline is not None:
        chapter.headline_encrypted = vault.encrypt(payload.headline.strip())

    await db.commit()
    res = await db.execute(
        select(DailyChapter)
        .execution_options(populate_existing=True)
        .options(selectinload(DailyChapter.captures).selectinload(Capture.signals))
        .where(DailyChapter.id == chapter.id)
    )
    return _serialize_chapter(res.scalar_one())


@router.post("/captures", response_model=CaptureOut, status_code=status.HTTP_201_CREATED)
async def create_capture(
    payload: CaptureCreateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CaptureOut:
    """Save an encrypted capture and extract analytics-ready signals, decisions, and entities."""
    vault = get_vault()
    target_date = payload.entry_date or date.today()
    chapter = await _get_or_create_chapter(db, user.id, target_date)

    source_text = (payload.transcript or payload.raw_text).strip()
    extracted = await extract_intelligence(
        source_text,
        requested_domain=payload.domain,
        pillar_hint=payload.pillar_hint,
    )

    capture = Capture(
        user_id=user.id,
        chapter_id=chapter.id,
        entry_date=target_date,
        modality=payload.modality,
        raw_text_encrypted=vault.encrypt(payload.raw_text.strip()),
        transcript_encrypted=vault.encrypt(payload.transcript.strip()) if payload.transcript else None,
        media_url=payload.media_url,
        audio_duration_sec=payload.audio_duration_sec,
        domain=payload.domain,
        visibility=payload.visibility,
        enrichment_status="done",
        sentiment_score=extracted.overall_sentiment,
    )
    db.add(capture)
    await db.flush()

    created_signals: list[LifeSignal] = []
    for sig in extracted.signals:
        row = LifeSignal(
            user_id=user.id,
            capture_id=capture.id,
            entry_date=target_date,
            pillar=sig.pillar,
            domain=sig.domain,
            signal_type=sig.signal_type,
            title_encrypted=vault.encrypt(sig.title) or "",
            detail_encrypted=vault.encrypt(sig.detail),
            sentiment=sig.sentiment,
            energy_impact=sig.energy_impact,
            business_value_score=sig.business_value_score,
            tags=sig.tags,
        )
        db.add(row)
        created_signals.append(row)

    for dec in extracted.decisions:
        db.add(
            Decision(
                user_id=user.id,
                capture_id=capture.id,
                entry_date=target_date,
                domain=dec.domain,
                title_encrypted=vault.encrypt(dec.title) or "",
                rationale_encrypted=vault.encrypt(dec.rationale),
                expected_outcome_encrypted=vault.encrypt(dec.expected_outcome),
                confidence_score=dec.confidence_score,
                review_date=target_date + timedelta(days=dec.review_days),
                status="open",
            )
        )

    for ent in extracted.entities:
        norm = ent.name.strip().lower()[:128]
        existing_res = await db.execute(
            select(Entity).where(
                Entity.user_id == user.id,
                Entity.entity_type == ent.entity_type,
                Entity.normalized_name == norm,
            )
        )
        entity_row = existing_res.scalar_one_or_none()
        if entity_row is None:
            entity_row = Entity(
                user_id=user.id,
                entity_type=ent.entity_type,
                name_encrypted=vault.encrypt(ent.name) or "",
                normalized_name=norm,
                domain=ent.domain,
                mention_count=1,
                avg_energy_impact=float(ent.energy_impact),
                avg_sentiment=float(ent.sentiment),
                last_seen_at=utc_now(),
            )
            db.add(entity_row)
            await db.flush()
        else:
            count = entity_row.mention_count + 1
            entity_row.avg_energy_impact = ((entity_row.avg_energy_impact * entity_row.mention_count) + ent.energy_impact) / count
            entity_row.avg_sentiment = ((entity_row.avg_sentiment * entity_row.mention_count) + ent.sentiment) / count
            entity_row.mention_count = count
            entity_row.last_seen_at = utc_now()

        db.add(
            EntityMention(
                user_id=user.id,
                entity_id=entity_row.id,
                capture_id=capture.id,
                entry_date=target_date,
                sentiment=ent.sentiment,
                energy_impact=ent.energy_impact,
            )
        )

    # Refresh daily chapter sentiment and dominant pillar swiftly
    sent_res = await db.execute(
        select(Capture.sentiment_score).where(Capture.chapter_id == chapter.id, Capture.sentiment_score.is_not(None))
    )
    scores = [s for s in sent_res.scalars().all() if s is not None]
    if scores:
        chapter.sentiment_avg = round(sum(scores) / len(scores), 3)
    chapter.dominant_pillar = extracted.dominant_pillar

    await db.commit()
    return _serialize_capture(capture, signals_override=created_signals)


@router.patch("/captures/{capture_id}", response_model=CaptureOut)
async def update_capture(
    capture_id: str,
    payload: CaptureUpdateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CaptureOut:
    """Update an existing Daily Stream entry and refresh its extracted signals."""
    vault = get_vault()
    res = await db.execute(
        select(Capture).where(Capture.id == capture_id, Capture.user_id == user.id)
    )
    capture = res.scalar_one_or_none()
    if capture is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entry not found.")

    cleaned_text = payload.raw_text.strip()
    if payload.domain is not None:
        capture.domain = payload.domain
    if payload.visibility is not None:
        capture.visibility = payload.visibility

    extracted = await extract_intelligence(
        cleaned_text,
        requested_domain=capture.domain,
        pillar_hint=payload.pillar_hint,
    )

    capture.raw_text_encrypted = vault.encrypt(cleaned_text)
    if capture.modality == "voice":
        capture.transcript_encrypted = vault.encrypt(cleaned_text)
    capture.sentiment_score = extracted.overall_sentiment

    await db.execute(
        delete(LifeSignal).where(LifeSignal.capture_id == capture.id, LifeSignal.user_id == user.id)
    )

    refreshed_signals: list[LifeSignal] = []
    for sig in extracted.signals:
        row = LifeSignal(
            user_id=user.id,
            capture_id=capture.id,
            entry_date=capture.entry_date,
            pillar=sig.pillar,
            domain=sig.domain,
            signal_type=sig.signal_type,
            title_encrypted=vault.encrypt(sig.title) or "",
            detail_encrypted=vault.encrypt(sig.detail),
            sentiment=sig.sentiment,
            energy_impact=sig.energy_impact,
            business_value_score=sig.business_value_score,
            tags=sig.tags,
        )
        db.add(row)
        refreshed_signals.append(row)

    chapter_res = await db.execute(
        select(DailyChapter).where(DailyChapter.id == capture.chapter_id, DailyChapter.user_id == user.id)
    )
    chapter = chapter_res.scalar_one_or_none()
    if chapter is not None:
        sent_res = await db.execute(
            select(Capture.sentiment_score).where(
                Capture.chapter_id == chapter.id, Capture.sentiment_score.is_not(None)
            )
        )
        scores = [s for s in sent_res.scalars().all() if s is not None]
        if scores:
            chapter.sentiment_avg = round(sum(scores) / len(scores), 3)
        chapter.dominant_pillar = extracted.dominant_pillar

    await db.commit()
    return _serialize_capture(capture, signals_override=refreshed_signals)


@router.delete("/captures/{capture_id}")
async def delete_capture(
    capture_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    res = await db.execute(select(Capture).where(Capture.id == capture_id, Capture.user_id == user.id))
    capture = res.scalar_one_or_none()
    if capture is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entry not found.")
    await db.delete(capture)
    await db.commit()
    return {"status": "deleted"}


@router.post("/media")
async def upload_capture_media(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
) -> dict[str, str]:
    """Upload private voice audio or memory photo strictly isolated per user."""
    settings = get_settings()
    suffix = Path(file.filename or "note.webm").suffix.lower()
    if suffix not in ALLOWED_MEDIA_EXT:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported media format.")
    content = await file.read()
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds {settings.max_upload_mb} MB limit.",
        )
    user_dir = settings.upload_dir / user.id
    user_dir.mkdir(parents=True, exist_ok=True)
    filename = f"media_{secrets.token_hex(8)}{suffix}"
    (user_dir / filename).write_bytes(content)
    return {"media_url": f"/api/media/{filename}"}


@router.patch("/signals/{signal_id}", response_model=SignalOut)
async def update_signal_status(
    signal_id: str,
    payload: SignalStatusUpdateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SignalOut:
    res = await db.execute(select(LifeSignal).where(LifeSignal.id == signal_id, LifeSignal.user_id == user.id))
    signal = res.scalar_one_or_none()
    if signal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Signal not found.")
    signal.status = payload.status
    await db.commit()
    return _serialize_signal(signal)


@router.post("/decisions", status_code=status.HTTP_201_CREATED)
async def create_decision(
    payload: DecisionCreateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    vault = get_vault()
    target_date = payload.entry_date or date.today()
    row = Decision(
        user_id=user.id,
        entry_date=target_date,
        domain=payload.domain,
        title_encrypted=vault.encrypt(payload.title.strip()) or "",
        rationale_encrypted=vault.encrypt(payload.rationale.strip()) if payload.rationale else None,
        expected_outcome_encrypted=vault.encrypt(payload.expected_outcome.strip()) if payload.expected_outcome else None,
        confidence_score=payload.confidence_score,
        review_date=target_date + timedelta(days=payload.review_days),
        status="open",
    )
    db.add(row)
    await db.commit()
    return {
        "id": row.id,
        "entry_date": row.entry_date.isoformat(),
        "domain": row.domain,
        "title": payload.title.strip(),
        "confidence_score": row.confidence_score,
        "review_date": row.review_date.isoformat(),
        "status": row.status,
    }


@router.patch("/decisions/{decision_id}/review")
async def review_decision(
    decision_id: str,
    payload: DecisionReviewRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    vault = get_vault()
    res = await db.execute(select(Decision).where(Decision.id == decision_id, Decision.user_id == user.id))
    row = res.scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Decision not found.")
    row.actual_outcome_encrypted = vault.encrypt(payload.actual_outcome.strip())
    row.outcome_score = payload.outcome_score
    row.status = "reviewed"
    await db.commit()
    return {
        "id": row.id,
        "status": row.status,
        "outcome_score": row.outcome_score,
        "actual_outcome": payload.actual_outcome.strip(),
    }
