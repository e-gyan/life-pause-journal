import crypto from "node:crypto";
import { attachDatabasePool } from "@neon/functions";
import { createRealtime, rawSql } from "@neon/realtime/server";
import { createRemoteJWKSet, jwtVerify } from "jose";
import { Pool } from "pg";

interface CaptureLiveRow {
  id: string;
  entry_date: string;
  captured_at: string;
  modality: string;
  domain: string;
  sentiment_score: number | null;
  is_pinned: boolean;
}

interface ChapterLiveRow {
  id: string;
  entry_date: string;
  dominant_pillar: string | null;
  sentiment_avg: number | null;
  energy_am: number | null;
  mood_pm: number | null;
}

function normalizePgUrl(url: string): string {
  return url.includes("sslmode=require")
    ? url.replace("sslmode=require", "sslmode=verify-full")
    : url;
}

function parseDatabaseName(url: string): string {
  try {
    const parsed = new URL(url);
    return parsed.pathname.replace(/^\//, "") || "neondb";
  } catch {
    return "neondb";
  }
}

const databaseUrl = process.env.DATABASE_URL ?? "";
const realtimeSecret = process.env.NEON_REALTIME_SECRET ?? "";
const authBaseUrl = process.env.NEON_AUTH_BASE_URL ?? "";
const authJwksUrl = process.env.NEON_AUTH_JWKS_URL ?? "";

const pool = new Pool({
  connectionString: normalizePgUrl(databaseUrl),
  max: 5,
});
attachDatabasePool(pool);

const dbName = parseDatabaseName(databaseUrl);
const realtime = realtimeSecret
  ? createRealtime({ secret: realtimeSecret, db: dbName })
  : null;

const jwks = authJwksUrl ? createRemoteJWKSet(new URL(authJwksUrl)) : null;

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
    },
  });
}

function verifyInternalSignature(request: Request, expectedUserId: string): boolean {
  if (!realtimeSecret) return false;
  const ts = request.headers.get("x-pulse-timestamp") ?? "";
  const headerUserId = request.headers.get("x-pulse-user-id") ?? "";
  const providedSig = request.headers.get("x-pulse-signature") ?? "";
  if (!ts || !headerUserId || !providedSig || headerUserId !== expectedUserId) {
    return false;
  }

  const tsNum = Number(ts);
  if (!Number.isFinite(tsNum) || Math.abs(Math.floor(Date.now() / 1000) - tsNum) > 120) {
    return false;
  }

  const expectedSig = crypto
    .createHmac("sha256", realtimeSecret)
    .update(`${ts}.${headerUserId}`)
    .digest("hex");

  const a = Buffer.from(providedSig, "utf8");
  const b = Buffer.from(expectedSig, "utf8");
  if (a.length !== b.length) return false;
  return crypto.timingSafeEqual(a, b);
}

async function verifyBearerJwt(request: Request): Promise<string | null> {
  if (!jwks || !authBaseUrl) return null;
  const authHeader = request.headers.get("authorization") ?? "";
  if (!authHeader.startsWith("Bearer ")) return null;
  const token = authHeader.slice("Bearer ".length).trim();
  if (!token) return null;

  try {
    const origin = new URL(authBaseUrl).origin;
    const { payload } = await jwtVerify(token, jwks, {
      issuer: origin,
      audience: origin,
    });
    return typeof payload.sub === "string" ? payload.sub : null;
  } catch {
    return null;
  }
}

async function authorizeUser(request: Request, requestedUserId?: string): Promise<string | null> {
  if (requestedUserId && verifyInternalSignature(request, requestedUserId)) {
    return requestedUserId;
  }
  const jwtSub = await verifyBearerJwt(request);
  if (jwtSub) {
    if (!requestedUserId || requestedUserId === jwtSub) {
      return jwtSub;
    }
  }
  return null;
}

