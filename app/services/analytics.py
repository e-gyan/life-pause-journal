"""Swift analytics engine computing personal life balance, correlations, and business value."""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Capture, DailyChapter, Decision, Entity, EntityMention, LifeSignal, User
from app.security import get_user_vault
from app.services.automation import compute_burnout_early_warning, compute_due_decision_reminders, list_weekly_reviews
from app.services.companion import compute_graceful_streak
from app.services.defaults import load_default_pillars


def _avg(values: list[float]) -> float | None:
    if not values:
        return None
    return round(sum(values) / len(values), 2)


def _resolve_bounds(
    days: int,
    start_date: date | None = None,
    end_date: date | None = None,
) -> tuple[date, date, int]:
    resolved_end = end_date or date.today()
    if start_date is not None:
        resolved_start = start_date
    else:
        resolved_start = resolved_end - timedelta(days=max(1, days) - 1)
    if resolved_start > resolved_end:
        resolved_start, resolved_end = resolved_end, resolved_start
    span_days = (resolved_end - resolved_start).days + 1
    return resolved_start, resolved_end, span_days


async def compute_personal_analytics(
    db: AsyncSession,
    user: User,
    days: int = 30,
    start_date: date | None = None,
    end_date: date | None = None,
) -> dict[str, Any]:
    """Compute Life Themes balance, daily metric trends, streaks, correlations, and entity matrix."""
    vault = get_user_vault(user)
    since, until, span_days = _resolve_bounds(days, start_date, end_date)

    chapters = (
        await db.execute(
            select(DailyChapter)
            .where(
                DailyChapter.user_id == user.id,
                DailyChapter.entry_date >= since,
                DailyChapter.entry_date <= until,
            )
            .order_by(DailyChapter.entry_date.asc())
        )
    ).scalars().all()

    signals = (
        await db.execute(
            select(LifeSignal)
            .where(
                LifeSignal.user_id == user.id,
                LifeSignal.entry_date >= since,
                LifeSignal.entry_date <= until,
            )
            .order_by(LifeSignal.entry_date.desc())
        )
    ).scalars().all()

    entity_rows = (
        await db.execute(
            select(
                Entity.id,
                Entity.name_encrypted,
                Entity.entity_type,
                Entity.domain,
                func.count(EntityMention.id).label("mention_count"),
                func.avg(EntityMention.energy_impact).label("avg_energy"),
                func.avg(EntityMention.sentiment).label("avg_sentiment"),
            )
            .join(EntityMention, EntityMention.entity_id == Entity.id)
            .where(
                EntityMention.user_id == user.id,
                EntityMention.entry_date >= since,
                EntityMention.entry_date <= until,
            )
            .group_by(Entity.id, Entity.name_encrypted, Entity.entity_type, Entity.domain)
            .order_by(func.count(EntityMention.id).desc())
            .limit(20)
        )
    ).all()

    pillars_meta = user.pillars_config or load_default_pillars()
    pillar_counts: Counter[str] = Counter(s.pillar for s in signals)
    pillar_sentiment: dict[str, list[float]] = {}
    for s in signals:
        pillar_sentiment.setdefault(s.pillar, []).append(s.sentiment)

    max_count = max(pillar_counts.values(), default=1)
    pillar_radar = []
    drift_alerts = []
    for p in pillars_meta:
        pid = p["id"]
        cnt = pillar_counts.get(pid, 0)
        score = round((cnt / max_count) * 100) if max_count else 0
        avg_sent = _avg(pillar_sentiment.get(pid, []))
        pillar_radar.append(
            {
                "id": pid,
                "name": p["name"],
                "short": p.get("short", p["name"]),
                "color": p.get("color", "#D95D39"),
                "count": cnt,
                "score": score,
                "avg_sentiment": avg_sent if avg_sent is not None else 0.0,
            }
        )
        if len(signals) >= 5 and cnt == 0:
            drift_alerts.append(f"{p['name']} has zero logged reflections between {since.isoformat()} and {until.isoformat()}.")

    # Trends series
    trends = []
    outcomes_total = 0
    outcomes_done = 0
    for c in chapters:
        day_total = len(c.top_outcomes or [])
        day_done = sum(1 for item in (c.top_outcomes or []) if item.get("done"))
        outcomes_total += day_total
        outcomes_done += day_done
        trends.append(
            {
                "date": c.entry_date.isoformat(),
                "sleep_hours": c.sleep_hours,
                "energy_am": c.energy_am,
                "clarity_am": c.clarity_am,
                "mood_pm": c.mood_pm,
                "focus_pm": c.focus_pm,
                "stress_pm": c.stress_pm,
                "fulfillment_pm": c.fulfillment_pm,
                "deep_work_hours": c.deep_work_hours,
                "outcomes_rate": round((day_done / day_total) * 100) if day_total else None,
            }
        )

    # Streak calculation (strict + Sabbath-aware graceful streak) anchored to window end date
    all_dates_res = await db.execute(
        select(DailyChapter.entry_date)
        .where(DailyChapter.user_id == user.id)
        .order_by(DailyChapter.entry_date.desc())
    )
    logged_dates = set(all_dates_res.scalars().all())
    rhythm_cfg = (user.studio_config or {}).get("rhythm") if isinstance(user.studio_config, dict) else {}
    sabbath_mode = str((rhythm_cfg or {}).get("sabbath_mode") or "flexible")
    streak_meta = compute_graceful_streak(logged_dates, anchor=until, sabbath_mode=sabbath_mode)
    streak = streak_meta["graceful_streak"] if sabbath_mode != "strict" else streak_meta["strict_streak"]

    captures_count = int(
        (
            await db.execute(
                select(func.count(Capture.id)).where(
                    Capture.user_id == user.id,
                    Capture.entry_date >= since,
                    Capture.entry_date <= until,
                )
            )
        ).scalar()
        or 0
    )

    # Peak-day correlations
    correlations: list[dict[str, Any]] = []
    high_sleep_focus = [c.focus_pm for c in chapters if c.sleep_hours is not None and c.sleep_hours >= 7.0 and c.focus_pm is not None]
    low_sleep_focus = [c.focus_pm for c in chapters if c.sleep_hours is not None and c.sleep_hours < 7.0 and c.focus_pm is not None]
    if high_sleep_focus and low_sleep_focus:
        diff = round((sum(high_sleep_focus) / len(high_sleep_focus)) - (sum(low_sleep_focus) / len(low_sleep_focus)), 2)
        correlations.append(
            {
                "title": "Sleep to Focus Lift",
                "metric": f"{diff:+.2f} focus score",
                "detail": "Days with 7 or more hours of sleep compared against shorter nights.",
            }
        )

    deep_mood = [c.fulfillment_pm for c in chapters if c.deep_work_hours is not None and c.deep_work_hours >= 3.0 and c.fulfillment_pm is not None]
    shallow_mood = [c.fulfillment_pm for c in chapters if c.deep_work_hours is not None and c.deep_work_hours < 3.0 and c.fulfillment_pm is not None]
    if deep_mood and shallow_mood:
        diff = round((sum(deep_mood) / len(deep_mood)) - (sum(shallow_mood) / len(shallow_mood)), 2)
        correlations.append(
            {
                "title": "Deep Work to Fulfillment",
                "metric": f"{diff:+.2f} fulfillment score",
                "detail": "Days with at least 3 hours of deep work compared against lighter days.",
            }
        )

    if not correlations:
        if chapters:
            avg_e = _avg([c.energy_am for c in chapters if c.energy_am is not None])
            avg_s = _avg([c.sleep_hours for c in chapters if c.sleep_hours is not None])
            correlations.append(
                {
                    "title": f"Period Snapshot ({since.isoformat()} to {until.isoformat()})",
                    "metric": f"{len(chapters)} {'day' if len(chapters) == 1 else 'days'} ; {captures_count} {'entry' if captures_count == 1 else 'entries'}",
                    "detail": (
                        f"Avg sleep: {avg_s}h ; Avg energy: {avg_e}/5."
                        if avg_s is not None or avg_e is not None
                        else "Log sleep, deep work, and evening scores across 3 or more days in this period to reveal correlations."
                    ),
                }
            )
        else:
            correlations.append(
                {
                    "title": "No Check-Ins in Selected Period",
                    "metric": f"{since.isoformat()} to {until.isoformat()}",
                    "detail": "Select a wider date range or log today's pulse and entries to populate personal drivers.",
                }
            )

    # Summary KPIs strictly scoped to [since, until]
    kpis = {
        "days_logged": len(chapters),
        "captures_count": captures_count,
        "current_streak": streak,
        "graceful_streak": streak_meta["graceful_streak"],
        "strict_streak": streak_meta["strict_streak"],
        "sabbath_mode": streak_meta["sabbath_mode"],
        "sabbath_label": streak_meta["label"],
        "pause_days_remaining_this_week": streak_meta["pause_days_remaining_this_week"],
        "total_signals": len(signals),
        "avg_energy": _avg([c.energy_am for c in chapters if c.energy_am is not None]),
        "avg_mood": _avg([c.mood_pm for c in chapters if c.mood_pm is not None]),
        "avg_focus": _avg([c.focus_pm for c in chapters if c.focus_pm is not None]),
        "avg_sleep": _avg([c.sleep_hours for c in chapters if c.sleep_hours is not None]),
        "total_deep_work": round(sum(c.deep_work_hours or 0 for c in chapters), 1),
        "outcomes_completion_pct": round((outcomes_done / outcomes_total) * 100) if outcomes_total else 0,
    }

    entity_matrix = [
        {
            "id": row.id,
            "name": vault.decrypt(row.name_encrypted),
            "entity_type": row.entity_type,
            "domain": row.domain,
            "mention_count": int(row.mention_count or 0),
            "avg_energy_impact": round(float(row.avg_energy or 0.0), 2),
            "avg_sentiment": round(float(row.avg_sentiment or 0.0), 2),
        }
        for row in entity_rows
    ]

    # Compute burnout readiness strictly scoped to the selected date period (up to trailing 14d within window)
    burnout_warning = compute_burnout_early_warning(chapters[-14:])
    top_pillar_item = max(pillar_radar, key=lambda x: x["count"], default=None)
    top_theme_name = top_pillar_item["name"] if (top_pillar_item and top_pillar_item["count"] > 0) else None
    avg_period_sent = _avg([s.sentiment for s in signals])
    if captures_count == 0 and len(chapters) == 0:
        period_headline = f"No entries or pulse check-ins recorded between {since.isoformat()} and {until.isoformat()}."
    else:
        theme_part = f" Top Life Theme: {top_theme_name}." if top_theme_name else ""
        period_headline = (
            f"{captures_count} {'entry' if captures_count == 1 else 'entries'} and {len(signals)} "
            f"{'signal' if len(signals) == 1 else 'signals'} across {len(chapters)} logged "
            f"{'day' if len(chapters) == 1 else 'days'}.{theme_part}"
        )

    return {
        "window_days": span_days,
        "start_date": since.isoformat(),
        "end_date": until.isoformat(),
        "period_summary": {
            "start_date": since.isoformat(),
            "end_date": until.isoformat(),
            "window_days": span_days,
            "days_logged": len(chapters),
            "captures_count": captures_count,
            "signals_count": len(signals),
            "top_theme": top_theme_name,
            "avg_sentiment": avg_period_sent,
            "headline": period_headline,
        },
        "kpis": kpis,
        "pillar_radar": pillar_radar,
        "drift_alerts": drift_alerts,
        "trends": trends,
        "correlations": correlations,
        "entity_matrix": entity_matrix,
        "burnout_warning": burnout_warning,
    }


