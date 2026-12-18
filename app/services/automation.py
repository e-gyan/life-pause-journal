"""Phase 3 Executive Automation: Burnout Early Warning, Due Decision Reminders, and Weekly Executive Reviews."""

from __future__ import annotations

import asyncio
import json
from datetime import date, timedelta
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import Capture, DailyChapter, Decision, LifeSignal, User, WeeklyReview, utc_now
from app.security import get_user_vault
from app.services.compliance import record_audit
from app.services.defaults import is_external_ai_allowed, resolve_privacy_config
from app.services.extractor import _clean_card_sentence, _is_google_genai_installed
from app.services.pii_proxy import PIIRedactionSession


class _GeminiWeeklyReviewSchema(BaseModel):
    executive_headline: str = Field(
        description="One crisp executive headline summarizing the 7-day momentum and focus; omit '&' and em-dash."
    )
    week_in_review: str = Field(
        description="Concise 2 to 3 sentence executive synthesis grounded strictly in the weekly business wins, blockers, and readiness metrics; omit '&' and em-dash."
    )
    next_week_priorities: list[str] = Field(
        default_factory=list,
        description="Up to 3 concrete, high-leverage priorities for next week.",
    )
    coaching_note: str = Field(
        description="One brief practical note balancing commercial execution with sustainable energy."
    )


def compute_burnout_early_warning(chapters: list[DailyChapter]) -> dict[str, Any]:
    """Detect compounding fatigue and burnout precursors from recent DailyChapter pulse metrics."""
    ordered = sorted(chapters, key=lambda c: c.entry_date)
    recent = ordered[-7:]
    prior = ordered[-14:-7]

    if len(recent) < 2:
        return {
            "risk_score": 0,
            "level": "low",
            "label": "Monitoring Readiness",
            "headline": "Log 2 or more daily check-ins to activate Burnout Early Warning.",
            "signals": [],
            "recommended_actions": [
                "Track sleep hours, morning energy, and evening stress on Today to establish your baseline.",
            ],
            "metrics": {
                "days_analyzed": len(recent),
                "avg_sleep_7d": None,
                "avg_stress_7d": None,
                "avg_energy_7d": None,
                "low_sleep_streak": 0,
                "high_stress_streak": 0,
            },
        }

    sleep_vals = [float(c.sleep_hours) for c in recent if c.sleep_hours is not None]
    stress_vals = [float(c.stress_pm) for c in recent if c.stress_pm is not None]
    energy_vals = [float(c.energy_am) for c in recent if c.energy_am is not None]
    prior_energy = [float(c.energy_am) for c in prior if c.energy_am is not None]

    avg_sleep = round(sum(sleep_vals) / len(sleep_vals), 2) if sleep_vals else None
    avg_stress = round(sum(stress_vals) / len(stress_vals), 2) if stress_vals else None
    avg_energy = round(sum(energy_vals) / len(energy_vals), 2) if energy_vals else None
    avg_prior_energy = round(sum(prior_energy) / len(prior_energy), 2) if prior_energy else None

    # Trailing streaks from most recent logged day backward
    low_sleep_streak = 0
    for c in reversed(recent):
        if c.sleep_hours is not None and c.sleep_hours < 6.5:
            low_sleep_streak += 1
        elif c.sleep_hours is not None:
            break

    high_stress_streak = 0
    for c in reversed(recent):
        if c.stress_pm is not None and c.stress_pm >= 4:
            high_stress_streak += 1
        elif c.stress_pm is not None:
            break

    low_energy_days = sum(1 for c in recent if c.energy_am is not None and c.energy_am <= 2)
    overwork_days = sum(
        1
        for c in recent
        if (c.deep_work_hours is not None and c.deep_work_hours >= 5.0)
        and ((c.sleep_hours is not None and c.sleep_hours < 6.5) or (c.stress_pm is not None and c.stress_pm >= 4))
    )

    risk_score = 0
    signals: list[str] = []
    actions: list[str] = []

    if low_sleep_streak >= 3:
        risk_score += 34
        signals.append(f"{low_sleep_streak} consecutive nights under 6.5 hours of sleep.")
        actions.append("Protect a 7.5 hour sleep window tonight and shift non-urgent meetings.")
    elif avg_sleep is not None and avg_sleep < 6.5:
        risk_score += 22
        signals.append(f"7-day sleep average dipped to {avg_sleep} hours.")
        actions.append("Add a 45-minute evening wind-down buffer to lift sleep above 7 hours.")

    if high_stress_streak >= 3:
        risk_score += 34
        signals.append(f"High evening stress (4 to 5) persisted for {high_stress_streak} straight days.")
        actions.append("Trim tomorrow's Top 3 Outcomes to one essential deliverable and delegate friction.")
    elif avg_stress is not None and avg_stress >= 3.8:
        risk_score += 24
        signals.append(f"Average 7-day stress climbed to {avg_stress}/5.")
        actions.append("Schedule one 30-minute recovery block mid-afternoon before closing work.")

    if low_energy_days >= 2:
        risk_score += 20
        signals.append(f"Morning energy started low (1 to 2/5) on {low_energy_days} recent days.")
        actions.append("Reserve mornings for lighter administrative tasks until energy rebounds.")
    elif avg_energy is not None and avg_prior_energy is not None and (avg_prior_energy - avg_energy) >= 1.0:
        risk_score += 16
        signals.append(f"Morning energy dropped from {avg_prior_energy} to {avg_energy} compared with last week.")

    if overwork_days >= 2:
        risk_score += 18
        signals.append(f"{overwork_days} high deep-work days (5+ hrs) paired with low sleep or high stress.")
        actions.append("Cap deep work to 3 focused hours tomorrow to avoid diminishing returns.")

    risk_score = max(0, min(100, risk_score))

    if risk_score >= 60:
        level = "high"
        label = "Burnout Alert"
        headline = "High fatigue load detected across sleep, stress, and energy; prioritize recovery before pushing output."
    elif risk_score >= 30:
        level = "elevated"
        label = "Elevated Load"
        headline = "Early fatigue signals are accumulating; lighten discretionary load over the next 48 hours."
    else:
        level = "low"
        label = "Sustainable Pace"
        headline = "Recovery and workload metrics look balanced across your recent check-ins."
        if not actions:
            actions.append("Maintain your current sleep and deep-work cadence to compound focus.")

    return {
        "risk_score": risk_score,
        "level": level,
        "label": label,
        "headline": headline,
        "signals": signals[:4],
        "recommended_actions": actions[:3],
        "metrics": {
            "days_analyzed": len(recent),
            "avg_sleep_7d": avg_sleep,
            "avg_stress_7d": avg_stress,
            "avg_energy_7d": avg_energy,
            "low_sleep_streak": low_sleep_streak,
            "high_stress_streak": high_stress_streak,
        },
    }


