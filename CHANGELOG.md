# Changelog

All notable changes to Life Pause Journal are documented in this file.

The format follows Keep a Changelog and Semantic Versioning 2.0.0.

## [0.32.3] - 2027-01-02

### Changed
- **Minimalist, General Bible and Dictionary Library Copy (`templates/index.html`, `static/js/app.js`, `static/sw.js`):**
  - Renamed the section heading to **5. Bible and Dictionary Library** and renamed **Sync Neon Library** to **Sync Library**.
  - Simplified all library descriptions, group labels, badges, and empty states to clear, general end-user language without exposing internal storage bucket or file-extension details.

## [0.32.2] - 2027-01-02

### Fixed
- **Neon `daily-pause` Production Sync Diagnostics, Root-Bucket Fallback, and Quote-Safe S3 Config (`app/config.py`, `app/services/storage.py`, `app/services/mysword.py`, `app/routers/journal.py`, `static/js/app.js`):**
  - Added `AWS_ENDPOINT_URL_S3`, `AWS_ENDPOINT_URL`, `AWS_REGION`, `NEON_STORAGE_BUCKET`, and `NEON_LIBRARY_BUCKET` to mounted secret-file discovery (`PLATFORM_SECRET_FIELDS`) and stripped stray quotes from S3 env values.
  - Added automatic root-bucket fallback scanning when `bibles/` and `dictionary/` return empty (handling mixed-case folders like `Bibles/` or `Dictionary/` cleanly) and stopped caching failed S3 sync errors for 5 minutes.
  - Surfaced exact, credential-free diagnostics (`missing_env` and S3 `error`) inside **Design Studio -> Scripture Design** and the **Sync Neon Library** toast whenever S3 credentials are missing on a deployed host or Neon S3 returns an error.

## [0.32.1] - 2027-01-02

### Changed
- **Zero-Upload Neon `daily-pause` Bible and Dictionary Library (`templates/index.html`, `static/js/app.js`, `app/services/mysword.py`, `app/routers/journal.py`, `static/sw.js`):**
  - Removed the individual Bible and Dictionary file upload control from **Design Studio -> Scripture Design** so users never need to upload `.bbl` or `.dct` files manually; the app loads all Bibles directly from `daily-pause/bibles/` and Dictionaries from `daily-pause/dictionary/`.
  - Expanded folder discovery to support both plain `.bbl` / `.dct` filenames and `.bbl.mybible` / `.dct.mybible` modules inside `daily-pause/bibles/` and `daily-pause/dictionary/`.
  - Grouped the Design Studio library view cleanly into **Bibles (`daily-pause/bibles/`)** and **Dictionaries (`daily-pause/dictionary/`)** with 1-tap **Sync Neon Library**, **Download Offline**, and **Sync Journal Verses Offline** controls, and updated Scripture Reader prompts to point directly to the Neon library.

## [0.32.0] - 2027-01-02

### Added
- **Shared Neon `daily-pause` Bible and Dictionary Library (`app/config.py`, `app/services/storage.py`, `app/services/mysword.py`, `app/routers/journal.py`):**
  - Automatically discovers all `.bbl.mybible` Bibles from `daily-pause/bibles/` (`ASV`, `BBE`, `EASYENGLISH`, `ERV`, `ISV`, `KJV`, `KJVLITE`, `YLT`) and `.dct.mybible` Dictionaries from `daily-pause/dictionary/` (`BDB-THAYER`, `KJC`, `STRONG_LITE`, `THAYER`) while ignoring `.emptyFolderPlaceholder` files.
  - Lazily hydrates shared modules on first verse or dictionary lookup into `data/bible_modules/shared/` with ETag tracking and per-file async locks so server cold starts stay swift and repeated reads run under 1 ms.
  - Added authenticated download streaming at `GET /api/journal/scripture/modules/{module_id}/download` with tenant ownership checks so S3 credentials never leave the server.
- **Airplane-Mode In-Browser Offline Bible and Dictionary Engine (`static/js/mysword-offline.js`, `static/js/offline.js`, `static/js/app.js`, `static/sw.js`, `scripts/build.mjs`, `app/main.py`):**
  - Added self-hosted WebAssembly SQLite (`sql.js`) bundled into `static/js/vendor/` and precached by the Service Worker, with `'wasm-unsafe-eval'` added to the CSP `script-src` policy.
  - Upgraded IndexedDB (`DB_VERSION = 2`) with a `bible_blobs` store so users can tap **Download Offline** next to any Bible or Dictionary in Design Studio -> Scripture Design to store the full `.mybible` database on-device and query any verse or Strong's word with zero internet.
  - Added a 1-click **Sync Journal Verses Offline** action and automatic passage caching so verses referenced in journal entries open instantly offline even without downloading whole Bible files.

## [0.31.0] - 2027-01-02

### Added
- **3-Tier Durable MySword Module Persistence and Zero-Loss Refresh Architecture (`app/models.py`, `app/services/storage.py`, `app/services/mysword.py`, `app/services/scripture.py`, `app/routers/journal.py`, `app/services/compliance.py`, `static/js/app.js`):**
  - **Tier 1 (Indexed DB Catalog):** Added `UserScriptureModule` table recording each user's uploaded `.bbl.mybible` and `.dct.mybible` metadata, storage backend, and **SHA-256** integrity checksum for sub-2 ms catalog queries without scanning S3 or disk on every request.
  - **Tier 2 (Durable Neon Object Storage + Cold Self-Hydration):** Uploads persist durably under tenant-isolated `users/<user_id>/bible_modules/` in Neon S3 Object Storage while keeping local disk as a `< 1 ms` warm SQLite cache. After any new feature release or container restart, the first verse or dictionary lookup acquires a per-module async lock, pulls from Neon S3, verifies its **SHA-256** digest, writes atomically to warm cache, and serves seamlessly with zero re-uploads; deletes and GDPR account erasure purge all three tiers cleanly.
  - **Tier 3 (0 ms Refresh and Offline Browser Hydration):** Automatically hydrates installed MySword Bibles and Dictionaries from tenant-scoped IndexedDB (`LPJOffline`) and refreshes on every login or page refresh (`onAuthenticated`), displaying a **Cloud Synced** badge in Design Studio.

## [0.30.2] - 2027-01-02

