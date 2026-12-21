"""AI-powered signal, entity, decision extraction, and smart draft suggestion engine.

Leverages Gemini 4 (gemini-4-carbon with configurable thinking_level via the Interactions API)
and Neon AI Gateway when configured, with seamless sub-5ms local NLP fallback.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import importlib.util
import json
import re
import time
from dataclasses import dataclass, field
from typing import Any, Literal, Optional

import httpx
from pydantic import BaseModel, Field

from app.config import get_settings
from app.services.defaults import load_default_pillars
from app.services.pii_proxy import PIIRedactionSession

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

VALID_SIGNAL_TYPES = {
    "win",
    "blocker",
    "idea",
    "market_signal",
    "lesson",
    "finance_event",
    "gratitude",
    "milestone",
    "habit",
}
VALID_DOMAINS = {"personal", "business", "both"}
VALID_ENTITY_TYPES = {"person", "project", "topic", "habit"}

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
STOP_TAG_WORDS = {
    "about", "after", "again", "against", "almost", "already", "always", "another",
    "around", "because", "before", "being", "between", "could", "doing", "during",
    "every", "first", "found", "going", "great", "having", "however", "into", "just",
    "little", "made", "make", "might", "more", "most", "much", "need", "never", "next",
    "other", "over", "really", "right", "should", "since", "some", "something", "still",
    "such", "take", "than", "that", "their", "them", "then", "there", "these", "they",
    "thing", "things", "think", "this", "those", "through", "today", "tomorrow", "under",
    "until", "very", "want", "were", "what", "when", "where", "which", "while", "with",
    "without", "would", "yesterday", "your",
}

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

# Short-lived in-memory cache for live draft suggestions to keep typing responsive
_SUGGEST_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_SUGGEST_CACHE_TTL_SEC = 45.0
_SUGGEST_CACHE_MAX_SIZE = 256

# Longer-lived cache for empty-state card descriptions keyed by user, section, and card title
_CARD_DESC_CACHE: dict[str, tuple[float, str, str]] = {}
_CARD_DESC_CACHE_TTL_SEC = 3600.0
_CARD_DESC_CACHE_MAX_SIZE = 512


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
    provider: str = "local"


class _GeminiSignalSchema(BaseModel):
    pillar: str = Field(description="Exact ID from the user's active Life Themes list.")
    domain: Literal["personal", "business", "both"] = Field(
        description="Whether this signal is personal, business, or both."
    )
    signal_type: Literal[
        "win",
        "blocker",
        "idea",
        "market_signal",
        "lesson",
        "finance_event",
        "gratitude",
        "milestone",
        "habit",
    ] = Field(description="Precise signal category grounded in the entry.")
    title: str = Field(description="Crisp 4 to 12 word synthesis directly reflecting the journal text.")
    detail: str = Field(description="Faithful 1 to 2 sentence summary grounded strictly in the text.")
    sentiment: float = Field(ge=-1.0, le=1.0, description="Sentiment score from -1.0 to 1.0.")
    energy_impact: int = Field(ge=-2, le=2, description="Energy impact from -2 (draining) to +2 (energizing).")
    business_value_score: int = Field(
        ge=0,
        le=5,
        description="Business leverage score: 0 purely personal, 1-2 minor ops, 3 useful pattern, 4 strong win/blocker/idea, 5 major revenue/client/strategic signal.",
    )
    tags: list[str] = Field(
        default_factory=list,
        description="2 to 5 specific lowercase slug tags grounded strictly in the text.",
    )


class _GeminiDecisionSchema(BaseModel):
    domain: Literal["personal", "business", "both"] = "business"
    title: str = Field(description="Specific decision or commitment stated in the text.")
    rationale: str = Field(default="", description="Reasoning stated in the text.")
    expected_outcome: str = Field(default="", description="Expected result or success metric.")
    confidence_score: int = Field(default=7, ge=1, le=10)
    review_days: int = Field(default=30, ge=1, le=365)


class _GeminiEntitySchema(BaseModel):
    entity_type: Literal["person", "project", "topic", "habit"] = "topic"
    name: str = Field(description="Exact person, project, topic, or habit named in the text.")
    domain: Literal["personal", "business", "both"] = "personal"
    sentiment: float = Field(default=0.0, ge=-1.0, le=1.0)
    energy_impact: int = Field(default=0, ge=-2, le=2)


class _GeminiExtractionSchema(BaseModel):
    overall_sentiment: float = Field(default=0.0, ge=-1.0, le=1.0)
    dominant_pillar: str = Field(description="Exact ID from the user's active Life Themes list.")
    signals: list[_GeminiSignalSchema] = Field(
        default_factory=list,
        description="1 to 4 tight, non-overlapping signals directly anchored in the entry text.",
    )
    decisions: list[_GeminiDecisionSchema] = Field(
        default_factory=list,
        description="Only genuine decisions or commitments explicitly present in the entry text.",
    )
    entities: list[_GeminiEntitySchema] = Field(
        default_factory=list,
        description="Only people, projects, topics, or habits explicitly referenced in the entry text.",
    )


class _GeminiSuggestSchema(BaseModel):
    suggested_pillar: Optional[str] = Field(
        default=None,
        description="Exact ID from the user's active Life Themes list that best matches the draft text.",
    )
    pillar_reason: str = Field(
        default="",
        description="Brief 4 to 10 word reason linking the draft text to the chosen Life Theme.",
    )
    tags: list[str] = Field(
        default_factory=list,
        description="2 to 5 concise lowercase hyphenated tags directly derived from the draft text.",
    )
    mentions: list[str] = Field(
        default_factory=list,
        description="Up to 4 person handles referenced in the draft text or clearly relevant from known people.",
    )


class _GeminiCardDescriptionItem(BaseModel):
    id: str = Field(description="Exact card ID supplied in the input.")
    description: str = Field(
        description="Concise 1-sentence description (12 to 22 words) tailored strictly to the card title and section; omit '&' and em-dash."
    )


class _GeminiCardDescriptionsSchema(BaseModel):
    descriptions: list[_GeminiCardDescriptionItem] = Field(
        default_factory=list,
        description="One tailored description per requested empty card.",
    )


class _GeminiCloseoutPulseSchema(BaseModel):
    mood_pm: int = Field(ge=1, le=5)
    focus_pm: int = Field(ge=1, le=5)
    stress_pm: int = Field(ge=1, le=5)
    fulfillment_pm: int = Field(ge=1, le=5)


class _GeminiCloseoutSchema(BaseModel):
    headline: str = Field(description="Concise 1-line chapter headline for the day (max 14 words; no '&' or em-dash).")
    summary: str = Field(description="Brief 1 to 2 sentence synthesis of the day grounded strictly in the entries.")
    completed_outcome_ids: list[str] = Field(
        default_factory=list,
        description="IDs from today's top_outcomes explicitly evidenced as completed in today's entries.",
    )
    suggested_pulse: _GeminiCloseoutPulseSchema
    key_lesson: str = Field(description="One clear takeaway or reflection draft grounded in today's entries.")
    tomorrow_prompt: str = Field(description="One sharp, practical question or focus cue for tomorrow morning.")


def _is_google_genai_installed() -> bool:
    try:
        return importlib.util.find_spec("google.genai") is not None
    except ModuleNotFoundError:
        return False


def get_ai_engine_status() -> dict[str, Any]:
    """Return active AI model routing and SDK readiness without exposing secrets."""
    settings = get_settings()
    provider = settings.ai_provider.strip().lower()
    sdk_installed = _is_google_genai_installed()
    gemini_key = settings.is_gemini_enabled()
    neon_gw = settings.is_neon_ai_gateway_enabled()

    if provider == "local":
        active = "local"
    elif provider == "gemini":
        active = "gemini" if (sdk_installed and gemini_key) else "local"
    elif provider == "neon":
        if neon_gw:
            active = "neon_ai_gateway"
        elif sdk_installed and gemini_key:
            active = "gemini"
        else:
            active = "local"
    else:  # "auto"
        if sdk_installed and gemini_key:
            active = "gemini"
        elif neon_gw:
            active = "neon_ai_gateway"
        else:
            active = "local"

    return {
        "configured_provider": provider,
        "active_provider": active,
        "gemini_sdk_installed": sdk_installed,
        "gemini_key_configured": gemini_key,
        "gemini_model": settings.gemini_model.strip() or "gemini-4-carbon",
        "gemini_transcribe_model": settings.gemini_transcribe_model.strip() or "gemini-transcribe-1",
        "gemini_embedding_model": settings.gemini_embedding_model.strip() or "gemini-embedding-2",
        "gemini_thinking_level": settings.gemini_thinking_level.strip().lower() or "high",
        "gemini_suggest_thinking_level": settings.gemini_suggest_thinking_level.strip().lower() or "low",
        "pii_redaction_proxy": True,
        "neon_ai_gateway_configured": neon_gw,
    }


def _normalize_user_pillars(user_pillars: list[dict[str, Any]] | None) -> list[dict[str, str]]:
    source = user_pillars if user_pillars else load_default_pillars()
    normalized: list[dict[str, str]] = []
    seen: set[str] = set()
    for p in source:
        pid = str(p.get("id", "")).strip()
        name = str(p.get("name", "")).strip()
        if not pid or pid in seen:
            continue
        seen.add(pid)
        normalized.append(
            {
                "id": pid,
                "name": name or pid.replace("_", " ").title(),
                "description": str(p.get("description", "")).strip(),
            }
        )
    if not normalized:
        return [
            {"id": p["id"], "name": p["name"], "description": p.get("description", "")}
            for p in load_default_pillars()
        ]
    return normalized


def _clean_tag_slug(raw: str) -> str:
    cleaned = raw.strip().lstrip("#").lower().replace(" ", "-")
    cleaned = re.sub(r"[^a-z0-9_-]+", "", cleaned)
    cleaned = cleaned.strip("-_")[:30]
    if len(cleaned) < 2 or cleaned in STOP_TAG_WORDS:
        return ""
    return cleaned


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


def _classify_pillar(
    sentence: str,
    default_domain: str,
    pillar_hint: Optional[str],
    user_pillars: list[dict[str, str]] | None = None,
) -> str:
    pillars = _normalize_user_pillars(user_pillars)
    valid_ids = {p["id"] for p in pillars}
    if pillar_hint and pillar_hint.strip():
        hint = pillar_hint.strip()
        if hint in valid_ids or not user_pillars:
            return hint

    low = sentence.lower()
    scores: dict[str, int] = {}

    # Score against built-in keywords for matching IDs AND against custom Life Theme names/descriptions
    for p in pillars:
        pid = p["id"]
        score = 0
        if pid in PILLAR_KEYWORDS:
            score += sum(2 for kw in PILLAR_KEYWORDS[pid] if kw in low)
        name_low = p["name"].lower()
        if name_low and len(name_low) >= 3 and name_low in low:
            score += 5
        for token in re.findall(r"[a-z]{3,}", f"{p['name']} {p['description']}".lower()):
            if token not in STOP_TAG_WORDS and re.search(rf"\b{re.escape(token)}\b", low):
                score += 2
        if score > 0:
            scores[pid] = score

    if scores:
        return max(scores.items(), key=lambda item: item[1])[0]

    fallback_biz = "work_business" if "work_business" in valid_ids else pillars[0]["id"]
    fallback_pers = "mind" if "mind" in valid_ids else pillars[0]["id"]
    return fallback_biz if default_domain == "business" else fallback_pers


def _classify_domain(sentence: str, pillar: str, requested_domain: str) -> str:
    low = sentence.lower()
    biz_hits = sum(1 for kw in PILLAR_KEYWORDS["work_business"] if kw in low)
    fin_hits = sum(1 for kw in PILLAR_KEYWORDS["finances"] if kw in low)
    personal_hits = sum(1 for kw in (PILLAR_KEYWORDS["body"] | PILLAR_KEYWORDS["mind"]) if kw in low)
    if pillar == "work_business" or biz_hits >= 2:
        return "both" if personal_hits >= 2 else "business"
    if pillar == "finances" and (biz_hits > 0 or fin_hits > 0):
        return "both" if requested_domain == "personal" else "business"
    return requested_domain if requested_domain in VALID_DOMAINS else "personal"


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


def _token_similarity(a: str, b: str) -> float:
    ta = {w for w in re.findall(r"[a-z0-9]{3,}", a.lower()) if w not in STOP_TAG_WORDS}
    tb = {w for w in re.findall(r"[a-z0-9]{3,}", b.lower()) if w not in STOP_TAG_WORDS}
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / max(1, len(ta | tb))


def _resolve_valid_pillar(candidate: str | None, pillars: list[dict[str, str]], fallback: str) -> str:
    if not candidate:
        return fallback
    raw = candidate.strip()
    by_id = {p["id"]: p["id"] for p in pillars}
    if raw in by_id:
        return raw
    low = raw.lower()
    for p in pillars:
        if p["id"].lower() == low or p["name"].lower() == low:
            return p["id"]
    for p in pillars:
        if low in p["name"].lower() or p["name"].lower() in low:
            return p["id"]
    return fallback


def _tighten_extraction_result(
    result: ExtractionResult,
    *,
    text: str,
    requested_domain: str,
    pillar_hint: Optional[str],
    user_pillars: list[dict[str, Any]] | None,
) -> ExtractionResult:
    """Validate, deduplicate, and strictly align extracted signals with user Life Themes and text."""
    pillars = _normalize_user_pillars(user_pillars)
    explicit_hint = pillar_hint.strip() if (pillar_hint and pillar_hint.strip()) else None
    fallback_pillar = (
        _resolve_valid_pillar(explicit_hint, pillars, pillars[0]["id"])
        if explicit_hint
        else _classify_pillar(text, requested_domain, None, pillars)
    )
    explicit_tags = [_clean_tag_slug(t) for t in TAG_RE.findall(text)]
    explicit_tags = [t for t in explicit_tags if t]

    tightened_signals: list[ExtractedSignal] = []
    for sig in result.signals:
        title = " ".join(sig.title.split()).strip(" .;-")[:110]
        detail = " ".join(sig.detail.split()).strip()[:500]
        if not title:
            continue
        if any(_token_similarity(title, existing.title) >= 0.72 for existing in tightened_signals):
            continue

        resolved_pillar = (
            _resolve_valid_pillar(explicit_hint, pillars, fallback_pillar)
            if explicit_hint
            else _resolve_valid_pillar(sig.pillar, pillars, fallback_pillar)
        )
        sig_domain = sig.domain if sig.domain in VALID_DOMAINS else requested_domain
        sig_type = sig.signal_type if sig.signal_type in VALID_SIGNAL_TYPES else _classify_signal_type(detail or title)
        sentiment = round(max(-1.0, min(1.0, float(sig.sentiment))), 3)
        energy = max(-2, min(2, int(sig.energy_impact)))
        biz_val = max(0, min(5, int(sig.business_value_score)))
        if sig_domain == "personal" and biz_val > 1:
            biz_val = 1 if sig_type in {"blocker", "habit"} else 0

        cleaned_tags: list[str] = []
        for raw_t in list(explicit_tags) + list(sig.tags or []):
            slug = _clean_tag_slug(str(raw_t))
            if slug and slug not in cleaned_tags:
                cleaned_tags.append(slug)
        if not cleaned_tags:
            cleaned_tags = [t for t in (_clean_tag_slug(resolved_pillar), _clean_tag_slug(sig_type)) if t]

        tightened_signals.append(
            ExtractedSignal(
                pillar=resolved_pillar,
                domain=sig_domain,
                signal_type=sig_type,
                title=title,
                detail=detail or title,
                sentiment=sentiment,
                energy_impact=energy,
                business_value_score=biz_val,
                tags=cleaned_tags[:5],
            )
        )
        if len(tightened_signals) >= 4:
            break

    if not tightened_signals:
        local_fallback = extract_local(
            text,
            requested_domain=requested_domain,
            pillar_hint=pillar_hint,
            user_pillars=user_pillars,
        )
        tightened_signals = local_fallback.signals[:4]

    pillar_counts: dict[str, int] = {}
    for s in tightened_signals:
        pillar_counts[s.pillar] = pillar_counts.get(s.pillar, 0) + 1
    dominant = (
        _resolve_valid_pillar(explicit_hint, pillars, fallback_pillar)
        if explicit_hint
        else _resolve_valid_pillar(
            result.dominant_pillar,
            pillars,
            max(pillar_counts.items(), key=lambda item: item[1])[0] if pillar_counts else fallback_pillar,
        )
    )

    seen_decisions: set[str] = set()
    tightened_decisions: list[ExtractedDecision] = []
    for dec in result.decisions:
        d_title = " ".join(dec.title.split()).strip(" .")[:220]
        if len(d_title) < 6 or d_title.lower() in seen_decisions:
            continue
        seen_decisions.add(d_title.lower())
        tightened_decisions.append(
            ExtractedDecision(
                domain=dec.domain if dec.domain in VALID_DOMAINS else requested_domain,
                title=d_title,
                rationale=" ".join((dec.rationale or "").split())[:400],
                expected_outcome=" ".join((dec.expected_outcome or "Review progress on scheduled date.").split())[:300],
                confidence_score=max(1, min(10, int(dec.confidence_score))),
                review_days=max(1, min(365, int(dec.review_days))),
            )
        )
        if len(tightened_decisions) >= 3:
            break

    seen_entities: set[tuple[str, str]] = set()
    tightened_entities: list[ExtractedEntity] = []
    for ent in result.entities:
        etype = ent.entity_type if ent.entity_type in VALID_ENTITY_TYPES else "topic"
        ename = " ".join(ent.name.split()).strip()[:120]
        norm = ename.lower()
        if len(norm) < 2 or ename in STOP_NAMES or (etype, norm) in seen_entities:
            continue
        seen_entities.add((etype, norm))
        tightened_entities.append(
            ExtractedEntity(
                entity_type=etype,
                name=ename,
                domain=ent.domain if ent.domain in VALID_DOMAINS else requested_domain,
                sentiment=round(max(-1.0, min(1.0, float(ent.sentiment))), 3),
                energy_impact=max(-2, min(2, int(ent.energy_impact))),
            )
        )
        if len(tightened_entities) >= 8:
            break

    overall_sentiment = round(max(-1.0, min(1.0, float(result.overall_sentiment))), 3)
    return ExtractionResult(
        overall_sentiment=overall_sentiment,
        dominant_pillar=dominant,
        signals=tightened_signals,
        decisions=tightened_decisions,
        entities=tightened_entities,
        provider=result.provider,
    )


def _derive_text_tags(text: str, limit: int = 4) -> list[str]:
    """Derive clean topical tag slugs directly from the entry text."""
    low = text.lower()
    tags: list[str] = []
    for tag_name, keywords in TAG_SUGGESTION_MAP:
        if any(kw in low for kw in keywords):
            tags.append(tag_name)
    if len(tags) < limit:
        words = re.findall(r"\b[a-z]{4,18}\b", low)
        counts: dict[str, int] = {}
        for w in words:
            if w not in STOP_TAG_WORDS and w not in POSITIVE_WORDS and w not in NEGATIVE_WORDS:
                counts[w] = counts.get(w, 0) + 1
        for word, _ in sorted(counts.items(), key=lambda kv: (-kv[1], -len(kv[0]))):
            slug = _clean_tag_slug(word)
            if slug and slug not in tags:
                tags.append(slug)
            if len(tags) >= limit:
                break
    return tags[:limit]


def extract_local(
    text: str,
    *,
    requested_domain: str = "personal",
    pillar_hint: Optional[str] = None,
    user_pillars: list[dict[str, Any]] | None = None,
) -> ExtractionResult:
    """Fast local extraction turning free-form prose into structured analytics records."""
    pillars = _normalize_user_pillars(user_pillars)
    cleaned = text.strip()
    if not cleaned:
        fallback = _classify_pillar("", requested_domain, pillar_hint, pillars)
        return ExtractionResult(overall_sentiment=0.0, dominant_pillar=fallback, provider="local")

    overall_sentiment, overall_energy = _score_sentiment(cleaned)
    raw_sentences = [s.strip() for s in re.split(r"(?<=[.!?\n])\s+", cleaned) if len(s.strip()) >= 8]
    if not raw_sentences:
        raw_sentences = [cleaned]

    explicit_tags = [_clean_tag_slug(t) for t in TAG_RE.findall(cleaned)]
    explicit_tags = [t for t in explicit_tags if t]
    signals: list[ExtractedSignal] = []
    pillar_counts: dict[str, int] = {}

    for sentence in raw_sentences[:5]:
        pillar = _classify_pillar(sentence, requested_domain, pillar_hint, pillars)
        domain = _classify_domain(sentence, pillar, requested_domain)
        sig_type = _classify_signal_type(sentence)
        sent, energy = _score_sentiment(sentence)
        biz_score = _business_value(domain, sig_type, sent)
        title = re.sub(r"\s+", " ", sentence).strip(" .;-")[:110]
        if any(_token_similarity(title, s.title) >= 0.72 for s in signals):
            continue
        derived = _derive_text_tags(sentence, limit=3)
        tags = list(dict.fromkeys(explicit_tags + derived))[:5]
        if not tags:
            tags = [t for t in (_clean_tag_slug(pillar), _clean_tag_slug(sig_type)) if t]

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
        if len(signals) >= 4:
            break

    dominant_pillar = (
        max(pillar_counts.items(), key=lambda item: item[1])[0]
        if pillar_counts
        else _classify_pillar(cleaned, requested_domain, pillar_hint, pillars)
    )

    decisions: list[ExtractedDecision] = []
    for pattern in DECISION_PATTERNS:
        for match in pattern.findall(cleaned):
            decision_title = match.strip().rstrip(" .")
            if len(decision_title) >= 8:
                dec_pillar = _classify_pillar(decision_title, requested_domain, pillar_hint, pillars)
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
        provider="local",
    )


def suggest_for_draft(
    text: str,
    *,
    requested_domain: str = "personal",
    known_people: list[tuple[str, str]] | None = None,
    known_topics: list[str] | None = None,
    user_pillars: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Generate swift local #tag, @mention, and Life Theme suggestions for an unsaved draft."""
    pillars = _normalize_user_pillars(user_pillars)
    cleaned = text.strip()
    low = cleaned.lower()
    existing_tags = {t.lower() for t in TAG_RE.findall(cleaned)}
    existing_mentions = {m.lower() for m in MENTION_RE.findall(cleaned)}

    suggested_tags: list[str] = []

    def _push_tag(tag: str) -> None:
        slug = _clean_tag_slug(tag)
        if slug and slug not in existing_tags and slug not in suggested_tags:
            suggested_tags.append(slug)

    if cleaned:
        for tag_name, keywords in TAG_SUGGESTION_MAP:
            if any(kw in low for kw in keywords):
                _push_tag(tag_name)

        for topic in known_topics or []:
            slug = topic.strip().lower().replace(" ", "-")
            words = [w for w in re.split(r"[\s_-]+", topic.lower()) if len(w) >= 3]
            if words and any(w in low for w in words):
                _push_tag(slug)

        if len(suggested_tags) < 3:
            for derived in _derive_text_tags(cleaned, limit=4):
                _push_tag(derived)

    suggested_mentions: list[str] = []

    def _push_mention(name: str) -> None:
        handle = name.strip().lstrip("@").split()[0]
        handle_clean = re.sub(r"[^A-Za-z0-9_-]+", "", handle)
        if not handle_clean or handle_clean in STOP_NAMES:
            return
        if handle_clean.lower() not in existing_mentions and handle_clean.lower() not in {
            m.lower() for m in suggested_mentions
        }:
            suggested_mentions.append(handle_clean)

    if cleaned:
        for person in WITH_PERSON_RE.findall(cleaned):
            _push_mention(person)

    for person_name, _person_domain in known_people or []:
        first = person_name.strip().split()[0]
        if first and len(first) >= 2 and re.search(rf"\b{re.escape(first)}\b", cleaned, re.IGNORECASE):
            _push_mention(first)

    for person_name, person_domain in known_people or []:
        if len(suggested_mentions) >= 4:
            break
        if requested_domain == "both" or person_domain in {requested_domain, "both"}:
            _push_mention(person_name)

    suggested_pillar = _classify_pillar(cleaned, requested_domain, None, pillars) if len(cleaned) >= 10 else None
    return {
        "tags": suggested_tags[:5],
        "mentions": suggested_mentions[:4],
        "suggested_pillar": suggested_pillar,
        "pillar_reason": "",
        "source": "local",
        "model": "local-nlp",
    }


