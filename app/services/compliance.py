"""Compliance helpers: redacted audit logs, GDPR export, and right to erasure."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog, Capture, DailyChapter, Decision, Entity, LifeSignal, User, WeeklyReview
from app.security import generate_wrapped_dek, get_user_vault, get_vault, redact_pii
from app.services.defaults import load_default_pillars, resolve_privacy_config
from app.services.extractor import extract_local
from app.services.fast_cache import invalidate_user_cache
from app.services.mysword import delete_user_mysword_modules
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
                "is_pinned": bool(getattr(cap, "is_pinned", False)),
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


async def import_user_data(
    db: AsyncSession,
    user: User,
    snapshot: dict[str, Any],
    *,
    restore_preferences: bool = False,
) -> dict[str, Any]:
    """Idempotently restore an exported GDPR JSON snapshot encrypted under the user's active envelope DEK."""
    if not isinstance(snapshot, dict):
        raise ValueError("Snapshot payload must be a JSON object.")

    vault = get_user_vault(user)
    chapters_in = snapshot.get("daily_chapters") or []
    captures_in = snapshot.get("captures") or []
    decisions_in = snapshot.get("decisions") or []
    profile_in = snapshot.get("profile") or {}

    if not isinstance(chapters_in, list) or not isinstance(captures_in, list) or not isinstance(decisions_in, list):
        raise ValueError("Snapshot lists (daily_chapters, captures, decisions) are malformed.")

    # Load existing chapters, capture fingerprints, and decision fingerprints for safe idempotent merge
    existing_chapters = {
        c.entry_date: c
        for c in (
            await db.execute(select(DailyChapter).where(DailyChapter.user_id == user.id))
        ).scalars().all()
    }
    existing_cap_keys: set[tuple[str, str]] = set()
    for cap in (await db.execute(select(Capture).where(Capture.user_id == user.id))).scalars().all():
        dec_txt = (vault.decrypt(cap.raw_text_encrypted) or "").strip()
        existing_cap_keys.add((cap.entry_date.isoformat(), dec_txt))

    existing_dec_keys: set[tuple[str, str]] = set()
    for dec in (await db.execute(select(Decision).where(Decision.user_id == user.id))).scalars().all():
        dec_title = (vault.decrypt(dec.title_encrypted) or "").strip()
        existing_dec_keys.add((dec.entry_date.isoformat(), dec_title))

    chapters_restored = 0
    captures_restored = 0
    decisions_restored = 0
    skipped_duplicates = 0

    def _parse_date(val: Any) -> date | None:
        if not val:
            return None
        try:
            return date.fromisoformat(str(val)[:10])
        except ValueError:
            return None

    for ch in chapters_in:
        if not isinstance(ch, dict):
            continue
        ed = _parse_date(ch.get("entry_date"))
        if ed is None:
            continue
        row = existing_chapters.get(ed)
        if row is None:
            row = DailyChapter(user_id=user.id, entry_date=ed, top_outcomes=[])
            db.add(row)
            existing_chapters[ed] = row
            chapters_restored += 1
        for num_field in (
            "sleep_hours",
            "energy_am",
            "clarity_am",
            "mood_pm",
            "focus_pm",
            "stress_pm",
            "fulfillment_pm",
            "deep_work_hours",
        ):
            if getattr(row, num_field) is None and ch.get(num_field) is not None:
                setattr(row, num_field, ch.get(num_field))
        if not row.top_outcomes and isinstance(ch.get("top_outcomes"), list):
            row.top_outcomes = ch["top_outcomes"]
        if not row.headline_encrypted and ch.get("headline"):
            row.headline_encrypted = vault.encrypt(str(ch["headline"]).strip())
        if not row.dominant_pillar and ch.get("dominant_pillar"):
            row.dominant_pillar = str(ch["dominant_pillar"])[:40]

    await db.flush()

    pillars_cfg = user.pillars_config or load_default_pillars()
    for cap in captures_in:
        if not isinstance(cap, dict):
            continue
        ed = _parse_date(cap.get("entry_date"))
        raw_text = str(cap.get("raw_text") or cap.get("transcript") or "").strip()
        if ed is None or not raw_text:
            continue
        fp = (ed.isoformat(), raw_text)
        if fp in existing_cap_keys:
            skipped_duplicates += 1
            continue
        existing_cap_keys.add(fp)

        chapter = existing_chapters.get(ed)
        if chapter is None:
            chapter = DailyChapter(user_id=user.id, entry_date=ed, top_outcomes=[])
            db.add(chapter)
            await db.flush()
            existing_chapters[ed] = chapter
            chapters_restored += 1

        domain = str(cap.get("domain") or "personal")
        if domain not in {"personal", "business", "both"}:
            domain = "personal"
        visibility = str(cap.get("visibility") or ("business_workspace" if domain == "business" else "private"))
        if visibility not in {"private", "business_workspace", "shareable"}:
            visibility = "private"

        cap_row = Capture(
            user_id=user.id,
            chapter_id=chapter.id,
            entry_date=ed,
            modality=str(cap.get("modality") or "text")[:16],
            raw_text_encrypted=vault.encrypt(raw_text),
            transcript_encrypted=vault.encrypt(str(cap["transcript"])) if cap.get("transcript") else None,
            domain=domain,
            visibility=visibility,
            enrichment_status="local",
            sentiment_score=float(cap.get("sentiment_score") or 0.0),
            is_pinned=bool(cap.get("is_pinned", False)),
        )
        db.add(cap_row)
        await db.flush()

        # Populate fast local signals so restored entries immediately enrich Stream, Analytics, and Business Cockpit
        extracted = extract_local(raw_text, requested_domain=domain, user_pillars=pillars_cfg)
        for sig in extracted.signals:
            db.add(
                LifeSignal(
                    user_id=user.id,
                    capture_id=cap_row.id,
                    entry_date=ed,
                    pillar=sig.pillar,
                    domain=sig.domain,
                    signal_type=sig.signal_type,
                    title_encrypted=vault.encrypt(sig.title) or "",
                    detail_encrypted=vault.encrypt(sig.detail),
                    sentiment=float(sig.sentiment),
                    energy_impact=int(sig.energy_impact),
                    business_value_score=int(sig.business_value_score),
                    status="active",
                    tags=list(sig.tags or []),
                )
            )
        captures_restored += 1

    for dec in decisions_in:
        if not isinstance(dec, dict):
            continue
        ed = _parse_date(dec.get("entry_date"))
        title = str(dec.get("title") or "").strip()
        if ed is None or not title:
            continue
        fp = (ed.isoformat(), title)
        if fp in existing_dec_keys:
            skipped_duplicates += 1
            continue
        existing_dec_keys.add(fp)
        rev_d = _parse_date(dec.get("review_date")) or ed
        d_domain = str(dec.get("domain") or "business")
        if d_domain not in {"personal", "business", "both"}:
            d_domain = "business"
        db.add(
            Decision(
                user_id=user.id,
                entry_date=ed,
                domain=d_domain,
                title_encrypted=vault.encrypt(title) or "",
                rationale_encrypted=vault.encrypt(str(dec["rationale"])) if dec.get("rationale") else None,
                expected_outcome_encrypted=vault.encrypt(str(dec["expected_outcome"])) if dec.get("expected_outcome") else None,
                confidence_score=max(1, min(10, int(dec.get("confidence_score") or 7))),
                review_date=rev_d,
                actual_outcome_encrypted=vault.encrypt(str(dec["actual_outcome"])) if dec.get("actual_outcome") else None,
                outcome_score=int(dec["outcome_score"]) if dec.get("outcome_score") is not None else None,
                status=str(dec.get("status") or "open")[:16],
            )
        )
        decisions_restored += 1

    if restore_preferences and isinstance(profile_in, dict):
        if isinstance(profile_in.get("studio_config"), dict):
            user.studio_config = profile_in["studio_config"]
        if isinstance(profile_in.get("pillars_config"), list) and profile_in["pillars_config"]:
            user.pillars_config = profile_in["pillars_config"]

    await record_audit(
        db,
        user_id=user.id,
        action="import_snapshot",
        resource="pii",
        detail=(
            f"Restored encrypted snapshot: {chapters_restored} chapters; "
            f"{captures_restored} captures; {decisions_restored} decisions; "
            f"{skipped_duplicates} duplicates skipped."
        ),
    )
    await db.commit()
    invalidate_user_cache(user.id)
    return {
        "status": "restored",
        "chapters_restored": chapters_restored,
        "captures_restored": captures_restored,
        "decisions_restored": decisions_restored,
        "skipped_duplicates": skipped_duplicates,
    }


async def erase_user_account(db: AsyncSession, user: User) -> None:
    """Cryptographically shred tenant DEK and permanently purge all user PII and media (GDPR Article 17)."""
    uid = user.id
    user.dek_wrapped = None
    await db.flush()
    await delete_user_media(uid)
    await delete_user_mysword_modules(uid, db=db)
    await db.execute(delete(AuditLog).where(AuditLog.user_id == uid))
    await db.delete(user)
    await db.commit()
    invalidate_user_cache(uid)
