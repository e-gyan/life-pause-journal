"""Industry-standard PII encryption, password hashing, and signed session security."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import time
from typing import Any, Optional

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from app.config import get_settings

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"\b(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?)\d{3}[\s.-]?\d{4}\b")


class PIIVault:
    """Field-level authenticated encryption with MultiFernet key rotation support."""

    def __init__(self, keys: list[bytes], blind_secret: bytes) -> None:
        self._fernet = MultiFernet([Fernet(k) for k in keys])
        self._blind_secret = blind_secret

    def encrypt(self, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return self._fernet.encrypt(value.encode("utf-8")).decode("utf-8")

    def decrypt(self, token: Optional[str]) -> Optional[str]:
        if token is None:
            return None
        try:
            return self._fernet.decrypt(token.encode("utf-8")).decode("utf-8")
        except InvalidToken as exc:
            raise ValueError("Unable to decrypt protected field.") from exc

    def rotate(self, token: str) -> str:
        """Re-encrypt an existing ciphertext using the primary active key."""
        return self._fernet.rotate(token.encode("utf-8")).decode("utf-8")

    def blind_index(self, value: str) -> str:
        """Deterministic keyed HMAC-SHA256 index for encrypted equality lookup."""
        normalized = value.strip().lower().encode("utf-8")
        return hmac.new(self._blind_secret, normalized, hashlib.sha256).hexdigest()


_vault_cache: Optional[PIIVault] = None


def get_vault() -> PIIVault:
    global _vault_cache
    if _vault_cache is None:
        settings = get_settings()
        _vault_cache = PIIVault(
            keys=settings.resolved_encryption_keys(),
            blind_secret=settings.resolved_blind_index_secret(),
        )
    return _vault_cache


def reset_vault_cache() -> None:
    global _vault_cache
    _vault_cache = None


def hash_password(password: str) -> str:
    """Hash password using memory-hard scrypt with unique 16-byte salt."""
    salt = secrets.token_bytes(16)
    n_cost, r_block, p_parallel = 16384, 8, 1
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=n_cost,
        r=r_block,
        p=p_parallel,
        dklen=32,
    )
    salt_b64 = base64.urlsafe_b64encode(salt).decode("ascii")
    hash_b64 = base64.urlsafe_b64encode(derived).decode("ascii")
    return f"scrypt${n_cost}${r_block}${p_parallel}${salt_b64}${hash_b64}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify password in constant time against stored scrypt hash."""
    try:
        scheme, n_s, r_s, p_s, salt_b64, hash_b64 = stored_hash.split("$")
        if scheme != "scrypt":
            return False
        salt = base64.urlsafe_b64decode(salt_b64.encode("ascii"))
        expected = base64.urlsafe_b64decode(hash_b64.encode("ascii"))
        candidate = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n_s),
            r=int(r_s),
            p=int(p_s),
            dklen=len(expected),
        )
        return hmac.compare_digest(candidate, expected)
    except Exception:
        return False


def create_session_token(user_id: str) -> tuple[str, str]:
    """Create signed session token and paired CSRF token."""
    settings = get_settings()
    now = int(time.time())
    csrf_token = secrets.token_urlsafe(24)
    payload = {
        "sub": user_id,
        "iat": now,
        "exp": now + settings.session_ttl_hours * 3600,
        "jti": secrets.token_hex(12),
        "csrf": csrf_token,
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    body = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(settings.resolved_session_secret(), body.encode("ascii"), hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")
    return f"{body}.{sig_b64}", csrf_token


def verify_session_token(token: str) -> Optional[dict[str, Any]]:
    """Verify HMAC signature and expiration on a session token."""
    try:
        body, sig_b64 = token.split(".", 1)
        settings = get_settings()
        expected_sig = hmac.new(
            settings.resolved_session_secret(),
            body.encode("ascii"),
            hashlib.sha256,
        ).digest()
        expected_b64 = base64.urlsafe_b64encode(expected_sig).decode("ascii").rstrip("=")
        if not hmac.compare_digest(sig_b64, expected_b64):
            return None
        padded = body + "=" * (-len(body) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def redact_pii(text: str) -> str:
    """Mask email and phone patterns before writing operational audit logs."""
    cleaned = EMAIL_RE.sub("[redacted-email]", text)
    cleaned = PHONE_RE.sub("[redacted-phone]", cleaned)
    return cleaned
