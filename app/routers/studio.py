"""User-modifiable Design Studio endpoints for themes, textures, patterns, and pillars."""

from __future__ import annotations

import re
import secrets
from datetime import date
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.models import User
from app.routers.deps import get_current_user
from app.schemas import FestiveSeasonGuideRequest, StudioUpdateRequest
from app.services.compliance import record_audit
from app.services.defaults import (
    default_user_studio_config,
    load_default_pillars,
    load_theme_catalog,
    resolve_privacy_config,
)
from app.services.fast_cache import invalidate_user_cache
from app.services.seasons import enrich_festive_seasons_catalog, guide_festive_season_ai
from app.services.storage import put_user_media

router = APIRouter(prefix="/api/studio", tags=["studio"])

ALLOWED_IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp"}
HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _slugify_pillar(name: str, existing: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")[:32] or "pillar"
    candidate = base
    counter = 2
    while candidate in existing:
        candidate = f"{base[:26]}_{counter}"
        counter += 1
    return candidate


def _normalize_pillars(raw_pillars: list[dict]) -> list[dict]:
    if len(raw_pillars) < 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Keep at least 1 active life theme.",
        )
    normalized: list[dict] = []
    seen_ids: set[str] = set()
    for item in raw_pillars:
        name = str(item.get("name", "")).strip()[:40]
        if not name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Every life theme requires a name.",
            )
        raw_id = str(item.get("id", "")).strip().lower()
        pid = raw_id if (raw_id and re.match(r"^[a-z0-9_]{1,36}$", raw_id) and raw_id not in seen_ids) else _slugify_pillar(name, seen_ids)
        seen_ids.add(pid)
        color = str(item.get("color", "#D95D39")).strip()
        if not HEX_COLOR_RE.match(color):
            color = "#D95D39"
        short = str(item.get("short", "")).strip()[:16] or name.split(" ")[0][:16]
        normalized.append(
            {
                "id": pid,
                "name": name,
                "short": short,
                "color": color,
                "icon": str(item.get("icon", "spark"))[:24],
                "weight": float(item.get("weight", 1.0)),
                "description": str(item.get("description", "")).strip()[:160],
            }
        )
    return normalized


@router.get("/catalog")
async def studio_catalog(on_date: Optional[date] = Query(default=None)) -> dict:
    """Return all file-backed artistic palettes, patterns, banners, festive seasons, and default pillars."""
    theme_catalog = load_theme_catalog()
    festive = enrich_festive_seasons_catalog(theme_catalog.get("festive_seasons", []), as_of=on_date)
    return {
        "themes": theme_catalog,
        "default_pillars": load_default_pillars(),
        "festive_calendar": festive,
    }


@router.post("/seasons/guide")
async def guide_festive_season(
    payload: FestiveSeasonGuideRequest,
    user: User = Depends(get_current_user),
) -> dict:
    """Guide authentic colors, celebration ideas, motif, and reflection prompt for a festive season."""
    privacy = resolve_privacy_config(getattr(user, "privacy_config", None))
    return await guide_festive_season_ai(
        payload.name,
        notes=payload.notes,
        allow_external_ai=not privacy["ai_local_only"],
    )


@router.patch("/preferences")
async def update_studio_preferences(
    payload: StudioUpdateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Persist user theme, color, pattern, banner, and pillar edits without code changes."""
    if payload.studio_config is not None:
        merged = dict(user.studio_config or default_user_studio_config())
        merged.update(payload.studio_config)
        user.studio_config = merged
    if payload.pillars_config is not None:
        user.pillars_config = _normalize_pillars(payload.pillars_config)

    await record_audit(db, user_id=user.id, action="update", resource="studio", detail="Design studio updated.")
    await db.commit()
    invalidate_user_cache(user.id)
    return {
        "studio_config": user.studio_config,
        "pillars_config": user.pillars_config,
    }


@router.post("/banner-upload")
async def upload_custom_banner(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Allow users to upload custom artistic cover artwork into isolated user storage."""
    settings = get_settings()
    suffix = Path(file.filename or "cover.jpg").suffix.lower()
    if suffix not in ALLOWED_IMAGE_EXT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported image format. Use PNG, JPG, or WEBP.",
        )

    content = await file.read()
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Image exceeds {settings.max_upload_mb} MB limit.",
        )

    filename = f"banner_{secrets.token_hex(8)}{suffix}"
    await put_user_media(user.id, filename, content, content_type=file.content_type)

    url = f"/api/media/{filename}"
    merged = dict(user.studio_config or default_user_studio_config())
    merged["banner"] = url
    user.studio_config = merged
    await record_audit(db, user_id=user.id, action="upload", resource="banner", detail="Custom cover uploaded.")
    await db.commit()
    return {"banner_url": url}