def _parse_ai_extraction(
    parsed: dict[str, Any],
    *,
    text: str,
    requested_domain: str,
    pillar_hint: Optional[str],
    provider_name: str,
    user_pillars: list[dict[str, Any]] | None = None,
) -> ExtractionResult:
    raw_result = ExtractionResult(
        overall_sentiment=float(parsed.get("overall_sentiment", 0.0)),
        dominant_pillar=str(parsed.get("dominant_pillar", pillar_hint or "mind")),
        signals=[
            ExtractedSignal(
                pillar=str(s.get("pillar", pillar_hint or "mind")),
                domain=str(s.get("domain", requested_domain)),
                signal_type=str(s.get("signal_type", "lesson")),
                title=str(s.get("title", "")),
                detail=str(s.get("detail", "")),
                sentiment=float(s.get("sentiment", 0.0)),
                energy_impact=int(s.get("energy_impact", 0)),
                business_value_score=int(s.get("business_value_score", 0)),
                tags=[str(t) for t in s.get("tags", [])][:6],
            )
            for s in parsed.get("signals", [])
            if isinstance(s, dict)
        ],
        decisions=[
            ExtractedDecision(
                domain=str(d.get("domain", requested_domain)),
                title=str(d.get("title", "")),
                rationale=str(d.get("rationale", "")),
                expected_outcome=str(d.get("expected_outcome", "")),
                confidence_score=int(d.get("confidence_score", 7)),
                review_days=int(d.get("review_days", 30)),
            )
            for d in parsed.get("decisions", [])
            if isinstance(d, dict) and d.get("title")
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
            if isinstance(e, dict) and e.get("name")
        ],
        provider=provider_name,
    )
    return _tighten_extraction_result(
        raw_result,
        text=text,
        requested_domain=requested_domain,
        pillar_hint=pillar_hint,
        user_pillars=user_pillars,
    )


