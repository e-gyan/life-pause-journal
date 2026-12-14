# Changelog

All notable changes to Life Pause Journal are documented in this file.

The format follows Keep a Changelog and Semantic Versioning 2.0.0.

## [0.2.0] - 2026-12-14

### Added
- Production-safe, idempotent demo workspace seeder (`app/services/demo_seed.py`) with 7 days of realistic personal and business journal data.
- Development-only `GET /api/auth/demo-status` endpoint and one-click Sign In as Demo helper on the Sign In screen.
- Environment controls (`ENABLE_DEMO_SEED`, `DEMO_EMAIL`, `DEMO_PASSWORD`, `DEMO_FULL_NAME`) automatically disabled when `APP_ENV=production`.

## [0.1.0] - 2026-12-14

### Added
- Multi-user Python FastAPI backend with flexible SQLite WAL and PostgreSQL async SQLAlchemy database support.
- Field-level PII encryption (`MultiFernet`), keyed HMAC blind indexing, `scrypt` password hashing, signed `HttpOnly` session cookies, CSRF validation, and redacted audit logging.
- GDPR Article 20 portable JSON export and GDPR Article 17 permanent account erasure endpoints.
- Daily Pause journaling workflow with text, voice memo, photo uploads, 60-second Daily Pulse metrics, and Top 3 Outcomes.
- Swift local intelligence extractor with optional Gemini API plug-in for 7 life pillars, typed signals, entity graph, and decision detection.
- Personal Analytics Hub featuring 7-pillar balance radar, rhythm trends, peak-day correlations, entity energy matrix, and Ask My Year search.
- Business Cockpit isolating business and hybrid signals, opportunity pipeline, decision calibration, and 1-click executive digest.
- Colorful artistic Web and Mobile PWA with Service Worker caching, bespoke cover artwork, 6 surface patterns, and zero-code Design Studio customization.
- Automated verification suite covering security, multi-tenant isolation, analytics accuracy, and performance.
