import crypto from "node:crypto";
import { createRealtimeClient } from "@neon/realtime/client";
import WebSocket from "ws";

// Provide global WebSocket for @neon/realtime/client in Node verification
if (typeof globalThis.WebSocket === "undefined") {
  globalThis.WebSocket = WebSocket;
}

const BASE = process.env.APP_URL || "http://127.0.0.1:8000";

function assert(cond, msg) {
  if (!cond) {
    throw new Error(`ASSERTION FAILED: ${msg}`);
  }
}

function extractCookie(res) {
  const setCookies = res.headers.getSetCookie ? res.headers.getSetCookie() : [];
  for (const raw of setCookies) {
    const pair = raw.split(";")[0];
    if (pair.startsWith("lpj_session=")) return pair;
  }
  const single = res.headers.get("set-cookie") || "";
  const match = single.match(/lpj_session=[^;]+/);
  return match ? match[0] : "";
}

async function run() {
  console.log("=== Life Pause Journal: Neon End-to-End Verification ===");

  // 1. Check /api/health and /api/neon/status
  const healthRes = await fetch(`${BASE}/api/health`);
  assert(healthRes.status === 200, `Expected 200 from /api/health, got ${healthRes.status}`);
  const health = await healthRes.json();
  console.log(`[1/7] App Health: ${health.status} (v${health.version})`);

  const statusRes = await fetch(`${BASE}/api/neon/status`);
  assert(statusRes.status === 200, `Expected 200 from /api/neon/status, got ${statusRes.status}`);
  const neonStatus = await statusRes.json();
  console.log("[2/7] Neon Services Status:");
  for (const [name, info] of Object.entries(neonStatus.services)) {
    console.log(`      - ${name}: ${info.status}${info.database ? ` (db=${info.database})` : ""}${info.bucket ? ` (bucket=${info.bucket})` : ""}${info.url ? ` (${info.url})` : ""}`);
  }
  assert(neonStatus.services.postgres.status === "ready", "Lakebase Postgres must be ready");
  assert(neonStatus.services.auth.status === "ready", "Neon Auth JWKS must be ready");
  assert(neonStatus.services.object_storage.status === "ready", "Neon Object Storage must be ready");
  assert(neonStatus.services.functions.status === "ready", "Neon Function must be ready");
  assert(neonStatus.services.realtime.status === "ready", "Neon Realtime must be ready");

  // 2. Test Neon Auth (register -> sign-in -> JWKS Bearer auth -> invalid creds rejected)
  const rand = crypto.randomBytes(5).toString("hex");
  const email = `e2e.${rand}@lifepause.app`;
  const password = `NeonTest2027!${rand}`;

  const unauthRes = await fetch(`${BASE}/api/auth/me`);
  assert(unauthRes.status === 401, `Protected route must reject unauthenticated requests (got ${unauthRes.status})`);

  const regRes = await fetch(`${BASE}/api/auth/register`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      email,
      full_name: "Neon E2E Verifier",
      password,
      timezone: "UTC",
      business_role: "Systems Architect",
    }),
  });
  if (regRes.status !== 201) {
    throw new Error(`Register failed: ${regRes.status} ${await regRes.text()}`);
  }
  const cookie = extractCookie(regRes);
  const regNeonJwt = regRes.headers.get("x-neon-auth-token");
  const profile = await regRes.json();
  const csrf = profile.csrf_token;
  assert(cookie && csrf, "Session cookie and CSRF token must be issued");

  const loginRes = await fetch(`${BASE}/api/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  assert(loginRes.status === 200, `Login failed: ${loginRes.status}`);
  const loginNeonJwt = loginRes.headers.get("x-neon-auth-token") || regNeonJwt;
  assert(loginNeonJwt, "Neon Managed Auth JWT must be issued on register or login");

  const badLoginRes = await fetch(`${BASE}/api/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password: "WrongPassword999!" }),
  });
  assert(badLoginRes.status === 401, `Wrong password must fail with 401 (got ${badLoginRes.status})`);

  const bearerMeRes = await fetch(`${BASE}/api/auth/me`, {
    headers: { Authorization: `Bearer ${loginNeonJwt}` },
  });
  assert(bearerMeRes.status === 200, `Neon Auth JWKS Bearer token verification failed (${bearerMeRes.status})`);
  const bearerProfile = await bearerMeRes.json();
  assert(bearerProfile.id === profile.id, "Neon Auth JWT subject must resolve to the same tenant user");
  console.log(`[3/7] Neon Auth: sign-up, sign-in, invalid-password rejection, and JWKS Bearer JWT verified (user=${profile.id})`);

  const authHeaders = {
    Cookie: cookie,
    "X-CSRF-Token": csrf,
    "Content-Type": "application/json",
  };

  try {
    // 3. Test Lakebase Postgres write + txid + encrypted read
    const cap1Res = await fetch(`${BASE}/api/journal/captures`, {
      method: "POST",
      headers: authHeaders,
      body: JSON.stringify({
        modality: "text",
        raw_text: "Shipped Neon cloud migration and verified encrypted Lakebase Postgres writes #neon #win",
        domain: "business",
        visibility: "business_workspace",
        pillar_hint: "work_business",
      }),
    });
    assert(cap1Res.status === 201, `Capture create failed: ${cap1Res.status}`);
    const txid1 = cap1Res.headers.get("x-neon-txid");
    const cap1 = await cap1Res.json();
    assert(txid1, "Postgres write must emit X-Neon-Txid header");

    const streamRes = await fetch(`${BASE}/api/journal/stream`, {
      headers: { Cookie: cookie },
    });
    assert(streamRes.status === 200, "Stream fetch failed");
    const streamData = await streamRes.json();
    assert(streamData.captures.some((c) => c.id === cap1.id), "Saved capture must be readable from Lakebase Postgres");
    console.log(`[4/7] Lakebase Postgres: encrypted capture saved and retrieved (id=${cap1.id}, txid=${txid1})`);

    // 4. Test Neon Object Storage upload + authenticated read back
    const pngBytes = Buffer.from(
      "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
      "base64"
    );
    const form = new FormData();
    form.append("file", new Blob([pngBytes], { type: "image/png" }), "neon-e2e.png");
    const uploadRes = await fetch(`${BASE}/api/journal/media`, {
      method: "POST",
      headers: { Cookie: cookie, "X-CSRF-Token": csrf },
      body: form,
    });
    if (uploadRes.status !== 200) {
      throw new Error(`Media upload failed: ${uploadRes.status} ${await uploadRes.text()}`);
    }
    const uploadBody = await uploadRes.json();
    assert(uploadBody.storage === "neon_object_storage", `Expected neon_object_storage, got ${uploadBody.storage}`);

    const mediaRes = await fetch(`${BASE}${uploadBody.media_url}`, {
      headers: { Cookie: cookie },
    });
    assert(mediaRes.status === 200, `Media download failed: ${mediaRes.status}`);
    const downloaded = Buffer.from(await mediaRes.arrayBuffer());
    assert(downloaded.equals(pngBytes), "Downloaded object bytes must match uploaded PNG byte-for-byte");
    console.log(`[5/7] Neon Object Storage: uploaded and verified byte-for-byte read (${uploadBody.media_url})`);

    // 5. Test Neon Function (authenticated pulse + unauthenticated rejection)
    const fnUrl = neonStatus.services.functions.url;
    const unauthFnRes = await fetch(`${fnUrl}/insights/pulse`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ userId: profile.id }),
    });
    assert(unauthFnRes.status === 401, `Neon Function must reject unauthenticated calls (got ${unauthFnRes.status})`);

    const pulseRes = await fetch(`${BASE}/api/neon/pulse`, {
      headers: { Cookie: cookie },
    });
    assert(pulseRes.status === 200, `Neon Function pulse failed: ${pulseRes.status}`);
    const pulse = await pulseRes.json();
    assert(pulse.total_captures >= 1, `Expected total_captures >= 1 from Neon Function, got ${pulse.total_captures}`);
    console.log(`[6/7] Neon Functions: authenticated /insights/pulse returned total_captures=${pulse.total_captures}, unauthenticated rejected with 401`);

    // 6. Test Neon Realtime (seal query -> live WebSocket subscribe -> write new capture -> receive live update)
    const sealRes = await fetch(`${BASE}/api/neon/realtime/seal`, {
      method: "POST",
      headers: authHeaders,
      body: JSON.stringify({ scope: "captures" }),
    });
    assert(sealRes.status === 200, `Realtime seal failed: ${sealRes.status}`);
    const sealedPayload = await sealRes.json();
    assert(sealedPayload.enabled && sealedPayload.realtime_url && sealedPayload.sealed_query?.capability, "Sealed query missing");

    const rtClient = createRealtimeClient({
      url: sealedPayload.realtime_url,
      logLevel: "error",
    });

    const sub = rtClient.subscribe(sealedPayload.sealed_query);
    let cap2Id = "";
    const liveVerified = await new Promise((resolve, reject) => {
      const timeout = setTimeout(() => {
        sub.unsubscribe();
        rtClient.close();
        reject(new Error("Timed out waiting for Neon Realtime live snapshot and insert event"));
      }, 20_000);

      let triggeredInsert = false;
      sub.onChange(async (snap) => {
        if (snap.status === "error") {
          clearTimeout(timeout);
          sub.unsubscribe();
          rtClient.close();
          reject(new Error(`Realtime subscription error: ${snap.error?.message || "unknown"}`));
          return;
        }
        if (snap.status === "live" && Array.isArray(snap.data)) {
          if (!triggeredInsert && snap.data.some((r) => r.id === cap1.id)) {
            triggeredInsert = true;
            // Write a second capture to prove real-time WAL streaming delivers it live
            const cap2Res = await fetch(`${BASE}/api/journal/captures`, {
              method: "POST",
              headers: authHeaders,
              body: JSON.stringify({
                modality: "text",
                raw_text: "Second capture proving Neon Realtime streams live Postgres commits #realtime",
                domain: "personal",
                visibility: "private",
                pillar_hint: "mind",
              }),
            });
            const cap2 = await cap2Res.json();
            cap2Id = cap2.id;
          } else if (cap2Id && snap.data.some((r) => r.id === cap2Id)) {
            clearTimeout(timeout);
            sub.unsubscribe();
            rtClient.close();
            resolve({ initialId: cap1.id, streamedId: cap2Id, liveRows: snap.data.length });
          }
        }
      });
    });

    console.log(`[7/7] Neon Realtime: live snapshot verified (${liveVerified.initialId}) and new Postgres commit streamed live (${liveVerified.streamedId}, rows=${liveVerified.liveRows})`);

    // Report AI Gateway status clearly
    const aiInfo = neonStatus.services.ai_gateway;
    console.log(`[AI Gateway] status=${aiInfo.status}${aiInfo.detail ? ` ; detail=${aiInfo.detail}` : ""}`);
  } finally {
    // Cleanup ephemeral E2E user (erases Postgres rows + Neon Object Storage objects)
    const delRes = await fetch(`${BASE}/api/auth/account`, {
      method: "DELETE",
      headers: { Cookie: cookie, "X-CSRF-Token": csrf },
    });
    console.log(`[Cleanup] Ephemeral test account erased (HTTP ${delRes.status}).`);
  }
}

run().catch((err) => {
  console.error("E2E VERIFICATION FAILED:", err);
  process.exit(1);
});
