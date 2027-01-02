# Life Pause Journal

**Version:** `0.32.0`  
**Platform:** Multi-User Python Web and Mobile Progressive Web Application (PWA)  
**License:** MIT License (see [LICENSE](LICENSE))

---

## 1. Overview

Life Pause Journal is a multi-user personal life and business intelligence journaling platform built with Python. It captures daily thoughts, voice memos, photos, and structured pulse metrics with minimal friction; then transforms every entry into encrypted, analytics-ready personal and business insights.

The platform separates private reflection from executive business signals, allows full visual customization without editing code, and enforces field-level PII protection aligned with modern privacy regulations.

---

## 2. Core Value Proposition

| Dimension | User and Business Value |
| :--- | :--- |
| **Daily Capture** | Focused single-stage Quick Capture with flexible long-form writing, movable sticky formatting toolbar, rich **Text Color** picker (presets and custom hex), 5-color text highlighting, 1-tap `Scripture` wrapper, automatic Life Theme `#tag`/`@mention` suggestions, collapsible Timeline Daily Stream with floating Edit action bar, plain-English Signal Analytics bridges, and floating launchers for Daily Pulse and Top 3 Outcomes. |
| **Journal Stream** | Apple-style Life Theme Bookshelf with Grid, Compact, and Gallery appearance options, Theme arrangement (`Most Entries`, `Recent Activity`, `A to Z`, `Studio Order`), entry sorting (`Pinned First`, `Newest`, `Oldest`, `Highest Value`), format/domain/pinned filters, Focused Master-Detail Reader, and inline modification. |
| **Personal Analytics** | Interactive Life Themes balance radar with live Theme Spotlight and Stream drilldown, multi-metric Rhythm Explorer (Energy, Focus, Mood, Stress, Sleep, Deep Work), 2D Energy vs. Sentiment Quadrant with clickable People and Relationship Memory Cards, Chapters of 2027 Book export (PDF and Markdown), and peak-day correlations. |
| **Business Cockpit** | Editorial Executive Briefing with live momentum score, clickable Signal Mix bar (Wins, Opportunities, Blockers), automated Weekly Executive Review (on-demand or Neon cron), Due Decision Review Reminders, Burnout Early Warning, interactive focus topics and stakeholders, formatted "What Has Been Happening" chronicle, Opportunity Radar, Wins and Friction Watch, dual-bar Decision Calibration Ledger, and 1-click executive digest. |
| **Zero-Code Design Studio** | Users modify colorful palettes, typography pairings, automatic Scripture reference styling (bold red by default across existing and new entries), artistic textures, background patterns, 12 cover artworks, Christian Festive Seasons (10 built-in seasons plus custom/editable seasons with master and per-season Activate/Disable switches and AI color guidance), and Life Themes directly in the UI or JSON config. |
| **Enterprise PII Security** | Per-user envelope encryption (DEK wrapped by KEK) with key rotation and cryptographic tenant shredding, encrypted Snapshot Restore/Import, client-side Quick Privacy Lock (salted PIN and optional device Biometric Passkey), keyed blind-index lookup, scrypt hashing, login rate limiting (`429`), session revocation, Privacy Vault AI consent toggles, CSRF protection, and GDPR export or erasure. |
| **Flexible Deployment** | Runs immediately on local SQLite in WAL mode for swift performance; scales seamlessly on Neon with Lakebase Postgres, Neon Auth, Object Storage, AI Gateway, Functions, and Realtime. |

---

## 3. System Architecture

```text
Web and Mobile PWA (HTML, CSS Variables, Vanilla JS, Service Worker)
        |
        v
FastAPI Async Layer (Security Headers, GZip, Cookie Auth, CSRF Guard)
        |
        +---> Auth and Compliance Router (/api/auth)
        +---> Design Studio Router (/api/studio)
        +---> Daily Journal Router (/api/journal)
        +---> Analytics and Business Router (/api/analytics)
        +---> Neon Cloud Services Router (/api/neon)
        |
        v
Domain Services
        +---> PIIVault (MultiFernet AES encryption, HMAC blind index, scrypt)
        +---> Intelligence Extractor (Neon AI Gateway; optional Gemini plug-in; instant local NLP fallback)
        +---> Analytics Engine (Life Themes balance, correlations, business cockpit, search)
        +---> Compliance Service (redacted audit logs, GDPR export, right to erasure)
        +---> Neon Cloud Bridges (Managed Auth JWKS, S3 Object Storage, Pulse Function, Realtime live SQL)
        |
        v
Async SQLAlchemy Storage (SQLite WAL default; Neon Lakebase Postgres production ready)
```