def _format_pillars_for_prompt(pillars: list[dict[str, str]]) -> str:
    lines = []
    for p in pillars:
        desc = f" ({p['description']})" if p["description"] else ""
        lines.append(f"- {p['id']}: {p['name']}{desc}")
    return "\n".join(lines)


def _build_extraction_system_instruction() -> str:
    return (
        "You are an executive intelligence and personal reflection analyst for Life Pause Journal. "
        "Reason deeply about the user's journal note before emitting JSON. "
        "Every extracted signal, decision, entity, and tag MUST stay strictly grounded in what the user wrote. "
        "Never invent facts, names, metrics, or events not present in the note. "
        "Keep signals tight and high-signal: extract 1 to 4 distinct, non-overlapping signals; "
        "write crisp 4 to 12 word titles that synthesize the real point instead of copying raw fragments; "
        "write faithful 1 to 2 sentence details preserving the user's exact nuance; "
        "assign pillar strictly from the provided Life Themes IDs; "
        "assign specific lowercase topical tags derived from the text; "
        "extract decisions only when a real commitment, choice, or experiment is stated."
    )


def _build_extraction_prompt(
    text: str,
    *,
    requested_domain: str,
    pillar_hint: Optional[str],
    pillars: list[dict[str, str]],
) -> str:
    hint_line = (
        f"User-selected Life Theme hint (honor this as primary pillar): {pillar_hint.strip()}\n"
        if pillar_hint and pillar_hint.strip()
        else "User-selected Life Theme hint: none (infer the closest Life Theme ID from the text)\n"
    )
    return (
        f"Requested domain context: {requested_domain}\n"
        f"{hint_line}"
        f"Active Life Themes (use exact IDs only):\n{_format_pillars_for_prompt(pillars)}\n\n"
        f"Journal Entry:\n{text}"
    )


