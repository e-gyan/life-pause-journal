"""Phase 2 Compounding Memory: pgvector semantic search (gemini-embedding-2) and Living Theme Briefs."""

from __future__ import annotations

import asyncio
import hashlib
import math
import re
import time
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.models import Capture, CaptureEmbedding, Decision, User, utc_now
from app.security import get_user_vault
from app.services.defaults import is_external_ai_allowed, load_default_pillars, resolve_privacy_config
from app.services.extractor import _clean_card_sentence, _is_google_genai_installed
from app.services.pii_proxy import PIIRedactionSession

TOKEN_RE = re.compile(r"[a-z0-9]{2,}")

# Short-lived cache for Living Theme Briefs keyed by (user_id, pillar_id, count, latest_id)
_THEME_BRIEF_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_THEME_BRIEF_CACHE_TTL_SEC = 600.0
_THEME_BRIEF_CACHE_MAX_SIZE = 256


class _GeminiAskAnswerSchema(BaseModel):
    answer: str = Field(
        description="Concise 2 to 3 sentence answer grounded strictly in the matched journal entries; cite dates naturally; omit '&' and em-dash."
    )
    takeaways: list[str] = Field(
        default_factory=list,
        description="Up to 3 crisp, actionable takeaways directly evidenced in the matched entries.",
    )


class _GeminiThemeBriefSchema(BaseModel):
    momentum_tone: Literal["Rising", "Steady", "Reflective", "Needs Care"] = "Steady"
    chapter_so_far: str = Field(
        description="Concise 2-sentence trajectory summary grounded strictly in this Life Theme's entries; omit '&' and em-dash."
    )
    recurring_patterns: list[str] = Field(
        default_factory=list,
        description="Up to 3 concise recurring wins, lessons, or patterns directly supported by the entries.",
    )
    open_thread: str = Field(
        description="One concise focus cue or open question to guide the next entry in this Life Theme."
    )


def _normalize_vector(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec))
    if norm <= 1e-12:
        return vec
    return [round(x / norm, 6) for x in vec]


def _local_semantic_embedding(raw_text: str, dimensions: int = 768) -> list[float]:
    """Deterministic lightweight semantic hashing vector (words + character trigrams) for offline/local search."""
    vec = [0.0] * dimensions
    low = raw_text.lower()
    words = TOKEN_RE.findall(low)
    features: list[tuple[str, float]] = []
    for w in words:
        features.append((f"w:{w}", 2.0))
        if len(w) >= 4:
            for i in range(len(w) - 2):
                features.append((f"g:{w[i:i+3]}", 0.6))
    for i in range(len(words) - 1):
        features.append((f"b:{words[i]}_{words[i+1]}", 1.5))

    for feat, weight in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        val = int.from_bytes(digest, "big")
        idx = val % dimensions
        sign = 1.0 if ((val >> 16) & 1) == 0 else -1.0
        vec[idx] += sign * weight

    return _normalize_vector(vec)


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na <= 1e-12 or nb <= 1e-12:
        return 0.0
    return max(-1.0, min(1.0, dot / (na * nb)))


def _vector_literal(vec: list[float]) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in vec) + "]"


async def embed_text_ai(
    raw_text: str,
    *,
    dimensions: int | None = None,
    allow_external_ai: bool = True,
) -> tuple[list[float], str]:
    """Generate a PII-masked embedding using gemini-embedding-2, with deterministic local fallback."""
    settings = get_settings()
    dims = dimensions or settings.embedding_dimensions or 768
    cleaned = raw_text.strip()
    if not cleaned:
        return [0.0] * dims, "local-semantic"

    provider = settings.ai_provider.strip().lower()
    embed_model = settings.gemini_embedding_model.strip() or "gemini-embedding-2"

    if allow_external_ai and provider != "local" and settings.is_gemini_enabled() and _is_google_genai_installed():
        pii = PIIRedactionSession()
        masked = pii.mask(cleaned[:4000])
        try:
            from google import genai

            client = genai.Client(api_key=settings.resolved_gemini_api_key())
            res = await asyncio.to_thread(
                client.models.embed_content,
                model=embed_model,
                contents=masked,
                config={"output_dimensionality": dims},
            )
            embeddings = getattr(res, "embeddings", None) or []
            if embeddings and getattr(embeddings[0], "values", None):
                values = [float(v) for v in embeddings[0].values]
                if len(values) == dims:
                    return _normalize_vector(values), embed_model
        except Exception:
            pass

    return _local_semantic_embedding(cleaned, dimensions=dims), "local-semantic"


