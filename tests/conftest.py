"""Pytest fixtures providing isolated temporary database and ASGI test client."""

from __future__ import annotations

import os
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
    monkeypatch.setenv("ENCRYPTION_KEYS", Fernet.generate_key().decode("utf-8"))
    monkeypatch.setenv("SESSION_SECRET", "test-session-secret-key-for-hmac-signing-2027")
    monkeypatch.setenv("BLIND_INDEX_SECRET", "test-blind-index-secret-key-2027")
    monkeypatch.setenv("UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("DATA_DIR", str(tmp_path))

    from app.config import get_settings
    from app.security import reset_vault_cache

    get_settings.cache_clear()
    reset_vault_cache()
    yield db_path
    get_settings.cache_clear()
    reset_vault_cache()
