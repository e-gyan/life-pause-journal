"""Compliance helpers: redacted audit logs, GDPR export, and right to erasure."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog, Capture, DailyChapter, Decision, Entity, LifeSignal, User, WeeklyReview
from app.security import generate_wrapped_dek, get_user_vault, get_vault, redact_pii
from app.services.defaults import resolve_privacy_config
from app.services.fast_cache import invalidate_user_cache
from app.services.storage import delete_user_media


async def record_audit(
    db: AsyncSession,
    *,
    user_id: str | None,
    action: str,
    resource: str,
    detail: str = "",
) -> None:
    log = AuditLog(
        user_id=user_id,
        action=action,
        resource=resource,
        detail_redacted=redact_pii(detail)[:255],
    )
    db.add(log)


async def export_user_data(db: AsyncSession, user: User) -> dict[str, Any]:
    """Export all personal records in portable JSON format (GDPR Article 20)."""
    vault = get_user_vault(user)

    chapters_res = await db.execute(
        select(DailyChapter).where(DailyChapter.user_id == user.id).order_by(DailyChapter.entry_date.asc())
    )
    captures_res = await db.execute(
        select(Capture).where(Capture.user_id == user.id).order_by(Capture.captured_at.asc())
    )
    signals_res = await db.execute(
        select(LifeSignal).where(LifeSignal.user_id == user.id).order_by(LifeSignal.entry_date.asc())
    )
    decisions_res = await db.execute(
        select(Decision).where(Decision.user_id == user.id).order_by(Decision.entry_date.asc())
    )
    entities_res = await db.execute(
        select(Entity).where(Entity.user_id == user.id).order_by(Entity.mention_count.desc())
    )
    reviews_res = await db.execute(
        select(WeeklyReview).where(WeeklyReview.user_id == user.id).order_by(WeeklyReview.week_start.desc())
    )

    return {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "standard": "GDPR-Article-20-Portable-JSON",
        "profile": {
            "id": user.id,
            "email": vault.decrypt(user.email_encrypted),
            "full_name": vault.decrypt(user.full_name_encrypted),
            "timezone": user.timezone,
            "business_role": user.business_role,
            "studio_config": user.studio_config,
            "pillars_config": user.pillars_config,
            "privacy_config": resolve_privacy_config(user.privacy_config),
            "envelope_encryption": bool(user.dek_wrapped),
            "encryption_version": int(getattr(user, "encryption_version", 1) or 1),
            "created_at": user.created_at.isoformat(),
        },
        "daily_chapters": [
            {
                "entry_date": c.entry_date.isoformat(),
                "sleep_hours": c.sleep_hours,
                "energy_am": c.energy_am,
                "clarity_am": c.clarity_am,
                "mood_pm": c.mood_pm,
                "focus_pm": c.focus_pm,
                "stress_pm": c.stress_pm,
                "fulfillment_pm": c.fulfillment_pm,
                "deep_work_hours": c.deep_work_hours,
                "top_outcomes": c.top_outcomes,
                "headline": vault.decrypt(c.headline_encrypted),
                "dominant_pillar": c.dominant_pillar,
            }
            for c in chapters_res.scalars().all()
        ],
        "captures": [
            {
                "id": cap.id,
                "entry_date": cap.entry_date.isoformat(),
                "captured_at": cap.captured_at.isoformat(),
                "modality": cap.modality,
                "raw_text": vault.decrypt(cap.raw_text_encrypted),
                "transcript": vault.decrypt(cap.transcript_encrypted),
                "domain": cap.domain,
                "visibility": cap.visibility,
                "sentiment_score": cap.sentiment_score,
            }
            for cap in captures_res.scalars().all()
        ],
        "life_signals": [
            {
                "entry_date": s.entry_date.isoformat(),
                "pillar": s.pillar,
                "domain": s.domain,
                "signal_type": s.signal_type,
                "title": vault.decrypt(s.title_encrypted),
                "detail": vault.decrypt(s.detail_encrypted),
                "sentiment": s.sentiment,
                "energy_impact": s.energy_impact,
                "business_value_score": s.business_value_score,
                "status": s.status,
                "tags": s.tags,
            }
            for s in signals_res.scalars().all()
        ],
        "decisions": [
            {
                "entry_date": d.entry_date.isoformat(),
                "domain": d.domain,
                "title": vault.decrypt(d.title_encrypted),
                "rationale": vault.decrypt(d.rationale_encrypted),
                "expected_outcome": vault.decrypt(d.expected_outcome_encrypted),
                "confidence_score": d.confidence_score,
                "review_date": d.review_date.isoformat(),
                "actual_outcome": vault.decrypt(d.actual_outcome_encrypted),
                "outcome_score": d.outcome_score,
                "status": d.status,
            }
            for d in decisions_res.scalars().all()
        ],
        "entities": [
            {
                "entity_type": e.entity_type,
                "name": vault.decrypt(e.name_encrypted),
                "domain": e.domain,
                "mention_count": e.mention_count,
                "avg_energy_impact": e.avg_energy_impact,
                "avg_sentiment": e.avg_sentiment,
            }
            for e in entities_res.scalars().all()
        ],
        "weekly_reviews": [
            {
                "week_start": r.week_start.isoformat(),
                "week_end": r.week_end.isoformat(),
                "trigger_source": r.trigger_source,
                "momentum_score": r.momentum_score,
                "burnout_level": r.burnout_level,
                "review_json": vault.decrypt(r.review_json_encrypted),
            }
            for r in reviews_res.scalars().all()
        ],
    }


async def rotate_user_envelope_key(db: AsyncSession, user: User) -> dict[str, Any]:
    """Generate a fresh per-user DEK and re-encrypt all tenant PII fields under the new envelope key."""
    old_vault = get_user_vault(user)
    _, new_wrapped_dek = generate_wrapped_dek()
    new_vault = get_vault().for_user_dek(new_wrapped_dek)

    def _reencrypt(token: str | None) -> str | None:
        if token is None:
            return None
        plain = old_vault.decrypt(token)
        return new_vault.encrypt(plain)

    records_rotated = 0

    user.email_encrypted = _reencrypt(user.email_encrypted) or ""
    user.full_name_encrypted = _reencrypt(user.full_name_encrypted) or ""
    records_rotated += 1

    chapters = (await db.execute(select(DailyChapter).where(DailyChapter.user_id == user.id))).scalars().all()
    for c in chapters:
        if c.headline_encrypted is not None:
            c.headline_encrypted = _reencrypt(c.headline_encrypted)
            records_rotated += 1

    captures = (await db.execute(select(Capture).where(Capture.user_id == user.id))).scalars().all()
    for cap in captures:
        if cap.raw_text_encrypted is not None:
            cap.raw_text_encrypted = _reencrypt(cap.raw_text_encrypted)
        if cap.transcript_encrypted is not None:
            cap.transcript_encrypted = _reencrypt(cap.transcript_encrypted)
        records_rotated += 1

    signals = (await db.execute(select(LifeSignal).where(LifeSignal.user_id == user.id))).scalars().all()
    for s in signals:
        s.title_encrypted = _reencrypt(s.title_encrypted) or ""
        if s.detail_encrypted is not None:
            s.detail_encrypted = _reencrypt(s.detail_encrypted)
        records_rotated += 1

    decisions = (await db.execute(select(Decision).where(Decision.user_id == user.id))).scalars().all()
    for d in decisions:
        d.title_encrypted = _reencrypt(d.title_encrypted) or ""
        if d.rationale_encrypted is not None:
            d.rationale_encrypted = _reencrypt(d.rationale_encrypted)
        if d.expected_outcome_encrypted is not None:
            d.expected_outcome_encrypted = _reencrypt(d.expected_outcome_encrypted)
        if d.actual_outcome_encrypted is not None:
            d.actual_outcome_encrypted = _reencrypt(d.actual_outcome_encrypted)
        records_rotated += 1

    entities = (await db.execute(select(Entity).where(Entity.user_id == user.id))).scalars().all()
    for e in entities:
        e.name_encrypted = _reencrypt(e.name_encrypted) or ""
        records_rotated += 1

    reviews = (await db.execute(select(WeeklyReview).where(WeeklyReview.user_id == user.id))).scalars().all()
    for r in reviews:
        r.review_json_encrypted = _reencrypt(r.review_json_encrypted) or ""
        records_rotated += 1

    user.dek_wrapped = new_wrapped_dek
    user.encryption_version = max(2, int(getattr(user, "encryption_version", 1) or 1) + 1)

    await record_audit(
        db,
        user_id=user.id,
        action="rotate_dek",
        resource="vault",
        detail=f"Rotated per-user envelope DEK to v{user.encryption_version} ({records_rotated} records).",
    )
    await db.commit()
    invalidate_user_cache(user.id)
    return {
        "status": "rotated",
        "envelope_encryption": True,
        "encryption_version": user.encryption_version,
        "records_rotated": records_rotated,
    }


async def erase_user_account(db: AsyncSession, user: User) -> None:
    """Cryptographically shred tenant DEK and permanently purge all user PII and media (GDPR Article 17)."""
    uid = user.id
    user.dek_wrapped = None
    await db.flush()
    await delete_user_media(uid)
    await db.execute(delete(AuditLog).where(AuditLog.user_id == uid))
    await db.delete(user)
    await db.commit()
    invalidate_user_cache(uid)
