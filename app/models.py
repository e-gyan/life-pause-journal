"""Multi-tenant relational models with encrypted PII fields and analytics entities."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


class User(Base):
    """Platform user with encrypted PII and customizable studio preferences."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    email_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    email_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    full_name_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", nullable=False)
    business_role: Mapped[str] = mapped_column(String(120), default="Builder and Strategist", nullable=False)

    # User-modifiable design studio and pillar config (no code changes needed)
    studio_config: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    pillars_config: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    # Phase 4: Enterprise Trust (AI consent, session revocation, per-user envelope DEK)
    privacy_config: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    token_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    dek_wrapped: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    encryption_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    # Legal Terms Consent and Minimal Google Name-Only Sign-In
    auth_provider: Mapped[str] = mapped_column(String(24), default="local", nullable=False)
    google_sub_hash: Mapped[Optional[str]] = mapped_column(String(64), unique=True, index=True, nullable=True)
    terms_accepted_version: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    terms_accepted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    chapters: Mapped[list["DailyChapter"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class DailyChapter(Base):
    """One anchor record per user per calendar day holding daily metrics and outcomes."""

    __tablename__ = "daily_chapters"
    __table_args__ = (
        UniqueConstraint("user_id", "entry_date", name="uq_chapter_user_date"),
        Index("idx_chapters_user_date", "user_id", "entry_date"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    entry_date: Mapped[date] = mapped_column(Date, nullable=False)

    # Structured daily check-in signals
    sleep_hours: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    energy_am: Mapped[Optional[int]] = mapped_column(SmallInteger, nullable=True)
    clarity_am: Mapped[Optional[int]] = mapped_column(SmallInteger, nullable=True)
    mood_pm: Mapped[Optional[int]] = mapped_column(SmallInteger, nullable=True)
    focus_pm: Mapped[Optional[int]] = mapped_column(SmallInteger, nullable=True)
    stress_pm: Mapped[Optional[int]] = mapped_column(SmallInteger, nullable=True)
    fulfillment_pm: Mapped[Optional[int]] = mapped_column(SmallInteger, nullable=True)
    deep_work_hours: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Top 1 to 3 outcomes: [{"id": "...", "title": "...", "domain": "business", "done": true}]
    top_outcomes: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    headline_encrypted: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    cover_image_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    sentiment_avg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    dominant_pillar: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    user: Mapped["User"] = relationship(back_populates="chapters")
    captures: Mapped[list["Capture"]] = relationship(back_populates="chapter", cascade="all, delete-orphan")


class Capture(Base):
    """Layer 1: Immutable intraday stream of text, voice, photo, and check-in entries."""

    __tablename__ = "captures"
    __table_args__ = (
        Index("idx_captures_user_date", "user_id", "entry_date"),
        Index("idx_captures_chapter", "chapter_id", "captured_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    chapter_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("daily_chapters.id", ondelete="CASCADE"), nullable=False
    )
    entry_date: Mapped[date] = mapped_column(Date, nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    modality: Mapped[str] = mapped_column(String(20), default="text", nullable=False)
    raw_text_encrypted: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    transcript_encrypted: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    media_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    audio_duration_sec: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    domain: Mapped[str] = mapped_column(String(20), default="personal", nullable=False)
    visibility: Mapped[str] = mapped_column(String(24), default="private", nullable=False)
    enrichment_status: Mapped[str] = mapped_column(String(20), default="done", nullable=False)
    sentiment_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    is_pinned: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    chapter: Mapped["DailyChapter"] = relationship(back_populates="captures")
    signals: Mapped[list["LifeSignal"]] = relationship(back_populates="capture", cascade="all, delete-orphan")


class LifeSignal(Base):
    """Layer 2: Normalized life and business signals extracted for swift analytics."""

    __tablename__ = "life_signals"
    __table_args__ = (
        Index("idx_signals_user_analytics", "user_id", "entry_date", "pillar", "domain", "signal_type"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    capture_id: Mapped[str] = mapped_column(String(36), ForeignKey("captures.id", ondelete="CASCADE"), nullable=False)
    entry_date: Mapped[date] = mapped_column(Date, nullable=False)

    pillar: Mapped[str] = mapped_column(String(40), nullable=False)
    domain: Mapped[str] = mapped_column(String(20), default="personal", nullable=False)
    signal_type: Mapped[str] = mapped_column(String(32), nullable=False)

    title_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    detail_encrypted: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sentiment: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    energy_impact: Mapped[int] = mapped_column(SmallInteger, default=0, nullable=False)
    business_value_score: Mapped[int] = mapped_column(SmallInteger, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    tags: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    capture: Mapped["Capture"] = relationship(back_populates="signals")


class Decision(Base):
    """Layer 2: Decision journal for judgment calibration and executive memory."""

    __tablename__ = "decisions"
    __table_args__ = (Index("idx_decisions_user_review", "user_id", "status", "review_date"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    capture_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("captures.id", ondelete="SET NULL"), nullable=True
    )
    entry_date: Mapped[date] = mapped_column(Date, nullable=False)
    domain: Mapped[str] = mapped_column(String(20), default="business", nullable=False)

    title_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    rationale_encrypted: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    expected_outcome_encrypted: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    confidence_score: Mapped[int] = mapped_column(SmallInteger, default=7, nullable=False)

    review_date: Mapped[date] = mapped_column(Date, nullable=False)
    actual_outcome_encrypted: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    outcome_score: Mapped[Optional[int]] = mapped_column(SmallInteger, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="open", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class Entity(Base):
    """Layer 2: Personal and business knowledge graph node (people, projects, habits, topics)."""

    __tablename__ = "entities"
    __table_args__ = (
        UniqueConstraint("user_id", "entity_type", "normalized_name", name="uq_entity_user_norm"),
        Index("idx_entities_user_type", "user_id", "entity_type"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(24), nullable=False)
    name_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(128), nullable=False)
    domain: Mapped[str] = mapped_column(String(20), default="personal", nullable=False)
    mention_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    avg_energy_impact: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    avg_sentiment: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class EntityMention(Base):
    """Link between a knowledge graph entity and a specific capture."""

    __tablename__ = "entity_mentions"
    __table_args__ = (Index("idx_mentions_user_entity", "user_id", "entity_id", "entry_date"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(36), ForeignKey("entities.id", ondelete="CASCADE"), nullable=False)
    capture_id: Mapped[str] = mapped_column(String(36), ForeignKey("captures.id", ondelete="CASCADE"), nullable=False)
    entry_date: Mapped[date] = mapped_column(Date, nullable=False)
    sentiment: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    energy_impact: Mapped[int] = mapped_column(SmallInteger, default=0, nullable=False)


class CaptureEmbedding(Base):
    """Semantic embedding vector per capture supporting pgvector on Postgres and JSON fallback on SQLite."""

    __tablename__ = "capture_embeddings"
    __table_args__ = (Index("idx_embeddings_user_date", "user_id", "entry_date"),)

    capture_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("captures.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    entry_date: Mapped[date] = mapped_column(Date, nullable=False)
    domain: Mapped[str] = mapped_column(String(20), default="personal", nullable=False)
    model: Mapped[str] = mapped_column(String(64), default="local-semantic", nullable=False)
    dimensions: Mapped[int] = mapped_column(Integer, default=768, nullable=False)
    embedding_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class WeeklyReview(Base):
    """Phase 3: Encrypted Weekly Executive Review snapshot (manual or Neon cron triggered)."""

    __tablename__ = "weekly_reviews"
    __table_args__ = (
        UniqueConstraint("user_id", "week_start", name="uq_weekly_review_user_week"),
        Index("idx_weekly_reviews_user_week", "user_id", "week_start"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    week_start: Mapped[date] = mapped_column(Date, nullable=False)
    week_end: Mapped[date] = mapped_column(Date, nullable=False)
    trigger_source: Mapped[str] = mapped_column(String(32), default="manual", nullable=False)
    momentum_score: Mapped[int] = mapped_column(SmallInteger, default=0, nullable=False)
    burnout_level: Mapped[str] = mapped_column(String(16), default="low", nullable=False)
    due_decisions_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    review_json_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class UserScriptureModule(Base):
    """Durable per-user catalog for uploaded MySword (.bbl.mybible and .dct.mybible) SQLite modules."""

    __tablename__ = "user_scripture_modules"
    __table_args__ = (
        UniqueConstraint("user_id", "filename", name="uq_scripture_module_user_file"),
        Index("idx_scripture_modules_user_type", "user_id", "module_type"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    module_type: Mapped[str] = mapped_column(String(16), nullable=False)  # "bible" | "dictionary"
    code: Mapped[str] = mapped_column(String(24), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(String(260), default="", nullable=False)
    language: Mapped[str] = mapped_column(String(16), default="eng", nullable=False)
    filename: Mapped[str] = mapped_column(String(140), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(260), nullable=False)
    storage_backend: Mapped[str] = mapped_column(String(32), default="local", nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    size_kb: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    entry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    has_strongs: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class AuditLog(Base):
    """Compliance audit trail storing non-PII operational metadata."""

    __tablename__ = "audit_logs"
    __table_args__ = (Index("idx_audit_user_time", "user_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    resource: Mapped[str] = mapped_column(String(64), nullable=False)
    detail_redacted: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
