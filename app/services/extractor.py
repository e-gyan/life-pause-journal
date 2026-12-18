"""Swift signal, entity, and decision extraction engine with Neon AI Gateway and Gemini plug-ins."""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass, field
from typing import Any, Optional

import httpx
from pydantic import BaseModel, Field

from app.config import get_settings

PILLAR_KEYWORDS: dict[str, set[str]] = {
    "work_business": {
        "client", "revenue", "pricing", "product", "strategy", "meeting", "roadmap",
        "launch", "sales", "pipeline", "pitch", "customer", "team", "sprint", "kpi",
        "contract", "onboarding", "proposal", "business", "startup", "deal", "project",
        "deliverable", "shipped", "feature", "marketing", "growth", "founder", "investor",
    },
    "body": {
        "sleep", "workout", "gym", "run", "walk", "exercise", "energy", "tired",
        "hydrated", "nutrition", "meal", "health", "recovery", "rest", "stretch",
        "sleepy", "exhausted", "fatigue", "morning run", "yoga", "weight", "steps",
    },
    "finances": {
        "budget", "savings", "invest", "investment", "invoice", "cashflow", "expense",
        "salary", "profit", "margin", "tax", "asset", "portfolio", "debt", "spend",
        "money", "price", "cost", "retainer", "mrr", "arr",
    },
    "relationships": {
        "family", "friend", "partner", "wife", "husband", "mentor", "colleague",
        "dinner", "coffee", "call with", "spoke with", "met with", "conversation",
        "community", "network", "mom", "dad", "sister", "brother", "team",
    },
    "growth": {
        "book", "read", "reading", "podcast", "course", "learned", "lesson", "study",
        "practice", "skill", "habit", "experiment", "coding", "python", "writing",
        "research", "insight", "framework", "mental model",
    },
    "story": {
        "grateful", "gratitude", "milestone", "memory", "anniversary", "celebrate",
        "travel", "trip", "moment", "proud", "chapter", "birthday", "breakthrough",
    },
    "mind": {
        "calm", "anxious", "stress", "stressed", "focus", "clarity", "overwhelmed",
        "meditate", "meditation", "peace", "mindset", "journal", "reflect", "reflection",
        "burnout", "confidence", "doubt", "grateful", "mood", "pause",
    },
}

POSITIVE_WORDS = {
    "win", "won", "energized", "great", "strong", "clear", "clarity", "proud", "shipped",
    "closed", "validated", "breakthrough", "calm", "focused", "productive", "grateful",
    "excited", "smooth", "progress", "success", "love", "happy", "milestone", "crushed",
}

NEGATIVE_WORDS = {
    "blocked", "blocker", "stuck", "drained", "tired", "stressed", "anxious", "missed",
    "skipped", "failed", "delay", "delayed", "burnout", "overwhelmed", "frustrated",
    "distracted", "crash", "tanked", "problem", "issue", "bottleneck", "exhausted",
}

SIGNAL_RULES: list[tuple[str, set[str]]] = [
    ("market_signal", {"client", "customer", "pricing", "willing to pay", "feedback", "objection", "demand", "market"}),
    ("blocker", {"blocked", "blocker", "stuck", "bottleneck", "skipped", "missed", "delayed", "burnout", "distracted", "crash"}),
    ("idea", {"idea", "what if", "opportunity", "could build", "concept", "hypothesis", "test a", "explore"}),
    ("win", {"shipped", "closed", "completed", "finished", "won", "achieved", "breakthrough", "launched", "nailed"}),
    ("lesson", {"learned", "lesson", "realized", "takeaway", "insight", "pattern", "noticed"}),
    ("finance_event", {"invoice", "revenue", "paid", "invested", "expense", "budget", "profit", "retainer"}),
    ("gratitude", {"grateful", "thankful", "appreciate", "blessed"}),
    ("milestone", {"milestone", "anniversary", "first time", "celebrate", "proud of"}),
    ("habit", {"workout", "meditate", "sleep", "reading", "routine", "streak", "walk"}),
]

DECISION_PATTERNS = [
    re.compile(r"\b(?:decided to|decision:|we will|i will commit to|committing to|going to test|chose to)\s+([^.!?\n]{8,160})", re.IGNORECASE),
]