---

## 4. Application Components

| Path | Responsibility |
| :--- | :--- |
| `app/main.py` | FastAPI factory, lifespan DB initialization, GZip compression, strict security headers, isolated media delivery, PWA routes. |
| `app/config.py` | Flexible Pydantic settings loaded from environment variables or `.env`. |
| `app/security.py` | `PIIVault` (`MultiFernet` key-rotatable encryption), HMAC blind indexing, `scrypt` password hashing, signed session tokens, PII redaction. |
| `app/database.py` | Async SQLAlchemy engine configured with SQLite WAL pragmas and PostgreSQL compatibility. |
| `app/models.py` | Multi-tenant ORM schema (`User`, `DailyChapter`, `Capture`, `LifeSignal`, `Decision`, `Entity`, `EntityMention`, `UserScriptureModule`, `AuditLog`). |
| `app/services/pii_proxy.py` | Reversible per-request PII Redaction Proxy masking emails, phones, IDs, account numbers, and URL secrets before external AI calls and restoring them locally. |
| `app/services/extractor.py` | AI-powered signal, entity, decision extraction (`gemini-4-carbon`, `thinking_level=high`), Voice-to-Insight transcription (`gemini-transcribe-1`, `v1beta`), 30-second evening closeout synthesis, AI card descriptions, and instant local NLP fallback. |
| `app/services/memory.py` | Phase 2 semantic memory engine: `gemini-embedding-2` vectors with Neon `pgvector` cosine retrieval, grounded Ask My Year synthesis, and Living Theme Briefs. |
| `app/services/automation.py` | Phase 3 executive automation engine: Burnout Early Warning, Due Decision Review Reminders, encrypted Weekly Executive Reviews, and Neon cron batch runner. |
| `app/services/seasons.py` | Gregorian Computus liturgical calendar service computing exact annual Christian festive season windows (`New Year and Watchnight`, `Advent`, `Christmas`, `Epiphany`, `Lent`, `Holy Week`, `Easter (Resurrection)`, `Pentecost`, `Harvest`, `Ordinary Time`) plus AI and liturgical color and celebration guidance (`POST /api/studio/seasons/guide`). |
| `app/services/companion.py` | 2027 Human-Intelligent Companion engine: time-of-day rhythm, data-grounded adaptive prompts, 3+ day Outcome Carryover Intelligence, Reflection Flashbacks, Sabbath-safe Graceful Streaks, People and Relationship Memory Cards, and Chapters of 2027 Book compiler. |
| `app/services/legal.py` | Versioned plain-language Terms of Service, Privacy Policy, and AI and Data Notice (`v2027.1`) tailored to Life Pause Journal with server-enforced consent verification (`HTTP 451`) and forced re-authentication for pre-policy sessions. |
| `app/services/google_auth.py` | Privacy-first Google OAuth 2.0 + PKCE (`S256`) sign-in requesting strictly `openid profile` (no `email` scope) and storing only the user's encrypted Full Name and a keyed HMAC hash of the Google subject ID. |
| `app/services/mysword.py` | 3-tier durable MySword (`.bbl.mybible` and `.dct.mybible`) engine: auto-discovers the shared Neon `daily-pause` bucket (`bibles/` and `dictionary/`), indexed `UserScriptureModule` DB catalog with SHA-256 checksums, tenant-isolated Neon S3 Object Storage persistence (`users/<uid>/bible_modules/`), lock-guarded ETag and SHA-256 cold hydration, `< 1 ms` warm local SQLite reads, authenticated module streaming for offline devices, Strong's tag extraction, XSS-safe dictionary lookup, and local folder `BIBLE_MODULES_DIR` scanning. |
| `app/services/scripture.py` | Multi-version Scripture lookup proxy supporting 66-book canonical parsing (including chained semicolon and running-book inherited citations), Priority 0 offline MySword `.bbl.mybible` modules, open inline translations (`BSB`, `KJV`, `WEB`, `ASV`, `YLT`, `BBE`), optional `API.Bible` and `ESV API` licensed versions (`NIV`, `NLT`, `NKJV`, `ESV`, `ISV`, `AMP`, `CSB`, `GNT`), side-by-side comparison, 24h caching, and Bible Gateway deep links. |
| `app/services/fast_cache.py` | Tenant-scoped in-memory read cache invalidated immediately on every write for sub-millisecond repeated view and filter loads. |
| `app/services/analytics.py` | Computes date-scoped Life Themes balance, period summaries, drift alerts, trends, correlations, burnout guard, business cockpit, executive digest, and Ask My Year search. |
| `app/services/compliance.py` | Redacted audit trail, GDPR Article 20 portable JSON export, and GDPR Article 17 account erasure. |
| `app/services/demo_seed.py` | Production-safe, idempotent demo account and 7-day sample dataset seeder (`development` only). |
| `config/themes.json` | File-backed artistic palettes, canvas patterns, textures, and banner artwork presets. |
| `config/pillars.json` | File-backed starter Life Themes with colors, labels, and target weights; users may add unlimited custom Life Themes. |
| `templates/index.html` | Semantic responsive Web and Mobile PWA shell. |
| `static/css/app.css` | SwiftUI-inspired liquid-glass colorful theme system with spring motion, 12 artistic surface patterns, iOS bottom sheets, and floating mobile dock. |
| `static/js/offline.js` | Tenant-scoped IndexedDB offline read cache, coalescing write sync queue, and local `bible_blobs` storage for offline `.mybible` SQLite files (wiped on Sign Out or Account Erasure). |
| `static/js/mysword-offline.js` | In-browser WebAssembly SQLite (`sql.js`) engine enabling zero-internet airplane-mode verse and Strong's dictionary queries directly from downloaded `.bbl.mybible` and `.dct.mybible` modules stored in IndexedDB. |
| `static/js/app.js` | Zero-dependency PWA client, MediaRecorder voice capture, SVG radar and trend charts, and live Design Studio. |
| `static/sw.js` | Service Worker caching the application shell and artwork for full offline PWA booting. |
| `Dockerfile` / `Procfile` | Production non-root container image and cloud web process configuration. |
| `neon.ts` / `functions/pulse.ts` | Neon infrastructure-as-code config and deployed Node 24 Neon Function for in-region Postgres pulse metrics and `@neon/realtime/server` query sealing. |
| `app/services/neon_auth.py` / `storage.py` / `neon_services.py` | Neon Managed Better Auth JWKS verifier, tenant-isolated S3 Object Storage client, and signed Neon Function client. |
| `src/realtime-client.ts` / `app/routers/neon.py` | Browser `@neon/realtime/client` bundle (`static/js/neon-realtime.bundle.js`) and `/api/neon/*` health, pulse, and query-sealing endpoints. |