export default async function pulseHandler(request: Request): Promise<Response> {
  const url = new URL(request.url);
  const path = url.pathname.replace(/\/+$/, "") || "/";

  if (request.method === "GET" && (path === "/" || path === "/health")) {
    try {
      const result = await pool.query<{ db: string; server_time: string }>(
        "SELECT current_database() AS db, now()::text AS server_time"
      );
      const row = result.rows[0];
      return jsonResponse({
        status: "ok",
        service: "life-pause-pulse",
        runtime: "neon-functions-node24",
        database: row?.db ?? dbName,
        server_time: row?.server_time ?? null,
        realtime_sealing_ready: Boolean(realtime),
        jwks_ready: Boolean(jwks),
      });
    } catch (err) {
      return jsonResponse(
        {
          status: "error",
          detail: err instanceof Error ? err.message : "Database check failed",
        },
        500
      );
    }
  }

  if (request.method === "POST" && path === "/realtime/seal") {
    if (!realtime) {
      return jsonResponse({ error: "Realtime sealing secret is not configured." }, 503);
    }

    let body: { userId?: string; scope?: string };
    try {
      body = (await request.json()) as { userId?: string; scope?: string };
    } catch {
      return jsonResponse({ error: "Invalid JSON payload." }, 400);
    }

    const userId = await authorizeUser(request, body.userId);
    if (!userId) {
      return jsonResponse({ error: "Unauthorized." }, 401);
    }

    const scope = body.scope === "chapters" ? "chapters" : "captures";
    const query =
      scope === "chapters"
        ? rawSql<ChapterLiveRow>(
            `SELECT id, entry_date, dominant_pillar, sentiment_avg, energy_am, mood_pm
             FROM daily_chapters
             WHERE user_id = $1
             ORDER BY entry_date DESC
             LIMIT 30`,
            [userId]
          )
        : rawSql<CaptureLiveRow>(
            `SELECT id, entry_date, captured_at, modality, domain, sentiment_score, is_pinned
             FROM captures
             WHERE user_id = $1
             ORDER BY captured_at DESC
             LIMIT 50`,
            [userId]
          );

    const sealed = await realtime.seal({ query });
    return jsonResponse(sealed);
  }

  if (request.method === "POST" && path === "/insights/pulse") {
    let body: { userId?: string };
    try {
      body = (await request.json()) as { userId?: string };
    } catch {
      return jsonResponse({ error: "Invalid JSON payload." }, 400);
    }

    const userId = await authorizeUser(request, body.userId);
    if (!userId) {
      return jsonResponse({ error: "Unauthorized." }, 401);
    }

    const [capRes, chapRes] = await Promise.all([
      pool.query<{
        total_captures: string;
        pinned_captures: string;
        avg_sentiment: string | null;
        latest_entry_date: string | null;
      }>(
        `SELECT
           COUNT(*)::text AS total_captures,
           COUNT(*) FILTER (WHERE is_pinned = TRUE)::text AS pinned_captures,
           ROUND(AVG(sentiment_score)::numeric, 3)::text AS avg_sentiment,
           MAX(entry_date)::text AS latest_entry_date
         FROM captures
         WHERE user_id = $1`,
        [userId]
      ),
      pool.query<{ total_chapters: string }>(
        `SELECT COUNT(*)::text AS total_chapters
         FROM daily_chapters
         WHERE user_id = $1`,
        [userId]
      ),
    ]);

    const capRow = capRes.rows[0];
    const chapRow = chapRes.rows[0];
    return jsonResponse({
      source: "neon-function-pulse",
      database: dbName,
      total_captures: Number(capRow?.total_captures ?? 0),
      pinned_captures: Number(capRow?.pinned_captures ?? 0),
      total_chapters: Number(chapRow?.total_chapters ?? 0),
      avg_sentiment: capRow?.avg_sentiment ? Number(capRow.avg_sentiment) : null,
      latest_entry_date: capRow?.latest_entry_date ?? null,
    });
  }

  if (request.method === "POST" && path === "/cron/weekly-review") {
    const cronAuthorized = verifyInternalSignature(request, "cron") || Boolean(await verifyBearerJwt(request));
    if (!cronAuthorized) {
      return jsonResponse({ error: "Unauthorized cron trigger." }, 401);
    }

    const [activeRes, dueRes, fatigueRes] = await Promise.all([
      pool.query<{ active_users: string }>(
        `SELECT COUNT(DISTINCT user_id)::text AS active_users
         FROM daily_chapters
         WHERE entry_date >= CURRENT_DATE - INTERVAL '7 days'`
      ),
      pool.query<{ due_decisions: string }>(
        `SELECT COUNT(*)::text AS due_decisions
         FROM decisions
         WHERE status = 'open' AND review_date <= CURRENT_DATE`
      ),
      pool.query<{ high_stress_users: string }>(
        `SELECT COUNT(DISTINCT user_id)::text AS high_stress_users
         FROM daily_chapters
         WHERE entry_date >= CURRENT_DATE - INTERVAL '7 days'
           AND (stress_pm >= 4 OR (sleep_hours IS NOT NULL AND sleep_hours < 6.5))`
      ),
    ]);

    let webhookStatus: number | null = null;
    const webhookUrl = (process.env.APP_WEBHOOK_URL ?? "").trim().replace(/\/+$/, "");
    if (webhookUrl && realtimeSecret) {
      try {
        const ts = String(Math.floor(Date.now() / 1000));
        const sig = crypto
          .createHmac("sha256", realtimeSecret)
          .update(`${ts}.cron`)
          .digest("hex");
        const res = await fetch(`${webhookUrl}/api/neon/cron/weekly-review`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-Pulse-Timestamp": ts,
            "X-Pulse-User-Id": "cron",
            "X-Pulse-Signature": sig,
          },
          body: JSON.stringify({ trigger: "neon_cron" }),
        });
        webhookStatus = res.status;
      } catch {
        webhookStatus = 0;
      }
    }

    return jsonResponse({
      status: "ok",
      service: "life-pause-weekly-cron",
      database: dbName,
      active_users_7d: Number(activeRes.rows[0]?.active_users ?? 0),
      due_decisions_total: Number(dueRes.rows[0]?.due_decisions ?? 0),
      fatigue_watch_users: Number(fatigueRes.rows[0]?.high_stress_users ?? 0),
      webhook_dispatched: Boolean(webhookUrl),
      webhook_status: webhookStatus,
    });
  }

  return jsonResponse({ error: "Not found." }, 404);
}