TAG_RE = re.compile(r"#([A-Za-z][A-Za-z0-9_-]{1,30})")
MENTION_RE = re.compile(r"@([A-Z][a-zA-Z0-9_-]{1,30})")
WITH_PERSON_RE = re.compile(
    r"\b(?:with|called|met|emailed|spoke to|talked to)\s+([A-Z][a-z]{2,20}(?:\s+[A-Z][a-z]{2,20})?)"
)
STOP_NAMES = {
    "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday",
    "January", "February", "March", "April", "May", "June", "July", "August",
    "September", "October", "November", "December", "Today", "Tomorrow", "Morning",
    "Evening", "Team", "Client", "Clients", "Project", "Product", "Market",
}


@dataclass
class ExtractedSignal:
    pillar: str
    domain: str
    signal_type: str
    title: str
    detail: str
    sentiment: float
    energy_impact: int
    business_value_score: int
    tags: list[str] = field(default_factory=list)


@dataclass
class ExtractedDecision:
    domain: str
    title: str
    rationale: str
    expected_outcome: str
    confidence_score: int = 7
    review_days: int = 30


@dataclass
class ExtractedEntity:
    entity_type: str
    name: str
    domain: str
    sentiment: float
    energy_impact: int


@dataclass
class ExtractionResult:
    overall_sentiment: float
    dominant_pillar: str
    signals: list[ExtractedSignal] = field(default_factory=list)
    decisions: list[ExtractedDecision] = field(default_factory=list)
    entities: list[ExtractedEntity] = field(default_factory=list)


def _score_sentiment(text: str) -> tuple[float, int]:
    tokens = re.findall(r"[a-z']+", text.lower())
    pos = sum(1 for t in tokens if t in POSITIVE_WORDS)
    neg = sum(1 for t in tokens if t in NEGATIVE_WORDS)
    total = pos + neg
    if total == 0:
        return 0.1, 0
    raw = (pos - neg) / max(total, 2)
    sentiment = round(max(-1.0, min(1.0, raw)), 3)
    if sentiment >= 0.45:
        energy = 2
    elif sentiment >= 0.15:
        energy = 1
    elif sentiment <= -0.45:
        energy = -2
    elif sentiment <= -0.15:
        energy = -1
    else:
        energy = 0
    return sentiment, energy


def _classify_pillar(sentence: str, default_domain: str, pillar_hint: Optional[str]) -> str:
    if pillar_hint and pillar_hint.strip():
        return pillar_hint.strip()
    low = sentence.lower()
    scores: dict[str, int] = {}
    for pillar, keywords in PILLAR_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw in low)
        if score > 0:
            scores[pillar] = score
    if scores:
        return max(scores.items(), key=lambda item: item[1])[0]
    return "work_business" if default_domain == "business" else "mind"


def _classify_domain(sentence: str, pillar: str, requested_domain: str) -> str:
    low = sentence.lower()
    biz_hits = sum(1 for kw in PILLAR_KEYWORDS["work_business"] if kw in low)
    fin_hits = sum(1 for kw in PILLAR_KEYWORDS["finances"] if kw in low)
    personal_hits = sum(1 for kw in (PILLAR_KEYWORDS["body"] | PILLAR_KEYWORDS["mind"]) if kw in low)
    if pillar == "work_business" or biz_hits >= 2:
        return "both" if personal_hits >= 2 else "business"
    if pillar == "finances" and (biz_hits > 0 or fin_hits > 0):
        return "both" if requested_domain == "personal" else "business"
    return requested_domain


def _classify_signal_type(sentence: str) -> str:
    low = sentence.lower()
    for sig_type, keywords in SIGNAL_RULES:
        if any(kw in low for kw in keywords):
            return sig_type
    return "lesson"


def _business_value(domain: str, signal_type: str, sentiment: float) -> int:
    if domain == "personal":
        return 1 if signal_type in {"blocker", "habit"} else 0
    base = {
        "market_signal": 5,
        "idea": 4,
        "win": 4,
        "blocker": 4,
        "finance_event": 4,
        "lesson": 3,
        "milestone": 4,
    }.get(signal_type, 2)
    if sentiment < -0.4 and signal_type == "blocker":
        base = min(5, base + 1)
    return base