def _build_suggest_system_instruction() -> str:
    return (
        "You generate real-time smart metadata suggestions for an unsaved journal draft. "
        "Base every suggestion strictly on the provided draft text and the user's active Life Themes. "
        "Choose the single best matching Life Theme ID from the provided list; "
        "suggest 2 to 5 concise lowercase hyphenated topical tags directly reflecting the draft's concepts "
        "(never repeat tags already written in the draft); "
        "suggest up to 4 person handles only when clearly referenced in the draft or directly relevant from known people."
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


async def _extract_via_gemini(
    text: str,
    *,
    requested_domain: str,
    pillar_hint: Optional[str],
    user_pillars: list[dict[str, Any]] | None,
) -> ExtractionResult | None:
    """Call Gemini Interactions API with high-level thinking, PII redaction proxy, and strict JSON schema."""
    settings = get_settings()
    api_key = settings.resolved_gemini_api_key()
    if not api_key or not _is_google_genai_installed():
        return None

    pillars = _normalize_user_pillars(user_pillars)
    pii = PIIRedactionSession()
    masked_text = pii.mask(text)
    prompt = _build_extraction_prompt(
        masked_text,
        requested_domain=requested_domain,
        pillar_hint=pillar_hint,
        pillars=pillars,
    )
    model_name = settings.gemini_model.strip() or "gemini-4-carbon"
    thinking_level = settings.gemini_thinking_level.strip().lower() or "high"

    try:
        from google import genai

        client = genai.Client(api_key=api_key)
        interaction = await asyncio.to_thread(
            client.interactions.create,
            model=model_name,
            system_instruction=_build_extraction_system_instruction(),
            input=prompt,
            store=False,
            timeout=20.0,
            generation_config={"thinking_level": thinking_level},
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": _GeminiExtractionSchema.model_json_schema(),
            },
        )
        raw_json = getattr(interaction, "output_text", None) or "{}"
        validated = _GeminiExtractionSchema.model_validate_json(raw_json)
        restored_payload = pii.restore_obj(validated.model_dump())
        return _parse_ai_extraction(
            restored_payload,
            text=text,
            requested_domain=requested_domain,
            pillar_hint=pillar_hint,
            provider_name=f"gemini:{model_name}",
            user_pillars=pillars,
        )
    except Exception:
        return None


_NEON_GATEWAY_COOLDOWN_UNTIL: float = 0.0


