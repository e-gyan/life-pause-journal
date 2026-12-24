"""2027 Human-Intelligent Companion: Adaptive Rhythm, Graceful Streaks, Flashbacks, People Dossiers, and Chapters Book."""

from __future__ import annotations

import calendar
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Capture, DailyChapter, Decision, Entity, EntityMention, LifeSignal, User
from app.security import get_user_vault
from app.services.defaults import load_default_pillars

FOLLOWUP_CUE_RE = re.compile(
    r"\b(follow[\s-]?up|promise[ds]?|commit(?:ted)?|send|share|deliver|schedule|call|meet|check[\s-]?in|reply|review|next step|todo|action)\b",
    re.IGNORECASE,
)


def _normalize_outcome_title(title: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", "", str(title or "").lower())).strip()


def _resolve_rhythm_config(user: User) -> dict[str, Any]:
    studio = user.studio_config or {}
    raw = studio.get("rhythm") if isinstance(studio, dict) else {}
    if not isinstance(raw, dict):
        raw = {}
    mode = str(raw.get("sabbath_mode") or "flexible").strip().lower()
    if mode not in {"flexible", "sunday", "saturday", "strict"}:
        mode = "flexible"
    return {"sabbath_mode": mode}


def compute_graceful_streak(
    logged_dates: set[date],
    *,
    anchor: date,
    sabbath_mode: str = "flexible",
) -> dict[str, Any]:
    """Compute strict and Sabbath-aware graceful streaks without punishing 1 planned rest day per week."""
    mode = sabbath_mode if sabbath_mode in {"flexible", "sunday", "saturday", "strict"} else "flexible"

    strict_streak = 0
    cursor = anchor
    while cursor in logged_dates:
        strict_streak += 1
        cursor -= timedelta(days=1)

    # Graceful streak: counts logged days while permitting 1 pause day per ISO week (flexible) or fixed Sabbath weekday
    graceful_streak = 0
    pause_used_by_week: dict[tuple[int, int], int] = defaultdict(int)
    cursor = anchor

    # If today is not yet logged, begin checking gracefully without losing yesterday's active rhythm
    if cursor not in logged_dates:
        if mode == "strict":
            return {
                "graceful_streak": 0,
                "strict_streak": 0,
                "sabbath_mode": mode,
                "pause_days_used_this_week": 0,
                "pause_days_remaining_this_week": 0,
                "label": "Strict Daily",
            }
        # Allow today to be unlogged yet if yesterday was logged or today is Sabbath
        if (cursor - timedelta(days=1)) in logged_dates or (
            (mode == "sunday" and cursor.weekday() == 6) or (mode == "saturday" and cursor.weekday() == 5)
        ):
            cursor -= timedelta(days=1)
        else:
            return {
                "graceful_streak": 0,
                "strict_streak": 0,
                "sabbath_mode": mode,
                "pause_days_used_this_week": 0,
                "pause_days_remaining_this_week": 1 if mode == "flexible" else 0,
                "label": _sabbath_mode_label(mode),
            }

    for _ in range(400):
        if cursor in logged_dates:
            graceful_streak += 1
            cursor -= timedelta(days=1)
            continue

        if mode == "strict":
            break
        if mode == "sunday" and cursor.weekday() == 6:
            pause_used_by_week[cursor.isocalendar()[:2]] += 1
            cursor -= timedelta(days=1)
            continue
        if mode == "saturday" and cursor.weekday() == 5:
            pause_used_by_week[cursor.isocalendar()[:2]] += 1
            cursor -= timedelta(days=1)
            continue
        if mode == "flexible":
            wk = cursor.isocalendar()[:2]
            if pause_used_by_week[wk] < 1:
                pause_used_by_week[wk] += 1
                cursor -= timedelta(days=1)
                continue
        break

    cur_week_key = anchor.isocalendar()[:2]
    used_this_week = pause_used_by_week.get(cur_week_key, 0)
    remaining = max(0, 1 - used_this_week) if mode == "flexible" else 0

    return {
        "graceful_streak": max(graceful_streak, strict_streak),
        "strict_streak": strict_streak,
        "sabbath_mode": mode,
        "pause_days_used_this_week": used_this_week,
        "pause_days_remaining_this_week": remaining,
        "label": _sabbath_mode_label(mode),
    }


def _sabbath_mode_label(mode: str) -> str:
    if mode == "sunday":
        return "Sunday Sabbath"
    if mode == "saturday":
        return "Saturday Sabbath"
    if mode == "strict":
        return "Strict Daily"
    return "Sabbath Safe (1 pause day/wk)"


async def build_daily_companion_brief(
    db: AsyncSession,
    user: User,
    *,
    target_date: date,
    local_hour: int | None = None,
) -> dict[str, Any]:
    """Assemble time-of-day rhythm, adaptive personal prompts, stalled outcomes, flashback, and graceful streak."""
    vault = get_user_vault(user)
    hour = int(local_hour) if local_hour is not None else datetime.now().hour
    hour = max(0, min(23, hour))

    if hour < 12:
        phase = "morning"
        phase_title = "Morning Micro-Intent"
        phase_guidance = "Set 1 clear priority, log your morning energy, and carry forward only what matters."
    elif hour < 18:
        phase = "midday"
        phase_title = "Midday Flow"
        phase_guidance = "Capture thoughts swiftly as they happen; keep momentum steady on your top outcomes."
    else:
        phase = "evening"
        phase_title = "Evening Closure"
        phase_guidance = "Wind down with the 30-Second Closeout to capture today's lesson and seal your chapter."

    # 1. Fetch all logged dates for graceful streak + trailing 30d chapters/signals
    all_dates = set(
        (
            await db.execute(
                select(DailyChapter.entry_date).where(DailyChapter.user_id == user.id)
            )
        ).scalars().all()
    )
    rhythm_cfg = _resolve_rhythm_config(user)
    streak_info = compute_graceful_streak(
        all_dates,
        anchor=target_date,
        sabbath_mode=rhythm_cfg["sabbath_mode"],
    )

    since_30 = target_date - timedelta(days=30)
    chapters_30 = (
        await db.execute(
            select(DailyChapter)
            .where(
                DailyChapter.user_id == user.id,
                DailyChapter.entry_date >= since_30,
                DailyChapter.entry_date <= target_date,
            )
            .order_by(DailyChapter.entry_date.asc())
        )
    ).scalars().all()

    signals_30 = (
        await db.execute(
            select(LifeSignal)
            .where(
                LifeSignal.user_id == user.id,
                LifeSignal.entry_date >= since_30,
                LifeSignal.entry_date <= target_date,
            )
            .order_by(LifeSignal.entry_date.desc())
        )
    ).scalars().all()

    # 2. Yesterday's unfinished outcomes (Morning carryover cue) + 3+ day Stalled Outcomes Intelligence
    today_chapter = next((c for c in chapters_30 if c.entry_date == target_date), None)
    today_done_norms = {
        _normalize_outcome_title(o.get("title", ""))
        for o in (today_chapter.top_outcomes or [])
        if o.get("done")
    } if today_chapter else set()
    today_all_norms = {
        _normalize_outcome_title(o.get("title", ""))
        for o in (today_chapter.top_outcomes or [])
    } if today_chapter else set()

    yesterday = target_date - timedelta(days=1)
    yesterday_chapter = next((c for c in chapters_30 if c.entry_date == yesterday), None)
    yesterday_carryovers: list[dict[str, Any]] = []
    if yesterday_chapter:
        for item in yesterday_chapter.top_outcomes or []:
            title = str(item.get("title") or "").strip()
            norm = _normalize_outcome_title(title)
            if not title or item.get("done") or norm in today_all_norms:
                continue
            yesterday_carryovers.append(
                {
                    "title": title,
                    "domain": item.get("domain", "personal"),
                    "from_date": yesterday.isoformat(),
                }
            )

    # Scan last 10 days for stalled outcomes undone on >= 3 distinct days
    since_10 = target_date - timedelta(days=10)
    outcome_history: dict[str, dict[str, Any]] = {}
    for ch in chapters_30:
        if ch.entry_date < since_10:
            continue
        for item in ch.top_outcomes or []:
            title = str(item.get("title") or "").strip()
            norm = _normalize_outcome_title(title)
            if not norm:
                continue
            if item.get("done"):
                outcome_history.pop(norm, None)
                continue
            rec = outcome_history.setdefault(
                norm,
                {
                    "title": title,
                    "domain": item.get("domain", "personal"),
                    "dates": set(),
                },
            )
            rec["title"] = title
            rec["dates"].add(ch.entry_date)

    stalled_outcomes: list[dict[str, Any]] = []
    for norm, rec in outcome_history.items():
        if norm in today_done_norms:
            continue
        if len(rec["dates"]) >= 3:
            sorted_dates = sorted(rec["dates"])
            stalled_outcomes.append(
                {
                    "title": rec["title"],
                    "domain": rec["domain"],
                    "days_carried": len(sorted_dates),
                    "first_date": sorted_dates[0].isoformat(),
                    "last_date": sorted_dates[-1].isoformat(),
                }
            )
    stalled_outcomes.sort(key=lambda x: x["days_carried"], reverse=True)

    # 3. Adaptive Prompts grounded in real user data
    adaptive_prompts: list[dict[str, str]] = []
    pillars_meta = user.pillars_config or load_default_pillars()
    last_seen_by_pillar: dict[str, date] = {}
    for sig in signals_30:
        prev = last_seen_by_pillar.get(sig.pillar)
        if prev is None or sig.entry_date > prev:
            last_seen_by_pillar[sig.pillar] = sig.entry_date

    if signals_30:
        neglected: list[tuple[int, dict[str, Any]]] = []
        for p in pillars_meta:
            pid = p["id"]
            last_d = last_seen_by_pillar.get(pid)
            gap = (target_date - last_d).days if last_d else 30
            if gap >= 7:
                neglected.append((gap, p))
        neglected.sort(key=lambda x: x[0], reverse=True)
        if neglected:
            gap_days, p_obj = neglected[0]
            gap_text = f"{gap_days} days" if gap_days < 30 else "over 30 days"
            adaptive_prompts.append(
                {
                    "kind": "theme_gap",
                    "pillar_id": p_obj["id"],
                    "text": f"You have not logged anything under {p_obj['name']} in {gap_text}; capture one quiet note for it today.",
                }
            )

    high_sleep_focus = [
        c.focus_pm for c in chapters_30 if c.sleep_hours is not None and c.sleep_hours >= 7.5 and c.focus_pm is not None
    ]
    if len(high_sleep_focus) >= 2:
        avg_f = round(sum(high_sleep_focus) / len(high_sleep_focus), 1)
        adaptive_prompts.append(
            {
                "kind": "peak_driver",
                "pillar_id": "",
                "text": f"Your focus averaged {avg_f}/5 on days with 7.5 or more hours of sleep; protect tonight's rest window.",
            }
        )
    else:
        deep_fulfill = [
            c.fulfillment_pm
            for c in chapters_30
            if c.deep_work_hours is not None and c.deep_work_hours >= 3.0 and c.fulfillment_pm is not None
        ]
        if len(deep_fulfill) >= 2:
            avg_ff = round(sum(deep_fulfill) / len(deep_fulfill), 1)
            adaptive_prompts.append(
                {
                    "kind": "peak_driver",
                    "pillar_id": "",
                    "text": f"Days with 3 or more deep work hours averaged {avg_ff}/5 fulfillment; guard one distraction-free block today.",
                }
            )

    if not adaptive_prompts:
        adaptive_prompts.append(
            {
                "kind": "starter",
                "pillar_id": pillars_meta[0]["id"] if pillars_meta else "",
                "text": "Capture one honest personal reflection and one clear business observation to train your 2027 insights.",
            }
        )

    # 4. On This Day / 30 Days Ago Reflection Flashback
    older_caps = (
        await db.execute(
            select(Capture)
            .where(
                Capture.user_id == user.id,
                Capture.entry_date <= target_date - timedelta(days=5),
            )
            .order_by(Capture.entry_date.asc())
        )
    ).scalars().all()

    flashback: dict[str, Any] | None = None
    if older_caps:
        chosen: tuple[Capture, str, int] | None = None
        windows = [
            (365, 5, "1 Year Ago"),
            (180, 6, "6 Months Ago"),
            (90, 6, "90 Days Ago"),
            (30, 5, "30 Days Ago"),
        ]
        for target_delta, tol, label in windows:
            candidates = [
                c for c in older_caps if abs((target_date - c.entry_date).days - target_delta) <= tol
            ]
            if candidates:
                candidates.sort(
                    key=lambda x: (1 if getattr(x, "is_pinned", False) else 0, len(x.raw_text_encrypted or "")),
                    reverse=True,
                )
                top = candidates[0]
                chosen = (top, label, (target_date - top.entry_date).days)
                break
        if chosen is None:
            # Graceful fallback for younger journals (>= 5 days old)
            older_caps.sort(
                key=lambda x: (1 if getattr(x, "is_pinned", False) else 0, (target_date - x.entry_date).days),
                reverse=True,
            )
            top = older_caps[0]
            delta = (target_date - top.entry_date).days
            chosen = (top, f"{delta} Days Ago", delta)

        cap_obj, fb_label, fb_days = chosen
        fb_text = (vault.decrypt(cap_obj.raw_text_encrypted) or vault.decrypt(cap_obj.transcript_encrypted) or "").strip()
        if fb_text:
            flashback = {
                "capture_id": cap_obj.id,
                "entry_date": cap_obj.entry_date.isoformat(),
                "days_ago": fb_days,
                "label": fb_label,
                "domain": cap_obj.domain,
                "is_pinned": bool(getattr(cap_obj, "is_pinned", False)),
                "excerpt": fb_text[:240] + ("..." if len(fb_text) > 240 else ""),
            }

    today_capture_count = int(
        len(
            (
                await db.execute(
                    select(Capture.id).where(Capture.user_id == user.id, Capture.entry_date == target_date)
                )
            ).scalars().all()
        )
    )

    return {
        "target_date": target_date.isoformat(),
        "phase": phase,
        "phase_title": phase_title,
        "phase_guidance": phase_guidance,
        "highlight_closeout": phase == "evening",
        "today_capture_count": today_capture_count,
        "streak": streak_info,
        "adaptive_prompts": adaptive_prompts[:2],
        "yesterday_carryovers": yesterday_carryovers[:3],
        "stalled_outcomes": stalled_outcomes[:3],
        "flashback": flashback,
    }


def _resolve_book_period_bounds(year: int, period: str) -> tuple[date, date, str]:
    p = str(period or "YEAR").strip().upper()
    if p == "Q1":
        return date(year, 1, 1), date(year, 3, 31), f"Q1 {year} (Jan to Mar)"
    if p == "Q2":
        return date(year, 4, 1), date(year, 6, 30), f"Q2 {year} (Apr to Jun)"
    if p == "Q3":
        return date(year, 7, 1), date(year, 9, 30), f"Q3 {year} (Jul to Sep)"
    if p == "Q4":
        return date(year, 10, 1), date(year, 12, 31), f"Q4 {year} (Oct to Dec)"
    if p.startswith("M") and len(p) == 3 and p[1:].isdigit():
        month = max(1, min(12, int(p[1:])))
        last_day = calendar.monthrange(year, month)[1]
        month_name = date(year, month, 1).strftime("%B")
        return date(year, month, 1), date(year, month, last_day), f"{month_name} {year}"
    return date(year, 1, 1), date(year, 12, 31), f"Full Year {year}"


async def build_chapters_book(
    db: AsyncSession,
    user: User,
    *,
    year: int,
    period: str = "YEAR",
) -> dict[str, Any]:
    """Compile a printable executive and personal Chapters Book (JSON and Markdown) for a month, quarter, or year."""
    vault = get_user_vault(user)
    start_d, end_d, period_label = _resolve_book_period_bounds(year, period)
    studio = user.studio_config or {}
    journal_title = str(studio.get("journal_title") or f"Life Pause {year}").strip()

    chapters = (
        await db.execute(
            select(DailyChapter)
            .where(
                DailyChapter.user_id == user.id,
                DailyChapter.entry_date >= start_d,
                DailyChapter.entry_date <= end_d,
            )
            .order_by(DailyChapter.entry_date.asc())
        )
    ).scalars().all()

    captures = (
        await db.execute(
            select(Capture)
            .where(
                Capture.user_id == user.id,
                Capture.entry_date >= start_d,
                Capture.entry_date <= end_d,
            )
            .order_by(Capture.entry_date.asc(), Capture.captured_at.asc())
        )
    ).scalars().all()

    signals = (
        await db.execute(
            select(LifeSignal)
            .where(
                LifeSignal.user_id == user.id,
                LifeSignal.entry_date >= start_d,
                LifeSignal.entry_date <= end_d,
            )
            .order_by(LifeSignal.entry_date.asc())
        )
    ).scalars().all()

    decisions = (
        await db.execute(
            select(Decision)
            .where(
                Decision.user_id == user.id,
                Decision.entry_date >= start_d,
                Decision.entry_date <= end_d,
            )
            .order_by(Decision.entry_date.asc())
        )
    ).scalars().all()

    def _mean(vals: list[float]) -> float | None:
        return round(sum(vals) / len(vals), 2) if vals else None

    outcomes_total = sum(len(c.top_outcomes or []) for c in chapters)
    outcomes_done = sum(1 for c in chapters for o in (c.top_outcomes or []) if o.get("done"))

    stats = {
        "days_logged": len(chapters),
        "captures_count": len(captures),
        "signals_count": len(signals),
        "avg_energy": _mean([c.energy_am for c in chapters if c.energy_am is not None]),
        "avg_focus": _mean([c.focus_pm for c in chapters if c.focus_pm is not None]),
        "avg_mood": _mean([c.mood_pm for c in chapters if c.mood_pm is not None]),
        "total_deep_work": round(sum(c.deep_work_hours or 0 for c in chapters), 1),
        "outcomes_completion_pct": round((outcomes_done / outcomes_total) * 100) if outcomes_total else 0,
    }

    # Pinned gems + defining chapter headlines
    pinned_gems: list[dict[str, Any]] = []
    for cap in captures:
        if getattr(cap, "is_pinned", False):
            txt = (vault.decrypt(cap.raw_text_encrypted) or vault.decrypt(cap.transcript_encrypted) or "").strip()
            if txt:
                pinned_gems.append(
                    {
                        "entry_date": cap.entry_date.isoformat(),
                        "domain": cap.domain,
                        "text": txt,
                    }
                )

    headlines: list[dict[str, str]] = []
    for ch in chapters:
        hl = (vault.decrypt(ch.headline_encrypted) or "").strip()
        if hl:
            headlines.append({"entry_date": ch.entry_date.isoformat(), "headline": hl})

    # Life Theme trajectories
    pillars_meta = user.pillars_config or load_default_pillars()
    pillar_map = {p["id"]: p for p in pillars_meta}
    signals_by_pillar: dict[str, list[LifeSignal]] = defaultdict(list)
    for sig in signals:
        signals_by_pillar[sig.pillar].append(sig)

    total_sigs = max(1, len(signals))
    theme_trajectories: list[dict[str, Any]] = []
    for pid, sig_list in sorted(signals_by_pillar.items(), key=lambda kv: len(kv[1]), reverse=True):
        meta = pillar_map.get(pid, {"name": pid, "color": "#D95D39"})
        highlights = []
        for s in sorted(sig_list, key=lambda x: (x.business_value_score, abs(x.sentiment)), reverse=True)[:3]:
            t = (vault.decrypt(s.title_encrypted) or "").strip()
            if t:
                highlights.append({"entry_date": s.entry_date.isoformat(), "title": t, "signal_type": s.signal_type})
        theme_trajectories.append(
            {
                "pillar_id": pid,
                "name": meta["name"],
                "color": meta.get("color", "#D95D39"),
                "count": len(sig_list),
                "share_pct": round((len(sig_list) / total_sigs) * 100),
                "avg_sentiment": _mean([s.sentiment for s in sig_list]) or 0.0,
                "highlights": highlights,
            }
        )

    # Business wins and decisions
    biz_wins: list[dict[str, Any]] = []
    for s in signals:
        if s.domain in {"business", "both"} and s.signal_type in {"win", "milestone", "business_idea", "market_signal"}:
            t = (vault.decrypt(s.title_encrypted) or "").strip()
            if t:
                biz_wins.append(
                    {
                        "entry_date": s.entry_date.isoformat(),
                        "signal_type": s.signal_type,
                        "title": t,
                        "business_value_score": s.business_value_score,
                    }
                )
    biz_wins.sort(key=lambda x: (x["business_value_score"], x["entry_date"]), reverse=True)

    decisions_out: list[dict[str, Any]] = []
    for d in decisions:
        decisions_out.append(
            {
                "entry_date": d.entry_date.isoformat(),
                "domain": d.domain,
                "title": vault.decrypt(d.title_encrypted) or "",
                "expected_outcome": vault.decrypt(d.expected_outcome_encrypted) or "",
                "actual_outcome": vault.decrypt(d.actual_outcome_encrypted) or "",
                "confidence_score": d.confidence_score,
                "outcome_score": d.outcome_score,
                "status": d.status,
            }
        )

    # Build clean publication-ready Markdown (no '&' or em-dash)
    md_lines: list[str] = [
        f"# {journal_title}: Chapters of {period_label}",
        "",
        f"**Window:** {start_d.isoformat()} to {end_d.isoformat()}  ",
        f"**Days Logged:** {stats['days_logged']} ; **Entries:** {stats['captures_count']} ; **Deep Work:** {stats['total_deep_work']}h ; **Outcomes Completed:** {stats['outcomes_completion_pct']}%",
        "",
        "---",
        "",
        "## 1. Defining Headlines and Pinned Gems",
        "",
    ]
    if pinned_gems:
        for gem in pinned_gems:
            md_lines.append(f"- **[{gem['entry_date']}] ({gem['domain']}):** {gem['text']}")
    elif headlines:
        for hl in headlines[:15]:
            md_lines.append(f"- **[{hl['entry_date']}]:** {hl['headline']}")
    else:
        md_lines.append("- No pinned gems or chapter headlines recorded in this window yet.")

    md_lines.extend(["", "## 2. Life Theme Trajectories", ""])
    if theme_trajectories:
        for tr in theme_trajectories:
            md_lines.append(f"### {tr['name']} ({tr['count']} signals ; {tr['share_pct']}% share)")
            for hi in tr["highlights"]:
                md_lines.append(f"- [{hi['entry_date']}] ({hi['signal_type'].replace('_', ' ')}): {hi['title']}")
            md_lines.append("")
    else:
        md_lines.append("No extracted Life Theme signals in this period yet.")
        md_lines.append("")

    md_lines.extend(["## 3. Business Wins and Strategic Signals", ""])
    if biz_wins:
        for w in biz_wins[:15]:
            md_lines.append(f"- **[{w['entry_date']}]** (Value {w['business_value_score']}/5 ; {w['signal_type'].replace('_', ' ')}): {w['title']}")
    else:
        md_lines.append("- No business signals recorded in this window yet.")

    md_lines.extend(["", "## 4. Decision Ledger and Calibration", ""])
    if decisions_out:
        for dec in decisions_out:
            score_note = f" ; Outcome {dec['outcome_score']}/5" if dec["outcome_score"] is not None else " ; Pending Review"
            md_lines.append(f"- **[{dec['entry_date']}] {dec['title']}** (Confidence {dec['confidence_score']}/10{score_note})")
            if dec["actual_outcome"]:
                md_lines.append(f"  - Outcome: {dec['actual_outcome']}")
    else:
        md_lines.append("- No decisions logged in this window yet.")

    markdown_text = "\n".join(md_lines).strip() + "\n"

    return {
        "title": f"{journal_title}: Chapters of {period_label}",
        "year": year,
        "period": str(period or "YEAR").upper(),
        "period_label": period_label,
        "start_date": start_d.isoformat(),
        "end_date": end_d.isoformat(),
        "stats": stats,
        "pinned_gems": pinned_gems[:25],
        "headlines": headlines[:25],
        "theme_trajectories": theme_trajectories,
        "business_wins": biz_wins[:20],
        "decisions": decisions_out,
        "markdown": markdown_text,
    }


async def build_person_dossier(
    db: AsyncSession,
    user: User,
    *,
    person_name: str,
) -> dict[str, Any]:
    """Build a private, tenant-isolated Relationship Memory Card for any @Name or entity."""
    vault = get_user_vault(user)
    clean_name = person_name.strip().lstrip("@").strip()
    target_low = clean_name.lower()

    entities = (
        await db.execute(select(Entity).where(Entity.user_id == user.id))
    ).scalars().all()

    matched_entity: Entity | None = None
    canonical_name = clean_name
    for ent in entities:
        dec_name = (vault.decrypt(ent.name_encrypted) or "").strip()
        if dec_name.lower() == target_low:
            matched_entity = ent
            canonical_name = dec_name
            break

    mention_rows: list[EntityMention] = []
    if matched_entity is not None:
        mention_rows = (
            await db.execute(
                select(EntityMention)
                .where(EntityMention.user_id == user.id, EntityMention.entity_id == matched_entity.id)
                .order_by(EntityMention.entry_date.desc())
            )
        ).scalars().all()

    mention_cap_ids = {m.capture_id for m in mention_rows if m.capture_id}

    all_caps = (
        await db.execute(
            select(Capture)
            .where(Capture.user_id == user.id)
            .order_by(Capture.entry_date.desc(), Capture.captured_at.desc())
        )
    ).scalars().all()

    name_pattern = re.compile(rf"(?:@|\b){re.escape(clean_name)}\b", re.IGNORECASE)
    history: list[dict[str, Any]] = []
    promises: list[dict[str, str]] = []
    domain_counts: Counter[str] = Counter()
    sentiments: list[float] = []

    for cap in all_caps:
        txt = (vault.decrypt(cap.raw_text_encrypted) or vault.decrypt(cap.transcript_encrypted) or "").strip()
        if cap.id not in mention_cap_ids and not name_pattern.search(txt):
            continue
        domain_counts[cap.domain] += 1
        sentiments.append(float(cap.sentiment_score or 0.0))
        history.append(
            {
                "capture_id": cap.id,
                "entry_date": cap.entry_date.isoformat(),
                "domain": cap.domain,
                "raw_text": txt,
                "is_pinned": bool(getattr(cap, "is_pinned", False)),
                "sentiment_score": round(float(cap.sentiment_score or 0.0), 2),
            }
        )
        # Extract follow-up / promise sentences involving this person
        for sentence in re.split(r"(?<=[.!?\n])\s+", txt):
            s_clean = sentence.strip()
            if not s_clean:
                continue
            if FOLLOWUP_CUE_RE.search(s_clean) and (name_pattern.search(s_clean) or len(txt) <= 180):
                promises.append(
                    {
                        "entry_date": cap.entry_date.isoformat(),
                        "capture_id": cap.id,
                        "text": s_clean[:200],
                    }
                )
                break

    if mention_rows:
        avg_energy = round(sum(m.energy_impact for m in mention_rows) / len(mention_rows), 2)
        avg_sent = round(sum(m.sentiment for m in mention_rows) / len(mention_rows), 2)
    else:
        avg_sent = round(sum(sentiments) / len(sentiments), 2) if sentiments else 0.0
        avg_energy = round(avg_sent * 1.5, 2)

    if avg_energy >= 0.35 or avg_sent >= 0.25:
        verdict = "Energizing"
    elif avg_energy <= -0.35 or avg_sent <= -0.25:
        verdict = "Draining"
    else:
        verdict = "Steady"

    dates_list = [h["entry_date"] for h in history]
    return {
        "name": canonical_name,
        "entity_type": matched_entity.entity_type if matched_entity else "person",
        "mention_count": max(len(history), int(matched_entity.mention_count) if matched_entity else 0),
        "first_seen": min(dates_list) if dates_list else None,
        "last_seen": max(dates_list) if dates_list else None,
        "domain_breakdown": dict(domain_counts),
        "avg_energy_impact": avg_energy,
        "avg_sentiment": avg_sent,
        "energy_verdict": verdict,
        "promises_and_followups": promises[:8],
        "history": history[:30],
    }