def extract_local(
    text: str,
    *,
    requested_domain: str = "personal",
    pillar_hint: Optional[str] = None,
) -> ExtractionResult:
    """Fast local extraction turning free-form prose into structured analytics records."""
    cleaned = text.strip()
    if not cleaned:
        return ExtractionResult(overall_sentiment=0.0, dominant_pillar=pillar_hint or "mind")

    overall_sentiment, overall_energy = _score_sentiment(cleaned)
    raw_sentences = [s.strip() for s in re.split(r"(?<=[.!?\n])\s+", cleaned) if len(s.strip()) >= 8]
    if not raw_sentences:
        raw_sentences = [cleaned]

    explicit_tags = [t.lower() for t in TAG_RE.findall(cleaned)]
    signals: list[ExtractedSignal] = []
    pillar_counts: dict[str, int] = {}

    for sentence in raw_sentences[:5]:
        pillar = _classify_pillar(sentence, requested_domain, pillar_hint)
        domain = _classify_domain(sentence, pillar, requested_domain)
        sig_type = _classify_signal_type(sentence)
        sent, energy = _score_sentiment(sentence)
        biz_score = _business_value(domain, sig_type, sent)
        title = sentence[:110].rstrip(" .")
        tags = list(dict.fromkeys(explicit_tags + [pillar, sig_type]))[:6]

        signals.append(
            ExtractedSignal(
                pillar=pillar,
                domain=domain,
                signal_type=sig_type,
                title=title,
                detail=sentence[:500],
                sentiment=sent,
                energy_impact=energy,
                business_value_score=biz_score,
                tags=tags,
            )
        )
        pillar_counts[pillar] = pillar_counts.get(pillar, 0) + 1

    dominant_pillar = max(pillar_counts.items(), key=lambda item: item[1])[0] if pillar_counts else (pillar_hint or "mind")

    # Decisions extraction
    decisions: list[ExtractedDecision] = []
    for pattern in DECISION_PATTERNS:
        for match in pattern.findall(cleaned):
            decision_title = match.strip().rstrip(" .")
            if len(decision_title) >= 8:
                dec_pillar = _classify_pillar(decision_title, requested_domain, pillar_hint)
                dec_domain = _classify_domain(decision_title, dec_pillar, requested_domain)
                decisions.append(
                    ExtractedDecision(
                        domain=dec_domain,
                        title=decision_title[:220],
                        rationale=cleaned[:400],
                        expected_outcome="Measure progress at 30-day review.",
                        confidence_score=7,
                        review_days=30,
                    )
                )

    # Entities extraction: people, tags/topics, habits
    entities: list[ExtractedEntity] = []
    seen_entities: set[tuple[str, str]] = set()

    def _add_entity(etype: str, name: str, domain: str) -> None:
        norm = name.strip().lower()
        if not norm or len(norm) < 2 or (etype, norm) in seen_entities:
            return
        seen_entities.add((etype, norm))
        entities.append(
            ExtractedEntity(
                entity_type=etype,
                name=name.strip(),
                domain=domain,
                sentiment=overall_sentiment,
                energy_impact=overall_energy,
            )
        )

    for person in MENTION_RE.findall(cleaned):
        if person not in STOP_NAMES:
            _add_entity("person", person, requested_domain)

    for person in WITH_PERSON_RE.findall(cleaned):
        if person not in STOP_NAMES and person.split()[0] not in STOP_NAMES:
            _add_entity("person", person, requested_domain)

    for tag in explicit_tags:
        _add_entity("topic", tag.replace("-", " ").title(), requested_domain)

    low_all = cleaned.lower()
    for habit_kw, habit_name in [
        ("workout", "Workout"),
        ("sleep", "Sleep Routine"),
        ("deep work", "Deep Work"),
        ("meditat", "Meditation"),
        ("reading", "Reading"),
        ("walk", "Daily Walk"),
    ]:
        if habit_kw in low_all:
            _add_entity("habit", habit_name, "personal")

    return ExtractionResult(
        overall_sentiment=overall_sentiment,
        dominant_pillar=dominant_pillar,
        signals=signals,
        decisions=decisions[:2],
        entities=entities[:8],
    )


