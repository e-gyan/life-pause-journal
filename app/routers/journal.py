"""Swift journaling endpoints for daily chapters, captures, signals, and decisions."""

from __future__ import annotations

import re
import secrets
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.database import get_db, get_pg_txid, get_session_factory
from app.models import Capture, DailyChapter, Decision, Entity, EntityMention, LifeSignal, User, utc_now
from app.routers.deps import get_current_user
from app.schemas import (
    CaptureCreateRequest,
    CaptureOut,
    CapturePinRequest,
    CaptureSuggestRequest,
    CaptureUpdateRequest,
    CardDescriptionsRequest,
    ChapterCheckinRequest,
    DailyChapterOut,
    DecisionCreateRequest,
    DecisionReviewRequest,
    SignalOut,
    SignalStatusUpdateRequest,
    ThemeBriefRequest,
)
from app.security import PIIVault, get_user_vault, get_vault
from app.services.companion import build_daily_companion_brief
from app.services.defaults import is_external_ai_allowed, load_default_pillars, resolve_privacy_config
from app.services.extractor import (
    AUDIO_MIME_BY_EXT,
    extract_intelligence,
    generate_card_descriptions_ai,
    generate_evening_closeout_ai,
    get_ai_engine_status,
    suggest_for_draft_ai,
    transcribe_voice_to_insight,
)
from app.services.fast_cache import cache_get, cache_set, invalidate_user_cache
from app.services.memory import generate_living_theme_brief, upsert_capture_embedding
from app.services.mysword import (
    delete_user_mysword_module,
    get_module_for_download,
    list_mysword_modules,
    lookup_mysword_dictionary,
    save_user_mysword_module,
)
from app.services.scripture import fetch_scripture_with_optional_compare, list_bible_versions
from app.services.storage import put_user_media

router = APIRouter(prefix="/api/journal", tags=["journal"])

ALLOWED_MEDIA_EXT = {
    ".png", ".jpg", ".jpeg", ".webp",
    ".webm", ".ogg", ".mp3", ".wav", ".m4a", ".mp4", ".aac", ".flac", ".opus",
}


def _serialize_signal(s: LifeSignal, vault: PIIVault | None = None) -> SignalOut:
    v = vault or get_vault()
    return SignalOut(
        id=s.id,
        capture_id=s.capture_id,
        entry_date=s.entry_date,
        pillar=s.pillar,
        domain=s.domain,
        signal_type=s.signal_type,
        title=v.decrypt(s.title_encrypted) or "",
        detail=v.decrypt(s.detail_encrypted),
        sentiment=s.sentiment,
        energy_impact=s.energy_impact,
        business_value_score=s.business_value_score,
        status=s.status,
        tags=s.tags or [],
    )


def _serialize_capture(
    c: Capture,
    signals_override: Optional[list[LifeSignal]] = None,
    vault: PIIVault | None = None,
) -> CaptureOut:
    v = vault or get_vault()
    sigs = signals_override if signals_override is not None else (c.signals or [])
    return CaptureOut(
        id=c.id,
        entry_date=c.entry_date,
        captured_at=c.captured_at,
        modality=c.modality,
        raw_text=v.decrypt(c.raw_text_encrypted),
        transcript=v.decrypt(c.transcript_encrypted),
        media_url=c.media_url,
        audio_duration_sec=c.audio_duration_sec,
        domain=c.domain,
        visibility=c.visibility,
        enrichment_status=getattr(c, "enrichment_status", "done") or "done",
        sentiment_score=c.sentiment_score,
        is_pinned=bool(getattr(c, "is_pinned", False)),
        signals=[_serialize_signal(s, vault=v) for s in sigs],
    )


def _serialize_chapter(chapter: DailyChapter, vault: PIIVault | None = None) -> DailyChapterOut:
    v = vault or get_vault()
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
        headline=v.decrypt(chapter.headline_encrypted),
        cover_image_url=chapter.cover_image_url,
        sentiment_avg=chapter.sentiment_avg,
        dominant_pillar=chapter.dominant_pillar,
        captures=[_serialize_capture(cap, vault=v) for cap in ordered_captures],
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