### Fixed
- **Prevented Entries From Disappearing When Editing in Journal Stream (`static/js/app.js`, `static/css/app.css`):**
  - Added a request sequence guard (`streamPageReqSeq`) and active-edit preservation to `loadStreamPage()`, guarded `loadBookshelfSummary()` against overwriting the Reader stage, and paused `syncOfflineQueue()` view reloads while an entry editor is open.
  - Pinned `state.selectedCaptureId = targetId` immediately when tapping **Edit** (and prioritized `state.editingCaptureId` in `renderStreamReader()`) while incrementing `streamPageReqSeq` so in-flight responses cannot swap or clear the active card.
  - Added optimistic offline `PATCH /api/journal/captures/{id}` handling in `applyOptimisticOfflineWrite()`, and widened active Stream domain or search filters automatically if a saved edit changes the entry's domain or search keywords so the edited entry stays visible.
  - Excluded `[data-edit-card]` from hover `transform` (preserving `position: sticky` on edit toolbars), used `focus({ preventScroll: true })` with `scrollIntoView({ block: "nearest" })`, and gave compact mobile edit panes bottom clearance and bounded textarea height so the editor never disappears behind sticky bars.

## [0.30.1] - 2027-01-01

### Fixed
- **Zero-Config Google Sign-In via Existing Neon Managed Better Auth (`app/services/google_auth.py`, `app/routers/auth.py`, `static/js/app.js`):**
  - Added automatic fallback to your configured Neon Managed Better Auth Google provider (`mode: "neon_auth"`, `POST /api/auth/google/neon-exchange`) whenever `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` are not set, resolving the missing-environment-variable error immediately out of the box.
  - Verifies Neon Auth JWTs cryptographically against `NEON_AUTH_JWKS_URL` and extracts strictly the user's **Full Name** and keyed-hash subject ID (discarding email and profile photo), then routes new users through the Legal Policy onboarding gate.
- **Minimalist Google Button Copy (`templates/index.html`, `static/js/app.js`, `app/routers/auth.py`):**
  - Removed `(Full Name Only)` from the Google sign-in button and profile labels so the button reads cleanly as **Continue with Google**.

## [0.30.0] - 2027-01-01

### Added
- **Legal Terms, Privacy Policy, and AI Notice Onboarding Gate (`app/services/legal.py`, `app/models.py`, `app/database.py`, `app/routers/deps.py`, `app/routers/auth.py`, `templates/index.html`, `static/css/app.css`, `static/js/app.js`):**
  - Authored clear, simple, professional legal policies tailored to Life Pause Journal (`v2027.1`) across three tabbed documents: **Terms of Service**, **Privacy Policy**, and **AI and Data Notice** (`GET /api/auth/legal`, `POST /api/auth/legal/accept`).
  - Enforced server-side and UI consent before onboarding into the workspace (`HTTP 451` until agreed) with timestamped `terms_accepted_version` / `terms_accepted_at` persistence and redacted `accept_legal_terms` audit logs.
  - Automatically invalidates legacy pre-policy session cookies (`401` with `X-Reauth-Reason: legal_policy_update`) so existing logged-in members sign out cleanly, sign back in, read, and agree to the updated policies before resuming.
  - Added a **Review Terms and Privacy Policy** view inside both the Sign In screen and Design Studio -> Privacy Vault.
- **Privacy-First Google Account Sign-In Fetching Full Name Only (`app/services/google_auth.py`, `app/config.py`, `app/routers/auth.py`, `templates/index.html`, `static/js/app.js`):**
  - Added OAuth 2.0 + PKCE (`S256`) Google Sign-In (`GET /api/auth/google/status`, `/start`, `/callback`) requesting strictly `openid profile` (never requesting `email`).
  - Extracts and stores solely the user's encrypted **Full Name** and a keyed HMAC hash of the Google subject ID (`google_sub_hash`); explicitly discards Google email addresses, profile photos, and all other claims, and routes new Google users through the Legal Agreement onboarding gate.

## [0.29.0] - 2027-01-01

### Added
- **Offline MySword Bible (`.bbl.mybible`) and Dictionary (`.dct.mybible`) Engine (`app/services/mysword.py`, `app/services/scripture.py`, `app/routers/journal.py`, `app/services/compliance.py`, `templates/index.html`, `static/css/app.css`, `static/js/app.js`):**
  - Added tenant-isolated private upload (`POST /api/journal/scripture/modules/upload`, `DELETE /api/journal/scripture/modules/{id}`) in **Design Studio -> Scripture Design** alongside local folder auto-discovery (`BIBLE_MODULES_DIR`, defaulting to `data/bible_modules/`).
  - Supports both classic MySword (`Details` / `Bible` / `Dictionary`) and MyBible (`info` / `verses` / `dictionary`) SQLite schemas, validating SQLite headers and table structure before saving, stripping footnotes and formatting tags, and purging user-uploaded modules on GDPR account erasure.
  - Prioritizes installed offline `.bbl.mybible` modules first (`< 1 ms`, zero external calls, zero cross-tenant leakage) inside the Scripture Reader and Side-by-Side Compare views, automatically surfacing clickable **Strong's** chips (`H430`, `G4100`, etc.) when present.
  - Added a dedicated **Dictionary (`.dct`)** tab inside the Scripture Reader modal (`GET /api/journal/scripture/dictionary`) with Strong's zero-padding normalization (`G25` matches `G0025`), quick-tap passage word chips, XSS-safe definition cards, related Strong's cross-links, **Copy Definition**, and **Insert Note**.

## [0.28.1] - 2027-01-01

### Fixed
- **Semicolon-Chained and Entry-Wide Running-Book Scripture Detection (`static/js/app.js`, `app/services/scripture.py`, `templates/index.html`):**
  - Replaced separate regex passes with a single-pass left-to-right citation scanner (`annotateScriptureCitations` and `highlightScriptureLine`) so chained citations like `Job 33:4; 26:13;` detect both `Job 33:4` and `26:13` (resolving `26:13` to `Job 26:13`).
  - Added entry-wide running-book context across sentences, paragraphs, and collapsed previews: after writing a named reference such as `John 14:12, 13;`, any subsequent standalone `chapter:verse` citation (such as `23:12` or `15:5-8`) inherits `John` automatically until another Bible book citation is introduced.
  - Enabled individually tappable scripture spans inside **Entire Scripture Text** (`full_line`) lines containing multiple citations, and prioritized scripture taps inside collapsed entry previews so tapping a verse opens the Scripture Reader directly.
  - Added strict Bible chapter/verse bounds (`1..150` / `1..176`, no leading zeros) and clock/date guards so timestamps like `7:30 am`, `9:30-10:30`, `by 8:15`, and `2027-01-01 14:30` are never misclassified as scripture.
  - Updated `parse_scripture_reference()` to accept compact numbered books (`1Cor 16:13-14`) and strip trailing semicolons or colons cleanly.