async def _extract_via_neon_ai_gateway(
    text: str,
    *,
    requested_domain: str,
    pillar_hint: Optional[str],
    user_pillars: list[dict[str, Any]] | None,
) -> ExtractionResult | None:
    """Call Neon AI Gateway OpenAI-compatible Chat Completions endpoint with PII redaction proxy."""
    global _NEON_GATEWAY_COOLDOWN_UNTIL
    settings = get_settings()
    if not settings.is_neon_ai_gateway_enabled():
        return None
    if time.monotonic() < _NEON_GATEWAY_COOLDOWN_UNTIL:
        return None

    pillars = _normalize_user_pillars(user_pillars)
    pii = PIIRedactionSession()
    masked_text = pii.mask(text)
    base = settings.neon_ai_gateway_base_url.strip().rstrip("/")
    token = settings.neon_ai_gateway_token.strip()
    prompt = _build_extraction_prompt(
        masked_text,
        requested_domain=requested_domain,
        pillar_hint=pillar_hint,
        pillars=pillars,
    )

    try:
        async with httpx.AsyncClient(timeout=3.5) as client:
            res = await client.post(
                f"{base}/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.neon_ai_gateway_model,
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                _build_extraction_system_instruction()
                                + " Return compact valid JSON with keys: overall_sentiment, dominant_pillar, "
                                "signals, decisions, entities."
                            ),
                        },
                        {"role": "user", "content": prompt},
                    ],
                    "response_format": {"type": "json_object"},
                },
            )
            if res.status_code in {401, 402, 403}:
                _NEON_GATEWAY_COOLDOWN_UNTIL = time.monotonic() + 300.0
                return None
            if res.status_code != 200:
                return None
            data = res.json()
            content = data["choices"][0]["message"]["content"]
            parsed = pii.restore_obj(json.loads(content or "{}"))
            return _parse_ai_extraction(
                parsed,
                text=text,
                requested_domain=requested_domain,
                pillar_hint=pillar_hint,
                provider_name="neon_ai_gateway",
                user_pillars=pillars,
            )
    except Exception:
        return None


async def extract_intelligence(
    text: str,
    *,
    requested_domain: str = "personal",
    pillar_hint: Optional[str] = None,
    user_pillars: list[dict[str, Any]] | None = None,
    allow_external_ai: bool = True,
) -> ExtractionResult:
    """Route to Gemini 4 (high thinking) or Neon AI Gateway; fall back swiftly to local extraction."""
    if not allow_external_ai:
        return extract_local(
            text,
            requested_domain=requested_domain,
            pillar_hint=pillar_hint,
            user_pillars=user_pillars,
        )
    settings = get_settings()
    provider = settings.ai_provider.lower().strip()

    if provider == "gemini":
        gem = await _extract_via_gemini(
            text,
            requested_domain=requested_domain,
            pillar_hint=pillar_hint,
            user_pillars=user_pillars,
        )
        if gem is not None:
            return gem
    elif provider == "neon":
        neon_res = await _extract_via_neon_ai_gateway(
            text,
            requested_domain=requested_domain,
            pillar_hint=pillar_hint,
            user_pillars=user_pillars,
        )
        if neon_res is not None:
            return neon_res
        gem = await _extract_via_gemini(
            text,
            requested_domain=requested_domain,
            pillar_hint=pillar_hint,
            user_pillars=user_pillars,
        )
        if gem is not None:
            return gem
    elif provider == "auto":
        # Prefer direct Gemini when GEMINI_API_KEY is configured, otherwise try Neon AI Gateway
        if settings.is_gemini_enabled():
            gem = await _extract_via_gemini(
                text,
                requested_domain=requested_domain,
                pillar_hint=pillar_hint,
                user_pillars=user_pillars,
            )
            if gem is not None:
                return gem
        if settings.is_neon_ai_gateway_enabled():
            neon_res = await _extract_via_neon_ai_gateway(
                text,
                requested_domain=requested_domain,
                pillar_hint=pillar_hint,
                user_pillars=user_pillars,
            )
            if neon_res is not None:
                return neon_res

    return _tighten_extraction_result(
        extract_local(
            text,
            requested_domain=requested_domain,
            pillar_hint=pillar_hint,
            user_pillars=user_pillars,
        ),
        text=text,
        requested_domain=requested_domain,
        pillar_hint=pillar_hint,
        user_pillars=user_pillars,
    )


def _normalize_ai_suggestions(
    raw: dict[str, Any],
    *,
    text: str,
    pillars: list[dict[str, str]],
    source: str,
    model: str,
) -> dict[str, Any]:
    existing_tags = {t.lower() for t in TAG_RE.findall(text)}
    existing_mentions = {m.lower() for m in MENTION_RE.findall(text)}

    tags: list[str] = []
    for item in raw.get("tags") or []:
        slug = _clean_tag_slug(str(item))
        if slug and slug not in existing_tags and slug not in tags:
            tags.append(slug)

    mentions: list[str] = []
    for item in raw.get("mentions") or []:
        handle = re.sub(r"[^A-Za-z0-9_-]+", "", str(item).strip().lstrip("@").split()[0] if str(item).strip() else "")
        if not handle or handle in STOP_NAMES:
            continue
        if handle.lower() not in existing_mentions and handle.lower() not in {m.lower() for m in mentions}:
            mentions.append(handle)

    valid_ids = {p["id"] for p in pillars}
    cand_pillar = str(raw.get("suggested_pillar") or "").strip()
    suggested_pillar = (
        _resolve_valid_pillar(cand_pillar, pillars, "") if cand_pillar else ""
    )
    if suggested_pillar not in valid_ids:
        suggested_pillar = None

    reason = " ".join(str(raw.get("pillar_reason") or "").split()).strip()[:100]
    return {
        "tags": tags[:5],
        "mentions": mentions[:4],
        "suggested_pillar": suggested_pillar,
        "pillar_reason": reason,
        "source": source,
        "model": model,
    }


async def _suggest_via_gemini(
    text: str,
    *,
    requested_domain: str,
    pillars: list[dict[str, str]],
    known_people: list[tuple[str, str]] | None,
    known_topics: list[str] | None,
) -> dict[str, Any] | None:
    settings = get_settings()
    api_key = settings.resolved_gemini_api_key()
    if not api_key or not _is_google_genai_installed():
        return None

    model_name = settings.gemini_model.strip() or "gemini-4-carbon"
    suggest_thinking = settings.gemini_suggest_thinking_level.strip().lower() or "low"
    pii = PIIRedactionSession()
    masked_text = pii.mask(text)
    people_str = ", ".join(p[0] for p in (known_people or [])[:10] if p[0]) or "none"
    topics_str = ", ".join(t for t in (known_topics or [])[:12] if t) or "none"
    prompt = (
        f"Domain selected: {requested_domain}\n"
        f"Active Life Themes (choose suggested_pillar strictly from these exact IDs):\n"
        f"{_format_pillars_for_prompt(pillars)}\n"
        f"User's known people: {people_str}\n"
        f"User's historical topics: {topics_str}\n\n"
        f"Unsaved Draft Text:\n{masked_text}"
    )

    try:
        from google import genai

        client = genai.Client(api_key=api_key)
        interaction = await asyncio.to_thread(
            client.interactions.create,
            model=model_name,
            system_instruction=_build_suggest_system_instruction(),
            input=prompt,
            store=False,
            timeout=15.0,
            generation_config={"thinking_level": suggest_thinking},
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": _GeminiSuggestSchema.model_json_schema(),
            },
        )
        raw_json = getattr(interaction, "output_text", None) or "{}"
        validated = _GeminiSuggestSchema.model_validate_json(raw_json)
        restored = pii.restore_obj(validated.model_dump())
        return _normalize_ai_suggestions(
            restored,
            text=text,
            pillars=pillars,
            source="gemini",
            model=model_name,
        )
    except Exception:
        return None