async def compute_due_decision_reminders(
    db: AsyncSession,
    user: User,
    *,
    as_of: date | None = None,
) -> dict[str, Any]:
    """Return overdue, due-today, and upcoming (7-day) open decisions across the user's entire ledger."""
    today = as_of or date.today()
    horizon = today + timedelta(days=7)
    vault = get_user_vault(user)

    rows = (
        await db.execute(
            select(Decision)
            .where(
                Decision.user_id == user.id,
                Decision.status == "open",
                Decision.review_date <= horizon,
            )
            .order_by(Decision.review_date.asc())
        )
    ).scalars().all()

    overdue: list[dict[str, Any]] = []
    due_today: list[dict[str, Any]] = []
    upcoming: list[dict[str, Any]] = []

    for d in rows:
        delta = (today - d.review_date).days
        item = {
            "id": d.id,
            "entry_date": d.entry_date.isoformat(),
            "review_date": d.review_date.isoformat(),
            "domain": d.domain,
            "title": vault.decrypt(d.title_encrypted) or "",
            "expected_outcome": vault.decrypt(d.expected_outcome_encrypted),
            "confidence_score": d.confidence_score,
            "days_overdue": max(0, delta),
            "days_until_due": max(0, -delta),
            "urgency": "overdue" if delta > 0 else ("due_today" if delta == 0 else "upcoming"),
        }
        if delta > 0:
            overdue.append(item)
        elif delta == 0:
            due_today.append(item)
        else:
            upcoming.append(item)

    return {
        "as_of": today.isoformat(),
        "overdue_count": len(overdue),
        "due_today_count": len(due_today),
        "upcoming_7d_count": len(upcoming),
        "action_needed_count": len(overdue) + len(due_today),
        "overdue": overdue,
        "due_today": due_today,
        "upcoming_7d": upcoming,
    }


