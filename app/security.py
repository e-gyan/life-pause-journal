"""Industry-standard PII encryption, password hashing, and signed session security."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
from collections import deque
from typing import Any, Optional

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from app.config import get_settings

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"\b(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?)\d{3}[\s.-]?\d{4}\b")


class PIIVault:
    """Field-level authenticated encryption with MultiFernet key rotation and envelope DEK support."""

    def __init__(self, keys: list[bytes], blind_secret: bytes) -> None:
        self._keys = list(keys)
        self._fernet = MultiFernet([Fernet(k) for k in self._keys])
        self._blind_secret = blind_secret

    @property
    def raw_keys(self) -> list[bytes]:
        return list(self._keys)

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

    def wrap_dek(self, dek: bytes) -> str:
        """Wrap a per-user Data Encryption Key (DEK) using the application KEK."""
        return self._fernet.encrypt(dek).decode("utf-8")

    def unwrap_dek(self, wrapped_dek: str) -> bytes:
        """Unwrap a per-user DEK using the application KEK."""
        try:
            return self._fernet.decrypt(wrapped_dek.encode("utf-8"))
        except InvalidToken as exc:
            raise ValueError("Unable to unwrap tenant encryption key.") from exc

    def for_user_dek(self, wrapped_dek: Optional[str]) -> "PIIVault":
        """Build a tenant-scoped vault encrypting with the user DEK and decrypting DEK or legacy KEK."""
        if not wrapped_dek:
            return self
        dek = self.unwrap_dek(wrapped_dek)
        return PIIVault(keys=[dek, *self._keys], blind_secret=self._blind_secret)


def generate_wrapped_dek() -> tuple[bytes, str]:
    """Generate a fresh 32-byte Fernet DEK and return (raw_dek, kek_wrapped_dek)."""
    dek = Fernet.generate_key()
    return dek, get_vault().wrap_dek(dek)


def get_user_vault(user: Any) -> PIIVault:
    """Return the user's envelope-encrypted vault (or master KEK vault for legacy accounts)."""
    kek_vault = get_vault()
    wrapped = getattr(user, "dek_wrapped", None)
    if not wrapped:
        return kek_vault
    return kek_vault.for_user_dek(wrapped)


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


def create_session_token(
    user_id: str,
    *,
    token_version: int = 1,
    legal_gate_aware: bool = True,
) -> tuple[str, str]:
    """Create signed session token (with revocation version and legal-gate epoch marker) and paired CSRF token."""
    settings = get_settings()
    now = int(time.time())
    csrf_token = secrets.token_urlsafe(24)
    payload = {
        "sub": user_id,
        "iat": now,
        "exp": now + settings.session_ttl_hours * 3600,
        "jti": secrets.token_hex(12),
        "csrf": csrf_token,
        "ver": int(token_version or 1),
    }
    if legal_gate_aware:
        payload["lg"] = 1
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


class LoginRateLimiter:
    """In-memory sliding-window brute-force guard for authentication endpoints."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}

    def _prune(self, bucket: deque[float], cutoff: float) -> None:
        while bucket and bucket[0] < cutoff:
            bucket.popleft()

    def check(self, *, client_ip: str, email_hash: str) -> tuple[bool, int]:
        """Return (is_allowed, retry_after_seconds)."""
        settings = get_settings()
        max_attempts = max(1, int(settings.login_rate_limit_max_attempts))
        window = max(10, int(settings.login_rate_limit_window_sec))
        now = time.monotonic()
        cutoff = now - window

        keys = [
            f"ip_email:{client_ip}:{email_hash}",
            f"ip:{client_ip}",
        ]
        limits = [max_attempts, max_attempts * 3]

        with self._lock:
            for key, limit in zip(keys, limits):
                bucket = self._buckets.get(key)
                if not bucket:
                    continue
                self._prune(bucket, cutoff)
                if len(bucket) >= limit:
                    retry_after = max(1, int(window - (now - bucket[0])) + 1)
                    return False, retry_after
        return True, 0

    def record_failure(self, *, client_ip: str, email_hash: str) -> int:
        """Record a failed login attempt and return remaining attempts for this email/IP."""
        settings = get_settings()
        max_attempts = max(1, int(settings.login_rate_limit_max_attempts))
        window = max(10, int(settings.login_rate_limit_window_sec))
        now = time.monotonic()
        cutoff = now - window

        with self._lock:
            for key in (f"ip_email:{client_ip}:{email_hash}", f"ip:{client_ip}"):
                bucket = self._buckets.setdefault(key, deque())
                self._prune(bucket, cutoff)
                bucket.append(now)
            pair_count = len(self._buckets[f"ip_email:{client_ip}:{email_hash}"])
            return max(0, max_attempts - pair_count)

    def clear(self, *, client_ip: str, email_hash: str) -> None:
        with self._lock:
            self._buckets.pop(f"ip_email:{client_ip}:{email_hash}", None)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


_login_limiter = LoginRateLimiter()


def get_login_rate_limiter() -> LoginRateLimiter:
    return _login_limiter


def reset_login_rate_limiter() -> None:
    _login_limiter.reset()