TAG_SUGGESTION_MAP: list[tuple[str, set[str]]] = [
    ("pricing", {"price", "pricing", "tier", "retainer", "quote", "discount", "willing to pay"}),
    ("onboarding", {"onboard", "onboarding", "kickoff", "setup", "concierge"}),
    ("clients", {"client", "clients", "customer", "customers", "prospect", "account"}),
    ("product", {"product", "feature", "roadmap", "launch", "shipped", "build", "prototype"}),
    ("strategy", {"strategy", "strategic", "roadmap", "plan", "quarter", "q1", "q2", "q3", "q4"}),
    ("ops", {"ops", "operations", "workflow", "process", "meeting", "calls", "inbox", "delegat"}),
    ("finances", {"revenue", "profit", "margin", "budget", "savings", "invest", "invoice", "cashflow"}),
    ("focus", {"focus", "deep work", "distracted", "context-switching", "flow", "clarity"}),
    ("wellness", {"sleep", "workout", "gym", "walk", "run", "energy", "rest", "recovery", "hydration"}),
    ("growth", {"book", "reading", "course", "podcast", "learned", "lesson", "skill", "practice"}),
    ("network", {"mentor", "dinner", "coffee", "colleague", "community", "intro", "network"}),
    ("calm", {"meditat", "calm", "stress", "anxious", "burnout", "grateful", "gratitude", "pause"}),
    ("decision", {"decided", "decision", "commit", "committing", "chose to", "test a"}),
    ("win", {"closed", "shipped", "won", "milestone", "breakthrough", "achieved", "proud"}),
    ("blocker", {"blocked", "blocker", "stuck", "bottleneck", "delayed", "skipped", "drained"}),
    ("idea", {"idea", "opportunity", "what if", "hypothesis", "concept", "explore"}),
]


def suggest_for_draft(
    text: str,
    *,
    requested_domain: str = "personal",
    known_people: list[tuple[str, str]] | None = None,
    known_topics: list[str] | None = None,
) -> dict[str, Any]:
    """Generate swift real-time #tag, @mention, and Life Theme suggestions for an unsaved draft."""
    cleaned = text.strip()
    low = cleaned.lower()
    existing_tags = {t.lower() for t in TAG_RE.findall(cleaned)}
    existing_mentions = {m.lower() for m in MENTION_RE.findall(cleaned)}

    suggested_tags: list[str] = []

    def _push_tag(tag: str) -> None:
        norm = re.sub(r"[^a-z0-9_-]+", "", tag.strip().lower())
        if norm and norm not in existing_tags and norm not in suggested_tags:
            suggested_tags.append(norm)

    if cleaned:
        for tag_name, keywords in TAG_SUGGESTION_MAP:
            if any(kw in low for kw in keywords):
                _push_tag(tag_name)

        # Match user's own historical topics if referenced in draft
        for topic in known_topics or []:
            slug = topic.strip().lower().replace(" ", "-")
            words = [w for w in re.split(r"[\s_-]+", topic.lower()) if len(w) >= 3]
            if words and any(w in low for w in words):
                _push_tag(slug)

    suggested_mentions: list[str] = []

    def _push_mention(name: str) -> None:
        handle = name.strip().split()[0]
        handle_clean = re.sub(r"[^A-Za-z0-9_-]+", "", handle)
        if not handle_clean or handle_clean in STOP_NAMES:
            return
        if handle_clean.lower() not in existing_mentions and handle_clean.lower() not in {m.lower() for m in suggested_mentions}:
            suggested_mentions.append(handle_clean)

    # 1. Detect capitalized names typed naturally in draft (e.g., "with Maya")
    if cleaned:
        for person in WITH_PERSON_RE.findall(cleaned):
            _push_mention(person)

    # 2. Match user's known people mentioned in draft without @
    for person_name, person_domain in known_people or []:
        first = person_name.strip().split()[0]
        if first and len(first) >= 2 and re.search(rf"\b{re.escape(first)}\b", cleaned, re.IGNORECASE):
            _push_mention(first)

    # 3. Offer top frequent domain-matched known people if slots remain
    for person_name, person_domain in known_people or []:
        if len(suggested_mentions) >= 4:
            break
        if requested_domain == "both" or person_domain in {requested_domain, "both"}:
            _push_mention(person_name)

    suggested_pillar = _classify_pillar(cleaned, requested_domain, None) if len(cleaned) >= 10 else None
    return {
        "tags": suggested_tags[:5],
        "mentions": suggested_mentions[:4],
        "suggested_pillar": suggested_pillar,
    }