async def _synthesize_weekly_review_ai(
    *,
    week_start: date,
    week_end: date,
    business_role: str,
    momentum_score: int,
    momentum_label: str,
    wins: list[str],
    opportunities: list[str],
    blockers: list[str],
    burnout: dict[str, Any],
    due_count: int,
    allow_external_ai: bool,
) -> tuple[dict[str, Any], str, int]:
    """Generate executive narrative using Gemini (PII-redacted) or deterministic local synthesis."""
    fallback_priorities: list[str] = []
    if blockers:
        fallback_priorities.append(f"Clear primary blocker: {blockers[0]}")
    if due_count > 0:
        fallback_priorities.append(f"Score {due_count} due decision review(s) to calibrate judgment.")
    if opportunities:
        fallback_priorities.append(f"Advance top opportunity: {opportunities[0]}")
    if not fallback_priorities:
        fallback_priorities.append("Log one measurable business win and one strategic decision this week.")

    local_headline = (
        f"Weekly Executive Review ({week_start.isoformat()} to {week_end.isoformat()}): "
        f"{momentum_label} ({momentum_score}/100)."
    )
    local_parts = [
        f"Captured {len(wins)} business wins, {len(opportunities)} opportunities, and {len(blockers)} active blockers.",
    ]
    if wins:
        local_parts.append(f"Standout traction: {wins[0]}.")
    if blockers:
        local_parts.append(f"Primary friction to resolve: {blockers[0]}.")
    local_parts.append(f"Burnout status: {burnout['label']} ({burnout['risk_score']}/100).")
    local_payload = {
        "executive_headline": _clean_card_sentence(local_headline),
        "week_in_review": _clean_card_sentence(" ".join(local_parts)),
        "next_week_priorities": [_clean_card_sentence(p) for p in fallback_priorities[:3]],
        "coaching_note": _clean_card_sentence(
            burnout["recommended_actions"][0]
            if burnout.get("recommended_actions")
            else "Protect deep work blocks while keeping recovery habits consistent."
        ),
    }

    settings = get_settings()
    provider = settings.ai_provider.strip().lower()
    if not allow_external_ai or provider == "local" or not settings.is_gemini_enabled() or not _is_google_genai_installed():
        return local_payload, "local", 0

    pii = PIIRedactionSession()
    context_lines = [
        f"Window: {week_start.isoformat()} to {week_end.isoformat()}",
        f"Role: {business_role}",
        f"Momentum: {momentum_score}/100 ({momentum_label})",
        f"Due decision reviews: {due_count}",
        f"Burnout warning: {burnout['label']} ({burnout['risk_score']}/100) - {burnout['headline']}",
        f"Wins: {'; '.join(wins[:5]) or 'None logged'}",
        f"Opportunities: {'; '.join(opportunities[:5]) or 'None logged'}",
        f"Blockers: {'; '.join(blockers[:5]) or 'None logged'}",
    ]
    masked_context = pii.mask("\n".join(context_lines))

    prompt = (
        "Write a concise Weekly Executive Review strictly from the verified business signals and readiness summary below. "
        "Rules: simple, clear, brief, minimalist executive prose; NEVER use '&' or em-dash; use ';' or 'and' instead; "
        "do not invent facts; keep any [REDACTED_*] tokens intact.\n\n"
        f"{masked_context}"
    )

    try:
        from google import genai

        client = genai.Client(api_key=settings.resolved_gemini_api_key())
        interaction = await asyncio.to_thread(
            client.interactions.create,
            model=settings.gemini_model,
            input=prompt,
            store=False,
            timeout=20.0,
            generation_config={
                "thinking_level": settings.gemini_suggest_thinking_level or "low",
            },
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": _GeminiWeeklyReviewSchema.model_json_schema(),
            },
        )
        raw_out = getattr(interaction, "output_text", None) or ""
        if raw_out:
            parsed = _GeminiWeeklyReviewSchema.model_validate_json(raw_out)
            restored = pii.restore_obj(parsed.model_dump())
            return (
                {
                    "executive_headline": _clean_card_sentence(str(restored.get("executive_headline") or "")) or local_payload["executive_headline"],
                    "week_in_review": _clean_card_sentence(str(restored.get("week_in_review") or "")) or local_payload["week_in_review"],
                    "next_week_priorities": [
                        _clean_card_sentence(str(p))
                        for p in (restored.get("next_week_priorities") or [])[:3]
                        if str(p).strip()
                    ] or local_payload["next_week_priorities"],
                    "coaching_note": _clean_card_sentence(str(restored.get("coaching_note") or "")) or local_payload["coaching_note"],
                },
                f"gemini:{settings.gemini_model}",
                pii.redacted_count,
            )
    except Exception:
        pass

    return local_payload, "local", pii.redacted_count