async def _suggest_via_neon_ai_gateway(
    text: str,
    *,
    requested_domain: str,
    pillars: list[dict[str, str]],
    known_people: list[tuple[str, str]] | None,
    known_topics: list[str] | None,
) -> dict[str, Any] | None:
    settings = get_settings()
    if not settings.is_neon_ai_gateway_enabled():
        return None

    base = settings.neon_ai_gateway_base_url.strip().rstrip("/")
    token = settings.neon_ai_gateway_token.strip()
    pii = PIIRedactionSession()
    masked_text = pii.mask(text)
    people_str = ", ".join(p[0] for p in (known_people or [])[:10] if p[0]) or "none"
    topics_str = ", ".join(t for t in (known_topics or [])[:12] if t) or "none"
    prompt = (
        f"Domain selected: {requested_domain}\n"
        f"Active Life Themes (exact IDs only):\n{_format_pillars_for_prompt(pillars)}\n"
        f"Known people: {people_str}\nKnown topics: {topics_str}\n\n"
        f"Unsaved Draft Text:\n{masked_text}"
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
                        {
                            "role": "system",
                            "content": (
                                _build_suggest_system_instruction()
                                + " Return valid JSON with keys: suggested_pillar, pillar_reason, tags, mentions."
                            ),
                        },
                        {"role": "user", "content": prompt},
                    ],
                    "response_format": {"type": "json_object"},
                },
            )
            if res.status_code != 200:
                return None
            content = res.json()["choices"][0]["message"]["content"]
            parsed = pii.restore_obj(json.loads(content or "{}"))
            return _normalize_ai_suggestions(
                parsed,
                text=text,
                pillars=pillars,
                source="neon_ai_gateway",
                model=settings.neon_ai_gateway_model,
            )
    except Exception:
        return None


async def suggest_for_draft_ai(
    text: str,
    *,
    requested_domain: str = "personal",
    known_people: list[tuple[str, str]] | None = None,
    known_topics: list[str] | None = None,
    user_pillars: list[dict[str, Any]] | None = None,
    user_id: str = "",
    allow_external_ai: bool = True,
) -> dict[str, Any]:
    """Generate AI-powered Life Theme, #tag, and @mention suggestions with caching and local fallback."""
    pillars = _normalize_user_pillars(user_pillars)
    cleaned = text.strip()
    if len(cleaned) < 12 or not allow_external_ai:
        return suggest_for_draft(
            cleaned,
            requested_domain=requested_domain,
            known_people=known_people,
            known_topics=known_topics,
            user_pillars=pillars,
        )

    settings = get_settings()
    provider = settings.ai_provider.lower().strip()
    pillar_sig = ",".join(p["id"] for p in pillars)
    cache_key = hashlib.sha256(
        f"{user_id}|{provider}|{requested_domain}|{pillar_sig}|{cleaned}".encode("utf-8")
    ).hexdigest()

    now = time.monotonic()
    cached = _SUGGEST_CACHE.get(cache_key)
    if cached and (now - cached[0]) <= _SUGGEST_CACHE_TTL_SEC:
        return dict(cached[1])

    ai_result: dict[str, Any] | None = None
    if provider == "gemini":
        ai_result = await _suggest_via_gemini(
            cleaned,
            requested_domain=requested_domain,
            pillars=pillars,
            known_people=known_people,
            known_topics=known_topics,
        )
    elif provider == "neon":
        ai_result = await _suggest_via_neon_ai_gateway(
            cleaned,
            requested_domain=requested_domain,
            pillars=pillars,
            known_people=known_people,
            known_topics=known_topics,
        )
        if ai_result is None and settings.is_gemini_enabled():
            ai_result = await _suggest_via_gemini(
                cleaned,
                requested_domain=requested_domain,
                pillars=pillars,
                known_people=known_people,
                known_topics=known_topics,
            )
    elif provider == "auto":
        if settings.is_gemini_enabled():
            ai_result = await _suggest_via_gemini(
                cleaned,
                requested_domain=requested_domain,
                pillars=pillars,
                known_people=known_people,
                known_topics=known_topics,
            )
        elif settings.is_neon_ai_gateway_enabled():
            ai_result = await _suggest_via_neon_ai_gateway(
                cleaned,
                requested_domain=requested_domain,
                pillars=pillars,
                known_people=known_people,
                known_topics=known_topics,
            )

    if ai_result is None:
        return suggest_for_draft(
            cleaned,
            requested_domain=requested_domain,
            known_people=known_people,
            known_topics=known_topics,
            user_pillars=pillars,
        )

    # Merge any explicitly named known people from local detection if AI left mention slots open
    local_base = suggest_for_draft(
        cleaned,
        requested_domain=requested_domain,
        known_people=known_people,
        known_topics=known_topics,
        user_pillars=pillars,
    )
    if not ai_result.get("suggested_pillar") and local_base.get("suggested_pillar"):
        ai_result["suggested_pillar"] = local_base["suggested_pillar"]
    if not ai_result.get("tags") and local_base.get("tags"):
        ai_result["tags"] = local_base["tags"]

    if len(_SUGGEST_CACHE) >= _SUGGEST_CACHE_MAX_SIZE:
        _SUGGEST_CACHE.clear()
    _SUGGEST_CACHE[cache_key] = (now, dict(ai_result))
    return ai_result


def _clean_card_sentence(raw: str) -> str:
    cleaned = " ".join(raw.split()).replace("&", "and").replace("—", ";").replace("–", "-")
    cleaned = cleaned.strip().strip('"').strip("'")
    if len(cleaned) > 170:
        cleaned = cleaned[:167].rstrip(" ,;.") + "."
    return cleaned


def _local_card_description(section: str, title: str, context: str = "") -> str:
    t = title.strip()
    if section == "journal":
        if context.strip():
            return _clean_card_sentence(context)
        return _clean_card_sentence(
            f"Document reflections, milestones, and practical notes for {t} to build a living reference archive."
        )
    if section == "analytics":
        return _clean_card_sentence(
            f"Log daily entries to unlock live {t} visuals, patterns, and trend insights in this window."
        )
    return _clean_card_sentence(
        f"Capture business entries to populate {t} with structured signals, priorities, and executive clarity."
    )


def _build_card_desc_system_instruction() -> str:
    return (
        "You write crisp, minimalist, professional-grade empty-state card descriptions for Life Pause Journal. "
        "For each card title, write exactly one clear sentence (12 to 22 words) explaining what the user can "
        "capture or discover inside that card once entries arrive. "
        "Match the card's exact title and workspace section (journal, analytics, or business). "
        "Never use '&' or em-dash; use 'and' or ';' instead."
    )