async def upsert_capture_embedding(
    db: AsyncSession,
    *,
    user_id: str,
    capture_id: str,
    entry_date: date,
    domain: str,
    raw_text: str,
    allow_external_ai: bool = True,
) -> str:
    """Compute and persist a capture's semantic embedding (both portable JSON and Postgres pgvector)."""
    vec, model_used = await embed_text_ai(raw_text, allow_external_ai=allow_external_ai)
    existing = await db.execute(
        select(CaptureEmbedding).where(CaptureEmbedding.capture_id == capture_id)
    )
    row = existing.scalar_one_or_none()
    if row is None:
        row = CaptureEmbedding(
            capture_id=capture_id,
            user_id=user_id,
            entry_date=entry_date,
            domain=domain,
            model=model_used,
            dimensions=len(vec),
            embedding_json=vec,
            updated_at=utc_now(),
        )
        db.add(row)
    else:
        row.entry_date = entry_date
        row.domain = domain
        row.model = model_used
        row.dimensions = len(vec)
        row.embedding_json = vec
        row.updated_at = utc_now()

    await db.flush()

    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql" and len(vec) == 768:
        try:
            # Use a SAVEPOINT so any pgvector error never aborts the outer capture transaction
            async with db.begin_nested():
                await db.execute(
                    text(
                        "UPDATE capture_embeddings "
                        "SET embedding_vec = CAST(:vec AS vector) "
                        "WHERE capture_id = :cid"
                    ),
                    {"vec": _vector_literal(vec), "cid": capture_id},
                )
        except Exception:
            pass

    return model_used


async def _backfill_missing_embeddings(db: AsyncSession, user: User, max_items: int = 35) -> None:
    """Lazily compute embeddings for existing captures that predate Phase 2."""
    vault = get_user_vault(user)
    cap_res = await db.execute(
        select(Capture)
        .where(Capture.user_id == user.id)
        .order_by(Capture.entry_date.desc(), Capture.captured_at.desc())
        .limit(120)
    )
    captures = cap_res.scalars().all()
    if not captures:
        return

    emb_res = await db.execute(
        select(CaptureEmbedding.capture_id).where(CaptureEmbedding.user_id == user.id)
    )
    existing_ids = set(emb_res.scalars().all())
    missing = [c for c in captures if c.id not in existing_ids][:max_items]
    if not missing:
        return

    for cap in missing:
        body = (vault.decrypt(cap.raw_text_encrypted) or vault.decrypt(cap.transcript_encrypted) or "").strip()
        if not body:
            continue
        allow_ai = is_external_ai_allowed(user.privacy_config, domain=cap.domain, visibility=cap.visibility)
        await upsert_capture_embedding(
            db,
            user_id=user.id,
            capture_id=cap.id,
            entry_date=cap.entry_date,
            domain=cap.domain,
            raw_text=body,
            allow_external_ai=allow_ai,
        )
    await db.commit()