def _parse_ai_extraction(
    parsed: dict[str, Any],
    *,
    text: str,
    requested_domain: str,
    pillar_hint: Optional[str],
) -> ExtractionResult:
    return ExtractionResult(
        overall_sentiment=float(parsed.get("overall_sentiment", 0.0)),
        dominant_pillar=str(parsed.get("dominant_pillar", pillar_hint or "mind")),
        signals=[
            ExtractedSignal(
                pillar=str(s.get("pillar", "mind")),
                domain=str(s.get("domain", requested_domain)),
                signal_type=str(s.get("signal_type", "lesson")),
                title=str(s.get("title", text[:80])),
                detail=str(s.get("detail", text[:300])),
                sentiment=float(s.get("sentiment", 0.0)),
                energy_impact=int(s.get("energy_impact", 0)),
                business_value_score=int(s.get("business_value_score", 0)),
                tags=[str(t) for t in s.get("tags", [])][:6],
            )
            for s in parsed.get("signals", [])
        ]
        or extract_local(text, requested_domain=requested_domain, pillar_hint=pillar_hint).signals,
        decisions=[
            ExtractedDecision(
                domain=str(d.get("domain", requested_domain)),
                title=str(d.get("title", "")),
                rationale=str(d.get("rationale", "")),
                expected_outcome=str(d.get("expected_outcome", "")),
                confidence_score=max(1, min(10, int(d.get("confidence_score", 7)))),
                review_days=max(1, min(365, int(d.get("review_days", 30)))),
            )
            for d in parsed.get("decisions", [])
            if d.get("title")
        ],
        entities=[
            ExtractedEntity(
                entity_type=str(e.get("entity_type", "topic")),
                name=str(e.get("name", "")),
                domain=str(e.get("domain", requested_domain)),
                sentiment=float(e.get("sentiment", 0.0)),
                energy_impact=int(e.get("energy_impact", 0)),
            )
            for e in parsed.get("entities", [])
            if e.get("name")
        ],
    )


async def check_neon_ai_gateway_status() -> dict[str, Any]:
    """Query Neon AI Gateway /v1/models to verify token and model availability."""
    settings = get_settings()
    if not settings.is_neon_ai_gateway_enabled():
        return {"enabled": False, "status": "local_fallback"}

    base = settings.neon_ai_gateway_base_url.strip().rstrip("/")
    token = settings.neon_ai_gateway_token.strip()
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            res = await client.get(
                f"{base}/v1/models",
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            )
            if res.status_code == 200:
                payload = res.json()
                models = payload.get("data", []) if isinstance(payload, dict) else []
                enabled_models = [m.get("id") for m in models if isinstance(m, dict) and m.get("enabled", True)]
                if not enabled_models:
                    return {
                        "enabled": True,
                        "status": "credits_required",
                        "models_total": len(models),
                        "models_enabled": 0,
                        "detail": "AI Gateway is reachable; add AI Gateway credits in Neon Billing to enable models.",
                    }
                return {
                    "enabled": True,
                    "status": "ready",
                    "models_total": len(models),
                    "models_enabled": len(enabled_models),
                    "default_model": settings.neon_ai_gateway_model,
                }
            if res.status_code in {402, 403}:
                return {
                    "enabled": True,
                    "status": "credits_required",
                    "http_status": res.status_code,
                    "detail": res.text[:220],
                }
            return {
                "enabled": True,
                "status": "error",
                "http_status": res.status_code,
                "detail": res.text[:220],
            }
    except Exception as exc:
        return {"enabled": True, "status": "error", "detail": str(exc)[:180]}