---

## 5. Security, PII Protection, and Regulatory Compliance

Life Pause Journal enforces defense-in-depth controls designed to support GDPR, CCPA, and OWASP ASVS requirements:

1. **Per-User Envelope Encryption at Rest:** Each new account receives a unique Data Encryption Key (DEK) wrapped by the application Key Encryption Key (`MultiFernet` KEK), encrypting sensitive PII (`email`, `full_name`, `raw_text`, `transcript`, `headline`, signal details, decision rationale, entity names, weekly executive reviews) while transparently supporting legacy KEK rows and zero-downtime key rotation (`POST /api/auth/vault/rotate-key`).
2. **Encrypted Equality Lookup:** Login lookup uses a deterministic keyed HMAC-SHA256 blind index (`email_hash`), avoiding plaintext email storage in database indexes.
3. **Password Storage and Brute-Force Guard:** Passwords use memory-hard `scrypt` (`N=16384, r=8, p=1`) with unique 16-byte salts and constant-time comparison; login enforces sliding-window rate limiting (`429 Too Many Requests` with `Retry-After`).
4. **Session Revocation and CSRF Security:** Sessions use HMAC-SHA256 signed `HttpOnly`, `SameSite=Lax` cookies carrying a server-validated `token_version` for instant cross-device revocation (`POST /api/auth/sessions/revoke-all`) paired with `X-CSRF-Token` validation.
5. **Privacy Vault AI Consent and PII Proxy:** Users can enforce strict *Local-Only AI Mode* or *Exclude Private Entries from External AI* (`PATCH /api/auth/privacy`); all permitted outbound AI requests pass through the reversible `PIIRedactionSession` proxy.
5. **Tenant and Domain Isolation:** Every query and media route filters strictly by authenticated `user_id`. Business Cockpit queries strictly exclude `personal`-only signals.
6. **Security Headers:** Enforces `Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, and `Permissions-Policy`.
7. **Data Subject Rights:**
   - `GET /api/auth/export` provides a full portable JSON export (GDPR Article 20).
   - `DELETE /api/auth/account` permanently erases the user account, encrypted records, and tenant audit logs (GDPR Article 17).
   - `AuditLog` masks email and phone patterns before writing operational events.

---

## 6. Setup and Quick Start

### Prerequisites
- Python `3.11+`
- Git

### Local Installation
```powershell
git clone <repository-url>
cd life-pause-journal
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