async def semantic_ask_my_year(
    db: AsyncSession,
    user: User,
    query: str,
    *,
    limit: int = 8,
) -> dict[str, Any]:
    """Hybrid pgvector/cosine semantic retrieval plus grounded Gemini synthesis for Ask My Year."""
    cleaned_q = query.strip()
    if not cleaned_q:
        return {
            "query": "",
            "answer": "Enter a question, topic, or person to search across your journal archive.",
            "takeaways": [],
            "answer_source": "local",
            "embedding_source": "local-semantic",
            "pgvector_used": False,
            "pii_redacted_count": 0,
            "matches": [],
        }

    privacy = resolve_privacy_config(getattr(user, "privacy_config", None))
    allow_query_ai = not privacy["ai_local_only"]
    await _backfill_missing_embeddings(db, user)
    q_vec, emb_source = await embed_text_ai(cleaned_q, allow_external_ai=allow_query_ai)
    vault = get_user_vault(user)

    # Load user's captures with signals for hybrid scoring and rich response metadata
    caps_res = await db.execute(
        select(Capture)
        .options(selectinload(Capture.signals))
        .where(Capture.user_id == user.id)
        .order_by(Capture.entry_date.desc(), Capture.captured_at.desc())
        .limit(400)
    )
    captures_by_id = {c.id: c for c in caps_res.scalars().all()}

    sim_by_capture: dict[str, float] = {}
    pgvector_used = False

    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql" and len(q_vec) == 768:
        try:
            pg_res = await db.execute(
                text(
                    "SELECT capture_id, 1 - (embedding_vec <=> CAST(:qvec AS vector)) AS sim "
                    "FROM capture_embeddings "
                    "WHERE user_id = :uid AND embedding_vec IS NOT NULL AND model = :model "
                    "ORDER BY embedding_vec <=> CAST(:qvec AS vector) "
                    "LIMIT 40"
                ),
                {"qvec": _vector_literal(q_vec), "uid": user.id, "model": emb_source},
            )
            pg_rows = pg_res.all()
            if pg_rows:
                pgvector_used = True
                for cid, sim in pg_rows:
                    sim_by_capture[str(cid)] = max(0.0, float(sim or 0.0))
        except Exception:
            pgvector_used = False

    if not sim_by_capture:
        emb_rows = (
            await db.execute(select(CaptureEmbedding).where(CaptureEmbedding.user_id == user.id))
        ).scalars().all()
        for emb in emb_rows:
            if emb.model == emb_source and emb.embedding_json:
                sim_by_capture[emb.capture_id] = max(0.0, _cosine_similarity(q_vec, emb.embedding_json))

    q_low = cleaned_q.lower()
    q_tokens = set(TOKEN_RE.findall(q_low))

    scored_matches: list[tuple[float, dict[str, Any]]] = []
    for cid, cap in captures_by_id.items():
        body = (vault.decrypt(cap.raw_text_encrypted) or vault.decrypt(cap.transcript_encrypted) or "").strip()
        if not body:
            continue
        body_low = body.lower()
        vec_sim = sim_by_capture.get(cid)
        if vec_sim is None:
            vec_sim = max(0.0, _cosine_similarity(q_vec, _local_semantic_embedding(body, len(q_vec))))

        kw_hits = sum(1 for tok in q_tokens if tok in body_low)
        kw_ratio = kw_hits / max(1, len(q_tokens))
        exact_boost = 0.25 if q_low in body_low else 0.0
        combined = min(0.99, (vec_sim * 0.65) + (kw_ratio * 0.35) + exact_boost)
        if combined < 0.14 and kw_hits == 0:
            continue

        primary_pillar = (
            cap.signals[0].pillar
            if cap.signals
            else ("work_business" if cap.domain == "business" else "mind")
        )
        scored_matches.append(
            (
                combined,
                {
                    "type": "capture",
                    "id": cap.id,
                    "entry_date": cap.entry_date.isoformat(),
                    "domain": cap.domain,
                    "visibility": cap.visibility,
                    "pillar": primary_pillar,
                    "similarity": round(combined, 3),
                    "snippet": body[:240],
                    "_full_text": body[:600],
                },
            )
        )

    # Include matching decisions as well
    dec_res = await db.execute(
        select(Decision).where(Decision.user_id == user.id).order_by(Decision.entry_date.desc()).limit(100)
    )
    for dec in dec_res.scalars().all():
        title = vault.decrypt(dec.title_encrypted) or ""
        rationale = vault.decrypt(dec.rationale_encrypted) or ""
        combined_text = f"{title} {rationale}".strip()
        low_txt = combined_text.lower()
        kw_hits = sum(1 for tok in q_tokens if tok in low_txt)
        if kw_hits == 0 and q_low not in low_txt:
            continue
        score = min(0.98, 0.4 + (kw_hits / max(1, len(q_tokens))) * 0.45)
        scored_matches.append(
            (
                score,
                {
                    "type": "decision",
                    "id": dec.id,
                    "entry_date": dec.entry_date.isoformat(),
                    "domain": dec.domain,
                    "pillar": "work_business" if dec.domain == "business" else "mind",
                    "similarity": round(score, 3),
                    "snippet": title[:220],
                    "_full_text": combined_text[:500],
                },
            )
        )

    scored_matches.sort(key=lambda item: (item[0], item[1]["entry_date"]), reverse=True)
    top_items = [m for _, m in scored_matches[:limit]]

    if not top_items:
        return {
            "query": cleaned_q,
            "answer": "No matching journal entries were found for that question yet.",
            "takeaways": [],
            "answer_source": "local",
            "embedding_source": emb_source,
            "pgvector_used": pgvector_used,
            "pii_redacted_count": 0,
            "matches": [],
        }

    # Synthesize a grounded answer via Gemini 4 through the PII Redaction Proxy
    settings = get_settings()
    provider = settings.ai_provider.strip().lower()
    answer_text = ""
    takeaways: list[str] = []
    answer_source = "local"
    pii_count = 0

    if allow_query_ai and provider in {"auto", "gemini"} and settings.is_gemini_enabled() and _is_google_genai_installed():
        ai_eligible = [
            m
            for m in top_items[:6]
            if is_external_ai_allowed(
                privacy,
                domain=str(m.get("domain", "personal")),
                visibility=str(m.get("visibility", "private")),
            )
        ]
        if ai_eligible:
            pii = PIIRedactionSession()
            evidence_lines = "\n".join(
                f"- [{m['entry_date']} ; {m['type']} ; {m['domain']}] {pii.mask(m['_full_text'])}"
                for m in ai_eligible
            )
            masked_q = pii.mask(cleaned_q)
            prompt = f"User question: {masked_q}\n\nMatched Journal Evidence:\n{evidence_lines}"
            sys_inst = (
                "You answer the user's question about their own journal archive using ONLY the provided dated entries. "
                "Never invent events or facts. Cite relevant dates naturally. "
                "Keep writing simple, clear, brief, minimalist, and professional; omit '&' and em-dash."
            )
            try:
                from google import genai

                model_name = settings.gemini_model.strip() or "gemini-4-carbon"
                thinking = settings.gemini_suggest_thinking_level.strip().lower() or "low"
                client = genai.Client(api_key=settings.resolved_gemini_api_key())
                interaction = await asyncio.to_thread(
                    client.interactions.create,
                    model=model_name,
                    system_instruction=sys_inst,
                    input=prompt,
                    store=False,
                    timeout=20.0,
                    generation_config={"thinking_level": thinking},
                    response_format={
                        "type": "text",
                        "mime_type": "application/json",
                        "schema": _GeminiAskAnswerSchema.model_json_schema(),
                    },
                )
                raw_json = getattr(interaction, "output_text", None) or "{}"
                parsed = _GeminiAskAnswerSchema.model_validate_json(raw_json)
                restored = pii.restore_obj(parsed.model_dump())
                answer_text = _clean_card_sentence(str(restored.get("answer") or ""))
                takeaways = [
                    _clean_card_sentence(str(t))
                    for t in (restored.get("takeaways") or [])
                    if str(t).strip()
                ][:3]
                if answer_text:
                    answer_source = "gemini"
                    pii_count = pii.redacted_count
            except Exception:
                answer_text = ""

    if not answer_text:
        dates = sorted({m["entry_date"] for m in top_items[:4]}, reverse=True)
        lead = top_items[0]["snippet"].splitlines()[0].strip()[:120]
        answer_text = _clean_card_sentence(
            f"Found {len(top_items)} relevant entries (most recent: {', '.join(dates[:2])}). Closest note: {lead}"
        )
        takeaways = [
            _clean_card_sentence(f"{m['entry_date']}: {m['snippet'].splitlines()[0][:95]}")
            for m in top_items[:2]
        ]

    clean_matches = [
        {k: v for k, v in m.items() if not k.startswith("_")}
        for m in top_items
    ]
    return {
        "query": cleaned_q,
        "answer": answer_text,
        "takeaways": takeaways,
        "answer_source": answer_source,
        "embedding_source": emb_source,
        "pgvector_used": pgvector_used,
        "pii_redacted_count": pii_count,
        "matches": clean_matches,
    }


