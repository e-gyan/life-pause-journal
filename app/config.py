"""Flexible environment configuration for Life Pause Journal and Neon services."""

from __future__ import annotations

import json
import os
import secrets
from functools import lru_cache
from pathlib import Path
from typing import List

from cryptography.fernet import Fernet
from pydantic_settings import BaseSettings, SettingsConfigDict

from app import ROOT_DIR

PLATFORM_SECRET_FIELDS: dict[str, str] = {
    "DATABASE_URL": "database_url",
    "DATABASE_URL_UNPOOLED": "database_url_unpooled",
    "ENCRYPTION_KEYS": "encryption_keys",
    "SESSION_SECRET": "session_secret",
    "BLIND_INDEX_SECRET": "blind_index_secret",
    "GEMINI_API_KEY": "gemini_api_key",
    "GOOGLE_API_KEY": "google_api_key",
    "NEON_REALTIME_SECRET": "neon_realtime_secret",
    "NEON_AI_GATEWAY_TOKEN": "neon_ai_gateway_token",
    "AWS_ACCESS_KEY_ID": "aws_access_key_id",
    "AWS_SECRET_ACCESS_KEY": "aws_secret_access_key",
    "AWS_ENDPOINT_URL_S3": "aws_endpoint_url_s3",
    "AWS_ENDPOINT_URL": "aws_endpoint_url",
    "AWS_REGION": "aws_region",
    "NEON_STORAGE_BUCKET": "neon_storage_bucket",
    "NEON_LIBRARY_BUCKET": "neon_library_bucket",
    "API_BIBLE_KEY": "api_bible_key",
    "ESV_API_KEY": "esv_api_key",
    "GOOGLE_CLIENT_ID": "google_client_id",
    "GOOGLE_CLIENT_SECRET": "google_client_secret",
}


def _clean_secret_value(raw: str) -> str:
    return raw.strip().strip('"').strip("'").strip()


def _read_secret_file(path: Path) -> str:
    try:
        if path.is_file():
            return _clean_secret_value(path.read_text(encoding="utf-8"))
    except OSError:
        return ""
    return ""


def _load_platform_secret_files() -> tuple[dict[str, str], list[str]]:
    """Read secrets from <VAR>_FILE pointers or platform secret mount dirs (/etc/secrets, /run/secrets)."""
    overrides: dict[str, str] = {}
    loaded_from_files: list[str] = []

    mount_dirs: list[Path] = []
    custom_dir = os.getenv("SECRETS_DIR", "").strip()
    if custom_dir:
        mount_dirs.append(Path(custom_dir))
    mount_dirs.extend([Path("/etc/secrets"), Path("/run/secrets")])

    for env_name, field_name in PLATFORM_SECRET_FIELDS.items():
        # Explicit environment variables always take precedence over mounted files
        if _clean_secret_value(os.getenv(env_name, "")):
            continue

        file_ptr = os.getenv(f"{env_name}_FILE", "").strip()
        if file_ptr:
            val = _read_secret_file(Path(file_ptr))
            if val:
                overrides[field_name] = val
                loaded_from_files.append(env_name)
                continue

        for mdir in mount_dirs:
            if not mdir.is_dir():
                continue
            for candidate in (mdir / env_name, mdir / env_name.lower()):
                val = _read_secret_file(candidate)
                if val:
                    overrides[field_name] = val
                    loaded_from_files.append(env_name)
                    break
            if field_name in overrides:
                break

    return overrides, loaded_from_files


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
    api_bible_key: str = ""
    esv_api_key: str = ""
    neon_realtime_url: str = ""
    neon_realtime_secret: str = ""

    # Neon Object Storage (S3-compatible)
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    aws_endpoint_url_s3: str = ""
    aws_endpoint_url: str = ""
    aws_region: str = "auto"
    neon_storage_bucket: str = "uploads"
    neon_library_bucket: str = "daily-pause"
    neon_bibles_prefix: str = "bibles/"
    neon_dictionaries_prefix: str = "dictionary/"

    # Optional Google Name-Only OAuth 2.0 (fetches strictly full name; no email or photo)
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = ""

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
    bible_modules_dir: Path = ROOT_DIR / "data" / "bible_modules"
    max_upload_mb: int = 15
    max_bible_module_mb: int = 35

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

    def is_google_oauth_enabled(self) -> bool:
        return bool(self.google_client_id.strip() and self.google_client_secret.strip())

    def resolved_gemini_api_key(self) -> str:
        return _clean_secret_value(self.gemini_api_key) or _clean_secret_value(self.google_api_key)

    def is_gemini_enabled(self) -> bool:
        return bool(self.resolved_gemini_api_key())

    def is_neon_ai_gateway_enabled(self) -> bool:
        return bool(self.neon_ai_gateway_base_url.strip() and self.neon_ai_gateway_token.strip())

    def resolved_s3_endpoint(self) -> str:
        return _clean_secret_value(self.aws_endpoint_url_s3) or _clean_secret_value(self.aws_endpoint_url)

    def resolved_s3_access_key(self) -> str:
        return _clean_secret_value(self.aws_access_key_id)

    def resolved_s3_secret_key(self) -> str:
        return _clean_secret_value(self.aws_secret_access_key)

    def resolved_s3_region(self) -> str:
        return _clean_secret_value(self.aws_region) or "auto"

    def missing_object_storage_env(self) -> List[str]:
        missing: List[str] = []
        if not self.resolved_s3_endpoint():
            missing.append("AWS_ENDPOINT_URL_S3")
        if not self.resolved_s3_access_key():
            missing.append("AWS_ACCESS_KEY_ID")
        if not self.resolved_s3_secret_key():
            missing.append("AWS_SECRET_ACCESS_KEY")
        return missing

    def is_object_storage_enabled(self) -> bool:
        return not self.missing_object_storage_env()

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
        self.bible_modules_dir.mkdir(parents=True, exist_ok=True)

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
        if not _clean_secret_value(self.session_secret):
            missing.append("SESSION_SECRET")
        if not _clean_secret_value(self.blind_index_secret):
            missing.append("BLIND_INDEX_SECRET")
        return missing

    def secrets_source_label(self) -> str:
        """Describe where active secrets were loaded from without revealing values."""
        if self.app_env.lower() != "production":
            return "development_local"
        if self.missing_production_secrets():
            return "production_missing"
        file_keys = getattr(self, "_secret_file_keys", [])
        if file_keys:
            required = {"ENCRYPTION_KEYS", "SESSION_SECRET", "BLIND_INDEX_SECRET"}
            if required.issubset(set(file_keys)):
                return "production_secret_files"
            return "production_env_and_files"
        return "production_env"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    is_prod = os.getenv("APP_ENV", "").strip().lower() == "production"
    file_overrides, loaded_from_files = _load_platform_secret_files()
    if is_prod:
        # Production strictly reads platform environment variables and mounted secret files; never local .env files
        settings = Settings(_env_file=None, **file_overrides)
    else:
        settings = Settings(**file_overrides)
    object.__setattr__(settings, "_secret_file_keys", loaded_from_files)
    settings.ensure_directories()
    return settings