async def _extract_via_neon_ai_gateway(
    text: str,
    *,
    requested_domain: str,
    pillar_hint: Optional[str],
) -> ExtractionResult | None:
    """Call Neon AI Gateway OpenAI-compatible Chat Completions endpoint."""
    settings = get_settings()
    if not settings.is_neon_ai_gateway_enabled():
        return None

    base = settings.neon_ai_gateway_base_url.strip().rstrip("/")
    token = settings.neon_ai_gateway_token.strip()
    prompt = (
        "Extract structured JSON from this personal and business journal note. "
        "Return valid JSON with keys: overall_sentiment (-1 to 1), dominant_pillar "
        "(one of mind, body, work_business, finances, relationships, growth, story), "
        "signals (list of {pillar, domain, signal_type, title, detail, sentiment, "
        "energy_impact, business_value_score, tags}), decisions (list of {domain, title, "
        "rationale, expected_outcome, confidence_score, review_days}), entities (list of "
        "{entity_type, name, domain, sentiment, energy_impact}). Note:\n"
        f"{text}"
    )

    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            res = await client.post(
                f"{base}/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.neon_ai_gateway_model,
                    "messages": [
                        {"role": "system", "content": "Return compact valid JSON only."},
                        {"role": "user", "content": prompt},
                    ],
                    "response_format": {"type": "json_object"},
                    "temperature": 0.2,
                },
            )
            if res.status_code != 200:
                return None
            data = res.json()
            content = data["choices"][0]["message"]["content"]
            parsed = json.loads(content or "{}")
            return _parse_ai_extraction(
                parsed,
                text=text,
                requested_domain=requested_domain,
                pillar_hint=pillar_hint,
            )
    except Exception:
        return None


class _GeminiSignalSchema(BaseModel):
    pillar: str = "mind"
    domain: str = "personal"
    signal_type: str = "lesson"
    title: str
    detail: str = ""
    sentiment: float = 0.0
    energy_impact: int = 0
    business_value_score: int = 0
    tags: list[str] = Field(default_factory=list)


class _GeminiDecisionSchema(BaseModel):
    domain: str = "business"
    title: str
    rationale: str = ""
    expected_outcome: str = ""
    confidence_score: int = 7
    review_days: int = 30


class _GeminiEntitySchema(BaseModel):
    entity_type: str = "topic"
    name: str
    domain: str = "personal"
    sentiment: float = 0.0
    energy_impact: int = 0


class _GeminiExtractionSchema(BaseModel):
    overall_sentiment: float = 0.0
    dominant_pillar: str = "mind"
    signals: list[_GeminiSignalSchema] = Field(default_factory=list)
    decisions: list[_GeminiDecisionSchema] = Field(default_factory=list)
    entities: list[_GeminiEntitySchema] = Field(default_factory=list)


async def extract_intelligence(
    text: str,
    *,
    requested_domain: str = "personal",
    pillar_hint: Optional[str] = None,
) -> ExtractionResult:
    """Route to Neon AI Gateway or Gemini when configured; fall back swiftly to local extraction."""
    settings = get_settings()
    provider = settings.ai_provider.lower().strip()

    if provider in {"auto", "neon"} and settings.is_neon_ai_gateway_enabled():
        neon_result = await _extract_via_neon_ai_gateway(
            text,
            requested_domain=requested_domain,
            pillar_hint=pillar_hint,
        )
        if neon_result is not None:
            return neon_result

    if provider == "gemini" and settings.gemini_api_key.strip():
        try:
            from google import genai

            client = genai.Client(api_key=settings.gemini_api_key.strip())
            prompt = (
                "Extract structured JSON from this personal and business journal note. "
                "Classify dominant_pillar as one of mind, body, work_business, finances, "
                "relationships, growth, or story; score overall_sentiment from -1 to 1; "
                "and extract signals, decisions, and entities. Note:\n"
                f"{text}"
            )
            thinking_level = settings.gemini_thinking_level.strip().lower() or "high"
            interaction = await asyncio.to_thread(
                client.interactions.create,
                model=settings.gemini_model.strip() or "gemini-4-carbon",
                input=prompt,
                store=False,
                generation_config={"thinking_level": thinking_level},
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": _GeminiExtractionSchema.model_json_schema(),
                },
            )
            raw_json = getattr(interaction, "output_text", None) or "{}"
            parsed: dict[str, Any] = json.loads(raw_json)
            return _parse_ai_extraction(
                parsed,
                text=text,
                requested_domain=requested_domain,
                pillar_hint=pillar_hint,
            )
        except Exception:
            return extract_local(text, requested_domain=requested_domain, pillar_hint=pillar_hint)
    return extract_local(text, requested_domain=requested_domain, pillar_hint=pillar_hint)