### Run the Application
```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
Open `http://127.0.0.1:8000` on desktop or install as a PWA on mobile.

### Demo Credentials (Development Only)
When `APP_ENV=development` and `ENABLE_DEMO_SEED=true`, startup automatically creates an idempotent demo workspace preloaded with 7 days of personal life entries, business signals, correlations, and calibrated decisions:
- **Email:** `demo@lifepause.app`
- **Password:** `LifePause2027!`
- **Manual Seed Command:** `python -m app.services.demo_seed`
- **Production Safety:** Demo seeding and `GET /api/auth/demo-status` are automatically disabled whenever `APP_ENV=production`.

### Production Configuration Flexibility
- **Database Scale:** Set `DATABASE_URL=postgresql+asyncpg://user:pass@host:5432/life_pause_journal` and install `pip install ".[postgres]"`.
- **AI Intelligence (`gemini-4-carbon`):** Set `GEMINI_API_KEY=<key>` in `.env` or `.env.local` (`AI_PROVIDER=auto`, `GEMINI_MODEL=gemini-4-carbon`, `GEMINI_THINKING_LEVEL=high`, `GEMINI_SUGGEST_THINKING_LEVEL=low`). Check readiness at `GET /api/journal/ai-status`. If omitted, the local NLP engine runs swiftly offline.
- **Production Secrets:** Set `APP_ENV=production`, `SESSION_COOKIE_SECURE=true`, `ENCRYPTION_KEYS`, `SESSION_SECRET`, and `BLIND_INDEX_SECRET` in your deployed platform's environment variables or mounted secret files (`/etc/secrets`, `/run/secrets`, `SECRETS_DIR`, or `<VAR>_FILE`). When `APP_ENV=production`, local `.env` and `.env.local` files are ignored automatically; verify active loading at `GET /api/health` (`secrets_source`).

---

## 7. Zero-Code UI Customization

Users can tailor the visual experience without editing source code:
- **In-App Design Studio:** Bento Hub workbench to switch between 10 curated colorful palettes, 5 typography pairings (defaulting to `Bricolage Grotesque` and `DM Sans`), adjust Primary, Secondary, Accent, and Canvas colors, choose from 12 surface textures and patterns with live miniature swatches, select from 8 cover artworks or upload custom art, edit journal title and subtitle, and add, rename, recolor, remove (with confirmation alert), or reset unlimited custom Life Themes.
- **Configuration Files:** Administrators may add global presets directly in `config/themes.json` and `config/pillars.json`.

---

## 8. API Overview

