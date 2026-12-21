# Deployment Guide

This guide explains the recommended production architecture and step-by-step deployment process for **Life Pause Journal**.

---

## 1. Recommended Production Architecture

For a multi-user personal and business PWA with encrypted PII and offline sync, the strongest low-maintenance architecture is:

| Layer | Recommended Service | Why |
| :--- | :--- | :--- |
| **App Server (PWA and API)** | **Render**, **Google Cloud Run**, or **Fly.io** (via included `Dockerfile`) | Automatic HTTPS TLS (required for PWA installation and Service Workers), zero-downtime deploys, and swift cold/warm response. |
| **Database** | **Neon Serverless PostgreSQL** (or managed Postgres) | Scales cleanly for multi-user workloads, automated point-in-time backups, and zero local disk loss on container restarts. |
| **Media Storage (Optional at scale)** | Persistent volume or S3 / Cloudflare R2 | Required if you upload voice memos or custom covers across ephemeral containers. |

---

## 2. Step-by-Step Setup (10 Minutes)

### Step 1: Generate Production Security Secrets
Run this command locally once and save the output in a password manager (never commit these values to Git):

```powershell
.\.venv\Scripts\python.exe -c "import secrets; from cryptography.fernet import Fernet; print('ENCRYPTION_KEYS=' + Fernet.generate_key().decode()); print('SESSION_SECRET=' + secrets.token_urlsafe(48)); print('BLIND_INDEX_SECRET=' + secrets.token_urlsafe(48))"
```

### Step 2: Provision Managed PostgreSQL (Neon Recommended)
1. Create a free or paid project at Neon (or any managed PostgreSQL provider).
2. Copy the PostgreSQL connection string and ensure the SQLAlchemy async driver prefix is `postgresql+asyncpg://`:
   ```text
   postgresql+asyncpg://USER:PASSWORD@HOST/DATABASE?ssl=require
   ```
3. Tables and additive column migrations initialize automatically on first startup.

### Step 3: Push Code to GitHub
```powershell
cd C:\Users\eaffu\Documents\GitHub\life-pause-journal
git remote add origin https://github.com/<your-username>/life-pause-journal.git
git push -u origin main --tags
```

### Step 4: Deploy Container (Choose One Host)

#### Option A: Render (Fastest Managed Deploy)
1. In Render, choose **New -> Web Service** and connect your GitHub repository.
2. Select **Runtime: Docker** (uses the included `Dockerfile`).
3. Set Health Check Path to `/api/health`.
4. Add the required Environment Variables from Section 3 below.
5. Attach a Persistent Disk mounted at `/app/data/uploads` if you store voice memos or custom cover images.
6. Click **Create Web Service**; Render provisions HTTPS automatically.

#### Option B: Google Cloud Run (Serverless Scale)
```powershell
gcloud run deploy life-pause-journal `
  --source . `
  --region us-central1 `
  --allow-unauthenticated `
  --set-env-vars "APP_ENV=production,ENABLE_DEMO_SEED=false,SESSION_COOKIE_SECURE=true" `
  --set-secrets "DATABASE_URL=lpj-db-url:latest,ENCRYPTION_KEYS=lpj-enc-keys:latest,SESSION_SECRET=lpj-sess:latest,BLIND_INDEX_SECRET=lpj-blind:latest"
```

#### Option C: Self-Hosted VPS (Docker and Caddy HTTPS)
```bash
docker build -t life-pause-journal:latest .
docker run -d --name life-pause --restart unless-stopped \
  -p 127.0.0.1:8000:8000 \
  --env-file .env.production \
  -v /var/lib/life-pause/uploads:/app/data/uploads \
  life-pause-journal:latest
```
Put **Caddy** in front of `127.0.0.1:8000` with your custom domain for automatic Let's Encrypt HTTPS certificates.

### Step 5: Install as a Mobile PWA and Verify Offline Mode
1. Open your live `https://` domain on iOS Safari (**Share -> Add to Home Screen**) or Android Chrome (**Install App**).
2. Sign in and visit Today, Journal Stream, Analytics, and Business once to warm the tenant-scoped IndexedDB cache.
3. Enable Airplane Mode, log an entry, and confirm the top bar displays **Offline ; 1 queued**.
4. Disable Airplane Mode and verify automatic sync completes cleanly.

---

## 3. Required Production Environment Variables

| Variable | Production Value | Purpose |
| :--- | :--- | :--- |
| `APP_ENV` | `production` | Enforces strict secret validation and disables demo credentials. |
| `ENABLE_DEMO_SEED` | `false` | Explicitly disables demo user creation. |
| `SESSION_COOKIE_SECURE` | `true` | Marks session cookies HTTPS-only. |
| `DATABASE_URL` | `postgresql+asyncpg://...` | Managed PostgreSQL database connection. |
| `ENCRYPTION_KEYS` | `<Fernet key>` | Field-level PII encryption; prepend a new key separated by `,` for zero-downtime key rotation. |
| `SESSION_SECRET` | `<48+ char random>` | HMAC-SHA256 session cookie signing key. |
| `BLIND_INDEX_SECRET` | `<48+ char random>` | Keyed HMAC-SHA256 email blind-index secret. |
| `AI_PROVIDER` | `local` or `gemini` | Optional; set `gemini` and `GEMINI_API_KEY` to enable cloud AI enrichment. |

---

## 4. Production Security and Operations Checklist
- **Strict Production Secret Reading:** When `APP_ENV=production`, the application ignores local `.env` and `.env.local` files and reads secrets strictly from the deployed platform's environment variables or mounted secret files (`/etc/secrets/<NAME>` on Render, `/run/secrets/<NAME>` on Docker/Cloud Run, custom `SECRETS_DIR`, or `<VAR>_FILE` paths). Confirm via `GET /api/health` (`config_ok: true`, `secrets_source`).
- **HTTPS Required:** PWA installation, Service Workers, voice recording, and `Secure` cookies require HTTPS.
- **Zero-Downtime Key Rotation:** Generate a new Fernet key and set `ENCRYPTION_KEYS=NEW_KEY,OLD_KEY`. Existing records decrypt with `OLD_KEY` while all new writes encrypt with `NEW_KEY`.
- **Database Backups:** Enable automated daily backups and point-in-time recovery on your managed PostgreSQL instance.
- **Device Privacy:** Offline IndexedDB cache is scoped per `user_id` and wiped immediately on **Sign Out** or **Erase Account**.
