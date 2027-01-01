"""Idempotent, production-safe demo account and sample dataset seeder."""

from __future__ import annotations

import asyncio
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import close_db, get_session_factory, init_db
from app.models import Capture, DailyChapter, Decision, Entity, EntityMention, LifeSignal, User, utc_now
from app.security import get_vault, hash_password
from app.services.compliance import record_audit
from app.services.defaults import default_user_studio_config, load_default_pillars
from app.services.extractor import extract_local
from app.services.legal import CURRENT_TERMS_VERSION

DEMO_DAYS = [
    {
        "offset": 6,
        "sleep": 6.0,
        "energy": 3,
        "clarity": 3,
        "mood": 3,
        "focus": 3,
        "stress": 4,
        "fulfillment": 3,
        "deep_work": 2.0,
        "headline": "Heavy meeting load revealed context-switching drag",
        "outcomes": [
            {"id": "d1", "title": "Draft 2027 quarterly roadmap", "domain": "business", "done": True},
            {"id": "d2", "title": "Evening stretch routine", "domain": "personal", "done": False},
        ],
        "captures": [
            (
                "business",
                "business_workspace",
                "work_business",
                "Back-to-back calls left me drained and blocked deep strategy work. Need clear focus blocks #focus #ops",
            ),
            (
                "personal",
                "private",
                "body",
                "Skipped workout after late night; energy dipped mid-afternoon.",
            ),
        ],
    },
    {
        "offset": 5,
        "sleep": 7.5,
        "energy": 4,
        "clarity": 4,
        "mood": 4,
        "focus": 4,
        "stress": 2,
        "fulfillment": 4,
        "deep_work": 3.5,
        "headline": "Protected morning focus and sharp client discovery",
        "outcomes": [
            {"id": "d3", "title": "Run pricing interview with Maya", "domain": "business", "done": True},
            {"id": "d4", "title": "30-minute morning walk", "domain": "personal", "done": True},
        ],
        "captures": [
            (
                "business",
                "business_workspace",
                "work_business",
                "Met with Maya about enterprise onboarding. Clients show strong willingness to pay for guided setup #pricing #clients",
            ),
            (
                "personal",
                "private",
                "growth",
                "Finished two chapters on systems thinking; clear lesson on measuring leading indicators #reading",
            ),
        ],
    },
    {
        "offset": 4,
        "sleep": 8.0,
        "energy": 5,
        "clarity": 5,
        "mood": 5,
        "focus": 5,
        "stress": 2,
        "fulfillment": 5,
        "deep_work": 4.5,
        "headline": "Peak creative flow and strong financial clarity",
        "outcomes": [
            {"id": "d5", "title": "Ship Q1 pricing proposal", "domain": "business", "done": True},
            {"id": "d6", "title": "Review monthly savings and investments", "domain": "personal", "done": True},
        ],
        "captures": [
            (
                "both",
                "business_workspace",
                "finances",
                "Reviewed quarterly profit margin and cashflow reserve. Automated monthly investment transfer #finances",
            ),
            (
                "business",
                "business_workspace",
                "work_business",
                "Idea: build an interactive ROI calculator for new prospects. Decided to test a concierge tier with three early accounts #idea #pricing",
            ),
        ],
    },
    {
        "offset": 3,
        "sleep": 6.5,
        "energy": 3,
        "clarity": 4,
        "mood": 4,
        "focus": 3,
        "stress": 3,
        "fulfillment": 4,
        "deep_work": 2.5,
        "headline": "Steady operations and meaningful mentorship dinner",
        "outcomes": [
            {"id": "d7", "title": "Clear inbox and client follow-ups", "domain": "business", "done": True},
            {"id": "d8", "title": "Dinner with David", "domain": "personal", "done": True},
        ],
        "captures": [
            (
                "personal",
                "private",
                "relationships",
                "Energizing dinner with David. Grateful for candid feedback on pacing growth without burnout #network",
            ),
        ],
    },
    {
        "offset": 2,
        "sleep": 7.5,
        "energy": 4,
        "clarity": 5,
        "mood": 5,
        "focus": 5,
        "stress": 2,
        "fulfillment": 5,
        "deep_work": 4.0,
        "headline": "First concierge pilot win and calm evening reset",
        "outcomes": [
            {"id": "d9", "title": "Present concierge pilot scope", "domain": "business", "done": True},
            {"id": "d10", "title": "Strength workout", "domain": "personal", "done": True},
        ],
        "captures": [
            (
                "business",
                "business_workspace",
                "work_business",
                "Closed our first concierge onboarding pilot with Maya. Major milestone validating the new business model #win #pricing",
            ),
            (
                "personal",
                "private",
                "story",
                "Proud of staying consistent with morning workout and calm reflection all week. Grateful for clear momentum.",
            ),
        ],
    },
    {
        "offset": 1,
        "sleep": 8.0,
        "energy": 5,
        "clarity": 5,
        "mood": 5,
        "focus": 4,
        "stress": 1,
        "fulfillment": 5,
        "deep_work": 3.5,
        "headline": "Weekly synthesis and intentional rest",
        "outcomes": [
            {"id": "d11", "title": "Publish weekly executive memo", "domain": "business", "done": True},
            {"id": "d12", "title": "Unplugged afternoon walk", "domain": "personal", "done": True},
        ],
        "captures": [
            (
                "personal",
                "private",
                "mind",
                "Quiet meditation and long walk restored deep mental clarity. Protecting 7.5 hours of sleep drives my best focus #calm",
            ),
        ],
    },
    {
        "offset": 0,
        "sleep": 7.5,
        "energy": 5,
        "clarity": 5,
        "mood": 4,
        "focus": 5,
        "stress": 2,
        "fulfillment": 5,
        "deep_work": 4.0,
        "headline": "Focused start ready for 2027 cadence",
        "outcomes": [
            {"id": "d13", "title": "Finalize onboarding checklist for client two", "domain": "business", "done": True},
            {"id": "d14", "title": "Morning workout and hydration", "domain": "personal", "done": True},
            {"id": "d15", "title": "Evening reflection closeout", "domain": "personal", "done": False},
        ],
        "captures": [
            (
                "business",
                "business_workspace",
                "work_business",
                "Shipped the streamlined onboarding template. Opportunity to shorten client kickoff from two weeks to three days #product #ops",
            ),
        ],
    },
]


