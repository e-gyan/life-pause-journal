"""Pytest fixtures providing isolated temporary database and ASGI test client."""

from __future__ import annotations

from pathlib import Path

import pytest
from cryptography.fernet import Fernet


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db_path = tmp_path / "test_journal.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("APP_ENV", "testing")
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("DATABASE_URL_UNPOOLED", "")
    monkeypatch.setenv("ENCRYPTION_KEYS", Fernet.generate_key().decode("utf-8"))
    monkeypatch.setenv("SESSION_SECRET", "test-session-secret-key-for-hmac-signing-2027")
    monkeypatch.setenv("BLIND_INDEX_SECRET", "test-blind-index-secret-key-2027")
    monkeypatch.setenv("UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("DATA_DIR", str(tmp_path))

    # Isolate unit tests from .env.local Neon cloud services
    monkeypatch.setenv("NEON_BRANCH", "")
    monkeypatch.setenv("NEON_BRANCH_ID", "")
    monkeypatch.setenv("NEON_AUTH_BASE_URL", "")
    monkeypatch.setenv("NEON_AUTH_JWKS_URL", "")
    monkeypatch.setenv("NEON_AI_GATEWAY_BASE_URL", "")
    monkeypatch.setenv("NEON_AI_GATEWAY_TOKEN", "")
    monkeypatch.setenv("NEON_FUNCTION_HOST_SUFFIX", "")
    monkeypatch.setenv("NEON_REALTIME_URL", "")
    monkeypatch.setenv("NEON_REALTIME_SECRET", "")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "")
    monkeypatch.setenv("AWS_ENDPOINT_URL_S3", "")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("GOOGLE_API_KEY", "")
    monkeypatch.setenv("AI_PROVIDER", "local")

    from app.config import get_settings
    from app.security import reset_login_rate_limiter, reset_vault_cache
    from app.services.fast_cache import clear_all_fast_cache
    from app.services.neon_auth import reset_jwks_cache
    from app.services.storage import reset_storage_client_cache

    get_settings.cache_clear()
    reset_vault_cache()
    reset_login_rate_limiter()
    clear_all_fast_cache()
    reset_jwks_cache()
    reset_storage_client_cache()
    yield db_path
    get_settings.cache_clear()
    reset_vault_cache()
    reset_login_rate_limiter()
    clear_all_fast_cache()
    reset_jwks_cache()
    reset_storage_client_cache()