async def generate_card_descriptions_ai(
    *,
    section: str,
    cards: list[dict[str, str]],
    business_role: str = "Builder and Strategist",
    user_id: str = "",
    allow_external_ai: bool = True,
) -> dict[str, Any]:
    """Generate tailored empty-state card descriptions per card title using Gemini with caching."""
    now = time.monotonic()
    resolved: dict[str, str] = {}
    missing_cards: list[dict[str, str]] = []
    used_source = "local"

    for card in cards:
        cid = str(card.get("id", "")).strip()
        title = str(card.get("title", "")).strip()
        context = str(card.get("context", "")).strip()
        if not cid or not title:
            continue
        cache_key = hashlib.sha256(
            f"{user_id}|{section}|{cid}|{title.lower()}|{business_role.lower()}|{allow_external_ai}".encode("utf-8")
        ).hexdigest()
        hit = _CARD_DESC_CACHE.get(cache_key)
        if hit and (now - hit[0]) <= _CARD_DESC_CACHE_TTL_SEC:
            resolved[cid] = hit[1]
            if hit[2] != "local":
                used_source = hit[2]
        else:
            missing_cards.append({"id": cid, "title": title, "context": context, "_cache_key": cache_key})

    settings = get_settings()
    model_name = settings.gemini_model.strip() or "gemini-4-carbon"
    provider = settings.ai_provider.strip().lower()

    if allow_external_ai and missing_cards and provider != "local":
        card_lines = "\n".join(
            f"- id={c['id']} ; title={c['title']}" + (f" ; context={c['context']}" if c["context"] else "")
            for c in missing_cards
        )
        prompt = (
            f"Workspace section: {section}\n"
            f"User role: {business_role}\n"
            f"Cards needing empty-state descriptions:\n{card_lines}"
        )

        generated_map: dict[str, str] = {}
        ai_source = ""

        # 1. Try Gemini Interactions API when key is configured
        if provider in {"auto", "gemini"} and settings.is_gemini_enabled() and _is_google_genai_installed():
            try:
                from google import genai

                client = genai.Client(api_key=settings.resolved_gemini_api_key())
                thinking = settings.gemini_suggest_thinking_level.strip().lower() or "low"
                interaction = await asyncio.to_thread(
                    client.interactions.create,
                    model=model_name,
                    system_instruction=_build_card_desc_system_instruction(),
                    input=prompt,
                    store=False,
                    timeout=18.0,
                    generation_config={"thinking_level": thinking},
                    response_format={
                        "type": "text",
                        "mime_type": "application/json",
                        "schema": _GeminiCardDescriptionsSchema.model_json_schema(),
                    },
                )
                raw_json = getattr(interaction, "output_text", None) or "{}"
                parsed = _GeminiCardDescriptionsSchema.model_validate_json(raw_json)
                for item in parsed.descriptions:
                    cleaned = _clean_card_sentence(item.description)
                    if item.id and cleaned:
                        generated_map[item.id] = cleaned
                if generated_map:
                    ai_source = "gemini"
            except Exception:
                generated_map = {}

        # 2. Try Neon AI Gateway if Gemini did not produce results and gateway is enabled
        if not generated_map and provider in {"auto", "neon"} and settings.is_neon_ai_gateway_enabled():
            try:
                base = settings.neon_ai_gateway_base_url.strip().rstrip("/")
                token = settings.neon_ai_gateway_token.strip()
                async with httpx.AsyncClient(timeout=8.0) as client:
                    res = await client.post(
                        f"{base}/v1/chat/completions",
                        headers={
                            "Authorization": f"Bearer {token}",
                            "Content-Type": "application/json",
                        },
                        json={
                            "model": settings.neon_ai_gateway_model,
                            "messages": [
                                {
                                    "role": "system",
                                    "content": _build_card_desc_system_instruction()
                                    + ' Return JSON: {"descriptions": [{"id": "...", "description": "..."}]}.',
                                },
                                {"role": "user", "content": prompt},
                            ],
                            "response_format": {"type": "json_object"},
                        },
                    )
                    if res.status_code == 200:
                        content = res.json()["choices"][0]["message"]["content"]
                        parsed = _GeminiCardDescriptionsSchema.model_validate_json(content or "{}")
                        for item in parsed.descriptions:
                            cleaned = _clean_card_sentence(item.description)
                            if item.id and cleaned:
                                generated_map[item.id] = cleaned
                        if generated_map:
                            ai_source = "neon_ai_gateway"
            except Exception:
                generated_map = {}

        if len(_CARD_DESC_CACHE) >= _CARD_DESC_CACHE_MAX_SIZE:
            _CARD_DESC_CACHE.clear()

        for c in missing_cards:
            cid = c["id"]
            if cid in generated_map:
                text_out = generated_map[cid]
                src = ai_source or "gemini"
                used_source = src
                _CARD_DESC_CACHE[c["_cache_key"]] = (now, text_out, src)
                resolved[cid] = text_out
            else:
                resolved[cid] = _local_card_description(section, c["title"], c["context"])
    else:
        for c in missing_cards:
            resolved[c["id"]] = _local_card_description(section, c["title"], c["context"])

    return {
        "section": section,
        "descriptions": resolved,
        "source": used_source,
        "model": model_name if used_source == "gemini" else ("neon_ai_gateway" if used_source == "neon_ai_gateway" else "local-nlp"),
    }


AUDIO_MIME_BY_EXT: dict[str, str] = {
    ".webm": "audio/webm",
    ".wav": "audio/wav",
    ".mp3": "audio/mp3",
    ".mpeg": "audio/mpeg",
    ".ogg": "audio/ogg",
    ".m4a": "audio/m4a",
    ".mp4": "audio/mp4",
    ".flac": "audio/flac",
    ".aac": "audio/aac",
    ".opus": "audio/opus",
}


async def transcribe_voice_to_insight(
    audio_bytes: bytes,
    *,
    mime_type: str,
    requested_domain: str = "personal",
    known_people: list[tuple[str, str]] | None = None,
    known_topics: list[str] | None = None,
    user_pillars: list[dict[str, Any]] | None = None,
    user_id: str = "",
    allow_external_ai: bool = True,
    browser_transcript: str = "",
) -> dict[str, Any]:
    """Transcribe a voice pause using 3-tier fallback (gemini-transcribe-1 -> gemini-4-carbon -> browser dictation)."""
    settings = get_settings()
    pillars = _normalize_user_pillars(user_pillars)
    provider = settings.ai_provider.strip().lower()
    transcribe_model = settings.gemini_transcribe_model.strip() or "gemini-transcribe-1"
    multimodal_model = settings.gemini_model.strip() or "gemini-4-carbon"

    transcript = ""
    transcription_source = "fallback"

    if (
        allow_external_ai
        and audio_bytes
        and provider != "local"
        and settings.is_gemini_enabled()
        and _is_google_genai_installed()
    ):
        vocab_candidates: list[str] = []
        for p in pillars:
            if p["name"]:
                vocab_candidates.append(p["name"])
        for person_name, _ in (known_people or [])[:30]:
            if person_name:
                vocab_candidates.append(person_name)
        for topic in (known_topics or [])[:30]:
            if topic:
                vocab_candidates.append(topic)
        custom_vocab = list(dict.fromkeys(v.strip() for v in vocab_candidates if v and len(v.strip()) >= 2))[:100]
        audio_b64 = base64.b64encode(audio_bytes).decode("ascii")

        # Tier 1: Dedicated gemini-transcribe-1 (v1beta smart mode with custom vocabulary)
        try:
            from google import genai

            client = genai.Client(
                api_key=settings.resolved_gemini_api_key(),
                http_options={"api_version": "v1beta"},
            )
            t_config: dict[str, Any] = {"mode": "smart"}
            if custom_vocab:
                t_config["custom_vocabulary"] = custom_vocab

            interaction = await asyncio.to_thread(
                client.interactions.create,
                model=transcribe_model,
                input=[{"type": "audio", "data": audio_b64, "mime_type": mime_type}],
                store=False,
                timeout=30.0,
                generation_config={"transcription_config": t_config},
            )
            cleaned = (getattr(interaction, "output_text", None) or "").strip()
            if cleaned:
                transcript = cleaned
                transcription_source = transcribe_model
        except Exception:
            transcript = ""

        # Tier 2: Multimodal audio transcription fallback via gemini-4-carbon
        if not transcript:
            try:
                from google import genai

                client_mm = genai.Client(api_key=settings.resolved_gemini_api_key())
                vocab_hint = (
                    f" Domain vocabulary hints: {', '.join(custom_vocab[:25])}."
                    if custom_vocab
                    else ""
                )
                interaction_mm = await asyncio.to_thread(
                    client_mm.interactions.create,
                    model=multimodal_model,
                    input=[
                        {
                            "type": "text",
                            "text": (
                                "Transcribe this personal journal voice recording accurately into clean, well-punctuated prose. "
                                "Remove filler words like um or uh while preserving every real fact, name, number, and intent. "
                                "Return only the transcript text with no preamble; omit '&' and em-dash."
                                + vocab_hint
                            ),
                        },
                        {"type": "audio", "data": audio_b64, "mime_type": mime_type},
                    ],
                    store=False,
                    timeout=25.0,
                    generation_config={"thinking_level": "low"},
                )
                cleaned_mm = (getattr(interaction_mm, "output_text", None) or "").strip()
                if cleaned_mm:
                    transcript = cleaned_mm
                    transcription_source = multimodal_model
            except Exception:
                transcript = ""

    # Tier 3: Preserve live browser SpeechRecognition transcript when offline or when cloud AI is disabled
    if not transcript and browser_transcript.strip():
        transcript = browser_transcript.strip()
        transcription_source = "browser-speech"

    suggestions = (
        await suggest_for_draft_ai(
            transcript,
            requested_domain=requested_domain,
            known_people=known_people,
            known_topics=known_topics,
            user_pillars=pillars,
            user_id=user_id,
            allow_external_ai=allow_external_ai,
        )
        if transcript
        else {
            "tags": [],
            "mentions": [],
            "suggested_pillar": None,
            "pillar_reason": "",
            "source": "local",
            "model": "local-nlp",
        }
    )

    return {
        "transcript": transcript,
        "transcription_source": transcription_source,
        "suggestions": suggestions,
    }