async def generate_weekly_executive_review(
    db: AsyncSession,
    user: User,
    *,
    trigger_source: Literal["manual", "neon_cron"] = "manual",
    as_of: date | None = None,
) -> dict[str, Any]:
    """Generate and persist an encrypted 7-day Weekly Executive Review for a single user."""
    week_end = as_of or date.today()
    week_start = week_end - timedelta(days=6)
    vault = get_user_vault(user)

    # Fetch 14 days of chapters for accurate burnout trend comparison
    chapters_14d = (
        await db.execute(
            select(DailyChapter)
            .where(
                DailyChapter.user_id == user.id,
                DailyChapter.entry_date >= week_end - timedelta(days=13),
                DailyChapter.entry_date <= week_end,
            )
            .order_by(DailyChapter.entry_date.asc())
        )
    ).scalars().all()

    burnout = compute_burnout_early_warning(chapters_14d)
    reminders = await compute_due_decision_reminders(db, user, as_of=week_end)

    # Strictly isolate business and both signals (zero private leak)
    biz_signals = (
        await db.execute(
            select(LifeSignal)
            .where(
                LifeSignal.user_id == user.id,
                LifeSignal.entry_date >= week_start,
                LifeSignal.entry_date <= week_end,
                LifeSignal.domain.in_(["business", "both"]),
            )
            .order_by(LifeSignal.business_value_score.desc(), LifeSignal.entry_date.desc())
        )
    ).scalars().all()

    wins = [vault.decrypt(s.title_encrypted) or "" for s in biz_signals if s.signal_type in {"win", "milestone", "finance_event"}][:5]
    opportunities = [vault.decrypt(s.title_encrypted) or "" for s in biz_signals if s.signal_type in {"idea", "market_signal"}][:5]
    blockers = [vault.decrypt(s.title_encrypted) or "" for s in biz_signals if s.signal_type == "blocker" and s.status != "resolved"][:5]

    week_chapters = [c for c in chapters_14d if c.entry_date >= week_start]
    deep_work_hours = round(sum(c.deep_work_hours or 0.0 for c in week_chapters), 1)
    biz_out_total = 0
    biz_out_done = 0
    for c in week_chapters:
        for item in c.top_outcomes or []:
            if item.get("domain") in {"business", "both"}:
                biz_out_total += 1
                if item.get("done"):
                    biz_out_done += 1
    out_pct = round((biz_out_done / biz_out_total) * 100) if biz_out_total else None

    avg_sent = round(sum(s.sentiment for s in biz_signals) / len(biz_signals), 2) if biz_signals else 0.0
    if biz_signals or biz_out_total:
        sent_part = int(((avg_sent + 1.0) / 2.0) * 40)
        exec_part = int(((out_pct if out_pct is not None else 65) / 100.0) * 35)
        tract_part = min(25, len(wins) * 8 + len(opportunities) * 5)
        fric_pen = min(20, len(blockers) * 6)
        momentum_score = max(10, min(100, sent_part + exec_part + tract_part - fric_pen))
    else:
        momentum_score = 0

    if momentum_score >= 75:
        momentum_label = "Strong Momentum"
    elif momentum_score >= 50:
        momentum_label = "Steady Progress"
    elif momentum_score > 0:
        momentum_label = "Watch Friction"
    else:
        momentum_label = "Awaiting Signal"

    allow_ai = is_external_ai_allowed(
        user.privacy_config,
        domain="business",
        visibility="business_workspace",
    )
    narrative, source_label, pii_redacted = await _synthesize_weekly_review_ai(
        week_start=week_start,
        week_end=week_end,
        business_role=user.business_role or "Builder and Strategist",
        momentum_score=momentum_score,
        momentum_label=momentum_label,
        wins=[w for w in wins if w],
        opportunities=[o for o in opportunities if o],
        blockers=[b for b in blockers if b],
        burnout=burnout,
        due_count=reminders["action_needed_count"],
        allow_external_ai=allow_ai,
    )

    review_payload = {
        "week_start": week_start.isoformat(),
        "week_end": week_end.isoformat(),
        "trigger_source": trigger_source,
        "source": source_label,
        "pii_redacted_count": pii_redacted,
        "momentum_score": momentum_score,
        "momentum_label": momentum_label,
        "deep_work_hours": deep_work_hours,
        "business_outcomes_pct": out_pct,
        "wins": [w for w in wins if w],
        "opportunities": [o for o in opportunities if o],
        "blockers": [b for b in blockers if b],
        "burnout_level": burnout["level"],
        "burnout_score": burnout["risk_score"],
        "burnout_headline": burnout["headline"],
        "due_decisions_count": reminders["action_needed_count"],
        **narrative,
    }

    encrypted_blob = vault.encrypt(json.dumps(review_payload, ensure_ascii=False)) or ""

    existing_res = await db.execute(
        select(WeeklyReview).where(
            WeeklyReview.user_id == user.id,
            WeeklyReview.week_start == week_start,
        )
    )
    row = existing_res.scalar_one_or_none()
    if row is None:
        row = WeeklyReview(
            user_id=user.id,
            week_start=week_start,
            week_end=week_end,
            trigger_source=trigger_source,
            momentum_score=momentum_score,
            burnout_level=burnout["level"],
            due_decisions_count=reminders["action_needed_count"],
            review_json_encrypted=encrypted_blob,
        )
        db.add(row)
    else:
        row.week_end = week_end
        row.trigger_source = trigger_source
        row.momentum_score = momentum_score
        row.burnout_level = burnout["level"]
        row.due_decisions_count = reminders["action_needed_count"]
        row.review_json_encrypted = encrypted_blob
        row.updated_at = utc_now()

    await record_audit(
        db,
        user_id=user.id,
        action="weekly_review",
        resource="automation",
        detail=f"Weekly executive review generated via {trigger_source} ({source_label}).",
    )
    await db.commit()

    return {
        "id": row.id,
        "generated_at": (row.updated_at or utc_now()).isoformat(),
        **review_payload,
    }