async def seed_demo_user(db: AsyncSession, *, force: bool = False) -> bool:
    """Create demo account and 7-day sample journal if missing; returns True if newly seeded."""
    settings = get_settings()
    if settings.app_env.lower() == "production":
        return False
    if not force and not settings.is_demo_allowed():
        return False

    vault = get_vault()
    email_hash = vault.blind_index(settings.demo_email)
    existing = await db.execute(select(User.id).where(User.email_hash == email_hash))
    if existing.scalar_one_or_none() is not None:
        return False

    user = User(
        email_hash=email_hash,
        email_encrypted=vault.encrypt(settings.demo_email.strip().lower()) or "",
        full_name_encrypted=vault.encrypt(settings.demo_full_name.strip()) or "",
        password_hash=hash_password(settings.demo_password),
        timezone="UTC",
        business_role="Founder and Product Leader",
        studio_config=default_user_studio_config(),
        pillars_config=load_default_pillars(),
        terms_accepted_version=CURRENT_TERMS_VERSION,
        terms_accepted_at=utc_now(),
    )
    db.add(user)
    await db.flush()

    today = date.today()
    entity_cache: dict[tuple[str, str], Entity] = {}

    for day in DEMO_DAYS:
        entry_date = today - timedelta(days=day["offset"])
        chapter = DailyChapter(
            user_id=user.id,
            entry_date=entry_date,
            sleep_hours=day["sleep"],
            energy_am=day["energy"],
            clarity_am=day["clarity"],
            mood_pm=day["mood"],
            focus_pm=day["focus"],
            stress_pm=day["stress"],
            fulfillment_pm=day["fulfillment"],
            deep_work_hours=day["deep_work"],
            top_outcomes=day["outcomes"],
            headline_encrypted=vault.encrypt(day["headline"]),
        )
        db.add(chapter)
        await db.flush()

        sentiments: list[float] = []
        dominant = "mind"
        for domain, visibility, pillar_hint, text in day["captures"]:
            extracted = extract_local(text, requested_domain=domain, pillar_hint=pillar_hint)
            sentiments.append(extracted.overall_sentiment)
            dominant = extracted.dominant_pillar

            cap = Capture(
                user_id=user.id,
                chapter_id=chapter.id,
                entry_date=entry_date,
                modality="text",
                raw_text_encrypted=vault.encrypt(text),
                domain=domain,
                visibility=visibility,
                enrichment_status="done",
                sentiment_score=extracted.overall_sentiment,
            )
            db.add(cap)
            await db.flush()

            for sig in extracted.signals:
                db.add(
                    LifeSignal(
                        user_id=user.id,
                        capture_id=cap.id,
                        entry_date=entry_date,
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

            for dec in extracted.decisions:
                db.add(
                    Decision(
                        user_id=user.id,
                        capture_id=cap.id,
                        entry_date=entry_date,
                        domain=dec.domain,
                        title_encrypted=vault.encrypt(dec.title) or "",
                        rationale_encrypted=vault.encrypt(dec.rationale),
                        expected_outcome_encrypted=vault.encrypt(dec.expected_outcome),
                        confidence_score=dec.confidence_score,
                        review_date=entry_date + timedelta(days=dec.review_days),
                        status="open",
                    )
                )

            for ent in extracted.entities:
                norm = ent.name.strip().lower()[:128]
                key = (ent.entity_type, norm)
                entity_row = entity_cache.get(key)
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
                    entity_cache[key] = entity_row
                else:
                    cnt = entity_row.mention_count + 1
                    entity_row.avg_energy_impact = (
                        (entity_row.avg_energy_impact * entity_row.mention_count) + ent.energy_impact
                    ) / cnt
                    entity_row.avg_sentiment = (
                        (entity_row.avg_sentiment * entity_row.mention_count) + ent.sentiment
                    ) / cnt
                    entity_row.mention_count = cnt

                db.add(
                    EntityMention(
                        user_id=user.id,
                        entity_id=entity_row.id,
                        capture_id=cap.id,
                        entry_date=entry_date,
                        sentiment=ent.sentiment,
                        energy_impact=ent.energy_impact,
                    )
                )

        if sentiments:
            chapter.sentiment_avg = round(sum(sentiments) / len(sentiments), 3)
        chapter.dominant_pillar = dominant

    # Add one reviewed strategic decision so calibration metrics display immediately
    db.add(
        Decision(
            user_id=user.id,
            entry_date=today - timedelta(days=21),
            domain="business",
            title_encrypted=vault.encrypt("Protect 9am to 12pm daily for deep strategy work") or "",
            rationale_encrypted=vault.encrypt("Fragmented mornings lowered product velocity."),
            expected_outcome_encrypted=vault.encrypt("Deliver roadmap milestones with lower evening stress."),
            confidence_score=8,
            review_date=today - timedelta(days=1),
            actual_outcome_encrypted=vault.encrypt("Deep work rose to 3.8 hours daily and stress fell."),
            outcome_score=5,
            status="reviewed",
        )
    )

    await record_audit(db, user_id=user.id, action="seed", resource="demo", detail="Demo workspace initialized.")
    await db.commit()
    return True


async def ensure_demo_account() -> bool:
    """Startup helper invoked during development lifespan initialization."""
    factory = get_session_factory()
    async with factory() as session:
        return await seed_demo_user(session)


async def _cli_main() -> None:
    await init_db()
    created = await ensure_demo_account()
    settings = get_settings()
    if created:
        print(f"Demo workspace created for {settings.demo_email}")
    else:
        print(f"Demo workspace already exists or is disabled ({settings.app_env}).")
    await close_db()


if __name__ == "__main__":
    asyncio.run(_cli_main())
