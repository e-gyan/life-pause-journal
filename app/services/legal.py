"""Versioned Terms of Service, Privacy Policy, and AI and Data Notice tailored to Life Pause Journal."""

from __future__ import annotations

from typing import Any

CURRENT_TERMS_VERSION = "2027.1"
TERMS_EFFECTIVE_DATE = "January 1, 2027"


def user_needs_terms_acceptance(user: Any) -> bool:
    """Return True when a user has not yet agreed to the active legal policy version."""
    accepted = str(getattr(user, "terms_accepted_version", "") or "").strip()
    return accepted != CURRENT_TERMS_VERSION


def get_legal_policies_document() -> dict[str, Any]:
    """Return the canonical, plain-language legal policies presented prior to onboarding."""
    return {
        "version": CURRENT_TERMS_VERSION,
        "effective_date": TERMS_EFFECTIVE_DATE,
        "platform_name": "Life Pause Journal",
        "highlights": [
            "You own 100% of every journal entry, voice note, photo, and decision you record.",
            "Personal reflections are encrypted at rest with a dedicated per-user encryption key.",
            "Google sign-in fetches strictly your full name only; never your email address or profile photo.",
            "We never sell, rent, or share your personal writing with advertisers or data brokers.",
            "Export your full record or permanently erase your account at any time.",
        ],
        "tabs": [
            {
                "id": "terms",
                "title": "Terms of Service",
                "summary": "Clear rules governing your use of Life Pause Journal, content ownership, and account care.",
                "sections": [
                    {
                        "heading": "1. Acceptance and Scope",
                        "body": (
                            "By creating an account, signing in, and selecting Agree, you enter into a binding agreement "
                            "with Life Pause Journal governing your access to the web and mobile Progressive Web Application. "
                            "If you do not agree to these terms, select Sign Out and discontinue use."
                        ),
                    },
                    {
                        "heading": "2. Your Ownership of Journal Content",
                        "body": (
                            "You retain full ownership and intellectual property rights over every journal entry, voice memo, "
                            "photograph, Life Theme, outcome, and business decision you create. You grant Life Pause Journal "
                            "only the limited technical permission needed to encrypt, store, sync, and display your records back to you."
                        ),
                    },
                    {
                        "heading": "3. Account Security and Personal Responsibility",
                        "body": (
                            "You are responsible for safeguarding your login credentials, optional Quick Privacy PIN, and device access. "
                            "You may sign out all other devices or rotate your personal encryption key at any time inside Design Studio."
                        ),
                    },
                    {
                        "heading": "4. Offline Bible and Dictionary Modules",
                        "body": (
                            "When you import personal MySword Bible (.bbl.mybible) or Dictionary (.dct.mybible) files, "
                            "those files remain isolated to your private account. You confirm that you hold lawful personal rights "
                            "to use any file you upload and agree not to redistribute copyrighted works through the platform."
                        ),
                    },
                    {
                        "heading": "5. Acceptable Use and Service Continuity",
                        "body": (
                            "You agree to use the platform lawfully for personal reflection and professional productivity, "
                            "and not to attempt unauthorized access, security bypasses, or service disruption. "
                            "The platform is provided on an as-available basis with offline-first local caching and export tools; "
                            "we recommend keeping periodic JSON exports for long-term personal archival."
                        ),
                    },
                    {
                        "heading": "6. Policy Updates",
                        "body": (
                            "When material changes are made to these terms or privacy commitments, existing members are signed out "
                            "and asked to sign in again to review and agree to the updated version before continuing."
                        ),
                    },
                ],
            },
            {
                "id": "privacy",
                "title": "Privacy Policy",
                "summary": "How your personal information is minimized, encrypted, isolated, and placed under your control.",
                "sections": [
                    {
                        "heading": "1. Minimal Personal Data Collected",
                        "body": (
                            "For email registration, we collect your full name, email address, role, timezone, and a salted scrypt "
                            "password hash. For Google account sign-in, we request only the minimal openid and profile scope and "
                            "fetch strictly your full name plus a one-way keyed hash of your Google subject ID to recognize your return. "
                            "We never request, read, or store your Google email address, profile photo, contacts, or calendar."
                        ),
                    },
                    {
                        "heading": "2. Per-User Envelope Encryption and Isolation",
                        "body": (
                            "Sensitive fields (including your name, email, journal entries, voice transcripts, signal notes, "
                            "decisions, and weekly reviews) are encrypted at rest using a dedicated per-user Data Encryption Key (DEK) "
                            "wrapped by the platform master key. Login lookups use a keyed HMAC blind index rather than plaintext email indexes. "
                            "Every database query, media file, and uploaded Bible module is strictly isolated by your user account."
                        ),
                    },
                    {
                        "heading": "3. Offline Storage and Quick Privacy Lock",
                        "body": (
                            "To support swift offline writing, recent views and pending entries are cached in your browser's local "
                            "IndexedDB storage and wiped automatically whenever you Sign Out or erase your account. "
                            "Optional PIN and device Biometric Passkey locks stay strictly on your local device."
                        ),
                    },
                    {
                        "heading": "4. Zero Sale and Zero Advertising",
                        "body": (
                            "Life Pause Journal does not sell, rent, broker, or disclose your journal records or personal data "
                            "to advertisers, data brokers, or third-party marketing networks."
                        ),
                    },
                    {
                        "heading": "5. Your Rights (GDPR, CCPA, and Global Standards)",
                        "body": (
                            "At any time inside Design Studio -> Privacy Vault, you may download a complete portable JSON export "
                            "(GDPR Article 20), restore a snapshot, rotate your personal encryption key, revoke active sessions across "
                            "all devices, or permanently erase your account, encrypted records, media, and uploaded modules (GDPR Article 17)."
                        ),
                    },
                ],
            },
            {
                "id": "ai_data",
                "title": "AI and Data Notice",
                "summary": "Clear boundaries for optional AI intelligence, scripture lookups, and audit logs.",
                "sections": [
                    {
                        "heading": "1. Optional AI Intelligence and PII Redaction",
                        "body": (
                            "AI features (signal extraction, smart tag suggestions, voice transcription, semantic search, and weekly briefs) "
                            "are optional and designed for privacy. Before any permitted text leaves the server for AI processing, "
                            "our reversible PII Redaction Proxy masks emails, phone numbers, account numbers, and URL secrets; "
                            "AI calls request zero provider retention (store=False) and fall back cleanly to local NLP offline."
                        ),
                    },
                    {
                        "heading": "2. Your AI Consent Controls",
                        "body": (
                            "Inside Design Studio -> Privacy Vault, you can activate Local-Only AI Mode (strictly zero external AI calls) "
                            "or Exclude Private Entries from External AI so personal reflections never leave your server."
                        ),
                    },
                    {
                        "heading": "3. Scripture Lookup Privacy",
                        "body": (
                            "Tapping a detected scripture reference checks your offline MySword modules first. "
                            "When a cloud Bible service is queried, only the clean citation (for example, John 16:2) is sent; "
                            "none of your journal writing or identity leaves the server. External Bible Gateway links open in a new tab "
                            "under Bible Gateway's own terms and privacy policy."
                        ),
                    },
                    {
                        "heading": "4. Security Audit Logging",
                        "body": (
                            "Key security events (registration, sign-in, legal policy acceptance, key rotation, and session revocation) "
                            "are recorded with automatic PII redaction to protect your account and support compliance verification."
                        ),
                    },
                ],
            },
        ],
    }
