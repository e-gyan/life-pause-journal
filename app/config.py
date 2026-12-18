"""Flexible environment configuration for Life Pause Journal and Neon services."""

from __future__ import annotations

import json
import secrets
from functools import lru_cache
from pathlib import Path
from typing import List

from cryptography.fernet import Fernet
from pydantic_settings import BaseSettings, SettingsConfigDict

from app import ROOT_DIR


class Settings(BaseSettings):
    """Central settings loaded from environment variables, .env, and .env.local."""

    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), str(ROOT_DIR / ".env.local")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Life Pause Journal"
    app_env: str = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    debug: bool = False

    # Flexible database URL: defaults to swift SQLite WAL; supports Neon Lakebase Postgres
    database_url: str = f"sqlite+aiosqlite:///{(ROOT_DIR / 'data' / 'life_pause.db').as_posix()}"
    database_url_unpooled: str = ""

    # Neon branch metadata
    neon_branch: str = ""
    neon_branch_id: str = ""

    # Neon Managed Auth
    neon_auth_base_url: str = ""
    neon_auth_jwks_url: str = ""

    # Neon AI Gateway
    neon_ai_gateway_base_url: str = ""
    neon_ai_gateway_token: str = ""
    neon_ai_gateway_model: str = "openai/gpt-4o-mini"

    # Neon Functions
    neon_function_host_suffix: str = ""
    neon_function_slug: str = "pulse"

    # Neon Realtime
    neon_realtime_url: str = ""
    neon_realtime_secret: str = ""

    # Neon Object Storage (S3-compatible)
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    aws_endpoint_url_s3: str = ""
    aws_region: str = "auto"
    neon_storage_bucket: str = "uploads"

    # Security and PII Encryption
    encryption_keys: str = ""
    session_secret: str = ""
    blind_index_secret: str = ""
    session_cookie_secure: bool = False
    session_ttl_hours: int = 168
    login_rate_limit_max_attempts: int = 5
    login_rate_limit_window_sec: int = 300

    # Optional AI enrichment provider ("auto", "gemini", "neon", "local")
    ai_provider: str = "auto"
    gemini_api_key: str = ""
    google_api_key: str = ""
    gemini_model: str = "gemini-4-carbon"
    gemini_transcribe_model: str = "gemini-transcribe-1"
    gemini_embedding_model: str = "gemini-embedding-2"
    embedding_dimensions: int = 768
    gemini_thinking_level: str = "high"
    gemini_suggest_thinking_level: str = "low"

    # Paths
    config_dir: Path = ROOT_DIR / "config"
    data_dir: Path = ROOT_DIR / "data"
    upload_dir: Path = ROOT_DIR / "data" / "uploads"
    max_upload_mb: int = 15

    # Demo Setup (strictly disabled when APP_ENV=production)
    enable_demo_seed: bool = True
    demo_email: str = "demo@lifepause.app"
    demo_password: str = "LifePause2027!"
    demo_full_name: str = "Avery Morgan"

    def is_demo_allowed(self) -> bool:
        return self.enable_demo_seed and self.app_env.lower() not in {"production", "testing"}

    def is_postgres(self) -> bool:
        low = self.database_url.strip().lower()
        return low.startswith("postgres://") or low.startswith("postgresql://") or low.startswith("postgresql+")

    def is_neon_auth_enabled(self) -> bool:
        return bool(self.neon_auth_base_url.strip() and self.neon_auth_jwks_url.strip())

    def resolved_gemini_api_key(self) -> str:
        return self.gemini_api_key.strip() or self.google_api_key.strip()

    def is_gemini_enabled(self) -> bool:
        return bool(self.resolved_gemini_api_key())

    def is_neon_ai_gateway_enabled(self) -> bool:
        return bool(self.neon_ai_gateway_base_url.strip() and self.neon_ai_gateway_token.strip())

    def is_object_storage_enabled(self) -> bool:
        return bool(
            self.aws_endpoint_url_s3.strip()
            and self.aws_access_key_id.strip()
            and self.aws_secret_access_key.strip()
        )

    def is_neon_realtime_enabled(self) -> bool:
        return bool(self.neon_realtime_url.strip() and self.neon_realtime_secret.strip())

    def neon_function_url(self, slug: str | None = None) -> str | None:
        branch_id = self.neon_branch_id.strip()
        suffix = self.neon_function_host_suffix.strip().lstrip(".")
        target_slug = (slug or self.neon_function_slug).strip()
        if not branch_id or not suffix or not target_slug:
            return None
        return f"https://{branch_id}-{target_slug}.{suffix}"

    def ensure_directories(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.upload_dir.mkdir(parents=True, exist_ok=True)

    def _load_or_create_dev_secrets(self) -> dict[str, str]:
        if self.app_env.lower() == "production":
            raise RuntimeError(
                "Production mode requires ENCRYPTION_KEYS, SESSION_SECRET, and BLIND_INDEX_SECRET."
            )
        self.ensure_directories()
        secret_file = self.data_dir / ".dev_secrets.json"
        if secret_file.exists():
            return json.loads(secret_file.read_text(encoding="utf-8"))
        generated = {
            "encryption_key": Fernet.generate_key().decode("utf-8"),
            "session_secret": secrets.token_urlsafe(48),
            "blind_index_secret": secrets.token_urlsafe(48),
        }
        secret_file.write_text(json.dumps(generated, indent=2), encoding="utf-8")
        return generated

    def resolved_encryption_keys(self) -> List[bytes]:
        raw = [k.strip().strip('"').strip("'") for k in self.encryption_keys.split(",") if k.strip().strip('"').strip("'")]
        if raw:
            return [k.encode("utf-8") for k in raw]
        return [self._load_or_create_dev_secrets()["encryption_key"].encode("utf-8")]

    def resolved_session_secret(self) -> bytes:
        val = self.session_secret.strip().strip('"').strip("'")
        if val:
            return val.encode("utf-8")
        return self._load_or_create_dev_secrets()["session_secret"].encode("utf-8")

    def resolved_blind_index_secret(self) -> bytes:
        val = self.blind_index_secret.strip().strip('"').strip("'")
        if val:
            return val.encode("utf-8")
        return self._load_or_create_dev_secrets()["blind_index_secret"].encode("utf-8")

    def missing_production_secrets(self) -> List[str]:
        """Return names of required secrets that are unset in production mode."""
        if self.app_env.lower() != "production":
            return []
        missing: List[str] = []
        if not [k.strip().strip('"').strip("'") for k in self.encryption_keys.split(",") if k.strip().strip('"').strip("'")]:
            missing.append("ENCRYPTION_KEYS")
        if not self.session_secret.strip().strip('"').strip("'"):
            missing.append("SESSION_SECRET")
        if not self.blind_index_secret.strip().strip('"').strip("'"):
            missing.append("BLIND_INDEX_SECRET")
        return missing


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_directories()
    return settings