## [0.28.0] - 2027-01-01

### Added
- **Multi-Version Tap-to-Read Scripture Pop-Up Reader (`app/services/scripture.py`, `app/config.py`, `app/routers/journal.py`, `templates/index.html`, `static/css/app.css`, `static/js/app.js`):**
  - Tapping any recognized scripture reference (such as `Joh 16:2`, `16:2-5`, or `1 Cor 13:4-7`) anywhere in Today, Daily Stream, Journal Stream, or Business Chronicle opens a frosted-glass **Scripture Reader** pop-up (`#scripture-modal`) with automatic book-context inheritance for standalone verse ranges.
  - Supports **14 Bible versions** (`BSB`, `NIV`, `NLT`, `NKJV`, `ESV`, `ISV`, `KJV`, `WEB`, `ASV`, `AMP`, `CSB`, `GNT`, `YLT`, `BBE`): open translations load instantly inline out of the box via Free Use Bible API and `bible-api.com`; publisher-licensed translations unlock natively inline whenever `API_BIBLE_KEY` or `ESV_API_KEY` is configured and otherwise provide a direct **Open on Bible Gateway** deep link alongside an immediate inline BSB reading preview.
  - Includes **Side-by-Side Compare** mode, **Copy Verse**, **Insert Into Entry**, **Default Bible Version** selection in Design Studio -> Scripture Design, 24-hour backend caching, and zero-PII isolation (only clean scripture citations leave the server; fetched verses are strictly read-only).

## [0.27.0] - 2027-01-01

### Added
- **Dedicated Scripture Design and Recognition Studio Panel (`templates/index.html`, `static/css/app.css`, `static/js/app.js`):**
  - Promoted **Scripture Design** to its own top-level Bento card and sub-tab inside Design Studio so users can visually define how scriptures are recognized and colored completely across all existing and new entries.
  - Added **Color Scope** selector: **Entire Scripture Text** (default, coloring the complete scripture line/passage), **Reference and Quoted Verse**, or **Reference Only**.
  - Added user-configurable recognition signals: Bible Books and Chapter:Verse citations (`Joh 16:2`, `1 Cor 13:4-7`), standalone verse ranges (`16:2-5`), manual markers (`[[...]]` and `>> ` prefix), user-editable comma-separated **Custom Trigger Words** (e.g. `Verse:, Scripture:, KJV, NIV, NKJV`), bold/italic/soft-backdrop style toggles, custom color picker, and a **Live Scripture Tester**.
- **Rich Text Color Picker on Today and Stream (`templates/index.html`, `static/css/app.css`, `static/js/app.js`):**
  - Added a Rich Text Color (`A`) toolbar group (5 curated editorial ink colors plus a custom color picker) and a 1-tap `Scripture` (`[[...]]`) button to both **Today Quick Capture**, **Daily Stream Edit**, and **Journal Stream Edit** toolbars using XSS-safe portable `{color:#HEX}...{/color}` markup.

## [0.26.0] - 2027-01-01

### Added
- **Automatic Scripture Reference Styling and Settings (`templates/index.html`, `static/css/app.css`, `static/js/app.js`, `app/routers/studio.py`):**
  - Automatically detects and styles Bible and scripture references (such as `Joh 16:2`, `16:2-5`, `1 Cor 13:4-7`, `Ps 23:1-4`, `Rom 8:28`) in **bold red** (`#C92A2A`) across all existing and newly saved entries without altering raw text or matching clock times.
  - Added a dedicated **Scripture Reference Styling** panel in Design Studio -> Colors and Fonts allowing users to toggle automatic highlighting on or off, toggle bold or italic weight, choose any custom color or preset swatch with live preview, and sync across all devices.
- **Festive Seasons Master and Per-Season Activate/Disable Switches (`templates/index.html`, `static/css/app.css`, `static/js/app.js`):**
  - Added a global **Festive Seasons Active** switch at the top of Design Studio -> Festive Seasons and individual **`Activate` / `Disable`** buttons on every built-in and custom season card (disabled seasons are cleanly skipped in Auto Calendar mode until re-activated).

### Changed
- **Single Visible Header Insights Button (`templates/index.html`, `static/css/app.css`, `static/js/app.js`):**
  - Removed the duplicate floating `Insights` button from the Today FAB dock, keeping the single visible **Insights** button on the header across desktop and mobile while leaving Daily Pulse and Outcomes cleanly in the floating dock.

## [0.25.1] - 2027-01-01

### Fixed
- **Individual Theme Entry Editing in Journal Stream (`app/routers/journal.py`, `static/js/app.js`):**
  - Fixed `ReferenceError: loadJournalStream is not defined` inside Neon Realtime live sync when editing entries on the Journal Stream view, and paused background stream refreshes while an entry editor is open.
  - Made `PATCH /api/journal/captures/{id}` instant-mode saves defer local embedding updates to `BackgroundTasks` instead of blocking on synchronous external embedding calls, preserved archived and custom Life Themes during editing, and guaranteed `autoSizeTextarea()` never collapses hidden or transitioning edit textareas to `0px`.
  - Stream Reader now auto-opens single-entry themes on mobile, scrolls and focuses the editor cleanly on `Edit`, immediately updates the edited entry in place, and smoothly follows the entry if reassigned to another Life Theme.
- **Cross-Device and Cross-Login Filter Persistence (`app/routers/studio.py`, `static/js/app.js`):**
  - Synced all Today, Journal Stream, Analytics, and Business Cockpit filters (`analytics_days`, custom current-year ranges, `stream_grouping`, `stream_domain`, `stream_modality`, `stream_theme_layout`, `stream_theme_sort`, `stream_entry_sort`, `stream_pinned_only`, and `biz_timeline_filter`) to `user.studio_config.view_filters` with conflict-safe partial server merging plus local offline backup, restoring identical filters across every browser and device login.

## [0.25.0] - 2027-01-01