def _local_evening_closeout(
    *,
    entry_date: str,
    existing_headline: str | None,
    outcomes: list[dict[str, Any]],
    captures_text: list[str],
    avg_sentiment: float | None,
    existing_pulse: dict[str, int | None],
) -> dict[str, Any]:
    joined_low = " ".join(captures_text).lower()
    completed_ids: list[str] = []
    for item in outcomes:
        oid = str(item.get("id", ""))
        if not oid:
            continue
        if item.get("done"):
            completed_ids.append(oid)
            continue
        title_words = [w for w in re.findall(r"[a-z0-9]{4,}", str(item.get("title", "")).lower()) if w not in STOP_TAG_WORDS]
        if title_words and sum(1 for w in title_words if w in joined_low) >= max(1, min(2, len(title_words))):
            completed_ids.append(oid)

    sent = avg_sentiment if avg_sentiment is not None else 0.15
    mood_est = existing_pulse.get("mood_pm") or (5 if sent >= 0.45 else 4 if sent >= 0.1 else 3 if sent >= -0.2 else 2)
    focus_est = existing_pulse.get("focus_pm") or (4 if len(captures_text) >= 2 else 3)
    stress_est = existing_pulse.get("stress_pm") or (4 if sent <= -0.25 else 2 if sent >= 0.25 else 3)
    fulfill_est = existing_pulse.get("fulfillment_pm") or (5 if len(completed_ids) == len(outcomes) and outcomes else 4 if completed_ids else 3)

    if existing_headline and existing_headline.strip():
        headline = _clean_card_sentence(existing_headline)
    elif captures_text:
        first_line = captures_text[0].splitlines()[0].strip()
        headline = _clean_card_sentence(first_line[:95])
    else:
        headline = f"Intentional closeout for {entry_date}"

    summary = (
        f"Captured {len(captures_text)} {'entry' if len(captures_text) == 1 else 'entries'} today"
        + (f"; {len(completed_ids)} of {len(outcomes)} outcomes progressed." if outcomes else ".")
    )
    key_lesson = (
        "Carry forward what energized today and protect one focused block tomorrow morning."
        if sent >= 0
        else "Clear the highest-friction blocker early tomorrow and protect recovery sleep tonight."
    )
    tomorrow_prompt = (
        "Which single outcome tomorrow will create the clearest personal and business momentum?"
    )

    return {
        "entry_date": entry_date,
        "headline": headline,
        "summary": summary,
        "completed_outcome_ids": completed_ids,
        "suggested_pulse": {
            "mood_pm": max(1, min(5, int(mood_est))),
            "focus_pm": max(1, min(5, int(focus_est))),
            "stress_pm": max(1, min(5, int(stress_est))),
            "fulfillment_pm": max(1, min(5, int(fulfill_est))),
        },
        "key_lesson": key_lesson,
        "tomorrow_prompt": tomorrow_prompt,
        "pii_redacted_count": 0,
        "source": "local",
        "model": "local-nlp",
    }


async def generate_evening_closeout_ai(
    *,
    entry_date: str,
    existing_headline: str | None,
    outcomes: list[dict[str, Any]],
    captures_text: list[str],
    avg_sentiment: float | None,
    existing_pulse: dict[str, int | None],
    business_role: str = "Builder and Strategist",
    allow_external_ai: bool = True,
) -> dict[str, Any]:
    """Synthesize a 30-second guided evening closeout using Gemini 4 through the PII Redaction Proxy."""
    fallback = _local_evening_closeout(
        entry_date=entry_date,
        existing_headline=existing_headline,
        outcomes=outcomes,
        captures_text=captures_text,
        avg_sentiment=avg_sentiment,
        existing_pulse=existing_pulse,
    )

    settings = get_settings()
    provider = settings.ai_provider.strip().lower()
    if not allow_external_ai or provider == "local" or not captures_text:
        return fallback

    pii = PIIRedactionSession()
    masked_entries = "\n".join(f"{idx + 1}. {pii.mask(txt[:800])}" for idx, txt in enumerate(captures_text[:12]))
    masked_outcomes = "\n".join(
        f"- id={o.get('id')} ; done={bool(o.get('done'))} ; title={pii.mask(str(o.get('title', '')))}"
        for o in outcomes
    ) or "none"
    masked_headline = pii.mask(existing_headline or "")

    prompt = (
        f"Date: {entry_date}\n"
        f"User role: {business_role}\n"
        f"Existing headline: {masked_headline or 'none'}\n"
        f"Average capture sentiment: {avg_sentiment if avg_sentiment is not None else 'n/a'}\n"
        f"Top Outcomes:\n{masked_outcomes}\n\n"
        f"Today's Journal Captures:\n{masked_entries}"
    )
    sys_inst = (
        "You synthesize a calm, crisp 30-second guided evening closeout for Life Pause Journal. "
        "Stay strictly grounded in today's captures. Mark an outcome ID in completed_outcome_ids only when "
        "already done or clearly evidenced as accomplished in today's entries. "
        "Estimate evening mood_pm, focus_pm, stress_pm, and fulfillment_pm (1 to 5) realistically from the notes. "
        "Keep writing simple, clear, brief, minimalist, and professional; never use '&' or em-dash."
    )

    valid_outcome_ids = {str(o.get("id", "")) for o in outcomes if o.get("id")}
    already_done_ids = {str(o.get("id", "")) for o in outcomes if o.get("done") and o.get("id")}

    if provider in {"auto", "gemini"} and settings.is_gemini_enabled() and _is_google_genai_installed():
        model_name = settings.gemini_model.strip() or "gemini-4-carbon"
        thinking = settings.gemini_suggest_thinking_level.strip().lower() or "low"
        try:
            from google import genai

            client = genai.Client(api_key=settings.resolved_gemini_api_key())
            interaction = await asyncio.to_thread(
                client.interactions.create,
                model=model_name,
                system_instruction=sys_inst,
                input=prompt,
                store=False,
                timeout=22.0,
                generation_config={"thinking_level": thinking},
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": _GeminiCloseoutSchema.model_json_schema(),
                },
            )
            raw_json = getattr(interaction, "output_text", None) or "{}"
            validated = _GeminiCloseoutSchema.model_validate_json(raw_json)
            restored = pii.restore_obj(validated.model_dump())
            completed = sorted((set(restored.get("completed_outcome_ids") or []) & valid_outcome_ids) | already_done_ids)
            pulse = restored.get("suggested_pulse") or {}
            return {
                "entry_date": entry_date,
                "headline": _clean_card_sentence(str(restored.get("headline") or fallback["headline"])),
                "summary": _clean_card_sentence(str(restored.get("summary") or fallback["summary"])),
                "completed_outcome_ids": completed,
                "suggested_pulse": {
                    "mood_pm": max(1, min(5, int(pulse.get("mood_pm", fallback["suggested_pulse"]["mood_pm"])))),
                    "focus_pm": max(1, min(5, int(pulse.get("focus_pm", fallback["suggested_pulse"]["focus_pm"])))),
                    "stress_pm": max(1, min(5, int(pulse.get("stress_pm", fallback["suggested_pulse"]["stress_pm"])))),
                    "fulfillment_pm": max(1, min(5, int(pulse.get("fulfillment_pm", fallback["suggested_pulse"]["fulfillment_pm"])))),
                },
                "key_lesson": _clean_card_sentence(str(restored.get("key_lesson") or fallback["key_lesson"])),
                "tomorrow_prompt": _clean_card_sentence(str(restored.get("tomorrow_prompt") or fallback["tomorrow_prompt"])),
                "pii_redacted_count": pii.redacted_count,
                "source": "gemini",
                "model": model_name,
            }
        except Exception:
            pass

    return fallback