| Domain | Endpoints |
| :--- | :--- |
| **Health** | `GET /api/health` |
| **Auth and Compliance** | `GET /api/auth/demo-status`, `GET /api/auth/legal`, `POST /api/auth/legal/accept`, `GET /api/auth/google/status`, `GET /api/auth/google/start`, `GET /api/auth/google/callback`, `POST /api/auth/google/neon-exchange`, `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`, `PATCH /api/auth/profile`, `GET /api/auth/privacy-status`, `PATCH /api/auth/privacy`, `POST /api/auth/sessions/revoke-all`, `POST /api/auth/vault/rotate-key`, `GET /api/auth/export`, `POST /api/auth/import`, `DELETE /api/auth/account` |
| **Design Studio** | `GET /api/studio/catalog`, `PATCH /api/studio/preferences`, `POST /api/studio/banner-upload`, `POST /api/studio/seasons/guide`, `POST /api/studio/themes/archive`, `POST /api/studio/themes/restore`, `POST /api/studio/themes/permanent-delete` |
| **Daily Journal** | `GET /api/journal/ai-status`, `GET /api/journal/rhythm-brief`, `GET /api/journal/scripture/versions`, `GET /api/journal/scripture`, `GET /api/journal/scripture/modules`, `GET /api/journal/scripture/modules/{id}/download`, `POST /api/journal/scripture/modules/upload`, `DELETE /api/journal/scripture/modules/{id}`, `GET /api/journal/scripture/dictionary`, `GET /api/journal/theme-suggestions`, `POST /api/journal/card-descriptions`, `POST /api/journal/voice-transcribe`, `POST /api/journal/chapter/{entry_date}/closeout-draft`, `POST /api/journal/stream/theme-brief`, `GET /api/journal/chapter/{entry_date}`, `GET /api/journal/chapters`, `GET /api/journal/stream/summary`, `GET /api/journal/stream`, `PUT /api/journal/chapter`, `POST /api/journal/suggest`, `POST /api/journal/captures`, `POST /api/journal/captures/{id}/extract`, `PATCH /api/journal/captures/{id}`, `PATCH /api/journal/captures/{id}/pin`, `DELETE /api/journal/captures/{id}`, `POST /api/journal/media`, `PATCH /api/journal/signals/{id}`, `POST /api/journal/decisions`, `PATCH /api/journal/decisions/{id}/review` |
| **Analytics** | `GET /api/analytics/personal` (`days`, `start_date`, `end_date`), `GET /api/analytics/business` (`days`, `start_date`, `end_date`), `GET /api/analytics/search`, `POST /api/analytics/ask`, `GET /api/analytics/chapters-book`, `GET /api/analytics/people/{person_name}`, `GET /api/analytics/weekly-reviews`, `POST /api/analytics/weekly-reviews/generate` |
| **Neon Services** | `GET /api/neon/status`, `GET /api/neon/pulse`, `POST /api/neon/realtime/seal`, `POST /api/neon/cron/weekly-review` |
| **Private Media** | `GET /api/media/{filename}` (strictly authenticated owner only; backed by Neon Object Storage or local disk) |

---

## 9. Testing and Verification

Run the automated test suite covering PII encryption, multi-tenant isolation, extraction, analytics, business isolation, Design Studio persistence, and response speed:

```powershell
pytest -v
```

---

## 10. Versioning and Change Policy

This project adheres to **Semantic Versioning 2.0.0** (`MAJOR.MINOR.PATCH`), tracked in [VERSION](VERSION) and [CHANGELOG.md](CHANGELOG.md):
- **MAJOR:** Breaking API, schema, or security contract changes.
- **MINOR:** Backward-compatible features and analytics enhancements.
- **PATCH:** Backward-compatible fixes, performance tuning, and documentation updates.

Commits follow **Conventional Commits** (`feat:`, `fix:`, `docs:`, `security:`, `perf:`, `chore:`). Documentation updates are applied incrementally to affected sections and `CHANGELOG.md` to preserve initial architecture records.

---

## 11. Licenses

- **Project License:** Licensed under the [MIT License](LICENSE).
- **Third-Party Runtime Dependencies:**
  - `FastAPI`, `Uvicorn`, `SQLAlchemy`, `aiosqlite`, `Pydantic`, `pydantic-settings`: MIT License.
  - `cryptography`: Dual licensed under Apache License 2.0 and BSD-3-Clause.
  - `python-multipart`: Apache License 2.0.