async def generate_living_theme_brief(
    db: AsyncSession,
    user: User,
    pillar_id: str,
) -> dict[str, Any]:
    """Generate a Living Theme Brief ('Chapter So Far') for a Life Theme in Journal Stream."""
    pillars_meta = list(user.pillars_config or load_default_pillars())
    pillar_lookup = {p["id"]: p for p in pillars_meta}
    is_all = not pillar_id or pillar_id == "all"
    pillar_name = "All Life Themes" if is_all else pillar_lookup.get(pillar_id, {}).get("name", pillar_id.replace("_", " ").title())

    stmt = (
        select(Capture)
        .options(selectinload(Capture.signals))
        .where(Capture.user_id == user.id)
        .order_by(Capture.is_pinned.desc(), Capture.entry_date.desc(), Capture.captured_at.desc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    vault = get_user_vault(user)
    privacy = resolve_privacy_config(getattr(user, "privacy_config", None))

    matched_entries: list[dict[str, Any]] = []
    pinned_count = 0
    for cap in rows:
        primary_pid = (
            cap.signals[0].pillar
            if cap.signals
            else ("work_business" if cap.domain == "business" else "mind")
        )
        if not is_all and primary_pid != pillar_id:
            continue
        body = (vault.decrypt(cap.raw_text_encrypted) or vault.decrypt(cap.transcript_encrypted) or "").strip()
        if not body:
            continue
        is_pinned = bool(getattr(cap, "is_pinned", False))
        if is_pinned:
            pinned_count += 1
        matched_entries.append(
            {
                "id": cap.id,
                "entry_date": cap.entry_date.isoformat(),
                "domain": cap.domain,
                "visibility": cap.visibility,
                "is_pinned": is_pinned,
                "sentiment": cap.sentiment_score if cap.sentiment_score is not None else 0.0,
                "text": body[:450],
            }
        )

    entry_count = len(matched_entries)
    if entry_count == 0:
        return {
            "pillar_id": pillar_id or "all",
            "pillar_name": pillar_name,
            "entry_count": 0,
            "pinned_count": 0,
            "momentum_tone": "Reflective",
            "chapter_so_far": f"No entries documented under {pillar_name} yet; add your first reflection in Today to begin this living chapter.",
            "recurring_patterns": [],
            "open_thread": f"What one honest moment belongs in {pillar_name} today?",
            "pii_redacted_count": 0,
            "source": "local",
            "model": "local-nlp",
        }

    cache_sig = hashlib.sha256(
        f"{user.id}|{pillar_id}|{entry_count}|{pinned_count}|{matched_entries[0]['id']}|{privacy['ai_local_only']}|{privacy['ai_exclude_private']}".encode("utf-8")
    ).hexdigest()
    now = time.monotonic()
    hit = _THEME_BRIEF_CACHE.get(cache_sig)
    if hit and (now - hit[0]) <= _THEME_BRIEF_CACHE_TTL_SEC:
        return dict(hit[1])

    avg_sent = sum(e["sentiment"] for e in matched_entries) / max(1, entry_count)
    local_tone = (
        "Rising" if avg_sent >= 0.35 else "Steady" if avg_sent >= 0.05 else "Needs Care" if avg_sent <= -0.2 else "Reflective"
    )
    local_brief = {
        "pillar_id": pillar_id or "all",
        "pillar_name": pillar_name,
        "entry_count": entry_count,
        "pinned_count": pinned_count,
        "momentum_tone": local_tone,
        "chapter_so_far": _clean_card_sentence(
            f"{pillar_name} holds {entry_count} documented {'entry' if entry_count == 1 else 'entries'}"
            + (f" including {pinned_count} pinned reference {'gem' if pinned_count == 1 else 'gems'}." if pinned_count else ".")
            + f" Recent focus ({matched_entries[0]['entry_date']}): {matched_entries[0]['text'].splitlines()[0][:100]}"
        ),
        "recurring_patterns": [
            _clean_card_sentence(f"{e['entry_date']}: {e['text'].splitlines()[0][:95]}")
            for e in matched_entries[:3]
        ],
        "open_thread": _clean_card_sentence(
            f"Review your pinned insights in {pillar_name} and capture the next milestone this week."
        ),
        "pii_redacted_count": 0,
        "source": "local",
        "model": "local-nlp",
    }

    settings = get_settings()
    provider = settings.ai_provider.strip().lower()
    result = local_brief

    if (not privacy["ai_local_only"]) and provider in {"auto", "gemini"} and settings.is_gemini_enabled() and _is_google_genai_installed():
        ai_sample = [
            e
            for e in matched_entries[:14]
            if is_external_ai_allowed(privacy, domain=e["domain"], visibility=e["visibility"])
        ]
        if ai_sample:
            pii = PIIRedactionSession()
            notes_block = "\n".join(
                f"- [{e['entry_date']}{' ; PINNED' if e['is_pinned'] else ''}] {pii.mask(e['text'])}"
                for e in ai_sample
            )
            prompt = (
                f"Life Theme: {pillar_name}\n"
                f"Total entries: {entry_count} ; Pinned gems: {pinned_count} ; Avg sentiment: {round(avg_sent, 2)}\n\n"
                f"Entries:\n{notes_block}"
            )
            sys_inst = (
                "You write a Living Theme Brief ('Chapter So Far') for a personal and business journal Life Theme. "
                "Ground every insight strictly in the user's dated entries and prioritize pinned entries. "
                "Never invent details. Keep prose simple, clear, brief, minimalist, and professional; omit '&' and em-dash."
            )
            try:
                from google import genai

                model_name = settings.gemini_model.strip() or "gemini-4-carbon"
                thinking = settings.gemini_suggest_thinking_level.strip().lower() or "low"
                client = genai.Client(api_key=settings.resolved_gemini_api_key())
                interaction = await asyncio.to_thread(
                    client.interactions.create,
                    model=model_name,
                    system_instruction=sys_inst,
                    input=prompt,
                    store=False,
                    timeout=20.0,
                    generation_config={"thinking_level": thinking},
                    response_format={
                        "type": "text",
                        "mime_type": "application/json",
                        "schema": _GeminiThemeBriefSchema.model_json_schema(),
                    },
                )
                raw_json = getattr(interaction, "output_text", None) or "{}"
                parsed = _GeminiThemeBriefSchema.model_validate_json(raw_json)
                restored = pii.restore_obj(parsed.model_dump())
                result = {
                    "pillar_id": pillar_id or "all",
                    "pillar_name": pillar_name,
                    "entry_count": entry_count,
                    "pinned_count": pinned_count,
                    "momentum_tone": restored.get("momentum_tone") or local_tone,
                    "chapter_so_far": _clean_card_sentence(str(restored.get("chapter_so_far") or local_brief["chapter_so_far"])),
                    "recurring_patterns": [
                        _clean_card_sentence(str(p))
                        for p in (restored.get("recurring_patterns") or [])
                        if str(p).strip()
                    ][:3],
                    "open_thread": _clean_card_sentence(str(restored.get("open_thread") or local_brief["open_thread"])),
                    "pii_redacted_count": pii.redacted_count,
                    "source": "gemini",
                    "model": model_name,
                }
            except Exception:
                result = local_brief

    if len(_THEME_BRIEF_CACHE) >= _THEME_BRIEF_CACHE_MAX_SIZE:
        _THEME_BRIEF_CACHE.clear()
    _THEME_BRIEF_CACHE[cache_sig] = (now, dict(result))
    return result