async def compute_business_cockpit(
    db: AsyncSession,
    user: User,
    days: int = 30,
    start_date: date | None = None,
    end_date: date | None = None,
) -> dict[str, Any]:
    """Build executive business cockpit strictly isolating business and both domain signals."""
    vault = get_user_vault(user)
    since, until, span_days = _resolve_bounds(days, start_date, end_date)

    biz_signals = (
        await db.execute(
            select(LifeSignal)
            .where(
                LifeSignal.user_id == user.id,
                LifeSignal.entry_date >= since,
                LifeSignal.entry_date <= until,
                LifeSignal.domain.in_(["business", "both"]),
            )
            .order_by(LifeSignal.business_value_score.desc(), LifeSignal.entry_date.desc())
        )
    ).scalars().all()

    biz_captures = (
        await db.execute(
            select(Capture)
            .where(
                Capture.user_id == user.id,
                Capture.entry_date >= since,
                Capture.entry_date <= until,
                Capture.domain.in_(["business", "both"]),
            )
            .order_by(Capture.entry_date.desc(), Capture.captured_at.desc())
            .limit(30)
        )
    ).scalars().all()

    chapters = (
        await db.execute(
            select(DailyChapter)
            .where(
                DailyChapter.user_id == user.id,
                DailyChapter.entry_date >= since,
                DailyChapter.entry_date <= until,
            )
            .order_by(DailyChapter.entry_date.desc())
        )
    ).scalars().all()

    decisions = (
        await db.execute(
            select(Decision)
            .where(
                Decision.user_id == user.id,
                Decision.domain.in_(["business", "both"]),
                Decision.entry_date >= since,
                Decision.entry_date <= until,
            )
            .order_by(Decision.review_date.asc())
        )
    ).scalars().all()

    people_rows = (
        await db.execute(
            select(
                Entity.name_encrypted,
                func.count(EntityMention.id).label("mentions"),
                func.avg(EntityMention.energy_impact).label("avg_energy"),
            )
            .join(EntityMention, EntityMention.entity_id == Entity.id)
            .where(
                EntityMention.user_id == user.id,
                Entity.entity_type == "person",
                Entity.domain.in_(["business", "both"]),
                EntityMention.entry_date >= since,
                EntityMention.entry_date <= until,
            )
            .group_by(Entity.id, Entity.name_encrypted)
            .order_by(func.count(EntityMention.id).desc())
            .limit(6)
        )
    ).all()

    def _serialize_signal(s: LifeSignal) -> dict[str, Any]:
        return {
            "id": s.id,
            "capture_id": s.capture_id,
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

    signals_by_capture: dict[str, list[dict[str, Any]]] = {}
    tag_counter: Counter[str] = Counter()
    skip_tags = {"work_business", "finances", "mind", "body", "relationships", "growth", "story", "lesson", "win", "blocker", "idea", "market_signal"}
    for s in biz_signals:
        ser = _serialize_signal(s)
        signals_by_capture.setdefault(s.capture_id, []).append(ser)
        for t in s.tags or []:
            clean_t = str(t).strip().lower()
            if clean_t and clean_t not in skip_tags:
                tag_counter[clean_t] += 1

    ideas_and_market = [_serialize_signal(s) for s in biz_signals if s.signal_type in {"idea", "market_signal"}][:15]
    wins = [_serialize_signal(s) for s in biz_signals if s.signal_type in {"win", "milestone", "finance_event"}][:15]
    blockers = [_serialize_signal(s) for s in biz_signals if s.signal_type == "blocker"][:15]
    lessons = [_serialize_signal(s) for s in biz_signals if s.signal_type == "lesson"][:10]

    # Business outcomes and deep work across the active window
    biz_outcomes_total = 0
    biz_outcomes_done = 0
    open_biz_outcomes: list[str] = []
    total_deep_work = round(sum(c.deep_work_hours or 0.0 for c in chapters), 1)
    for c in chapters:
        for item in c.top_outcomes or []:
            if item.get("domain") in {"business", "both"}:
                biz_outcomes_total += 1
                if item.get("done"):
                    biz_outcomes_done += 1
                elif len(open_biz_outcomes) < 3 and item.get("title"):
                    open_biz_outcomes.append(str(item["title"]))

    biz_outcomes_pct = round((biz_outcomes_done / biz_outcomes_total) * 100) if biz_outcomes_total else None

    today = date.today()
    decision_items = []
    reviewed_scores = []
    due_count = 0
    for d in decisions:
        is_due = d.status == "open" and d.review_date <= today
        if is_due:
            due_count += 1
        if d.outcome_score is not None:
            reviewed_scores.append(d.outcome_score)
        decision_items.append(
            {
                "id": d.id,
                "entry_date": d.entry_date.isoformat(),
                "domain": d.domain,
                "title": vault.decrypt(d.title_encrypted),
                "rationale": vault.decrypt(d.rationale_encrypted),
                "expected_outcome": vault.decrypt(d.expected_outcome_encrypted),
                "confidence_score": d.confidence_score,
                "review_date": d.review_date.isoformat(),
                "actual_outcome": vault.decrypt(d.actual_outcome_encrypted),
                "outcome_score": d.outcome_score,
                "status": "due" if is_due else d.status,
            }
        )

    calibration_pct = round((sum(reviewed_scores) / (len(reviewed_scores) * 5)) * 100) if reviewed_scores else None

    # Business Momentum Score (0 to 100)
    avg_biz_sent = _avg([s.sentiment for s in biz_signals]) or 0.0
    active_blockers_count = sum(1 for b in blockers if b["status"] != "resolved")
    if biz_signals or biz_outcomes_total:
        sent_component = int(((avg_biz_sent + 1.0) / 2.0) * 40)
        execution_component = int(((biz_outcomes_pct if biz_outcomes_pct is not None else 65) / 100.0) * 35)
        traction_component = min(25, (len(wins) * 8) + (len(ideas_and_market) * 5))
        friction_penalty = min(20, active_blockers_count * 6)
        momentum_score = max(10, min(100, sent_component + execution_component + traction_component - friction_penalty))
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

    focus_themes = [{"tag": tag, "count": cnt} for tag, cnt in tag_counter.most_common(6)]
    key_people = [
        {
            "name": vault.decrypt(row.name_encrypted),
            "mentions": int(row.mentions or 0),
            "avg_energy": round(float(row.avg_energy or 0.0), 2),
        }
        for row in people_rows
    ]

    # Structured editorial briefing narrative telling what has been happening
    if not biz_signals and not biz_captures:
        briefing_headline = "No business activity documented in this date range yet."
        briefing_story = (
            "Log a Business or Both entry in Today to see live traction, client signals, "
            "wins, blockers, and executive highlights unfold automatically here."
        )
    else:
        briefing_headline = (
            f"{momentum_label}: {len(wins)} wins, {len(ideas_and_market)} opportunities, "
            f"and {active_blockers_count} active blockers across {len(biz_captures)} business entries."
        )
        story_parts = []
        if focus_themes:
            top_tags_str = ", ".join(f"#{t['tag']}" for t in focus_themes[:3])
            story_parts.append(f"Your documented business attention centered on {top_tags_str}.")
        if wins:
            story_parts.append(f"Key traction included \"{wins[0]['title']}\".")
        elif ideas_and_market:
            story_parts.append(f"Top emerging opportunity: \"{ideas_and_market[0]['title']}\".")
        if active_blockers_count > 0:
            open_b = next((b for b in blockers if b["status"] != "resolved"), blockers[0])
            story_parts.append(f"Primary friction to resolve: \"{open_b['title']}\".")
        elif total_deep_work > 0:
            story_parts.append(f"Protected {total_deep_work} hours of deep work during this period.")
        briefing_story = " ".join(story_parts)

    next_focus: list[str] = []
    for b in blockers:
        if b["status"] != "resolved" and len(next_focus) < 2:
            next_focus.append(f"Clear blocker: {b['title']}")
    for d in decision_items:
        if d["status"] == "due" and len(next_focus) < 3:
            next_focus.append(f"Score due decision: {d['title']}")
    for item_title in open_biz_outcomes:
        if len(next_focus) < 3:
            next_focus.append(f"Complete outcome: {item_title}")
    if not next_focus and ideas_and_market:
        next_focus.append(f"Advance top opportunity: {ideas_and_market[0]['title']}")

    # Chronological Business Chronicle ("What Has Been Happening")
    timeline = []
    for cap in biz_captures:
        cap_sigs = signals_by_capture.get(cap.id, [])
        top_val = max((s["business_value_score"] for s in cap_sigs), default=0)
        primary_type = cap_sigs[0]["signal_type"] if cap_sigs else "note"
        primary_pillar = cap_sigs[0]["pillar"] if cap_sigs else "work_business"
        timeline.append(
            {
                "id": cap.id,
                "entry_date": cap.entry_date.isoformat(),
                "captured_at": cap.captured_at.isoformat(),
                "domain": cap.domain,
                "modality": cap.modality,
                "raw_text": vault.decrypt(cap.raw_text_encrypted) or vault.decrypt(cap.transcript_encrypted) or "",
                "sentiment": cap.sentiment_score,
                "business_value_score": top_val,
                "signal_type": primary_type,
                "pillar": primary_pillar,
                "signals": [
                    {
                        "signal_type": s["signal_type"],
                        "business_value_score": s["business_value_score"],
                        "status": s["status"],
                    }
                    for s in cap_sigs[:3]
                ],
            }
        )

    # Auto-generated minimalist executive digest (business signals only; zero private leak)
    digest_lines = [f"Executive Digest ({since.isoformat()} to {until.isoformat()})"]
    digest_lines.append(briefing_headline)
    if briefing_story:
        digest_lines.append(briefing_story)
    if wins:
        digest_lines.append("Top Wins: " + "; ".join(w["title"] for w in wins[:3]) + ".")
    if ideas_and_market:
        digest_lines.append("Priority Opportunities: " + "; ".join(i["title"] for i in ideas_and_market[:3]) + ".")
    if blockers:
        digest_lines.append("Key Risks to Clear: " + "; ".join(b["title"] for b in blockers[:3]) + ".")

    burnout_warning = compute_burnout_early_warning(list(reversed(chapters))[-14:])
    decision_reminders = await compute_due_decision_reminders(db, user, as_of=until)
    recent_reviews = await list_weekly_reviews(db, user, limit=4)

    return {
        "window_days": span_days,
        "start_date": since.isoformat(),
        "end_date": until.isoformat(),
        "summary": {
            "total_business_signals": len(biz_signals),
            "high_value_signals": sum(1 for s in biz_signals if s.business_value_score >= 4),
            "open_decisions": sum(1 for d in decisions if d.status == "open"),
            "due_reviews": max(due_count, decision_reminders["action_needed_count"]),
            "calibration_pct": calibration_pct,
            "business_outcomes_done": biz_outcomes_done,
            "business_outcomes_total": biz_outcomes_total,
            "business_outcomes_pct": biz_outcomes_pct,
            "deep_work_hours": total_deep_work,
        },
        "momentum": {
            "score": momentum_score,
            "label": momentum_label,
            "avg_sentiment": avg_biz_sent,
        },
        "briefing": {
            "headline": briefing_headline,
            "story": briefing_story,
            "focus_themes": focus_themes,
            "key_people": key_people,
            "next_focus": next_focus,
        },
        "timeline": timeline,
        "ideas_and_market": ideas_and_market,
        "wins": wins,
        "blockers": blockers,
        "lessons": lessons,
        "decisions": decision_items,
        "decision_reminders": decision_reminders,
        "burnout_warning": burnout_warning,
        "latest_weekly_review": recent_reviews[0] if recent_reviews else None,
        "weekly_reviews_history": recent_reviews,
        "executive_digest": "\n".join(digest_lines),
    }


async def search_my_year(
    db: AsyncSession,
    user: User,
    query: str,
    domain_filter: str | None = None,
) -> dict[str, Any]:
    """Search decrypted captures, signals, and decisions strictly scoped to the current user."""
    vault = get_user_vault(user)
    q = query.strip().lower()
    if not q:
        return {"query": query, "matches": []}

    cap_stmt = select(Capture).where(Capture.user_id == user.id).order_by(Capture.captured_at.desc()).limit(300)
    if domain_filter in {"personal", "business", "both"}:
        cap_stmt = cap_stmt.where(Capture.domain == domain_filter)
    captures = (await db.execute(cap_stmt)).scalars().all()

    matches: list[dict[str, Any]] = []
    for cap in captures:
        raw = vault.decrypt(cap.raw_text_encrypted) or ""
        trans = vault.decrypt(cap.transcript_encrypted) or ""
        combined = f"{raw} {trans}".strip()
        if q in combined.lower():
            matches.append(
                {
                    "type": "capture",
                    "id": cap.id,
                    "entry_date": cap.entry_date.isoformat(),
                    "domain": cap.domain,
                    "modality": cap.modality,
                    "snippet": combined[:240],
                    "sentiment": cap.sentiment_score,
                }
            )
            if len(matches) >= 25:
                break

    dec_stmt = select(Decision).where(Decision.user_id == user.id).order_by(Decision.entry_date.desc()).limit(100)
    decisions = (await db.execute(dec_stmt)).scalars().all()
    for d in decisions:
        title = vault.decrypt(d.title_encrypted) or ""
        rat = vault.decrypt(d.rationale_encrypted) or ""
        if q in title.lower() or q in rat.lower():
            matches.append(
                {
                    "type": "decision",
                    "id": d.id,
                    "entry_date": d.entry_date.isoformat(),
                    "domain": d.domain,
                    "modality": "decision",
                    "snippet": f"{title} ({d.status}; confidence {d.confidence_score}/10)",
                    "sentiment": None,
                }
            )

    return {"query": query, "count": len(matches), "matches": matches[:30]}