### Added
- **Focused Quick Capture, Floating Rich Editing, Multi-Color Text Highlighting, and Collapsible Timeline Stream (`templates/index.html`, `static/css/app.css`, `static/js/app.js`):**
  - Centered Today on **Quick Capture** and **Daily Stream** (defaulting to **Timeline**); moved **Today Intelligence**, **Daily Pulse**, and **Top 3 Outcomes** into responsive floating action buttons and pop-up glass sheets on mobile and desktop.
  - Added collapsible saved entry cards (vital summary by default; tap **Expand** for full text and media), a **floating Save and Edit bar** during editing, a **Focus** long-form writing expansion mode, a **movable floating rich toolbar**, and **5 editorial text highlight colors** (`yellow`, `mint`, `coral`, `sky`, `lavender`).
- **Life Theme `#tag` and `@mention` Auto-Suggestions (`GET /api/journal/theme-suggestions`, `app/routers/journal.py`):** Selecting any Life Theme immediately surfaces its most-used `#tags` and `@mentions` for 1-tap insertion.
- **Stream Arrange, Appearance, Sort, and Modality Filtering (`GET /api/journal/stream`, `templates/index.html`, `static/js/app.js`):** Added Grid, Compact, and Gallery appearance modes, Theme ordering (`Most Entries`, `Recent Activity`, `A to Z`, `Studio Order`), entry sorting (`Pinned First`, `Newest`, `Oldest`, `Highest Value`), and format filtering (`Text`, `Voice`, `Photo`).
- **Safe Life Theme Archive, Restore, and Security-Verified Permanent Deletion (`POST /api/studio/themes/archive`, `/restore`, `/permanent-delete`, `app/routers/studio.py`):** Themes archive first with full restore capability; permanent deletion requires exact theme name match, optional account password verification, and writes a security audit event.
- **Minimalist Editorial Cover Artworks (`static/assets/art/`, `config/themes.json`, `static/sw.js`):** Added 4 new minimalist, creative covers: *Origami Dawn*, *Kinetic Ink*, *Prism Horizon*, and *Luminous Contour*.

### Changed
- **Stats Default to 3 Days Anchored in Current Year (`static/js/app.js`, `templates/index.html`):** Analytics and Business Cockpit default to `3d` with date pickers and presets constrained within the current calendar year.
- **Festive Seasons on Login and Lock Screens (`templates/index.html`, `static/css/app.css`, `static/js/app.js`):** Active Christian Festive Season colors, artwork motifs, and cues now illuminate the Login screen and Quick Privacy Lock screen as well.
- **Header 3-Dots Overflow Menu, Semantic Icons, and Clearer Signal Intelligence Bridges:** Consolidated Lock Journal and Sign Out inside a compact 3-dots header menu, replaced all star icons with relevant semantic icons, and upgraded attached entry signals with plain-English summaries plus 1-click **View in Stats** and **View in Business** navigation.

## [0.24.0] - 2026-12-24