async def list_weekly_reviews(db: AsyncSession, user: User, *, limit: int = 8) -> list[dict[str, Any]]:
    """Return decrypted weekly executive review archive for the authenticated user."""
    vault = get_user_vault(user)
    rows = (
        await db.execute(
            select(WeeklyReview)
            .where(WeeklyReview.user_id == user.id)
            .order_by(WeeklyReview.week_start.desc())
            .limit(limit)
        )
    ).scalars().all()

    items: list[dict[str, Any]] = []
    for r in rows:
        raw = vault.decrypt(r.review_json_encrypted) or "{}"
        try:
            data = json.loads(raw)
        except Exception:
            data = {}
        items.append(
            {
                "id": r.id,
                "week_start": r.week_start.isoformat(),
                "week_end": r.week_end.isoformat(),
                "trigger_source": r.trigger_source,
                "momentum_score": r.momentum_score,
                "burnout_level": r.burnout_level,
                "due_decisions_count": r.due_decisions_count,
                "generated_at": (r.updated_at or r.created_at).isoformat(),
                **data,
            }
        )
    return items


async def run_scheduled_weekly_reviews(
    db: AsyncSession,
    *,
    scoped_user_id: str | None = None,
) -> dict[str, Any]:
    """Batch runner invoked by the Neon Function weekly cron trigger."""
    stmt = select(User)
    if scoped_user_id:
        stmt = stmt.where(User.id == scoped_user_id)
    users = (await db.execute(stmt)).scalars().all()

    processed = 0
    skipped = 0
    week_end = date.today()
    week_start = week_end - timedelta(days=6)

    for u in users:
        privacy = resolve_privacy_config(u.privacy_config)
        if not privacy.get("weekly_auto_review", True):
            skipped += 1
            continue
        await generate_weekly_executive_review(db, u, trigger_source="neon_cron", as_of=week_end)
        processed += 1

    return {
        "status": "completed",
        "trigger": "neon_cron",
        "week_start": week_start.isoformat(),
        "week_end": week_end.isoformat(),
        "users_processed": processed,
        "users_skipped": skipped,
    }
