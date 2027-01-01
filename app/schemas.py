"""Pydantic v2 request and response schemas."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    timezone: str = Field(default="UTC", max_length=64)
    business_role: str = Field(default="Builder and Strategist", max_length=120)
    terms_accepted: bool = False
    terms_version: Optional[str] = Field(default=None, max_length=32)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        v = v.strip().lower()
        if "@" not in v or "." not in v.split("@")[-1]:
            raise ValueError("Provide a valid email address.")
        return v


class LegalAcceptRequest(BaseModel):
    terms_version: str = Field(min_length=1, max_length=32)
    agreed: bool = True


class NeonGoogleExchangeRequest(BaseModel):
    token: str = Field(min_length=20, max_length=4096)
    full_name: Optional[str] = Field(default=None, max_length=120)


class LoginRequest(BaseModel):
    email: str
    password: str


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    timezone: Optional[str] = Field(default=None, max_length=64)
    business_role: Optional[str] = Field(default=None, max_length=120)


class UserProfileResponse(BaseModel):
    id: str
    email: str
    full_name: str
    timezone: str
    business_role: str
    studio_config: dict[str, Any]
    pillars_config: list[dict[str, Any]]
    privacy_config: dict[str, bool] = Field(default_factory=dict)
    envelope_encryption: bool = False
    encryption_version: int = 1
    token_version: int = 1
    auth_provider: str = "local"
    terms_accepted_version: Optional[str] = None
    terms_accepted_at: Optional[datetime] = None
    current_terms_version: str = "2027.1"
    needs_terms_acceptance: bool = False
    csrf_token: Optional[str] = None


class PrivacyConfigUpdateRequest(BaseModel):
    ai_local_only: Optional[bool] = None
    ai_exclude_private: Optional[bool] = None
    weekly_auto_review: Optional[bool] = None
    auto_extract_business: Optional[bool] = None


class RevokeSessionsRequest(BaseModel):
    keep_current: bool = True


class OutcomeItem(BaseModel):
    id: str
    title: str = Field(min_length=1, max_length=200)
    domain: Literal["personal", "business", "both"] = "personal"
    done: bool = False


class ChapterCheckinRequest(BaseModel):
    entry_date: date
    sleep_hours: Optional[float] = Field(default=None, ge=0, le=24)
    energy_am: Optional[int] = Field(default=None, ge=1, le=5)
    clarity_am: Optional[int] = Field(default=None, ge=1, le=5)
    mood_pm: Optional[int] = Field(default=None, ge=1, le=5)
    focus_pm: Optional[int] = Field(default=None, ge=1, le=5)
    stress_pm: Optional[int] = Field(default=None, ge=1, le=5)
    fulfillment_pm: Optional[int] = Field(default=None, ge=1, le=5)
    deep_work_hours: Optional[float] = Field(default=None, ge=0, le=24)
    top_outcomes: Optional[list[OutcomeItem]] = None
    headline: Optional[str] = Field(default=None, max_length=200)
    cover_image_url: Optional[str] = Field(default=None, max_length=500)


class CaptureCreateRequest(BaseModel):
    entry_date: Optional[date] = None
    modality: Literal["text", "voice", "photo", "checkin"] = "text"
    raw_text: str = Field(default="", max_length=8000)
    transcript: Optional[str] = Field(default=None, max_length=8000)
    media_url: Optional[str] = Field(default=None, max_length=500)
    audio_duration_sec: Optional[int] = Field(default=None, ge=0, le=3600)
    domain: Literal["personal", "business", "both"] = "personal"
    visibility: Literal["private", "business_workspace", "shareable"] = "private"
    pillar_hint: Optional[str] = Field(default=None, max_length=40)
    defer_enrichment: bool = False
    extraction_mode: Literal["instant", "auto"] = "auto"

    @field_validator("raw_text")
    @classmethod
    def ensure_text_or_media(cls, v: str, info) -> str:
        # Allow empty raw_text for audio-only voice notes or photo-only memories (validated cleanly in router)
        return v


class CaptureUpdateRequest(BaseModel):
    raw_text: str = Field(min_length=1, max_length=8000)
    domain: Optional[Literal["personal", "business", "both"]] = None
    visibility: Optional[Literal["private", "business_workspace", "shareable"]] = None
    pillar_hint: Optional[str] = Field(default=None, max_length=40)
    is_pinned: Optional[bool] = None
    extraction_mode: Literal["instant", "auto"] = "auto"


class CapturePinRequest(BaseModel):
    is_pinned: Optional[bool] = None


class CaptureSuggestRequest(BaseModel):
    raw_text: str = Field(default="", max_length=4000)
    domain: Literal["personal", "business", "both"] = "personal"


class CardDescriptorItem(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=100)
    context: str = Field(default="", max_length=200)


class CardDescriptionsRequest(BaseModel):
    section: Literal["journal", "analytics", "business"]
    cards: list[CardDescriptorItem] = Field(min_length=1, max_length=24)


class SemanticAskRequest(BaseModel):
    query: str = Field(min_length=1, max_length=300)
    limit: int = Field(default=8, ge=1, le=20)


class ThemeBriefRequest(BaseModel):
    pillar: str = Field(default="all", max_length=64)


class SignalStatusUpdateRequest(BaseModel):
    status: Literal["active", "in_progress", "resolved", "archived"]


class DecisionCreateRequest(BaseModel):
    entry_date: Optional[date] = None
    domain: Literal["personal", "business", "both"] = "business"
    title: str = Field(min_length=3, max_length=240)
    rationale: Optional[str] = Field(default=None, max_length=2000)
    expected_outcome: Optional[str] = Field(default=None, max_length=1000)
    confidence_score: int = Field(default=7, ge=1, le=10)
    review_days: int = Field(default=30, ge=1, le=365)


class DecisionReviewRequest(BaseModel):
    actual_outcome: str = Field(min_length=2, max_length=2000)
    outcome_score: int = Field(ge=1, le=5)


class StudioUpdateRequest(BaseModel):
    studio_config: Optional[dict[str, Any]] = None
    pillars_config: Optional[list[dict[str, Any]]] = None


class FestiveSeasonGuideRequest(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    notes: str = Field(default="", max_length=240)


class SignalOut(BaseModel):
    id: str
    capture_id: str
    entry_date: date
    pillar: str
    domain: str
    signal_type: str
    title: str
    detail: Optional[str] = None
    sentiment: float
    energy_impact: int
    business_value_score: int
    status: str
    tags: list[str]


class CaptureOut(BaseModel):
    id: str
    entry_date: date
    captured_at: datetime
    modality: str
    raw_text: Optional[str] = None
    transcript: Optional[str] = None
    media_url: Optional[str] = None
    audio_duration_sec: Optional[int] = None
    domain: str
    visibility: str
    enrichment_status: str = "done"
    sentiment_score: Optional[float] = None
    is_pinned: bool = False
    signals: list[SignalOut] = []


class DailyChapterOut(BaseModel):
    id: str
    entry_date: date
    sleep_hours: Optional[float] = None
    energy_am: Optional[int] = None
    clarity_am: Optional[int] = None
    mood_pm: Optional[int] = None
    focus_pm: Optional[int] = None
    stress_pm: Optional[int] = None
    fulfillment_pm: Optional[int] = None
    deep_work_hours: Optional[float] = None
    top_outcomes: list[dict[str, Any]] = []
    headline: Optional[str] = None
    cover_image_url: Optional[str] = None
    sentiment_avg: Optional[float] = None
    dominant_pillar: Optional[str] = None
    captures: list[CaptureOut] = []


class SnapshotImportRequest(BaseModel):
    snapshot: dict[str, Any]
    restore_preferences: bool = False


class ThemeArchiveRequest(BaseModel):
    pillar_id: str = Field(min_length=1, max_length=40)


class ThemeRestoreRequest(BaseModel):
    pillar_id: str = Field(min_length=1, max_length=40)


class ThemePermanentDeleteRequest(BaseModel):
    pillar_id: str = Field(min_length=1, max_length=40)
    confirm_name: str = Field(min_length=1, max_length=60)
    password: Optional[str] = Field(default=None, max_length=128)