### Added
- **2027 Human-Intelligent Suite across all Five Strategic Pillars (`app/services/companion.py`, `app/services/compliance.py`, `app/main.py`, `app/routers/auth.py`, `app/routers/journal.py`, `app/routers/analytics.py`, `templates/index.html`, `static/css/app.css`, `static/js/app.js`):**
  - **Pillar 1 (Human-Intelligent Rhythm):** Added `GET /api/journal/rhythm-brief` and the Today Companion card adapting to Morning Micro-Intent (with yesterday's carried-over outcomes), Midday Flow, and Evening Closure (softly glowing **30s Closeout** after 6 PM), paired with real-data adaptive prompts (neglected Life Theme gaps and sleep/deep-work peak drivers).
  - **Pillar 2 (Compounding 2027 Memory):** Added **On This Day / 30 Days Ago Reflection Flashbacks** on Today with 1-click `Open Day` jumps, plus **Chapters of 2027 Book** (`GET /api/analytics/chapters-book`) compiling any month, quarter (Q1 to Q4), or full year into printable PDF (`@media print`) or downloadable Markdown memoirs.
  - **Pillar 3 (Executive Judgment and Action Loop):** Added **Outcome Carryover Intelligence** detecting Top 3 Outcomes deferred 3 or more days with 1-tap *Break Smaller*, *Delegate*, and *Drop* actions, plus private **People and Relationship Memory Cards** (`GET /api/analytics/people/{name}`) opened by clicking any `@Name` across Business Cockpit, Entity Matrix, or formatted journal notes.
  - **Pillar 4 (Unbreakable Daily Robustness):** Added idempotent **Encrypted Snapshot Restore / Import** (`POST /api/auth/import`) under Design Studio -> Privacy Vault, client-side **Quick Privacy Lock** (salted SHA-256 PIN plus optional WebAuthn Biometric Passkey and auto-lock on tab switch), and live **Production Observability** metrics on `GET /api/health` (`db_ping_ms`, `db_pool`, `last_cron_weekly_review_at`, `cache_stats`).
  - **Pillar 5 (Habit Durability):** Added **Graceful Streaks (Sabbath / Pause Day Mode)** supporting `Flexible (1 Pause Day/Week)`, `Sunday Sabbath`, `Saturday Sabbath`, and `Strict Daily` modes across Today and Personal Analytics.

## [0.23.0] - 2026-12-24

### Added
- **New Year and Watchnight, Prominent Easter and Pentecost, Custom and Editable Seasons, and AI Season Guide (`config/themes.json`, `app/services/seasons.py`, `app/schemas.py`, `app/routers/studio.py`, `templates/index.html`, `static/css/app.css`, `static/js/app.js`):**
  - Expanded built-in Christian Festive Seasons to 10 seasons by adding **New Year and Watchnight** (`new_year`, Dec 31 to Jan 5 with celebratory starburst fireworks SVG artwork) and highlighting **Easter (Resurrection)** and **Pentecost**, each enriched with authentic `color_meaning` and `celebration_guide` guidance.
  - Added **`POST /api/studio/seasons/guide`** powered by `gemini-4-carbon` (`store=False`, respecting Privacy Vault `ai_local_only`) with a built-in liturgical and celebration knowledge fallback to automatically guide harmonious colors, color symbolism, celebration practices, reflection prompts, motifs, and typical dates for any festive season a user adds or edits.
  - Added a zero-code **Season Editor** inside Design Studio -> Festive Seasons allowing users to add unlimited custom seasons (with optional `MM-DD` Auto-Calendar dates supporting year-wrap windows), edit any built-in season (name, colors, motif, dates, celebration guide, prompt), reset modified built-ins to default, or remove custom seasons with confirmation.

## [0.22.0] - 2026-12-24

### Added
- **Christian Festive Seasons Engine and Design Studio Settings (`app/services/seasons.py`, `config/themes.json`, `app/routers/studio.py`, `templates/index.html`, `static/css/app.css`, `static/js/app.js`):**
  - Implemented exact Gregorian Computus calendar resolution for all 9 Christian seasons of the year (`Advent`, `Christmas`, `Epiphany`, `Lent`, `Holy Week and Good Friday`, `Eastertide`, `Pentecost`, `Harvest and Thanksgiving`, and `Ordinary Time`) across 2026, 2027, and future years.
  - Added a dedicated **Festive Seasons** settings panel in Design Studio supporting **`Auto (Calendar)`**, **`Manual`**, and **`Off`** modes, plus independent toggles for **Apply Season Colors**, **Show Artistic Decorations** (bespoke ambient SVG motifs per season respecting `prefers-reduced-motion`), and **Show Seasonal Reflection Prompt**.

## [0.21.0] - 2026-12-22

### Added
- **Intelligent Self-Healing Sync Engine and Sync Center Sheet (`static/js/offline.js`, `static/js/app.js`, `templates/index.html`, `static/css/app.css`):**
  - Added a silent 1-retry guard (650ms) for transient cloud hiccups before falling back to the offline queue, automatic coalescing for duplicate offline Daily Pulse or Studio saves, and instant-mode replay (`extraction_mode="instant"`) for queued entries.
  - Added smart exponential backoff auto-retry (`4s -> 10s -> 25s -> 60s`) with `online` and `visibilitychange` wake-up, non-blocking per-item error tracking (`queueUpdate`), live `Syncing X of Y...` progress, and a brief calm `✓ Synced` confirmation pill.
  - Clicking the top sync status pill now opens the interactive **Sync Center** sheet (`#sync-modal`) listing every pending entry in plain English with last error details, **`Sync Now`**, **`Clear Failed`**, and per-item **`Retry`** or **`Discard`** actions.

## [0.20.0] - 2026-12-22

### Changed
- **Option 4: Hybrid Executive Default for Saving and AI Signals (`app/routers/journal.py`, `app/schemas.py`, `app/services/defaults.py`, `templates/index.html`, `static/js/app.js`):**
  - **Pure Instant Save (`extraction_mode="instant"`):** Clicking **Save Entry** (or saving an edited entry) now performs a single fast encrypted write using your chosen Life Theme and `#tags`/`@mentions` with zero automatic external AI calls and zero chip-overwrite flicker, while keeping local semantic indexing updated in the background.
  - **On-Demand `✦ Extract` (`POST /api/journal/captures/{id}/extract`):** Every entry card in Daily Stream and Journal Stream now includes a 1-click **`✦ Extract`** (or **`✦ Re-analyze`**) button that runs intentional Gemini signal extraction and vector indexing on demand with transparent status feedback.
  - **On-Demand `✦ Suggest`:** Replaced automatic keystroke API calls to `/api/journal/suggest` with an explicit **`✦ Suggest`** button in Quick Capture for calm, distraction-free writing.
  - **Optional Auto-Extract Business Toggle:** Added `auto_extract_business` (default `false`) in Design Studio -> Privacy Vault for users who prefer automatic background Gemini extraction on Business and Both saves.

## [0.19.0] - 2026-12-21

### Added
- **Voice Capture Choice (Save Audio Only vs. 3-Tier Transcribe, `static/js/app.js`, `app/services/extractor.py`, `app/routers/journal.py`):**
  - Recording a voice note now displays an interactive preview bar with live timer, cross-browser audio format detection (`.webm`, `.mp4`, `.ogg`), playable `<audio controls>`, and explicit **`Save Audio Only`**, **`Transcribe`**, and **`Discard`** actions; saving audio-only works even with an empty text box.
  - Upgraded transcription to a 3-tier pipeline (`gemini-transcribe-1` -> `gemini-4-carbon` multimodal audio fallback -> live browser SpeechRecognition dictation fallback) with Privacy Vault consent enforcement.
- **Ultra-Swift 0ms Perceived UI and Backend Fast Read Cache (`app/services/fast_cache.py`, `app/database.py`, `static/js/app.js`):**
  - Added tenant-scoped in-memory backend read caching (with immediate invalidation on every write), deferred background embedding writes on Quick Capture saves, larger Postgres connection pooling (`pool_size=10, max_overflow=15`), client-side in-memory Stale-While-Revalidate (SWR) caching, 0ms optimistic Pin and Delete updates, and idle prefetching of Stream and Business views.

### Fixed
- **Stats and Analytics Date Period Filtering (`app/services/analytics.py`, `static/js/app.js`, `templates/index.html`):**
  - Preset date filters (`Today`, `3d`, `7d`, `30d`, `90d`, `Year`) now anchor to the user's exact local calendar date (`end_date=localIsoDate()`), fixing UTC timezone drift where `Today` could query tomorrow.
  - Scoped `burnout_warning`, `captures_count`, `correlations`, `current_streak`, and a new live `period_summary` banner strictly to the active date window, guarded by monotonic request sequences so rapid filter clicks never display stale data.

## [0.18.1] - 2026-12-21

### Fixed
- **Instant Save Entry and Guaranteed Stream Visibility (`app/routers/journal.py`, `app/schemas.py`, `app/services/extractor.py`, `app/services/memory.py`, `static/js/app.js`, `static/css/app.css`):**
  - Added `defer_enrichment=True` for Quick Capture saves so `POST /api/journal/captures` persists the encrypted entry, local signals, and local embedding immediately (`< 200ms`) and upgrades Gemini signals and `gemini-embedding-2` vectors asynchronously via FastAPI `BackgroundTasks`.
  - Wrapped Postgres `embedding_vec` updates in an explicit `SAVEPOINT` (`db.begin_nested()`), tightened external AI timeouts, and added a 5-minute cooldown after HTTP `402` from Neon AI Gateway so slow or unfunded AI providers never stall entry saving.
  - Updated `saveCapture()` to lock the Save button while submitting, immediately render newly saved entries without waiting on a second round-trip, and merge any pending IndexedDB `sync_queue` entries directly into Daily Stream with `Pending Sync`, `Retry`, and `Discard` actions so written entries can never disappear.
  - Added fetch timeouts (`AbortController`) and explicit error reporting in `syncOfflineQueue()` plus local calendar date initialization (`localIsoDate()`) instead of UTC dates.
- **Strict Production Platform Secret Loading (`app/config.py`, `app/main.py`):**
  - When `APP_ENV=production`, `get_settings()` ignores local `.env` and `.env.local` files and reads secrets strictly from the deployed platform's environment variables or mounted secret files (`/etc/secrets`, `/run/secrets`, `SECRETS_DIR`, or `<VAR>_FILE`).
  - Added non-sensitive `secrets_source` telemetry to `GET /api/health` so production secret loading can be verified directly after deployment.

## [0.18.0] - 2026-12-18

### Added
- **Phase 3: Executive Automation (`app/services/automation.py`, `app/models.py`, `functions/pulse.ts`, `POST /api/analytics/weekly-reviews/generate`, `POST /api/neon/cron/weekly-review`):**
  - **Automated Weekly Executive Review:** Computes a strictly business-isolated 7-day executive summary with momentum score, burnout readiness, wins, opportunities, blockers, next-week priorities, and coaching note (via PII-redacted `gemini-4-carbon` or instant local fallback), stored encrypted at rest in `weekly_reviews` and triggerable on demand or via the HMAC-signed Neon Function `/cron/weekly-review` route.
  - **Due Decision Review Reminders:** Continuously scans open decisions across all dates to surface overdue, due-today, and upcoming 7-day decisions in Business Cockpit with one-click outcome scoring.
  - **Burnout Early Warning:** Evaluates trailing 14-day sleep streaks, sustained high evening stress, morning energy drops, and high deep-work load with low recovery to display a calibrated risk score (`low`, `elevated`, `high`) and concrete recovery steps across Personal Analytics and Business Cockpit.
- **Phase 4: Enterprise Trust (`app/security.py`, `app/routers/auth.py`, `app/routers/deps.py`, `app/services/compliance.py`, Privacy Vault UI):**
  - **Per-User Envelope Encryption:** Generates a dedicated per-tenant Data Encryption Key (DEK) wrapped by the master KEK on signup, transparently supports legacy KEK records, supports zero-downtime personal key rotation (`POST /api/auth/vault/rotate-key`), and cryptographically shreds the tenant DEK on GDPR account erasure.
  - **Privacy Vault AI Consent Toggles (`GET /api/auth/privacy-status`, `PATCH /api/auth/privacy`):** Enforces per-user *Local-Only AI Mode*, *Exclude Private Entries from External AI*, and *Automated Weekly Review* opt-in across all extraction, voice transcription, semantic embedding, Ask My Year, theme brief, and evening closeout calls, paired with a redacted Security and AI Activity Log.
  - **Login Rate Limiting and Active Session Revocation:** Enforces sliding-window `429 Too Many Requests` login protection (`Retry-After` header) and server-side `token_version` validation enabling instant "Sign Out All Other Devices" (`POST /api/auth/sessions/revoke-all`).

## [0.17.0] - 2026-12-18

### Added
- **Phase 2: Semantic "Ask My Year" with Neon `pgvector` and `gemini-embedding-2` (`app/services/memory.py`, `app/models.py`, `POST /api/analytics/ask`):** Added `capture_embeddings` table with automatic Neon Postgres `pgvector` (`vector(768)` + HNSW cosine index) migration and SQLite JSON cosine fallback, auto-embedding on capture save/edit, lazy historical backfill, PII-redacted `gemini-4-carbon` grounded answer synthesis, starter prompt chips, and ranked `% match` cards with `Open Day` jumps.
- **Phase 2: Living Theme Briefs (`POST /api/journal/stream/theme-brief`, `#stream-theme-brief`):** Displays an auto-updating "Chapter So Far" card at the top of any Life Theme in Journal Stream with momentum tone, narrative trajectory, recurring patterns (prioritizing pinned gems), and open thread focus cue.

### Fixed
- **Typography Loading, Global Display Headings, and Real Typeface Previews (`templates/index.html`, `config/themes.json`, `static/css/app.css`, `static/js/app.js`):** Consolidated all 6 Google Font families into a single verified `display=swap` stylesheet, applied `var(--font-display)` globally across `h1` through `h4` and `var(--font-body)` across interactive controls so font switching visibly transforms every screen, and added explicit typeface `stack_label` badges and true display-font titles on every Design Studio Typography card.

## [0.16.0] - 2026-12-18

### Added
- **Phase 1: Reversible PII Redaction Proxy (`app/services/pii_proxy.py`):** Automatically tokenizes emails, phone numbers, government IDs, account numbers, URL secrets, and optional confidential terms into ephemeral placeholders before outbound Gemini or Neon AI Gateway requests, restoring real values strictly locally after response parsing.
- **Phase 1: Voice-to-Insight Transcription (`POST /api/journal/voice-transcribe`):** Uses `gemini-transcribe-1` on `v1beta` (`mode="smart"`, `store=False`, custom vocabulary built from user Life Themes and stakeholders) to store private voice memos, transcribe clean prose, and immediately surface AI Life Theme, `#tag`, and `@mention` suggestions in Quick Capture.
- **Phase 1: 30-Second Guided AI Evening Closeout (`POST /api/journal/chapter/{entry_date}/closeout-draft`, `#closeout-modal`):** Pre-fills a grounded Chapter Headline, detects completed Top 3 Outcomes from today's notes, suggests calibrated evening pulse scores (`mood_pm`, `focus_pm`, `stress_pm`, `fulfillment_pm`), drafts a closing lesson, and surfaces tomorrow's focus prompt in a one-tap bottom-sheet modal.

## [0.15.0] - 2026-12-18

### Added
- **Gemini Empty-State Card Descriptions (`POST /api/journal/card-descriptions`, `app/services/extractor.py`, `static/js/app.js`):** Added batched `gemini-4-carbon` generation (with 1-hour server cache, client-side cache, and title-aware local fallback) that automatically hydrates tailored one-sentence descriptions per card title whenever Journal Stream Life Themes, Personal Analytics cards, or Business Cockpit cards have no entries yet.

## [0.14.1] - 2026-12-18

### Fixed
- **Production Login Hardening (`app/routers/auth.py`, `app/services/neon_auth.py`, `app/main.py`):**
  - Caught network, timeout, and JSON errors in `neon_auth_sign_in`, `neon_auth_sign_up`, and `_fetch_jwt_with_cookies` so Neon Auth outages never crash login with an unhandled 500.
  - Prevented duplicate primary key (`users_pkey`) errors during login when `BLIND_INDEX_SECRET` or `ENCRYPTION_KEYS` differs between environments by checking existing `users.id` before inserting and reconciling hashes cleanly.
  - Added a structured JSON exception handler in `app/main.py`, missing-secret diagnostics on `GET /api/health` (`config_ok`, `missing_secrets`), quote-trimming for environment secrets in `app/config.py` and `app/database.py`, and HTTP status codes on generic client errors in `static/js/app.js`.
  - Fixed unquoted `asyncpg>=0.30.0` shell redirection in `Dockerfile` (already included in `requirements.txt`).

## [0.14.0] - 2026-12-18

### Added
- **Interactive Signal Intelligence Inspector (`static/js/app.js`, `static/css/app.css`):** Upgraded extracted signal chips on every journal entry into interactive triggers that expand an inline Signal Intelligence Drawer displaying the synthesized title, faithful detail, visual Sentiment and Energy gauges, Business Leverage pips, clickable `#tag` stream filters, and one-click status cycling.
- **Interactive Analytics Visual Suite:**
  - **Life Themes Balance Radar:** Added interactive vertex selection, live Theme Spotlight card with score bar and health status, mobile pill rail, and one-click `Open Theme in Stream` drilldown.
  - **Multi-Metric Rhythm Explorer:** Upgraded Trends chart with live toggle pills for Energy, Focus, Mood, Stress, Sleep, and Deep Work, smooth SVG polylines with area shading, interactive day crosshair inspector, and `Open Day` jump.
  - **Life Graph 2D Quadrant Plot:** Added an interactive Energy vs. Sentiment bubble plot (`Energizers` vs. `Friction`) with type filter pills, spotlight insights, and one-click `Search Notes` drilldown.
- **Interactive Business Cockpit and AI Transparency:** Added a clickable Business Signal Mix bar (`Wins`, `Opportunities`, `Blockers`) that filters the Chronicle directly, clickable `#topic` and `@person` briefing chips, dual Confidence vs. Outcome calibration bars on scored decisions, and an interactive Quick Capture AI engine status badge (`#ai-engine-pill`).

## [0.13.0] - 2026-12-18

### Added
- **Direct Gemini 4 SDK Readiness (`google-genai>=3.8.0`):** Installed `google-genai` as a core dependency, fixed `AI_PROVIDER=auto` to automatically route to Gemini whenever `GEMINI_API_KEY` or `GOOGLE_API_KEY` is configured, and added `GET /api/journal/ai-status` plus `ai_engine` telemetry in `GET /api/neon/status`.
- **Tightened High-Thinking Signal Extraction (`app/services/extractor.py`):** Upgraded `extract_intelligence()` to pass every user's active custom Life Themes into `gemini-4-carbon` (`thinking_level="high"`, `store=False`, Pydantic structured JSON schema), enforcing strict grounding in the entry text, crisp executive titles, deduplication, and calibrated business value scoring.
- **AI-Powered Smart Draft Suggestions (`POST /api/journal/suggest`):** Added `suggest_for_draft_ai()` leveraging `gemini-4-carbon` (`GEMINI_SUGGEST_THINKING_LEVEL=low`) with a 45-second cache, custom Life Theme matching with rationale tooltips, and sequence-guarded Quick Capture rendering in `static/js/app.js`.

## [0.12.1] - 2026-12-18

### Changed
- Upgraded default Gemini model from deprecated `gemini-2.5-flash` to `gemini-4-carbon` with `GEMINI_THINKING_LEVEL=high` across `.env.example`, `app/config.py`, and `README.md`.
- Migrated optional Gemini extraction in `app/services/extractor.py` to the `google-genai` (`>=3.8.0`) Interactions API (`client.interactions.create`) with `thinking_level="high"`, structured JSON schema `response_format`, and `store=False` for PII privacy.

## [0.12.0] - 2026-12-18

### Added
- **Neon Cloud Platform Integration (`neon.ts`, `app/routers/neon.py`):** Initialized and deployed all six Neon services (`postgres`, `auth`, `ai-gateway`, `object-storage`, `functions`, `realtime`) on the `production` branch with automatic `.env.local` loading in `app/config.py`.
- **Lakebase Postgres Driver Support (`app/database.py`):** Added asyncpg URL normalization (stripping libpq `sslmode` and `channel_binding` query params, enabling TLS, disabling prepared statement caching for `-pooler` endpoints), direct `DATABASE_URL_UNPOOLED` DDL migrations, and `X-Neon-Txid` transaction headers on writes.
- **Neon Managed Auth Bridge (`app/services/neon_auth.py`, `app/routers/deps.py`, `app/routers/auth.py`):** Wired Neon Auth email sign-up and sign-in synchronization plus cryptographic `NEON_AUTH_JWKS_URL` Bearer JWT verification alongside encrypted PII profiles.
- **Neon Object Storage (`app/services/storage.py`):** Wired path-style SigV4 S3 uploads and authenticated reads into `/api/journal/media`, `/api/studio/banner-upload`, `/api/media/{filename}`, and GDPR erasure with seamless local disk fallback.
- **Neon AI Gateway (`app/services/extractor.py`):** Wired OpenAI-compatible `/v1/chat/completions` enrichment and `/v1/models` health probing via `NEON_AI_GATEWAY_BASE_URL` and `NEON_AI_GATEWAY_TOKEN` with instant local NLP fallback.
- **Neon Functions and Realtime (`functions/pulse.ts`, `src/realtime-client.ts`, `scripts/build.mjs`):** Deployed Node 24 `pulse` Function with `pg` pooling, `@neon/functions`, `jose` JWKS / HMAC authentication, and `@neon/realtime/server` query sealing; bundled browser `@neon/realtime/client` for live multi-device capture sync and added `npm run build` plus `scripts/verify_neon_e2e.mjs`.

## [0.11.0] - 2026-12-18

### Added
- **Offline-First PWA Data and Sync (`static/js/offline.js`):** Added tenant-scoped IndexedDB caching for offline reads across Today, Journal Stream, Analytics, Business, and Design Studio, plus an automatic pending-write outbox with optimistic UI updates, top-bar sync pill, reconnection replay, and full local PII wipe on Sign Out or Account Erasure.
- **Production Deployment Package:** Added non-root `Dockerfile`, `.dockerignore`, `Procfile`, and step-by-step [DEPLOYMENT.md](DEPLOYMENT.md) covering secret generation, Neon PostgreSQL setup, Render, Google Cloud Run, self-hosted Docker + Caddy, and mobile PWA installation.

## [0.10.0] - 2026-12-18

### Added
- **Unified Bento Hub + Focused Workspace Navigation:** Extended the Apple-style Bento Bookshelf and focused detail navigation pattern across **Personal Analytics**, **Business Cockpit**, and **Design Studio**, each featuring live preview cards, `← Overview` back navigation, and quick section switcher pills.
- **New Typography System and Font Picker:** Upgraded default fonts to **Modern Atelier** (`Bricolage Grotesque` display and `DM Sans` body) and added 5 selectable typography pairings (*Modern Atelier*, *Editorial Classic*, *Warm Storyteller*, *Executive Geometric*, and *Apple System Native*) inside Design Studio.

## [0.9.0] - 2026-12-18

### Added
- **Life Theme Bookshelf and Master-Detail Reader (Option 1):** Redesigned Journal Stream into a two-stage Apple Journal experience featuring a colorful Bento Bookshelf (`GET /api/journal/stream/summary`), Pinned Reference Gems quick-jump strip, 2-pane Master-Detail Reader on desktop, and smooth mobile push navigation.
- **Entry Pinning (`is_pinned`):** Added `is_pinned` column with automatic non-destructive schema migration (`app/database.py`) and `PATCH /api/journal/captures/{id}/pin` so key reference entries stay surfaced at the top of any Life Theme.
- **Scalable Stream Pagination:** Upgraded `GET /api/journal/stream` with `limit`, `offset`, `has_more`, `next_offset`, and `pinned_only` filters with Load More support for thousands of entries.

## [0.8.0] - 2026-12-18

### Added
- Apple SwiftUI-inspired visual polish: liquid frosted-glass top bar and floating iOS capsule bottom dock, spring motion transitions, SF-style inline SVG navigation icons, custom tactile range sliders with live expressive descriptors, sparkle celebrations on entry saves and completed outcomes, and subtle haptic feedback.
- Mobile-first PWA ergonomics: Apple standalone web app meta tags, safe-area inset handling, 16px mobile inputs preventing iOS Safari auto-zoom, 44px touch targets, horizontally swipeable toolbars and Life Theme rails, 2-column mobile KPI and Studio grids, and native slide-up bottom-sheet modals.

## [0.7.2] - 2026-12-15

### Fixed
- Upgraded text input fields across Daily Pulse, Top 3 Outcomes, Decision Ledger, Quick Capture, and Design Studio to wrap seamlessly and auto-grow vertically whenever text exceeds the box width.
- Added strict word wrapping (`overflow-wrap: anywhere`) across all journal, analytics, and business cards to prevent horizontal overflow.

## [0.7.1] - 2026-12-15

### Fixed
- Confirmed zero upper limit on custom Life Themes across backend, UI copy, and analytics charts; Personal Analytics automatically adapts cleanly from radar polygon (3 to 10 themes) to a full bar layout for 11 or more Life Themes.

## [0.7.0] - 2026-12-15

### Changed
- Removed the 7-item cap on Life Themes in Design Studio and `PATCH /api/studio/preferences` so users can add as many custom Life Themes as they choose (minimum 1 active theme).
- Added a confirmation dialog alert before removing any Life Theme in Design Studio while clarifying that existing journal entries remain safe.

## [0.6.1] - 2026-12-15

### Fixed
- Hid the daily date picker on Journal Stream and non-daily views so Journal Stream clearly lists all documented journals per Life Theme without date selection.
- Switched Service Worker (`static/sw.js`) to network-first for HTML, CSS, and JS with cache-busting query versions and `no-store` API fetches so live edits and new views load immediately.
- Hardened inline Edit, Save, Remove, and Open Day click handlers in Journal Stream and raised default stream fetch limit to 2000 entries.

## [0.6.0] - 2026-12-15

### Added
- Live Quick Capture intelligence suggestions (`POST /api/journal/suggest`) offering one-click `#tags`, `@mentions` (upgrading typed names in place without duplication), and Life Theme hints before an entry is saved.
- Dedicated **Journal Stream** navigation view (`GET /api/journal/stream`) serving as a complete cross-date reference library grouped by Life Theme with live theme counts, keyword search, domain filter, Open Day navigation, inline editing, and confirmed deletion.

## [0.5.0] - 2026-12-15

### Added
- Editorial Business Cockpit redesign featuring an Executive Briefing hero card, SVG Momentum Ring (0 to 100), auto-synthesized story narrative, focus topic chips, stakeholder mentions, and suggested next focus actions.
- Chronological "What Has Been Happening" Business Chronicle rendering rich formatted business entries with category filters (`All`, `Wins`, `Opportunities`, `Blockers`) while strictly excluding private personal entries.
- Visual 5-pip business value meters on Opportunity Radar cards, color-coded Wins and Friction Watch cards with quick status cycling, Decision Ledger confidence bars, and an in-app Decision Outcome Scoring modal.

## [0.4.2] - 2026-12-15

### Changed
- Standardized user-facing terminology across the Sign In page, Quick Capture selector, Daily Stream grouping, Personal Analytics balance chart, Design Studio, API validation messages, and README to "Life Themes".

## [0.4.1] - 2026-12-15

### Changed
- Updated Sign In badge and Design Studio editor labels from "7 Life Pillars" to "Themes" for clearer, minimalist user experience.

## [0.4.0] - 2026-12-15

### Added
- Full pillar management in Design Studio allowing users to add, rename, recolor, remove, and reset between 1 and 7 custom life pillars (`PATCH /api/studio/preferences`).
- Expanded Design Studio catalog to 10 colorful palettes (including Saffron Ochre, Amethyst Studio, Desert Canyon, Matcha Blossom, Nordic Indigo, and Obsidian Emerald), 12 artistic textures and patterns with live miniature preview swatches, and 8 cover artworks (including 4 new bespoke editorial paintings and Sunset Atelier gradient).
- Adaptive Life Balance visualization in Personal Analytics for 1 to 7 custom pillars.

## [0.3.0] - 2026-12-14

### Added
- Quick Capture formatting toolbar supporting bold, italic, headings, numbered lists, bullet lists, checklists, quotes, keyboard shortcuts, automatic list continuation on Enter, and live formatted preview.
- Inline editing for Daily Stream entries via `PATCH /api/journal/captures/{capture_id}` with encrypted persistence and refreshed signal extraction.
- Pillar-grouped Daily Stream layout (with Timeline toggle) applying each pillar's live custom color to group headers and entry cards.
- Confirmation modal before deleting any Daily Stream entry.
- Full date-range filtering (`days=1..365`, `start_date`, `end_date`) across Personal Analytics, Business Cockpit, entity mentions, and decisions with live date-picker controls.

### Fixed
- Explicit user `pillar_hint` selection now takes priority over keyword fallback during extraction.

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