@router.get("/scripture/versions")
async def get_scripture_versions(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return all supported Bible translations (including Neon daily-pause .bbl) and .dct dictionaries."""
    settings = get_settings()
    mods = await list_mysword_modules(user.id, db=db)
    return {
        "versions": list_bible_versions(user_id=user.id, modules_override=mods),
        "dictionaries": [m.to_public_dict() for m in mods if m.module_type == "dictionary"],
        "modules": [m.to_public_dict() for m in mods],
        "library_source": {
            "bucket": settings.neon_library_bucket,
            "bibles_prefix": settings.neon_bibles_prefix,
            "dictionaries_prefix": settings.neon_dictionaries_prefix,
            "enabled": settings.is_object_storage_enabled() and bool(settings.neon_library_bucket.strip()),
        },
    }


@router.get("/scripture")
async def lookup_scripture_passage(
    ref: str = Query(min_length=2, max_length=80),
    version: str = Query(default="BSB", max_length=16),
    compare_version: Optional[str] = Query(default=None, max_length=16),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Fetch a scripture passage from durable MySword .bbl modules first, then cloud APIs (zero journal PII ever leaves)."""
    try:
        data = await fetch_scripture_with_optional_compare(
            ref,
            version=version,
            compare_version=compare_version,
            user_id=user.id,
            db=db,
        )
        mods = await list_mysword_modules(user.id, db=db)
        data["dictionaries"] = [m.to_public_dict() for m in mods if m.module_type == "dictionary"]
        return data
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/scripture/modules")
async def get_mysword_modules(
    refresh: bool = Query(default=False),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """List Bibles and Dictionaries from the shared Neon daily-pause bucket (bibles/ and dictionary/) plus local cache."""
    settings = get_settings()
    mods = await list_mysword_modules(user.id, db=db, force_refresh=refresh)
    return {
        "modules": [m.to_public_dict() for m in mods],
        "versions": list_bible_versions(user_id=user.id, modules_override=mods),
        "dictionaries": [m.to_public_dict() for m in mods if m.module_type == "dictionary"],
        "library_source": {
            "bucket": settings.neon_library_bucket,
            "bibles_prefix": settings.neon_bibles_prefix,
            "dictionaries_prefix": settings.neon_dictionaries_prefix,
            "enabled": settings.is_object_storage_enabled() and bool(settings.neon_library_bucket.strip()),
        },
    }


@router.get("/scripture/modules/{module_id}/download")
async def download_mysword_module_for_offline(
    module_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Stream an authorized MySword .bbl or .dct SQLite database to the browser for airplane-mode offline storage."""
    hydrated = await get_module_for_download(user.id, module_id, db=db)
    if hydrated is None or not hydrated.file_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scripture module not found.")
    return FileResponse(
        path=str(hydrated.file_path),
        media_type="application/x-sqlite3",
        filename=hydrated.filename,
        headers={"Cache-Control": "private, max-age=3600"},
    )


@router.post("/scripture/modules/upload", status_code=status.HTTP_201_CREATED)
async def upload_mysword_module(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Upload a durable private MySword Bible (.bbl.mybible) or Dictionary (.dct.mybible) SQLite module."""
    payload = await file.read()
    try:
        saved = await save_user_mysword_module(user.id, file.filename or "module.mybible", payload, db=db)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    mods = await list_mysword_modules(user.id, db=db)
    return {
        "module": saved.to_public_dict(),
        "modules": [m.to_public_dict() for m in mods],
        "versions": list_bible_versions(user_id=user.id, modules_override=mods),
        "dictionaries": [m.to_public_dict() for m in mods if m.module_type == "dictionary"],
    }


@router.delete("/scripture/modules/{module_id}")
async def remove_mysword_module(
    module_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Remove a user's privately uploaded MySword module from DB catalog, cloud storage, and local cache."""
    deleted = await delete_user_mysword_module(user.id, module_id, db=db)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Module not found or managed via the local server folder.",
        )
    mods = await list_mysword_modules(user.id, db=db)
    return {
        "status": "deleted",
        "modules": [m.to_public_dict() for m in mods],
        "versions": list_bible_versions(user_id=user.id, modules_override=mods),
        "dictionaries": [m.to_public_dict() for m in mods if m.module_type == "dictionary"],
    }


@router.get("/scripture/dictionary")
async def search_mysword_dictionary(
    q: str = Query(min_length=1, max_length=80),
    module: Optional[str] = Query(default=None, max_length=24),
    limit: int = Query(default=15, ge=1, le=30),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Look up words, topics, or Strong's numbers (e.g. G25, H430, grace) in installed .dct.mybible modules."""
    return await lookup_mysword_dictionary(
        user_id=user.id,
        query=q,
        module_code=module,
        limit=limit,
        db=db,
    )


@router.get("/rhythm-brief")
async def get_daily_rhythm_brief(
    target_date: Optional[date] = Query(default=None),
    local_hour: Optional[int] = Query(default=None, ge=0, le=23),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return adaptive time-of-day rhythm, grounded personal prompts, stalled outcomes, flashback, and graceful streak."""
    resolved_date = target_date or date.today()
    ckey = f"rhythm_brief:{resolved_date.isoformat()}:{local_hour}"
    cached = cache_get(user.id, ckey)
    if cached is not None:
        return cached
    data = await build_daily_companion_brief(db, user, target_date=resolved_date, local_hour=local_hour)
    cache_set(user.id, ckey, data, ttl_sec=20.0)
    return data


@router.get("/chapter/{entry_date}", response_model=DailyChapterOut)
async def get_daily_chapter(
    entry_date: date,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DailyChapterOut:
    ckey = f"chapter:{entry_date.isoformat()}"
    cached = cache_get(user.id, ckey)
    if cached is not None:
        return DailyChapterOut.model_validate(cached)

    res = await db.execute(
        select(DailyChapter)
        .options(selectinload(DailyChapter.captures).selectinload(Capture.signals))
        .where(DailyChapter.user_id == user.id, DailyChapter.entry_date == entry_date)
    )
    chapter = res.scalar_one_or_none()
    if chapter is None:
        out = DailyChapterOut(id="", entry_date=entry_date, top_outcomes=[], captures=[])
    else:
        out = _serialize_chapter(chapter, vault=get_user_vault(user))
    cache_set(user.id, ckey, out.model_dump(mode="json"))
    return out


@router.get("/ai-status")
async def journal_ai_status(
    user: User = Depends(get_current_user),
) -> dict:
    """Return active AI model, thinking levels, Privacy Vault consent, and SDK readiness."""
    status_data = get_ai_engine_status()
    privacy = resolve_privacy_config(getattr(user, "privacy_config", None))
    status_data["privacy_local_only"] = privacy["ai_local_only"]
    status_data["privacy_exclude_private"] = privacy["ai_exclude_private"]
    return status_data


@router.post("/card-descriptions")
async def generate_empty_card_descriptions(
    payload: CardDescriptionsRequest,
    user: User = Depends(get_current_user),
) -> dict:
    """Generate tailored Gemini descriptions for empty Journal, Analytics, or Business cards by title."""
    privacy = resolve_privacy_config(getattr(user, "privacy_config", None))
    return await generate_card_descriptions_ai(
        section=payload.section,
        cards=[{"id": c.id, "title": c.title, "context": c.context} for c in payload.cards],
        business_role=user.business_role or "Builder and Strategist",
        user_id=user.id,
        allow_external_ai=not privacy["ai_local_only"],
    )


@router.post("/suggest")
async def suggest_capture_metadata(
    payload: CaptureSuggestRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Suggest relevant #tags, @mentions, and Life Theme for an unsaved Quick Capture draft using AI."""
    vault = get_user_vault(user)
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
    allow_ai = is_external_ai_allowed(
        user.privacy_config,
        domain=payload.domain,
        visibility="business_workspace" if payload.domain == "business" else "private",
    )
    return await suggest_for_draft_ai(
        payload.raw_text,
        requested_domain=payload.domain,
        known_people=known_people,
        known_topics=known_topics,
        user_pillars=user.pillars_config or load_default_pillars(),
        user_id=user.id,
        allow_external_ai=allow_ai,
    )


@router.post("/stream/theme-brief")
async def journal_stream_theme_brief(
    payload: ThemeBriefRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return a Living Theme Brief ('Chapter So Far') synthesized for a Life Theme in Journal Stream."""
    return await generate_living_theme_brief(db, user, pillar_id=payload.pillar)


@router.get("/stream/summary")
async def journal_stream_summary(
    domain: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return fast Life Theme Bookshelf summary with counts, latest snippets, top tags, and pinned gems."""
    ckey = f"stream_summary:{domain or 'all'}"
    cached = cache_get(user.id, ckey)
    if cached is not None:
        return cached
    vault = get_user_vault(user)
    stmt = (
        select(Capture)
        .options(selectinload(Capture.signals))
        .where(Capture.user_id == user.id)
        .order_by(Capture.entry_date.desc(), Capture.captured_at.desc())
    )
    if domain in {"personal", "business", "both"}:
        stmt = stmt.where(Capture.domain == domain)

    rows = (await db.execute(stmt)).scalars().all()
    pillars_meta = list(user.pillars_config or load_default_pillars())
    pillar_lookup = {p["id"]: p for p in pillars_meta}

    skip_tags = {
        "work_business", "finances", "mind", "body", "relationships", "growth",
        "story", "lesson", "win", "blocker", "idea", "market_signal", "habit",
    }

    buckets: dict[str, dict] = {}
    for p in pillars_meta:
        buckets[p["id"]] = {
            "id": p["id"],
            "name": p["name"],
            "short": p.get("short", p["name"]),
            "color": p.get("color", "#D95D39"),
            "description": p.get("description", ""),
            "count": 0,
            "pinned_count": 0,
            "last_entry_date": None,
            "latest_snippet": "",
            "tag_counter": Counter(),
        }

    pinned_preview: list[dict] = []
    pinned_total = 0

    for cap in rows:
        primary_pid = (
            cap.signals[0].pillar
            if cap.signals
            else ("work_business" if cap.domain == "business" else "mind")
        )
        if primary_pid not in buckets:
            meta = pillar_lookup.get(primary_pid, {"name": primary_pid.replace("_", " ").title(), "color": "#D95D39"})
            buckets[primary_pid] = {
                "id": primary_pid,
                "name": meta["name"],
                "short": meta.get("short", meta["name"]),
                "color": meta.get("color", "#D95D39"),
                "description": "",
                "count": 0,
                "pinned_count": 0,
                "last_entry_date": None,
                "latest_snippet": "",
                "tag_counter": Counter(),
            }

        b = buckets[primary_pid]
        b["count"] += 1
        raw_preview = (vault.decrypt(cap.raw_text_encrypted) or vault.decrypt(cap.transcript_encrypted) or "").strip()
        clean_line = " ".join(raw_preview.splitlines()).strip()

        if b["last_entry_date"] is None:
            b["last_entry_date"] = cap.entry_date.isoformat()
            b["latest_snippet"] = clean_line[:130]

        for sig in cap.signals or []:
            for t in sig.tags or []:
                t_low = str(t).strip().lower()
                if t_low and t_low not in skip_tags:
                    b["tag_counter"][t_low] += 1

        if bool(getattr(cap, "is_pinned", False)):
            pinned_total += 1
            b["pinned_count"] += 1
            if len(pinned_preview) < 8:
                pinned_preview.append(
                    {
                        "id": cap.id,
                        "entry_date": cap.entry_date.isoformat(),
                        "pillar": primary_pid,
                        "pillar_name": b["name"],
                        "pillar_color": b["color"],
                        "domain": cap.domain,
                        "snippet": clean_line[:90],
                    }
                )

    books = []
    for b in buckets.values():
        books.append(
            {
                "id": b["id"],
                "name": b["name"],
                "short": b["short"],
                "color": b["color"],
                "description": b["description"],
                "count": b["count"],
                "pinned_count": b["pinned_count"],
                "last_entry_date": b["last_entry_date"],
                "latest_snippet": b["latest_snippet"],
                "top_tags": [tag for tag, _cnt in b["tag_counter"].most_common(3)],
            }
        )

    result = {
        "all_count": len(rows),
        "pinned_count": pinned_total,
        "pinned_preview": pinned_preview,
        "books": books,
    }
    cache_set(user.id, ckey, result)
    return result


@router.get("/theme-suggestions")
async def get_theme_tag_mention_suggestions(
    pillar_id: str = Query(min_length=1, max_length=40),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return most-used #tags and @mentions for a selected Life Theme so users can insert them with one tap."""
    ckey = f"theme_suggestions:{pillar_id}"
    cached = cache_get(user.id, ckey)
    if cached is not None:
        return cached

    vault = get_user_vault(user)
    rows = (
        await db.execute(
            select(Capture)
            .options(selectinload(Capture.signals))
            .where(Capture.user_id == user.id)
            .order_by(Capture.entry_date.desc())
            .limit(400)
        )
    ).scalars().all()

    tag_counts: Counter[str] = Counter()
    mention_counts: Counter[str] = Counter()
    skip_generic = {
        "work_business", "finances", "mind", "body", "relationships", "growth",
        "story", "lesson", "win", "blocker", "idea", "market_signal", "habit",
        "reflection", "queued", "offline-queued", "pending-sync",
    }

    for cap in rows:
        primary_pid = (
            cap.signals[0].pillar
            if cap.signals
            else ("work_business" if cap.domain == "business" else "mind")
        )
        if primary_pid != pillar_id:
            continue
        raw = (vault.decrypt(cap.raw_text_encrypted) or vault.decrypt(cap.transcript_encrypted) or "")
        for tag_m in re.findall(r"#([A-Za-z][A-Za-z0-9_-]{1,30})", raw):
            t = tag_m.lower()
            if t not in skip_generic:
                tag_counts[t] += 1
        for sig in cap.signals or []:
            for t_raw in sig.tags or []:
                t = str(t_raw).strip().lower().lstrip("#")
                if t and t not in skip_generic:
                    tag_counts[t] += 1
        for ment in re.findall(r"@([A-Z][A-Za-z0-9_-]{1,30})", raw):
            mention_counts[ment] += 1

    # Helpful starter suggestions if a Life Theme has few entries yet
    starter_map = {
        "work_business": ["strategy", "client", "launch", "milestone", "pipeline"],
        "finances": ["budget", "savings", "revenue", "investing", "stewardship"],
        "mind": ["clarity", "focus", "gratitude", "reading", "calm"],
        "body": ["sleep", "walk", "workout", "nutrition", "recovery"],
        "relationships": ["family", "mentorship", "encouragement", "community", "care"],
        "growth": ["learning", "craft", "lesson", "habit", "vision"],
        "story": ["milestone", "memory", "faith", "joy", "reflection"],
    }
    tags_out = [{"tag": t, "count": c} for t, c in tag_counts.most_common(8)]
    if len(tags_out) < 4:
        existing_tags = {x["tag"] for x in tags_out}
        for fallback_t in starter_map.get(pillar_id, ["reflection", "focus", "progress", "gratitude"]):
            if fallback_t not in existing_tags and len(tags_out) < 6:
                tags_out.append({"tag": fallback_t, "count": 0})

    mentions_out = [{"name": m, "count": c} for m, c in mention_counts.most_common(6)]
    result = {"pillar_id": pillar_id, "tags": tags_out, "mentions": mentions_out}
    cache_set(user.id, ckey, result, ttl_sec=25.0)
    return result


@router.get("/stream")
async def list_journal_stream(
    pillar: Optional[str] = Query(default=None),
    domain: Optional[str] = Query(default=None),
    modality: Optional[str] = Query(default=None),
    sort: str = Query(default="pinned_first"),
    q: Optional[str] = Query(default=None, max_length=120),
    pinned_only: bool = Query(default=False),
    limit: int = Query(default=25, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return paginated documented entries across all dates with sort, modality, domain, and Life Theme filters."""
    stmt = (
        select(Capture)
        .options(selectinload(Capture.signals))
        .where(Capture.user_id == user.id)
        .order_by(Capture.entry_date.desc(), Capture.captured_at.desc())
    )
    if domain in {"personal", "business", "both"}:
        stmt = stmt.where(Capture.domain == domain)
    if modality in {"text", "voice", "photo"}:
        stmt = stmt.where(Capture.modality == modality)
    if pinned_only:
        stmt = stmt.where(Capture.is_pinned.is_(True))

    rows = (await db.execute(stmt)).scalars().all()
    vault = get_user_vault(user)
    serialized_all = [_serialize_capture(c, vault=vault) for c in rows]

    theme_counts: dict[str, int] = {}
    matched: list[dict] = []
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
        matched.append(cap_out.model_dump(mode="json"))

    sort_key = (sort or "pinned_first").strip().lower()
    if sort_key == "oldest":
        matched.sort(key=lambda item: (item["entry_date"], item["captured_at"]))
    elif sort_key == "newest":
        matched.sort(key=lambda item: (item["entry_date"], item["captured_at"]), reverse=True)
    elif sort_key == "highest_value":
        matched.sort(
            key=lambda item: (
                max((int(s.get("business_value_score", 0)) for s in (item.get("signals") or [])), default=0),
                item["entry_date"],
                item["captured_at"],
            ),
            reverse=True,
        )
    else:
        matched.sort(
            key=lambda item: (1 if item.get("is_pinned") else 0, item["entry_date"], item["captured_at"]),
            reverse=True,
        )

    page = matched[offset : offset + limit]
    has_more = (offset + len(page)) < len(matched)

    return {
        "total": len(matched),
        "all_count": len(serialized_all),
        "limit": limit,
        "offset": offset,
        "has_more": has_more,
        "next_offset": offset + len(page) if has_more else None,
        "theme_counts": theme_counts,
        "captures": page,
    }


@router.get("/chapters")
async def list_chapters(
    limit: int = Query(default=60, ge=1, le=366),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    vault = get_user_vault(user)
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
    vault = get_user_vault(user)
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
    invalidate_user_cache(user.id)
    res = await db.execute(
        select(DailyChapter)
        .execution_options(populate_existing=True)
        .options(selectinload(DailyChapter.captures).selectinload(Capture.signals))
        .where(DailyChapter.id == chapter.id)
    )
    out = _serialize_chapter(res.scalar_one(), vault=vault)
    cache_set(user.id, f"chapter:{payload.entry_date.isoformat()}", out.model_dump(mode="json"))
    return out


async def _index_capture_local_embedding(
    *,
    capture_id: str,
    user_id: str,
    entry_date: date,
    domain: str,
    source_text: str,
) -> None:
    """Compute and store a fast local semantic vector in the background after pure instant save."""
    try:
        factory = get_session_factory()
        async with factory() as db:
            await upsert_capture_embedding(
                db,
                user_id=user_id,
                capture_id=capture_id,
                entry_date=entry_date,
                domain=domain,
                raw_text=source_text,
                allow_external_ai=False,
            )
            await db.commit()
    except Exception:
        pass


async def _enrich_capture_in_background(
    *,
    capture_id: str,
    user_id: str,
    source_text: str,
    requested_domain: str,
    pillar_hint: Optional[str],
) -> None:
    """Upgrade a saved capture's signals and semantic vector asynchronously after instant save."""
    try:
        factory = get_session_factory()
        async with factory() as db:
            user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
            capture = (
                await db.execute(select(Capture).where(Capture.id == capture_id, Capture.user_id == user_id))
            ).scalar_one_or_none()
            if user is None or capture is None:
                return

            vault = get_user_vault(user)
            allow_ai = is_external_ai_allowed(
                user.privacy_config,
                domain=capture.domain,
                visibility=capture.visibility,
            )
            extracted = await extract_intelligence(
                source_text,
                requested_domain=requested_domain,
                pillar_hint=pillar_hint,
                user_pillars=user.pillars_config or load_default_pillars(),
                allow_external_ai=allow_ai,
            )

            # Replace initial local signals only when an external provider enriched them
            if extracted.provider != "local":
                await db.execute(
                    delete(LifeSignal).where(LifeSignal.capture_id == capture.id, LifeSignal.user_id == user.id)
                )
                for sig in extracted.signals:
                    db.add(
                        LifeSignal(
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
                    )
                capture.sentiment_score = extracted.overall_sentiment
                chapter = (
                    await db.execute(
                        select(DailyChapter).where(
                            DailyChapter.id == capture.chapter_id, DailyChapter.user_id == user.id
                        )
                    )
                ).scalar_one_or_none()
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

            await upsert_capture_embedding(
                db,
                user_id=user.id,
                capture_id=capture.id,
                entry_date=capture.entry_date,
                domain=capture.domain,
                raw_text=source_text,
                allow_external_ai=allow_ai,
            )
            capture.enrichment_status = "done"
            await db.commit()
            invalidate_user_cache(user.id)
    except Exception:
        try:
            factory = get_session_factory()
            async with factory() as db:
                capture = (
                    await db.execute(select(Capture).where(Capture.id == capture_id, Capture.user_id == user_id))
                ).scalar_one_or_none()
                if capture is not None:
                    capture.enrichment_status = "done"
                    await db.commit()
        except Exception:
            pass


@router.post("/captures", response_model=CaptureOut, status_code=status.HTTP_201_CREATED)
async def create_capture(
    payload: CaptureCreateRequest,
    response: Response,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CaptureOut:
    """Save an encrypted capture swiftly and extract signals, decisions, and entities."""
    vault = get_user_vault(user)
    settings = get_settings()
    target_date = payload.entry_date or date.today()
    chapter = await _get_or_create_chapter(db, user.id, target_date)

    raw_cleaned = (payload.raw_text or "").strip()
    transcript_cleaned = (payload.transcript or "").strip() or None
    if not raw_cleaned and not transcript_cleaned:
        if payload.media_url:
            if payload.modality == "voice":
                dur_label = f" ({payload.audio_duration_sec}s)" if payload.audio_duration_sec else ""
                raw_cleaned = f"Voice note{dur_label}"
            else:
                raw_cleaned = "Photo memory"
        else:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Write a note, attach a photo, or record a voice note before saving.",
            )

    source_text = (transcript_cleaned or raw_cleaned).strip()
    privacy = resolve_privacy_config(getattr(user, "privacy_config", None))
    allow_ai = is_external_ai_allowed(
        privacy,
        domain=payload.domain,
        visibility=payload.visibility,
    )
    has_external_ai = (
        allow_ai
        and settings.ai_provider.strip().lower() != "local"
        and (settings.is_gemini_enabled() or settings.is_neon_ai_gateway_enabled())
    )

    # Option 4 (Hybrid Executive Default): "instant" mode skips automatic external AI unless user opted in for Business
    is_instant_mode = payload.extraction_mode == "instant"
    auto_biz_opt_in = bool(
        is_instant_mode
        and privacy.get("auto_extract_business", False)
        and payload.domain in {"business", "both"}
        and has_external_ai
    )
    use_deferred = bool((payload.defer_enrichment and not is_instant_mode and has_external_ai) or auto_biz_opt_in)
    run_local_now = bool(is_instant_mode or payload.defer_enrichment)

    extracted = await extract_intelligence(
        source_text,
        requested_domain=payload.domain,
        pillar_hint=payload.pillar_hint,
        user_pillars=user.pillars_config or load_default_pillars(),
        allow_external_ai=False if run_local_now else allow_ai,
    )

    initial_status = (
        "enriching"
        if use_deferred
        else ("ai_enriched" if extracted.provider != "local" else ("local" if is_instant_mode else "done"))
    )

    capture = Capture(
        user_id=user.id,
        chapter_id=chapter.id,
        entry_date=target_date,
        modality=payload.modality,
        raw_text_encrypted=vault.encrypt(raw_cleaned),
        transcript_encrypted=vault.encrypt(transcript_cleaned) if transcript_cleaned else None,
        media_url=payload.media_url,
        audio_duration_sec=payload.audio_duration_sec,
        domain=payload.domain,
        visibility=payload.visibility,
        enrichment_status=initial_status,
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

    if not run_local_now:
        await upsert_capture_embedding(
            db,
            user_id=user.id,
            capture_id=capture.id,
            entry_date=target_date,
            domain=payload.domain,
            raw_text=source_text,
            allow_external_ai=allow_ai,
        )

    txid = await get_pg_txid(db)
    await db.commit()
    invalidate_user_cache(user.id)
    if use_deferred or (payload.defer_enrichment and not is_instant_mode):
        background_tasks.add_task(
            _enrich_capture_in_background,
            capture_id=capture.id,
            user_id=user.id,
            source_text=source_text,
            requested_domain=payload.domain,
            pillar_hint=payload.pillar_hint,
        )
    elif is_instant_mode:
        background_tasks.add_task(
            _index_capture_local_embedding,
            capture_id=capture.id,
            user_id=user.id,
            entry_date=target_date,
            domain=payload.domain,
            source_text=source_text,
        )
    if txid:
        response.headers["X-Neon-Txid"] = txid
    return _serialize_capture(capture, signals_override=created_signals, vault=vault)


@router.post("/captures/{capture_id}/extract")
async def extract_capture_signals_on_demand(
    capture_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Run intentional AI signal extraction and vector indexing on demand for a single saved entry."""
    vault = get_user_vault(user)
    settings = get_settings()
    res = await db.execute(
        select(Capture)
        .options(selectinload(Capture.signals))
        .where(Capture.id == capture_id, Capture.user_id == user.id)
    )
    capture = res.scalar_one_or_none()
    if capture is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entry not found.")

    source_text = (
        vault.decrypt(capture.transcript_encrypted)
        or vault.decrypt(capture.raw_text_encrypted)
        or ""
    ).strip()
    if not source_text:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Entry has no text to analyze.")

    privacy = resolve_privacy_config(getattr(user, "privacy_config", None))
    allow_ai = is_external_ai_allowed(privacy, domain=capture.domain, visibility=capture.visibility)
    existing_pillar = capture.signals[0].pillar if capture.signals else None

    extracted = await extract_intelligence(
        source_text,
        requested_domain=capture.domain,
        pillar_hint=existing_pillar,
        user_pillars=user.pillars_config or load_default_pillars(),
        allow_external_ai=allow_ai,
    )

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

    capture.sentiment_score = extracted.overall_sentiment
    capture.enrichment_status = "ai_enriched" if extracted.provider != "local" else "local"

    chapter = (
        await db.execute(
            select(DailyChapter).where(DailyChapter.id == capture.chapter_id, DailyChapter.user_id == user.id)
        )
    ).scalar_one_or_none()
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

    await upsert_capture_embedding(
        db,
        user_id=user.id,
        capture_id=capture.id,
        entry_date=capture.entry_date,
        domain=capture.domain,
        raw_text=source_text,
        allow_external_ai=allow_ai,
    )
    await db.commit()
    invalidate_user_cache(user.id)

    ai_applied = extracted.provider != "local"
    if ai_applied:
        reason = f"Signals extracted via {extracted.provider}."
    elif privacy["ai_local_only"]:
        reason = "Refreshed locally; Local-Only AI Mode is enabled in Privacy Vault."
    elif privacy["ai_exclude_private"] and capture.domain == "personal" and capture.visibility == "private":
        reason = "Refreshed locally; private entries are excluded from external AI in Privacy Vault."
    elif not settings.is_gemini_enabled() and not settings.is_neon_ai_gateway_enabled():
        reason = "Refreshed with local NLP; configure GEMINI_API_KEY for cloud AI extraction."
    else:
        reason = "Refreshed with local NLP fallback."

    return {
        "capture": _serialize_capture(capture, signals_override=refreshed_signals, vault=vault).model_dump(mode="json"),
        "provider": extracted.provider,
        "ai_applied": ai_applied,
        "reason": reason,
    }


@router.patch("/captures/{capture_id}", response_model=CaptureOut)
async def update_capture(
    capture_id: str,
    payload: CaptureUpdateRequest,
    background_tasks: BackgroundTasks,
    response: Response,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CaptureOut:
    """Update an existing Daily Stream or Journal Stream entry swiftly and refresh its extracted signals."""
    vault = get_user_vault(user)
    res = await db.execute(
        select(Capture).where(Capture.id == capture_id, Capture.user_id == user.id)
    )
    capture = res.scalar_one_or_none()
    if capture is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entry not found.")

    cleaned_text = payload.raw_text.strip()
    if not cleaned_text:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Entry text cannot be empty.")

    if payload.domain is not None:
        capture.domain = payload.domain
    if payload.visibility is not None:
        capture.visibility = payload.visibility
    if payload.is_pinned is not None:
        capture.is_pinned = payload.is_pinned

    is_instant_mode = payload.extraction_mode == "instant"
    allow_ai = is_external_ai_allowed(
        user.privacy_config,
        domain=capture.domain,
        visibility=capture.visibility,
    )
    # Include both active and archived Life Themes so editing an entry in any theme preserves its pillar cleanly
    active_pillars = list(user.pillars_config or load_default_pillars())
    archived_pillars = list((user.studio_config or {}).get("archived_pillars") or [])
    known_ids = {p.get("id") for p in active_pillars}
    combined_pillars = active_pillars + [a for a in archived_pillars if a.get("id") not in known_ids]

    extracted = await extract_intelligence(
        cleaned_text,
        requested_domain=capture.domain,
        pillar_hint=payload.pillar_hint,
        user_pillars=combined_pillars,
        allow_external_ai=False if is_instant_mode else allow_ai,
    )
    if is_instant_mode:
        capture.enrichment_status = "local"
    elif extracted.provider != "local":
        capture.enrichment_status = "ai_enriched"

    capture.raw_text_encrypted = vault.encrypt(cleaned_text)
    if capture.modality == "voice":
        capture.transcript_encrypted = vault.encrypt(cleaned_text)
    capture.sentiment_score = extracted.overall_sentiment

    await db.execute(
        delete(LifeSignal).where(LifeSignal.capture_id == capture.id, LifeSignal.user_id == user.id)
    )

    refreshed_signals: list[LifeSignal] = []
    for sig in extracted.signals:
        target_pillar = payload.pillar_hint or sig.pillar
        row = LifeSignal(
            user_id=user.id,
            capture_id=capture.id,
            entry_date=capture.entry_date,
            pillar=target_pillar,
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

    if not refreshed_signals:
        fallback_pillar = payload.pillar_hint or extracted.dominant_pillar or ("work_business" if capture.domain == "business" else "mind")
        fallback_row = LifeSignal(
            user_id=user.id,
            capture_id=capture.id,
            entry_date=capture.entry_date,
            pillar=fallback_pillar,
            domain=capture.domain,
            signal_type="reflection",
            title_encrypted=vault.encrypt(cleaned_text[:110]) or "",
            detail_encrypted=vault.encrypt(cleaned_text[:500]),
            sentiment=float(extracted.overall_sentiment or 0.0),
            energy_impact=0,
            business_value_score=0,
            tags=[fallback_pillar],
        )
        db.add(fallback_row)
        refreshed_signals.append(fallback_row)

    if capture.chapter_id:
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
            chapter.dominant_pillar = payload.pillar_hint or extracted.dominant_pillar

    if not is_instant_mode:
        try:
            await upsert_capture_embedding(
                db,
                user_id=user.id,
                capture_id=capture.id,
                entry_date=capture.entry_date,
                domain=capture.domain,
                raw_text=cleaned_text,
                allow_external_ai=allow_ai,
            )
        except Exception:
            pass

    txid = await get_pg_txid(db)
    await db.commit()
    invalidate_user_cache(user.id)
    if is_instant_mode:
        background_tasks.add_task(
            _index_capture_local_embedding,
            capture_id=capture.id,
            user_id=user.id,
            entry_date=capture.entry_date,
            domain=capture.domain,
            source_text=cleaned_text,
        )
    if txid:
        response.headers["X-Neon-Txid"] = txid
    return _serialize_capture(capture, signals_override=refreshed_signals, vault=vault)


@router.patch("/captures/{capture_id}/pin")
async def toggle_capture_pin(
    capture_id: str,
    payload: Optional[CapturePinRequest] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Pin or unpin a journal entry for fast reference at the top of its Life Theme."""
    res = await db.execute(
        select(Capture).where(Capture.id == capture_id, Capture.user_id == user.id)
    )
    capture = res.scalar_one_or_none()
    if capture is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entry not found.")
    if payload is not None and payload.is_pinned is not None:
        capture.is_pinned = payload.is_pinned
    else:
        capture.is_pinned = not bool(getattr(capture, "is_pinned", False))
    await db.commit()
    invalidate_user_cache(user.id)
    return {"id": capture.id, "is_pinned": capture.is_pinned}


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
    invalidate_user_cache(user.id)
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
    filename = f"media_{secrets.token_hex(8)}{suffix}"
    stored = await put_user_media(user.id, filename, content, content_type=file.content_type)
    return {"media_url": f"/api/media/{filename}", "storage": stored["backend"]}


@router.post("/voice-transcribe")
async def voice_transcribe_to_insight(
    file: UploadFile = File(...),
    domain: str = Form(default="personal"),
    browser_transcript: str = Form(default=""),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Store a private voice memo, transcribe via 3-tier pipeline, and return AI suggestions."""
    settings = get_settings()
    suffix = Path(file.filename or "voice_pause.webm").suffix.lower()
    if suffix not in AUDIO_MIME_BY_EXT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported audio format. Use WEBM, MP4, WAV, MP3, OGG, M4A, or AAC.",
        )
    content = await file.read()
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Audio exceeds {settings.max_upload_mb} MB limit.",
        )

    mime_type = AUDIO_MIME_BY_EXT[suffix]
    filename = f"voice_{secrets.token_hex(8)}{suffix}"
    stored = await put_user_media(user.id, filename, content, content_type=mime_type)

    vault = get_user_vault(user)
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
    known_people = [(vault.decrypt(e.name_encrypted) or "", e.domain) for e in people_res.scalars().all()]
    known_topics = [vault.decrypt(e.name_encrypted) or "" for e in topics_res.scalars().all()]
    safe_domain = domain if domain in {"personal", "business", "both"} else "personal"
    allow_ai = is_external_ai_allowed(
        user.privacy_config,
        domain=safe_domain,
        visibility="business_workspace" if safe_domain == "business" else "private",
    )

    result = await transcribe_voice_to_insight(
        content,
        mime_type=mime_type,
        requested_domain=safe_domain,
        known_people=known_people,
        known_topics=known_topics,
        user_pillars=user.pillars_config or load_default_pillars(),
        user_id=user.id,
        allow_external_ai=allow_ai,
        browser_transcript=browser_transcript,
    )
    return {
        "media_url": f"/api/media/{filename}",
        "storage": stored["backend"],
        **result,
    }


@router.post("/chapter/{entry_date}/closeout-draft")
async def generate_chapter_closeout_draft(
    entry_date: date,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Generate a 30-second AI-guided evening closeout draft from today's captures and outcomes."""
    vault = get_user_vault(user)
    privacy = resolve_privacy_config(getattr(user, "privacy_config", None))
    res = await db.execute(
        select(DailyChapter)
        .options(selectinload(DailyChapter.captures))
        .where(DailyChapter.user_id == user.id, DailyChapter.entry_date == entry_date)
    )
    chapter = res.scalar_one_or_none()
    if chapter is None:
        return await generate_evening_closeout_ai(
            entry_date=entry_date.isoformat(),
            existing_headline=None,
            outcomes=[],
            captures_text=[],
            avg_sentiment=None,
            existing_pulse={},
            business_role=user.business_role or "Builder and Strategist",
            allow_external_ai=not privacy["ai_local_only"],
        )

    captures_for_ai = [
        c
        for c in sorted(chapter.captures or [], key=lambda x: x.captured_at)
        if is_external_ai_allowed(privacy, domain=c.domain, visibility=c.visibility)
    ]
    all_captures = sorted(chapter.captures or [], key=lambda x: x.captured_at)
    captures_text = [
        (vault.decrypt(c.raw_text_encrypted) or vault.decrypt(c.transcript_encrypted) or "").strip()
        for c in (captures_for_ai if (not privacy["ai_local_only"] and privacy["ai_exclude_private"]) else all_captures)
    ]
    captures_text = [t for t in captures_text if t]
    allow_ai = (not privacy["ai_local_only"]) and (bool(captures_for_ai) or not privacy["ai_exclude_private"])
    return await generate_evening_closeout_ai(
        entry_date=entry_date.isoformat(),
        existing_headline=vault.decrypt(chapter.headline_encrypted),
        outcomes=list(chapter.top_outcomes or []),
        captures_text=captures_text,
        avg_sentiment=chapter.sentiment_avg,
        existing_pulse={
            "mood_pm": chapter.mood_pm,
            "focus_pm": chapter.focus_pm,
            "stress_pm": chapter.stress_pm,
            "fulfillment_pm": chapter.fulfillment_pm,
        },
        business_role=user.business_role or "Builder and Strategist",
        allow_external_ai=allow_ai,
    )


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
    invalidate_user_cache(user.id)
    return _serialize_signal(signal, vault=get_user_vault(user))


@router.post("/decisions", status_code=status.HTTP_201_CREATED)
async def create_decision(
    payload: DecisionCreateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    vault = get_user_vault(user)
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
    invalidate_user_cache(user.id)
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
    vault = get_user_vault(user)
    res = await db.execute(select(Decision).where(Decision.id == decision_id, Decision.user_id == user.id))
    row = res.scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Decision not found.")
    row.actual_outcome_encrypted = vault.encrypt(payload.actual_outcome.strip())
    row.outcome_score = payload.outcome_score
    row.status = "reviewed"
    await db.commit()
    invalidate_user_cache(user.id)
    return {
        "id": row.id,
        "status": row.status,
        "outcome_score": row.outcome_score,
        "actual_outcome": payload.actual_outcome.strip(),
    }
