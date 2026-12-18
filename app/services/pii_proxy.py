"""Reversible, ephemeral PII redaction proxy for outbound external AI requests.

Masks sensitive identifiers (emails, phone numbers, government IDs, payment/account numbers,
URL secrets, and optional user-defined confidential terms) into deterministic placeholders
before text leaves the server, then restores them locally after the AI responds.
"""

from __future__ import annotations

import re
from typing import Any, Iterable

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?)\d{3}[\s.-]?\d{4}(?!\w)")
GOV_ID_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
ACCOUNT_RE = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")
URL_SECRET_RE = re.compile(
    r"(?i)\b(?:bearer\s+[A-Za-z0-9._~+/=-]{12,}|(?:api[_-]?key|token|secret|password)\s*[=:]\s*[^\s,;\"']{6,})"
)


class PIIRedactionSession:
    """Per-request in-memory PII tokenizer; never logs or persists raw mappings."""

    def __init__(self, extra_confidential_terms: Iterable[str] | None = None) -> None:
        self._value_to_token: dict[str, str] = {}
        self._token_to_value: dict[str, str] = {}
        self._counters: dict[str, int] = {}
        self._extra_terms: list[str] = sorted(
            {t.strip() for t in (extra_confidential_terms or []) if t and len(t.strip()) >= 3},
            key=len,
            reverse=True,
        )

    @property
    def redacted_count(self) -> int:
        return len(self._token_to_value)

    def _token_for(self, category: str, original: str) -> str:
        existing = self._value_to_token.get(original)
        if existing is not None:
            return existing
        idx = self._counters.get(category, 0) + 1
        self._counters[category] = idx
        token = f"[{category}_{idx}]"
        self._value_to_token[original] = token
        self._token_to_value[token] = original
        return token

    def mask(self, text: str) -> str:
        """Replace sensitive PII patterns in text with reversible placeholders."""
        if not text:
            return text
        masked = text

        for term in self._extra_terms:
            pattern = re.compile(rf"(?i)\b{re.escape(term)}\b")
            masked = pattern.sub(lambda m: self._token_for("CONFIDENTIAL", m.group(0)), masked)

        for category, pattern in [
            ("SECRET", URL_SECRET_RE),
            ("EMAIL", EMAIL_RE),
            ("GOV_ID", GOV_ID_RE),
            ("ACCOUNT", ACCOUNT_RE),
            ("PHONE", PHONE_RE),
        ]:
            masked = pattern.sub(lambda m, cat=category: self._token_for(cat, m.group(0)), masked)

        return masked

    def restore_text(self, text: str) -> str:
        """Restore placeholders back to original values locally."""
        if not text or not self._token_to_value:
            return text
        restored = text
        for token, original in self._token_to_value.items():
            if token in restored:
                restored = restored.replace(token, original)
        return restored

    def restore_obj(self, value: Any) -> Any:
        """Recursively restore placeholders across dicts, lists, and strings."""
        if isinstance(value, str):
            return self.restore_text(value)
        if isinstance(value, list):
            return [self.restore_obj(item) for item in value]
        if isinstance(value, dict):
            return {self.restore_text(str(k)) if isinstance(k, str) else k: self.restore_obj(v) for k, v in value.items()}
        return value
