"""End-to-end verification tests for security, multi-tenancy, extraction, analytics, and speed."""

from __future__ import annotations

import sqlite3
import time
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from app import __version__
from app.main import create_app


def _register_user(client: TestClient, email: str, name: str, *, accept_terms: bool = True) -> dict:
    res = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "full_name": name,
            "password": "StrongPassword2027!",
            "timezone": "UTC",
            "business_role": "Founder",
            "terms_accepted": accept_terms,
            "terms_version": "2027.1" if accept_terms else None,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_end_to_end_journal_analytics_business_and_pii_security(isolated_env: Path) -> None:
    app = create_app()
    today = date.today().isoformat()

    with TestClient(app) as client:
        # 1. Health check and security headers
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["version"] == __version__
        assert health.headers["x-content-type-options"] == "nosniff"
        assert health.headers["x-frame-options"] == "DENY"

        # 2. Register user A and verify CSRF protection on unsafe mutations
        user_a = _register_user(client, "alice@example.com", "Alice Founder")
        csrf_a = user_a["csrf_token"]
        assert csrf_a

        no_csrf = client.post(
            "/api/journal/captures",
            json={"raw_text": "Missing CSRF header should fail.", "domain": "personal"},
        )
        assert no_csrf.status_code == 403

        headers_a = {"X-CSRF-Token": csrf_a}

        # 3. Save Daily Pulse swiftly and verify latency
        t0 = time.perf_counter()
        pulse = client.put(
            "/api/journal/chapter",
            headers=headers_a,
            json={
                "entry_date": today,
                "sleep_hours": 7.5,
                "energy_am": 5,
                "clarity_am": 4,
                "mood_pm": 5,
                "focus_pm": 5,
                "stress_pm": 2,
                "fulfillment_pm": 5,
                "deep_work_hours": 4.0,
                "headline": "High-clarity strategic momentum",
                "top_outcomes": [
                    {"id": "1", "title": "Close pricing tier strategy", "domain": "business", "done": True},
                    {"id": "2", "title": "Evening run", "domain": "personal", "done": True},
                ],
            },
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000
        assert pulse.status_code == 200
        assert elapsed_ms < 500

        # 4. Log personal and business captures with decision and entity extraction
        biz_note = (
            "Met with Maya about enterprise pricing and client onboarding. "
            "Great market validation; decided to launch a concierge tier next month. #pricing"
        )
        c1 = client.post(
            "/api/journal/captures",
            headers=headers_a,
            json={
                "entry_date": today,
                "raw_text": biz_note,
                "domain": "business",
                "visibility": "business_workspace",
            },
        )
        assert c1.status_code == 201
        cap_biz = c1.json()
        assert len(cap_biz["signals"]) >= 1

        private_secret = "Private reflection about personal family calm and gratitude."
        c2 = client.post(
            "/api/journal/captures",
            headers=headers_a,
            json={
                "entry_date": today,
                "raw_text": private_secret,
                "domain": "personal",
                "visibility": "private",
            },
        )
        assert c2.status_code == 201

        # 5. Verify raw SQLite database stores encrypted PII only (no plaintext email or journal text)
        conn = sqlite3.connect(str(isolated_env))
        raw_users = conn.execute("SELECT email_encrypted, full_name_encrypted FROM users").fetchall()
        raw_captures = conn.execute("SELECT raw_text_encrypted FROM captures").fetchall()
        conn.close()

        assert all("alice@example.com" not in row[0] for row in raw_users)
        assert all("Alice Founder" not in row[1] for row in raw_users)
        assert all("Maya" not in (row[0] or "") for row in raw_captures)
        assert all("family calm" not in (row[0] or "") for row in raw_captures)

        # 6. Verify Personal Analytics Hub and Business Cockpit isolation
        personal = client.get("/api/analytics/personal?days=30")
        assert personal.status_code == 200
        p_data = personal.json()
        assert p_data["kpis"]["days_logged"] == 1
        assert p_data["kpis"]["outcomes_completion_pct"] == 100
        assert any(e["name"] == "Maya" for e in p_data["entity_matrix"])

        business = client.get("/api/analytics/business?days=30")
        assert business.status_code == 200
        b_data = business.json()
        assert b_data["summary"]["total_business_signals"] >= 1
        assert b_data["summary"]["open_decisions"] >= 1
        assert "family calm" not in b_data["executive_digest"]
        assert b_data["momentum"]["score"] >= 10
        assert b_data["briefing"]["headline"]
        assert len(b_data["timeline"]) >= 1
        assert all("family calm" not in item["raw_text"] for item in b_data["timeline"])

        # Review extracted decision
        dec_id = b_data["decisions"][0]["id"]
        reviewed = client.patch(
            f"/api/journal/decisions/{dec_id}/review",
            headers=headers_a,
            json={"actual_outcome": "Signed two concierge clients.", "outcome_score": 5},
        )
        assert reviewed.status_code == 200
        assert reviewed.json()["status"] == "reviewed"

        # 7. Verify Ask My Year search
        search = client.get("/api/analytics/search?q=concierge")
        assert search.status_code == 200
        assert search.json()["count"] >= 1

        # 8. Verify Zero-Code Design Studio persistence
        studio_res = client.patch(
            "/api/studio/preferences",
            headers=headers_a,
            json={
                "studio_config": {
                    "theme_id": "coastal-horizon",
                    "pattern": "botanical-dots",
                    "journal_title": "Alice 2027 Studio",
                }
            },
        )
        assert studio_res.status_code == 200
        assert studio_res.json()["studio_config"]["journal_title"] == "Alice 2027 Studio"

        # 9. Verify GDPR Article 20 portable export
        exported = client.get("/api/auth/export")
        assert exported.status_code == 200
        ex_data = exported.json()
        assert ex_data["profile"]["email"] == "alice@example.com"
        assert len(ex_data["captures"]) == 2

    # 10. Verify strict Multi-Tenant Isolation with User B
    with TestClient(app) as client_b:
        user_b = _register_user(client_b, "bob@example.com", "Bob Operator")
        assert user_b["email"] == "bob@example.com"

        b_chapter = client_b.get(f"/api/journal/chapter/{today}")
        assert b_chapter.status_code == 200
        assert b_chapter.json()["captures"] == []

        b_search = client_b.get("/api/analytics/search?q=Maya")
        assert b_search.status_code == 200
        assert b_search.json()["matches"] == []

        # Verify GDPR Article 17 right to erasure
        erased = client_b.delete("/api/auth/account", headers={"X-CSRF-Token": user_b["csrf_token"]})
        assert erased.status_code == 200
        assert client_b.get("/api/auth/me").status_code == 401


def test_pwa_shell_artistic_assets_and_catalog(isolated_env: Path) -> None:
    app = create_app()
    with TestClient(app) as client:
        for route in [
            "/",
            "/manifest.webmanifest",
            "/sw.js",
            "/static/css/app.css",
            "/static/js/offline.js",
            "/static/js/app.js",
            "/static/assets/art/icon.svg",
            "/static/assets/art/origami_dawn.jpg",
            "/static/assets/art/kinetic_ink.jpg",
            "/static/assets/art/prism_horizon.jpg",
            "/static/assets/art/luminous_contour.jpg",
            "/static/assets/art/sunlit_botanical.jpg",
            "/static/assets/art/coastal_horizon.jpg",
            "/static/assets/art/golden_desert.jpg",
            "/static/assets/art/emerald_meadow.jpg",
            "/static/assets/art/midnight_nebula.jpg",
            "/static/assets/art/editorial_terrazzo.jpg",
            "/api/studio/catalog",
        ]:
            res = client.get(route)
            assert res.status_code == 200, f"Route failed: {route}"
        catalog = client.get("/api/studio/catalog").json()
        assert len(catalog["themes"]["themes"]) == 10
        assert len(catalog["themes"]["patterns"]) == 12
        assert len(catalog["themes"]["banners"]) == 12
        assert len(catalog["themes"]["fonts"]) == 5
        assert len(catalog["default_pillars"]) == 7


def test_demo_seed_idempotent_and_blocked_in_production(isolated_env: Path, monkeypatch) -> None:
    from app.config import get_settings
    from app.security import reset_vault_cache

    # Enable development mode for demo seeding test
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("ENABLE_DEMO_SEED", "true")
    get_settings.cache_clear()
    reset_vault_cache()

    app = create_app()
    with TestClient(app) as client:
        status_res = client.get("/api/auth/demo-status")
        assert status_res.status_code == 200
        demo_info = status_res.json()
        assert demo_info["enabled"] is True
        assert demo_info["email"] == "demo@lifepause.app"

        # Sign in using demo credentials
        login = client.post(
            "/api/auth/login",
            json={"email": demo_info["email"], "password": demo_info["password"]},
        )
        assert login.status_code == 200

        # Confirm 7 days of analytics and business signals are preloaded
        personal = client.get("/api/analytics/personal?days=30").json()
        assert personal["kpis"]["days_logged"] == 7
        assert personal["kpis"]["total_signals"] >= 7

        business = client.get("/api/analytics/business?days=30").json()
        assert business["summary"]["total_business_signals"] >= 4
        assert business["summary"]["calibration_pct"] == 100

    # Verify idempotency on second startup (still 7 days, no duplicates)
    with TestClient(create_app()) as client_again:
        login2 = client_again.post(
            "/api/auth/login",
            json={"email": "demo@lifepause.app", "password": "LifePause2027!"},
        )
        assert login2.status_code == 200
        assert client_again.get("/api/analytics/personal?days=30").json()["kpis"]["days_logged"] == 7

    # Verify demo status is strictly disabled in production
    monkeypatch.setenv("APP_ENV", "production")
    get_settings.cache_clear()
    reset_vault_cache()
    with TestClient(create_app()) as prod_client:
        assert prod_client.get("/api/auth/demo-status").json() == {"enabled": False}


def test_capture_editing_pillar_override_and_analytics_date_filters(isolated_env: Path, monkeypatch) -> None:
    from datetime import timedelta
    from app.config import get_settings
    from app.security import reset_vault_cache

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("ENABLE_DEMO_SEED", "true")
    get_settings.cache_clear()
    reset_vault_cache()

    today = date.today()
    app = create_app()
    with TestClient(app) as client:
        login = client.post(
            "/api/auth/login",
            json={"email": "demo@lifepause.app", "password": "LifePause2027!"},
        )
        assert login.status_code == 200
        csrf = login.json()["csrf_token"]
        headers = {"X-CSRF-Token": csrf}

        # 1. Create formatted capture with numbered list and edit its pillar and text
        created = client.post(
            "/api/journal/captures",
            headers=headers,
            json={
                "entry_date": today.isoformat(),
                "raw_text": "1. Draft memo\n2. Review numbers",
                "domain": "business",
                "pillar_hint": "work_business",
            },
        )
        assert created.status_code == 201
        cap_id = created.json()["id"]
        assert created.json()["signals"][0]["pillar"] == "work_business"

        updated = client.patch(
            f"/api/journal/captures/{cap_id}",
            headers=headers,
            json={
                "raw_text": "1. Morning stretch\n2. Evening walk",
                "domain": "personal",
                "visibility": "private",
                "pillar_hint": "body",
            },
        )
        assert updated.status_code == 200
        up_data = updated.json()
        assert "1. Morning stretch" in up_data["raw_text"]
        assert up_data["domain"] == "personal"
        assert up_data["signals"][0]["pillar"] == "body"

        # 2. Verify analytics date presets return distinct, strictly scoped windows
        one_day = client.get("/api/analytics/personal?days=1").json()
        three_days = client.get("/api/analytics/personal?days=3").json()
        seven_days = client.get("/api/analytics/personal?days=7").json()

        assert one_day["kpis"]["days_logged"] == 1
        assert three_days["kpis"]["days_logged"] == 3
        assert seven_days["kpis"]["days_logged"] == 7
        assert one_day["start_date"] == today.isoformat()
        assert one_day["end_date"] == today.isoformat()

        # 3. Verify custom start_date and end_date range filtering on personal and business endpoints
        s_date = (today - timedelta(days=4)).isoformat()
        e_date = (today - timedelta(days=2)).isoformat()
        custom_p = client.get(f"/api/analytics/personal?start_date={s_date}&end_date={e_date}").json()
        assert custom_p["start_date"] == s_date
        assert custom_p["end_date"] == e_date
        assert custom_p["kpis"]["days_logged"] == 3
        assert all(s_date <= row["date"] <= e_date for row in custom_p["trends"])

        custom_b = client.get(f"/api/analytics/business?start_date={s_date}&end_date={e_date}").json()
        assert custom_b["start_date"] == s_date
        assert custom_b["end_date"] == e_date
        assert custom_b["summary"]["total_business_signals"] >= 1

        # 4. Verify inverted custom date range returns 400
        bad = client.get(f"/api/analytics/personal?start_date={e_date}&end_date={s_date}")
        assert bad.status_code == 400


def test_custom_pillar_add_rename_remove_and_seven_limit(isolated_env: Path) -> None:
    app = create_app()
    with TestClient(app) as client:
        user = _register_user(client, "pillars@example.com", "Pillar Designer")
        headers = {"X-CSRF-Token": user["csrf_token"]}
        pillars = list(user["pillars_config"])
        assert len(pillars) == 7

        # Removing one pillar reduces count to 6
        trimmed = pillars[:6]
        res_trim = client.patch("/api/studio/preferences", headers=headers, json={"pillars_config": trimmed})
        assert res_trim.status_code == 200
        assert len(res_trim.json()["pillars_config"]) == 6

        # Adding a custom renamed pillar brings count back to 7 with generated slug id
        trimmed.append({"name": "Faith and Service", "color": "#8E44AD"})
        trimmed[0]["name"] = "Inner Clarity"
        res_add = client.patch("/api/studio/preferences", headers=headers, json={"pillars_config": trimmed})
        assert res_add.status_code == 200
        updated = res_add.json()["pillars_config"]
        assert len(updated) == 7
        assert updated[0]["name"] == "Inner Clarity"
        assert updated[6]["id"] == "faith_and_service"
        assert updated[6]["color"] == "#8E44AD"

        # Adding unlimited themes beyond 7 (e.g. 15 total) succeeds with no cap; sending 0 themes is rejected
        unlimited = updated + [{"name": f"Custom Theme {i}", "color": "#118AB2"} for i in range(1, 9)]
        res_open = client.patch("/api/studio/preferences", headers=headers, json={"pillars_config": unlimited})
        assert res_open.status_code == 200
        assert len(res_open.json()["pillars_config"]) == 15
        assert client.patch("/api/studio/preferences", headers=headers, json={"pillars_config": []}).status_code == 400


def test_draft_suggestions_and_journal_stream_reference(isolated_env: Path, monkeypatch) -> None:
    from app.config import get_settings
    from app.security import reset_vault_cache

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("ENABLE_DEMO_SEED", "true")
    get_settings.cache_clear()
    reset_vault_cache()

    app = create_app()
    with TestClient(app) as client:
        login = client.post(
            "/api/auth/login",
            json={"email": "demo@lifepause.app", "password": "LifePause2027!"},
        )
        assert login.status_code == 200
        headers = {"X-CSRF-Token": login.json()["csrf_token"]}

        # 1. Verify draft suggestions recommend #tags, @mentions, and Life Theme
        sug = client.post(
            "/api/journal/suggest",
            headers=headers,
            json={
                "raw_text": "Spoke with Maya about enterprise pricing and client onboarding strategy.",
                "domain": "business",
            },
        )
        assert sug.status_code == 200
        s_data = sug.json()
        assert "pricing" in s_data["tags"]
        assert "onboarding" in s_data["tags"]
        assert "Maya" in s_data["mentions"]
        assert s_data["suggested_pillar"] == "work_business"

        # Already-included #pricing and @Maya are not duplicated
        sug2 = client.post(
            "/api/journal/suggest",
            headers=headers,
            json={
                "raw_text": "Spoke with @Maya about #pricing and onboarding.",
                "domain": "business",
            },
        )
        assert sug2.status_code == 200
        assert "pricing" not in sug2.json()["tags"]
        assert "Maya" not in sug2.json()["mentions"]

        # 2. Verify full Journal Stream returns all dates, theme_counts, and filters cleanly
        stream_all = client.get("/api/journal/stream")
        assert stream_all.status_code == 200
        st_data = stream_all.json()
        assert st_data["all_count"] >= 7
        assert st_data["total"] == st_data["all_count"]
        assert "work_business" in st_data["theme_counts"]

        stream_biz = client.get("/api/journal/stream?pillar=work_business&q=onboarding")
        assert stream_biz.status_code == 200
        assert stream_biz.json()["total"] >= 1
        assert all(
            "onboarding" in (c["raw_text"] or "").lower()
            for c in stream_biz.json()["captures"]
        )

        # 3. Verify Bookshelf summary, pinning, pinned_only filter, and cursor pagination
        summary = client.get("/api/journal/stream/summary")
        assert summary.status_code == 200
        sum_data = summary.json()
        assert sum_data["all_count"] >= 7
        assert len(sum_data["books"]) >= 7

        target_id = st_data["captures"][-1]["id"]
        pinned = client.patch(f"/api/journal/captures/{target_id}/pin", headers=headers)
        assert pinned.status_code == 200
        assert pinned.json()["is_pinned"] is True

        pinned_stream = client.get("/api/journal/stream?pinned_only=true")
        assert pinned_stream.status_code == 200
        assert pinned_stream.json()["total"] == 1
        assert pinned_stream.json()["captures"][0]["id"] == target_id

        summary_after = client.get("/api/journal/stream/summary").json()
        assert summary_after["pinned_count"] == 1
        assert summary_after["pinned_preview"][0]["id"] == target_id

        page1 = client.get("/api/journal/stream?limit=2&offset=0").json()
        assert len(page1["captures"]) == 2
        assert page1["has_more"] is True
        assert page1["captures"][0]["id"] == target_id
        page2 = client.get(f"/api/journal/stream?limit=2&offset={page1['next_offset']}").json()
        assert len(page2["captures"]) == 2
        assert page2["captures"][0]["id"] != page1["captures"][0]["id"]


def test_gemini_interactions_high_thinking_extraction_and_smart_suggestions(isolated_env: Path, monkeypatch) -> None:
    import json
    from types import SimpleNamespace

    import google.genai as genai

    from app.config import get_settings
    from app.security import reset_vault_cache

    monkeypatch.setenv("AI_PROVIDER", "auto")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key-for-interactions-verification")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-4-carbon")
    monkeypatch.setenv("GEMINI_THINKING_LEVEL", "high")
    monkeypatch.setenv("GEMINI_SUGGEST_THINKING_LEVEL", "low")
    get_settings.cache_clear()
    reset_vault_cache()

    recorded_calls: list[dict] = []

    class _FakeInteractions:
        def create(self, **kwargs):
            recorded_calls.append(kwargs)
            schema_props = kwargs.get("response_format", {}).get("schema", {}).get("properties", {})
            if "suggested_pillar" in schema_props:
                return SimpleNamespace(
                    output_text=json.dumps(
                        {
                            "suggested_pillar": "leadership",
                            "pillar_reason": "Focuses on coaching the engineering leads and setting Q3 direction.",
                            "tags": ["coaching", "q3-roadmap", "already-used", "executive-alignment"],
                            "mentions": ["Elena", "@Marcus"],
                        }
                    )
                )
            return SimpleNamespace(
                output_text=json.dumps(
                    {
                        "overall_sentiment": 0.72,
                        "dominant_pillar": "leadership",
                        "signals": [
                            {
                                "pillar": "leadership",
                                "domain": "business",
                                "signal_type": "win",
                                "title": "Aligned engineering leads on Q3 platform roadmap",
                                "detail": "Coaching session with Elena unlocked clear ownership across two squads.",
                                "sentiment": 0.8,
                                "energy_impact": 2,
                                "business_value_score": 5,
                                "tags": ["coaching", "roadmap", "leadership"],
                            },
                            {
                                "pillar": "leadership",
                                "domain": "business",
                                "signal_type": "win",
                                "title": "Aligned engineering leads on Q3 platform roadmap",
                                "detail": "Duplicate signal that should be tightened away.",
                                "sentiment": 0.8,
                                "energy_impact": 2,
                                "business_value_score": 5,
                                "tags": ["duplicate"],
                            },
                        ],
                        "decisions": [
                            {
                                "domain": "business",
                                "title": "Delegate weekly architecture reviews to Elena",
                                "rationale": "Frees 4 hours per week for customer strategy.",
                                "expected_outcome": "Faster review cycles and higher team autonomy.",
                                "confidence_score": 8,
                                "review_days": 30,
                            }
                        ],
                        "entities": [
                            {
                                "entity_type": "person",
                                "name": "Elena",
                                "domain": "business",
                                "sentiment": 0.8,
                                "energy_impact": 2,
                            }
                        ],
                    }
                )
            )

    class _FakeClient:
        def __init__(self, api_key: str):
            self.api_key = api_key
            self.interactions = _FakeInteractions()

    monkeypatch.setattr(genai, "Client", _FakeClient)

    app = create_app()
    with TestClient(app) as client:
        user = _register_user(client, "ai@example.com", "AI Executive")
        headers = {"X-CSRF-Token": user["csrf_token"]}

        # 1. Confirm AI engine status detects Gemini SDK, key, gemini-4-carbon, and high thinking
        ai_stat = client.get("/api/journal/ai-status")
        assert ai_stat.status_code == 200
        stat_data = ai_stat.json()
        assert stat_data["active_provider"] == "gemini"
        assert stat_data["gemini_sdk_installed"] is True
        assert stat_data["gemini_key_configured"] is True
        assert stat_data["gemini_model"] == "gemini-4-carbon"
        assert stat_data["gemini_thinking_level"] == "high"

        # 2. Add a custom Life Theme ("Leadership") so AI must align with user's custom themes
        pillars = list(user["pillars_config"]) + [{"name": "Leadership", "color": "#2A9D8F"}]
        pref = client.patch("/api/studio/preferences", headers=headers, json={"pillars_config": pillars})
        assert pref.status_code == 200

        # 3. Verify AI-powered smart suggestions leverage gemini-4-carbon and user custom themes
        sug_res = client.post(
            "/api/journal/suggest",
            headers=headers,
            json={
                "raw_text": "Coached @Elena on Q3 roadmap ownership and #already-used priorities with Marcus.",
                "domain": "business",
            },
        )
        assert sug_res.status_code == 200
        sug_data = sug_res.json()
        assert sug_data["source"] == "gemini"
        assert sug_data["model"] == "gemini-4-carbon"
        assert sug_data["suggested_pillar"] == "leadership"
        assert "coaching" in sug_data["tags"]
        assert "already-used" not in sug_data["tags"]
        assert "Elena" not in sug_data["mentions"]
        assert "Marcus" in sug_data["mentions"]
        assert sug_data["pillar_reason"]

        # 4. Verify tightened signal extraction invokes gemini-4-carbon with thinking_level="high" and store=False
        cap_res = client.post(
            "/api/journal/captures",
            headers=headers,
            json={
                "modality": "text",
                "raw_text": "Coached Elena on Q3 platform roadmap ownership. Decided to delegate weekly architecture reviews to Elena.",
                "domain": "business",
                "visibility": "business_workspace",
            },
        )
        assert cap_res.status_code == 201
        cap_data = cap_res.json()
        assert len(cap_data["signals"]) == 1  # duplicate signal tightened away
        assert cap_data["signals"][0]["pillar"] == "leadership"
        assert cap_data["signals"][0]["title"] == "Aligned engineering leads on Q3 platform roadmap"
        assert cap_data["signals"][0]["business_value_score"] == 5

        assert len(recorded_calls) == 2
        suggest_call, extract_call = recorded_calls[0], recorded_calls[1]
        assert suggest_call["model"] == "gemini-4-carbon"
        assert suggest_call["store"] is False
        assert suggest_call["generation_config"]["thinking_level"] == "low"
        assert "leadership: Leadership" in suggest_call["input"]

        assert extract_call["model"] == "gemini-4-carbon"
        assert extract_call["store"] is False
        assert extract_call["generation_config"]["thinking_level"] == "high"
        assert "leadership: Leadership" in extract_call["input"]
        assert extract_call["response_format"]["mime_type"] == "application/json"


def test_production_login_hardening_missing_secrets_neon_outage_and_key_reconcile(isolated_env: Path, monkeypatch) -> None:
    from cryptography.fernet import Fernet

    from app.config import get_settings
    from app.security import reset_vault_cache
    import app.services.neon_auth as neon_auth_mod

    # 1. Missing production secrets surface clear JSON 503 and /api/health diagnostics (not raw 500)
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("ENCRYPTION_KEYS", "")
    monkeypatch.setenv("SESSION_SECRET", "")
    monkeypatch.setenv("BLIND_INDEX_SECRET", "")
    get_settings.cache_clear()
    reset_vault_cache()

    app = create_app()
    with TestClient(app, raise_server_exceptions=False) as client:
        h = client.get("/api/health").json()
        assert h["config_ok"] is False
        assert set(h["missing_secrets"]) == {"ENCRYPTION_KEYS", "SESSION_SECRET", "BLIND_INDEX_SECRET"}

        res = client.post("/api/auth/login", json={"email": "prod@example.com", "password": "StrongPassword2027!"})
        assert res.status_code == 503
        assert "Production mode requires" in res.json()["detail"]

    # 2. Quoted secrets work, Neon Auth network outage falls back cleanly, and Neon Auth ID collision reconciles
    prod_key = Fernet.generate_key().decode("utf-8")
    monkeypatch.setenv("ENCRYPTION_KEYS", f'"{prod_key}"')
    monkeypatch.setenv("SESSION_SECRET", '"prod-session-secret-2027"')
    monkeypatch.setenv("BLIND_INDEX_SECRET", '"prod-blind-secret-v1"')
    monkeypatch.setenv("NEON_AUTH_BASE_URL", "https://auth.invalid.local/neondb/auth")
    monkeypatch.setenv("NEON_AUTH_JWKS_URL", "https://auth.invalid.local/neondb/auth/.well-known/jwks.json")
    get_settings.cache_clear()
    reset_vault_cache()

    async def _raise_network_error(*_args, **_kwargs):
        raise RuntimeError("Simulated Neon Auth timeout")

    monkeypatch.setattr(neon_auth_mod.httpx.AsyncClient, "post", _raise_network_error)

    app2 = create_app()
    with TestClient(app2) as client:
        h2 = client.get("/api/health").json()
        assert h2["config_ok"] is True
        assert h2["missing_secrets"] == []

        reg = client.post(
            "/api/auth/register",
            json={
                "email": "founder@example.com",
                "full_name": "Prod Founder",
                "password": "StrongPassword2027!",
            },
        )
        assert reg.status_code == 201
        created_id = reg.json()["id"]

        # Login succeeds even while Neon Auth endpoint throws network errors
        login_ok = client.post(
            "/api/auth/login",
            json={"email": "founder@example.com", "password": "StrongPassword2027!"},
        )
        assert login_ok.status_code == 200
        assert login_ok.json()["id"] == created_id

    # 3. Changing BLIND_INDEX_SECRET + ENCRYPTION_KEYS while Neon Auth returns the same user ID reconciles cleanly
    new_key = Fernet.generate_key().decode("utf-8")
    monkeypatch.setenv("ENCRYPTION_KEYS", new_key)
    monkeypatch.setenv("BLIND_INDEX_SECRET", "prod-blind-secret-v2")
    get_settings.cache_clear()
    reset_vault_cache()

    async def _fake_neon_sign_in(*, email: str, password: str, origin=None):
        return {
            "enabled": True,
            "ok": True,
            "user": {"id": created_id, "email": email, "name": "Prod Founder"},
            "token": "fake.neon.jwt",
        }

    import app.routers.auth as auth_router_mod

    monkeypatch.setattr(auth_router_mod, "neon_auth_sign_in", _fake_neon_sign_in)

    app3 = create_app()
    with TestClient(app3) as client:
        reconciled = client.post(
            "/api/auth/login",
            json={"email": "founder@example.com", "password": "StrongPassword2027!"},
        )
        assert reconciled.status_code == 200
        assert reconciled.json()["id"] == created_id
        assert reconciled.json()["email"] == "founder@example.com"


def test_gemini_empty_card_descriptions_for_journal_analytics_and_business(isolated_env: Path, monkeypatch) -> None:
    import json
    from types import SimpleNamespace

    import google.genai as genai

    from app.config import get_settings
    from app.security import reset_vault_cache
    import app.services.extractor as extractor_mod

    extractor_mod._CARD_DESC_CACHE.clear()
    monkeypatch.setenv("AI_PROVIDER", "auto")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key-for-card-descriptions")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-4-carbon")
    get_settings.cache_clear()
    reset_vault_cache()

    calls: list[dict] = []

    class _FakeInteractions:
        def create(self, **kwargs):
            calls.append(kwargs)
            return SimpleNamespace(
                output_text=json.dumps(
                    {
                        "descriptions": [
                            {
                                "id": "faith_and_purpose",
                                "description": "Reflect on spiritual clarity & personal calling — capture quiet moments that ground your direction.",
                            },
                            {
                                "id": "opportunities",
                                "description": "Surface high-value client demand and product ideas as business entries arrive.",
                            },
                        ]
                    }
                )
            )

    class _FakeClient:
        def __init__(self, api_key: str):
            self.interactions = _FakeInteractions()

    monkeypatch.setattr(genai, "Client", _FakeClient)

    app = create_app()
    with TestClient(app) as client:
        user = _register_user(client, "cards@example.com", "Card Designer")
        headers = {"X-CSRF-Token": user["csrf_token"]}

        res1 = client.post(
            "/api/journal/card-descriptions",
            headers=headers,
            json={
                "section": "journal",
                "cards": [{"id": "faith_and_purpose", "title": "Faith and Purpose", "context": ""}],
            },
        )
        assert res1.status_code == 200
        body1 = res1.json()
        assert body1["source"] == "gemini"
        assert body1["model"] == "gemini-4-carbon"
        desc = body1["descriptions"]["faith_and_purpose"]
        assert "&" not in desc and "—" not in desc
        assert "spiritual clarity and personal calling" in desc

        # Second identical request hits cache without a second Gemini call
        res1_cached = client.post(
            "/api/journal/card-descriptions",
            headers=headers,
            json={
                "section": "journal",
                "cards": [{"id": "faith_and_purpose", "title": "Faith and Purpose", "context": ""}],
            },
        )
        assert res1_cached.status_code == 200
        assert len(calls) == 1

        # Business empty card uses Gemini with business section context
        res_biz = client.post(
            "/api/journal/card-descriptions",
            headers=headers,
            json={
                "section": "business",
                "cards": [{"id": "opportunities", "title": "Opportunity Radar", "context": "Value Pipeline"}],
            },
        )
        assert res_biz.status_code == 200
        assert "client demand" in res_biz.json()["descriptions"]["opportunities"]
        assert len(calls) == 2

        # Analytics local fallback works cleanly when AI_PROVIDER=local
        monkeypatch.setenv("AI_PROVIDER", "local")
        get_settings.cache_clear()
        res_local = client.post(
            "/api/journal/card-descriptions",
            headers=headers,
            json={
                "section": "analytics",
                "cards": [{"id": "rhythm", "title": "Rhythm and Drivers", "context": "Charts and Lift"}],
            },
        )
        assert res_local.status_code == 200
        assert res_local.json()["source"] == "local"
        assert "Rhythm and Drivers" in res_local.json()["descriptions"]["rhythm"]


def test_phase1_pii_proxy_voice_transcribe_and_evening_closeout(isolated_env: Path, monkeypatch) -> None:
    import json
    from datetime import date, timedelta
    from types import SimpleNamespace

    import google.genai as genai

    from app.config import get_settings
    from app.security import reset_vault_cache
    from app.services.pii_proxy import PIIRedactionSession

    # 1. Direct unit check of reversible PII Redaction Proxy
    pii = PIIRedactionSession(extra_confidential_terms=["Project Helios"])
    raw_secret_note = (
        "Emailed ceo@acme.com and called 415-555-0199 regarding Project Helios with token=supersecret12345."
    )
    masked = pii.mask(raw_secret_note)
    assert "ceo@acme.com" not in masked
    assert "415-555-0199" not in masked
    assert "Project Helios" not in masked
    assert "supersecret12345" not in masked
    assert pii.redacted_count == 4
    assert pii.restore_text(masked) == raw_secret_note

    # 2. End-to-end mocked Gemini v1beta transcription + PII-masked closeout draft
    monkeypatch.setenv("AI_PROVIDER", "auto")
    monkeypatch.setenv("GEMINI_API_KEY", "test-phase1-gemini-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-4-carbon")
    monkeypatch.setenv("GEMINI_TRANSCRIBE_MODEL", "gemini-transcribe-1")
    get_settings.cache_clear()
    reset_vault_cache()

    client_inits: list[dict] = []
    interaction_calls: list[dict] = []

    class _FakeInteractions:
        def create(self, **kwargs):
            interaction_calls.append(kwargs)
            model = kwargs.get("model", "")
            if model == "gemini-transcribe-1":
                return SimpleNamespace(
                    output_text="Finished client pricing deck with Maya and shipped onboarding checklist."
                )
            schema_props = kwargs.get("response_format", {}).get("schema", {}).get("properties", {})
            if "suggested_pillar" in schema_props:
                return SimpleNamespace(
                    output_text=json.dumps(
                        {
                            "suggested_pillar": "work_business",
                            "pillar_reason": "Client pricing and onboarding progress.",
                            "tags": ["pricing", "onboarding"],
                            "mentions": ["Maya"],
                        }
                    )
                )
            if "completed_outcome_ids" in schema_props:
                # Confirm outbound prompt masked raw email and phone before reaching Gemini
                assert "client@secretcorp.com" not in kwargs["input"]
                assert "212-555-0188" not in kwargs["input"]
                assert "[EMAIL_1]" in kwargs["input"]
                assert "[PHONE_1]" in kwargs["input"]
                return SimpleNamespace(
                    output_text=json.dumps(
                        {
                            "headline": "Shipped pricing proposal and aligned [EMAIL_1]",
                            "summary": "Completed the key onboarding milestone and followed up at [PHONE_1].",
                            "completed_outcome_ids": ["o1"],
                            "suggested_pulse": {
                                "mood_pm": 5,
                                "focus_pm": 4,
                                "stress_pm": 2,
                                "fulfillment_pm": 5,
                            },
                            "key_lesson": "Clear morning focus blocks made closing client deliverables effortless.",
                            "tomorrow_prompt": "What single pricing test will you run first tomorrow morning?",
                        }
                    )
                )
            return SimpleNamespace(
                output_text=json.dumps(
                    {
                        "overall_sentiment": 0.65,
                        "dominant_pillar": "work_business",
                        "signals": [
                            {
                                "pillar": "work_business",
                                "domain": "business",
                                "signal_type": "win",
                                "title": "Sent pricing deck to [EMAIL_1]",
                                "detail": "Followed up via [PHONE_1] and finalized onboarding milestones.",
                                "sentiment": 0.7,
                                "energy_impact": 2,
                                "business_value_score": 4,
                                "tags": ["pricing", "onboarding"],
                            }
                        ],
                        "decisions": [],
                        "entities": [],
                    }
                )
            )

    class _FakeClient:
        def __init__(self, api_key: str, http_options=None):
            client_inits.append({"api_key": api_key, "http_options": http_options})
            self.interactions = _FakeInteractions()

    monkeypatch.setattr(genai, "Client", _FakeClient)

    app = create_app()
    with TestClient(app) as client:
        user = _register_user(client, "phase1@example.com", "Phase One Founder")
        headers = {"X-CSRF-Token": user["csrf_token"]}
        today_str = date.today().isoformat()

        # Verify AI status reports transcribe model and PII proxy enabled
        ai_stat = client.get("/api/journal/ai-status").json()
        assert ai_stat["pii_redaction_proxy"] is True
        assert ai_stat["gemini_transcribe_model"] == "gemini-transcribe-1"

        # Test Voice-to-Insight upload + v1beta gemini-transcribe-1 + AI suggestions
        voice_res = client.post(
            "/api/journal/voice-transcribe",
            headers=headers,
            files={"file": ("walk_note.webm", b"OggS-fake-webm-audio-bytes", "audio/webm")},
            data={"domain": "business"},
        )
        assert voice_res.status_code == 200
        v_data = voice_res.json()
        assert v_data["media_url"].startswith("/api/media/voice_")
        assert v_data["transcription_source"] == "gemini-transcribe-1"
        assert "pricing deck" in v_data["transcript"]
        assert v_data["suggestions"]["suggested_pillar"] == "work_business"
        assert "pricing" in v_data["suggestions"]["tags"]
        assert any((init.get("http_options") or {}).get("api_version") == "v1beta" for init in client_inits)

        # Save outcomes and a PII-containing capture, then verify PII was masked outbound and restored locally
        chap_put = client.put(
            "/api/journal/chapter",
            headers=headers,
            json={
                "entry_date": today_str,
                "top_outcomes": [
                    {"id": "o1", "title": "Ship onboarding checklist", "domain": "business", "done": False},
                    {"id": "o2", "title": "Evening walk", "domain": "personal", "done": False},
                ],
            },
        )
        assert chap_put.status_code == 200

        cap_res = client.post(
            "/api/journal/captures",
            headers=headers,
            json={
                "entry_date": today_str,
                "modality": "text",
                "raw_text": "Shipped onboarding checklist and emailed client@secretcorp.com or 212-555-0188.",
                "domain": "business",
                "visibility": "business_workspace",
            },
        )
        assert cap_res.status_code == 201
        assert "client@secretcorp.com" in cap_res.json()["signals"][0]["title"]

        # Test 30-Second Guided AI Evening Closeout draft
        closeout_res = client.post(f"/api/journal/chapter/{today_str}/closeout-draft", headers=headers)
        assert closeout_res.status_code == 200
        c_data = closeout_res.json()
        assert c_data["source"] == "gemini"
        assert c_data["pii_redacted_count"] == 2
        assert "client@secretcorp.com" in c_data["headline"]
        assert "212-555-0188" in c_data["summary"]
        assert "o1" in c_data["completed_outcome_ids"]
        assert c_data["suggested_pulse"]["mood_pm"] == 5
        assert c_data["tomorrow_prompt"]


def test_phase2_semantic_ask_my_year_living_theme_brief_and_typography_stacks(isolated_env: Path, monkeypatch) -> None:
    import json
    from datetime import date, timedelta
    from types import SimpleNamespace

    import google.genai as genai

    from app.config import get_settings
    from app.security import reset_vault_cache
    import app.services.memory as memory_mod

    memory_mod._THEME_BRIEF_CACHE.clear()
    monkeypatch.setenv("AI_PROVIDER", "auto")
    monkeypatch.setenv("GEMINI_API_KEY", "test-phase2-gemini-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-4-carbon")
    monkeypatch.setenv("GEMINI_EMBEDDING_MODEL", "gemini-embedding-2")
    get_settings.cache_clear()
    reset_vault_cache()

    embed_calls: list[dict] = []
    interaction_calls: list[dict] = []

    class _FakeModels:
        def embed_content(self, **kwargs):
            embed_calls.append(kwargs)
            content = str(kwargs.get("contents", "")).lower()
            # Deterministic 768-dim orthogonal-ish test vectors separating energy/sleep vs pricing/sales
            vec = [0.01] * 768
            if "sleep" in content or "energy" in content or "walk" in content:
                vec[0] = 1.0
                vec[1] = 0.8
            elif "pricing" in content or "client" in content or "revenue" in content:
                vec[2] = 1.0
                vec[3] = 0.8
            else:
                vec[4] = 1.0
            return SimpleNamespace(embeddings=[SimpleNamespace(values=vec)])

    class _FakeInteractions:
        def create(self, **kwargs):
            interaction_calls.append(kwargs)
            schema_props = kwargs.get("response_format", {}).get("schema", {}).get("properties", {})
            if "chapter_so_far" in schema_props:
                return SimpleNamespace(
                    output_text=json.dumps(
                        {
                            "momentum_tone": "Rising",
                            "chapter_so_far": "Consistent morning walks and 8-hour sleep lifted focus and energy across recent days.",
                            "recurring_patterns": [
                                "Protecting sleep drives peak morning clarity.",
                                "Short outdoor walks reset afternoon energy.",
                            ],
                            "open_thread": "Keep defending your sleep boundary on busy client days.",
                        }
                    )
                )
            if "takeaways" in schema_props:
                # Confirm PII was masked outbound before reaching Gemini
                assert "coach@wellness.io" not in kwargs["input"]
                assert "[EMAIL_1]" in kwargs["input"]
                return SimpleNamespace(
                    output_text=json.dumps(
                        {
                            "answer": "Your highest energy followed 8 hours of sleep, morning walks, and check-ins with [EMAIL_1].",
                            "takeaways": ["Prioritize 8 hours of sleep before heavy strategy days."],
                        }
                    )
                )
            return SimpleNamespace(
                output_text=json.dumps(
                    {
                        "overall_sentiment": 0.7,
                        "dominant_pillar": "body",
                        "signals": [
                            {
                                "pillar": "body",
                                "domain": "personal",
                                "signal_type": "habit",
                                "title": "Protected sleep and morning walk boosted energy",
                                "detail": "High clarity after eight hours of sleep.",
                                "sentiment": 0.8,
                                "energy_impact": 2,
                                "business_value_score": 1,
                                "tags": ["sleep", "energy"],
                            }
                        ],
                        "decisions": [],
                        "entities": [],
                    }
                )
            )

    class _FakeClient:
        def __init__(self, api_key: str, http_options=None):
            self.models = _FakeModels()
            self.interactions = _FakeInteractions()

    monkeypatch.setattr(genai, "Client", _FakeClient)

    app = create_app()
    with TestClient(app) as client:
        # 1. Verify Typography pairings expose real stack labels and font families
        cat = client.get("/api/studio/catalog").json()
        fonts = cat["themes"]["fonts"]
        assert len(fonts) == 5
        assert all(f.get("stack_label") and f.get("font_display") and f.get("font_body") for f in fonts)
        assert any("Bricolage Grotesque" in f["stack_label"] for f in fonts)
        assert any("Instrument Serif" in f["stack_label"] for f in fonts)

        user = _register_user(client, "phase2@example.com", "Phase Two Builder")
        headers = {"X-CSRF-Token": user["csrf_token"]}
        today_str = date.today().isoformat()

        # 2. Save two distinct captures (auto-creates gemini-embedding-2 vectors)
        c1 = client.post(
            "/api/journal/captures",
            headers=headers,
            json={
                "entry_date": today_str,
                "modality": "text",
                "raw_text": "Slept 8 hours and took a crisp morning walk; energy peaked after emailing coach@wellness.io.",
                "domain": "personal",
                "visibility": "private",
                "pillar_hint": "body",
            },
        )
        assert c1.status_code == 201
        cap_id = c1.json()["id"]
        assert client.patch(f"/api/journal/captures/{cap_id}/pin", headers=headers).status_code == 200

        c2 = client.post(
            "/api/journal/captures",
            headers=headers,
            json={
                "entry_date": today_str,
                "modality": "text",
                "raw_text": "Closed enterprise client pricing pilot and increased quarterly revenue forecast.",
                "domain": "business",
                "visibility": "business_workspace",
                "pillar_hint": "work_business",
            },
        )
        assert c2.status_code == 201

        # 3. Verify Semantic Ask My Year retrieves sleep/energy entry #1, masks PII outbound, and restores locally
        ask_res = client.post(
            "/api/analytics/ask",
            headers=headers,
            json={"query": "What lifted my energy and sleep recovery?", "limit": 5},
        )
        assert ask_res.status_code == 200
        ask_data = ask_res.json()
        assert ask_data["answer_source"] == "gemini"
        assert ask_data["embedding_source"] == "gemini-embedding-2"
        assert ask_data["pii_redacted_count"] == 1
        assert "coach@wellness.io" in ask_data["answer"]
        assert ask_data["matches"][0]["id"] == cap_id
        assert len(embed_calls) >= 3

        # 4. Verify Living Theme Brief for 'body' synthesizes trajectory and caches cleanly
        brief_res = client.post(
            "/api/journal/stream/theme-brief",
            headers=headers,
            json={"pillar": "body"},
        )
        assert brief_res.status_code == 200
        brief_data = brief_res.json()
        assert brief_data["source"] == "gemini"
        assert brief_data["momentum_tone"] == "Rising"
        assert brief_data["pinned_count"] == 1
        assert len(brief_data["recurring_patterns"]) == 2
        assert brief_data["open_thread"]


def test_phase3_executive_automation_burnout_reminders_weekly_review_and_neon_cron(
    isolated_env: Path,
    monkeypatch,
) -> None:
    import hashlib
    import hmac
    import time as time_mod
    from datetime import timedelta

    from app.config import get_settings
    from app.security import reset_vault_cache

    monkeypatch.setenv("NEON_REALTIME_SECRET", "test-cron-hmac-secret-2027")
    get_settings.cache_clear()
    reset_vault_cache()

    app = create_app()
    today = date.today()

    with TestClient(app) as client:
        user = _register_user(client, "phase3@example.com", "Phase Three Exec")
        headers = {"X-CSRF-Token": user["csrf_token"]}

        # 1. Log 4 consecutive high-stress, low-sleep, heavy deep-work days to trigger Burnout Early Warning
        for offset in range(3, -1, -1):
            d_str = (today - timedelta(days=offset)).isoformat()
            res = client.put(
                "/api/journal/chapter",
                headers=headers,
                json={
                    "entry_date": d_str,
                    "sleep_hours": 5.2,
                    "energy_am": 2,
                    "clarity_am": 3,
                    "mood_pm": 2,
                    "focus_pm": 3,
                    "stress_pm": 5,
                    "fulfillment_pm": 3,
                    "deep_work_hours": 5.5,
                    "top_outcomes": [
                        {"id": f"o-{offset}", "title": "Close Q2 pricing milestone", "domain": "business", "done": offset == 0}
                    ],
                },
            )
            assert res.status_code == 200

        # Log one business win and one private note (private note must never leak into weekly review)
        assert (
            client.post(
                "/api/journal/captures",
                headers=headers,
                json={
                    "entry_date": today.isoformat(),
                    "modality": "text",
                    "raw_text": "Closed enterprise pilot expansion win with Acme team #revenue #pricing",
                    "domain": "business",
                    "visibility": "business_workspace",
                },
            ).status_code
            == 201
        )
        assert (
            client.post(
                "/api/journal/captures",
                headers=headers,
                json={
                    "entry_date": today.isoformat(),
                    "modality": "text",
                    "raw_text": "Private reflection: feeling tired from late nights at home.",
                    "domain": "personal",
                    "visibility": "private",
                },
            ).status_code
            == 201
        )

        # 2. Log one overdue decision and one upcoming decision due in 3 days
        overdue_res = client.post(
            "/api/journal/decisions",
            headers=headers,
            json={
                "entry_date": (today - timedelta(days=10)).isoformat(),
                "domain": "business",
                "title": "Launch enterprise annual plan",
                "expected_outcome": "Improve cash flow predictability.",
                "confidence_score": 8,
                "review_days": 5,
            },
        )
        assert overdue_res.status_code == 201

        upcoming_res = client.post(
            "/api/journal/decisions",
            headers=headers,
            json={
                "entry_date": today.isoformat(),
                "domain": "business",
                "title": "Hire fractional RevOps lead",
                "expected_outcome": "Shorten onboarding cycle.",
                "confidence_score": 7,
                "review_days": 3,
            },
        )
        assert upcoming_res.status_code == 201

        # 3. Verify Burnout Early Warning in Personal Analytics and Business Cockpit
        personal = client.get("/api/analytics/personal?days=14").json()
        assert personal["burnout_warning"]["level"] == "high"
        assert personal["burnout_warning"]["risk_score"] >= 60
        assert len(personal["burnout_warning"]["signals"]) >= 2

        biz = client.get("/api/analytics/business?days=30").json()
        assert biz["burnout_warning"]["level"] == "high"
        assert biz["decision_reminders"]["overdue_count"] == 1
        assert biz["decision_reminders"]["upcoming_7d_count"] == 1
        assert biz["decision_reminders"]["action_needed_count"] == 1
        assert biz["decision_reminders"]["overdue"][0]["title"] == "Launch enterprise annual plan"

        # 4. Generate Weekly Executive Review manually and verify encryption at rest (zero plaintext in SQLite)
        gen = client.post("/api/analytics/weekly-reviews/generate", headers=headers)
        assert gen.status_code == 200
        review = gen.json()["latest"]
        assert review["trigger_source"] == "manual"
        assert review["burnout_level"] == "high"
        assert review["due_decisions_count"] == 1
        assert "Private reflection" not in review["week_in_review"]

        conn = sqlite3.connect(isolated_env)
        raw_blob = conn.execute("SELECT review_json_encrypted FROM weekly_reviews").fetchone()[0]
        conn.close()
        assert "Acme" not in raw_blob
        assert "Weekly Executive Review" not in raw_blob

        # 5. Verify Neon Function cron webhook rejects unsigned calls and accepts HMAC-signed cron calls
        bad_cron = client.post("/api/neon/cron/weekly-review")
        assert bad_cron.status_code == 401

        ts = str(int(time_mod.time()))
        sig = hmac.new(b"test-cron-hmac-secret-2027", f"{ts}.cron".encode("utf-8"), hashlib.sha256).hexdigest()
        ok_cron = client.post(
            "/api/neon/cron/weekly-review",
            headers={
                "X-Pulse-Timestamp": ts,
                "X-Pulse-User-Id": "cron",
                "X-Pulse-Signature": sig,
            },
        )
        assert ok_cron.status_code == 200
        cron_data = ok_cron.json()
        assert cron_data["status"] == "completed"
        assert cron_data["trigger"] == "neon_cron"
        assert cron_data["users_processed"] == 1

        history_res = client.get("/api/analytics/weekly-reviews")
        assert history_res.status_code == 200
        assert history_res.json()["latest"]["trigger_source"] == "neon_cron"


def test_phase4_enterprise_trust_ai_consent_rate_limit_session_revocation_and_envelope_dek(
    isolated_env: Path,
    monkeypatch,
) -> None:
    import json
    from types import SimpleNamespace

    import google.genai as genai

    from app.config import get_settings
    from app.security import get_vault, reset_login_rate_limiter, reset_vault_cache

    monkeypatch.setenv("AI_PROVIDER", "auto")
    monkeypatch.setenv("GEMINI_API_KEY", "test-phase4-gemini-key")
    monkeypatch.setenv("LOGIN_RATE_LIMIT_MAX_ATTEMPTS", "3")
    monkeypatch.setenv("LOGIN_RATE_LIMIT_WINDOW_SEC", "120")
    get_settings.cache_clear()
    reset_vault_cache()
    reset_login_rate_limiter()

    gemini_calls: list[str] = []

    class _FakeModels:
        def embed_content(self, **kwargs):
            gemini_calls.append("embed")
            return SimpleNamespace(embeddings=[SimpleNamespace(values=[0.05] * 768)])

    class _FakeInteractions:
        def create(self, **kwargs):
            gemini_calls.append("interact")
            return SimpleNamespace(
                output_text=json.dumps(
                    {
                        "overall_sentiment": 0.4,
                        "dominant_pillar": "work_business",
                        "signals": [
                            {
                                "pillar": "work_business",
                                "domain": "business",
                                "signal_type": "win",
                                "title": "Closed enterprise renewal",
                                "detail": "Signed multi-year expansion.",
                                "sentiment": 0.6,
                                "energy_impact": 1,
                                "business_value_score": 4,
                                "tags": ["renewal"],
                            }
                        ],
                        "decisions": [],
                        "entities": [],
                    }
                )
            )

    class _FakeClient:
        def __init__(self, api_key: str, http_options=None):
            self.models = _FakeModels()
            self.interactions = _FakeInteractions()

    monkeypatch.setattr(genai, "Client", _FakeClient)

    app = create_app()
    with TestClient(app) as client1, TestClient(app) as client2:
        # 1. Register user and verify Per-User Envelope Encryption (DEK wrapped by KEK)
        user = _register_user(client1, "vault@example.com", "Vault Owner")
        assert user["envelope_encryption"] is True
        assert user["encryption_version"] == 2
        headers1 = {"X-CSRF-Token": user["csrf_token"]}

        cap = client1.post(
            "/api/journal/captures",
            headers=headers1,
            json={
                "raw_text": "Confidential strategic milestone for 2027.",
                "domain": "business",
                "visibility": "business_workspace",
            },
        )
        assert cap.status_code == 201
        cap_id = cap.json()["id"]

        # Verify DB ciphertext is encrypted with the user's unique DEK (NOT decryptable by shared KEK alone!)
        conn = sqlite3.connect(isolated_env)
        dek_wrapped, enc_text_before = conn.execute(
            "SELECT u.dek_wrapped, c.raw_text_encrypted FROM users u JOIN captures c ON c.user_id = u.id WHERE c.id = ?",
            (cap_id,),
        ).fetchone()
        conn.close()
        assert dek_wrapped
        kek_vault = get_vault()
        try:
            kek_vault.decrypt(enc_text_before)
            raise AssertionError("Capture ciphertext should use per-user DEK, not shared KEK.")
        except ValueError:
            pass

        # 2. Rotate per-user DEK and verify ciphertext rotates while plaintext decrypts seamlessly
        rot = client1.post("/api/auth/vault/rotate-key", headers=headers1)
        assert rot.status_code == 200
        rot_data = rot.json()
        assert rot_data["encryption_version"] == 3
        assert rot_data["records_rotated"] >= 2

        conn = sqlite3.connect(isolated_env)
        dek_after, enc_text_after = conn.execute(
            "SELECT u.dek_wrapped, c.raw_text_encrypted FROM users u JOIN captures c ON c.user_id = u.id WHERE c.id = ?",
            (cap_id,),
        ).fetchone()
        conn.close()
        assert dek_after != dek_wrapped
        assert enc_text_after != enc_text_before
        assert client1.get(f"/api/journal/chapter/{date.today().isoformat()}").json()["captures"][0]["raw_text"] == "Confidential strategic milestone for 2027."

        # 3. Verify Privacy Vault AI Consent Controls (Local-Only and Exclude-Private)
        gemini_calls.clear()
        priv_local = client1.patch(
            "/api/auth/privacy",
            headers=headers1,
            json={"ai_local_only": True, "ai_exclude_private": False},
        )
        assert priv_local.status_code == 200
        assert client1.post(
            "/api/journal/captures",
            headers=headers1,
            json={"raw_text": "Strict local-only business note #focus", "domain": "business", "visibility": "business_workspace"},
        ).status_code == 201
        assert len(gemini_calls) == 0

        # Disable local-only, enable exclude-private: private personal entry must skip Gemini, business entry uses Gemini
        assert client1.patch(
            "/api/auth/privacy",
            headers=headers1,
            json={"ai_local_only": False, "ai_exclude_private": True},
        ).status_code == 200
        assert client1.post(
            "/api/journal/captures",
            headers=headers1,
            json={"raw_text": "Very private personal journal thought.", "domain": "personal", "visibility": "private"},
        ).status_code == 201
        assert len(gemini_calls) == 0

        assert client1.post(
            "/api/journal/captures",
            headers=headers1,
            json={"raw_text": "Public business client expansion milestone.", "domain": "business", "visibility": "business_workspace"},
        ).status_code == 201
        assert len(gemini_calls) >= 1

        # 4. Verify Active Session Revocation ("Sign Out All Other Devices")
        login2 = client2.post(
            "/api/auth/login",
            json={"email": "vault@example.com", "password": "StrongPassword2027!"},
        )
        assert login2.status_code == 200
        assert client2.get("/api/auth/me").status_code == 200

        revoke_res = client1.post(
            "/api/auth/sessions/revoke-all",
            headers=headers1,
            json={"keep_current": True},
        )
        assert revoke_res.status_code == 200
        assert revoke_res.json()["token_version"] == 2
        headers1 = {"X-CSRF-Token": revoke_res.json()["csrf_token"]}

        # Device 2 must immediately be rejected with 401; Device 1 remains valid
        assert client2.get("/api/auth/me").status_code == 401
        assert client1.get("/api/auth/me").status_code == 200

        # 5. Verify Privacy Status returns redacted compliance audit log
        pstatus = client1.get("/api/auth/privacy-status")
        assert pstatus.status_code == 200
        actions = {log["action"] for log in pstatus.json()["audit_logs"]}
        assert {"rotate_dek", "update_privacy", "revoke_all_sessions"}.issubset(actions)

        # 6. Verify Login Rate Limiting returns 429 after max failed attempts
        for _ in range(3):
            bad = client2.post(
                "/api/auth/login",
                json={"email": "vault@example.com", "password": "WrongPassword!"},
            )
            assert bad.status_code == 401

        blocked = client2.post(
            "/api/auth/login",
            json={"email": "vault@example.com", "password": "StrongPassword2027!"},
        )
        assert blocked.status_code == 429
        assert "retry-after" in {k.lower() for k in blocked.headers.keys()}


def test_instant_save_background_enrichment_and_production_secret_sources(
    isolated_env: Path,
    tmp_path: Path,
    monkeypatch,
) -> None:
    import json
    from types import SimpleNamespace

    from cryptography.fernet import Fernet
    import google.genai as genai

    from app.config import get_settings
    from app.security import reset_vault_cache

    # 1. Production mode strictly reads platform env / mounted secret files and ignores local .env files
    secrets_dir = tmp_path / "platform_secrets"
    secrets_dir.mkdir(parents=True, exist_ok=True)
    prod_fernet = Fernet.generate_key().decode("utf-8")
    (secrets_dir / "ENCRYPTION_KEYS").write_text(f"  {prod_fernet}\n", encoding="utf-8")
    (secrets_dir / "SESSION_SECRET").write_text("mounted-prod-session-secret-2027\n", encoding="utf-8")
    (secrets_dir / "BLIND_INDEX_SECRET").write_text("mounted-prod-blind-secret-2027\n", encoding="utf-8")

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("ENCRYPTION_KEYS", "")
    monkeypatch.setenv("SESSION_SECRET", "")
    monkeypatch.setenv("BLIND_INDEX_SECRET", "")
    monkeypatch.setenv("SECRETS_DIR", str(secrets_dir))
    monkeypatch.setenv("AI_PROVIDER", "auto")
    monkeypatch.setenv("GEMINI_API_KEY", "test-instant-save-key")
    get_settings.cache_clear()
    reset_vault_cache()

    gemini_calls: list[str] = []

    class _FakeModels:
        def embed_content(self, **kwargs):
            gemini_calls.append("embed")
            return SimpleNamespace(embeddings=[SimpleNamespace(values=[0.04] * 768)])

    class _FakeInteractions:
        def create(self, **kwargs):
            gemini_calls.append("interact")
            return SimpleNamespace(
                output_text=json.dumps(
                    {
                        "overall_sentiment": 0.85,
                        "dominant_pillar": "work_business",
                        "signals": [
                            {
                                "pillar": "work_business",
                                "domain": "business",
                                "signal_type": "win",
                                "title": "Shipped instant save reliability upgrade",
                                "detail": "Users now see entries immediately while Gemini enriches asynchronously.",
                                "sentiment": 0.9,
                                "energy_impact": 2,
                                "business_value_score": 5,
                                "tags": ["shipping", "reliability"],
                            }
                        ],
                        "decisions": [],
                        "entities": [],
                    }
                )
            )

    class _FakeClient:
        def __init__(self, api_key: str, http_options=None):
            self.models = _FakeModels()
            self.interactions = _FakeInteractions()

    monkeypatch.setattr(genai, "Client", _FakeClient)

    app = create_app()
    today_str = date.today().isoformat()
    with TestClient(app) as client:
        health = client.get("/api/health").json()
        assert health["config_ok"] is True
        assert health["secrets_source"] == "production_secret_files"
        assert health["missing_secrets"] == []

        user = _register_user(client, "instant@example.com", "Instant Writer")
        headers = {"X-CSRF-Token": user["csrf_token"]}

        # 2. Save entry with defer_enrichment=True: returns 201 immediately with local signals, then background task enriches
        save_res = client.post(
            "/api/journal/captures",
            headers=headers,
            json={
                "entry_date": today_str,
                "modality": "text",
                "raw_text": "Shipped the instant save fix and confirmed entries stay visible immediately.",
                "domain": "business",
                "visibility": "business_workspace",
                "defer_enrichment": True,
            },
        )
        assert save_res.status_code == 201
        saved = save_res.json()
        assert saved["raw_text"] == "Shipped the instant save fix and confirmed entries stay visible immediately."
        assert saved["enrichment_status"] == "enriching"

        # Starlette TestClient completes BackgroundTasks right after returning; reload chapter to confirm upgraded signals
        chap = client.get(f"/api/journal/chapter/{today_str}").json()
        assert len(chap["captures"]) == 1
        enriched = chap["captures"][0]
        assert enriched["enrichment_status"] == "done"
        assert enriched["signals"][0]["title"] == "Shipped instant save reliability upgrade"
        assert "interact" in gemini_calls
        assert "embed" in gemini_calls


def test_voice_audio_only_vs_3tier_transcribe_date_scoped_stats_and_fast_cache(
    isolated_env: Path,
    monkeypatch,
) -> None:
    import json
    from datetime import timedelta
    from types import SimpleNamespace

    import google.genai as genai

    from app.config import get_settings
    from app.security import reset_vault_cache

    monkeypatch.setenv("AI_PROVIDER", "auto")
    monkeypatch.setenv("GEMINI_API_KEY", "test-voice-tier-key")
    get_settings.cache_clear()
    reset_vault_cache()

    called_models: list[str] = []

    class _FakeInteractions:
        def create(self, **kwargs):
            model = kwargs.get("model", "")
            called_models.append(model)
            # Simulate gemini-transcribe-1 failing so Tier 2 gemini-4-carbon multimodal fallback handles it
            if "transcribe" in model:
                raise RuntimeError("Simulated transcribe-1 unavailable")
            if isinstance(kwargs.get("input"), list):
                return SimpleNamespace(
                    output_text="Finished Q3 architecture walkthrough with Elena; latency dropped dramatically."
                )
            return SimpleNamespace(
                output_text=json.dumps(
                    {
                        "tags": ["architecture", "latency"],
                        "mentions": ["Elena"],
                        "suggested_pillar": "work_business",
                        "pillar_reason": "Technical engineering milestone.",
                    }
                )
            )

    class _FakeClient:
        def __init__(self, api_key: str, http_options=None):
            self.interactions = _FakeInteractions()

    monkeypatch.setattr(genai, "Client", _FakeClient)

    app = create_app()
    today = date.today()
    today_str = today.isoformat()

    with TestClient(app) as client:
        user = _register_user(client, "voice@example.com", "Voice Tester")
        headers = {"X-CSRF-Token": user["csrf_token"]}

        # 1. Save Audio Only (Safari/iOS .mp4 upload + empty raw_text, no forced transcription)
        media_res = client.post(
            "/api/journal/media",
            headers=headers,
            files={"file": ("voice_pause.mp4", b"\x00\x00\x00\x18ftypmp42", "audio/mp4")},
        )
        assert media_res.status_code == 200
        audio_url = media_res.json()["media_url"]
        assert audio_url.endswith(".mp4")

        audio_only_save = client.post(
            "/api/journal/captures",
            headers=headers,
            json={
                "entry_date": today_str,
                "modality": "voice",
                "raw_text": "",
                "media_url": audio_url,
                "audio_duration_sec": 14,
                "domain": "personal",
                "visibility": "private",
                "defer_enrichment": True,
            },
        )
        assert audio_only_save.status_code == 201
        ao_data = audio_only_save.json()
        assert ao_data["raw_text"] == "Voice note (14s)"
        assert ao_data["transcript"] is None
        assert ao_data["media_url"] == audio_url

        # 2. Tier-2 Multimodal Voice Transcription Fallback (gemini-transcribe-1 -> gemini-4-carbon)
        tr_res = client.post(
            "/api/journal/voice-transcribe",
            headers=headers,
            files={"file": ("voice_pause.webm", b"RIFFfakewebm", "audio/webm")},
            data={"domain": "business", "browser_transcript": "browser backup text"},
        )
        assert tr_res.status_code == 200
        tr_data = tr_res.json()
        assert tr_data["transcription_source"] == "gemini-4-carbon"
        assert "Elena" in tr_data["transcript"]
        assert any("transcribe" in m for m in called_models)
        assert "gemini-4-carbon" in called_models

        # 3. Tier-3 Browser Dictation Fallback when Local-Only AI Mode is enabled
        assert client.patch("/api/auth/privacy", headers=headers, json={"ai_local_only": True}).status_code == 200
        tr_local = client.post(
            "/api/journal/voice-transcribe",
            headers=headers,
            files={"file": ("voice_pause.webm", b"RIFFfakewebm", "audio/webm")},
            data={"domain": "personal", "browser_transcript": "Morning gratitude walk completed #calm"},
        )
        assert tr_local.status_code == 200
        assert tr_local.json()["transcription_source"] == "browser-speech"
        assert "Morning gratitude walk" in tr_local.json()["transcript"]

        # 4. Date-Scoped Analytics Filtering: past stressed window vs today's calm window
        for offset in (10, 9, 8):
            d_past = (today - timedelta(days=offset)).isoformat()
            assert client.put(
                "/api/journal/chapter",
                headers=headers,
                json={
                    "entry_date": d_past,
                    "sleep_hours": 5.0,
                    "energy_am": 2,
                    "mood_pm": 2,
                    "focus_pm": 2,
                    "stress_pm": 5,
                    "deep_work_hours": 5.5,
                },
            ).status_code == 200
            assert client.post(
                "/api/journal/captures",
                headers=headers,
                json={
                    "entry_date": d_past,
                    "raw_text": f"Heavy crunch day {offset} #stress",
                    "domain": "business",
                    "visibility": "business_workspace",
                },
            ).status_code == 201

        assert client.put(
            "/api/journal/chapter",
            headers=headers,
            json={
                "entry_date": today_str,
                "sleep_hours": 8.0,
                "energy_am": 5,
                "mood_pm": 5,
                "focus_pm": 5,
                "stress_pm": 1,
                "deep_work_hours": 3.0,
            },
        ).status_code == 200

        # Query ONLY Today (1d) vs ONLY the past stressed range (today-10d to today-8d)
        stats_today = client.get(f"/api/analytics/personal?days=1&end_date={today_str}").json()
        assert stats_today["start_date"] == today_str
        assert stats_today["end_date"] == today_str
        assert stats_today["kpis"]["days_logged"] == 1
        assert stats_today["kpis"]["captures_count"] == 1
        assert stats_today["period_summary"]["captures_count"] == 1
        assert stats_today["burnout_warning"]["level"] == "low"

        past_start = (today - timedelta(days=10)).isoformat()
        past_end = (today - timedelta(days=8)).isoformat()
        stats_past = client.get(f"/api/analytics/personal?start_date={past_start}&end_date={past_end}").json()
        assert stats_past["start_date"] == past_start
        assert stats_past["end_date"] == past_end
        assert stats_past["kpis"]["days_logged"] == 3
        assert stats_past["kpis"]["captures_count"] == 3
        assert stats_past["burnout_warning"]["level"] == "high"

        # 5. Verify fast_cache hits cleanly and invalidates immediately after a new capture
        assert client.post(
            "/api/journal/captures",
            headers=headers,
            json={"entry_date": today_str, "raw_text": "Second entry today for cache invalidation check."},
        ).status_code == 201
        stats_today_after = client.get(f"/api/analytics/personal?days=1&end_date={today_str}").json()
        assert stats_today_after["kpis"]["captures_count"] == 2


def test_option4_hybrid_instant_save_on_demand_extract_and_auto_business_toggle(
    isolated_env: Path,
    monkeypatch,
) -> None:
    import json
    from types import SimpleNamespace

    import google.genai as genai

    from app.config import get_settings
    from app.security import reset_vault_cache

    monkeypatch.setenv("AI_PROVIDER", "auto")
    monkeypatch.setenv("GEMINI_API_KEY", "test-option4-key")
    get_settings.cache_clear()
    reset_vault_cache()

    ai_calls: list[str] = []

    class _FakeModels:
        def embed_content(self, **kwargs):
            ai_calls.append("embed")
            return SimpleNamespace(embeddings=[SimpleNamespace(values=[0.06] * 768)])

    class _FakeInteractions:
        def create(self, **kwargs):
            ai_calls.append("interact")
            return SimpleNamespace(
                output_text=json.dumps(
                    {
                        "overall_sentiment": 0.8,
                        "dominant_pillar": "work_business",
                        "signals": [
                            {
                                "pillar": "work_business",
                                "domain": "business",
                                "signal_type": "win",
                                "title": "On-demand AI extracted Q4 partnership win",
                                "detail": "Signed strategic distribution agreement.",
                                "sentiment": 0.85,
                                "energy_impact": 2,
                                "business_value_score": 5,
                                "tags": ["partnership", "q4"],
                            }
                        ],
                        "decisions": [],
                        "entities": [],
                    }
                )
            )

    class _FakeClient:
        def __init__(self, api_key: str, http_options=None):
            self.models = _FakeModels()
            self.interactions = _FakeInteractions()

    monkeypatch.setattr(genai, "Client", _FakeClient)

    app = create_app()
    today_str = date.today().isoformat()
    with TestClient(app) as client:
        user = _register_user(client, "hybrid@example.com", "Hybrid User")
        headers = {"X-CSRF-Token": user["csrf_token"]}
        assert user["privacy_config"]["auto_extract_business"] is False

        # 1. Pure Instant Save (Option 4 default): ZERO outbound Gemini calls on save, zero flicker
        ai_calls.clear()
        save_res = client.post(
            "/api/journal/captures",
            headers=headers,
            json={
                "entry_date": today_str,
                "raw_text": "Signed strategic distribution partnership for Q4 expansion #partnership",
                "domain": "business",
                "visibility": "business_workspace",
                "pillar_hint": "work_business",
                "extraction_mode": "instant",
            },
        )
        assert save_res.status_code == 201
        saved = save_res.json()
        assert saved["enrichment_status"] == "local"
        assert len(ai_calls) == 0

        # 2. Explicit 1-click On-Demand Extract Signals
        ext_res = client.post(f"/api/journal/captures/{saved['id']}/extract", headers=headers)
        assert ext_res.status_code == 200
        ext_data = ext_res.json()
        assert ext_data["ai_applied"] is True
        assert "gemini" in ext_data["provider"]
        assert ext_data["capture"]["enrichment_status"] == "ai_enriched"
        assert ext_data["capture"]["signals"][0]["title"] == "On-demand AI extracted Q4 partnership win"
        assert "interact" in ai_calls and "embed" in ai_calls

        # 3. Opt-in Auto-Extract Business toggle in Privacy Vault
        ai_calls.clear()
        tog = client.patch(
            "/api/auth/privacy",
            headers=headers,
            json={"auto_extract_business": True},
        )
        assert tog.status_code == 200
        assert tog.json()["privacy_config"]["auto_extract_business"] is True

        # Personal entry still stays pure instant with zero AI calls
        p_res = client.post(
            "/api/journal/captures",
            headers=headers,
            json={
                "entry_date": today_str,
                "raw_text": "Quiet evening walk and tea.",
                "domain": "personal",
                "visibility": "private",
                "extraction_mode": "instant",
            },
        )
        assert p_res.status_code == 201
        assert p_res.json()["enrichment_status"] == "local"
        assert len(ai_calls) == 0

        # Business entry now auto-enriches in background when opted in
        b_res = client.post(
            "/api/journal/captures",
            headers=headers,
            json={
                "entry_date": today_str,
                "raw_text": "Closed enterprise renewal milestone.",
                "domain": "business",
                "visibility": "business_workspace",
                "extraction_mode": "instant",
            },
        )
        assert b_res.status_code == 201
        assert b_res.json()["enrichment_status"] == "enriching"
        assert "interact" in ai_calls


def test_christian_festive_seasons_computus_auto_and_manual_settings(isolated_env: Path, monkeypatch) -> None:
    import json
    from types import SimpleNamespace

    import google.genai as genai

    from app.config import get_settings
    from app.security import reset_vault_cache
    from app.services.seasons import advent_start, gregorian_easter, resolve_active_season_id

    # 1. Verify exact Gregorian liturgical calendar Computus dates for 2027 (including New Year, Easter, Pentecost)
    assert gregorian_easter(2027) == date(2027, 3, 28)
    assert advent_start(2027) == date(2027, 11, 28)

    assert resolve_active_season_id(date(2026, 12, 24))[0] == "christmas"
    assert resolve_active_season_id(date(2026, 12, 31))[0] == "new_year"
    assert resolve_active_season_id(date(2027, 1, 3))[0] == "new_year"
    assert resolve_active_season_id(date(2027, 1, 6))[0] == "epiphany"
    assert resolve_active_season_id(date(2027, 2, 10))[0] == "lent"
    assert resolve_active_season_id(date(2027, 3, 26))[0] == "holy_week"
    assert resolve_active_season_id(date(2027, 3, 28))[0] == "easter"
    assert resolve_active_season_id(date(2027, 5, 16))[0] == "pentecost"
    assert resolve_active_season_id(date(2027, 10, 15))[0] == "harvest_thanksgiving"
    assert resolve_active_season_id(date(2027, 12, 5))[0] == "advent"
    assert resolve_active_season_id(date(2027, 7, 15))[0] == "ordinary_grace"

    app = create_app()
    with TestClient(app) as client:
        # 2. Catalog resolves active Christian season for requested dates and returns all 10 built-in seasons
        cat_xmas = client.get("/api/studio/catalog?on_date=2026-12-24").json()
        assert cat_xmas["festive_calendar"]["active_season_id"] == "christmas"
        seasons = cat_xmas["festive_calendar"]["seasons"]
        assert len(seasons) == 10
        ids = {s["id"]: s for s in seasons}
        assert "new_year" in ids
        assert "easter" in ids and "Easter" in ids["easter"]["name"]
        assert "pentecost" in ids and "Pentecost" in ids["pentecost"]["name"]
        assert ids["new_year"]["celebration_guide"]
        assert ids["easter"]["color_meaning"]

        cat_ny = client.get("/api/studio/catalog?on_date=2027-01-01").json()
        assert cat_ny["festive_calendar"]["active_season_id"] == "new_year"

        cat_easter = client.get("/api/studio/catalog?on_date=2027-03-28").json()
        assert cat_easter["festive_calendar"]["active_season_id"] == "easter"

        # 3. Default new account enables Auto festive seasons; test local knowledge guide for custom seasons
        user = _register_user(client, "seasons@example.com", "Festive Member")
        assert user["studio_config"]["festive_season"]["mode"] == "auto"
        headers = {"X-CSRF-Token": user["csrf_token"]}

        guide_local = client.post(
            "/api/studio/seasons/guide",
            headers=headers,
            json={"name": "Ascension Day", "notes": "Celebrating calling and heavenly perspective"},
        )
        assert guide_local.status_code == 200
        g_data = guide_local.json()
        assert g_data["source"] == "knowledge-guide"
        assert g_data["colors"]["primary"].startswith("#")
        assert g_data["color_meaning"]
        assert g_data["celebration_guide"]
        assert g_data["suggested_start_mmdd"] == "05-06"

        # 4. Test AI Season Guide via Gemini when configured and Privacy Vault allows external AI
        monkeypatch.setenv("AI_PROVIDER", "auto")
        monkeypatch.setenv("GEMINI_API_KEY", "test-season-guide-key")
        monkeypatch.setenv("GEMINI_MODEL", "gemini-4-carbon")
        get_settings.cache_clear()
        reset_vault_cache()

        gemini_called = []

        class _FakeInteractions:
            def create(self, **kwargs):
                gemini_called.append(kwargs)
                return SimpleNamespace(
                    output_text=json.dumps(
                        {
                            "short_label": "Watchnight Covenant",
                            "description": "Joyful prayer vigil welcoming a new year of faith.",
                            "color_meaning": "Royal navy honors midnight prayer; gold marks new-year hope; emerald celebrates fresh life.",
                            "celebration_guide": "Review answered prayers, share gratitude with family, and dedicate the year ahead.",
                            "reflection_prompt": "Watchnight grace; write one covenant vow for the new year.",
                            "primary": "#18335E",
                            "secondary": "#1F7A63",
                            "accent": "#E6B442",
                            "motif": "newyear-fireworks",
                            "suggested_start_mmdd": "12-31",
                            "suggested_end_mmdd": "01-03",
                        }
                    )
                )

        class _FakeClient:
            def __init__(self, api_key: str, http_options=None):
                self.interactions = _FakeInteractions()

        monkeypatch.setattr(genai, "Client", _FakeClient)

        guide_ai = client.post(
            "/api/studio/seasons/guide",
            headers=headers,
            json={"name": "Watchnight Covenant Service", "notes": "New Year eve thanksgiving"},
        )
        assert guide_ai.status_code == 200
        g_ai = guide_ai.json()
        assert g_ai["source"].startswith("gemini:")
        assert g_ai["colors"]["primary"] == "#18335E"
        assert g_ai["motif"] == "newyear-fireworks"
        assert len(gemini_called) == 1

        # Respect Privacy Vault ai_local_only toggle (zero external calls when local-only)
        client.patch("/api/auth/privacy", headers=headers, json={"ai_local_only": True})
        guide_priv = client.post(
            "/api/studio/seasons/guide",
            headers=headers,
            json={"name": "All Saints Day"},
        )
        assert guide_priv.status_code == 200
        assert guide_priv.json()["source"] == "knowledge-guide"
        assert len(gemini_called) == 1

        # 5. User can modify an existing built-in season AND add a custom festive season and persist both
        updated_cfg = dict(user["studio_config"])
        updated_cfg["festive_season"] = {
            "mode": "manual",
            "manual_season_id": "custom_ascension",
            "apply_colors": True,
            "show_decorations": True,
            "show_prompt": False,
            "season_overrides": {
                "easter": {
                    "id": "easter",
                    "name": "Easter Resurrection Celebration",
                    "colors": {"primary": "#D49B1A", "secondary": "#287D56", "accent": "#E87A5D"},
                    "celebration_guide": "Gather with family and document moments of renewal.",
                }
            },
            "custom_seasons": [
                {
                    "id": "custom_ascension",
                    "name": "Ascension Day",
                    "short_label": "Ascension Joy",
                    "motif": "epiphany-rays",
                    "colors": g_data["colors"],
                    "start_mmdd": "05-06",
                    "end_mmdd": "05-15",
                    "celebration_guide": g_data["celebration_guide"],
                    "is_builtin": False,
                }
            ],
        }
        save_res = client.patch(
            "/api/studio/preferences",
            headers=headers,
            json={"studio_config": updated_cfg},
        )
        assert save_res.status_code == 200
        persisted = client.get("/api/auth/me").json()["studio_config"]["festive_season"]
        assert persisted["mode"] == "manual"
        assert persisted["manual_season_id"] == "custom_ascension"
        assert persisted["show_prompt"] is False
        assert persisted["season_overrides"]["easter"]["name"] == "Easter Resurrection Celebration"
        assert len(persisted["custom_seasons"]) == 1
        assert persisted["custom_seasons"][0]["id"] == "custom_ascension"


def test_2027_human_intelligent_suite_companion_book_dossier_restore_and_health(isolated_env: Path) -> None:
    from datetime import timedelta
    from app.services.companion import compute_graceful_streak

    # 1. Verify Graceful Streaks (Sabbath / Pause Day mode vs Strict mode)
    anchor = date(2027, 3, 15)  # Monday
    # Logged Mon(15), Sat(13), Fri(12), Thu(11), Wed(10); Sunday(14) was a planned Sabbath rest day
    logged = {
        date(2027, 3, 15),
        date(2027, 3, 13),
        date(2027, 3, 12),
        date(2027, 3, 11),
        date(2027, 3, 10),
    }
    flex_res = compute_graceful_streak(logged, anchor=anchor, sabbath_mode="flexible")
    sun_res = compute_graceful_streak(logged, anchor=anchor, sabbath_mode="sunday")
    strict_res = compute_graceful_streak(logged, anchor=anchor, sabbath_mode="strict")
    assert flex_res["graceful_streak"] == 5
    assert sun_res["graceful_streak"] == 5
    assert strict_res["strict_streak"] == 1

    app = create_app()
    with TestClient(app) as client:
        # 2. Observability health metrics (DB ping ms, pool stats, cache stats)
        health = client.get("/api/health").json()
        assert health["db_ok"] is True
        assert isinstance(health["db_ping_ms"], (int, float)) and health["db_ping_ms"] >= 0
        assert "db_pool" in health and "cache_stats" in health

        user = _register_user(client, "companion2027@example.com", "2027 Strategist")
        headers = {"X-CSRF-Token": user["csrf_token"]}

        # 3. Seed 30-day-old flashback entry + 3 days of a stalled outcome + @Elena interactions + decision
        d_target = date(2027, 3, 15)
        d_flashback = d_target - timedelta(days=30)

        # Flashback entry (30 days prior, pinned)
        fb_res = client.post(
            "/api/journal/captures",
            headers=headers,
            json={
                "entry_date": d_flashback.isoformat(),
                "raw_text": "Breakthrough strategy call with @Elena ; promised to share the Q1 pricing sheet next week. #strategy",
                "domain": "business",
                "visibility": "business_workspace",
                "extraction_mode": "instant",
            },
        )
        assert fb_res.status_code == 201
        fb_id = fb_res.json()["id"]
        client.patch(f"/api/journal/captures/{fb_id}/pin", headers=headers, json={"is_pinned": True})

        # 3 consecutive days carrying the same undone outcome + sleep/focus data
        for offset in (3, 2, 1):
            d_day = d_target - timedelta(days=offset)
            client.put(
                "/api/journal/chapter",
                headers=headers,
                json={
                    "entry_date": d_day.isoformat(),
                    "sleep_hours": 8.0,
                    "energy_am": 4,
                    "focus_pm": 5,
                    "deep_work_hours": 4.0,
                    "headline": f"Steady build day {offset}",
                    "top_outcomes": [
                        {"id": f"o_{offset}", "title": "Finalize annual partner contract", "domain": "business", "done": False}
                    ],
                },
            )

        # Follow-up capture with @Elena + business decision
        cap_today = client.post(
            "/api/journal/captures",
            headers=headers,
            json={
                "entry_date": d_target.isoformat(),
                "raw_text": "Great energising review with @Elena ; we will follow up Friday to launch the enterprise tier! #launch",
                "domain": "business",
                "visibility": "business_workspace",
                "extraction_mode": "instant",
            },
        )
        assert cap_today.status_code == 201

        dec_res = client.post(
            "/api/journal/decisions",
            headers=headers,
            json={
                "entry_date": d_target.isoformat(),
                "domain": "business",
                "title": "Launch annual enterprise tier in Q1",
                "expected_outcome": "Increase annual retention by 20%",
                "confidence_score": 8,
                "review_days": 14,
            },
        )
        assert dec_res.status_code == 201

        # 4. Verify Human-Intelligent Companion Brief (morning vs evening, stalled outcomes, flashback, adaptive prompt)
        brief_am = client.get(
            f"/api/journal/rhythm-brief?target_date={d_target.isoformat()}&local_hour=8"
        ).json()
        assert brief_am["phase"] == "morning"
        assert brief_am["highlight_closeout"] is False
        assert len(brief_am["stalled_outcomes"]) >= 1
        assert brief_am["stalled_outcomes"][0]["title"] == "Finalize annual partner contract"
        assert brief_am["stalled_outcomes"][0]["days_carried"] == 3
        assert brief_am["flashback"] is not None
        assert brief_am["flashback"]["entry_date"] == d_flashback.isoformat()
        assert len(brief_am["adaptive_prompts"]) >= 1

        brief_pm = client.get(
            f"/api/journal/rhythm-brief?target_date={d_target.isoformat()}&local_hour=20"
        ).json()
        assert brief_pm["phase"] == "evening"
        assert brief_pm["highlight_closeout"] is True

        # 5. Verify Chapters of 2027 Book (JSON and downloadable Markdown)
        book_json = client.get("/api/analytics/chapters-book?year=2027&period=Q1").json()
        assert book_json["period"] == "Q1"
        assert book_json["stats"]["captures_count"] >= 2
        assert len(book_json["pinned_gems"]) >= 1
        assert len(book_json["decisions"]) >= 1
        assert "Chapters of Q1 2027" in book_json["markdown"]

        book_md = client.get("/api/analytics/chapters-book?year=2027&period=Q1&download=markdown")
        assert book_md.status_code == 200
        assert "text/markdown" in book_md.headers["content-type"]
        assert "Launch annual enterprise tier in Q1" in book_md.text

        # 6. Verify People and Relationship Memory Card (with strict tenant isolation)
        dossier = client.get("/api/analytics/people/Elena").json()
        assert dossier["name"].lower() == "elena"
        assert dossier["mention_count"] >= 2
        assert len(dossier["history"]) >= 2
        assert len(dossier["promises_and_followups"]) >= 1
        assert dossier["energy_verdict"] in {"Energizing", "Steady", "Draining"}

        # 7. Verify Encrypted Snapshot Export -> Import Restore into a second account (idempotent and tenant-isolated)
        exported = client.get("/api/auth/export").json()
        client.post("/api/auth/logout", headers=headers)

        user_b = _register_user(client, "restore2027@example.com", "Restored Account")
        headers_b = {"X-CSRF-Token": user_b["csrf_token"]}

        # Before import, User B cannot see User A's @Elena dossier
        b_before = client.get("/api/analytics/people/Elena").json()
        assert b_before["mention_count"] == 0

        # Restore snapshot under User B's own envelope DEK
        imp1 = client.post(
            "/api/auth/import",
            headers=headers_b,
            json={"snapshot": exported, "restore_preferences": False},
        )
        assert imp1.status_code == 200
        imp1_data = imp1.json()
        assert imp1_data["captures_restored"] >= 2
        assert imp1_data["decisions_restored"] >= 1

        # Verify restored data is readable and re-importing skips duplicates cleanly
        b_after = client.get("/api/analytics/people/Elena").json()
        assert b_after["mention_count"] >= 2

        imp2 = client.post(
            "/api/auth/import",
            headers=headers_b,
            json={"snapshot": exported, "restore_preferences": False},
        )
        assert imp2.status_code == 200
        assert imp2.json()["captures_restored"] == 0
        assert imp2.json()["skipped_duplicates"] >= 2


def test_v025_theme_suggestions_archive_security_stream_sort_and_covers(isolated_env: Path) -> None:
    app = create_app()
    with TestClient(app) as client:
        # 1. Verify all 4 new minimalist creative covers are cataloged and present on disk
        catalog = client.get("/api/studio/catalog").json()
        banner_urls = {b["url"] for b in catalog["themes"]["banners"]}
        for fname in ("origami_dawn.jpg", "kinetic_ink.jpg", "prism_horizon.jpg", "luminous_contour.jpg"):
            assert f"/static/assets/art/{fname}" in banner_urls
            assert (Path("static/assets/art") / fname).exists()

        user = _register_user(client, "ux2027@example.com", "Focused Builder")
        headers = {"X-CSRF-Token": user["csrf_token"]}
        today = date.today()

        # 2. Seed captures with repeated #tags and @mentions under work_business, then verify theme suggestions
        for idx, body in enumerate(
            [
                "Finalized ==yellow:Q1 roadmap== with @Marcus #roadmap #enterprise",
                "Client onboarding win with @Marcus and @Amina #roadmap #launch",
            ]
        ):
            r = client.post(
                "/api/journal/captures",
                headers=headers,
                json={
                    "entry_date": (today - timedelta(days=idx)).isoformat(),
                    "raw_text": body,
                    "domain": "business",
                    "visibility": "business_workspace",
                    "pillar_hint": "work_business",
                    "extraction_mode": "instant",
                },
            )
            assert r.status_code == 201

        sug = client.get("/api/journal/theme-suggestions?pillar_id=work_business").json()
        assert sug["pillar_id"] == "work_business"
        tag_names = [t["tag"] for t in sug["tags"]]
        mention_names = [m["name"] for m in sug["mentions"]]
        assert "roadmap" in tag_names
        assert "Marcus" in mention_names

        # 3. Verify Journal Stream sort (oldest vs newest) and modality filter
        s_oldest = client.get("/api/journal/stream?sort=oldest&modality=text").json()
        s_newest = client.get("/api/journal/stream?sort=newest&modality=text").json()
        assert s_oldest["total"] == 2
        assert s_oldest["captures"][0]["entry_date"] <= s_oldest["captures"][1]["entry_date"]
        assert s_newest["captures"][0]["entry_date"] >= s_newest["captures"][1]["entry_date"]
        s_voice = client.get("/api/journal/stream?modality=voice").json()
        assert s_voice["total"] == 0

        # 4. Verify Life Theme Archive -> Restore -> Re-Archive -> Permanent Delete with security checks
        arch = client.post("/api/studio/themes/archive", headers=headers, json={"pillar_id": "story"})
        assert arch.status_code == 200
        active_ids = [p["id"] for p in arch.json()["pillars_config"]]
        archived_ids = [a["id"] for a in arch.json()["studio_config"]["archived_pillars"]]
        assert "story" not in active_ids
        assert "story" in archived_ids

        # Restore back to active cleanly
        rest = client.post("/api/studio/themes/restore", headers=headers, json={"pillar_id": "story"})
        assert rest.status_code == 200
        assert "story" in [p["id"] for p in rest.json()["pillars_config"]]
        assert "story" not in [a["id"] for a in rest.json()["studio_config"]["archived_pillars"]]

        # Permanent delete blocked if not archived
        bad_unarchived = client.post(
            "/api/studio/themes/permanent-delete",
            headers=headers,
            json={"pillar_id": "story", "confirm_name": "Story and Meaning"},
        )
        assert bad_unarchived.status_code == 400

        # Archive again, verify wrong name rejected (400), wrong password rejected (403), exact match + password succeeds (200)
        arch2 = client.post("/api/studio/themes/archive", headers=headers, json={"pillar_id": "story"})
        assert arch2.status_code == 200
        target_name = arch2.json()["studio_config"]["archived_pillars"][0]["name"]

        wrong_name = client.post(
            "/api/studio/themes/permanent-delete",
            headers=headers,
            json={"pillar_id": "story", "confirm_name": "Wrong Name"},
        )
        assert wrong_name.status_code == 400

        wrong_pwd = client.post(
            "/api/studio/themes/permanent-delete",
            headers=headers,
            json={"pillar_id": "story", "confirm_name": target_name, "password": "WrongPassword!"},
        )
        assert wrong_pwd.status_code == 403

        ok_del = client.post(
            "/api/studio/themes/permanent-delete",
            headers=headers,
            json={"pillar_id": "story", "confirm_name": target_name, "password": "StrongPassword2027!"},
        )
        assert ok_del.status_code == 200
        assert "story" not in [a["id"] for a in ok_del.json()["studio_config"]["archived_pillars"]]

        # Verify security audit event recorded
        priv = client.get("/api/auth/privacy-status").json()
        actions = [a["action"] for a in priv["audit_logs"]]
        assert "permanent_delete_theme" in actions


def test_v0251_stream_theme_entry_edit_and_cross_device_filter_persistence(isolated_env: Path) -> None:
    app = create_app()
    today = date.today().isoformat()

    # Device 1: Create entry inside an individual theme, edit it, and save cross-device filters
    with TestClient(app) as device_a:
        user = _register_user(device_a, "syncfilters@example.com", "Multi Device User")
        headers_a = {"X-CSRF-Token": user["csrf_token"]}

        cap = device_a.post(
            "/api/journal/captures",
            headers=headers_a,
            json={
                "entry_date": today,
                "raw_text": "Initial reading reflection on systems thinking #reading",
                "domain": "personal",
                "visibility": "private",
                "pillar_hint": "growth",
                "extraction_mode": "instant",
            },
        )
        assert cap.status_code == 201
        cap_id = cap.json()["id"]

        # Modify entry inside individual theme 'growth' using instant mode (no sync AI stall)
        upd = device_a.patch(
            f"/api/journal/captures/{cap_id}",
            headers=headers_a,
            json={
                "raw_text": "Updated ==mint:systems thinking== insight after deep review #reading",
                "pillar_hint": "growth",
                "domain": "personal",
                "visibility": "private",
                "extraction_mode": "instant",
            },
        )
        assert upd.status_code == 200
        upd_data = upd.json()
        assert "Updated ==mint:systems thinking==" in upd_data["raw_text"]
        assert upd_data["signals"][0]["pillar"] == "growth"

        # Verify modified entry is immediately visible in Stream filtered to 'growth'
        stream_growth = device_a.get("/api/journal/stream?pillar=growth").json()
        assert stream_growth["total"] == 1
        assert stream_growth["captures"][0]["id"] == cap_id
        assert "Updated ==mint:systems thinking==" in stream_growth["captures"][0]["raw_text"]

        # Archive 'growth' and verify modifying its existing entry still succeeds cleanly without error
        arch = device_a.post("/api/studio/themes/archive", headers=headers_a, json={"pillar_id": "growth"})
        assert arch.status_code == 200
        upd_arch = device_a.patch(
            f"/api/journal/captures/{cap_id}",
            headers=headers_a,
            json={
                "raw_text": "Modified cleanly even while theme is archived.",
                "pillar_hint": "growth",
                "domain": "personal",
                "visibility": "private",
                "extraction_mode": "instant",
            },
        )
        assert upd_arch.status_code == 200
        assert upd_arch.json()["signals"][0]["pillar"] == "growth"

        # Save cross-device view filters via partial studio_config patch and confirm festive_season is preserved
        save_vf = device_a.patch(
            "/api/studio/preferences",
            headers=headers_a,
            json={
                "studio_config": {
                    "view_filters": {
                        "analytics_days": 7,
                        "stream_grouping": "pillar",
                        "stream_domain": "business",
                        "stream_theme_layout": "compact",
                        "stream_theme_sort": "alpha",
                        "stream_entry_sort": "oldest",
                        "biz_timeline_filter": "win",
                    }
                }
            },
        )
        assert save_vf.status_code == 200
        assert save_vf.json()["studio_config"]["festive_season"]["mode"] == "auto"

    # Device 2: Completely separate browser/device login retrieves identical saved filters
    with TestClient(app) as device_b:
        login = device_b.post(
            "/api/auth/login",
            json={"email": "syncfilters@example.com", "password": "StrongPassword2027!"},
        )
        assert login.status_code == 200
        vf_b = login.json()["studio_config"]["view_filters"]
        assert vf_b["analytics_days"] == 7
        assert vf_b["stream_grouping"] == "pillar"
        assert vf_b["stream_domain"] == "business"
        assert vf_b["stream_theme_layout"] == "compact"
        assert vf_b["stream_theme_sort"] == "alpha"
        assert vf_b["stream_entry_sort"] == "oldest"
        assert vf_b["biz_timeline_filter"] == "win"


def test_v026_single_header_insights_scripture_settings_and_season_toggle(isolated_env: Path) -> None:
    app = create_app()
    with TestClient(app) as client:
        # 1. Confirm single header Insights button (no duplicate floating Insights FAB), Scripture Design tab, and text color controls in shell
        html = client.get("/").text
        assert 'id="btn-today-insights-nav"' in html
        assert 'id="fab-today-insights"' not in html
        assert 'data-studio-panel="scripture"' in html
        assert 'data-studio-view="scripture"' in html
        assert 'id="scripture-scope-selector"' in html
        assert 'id="scripture-custom-triggers"' in html
        assert 'id="scripture-enabled"' in html
        assert 'id="capture-custom-tc"' in html
        assert 'id="season-master-enabled"' in html

        # 2. Verify full scripture_style rules (scope, triggers, color) and festive_season disable/activate persist cleanly
        user = _register_user(client, "scripture2027@example.com", "Scripture Reader")
        headers = {"X-CSRF-Token": user["csrf_token"]}

        res_scr = client.patch(
            "/api/studio/preferences",
            headers=headers,
            json={
                "studio_config": {
                    "scripture_style": {
                        "enabled": True,
                        "scope": "full_line",
                        "match_books": True,
                        "match_verse_ranges": True,
                        "match_wrapper": True,
                        "custom_triggers": "Verse:, Scripture:, KJV, NIV",
                        "bold": True,
                        "italic": True,
                        "soft_bg": True,
                        "color": "#8C1D40",
                    }
                }
            },
        )
        assert res_scr.status_code == 200
        assert res_scr.json()["studio_config"]["scripture_style"]["color"] == "#8C1D40"
        assert res_scr.json()["studio_config"]["scripture_style"]["scope"] == "full_line"
        assert "NIV" in res_scr.json()["studio_config"]["scripture_style"]["custom_triggers"]

        res_seas = client.patch(
            "/api/studio/preferences",
            headers=headers,
            json={
                "studio_config": {
                    "festive_season": {
                        "mode": "auto",
                        "disabled_seasons": ["lent"],
                    }
                }
            },
        )
        assert res_seas.status_code == 200
        cfg = client.get("/api/auth/me").json()["studio_config"]
        assert cfg["scripture_style"]["color"] == "#8C1D40"
        assert cfg["scripture_style"]["italic"] is True
        assert "lent" in cfg["festive_season"]["disabled_seasons"]


def test_v028_multi_version_scripture_reader_parser_compare_and_versions(isolated_env: Path, monkeypatch) -> None:
    import httpx
    from app.config import get_settings
    from app.services import scripture as scr_mod

    scr_mod._PASSAGE_CACHE.clear()
    scr_mod._API_BIBLE_MAP_CACHE = None

    # 1. Canonical 66-book parser tests
    p1 = scr_mod.parse_scripture_reference("Joh 16:2")
    assert p1 is not None
    assert p1.canonical_display == "John 16:2"
    assert p1.usfm_passage_id == "JHN.16.2"

    p2 = scr_mod.parse_scripture_reference("Joh 16:2-5")
    assert p2 is not None
    assert p2.canonical_display == "John 16:2-5"
    assert p2.verses == [2, 3, 4, 5]
    assert p2.usfm_passage_id == "JHN.16.2-JHN.16.5"

    p3 = scr_mod.parse_scripture_reference("1 Cor 13:4-7")
    assert p3 is not None
    assert p3.book_name == "1 Corinthians"
    assert p3.usfm_book == "1CO"

    p4 = scr_mod.parse_scripture_reference("Job 33:4;")
    assert p4 is not None
    assert p4.canonical_display == "Job 33:4"
    assert p4.usfm_passage_id == "JOB.33.4"

    p5 = scr_mod.parse_scripture_reference("Job 26:13")
    assert p5 is not None
    assert p5.canonical_display == "Job 26:13"
    assert p5.usfm_passage_id == "JOB.26.13"

    p6 = scr_mod.parse_scripture_reference("John 14:12, 13")
    assert p6 is not None
    assert p6.book_name == "John"
    assert p6.verses == [12, 13]
    assert p6.usfm_passage_id == "JHN.14.12-JHN.14.13"

    p7 = scr_mod.parse_scripture_reference("1Cor 16:13-14")
    assert p7 is not None
    assert p7.book_name == "1 Corinthians"
    assert p7.verses == [13, 14]

    assert scr_mod.parse_scripture_reference("not a verse") is None

    # Mock outbound HTTP calls deterministically for HelloAO, API.Bible, and ESV API
    class _FakeResponse:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self._payload = payload

        def json(self):
            return self._payload

    class _FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url: str, params=None, headers=None):
            if "bible.helloao.org/api/BSB/JHN/16.json" in url:
                return _FakeResponse(
                    200,
                    {
                        "chapter": {
                            "content": [
                                {"type": "verse", "number": 2, "content": ["They will put you out of the synagogues."]},
                                {"type": "verse", "number": 3, "content": ["They will do these things because they have not known the Father or Me."]},
                            ]
                        }
                    },
                )
            if "bible.helloao.org/api/eng_kjv/JHN/16.json" in url:
                return _FakeResponse(
                    200,
                    {
                        "chapter": {
                            "content": [
                                {"type": "verse", "number": 2, "content": ["They shall put you out of the synagogues."]},
                                {"type": "verse", "number": 3, "content": ["And these things will they do unto you."]},
                            ]
                        }
                    },
                )
            if "api.scripture.api.bible/v1/bibles" in url and "/passages/" not in url:
                return _FakeResponse(
                    200,
                    {
                        "data": [
                            {"id": "niv-bible-id", "abbreviationLocal": "NIV"},
                            {"id": "nlt-bible-id", "abbreviationLocal": "NLT"},
                            {"id": "nkjv-bible-id", "abbreviationLocal": "NKJV"},
                            {"id": "isv-bible-id", "abbreviationLocal": "ISV"},
                        ]
                    },
                )
            if "api.scripture.api.bible/v1/bibles/niv-bible-id/passages/" in url:
                return _FakeResponse(
                    200,
                    {
                        "data": {
                            "content": "[2] They will put you out of the synagogue (NIV).",
                            "copyright": "NIV Copyright",
                        }
                    },
                )
            if "api.esv.org/v3/passage/text/" in url:
                return _FakeResponse(
                    200,
                    {"passages": ["[2] They will put you out of the synagogues (ESV)."]},
                )
            return _FakeResponse(404, {})

    monkeypatch.setattr(httpx, "AsyncClient", _FakeAsyncClient)

    app = create_app()
    with TestClient(app) as client:
        html = client.get("/").text
        assert 'id="scripture-modal"' in html
        assert 'id="scripture-default-version"' in html

        _register_user(client, "bibleversions@example.com", "Verse Explorer")

        # 2. Verify full 14-version catalog including NIV, NLT, NKJV, ISV, ESV, BSB, KJV, WEB, ASV, AMP, CSB, GNT, YLT, BBE
        vers = client.get("/api/journal/scripture/versions").json()["versions"]
        codes = {v["code"] for v in vers}
        for required in ("BSB", "NIV", "NLT", "NKJV", "ESV", "ISV", "KJV", "WEB", "ASV", "AMP", "CSB", "GNT", "YLT", "BBE"):
            assert required in codes

        # 3. Verify side-by-side comparison fetch (BSB + KJV)
        cmp_res = client.get("/api/journal/scripture?ref=Joh+16:2-3&version=BSB&compare_version=KJV")
        assert cmp_res.status_code == 200
        cmp_data = cmp_res.json()
        assert cmp_data["primary"]["available_inline"] is True
        assert cmp_data["primary"]["reference"] == "John 16:2-3"
        assert len(cmp_data["primary"]["verses"]) == 2
        assert cmp_data["comparison"]["version"] == "KJV"
        assert len(cmp_data["comparison"]["verses"]) == 2

        # 4. Without API_BIBLE_KEY, licensed versions (NIV, ISV) return exact Bible Gateway link + instant BSB inline fallback
        niv_no_key = client.get("/api/journal/scripture?ref=Joh+16:2&version=NIV").json()["primary"]
        assert niv_no_key["available_inline"] is False
        assert niv_no_key["requires_api_key"] is True
        assert "biblegateway.com/passage/?search=John+16%3A2&version=NIV" in niv_no_key["bible_gateway_url"]
        assert niv_no_key["fallback_passage"]["version"] == "BSB"

        isv_no_key = client.get("/api/journal/scripture?ref=Joh+16:2&version=ISV").json()["primary"]
        assert "version=ISV" in isv_no_key["bible_gateway_url"]

        # 5. With API_BIBLE_KEY and ESV_API_KEY configured, NIV and ESV load directly inline
        monkeypatch.setenv("API_BIBLE_KEY", "test-api-bible-key")
        monkeypatch.setenv("ESV_API_KEY", "test-esv-key")
        get_settings.cache_clear()
        scr_mod._PASSAGE_CACHE.clear()
        scr_mod._API_BIBLE_MAP_CACHE = None

        niv_live = client.get("/api/journal/scripture?ref=Joh+16:2&version=NIV").json()["primary"]
        assert niv_live["available_inline"] is True
        assert niv_live["provider"] == "api-bible"
        assert "NIV" in niv_live["verses"][0]["text"]

        esv_live = client.get("/api/journal/scripture?ref=Joh+16:2&version=ESV").json()["primary"]
        assert esv_live["available_inline"] is True
        assert esv_live["provider"] == "esv-api"
        assert "ESV" in esv_live["verses"][0]["text"]


def test_v029_mysword_bbl_and_dct_upload_local_folder_isolation_and_lookup(isolated_env: Path, monkeypatch) -> None:
    import sqlite3
    from app.config import get_settings
    from app.services import scripture as scr_mod

    base_dir = isolated_env.parent
    mod_dir = base_dir / "bible_modules"
    monkeypatch.setenv("BIBLE_MODULES_DIR", str(mod_dir))
    get_settings.cache_clear()
    scr_mod._PASSAGE_CACHE.clear()

    def _build_mysword_bbl_bytes(abbr: str, title: str, verses_rows: list[tuple[int, int, int, str]]) -> bytes:
        p = base_dir / f"tmp_{abbr}.bbl.mybible"
        if p.exists():
            p.unlink()
        conn = sqlite3.connect(str(p))
        conn.execute("CREATE TABLE Details (Abbreviation TEXT, Title TEXT, Description TEXT, Language TEXT, Strong INT)")
        conn.execute("INSERT INTO Details VALUES (?, ?, ?, 'eng', 1)", (abbr, title, title))
        conn.execute("CREATE TABLE Bible (Book INT, Chapter INT, Verse INT, Scripture TEXT)")
        conn.executemany("INSERT INTO Bible VALUES (?, ?, ?, ?)", verses_rows)
        conn.commit()
        conn.close()
        data = p.read_bytes()
        p.unlink()
        return data

    def _build_mysword_dct_bytes(abbr: str, title: str, entries: list[tuple[str, str]]) -> bytes:
        p = base_dir / f"tmp_{abbr}.dct.mybible"
        if p.exists():
            p.unlink()
        conn = sqlite3.connect(str(p))
        conn.execute("CREATE TABLE Details (Abbreviation TEXT, Title TEXT, Description TEXT, Language TEXT)")
        conn.execute("INSERT INTO Details VALUES (?, ?, ?, 'eng')", (abbr, title, title))
        conn.execute("CREATE TABLE Dictionary (ID INTEGER PRIMARY KEY, Word TEXT, Data TEXT)")
        conn.executemany("INSERT INTO Dictionary (Word, Data) VALUES (?, ?)", entries)
        conn.commit()
        conn.close()
        data = p.read_bytes()
        p.unlink()
        return data

    niv_bytes = _build_mysword_bbl_bytes(
        "NIV",
        "New International Version (Personal)",
        [
            (18, 33, 4, "The Spirit of God<WH0430> has made me;<RF>Hebrew ruach</Rf> the breath of the Almighty gives me life."),
            (18, 26, 13, "By his breath the skies became fair; his hand pierced the gliding serpent."),
            (43, 14, 12, "<FR>Very truly I tell you, whoever believes<WG4100> in me will do the works I have been doing.<Fr>"),
        ],
    )
    strongs_bytes = _build_mysword_dct_bytes(
        "STRONGS",
        "Strong's Hebrew and Greek Dictionary",
        [
            ("G0025", "<p><b>agapao</b>: to love dearly; see <a href='S:G26'>G26</a>.<script>alert(1)</script></p>"),
            ("G0026", "<p><b>agape</b>: unconditional selfless love.</p>"),
            ("H0430", "<p><b>elohim</b>: God, the supreme Creator.</p>"),
            ("Grace", "<p>Unmerited divine favor and empowering presence.</p>"),
        ],
    )

    # Also drop a MyBible-schema Bible and Dictionary directly into BIBLE_MODULES_DIR (local folder mode)
    mod_dir.mkdir(parents=True, exist_ok=True)
    local_bbl = mod_dir / "LSV.bbl.mybible"
    conn = sqlite3.connect(str(local_bbl))
    conn.execute("CREATE TABLE info (name TEXT, value TEXT)")
    conn.executemany("INSERT INTO info VALUES (?, ?)", [("abbreviation", "LSV"), ("description", "Literal Standard Version")])
    conn.execute("CREATE TABLE verses (book_number INT, chapter INT, verse INT, text TEXT)")
    conn.execute("INSERT INTO verses VALUES (18, 33, 4, 'The Spirit of God has made me, and the breath of the Mighty One quickens me.')")
    conn.commit()
    conn.close()

    local_dct = mod_dir / "EASTON.dct.mybible"
    conn = sqlite3.connect(str(local_dct))
    conn.execute("CREATE TABLE info (name TEXT, value TEXT)")
    conn.executemany("INSERT INTO info VALUES (?, ?)", [("abbreviation", "EASTON"), ("description", "Easton Bible Dictionary")])
    conn.execute("CREATE TABLE dictionary (topic TEXT, definition TEXT)")
    conn.execute("INSERT INTO dictionary VALUES ('Shepherd', 'One who tends and guides a flock; emblem of divine care.')")
    conn.commit()
    conn.close()

    app = create_app()
    with TestClient(app) as client:
        html = client.get("/").text
        assert 'id="mysword-modules-list"' in html
        assert 'id="btn-mysword-refresh"' in html
        assert 'data-scripture-tab="dictionary"' in html

        # Register User A and upload private NIV .bbl and STRONGS .dct modules
        user_a = _register_user(client, "mysword_a@example.com", "Scholar A")
        headers_a = {"X-CSRF-Token": user_a["csrf_token"]}

        # Invalid non-SQLite file must be rejected cleanly with 400
        bad = client.post(
            "/api/journal/scripture/modules/upload",
            headers=headers_a,
            files={"file": ("fake.bbl.mybible", b"not a sqlite database at all" * 10, "application/octet-stream")},
        )
        assert bad.status_code == 400

        up_bbl = client.post(
            "/api/journal/scripture/modules/upload",
            headers=headers_a,
            files={"file": ("NIV.bbl.mybible", niv_bytes, "application/octet-stream")},
        )
        assert up_bbl.status_code == 201
        bbl_mod = up_bbl.json()["module"]
        assert bbl_mod["module_type"] == "bible"
        assert bbl_mod["code"] == "NIV"
        assert bbl_mod["has_strongs"] is True
        assert bbl_mod["removable"] is True

        up_dct = client.post(
            "/api/journal/scripture/modules/upload",
            headers=headers_a,
            files={"file": ("Strongs.dct.mybible", strongs_bytes, "application/octet-stream")},
        )
        assert up_dct.status_code == 201
        dct_mod = up_dct.json()["module"]
        assert dct_mod["module_type"] == "dictionary"
        assert dct_mod["code"] == "STRONGS"

        # 1. User A reads NIV offline (< 1ms), footnotes stripped, Strong's extracted
        niv_read = client.get("/api/journal/scripture?ref=Job+33:4&version=NIV&compare_version=LSV")
        assert niv_read.status_code == 200
        niv_data = niv_read.json()
        assert niv_data["primary"]["provider"] == "mysword-local"
        assert niv_data["primary"]["available_inline"] is True
        assert "Hebrew ruach" not in niv_data["primary"]["text"]
        assert "The Spirit of God has made me" in niv_data["primary"]["text"]
        assert "H430" in niv_data["primary"]["strongs"]
        assert niv_data["comparison"]["version"] == "LSV"
        assert niv_data["comparison"]["provider"] == "mysword-local"

        # 2. Dictionary lookup supports Strong's normalization (G25 -> G0025), XSS stripping, and local folder .dct
        d_strong = client.get("/api/journal/scripture/dictionary?q=G25").json()
        assert len(d_strong["entries"]) == 1
        assert d_strong["entries"][0]["word"] == "G0025"
        assert "<script>" not in d_strong["entries"][0]["text"]
        assert "G26" in d_strong["entries"][0]["related_strongs"]

        d_local = client.get("/api/journal/scripture/dictionary?q=shepherd&module=EASTON").json()
        assert len(d_local["entries"]) == 1
        assert d_local["entries"][0]["module_code"] == "EASTON"
        assert "guides a flock" in d_local["entries"][0]["text"]

        # 3. Cannot delete shared local-folder module
        del_local = client.delete("/api/journal/scripture/modules/l:LSV.bbl.mybible", headers=headers_a)
        assert del_local.status_code == 404

        # 4. Tenant isolation: User B must NOT see User A's private NIV or STRONGS, but DOES see local folder LSV/EASTON
        with TestClient(app) as client_b:
            user_b = _register_user(client_b, "mysword_b@example.com", "Scholar B")
            headers_b = {"X-CSRF-Token": user_b["csrf_token"]}
            mods_b = client_b.get("/api/journal/scripture/modules").json()
            codes_b = {m["code"] for m in mods_b["modules"]}
            assert "LSV" in codes_b
            assert "EASTON" in codes_b
            assert "NIV" not in codes_b
            assert "STRONGS" not in codes_b
            # User B cannot delete User A's private module
            del_cross = client_b.delete(f"/api/journal/scripture/modules/{bbl_mod['id']}", headers=headers_b)
            assert del_cross.status_code == 404

        # 5. User A deletes NIV module cleanly; GDPR account erasure purges remaining STRONGS file from disk
        del_ok = client.delete(f"/api/journal/scripture/modules/{bbl_mod['id']}", headers=headers_a)
        assert del_ok.status_code == 200
        assert all(m["id"] != bbl_mod["id"] for m in del_ok.json()["modules"])

        erased = client.delete("/api/auth/account", headers=headers_a)
        assert erased.status_code == 200
        user_dir = mod_dir / "users" / user_a["id"]
        assert not user_dir.exists()


def test_v030_legal_terms_gate_existing_user_reauth_and_google_name_only_oauth(isolated_env: Path, monkeypatch) -> None:
    from urllib.parse import parse_qs, urlsplit
    import httpx
    from app.config import get_settings
    from app.security import create_session_token, get_vault

    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-google-client-id.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-google-client-secret")
    get_settings.cache_clear()

    class _FakeResp:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self._payload = payload

        def json(self):
            return self._payload

    class _FakeGoogleClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url: str, data=None, headers=None):
            if "oauth2.googleapis.com/token" in url:
                return _FakeResp(200, {"access_token": "fake-google-access-token", "token_type": "Bearer"})
            return _FakeResp(404, {})

        async def get(self, url: str, headers=None):
            if "openidconnect.googleapis.com/v1/userinfo" in url:
                # Even if Google returned email/picture, our service must strictly store ONLY full_name
                return _FakeResp(
                    200,
                    {
                        "sub": "google-sub-999888777",
                        "name": "Ama Serwaa",
                        "email": "ama.secret@gmail.com",
                        "picture": "https://lh3.googleusercontent.com/secret-avatar.jpg",
                    },
                )
            return _FakeResp(404, {})

    monkeypatch.setattr(httpx, "AsyncClient", _FakeGoogleClient)

    app = create_app()
    with TestClient(app) as client:
        # 1. Public legal policy endpoint and UI shell elements
        html = client.get("/").text
        assert 'id="legal-consent-modal"' in html
        assert 'id="btn-google-login"' in html
        assert "Continue with Google" in html
        assert "(Full Name Only)" not in html

        legal = client.get("/api/auth/legal").json()
        assert legal["version"] == "2027.1"
        assert [t["id"] for t in legal["tabs"]] == ["terms", "privacy", "ai_data"]
        legal_blob = str(legal)
        assert "&" not in legal_blob
        assert "—" not in legal_blob

        # 2. Newly registered user who has not yet accepted terms is gated with HTTP 451 until agreeing
        new_user = _register_user(client, "newmember@example.com", "New Member", accept_terms=False)
        assert new_user["needs_terms_acceptance"] is True
        assert new_user["terms_accepted_version"] is None
        csrf = new_user["csrf_token"]

        blocked = client.get("/api/journal/stream/summary")
        assert blocked.status_code == 451

        # 3. Simulate an existing pre-policy user with a legacy active cookie (no lg=1 claim) -> forced 401 logout
        legacy_token, _ = create_session_token(new_user["id"], token_version=1, legal_gate_aware=False)
        with TestClient(app) as legacy_client:
            legacy_client.cookies.set("lpj_session", legacy_token)
            reauth = legacy_client.get("/api/auth/me")
            assert reauth.status_code == 401
            assert reauth.headers.get("x-reauth-reason") == "legal_policy_update"

            # User signs back in, sees needs_terms_acceptance=True, accepts, and unlocks workspace
            relogin = legacy_client.post(
                "/api/auth/login",
                json={"email": "newmember@example.com", "password": "StrongPassword2027!"},
            )
            assert relogin.status_code == 200
            relogin_data = relogin.json()
            assert relogin_data["needs_terms_acceptance"] is True
            assert legacy_client.get("/api/journal/stream/summary").status_code == 451

            accepted = legacy_client.post(
                "/api/auth/legal/accept",
                headers={"X-CSRF-Token": relogin_data["csrf_token"]},
                json={"terms_version": "2027.1", "agreed": True},
            )
            assert accepted.status_code == 200
            assert accepted.json()["needs_terms_acceptance"] is False
            assert accepted.json()["terms_accepted_version"] == "2027.1"
            assert legacy_client.get("/api/journal/stream/summary").status_code == 200

        # 4. Google Name-Only OAuth flow: strictly openid + profile (NO email scope), stores ONLY full name
        g_stat = client.get("/api/auth/google/status").json()
        assert g_stat["configured"] is True
        assert g_stat["scopes"] == ["openid", "profile"]
        assert "email" not in g_stat["scopes"]
        assert g_stat["fields"] == ["full_name"]

        with TestClient(app) as g_client:
            start = g_client.get("/api/auth/google/start", follow_redirects=False)
            assert start.status_code == 302
            loc = start.headers["location"]
            parsed_loc = urlsplit(loc)
            qs = parse_qs(parsed_loc.query)
            assert "accounts.google.com" in parsed_loc.netloc
            assert qs["scope"] == ["openid profile"]
            assert "email" not in qs["scope"][0]
            assert qs["code_challenge_method"] == ["S256"]
            oauth_state = qs["state"][0]

            cb = g_client.get(
                f"/api/auth/google/callback?code=fake-auth-code&state={oauth_state}",
                follow_redirects=False,
            )
            assert cb.status_code == 302
            assert cb.headers["location"] == "/?auth=google"

            me_g = g_client.get("/api/auth/me").json()
            assert me_g["full_name"] == "Ama Serwaa"
            assert me_g["auth_provider"] == "google"
            assert me_g["email"] == "Google Account"
            assert me_g["needs_terms_acceptance"] is True
            assert g_client.get("/api/journal/stream/summary").status_code == 451

            # Verify raw DB holds ZERO Google email, ZERO photo URL, and hashed google_sub_hash
            conn = sqlite3.connect(str(isolated_env))
            row = conn.execute(
                "SELECT email_encrypted, google_sub_hash, full_name_encrypted, auth_provider FROM users WHERE id = ?",
                (me_g["id"],),
            ).fetchone()
            conn.close()
            assert row is not None
            raw_db_text = " ".join(str(x) for x in row)
            assert "ama.secret@gmail.com" not in raw_db_text
            assert "lh3.googleusercontent.com" not in raw_db_text
            assert "google-sub-999888777" not in raw_db_text
            assert row[1] == get_vault().blind_index("google:google-sub-999888777")
            assert row[3] == "google"

            # Accept terms for Google user and verify workspace unlocks
            acc_g = g_client.post(
                "/api/auth/legal/accept",
                headers={"X-CSRF-Token": me_g["csrf_token"]},
                json={"terms_version": "2027.1", "agreed": True},
            )
            assert acc_g.status_code == 200
            assert acc_g.json()["needs_terms_acceptance"] is False
            assert g_client.get("/api/journal/stream/summary").status_code == 200

        # 5. Neon Auth Google fallback mode when GOOGLE_CLIENT_ID/SECRET are unset
        import app.routers.auth as auth_router_mod

        monkeypatch.setenv("GOOGLE_CLIENT_ID", "")
        monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "")
        monkeypatch.setenv("NEON_AUTH_BASE_URL", "https://auth.example.neon.tech/neondb/auth")
        monkeypatch.setenv("NEON_AUTH_JWKS_URL", "https://auth.example.neon.tech/neondb/auth/.well-known/jwks.json")
        get_settings.cache_clear()

        neon_stat = client.get("/api/auth/google/status").json()
        assert neon_stat["configured"] is True
        assert neon_stat["mode"] == "neon_auth"
        assert neon_stat["neon_auth_base_url"] == "https://auth.example.neon.tech/neondb/auth"

        async def _fake_verify_neon_jwt(_tok: str):
            return {
                "sub": "neon-google-user-42",
                "name": "Kojo Mensah",
                "email": "kojo.hidden@gmail.com",
                "image": "https://lh3.googleusercontent.com/hidden.png",
            }

        monkeypatch.setattr(auth_router_mod, "verify_neon_jwt", _fake_verify_neon_jwt)
        with TestClient(app) as ng_client:
            ex = ng_client.post(
                "/api/auth/google/neon-exchange",
                json={"token": "x" * 40, "full_name": "Kojo Mensah"},
            )
            assert ex.status_code == 200
            ex_data = ex.json()
            assert ex_data["full_name"] == "Kojo Mensah"
            assert ex_data["auth_provider"] == "google"
            assert ex_data["email"] == "Google Account"
            assert ex_data["needs_terms_acceptance"] is True

            conn = sqlite3.connect(str(isolated_env))
            ng_row = conn.execute(
                "SELECT email_encrypted, google_sub_hash, auth_provider FROM users WHERE id = ?",
                (ex_data["id"],),
            ).fetchone()
            conn.close()
            assert ng_row is not None
            assert "kojo.hidden@gmail.com" not in " ".join(str(x) for x in ng_row)
            assert ng_row[1] == get_vault().blind_index("google:neon-google-user-42")


def test_v031_durable_mysword_catalog_neon_s3_cold_rehydration_and_sha256_integrity(
    isolated_env: Path, monkeypatch
) -> None:
    import shutil
    from app.config import get_settings
    from app.services import mysword as ms_mod

    base_dir = isolated_env.parent
    mod_dir = base_dir / "durable_bible_modules"
    monkeypatch.setenv("BIBLE_MODULES_DIR", str(mod_dir))
    get_settings.cache_clear()
    ms_mod.reset_mysword_runtime_caches()

    # Simulated Neon S3 Object Storage bucket scoped per user_id
    fake_s3: dict[str, dict[str, bytes]] = {}

    async def _fake_put(uid: str, fname: str, content: bytes) -> dict[str, str]:
        fake_s3.setdefault(uid, {})[fname] = bytes(content)
        return {
            "backend": "neon_object_storage",
            "bucket": "uploads",
            "key": f"users/{uid}/bible_modules/{fname}",
            "filename": fname,
        }

    async def _fake_get(uid: str, fname: str) -> bytes | None:
        return fake_s3.get(uid, {}).get(fname)

    async def _fake_list(uid: str) -> list[str]:
        return sorted(fake_s3.get(uid, {}).keys())

    async def _fake_delete(uid: str, fname: str | None = None) -> int:
        bucket = fake_s3.get(uid, {})
        if fname is None:
            n = len(bucket)
            fake_s3.pop(uid, None)
            return n
        return 1 if bucket.pop(fname, None) is not None else 0

    monkeypatch.setattr(ms_mod, "put_user_bible_module", _fake_put)
    monkeypatch.setattr(ms_mod, "get_user_bible_module", _fake_get)
    monkeypatch.setattr(ms_mod, "list_user_bible_module_filenames", _fake_list)
    monkeypatch.setattr(ms_mod, "delete_user_bible_module", _fake_delete)

    def _make_bbl(abbr: str, verse_txt: str) -> bytes:
        p = base_dir / f"build_{abbr}.bbl.mybible"
        if p.exists():
            p.unlink()
        conn = sqlite3.connect(str(p))
        conn.execute("CREATE TABLE Details (Abbreviation TEXT, Title TEXT, Description TEXT, Language TEXT)")
        conn.execute("INSERT INTO Details VALUES (?, ?, ?, 'eng')", (abbr, f"{abbr} Durable Test", abbr))
        conn.execute("CREATE TABLE Bible (Book INT, Chapter INT, Verse INT, Scripture TEXT)")
        conn.execute("INSERT INTO Bible VALUES (18, 33, 4, ?)", (verse_txt,))
        conn.commit()
        conn.close()
        raw = p.read_bytes()
        p.unlink()
        return raw

    def _make_dct(abbr: str, word: str, definition: str) -> bytes:
        p = base_dir / f"build_{abbr}.dct.mybible"
        if p.exists():
            p.unlink()
        conn = sqlite3.connect(str(p))
        conn.execute("CREATE TABLE Details (Abbreviation TEXT, Title TEXT, Description TEXT, Language TEXT)")
        conn.execute("INSERT INTO Details VALUES (?, ?, ?, 'eng')", (abbr, f"{abbr} Dictionary", abbr))
        conn.execute("CREATE TABLE Dictionary (ID INTEGER PRIMARY KEY, Word TEXT, Data TEXT)")
        conn.execute("INSERT INTO Dictionary (Word, Data) VALUES (?, ?)", (word, definition))
        conn.commit()
        conn.close()
        raw = p.read_bytes()
        p.unlink()
        return raw

    nkjv_bytes = _make_bbl("NKJV", "The Spirit of God has made me, and the breath of the Almighty gives me life.")
    vines_bytes = _make_dct("VINES", "Grace", "<p>Favor and loving-kindness freely bestowed.</p>")

    app = create_app()
    with TestClient(app) as client:
        user = _register_user(client, "durable_mod@example.com", "Durable Reader")
        uid = user["id"]
        headers = {"X-CSRF-Token": user["csrf_token"]}

        up1 = client.post(
            "/api/journal/scripture/modules/upload",
            headers=headers,
            files={"file": ("NKJV.bbl.mybible", nkjv_bytes, "application/octet-stream")},
        )
        assert up1.status_code == 201
        mod_bbl = up1.json()["module"]
        assert mod_bbl["storage_backend"] == "neon_object_storage"
        assert len(mod_bbl["sha256_short"]) == 12

        up2 = client.post(
            "/api/journal/scripture/modules/upload",
            headers=headers,
            files={"file": ("VINES.dct.mybible", vines_bytes, "application/octet-stream")},
        )
        assert up2.status_code == 201
        mod_dct = up2.json()["module"]
        assert mod_dct["storage_backend"] == "neon_object_storage"

        # Verify both files landed in simulated Neon S3
        assert "NKJV.bbl.mybible" in fake_s3[uid]
        assert "VINES.dct.mybible" in fake_s3[uid]

        # 1. Simulate a full container redeploy / ephemeral local disk wipe!
        shutil.rmtree(mod_dir / "users", ignore_errors=True)
        assert not (mod_dir / "users" / uid).exists()

        # Catalog listing still sees BOTH modules instantly from DB without downloading
        listed_cold = client.get("/api/journal/scripture/modules").json()
        cold_map = {m["code"]: m for m in listed_cold["modules"]}
        assert set(cold_map.keys()) == {"NKJV", "VINES"}
        assert cold_map["NKJV"]["cached_locally"] is False
        assert cold_map["VINES"]["cached_locally"] is False

        # 2. Reading a verse cold auto-hydrates NKJV from Neon S3, verifies SHA-256, and warms local disk
        verse_res = client.get("/api/journal/scripture?ref=Job+33:4&version=NKJV")
        assert verse_res.status_code == 200
        primary = verse_res.json()["primary"]
        assert primary["provider"] == "mysword-local"
        assert primary["storage_backend"] == "neon_object_storage"
        assert "breath of the Almighty" in primary["text"]
        assert (mod_dir / "users" / uid / "NKJV.bbl.mybible").is_file()

        # 3. Looking up a word cold auto-hydrates VINES.dct.mybible from Neon S3
        dict_res = client.get("/api/journal/scripture/dictionary?q=grace").json()
        assert len(dict_res["entries"]) == 1
        assert dict_res["entries"][0]["module_code"] == "VINES"
        assert "loving-kindness" in dict_res["entries"][0]["text"]
        assert (mod_dir / "users" / uid / "VINES.dct.mybible").is_file()

        # 4. SHA-256 tamper protection: wipe local NKJV and corrupt S3 object -> must refuse tampered file
        (mod_dir / "users" / uid / "NKJV.bbl.mybible").unlink()
        corrupted = bytearray(fake_s3[uid]["NKJV.bbl.mybible"])
        corrupted[-1] ^= 0xFF
        fake_s3[uid]["NKJV.bbl.mybible"] = bytes(corrupted)
        tamper_res = client.get("/api/journal/scripture?ref=Job+33:4&version=NKJV").json()["primary"]
        assert tamper_res["provider"] != "mysword-local"
        assert not (mod_dir / "users" / uid / "NKJV.bbl.mybible").exists()

        # 5. Restore valid bytes, delete NKJV cleanly (removes DB + S3 + local), then GDPR erase purges VINES too
        fake_s3[uid]["NKJV.bbl.mybible"] = nkjv_bytes
        del_res = client.delete(f"/api/journal/scripture/modules/{mod_bbl['id']}", headers=headers)
        assert del_res.status_code == 200
        assert "NKJV.bbl.mybible" not in fake_s3.get(uid, {})

        erase_res = client.delete("/api/auth/account", headers=headers)
        assert erase_res.status_code == 200
        assert uid not in fake_s3
        assert not (mod_dir / "users" / uid).exists()


def test_v032_neon_daily_pause_library_hydration_and_offline_download_endpoint(
    isolated_env: Path, monkeypatch
) -> None:
    from app.config import get_settings
    from app.services import mysword as ms_mod

    base_dir = isolated_env.parent
    mod_dir = base_dir / "v032_bible_modules"
    monkeypatch.setenv("BIBLE_MODULES_DIR", str(mod_dir))
    monkeypatch.setenv("NEON_LIBRARY_BUCKET", "daily-pause")
    monkeypatch.setenv("NEON_BIBLES_PREFIX", "bibles/")
    monkeypatch.setenv("NEON_DICTIONARIES_PREFIX", "dictionary/")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test-access-key")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test-secret-key")
    monkeypatch.setenv("AWS_ENDPOINT_URL_S3", "https://s3.mock.local")
    get_settings.cache_clear()
    ms_mod.reset_mysword_runtime_caches()

    def _make_bbl(abbr: str, verse_txt: str) -> bytes:
        p = base_dir / f"v032_{abbr}.bbl.mybible"
        if p.exists():
            p.unlink()
        conn = sqlite3.connect(str(p))
        conn.execute("CREATE TABLE Details (Abbreviation TEXT, Title TEXT, Description TEXT, Language TEXT)")
        conn.execute("INSERT INTO Details VALUES (?, ?, ?, 'eng')", (abbr, f"{abbr} Library Bible", abbr))
        conn.execute("CREATE TABLE Bible (Book INT, Chapter INT, Verse INT, Scripture TEXT)")
        conn.execute("INSERT INTO Bible VALUES (18, 33, 4, ?)", (verse_txt,))
        conn.commit()
        conn.close()
        raw = p.read_bytes()
        p.unlink()
        return raw

    def _make_dct(abbr: str, word: str, definition: str) -> bytes:
        p = base_dir / f"v032_{abbr}.dct.mybible"
        if p.exists():
            p.unlink()
        conn = sqlite3.connect(str(p))
        conn.execute("CREATE TABLE Details (Abbreviation TEXT, Title TEXT, Description TEXT, Language TEXT)")
        conn.execute("INSERT INTO Details VALUES (?, ?, ?, 'eng')", (abbr, f"{abbr} Lexicon", abbr))
        conn.execute("CREATE TABLE Dictionary (ID INTEGER PRIMARY KEY, Word TEXT, Data TEXT)")
        conn.execute("INSERT INTO Dictionary (Word, Data) VALUES (?, ?)", (word, definition))
        conn.commit()
        conn.close()
        raw = p.read_bytes()
        p.unlink()
        return raw

    isv_bytes = _make_bbl("ISV", "God's Spirit has made me; the breath of the Almighty gives me life.")
    thayer_bytes = _make_dct("THAYER", "G0025", "<p>agapao: to welcome, to entertain, to be fond of, to love dearly.</p>")
    priv_bytes = _make_bbl("PRIV", "Private tenant verse.")

    fake_library: dict[str, tuple[bytes, str]] = {
        "bibles/isv.bbl.mybible": (isv_bytes, "etag-isv-1"),
        "dictionary/thayer.dct.mybible": (thayer_bytes, "etag-thayer-1"),
    }

    async def _fake_list_library(prefix: str, bucket: str | None = None) -> list[dict]:
        rows = []
        for k, (raw, etag) in fake_library.items():
            if k.startswith(prefix):
                rows.append({
                    "key": k,
                    "filename": k.rsplit("/", 1)[-1],
                    "size": len(raw),
                    "etag": etag,
                    "bucket": bucket or "daily-pause",
                })
        return rows

    async def _fake_get_library(key: str, bucket: str | None = None) -> bytes | None:
        item = fake_library.get(key)
        return item[0] if item else None

    fake_priv_s3: dict[str, dict[str, bytes]] = {}

    async def _fake_put_user(uid: str, fname: str, content: bytes) -> dict[str, str]:
        fake_priv_s3.setdefault(uid, {})[fname] = bytes(content)
        return {"backend": "neon_object_storage", "bucket": "uploads", "key": f"users/{uid}/bible_modules/{fname}", "filename": fname}

    async def _fake_get_user(uid: str, fname: str) -> bytes | None:
        return fake_priv_s3.get(uid, {}).get(fname)

    async def _fake_list_user(uid: str) -> list[str]:
        return sorted(fake_priv_s3.get(uid, {}).keys())

    monkeypatch.setattr(ms_mod, "list_library_objects", _fake_list_library)
    monkeypatch.setattr(ms_mod, "get_library_object", _fake_get_library)
    monkeypatch.setattr(ms_mod, "put_user_bible_module", _fake_put_user)
    monkeypatch.setattr(ms_mod, "get_user_bible_module", _fake_get_user)
    monkeypatch.setattr(ms_mod, "list_user_bible_module_filenames", _fake_list_user)

    app = create_app()
    with TestClient(app) as client1, TestClient(app) as client2:
        user1 = _register_user(client1, "lib_reader1@example.com", "Library Reader One")
        user2 = _register_user(client2, "lib_reader2@example.com", "Library Reader Two")
        headers1 = {"X-CSRF-Token": user1["csrf_token"]}

        # 1. CSP allows wasm-unsafe-eval for in-browser sql.js offline SQLite
        home_res = client1.get("/")
        assert "'wasm-unsafe-eval'" in home_res.headers.get("content-security-policy", "")

        # 2. Catalog auto-discovers ISV and THAYER from daily-pause bucket
        mod_list = client1.get("/api/journal/scripture/modules?refresh=true").json()
        by_code = {m["code"]: m for m in mod_list["modules"]}
        assert "ISV" in by_code and "THAYER" in by_code
        assert by_code["ISV"]["scope"] == "library"
        assert by_code["ISV"]["storage_backend"] == "neon_library"
        assert by_code["ISV"]["download_url"] == "/api/journal/scripture/modules/s:isv.bbl.mybible/download"
        assert by_code["THAYER"]["module_type"] == "dictionary"

        # 3. Reading Job 33:4 in ISV hydrates daily-pause/bibles/isv.bbl.mybible lazily with .etag sidecar
        verse_res = client1.get("/api/journal/scripture?ref=Job+33:4&version=ISV")
        assert verse_res.status_code == 200
        primary = verse_res.json()["primary"]
        assert primary["provider"] == "mysword-local"
        assert primary["storage_backend"] == "neon_library"
        assert "breath of the Almighty" in primary["text"]
        assert (mod_dir / "shared" / "isv.bbl.mybible").is_file()
        assert (mod_dir / "shared" / "isv.bbl.mybible.etag").read_text(encoding="utf-8").strip() == "etag-isv-1"

        # 4. Looking up G25 hydrates THAYER dictionary lazily and matches zero-padded G0025
        dct_res = client1.get("/api/journal/scripture/dictionary?q=G25").json()
        assert len(dct_res["entries"]) == 1
        assert dct_res["entries"][0]["module_code"] == "THAYER"
        assert "love dearly" in dct_res["entries"][0]["text"]
        assert (mod_dir / "shared" / "thayer.dct.mybible").is_file()

        # 5. Authenticated offline download endpoint streams real SQLite bytes for shared modules
        dl_res = client1.get("/api/journal/scripture/modules/s:isv.bbl.mybible/download")
        assert dl_res.status_code == 200
        assert dl_res.headers.get("content-type", "").startswith("application/x-sqlite3")
        assert dl_res.content[:16] == b"SQLite format 3\x00"
        assert dl_res.content == isv_bytes

        # 6. Private uploaded modules are strictly tenant-isolated on the download endpoint
        up_priv = client1.post(
            "/api/journal/scripture/modules/upload",
            headers=headers1,
            files={"file": ("PRIV.bbl.mybible", priv_bytes, "application/octet-stream")},
        )
        assert up_priv.status_code == 201
        priv_id = up_priv.json()["module"]["id"]

        own_dl = client1.get(f"/api/journal/scripture/modules/{priv_id}/download")
        assert own_dl.status_code == 200
        assert own_dl.content[:16] == b"SQLite format 3\x00"

        cross_dl = client2.get(f"/api/journal/scripture/modules/{priv_id}/download")
        assert cross_dl.status_code == 404


def test_v0321_neon_daily_pause_zero_upload_bbl_and_dct_folders(
    isolated_env: Path, monkeypatch
) -> None:
    from app.config import get_settings
    from app.services import mysword as ms_mod

    base_dir = isolated_env.parent
    mod_dir = base_dir / "v0321_bible_modules"
    monkeypatch.setenv("BIBLE_MODULES_DIR", str(mod_dir))
    monkeypatch.setenv("NEON_LIBRARY_BUCKET", "daily-pause")
    monkeypatch.setenv("NEON_BIBLES_PREFIX", "bibles/")
    monkeypatch.setenv("NEON_DICTIONARIES_PREFIX", "dictionary/")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test-access-key")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test-secret-key")
    monkeypatch.setenv("AWS_ENDPOINT_URL_S3", "https://s3.mock.local")
    get_settings.cache_clear()
    ms_mod.reset_mysword_runtime_caches()

    # Build plain .bbl and .dct SQLite modules (without .mybible suffix)
    p_bbl = base_dir / "niv.bbl"
    conn = sqlite3.connect(str(p_bbl))
    conn.execute("CREATE TABLE Details (Abbreviation TEXT, Title TEXT, Description TEXT, Language TEXT)")
    conn.execute("INSERT INTO Details VALUES ('NIV', 'New International Version', 'NIV', 'eng')")
    conn.execute("CREATE TABLE Bible (Book INT, Chapter INT, Verse INT, Scripture TEXT)")
    conn.execute("INSERT INTO Bible VALUES (43, 16, 2, 'They will put you out of the synagogue.')")
    conn.commit()
    conn.close()
    niv_bytes = p_bbl.read_bytes()
    p_bbl.unlink()

    p_dct = base_dir / "easton.dct"
    conn = sqlite3.connect(str(p_dct))
    conn.execute("CREATE TABLE Details (Abbreviation TEXT, Title TEXT, Description TEXT, Language TEXT)")
    conn.execute("INSERT INTO Details VALUES ('EASTON', 'Easton Bible Dictionary', 'Easton', 'eng')")
    conn.execute("CREATE TABLE Dictionary (ID INTEGER PRIMARY KEY, Word TEXT, Data TEXT)")
    conn.execute("INSERT INTO Dictionary (Word, Data) VALUES ('Peace', '<p>Quietness and rest in God.</p>')")
    conn.commit()
    conn.close()
    easton_bytes = p_dct.read_bytes()
    p_dct.unlink()

    fake_library = {
        "bibles/niv.bbl": (niv_bytes, "etag-niv"),
        "dictionary/easton.dct": (easton_bytes, "etag-easton"),
    }

    async def _fake_list_library(prefix: str, bucket: str | None = None) -> list[dict]:
        return [
            {
                "key": k,
                "filename": k.rsplit("/", 1)[-1],
                "size": len(raw),
                "etag": etag,
                "bucket": bucket or "daily-pause",
            }
            for k, (raw, etag) in fake_library.items()
            if k.startswith(prefix)
        ]

    async def _fake_get_library(key: str, bucket: str | None = None) -> bytes | None:
        item = fake_library.get(key)
        return item[0] if item else None

    monkeypatch.setattr(ms_mod, "list_library_objects", _fake_list_library)
    monkeypatch.setattr(ms_mod, "get_library_object", _fake_get_library)

    app = create_app()
    with TestClient(app) as client:
        _register_user(client, "zeroupload@example.com", "Zero Upload Reader")

        # 1. Rendered HTML has no individual manual upload input and uses clean, general copy
        html_text = client.get("/").text
        assert "mysword-module-upload" not in html_text
        assert "5. Bible and Dictionary Library" in html_text
        assert ">Sync Library<" in html_text
        assert "daily-pause" not in html_text

        # 2. Auto-discovers plain .bbl in bibles/ and plain .dct in dictionary/ with library_source metadata
        mods_res = client.get("/api/journal/scripture/modules?refresh=true").json()
        assert mods_res["library_source"]["bucket"] == "daily-pause"
        assert mods_res["library_source"]["bibles_prefix"] == "bibles/"
        assert mods_res["library_source"]["dictionaries_prefix"] == "dictionary/"
        by_code = {m["code"]: m for m in mods_res["modules"]}
        assert "NIV" in by_code and by_code["NIV"]["module_type"] == "bible"
        assert "EASTON" in by_code and by_code["EASTON"]["module_type"] == "dictionary"

        # 3. Reads verse from bibles/niv.bbl and word from dictionary/easton.dct with zero user uploads
        v_res = client.get("/api/journal/scripture?ref=John+16:2&version=NIV").json()["primary"]
        assert v_res["provider"] == "mysword-local"
        assert "put you out of the synagogue" in v_res["text"]

        d_res = client.get("/api/journal/scripture/dictionary?q=Peace").json()
        assert len(d_res["entries"]) == 1
        assert d_res["entries"][0]["module_code"] == "EASTON"
        assert "Quietness and rest in God" in d_res["entries"][0]["text"]


def test_v0322_neon_library_diagnostics_root_fallback_and_quoted_s3_env(
    isolated_env: Path, monkeypatch
) -> None:
    from app.config import get_settings
    from app.services import mysword as ms_mod

    base_dir = isolated_env.parent
    mod_dir = base_dir / "v0322_bible_modules"
    monkeypatch.setenv("BIBLE_MODULES_DIR", str(mod_dir))
    monkeypatch.setenv("NEON_LIBRARY_BUCKET", "daily-pause")
    get_settings.cache_clear()
    ms_mod.reset_mysword_runtime_caches()

    app = create_app()
    with TestClient(app) as client:
        _register_user(client, "diag@example.com", "Diag User")

        # 1. When S3 env vars are unset, library_source reports exact missing_env names (never silent)
        res_missing = client.get("/api/journal/scripture/modules?refresh=true").json()
        src_missing = res_missing["library_source"]
        assert src_missing["enabled"] is False
        assert set(src_missing["missing_env"]) == {
            "AWS_ENDPOINT_URL_S3",
            "AWS_ACCESS_KEY_ID",
            "AWS_SECRET_ACCESS_KEY",
        }
        assert "AWS_ENDPOINT_URL_S3" in src_missing["error"]

        # 2. Quoted AWS_ENDPOINT_URL fallback + case-insensitive root-bucket fallback (Bibles/ + Dictionary/)
        monkeypatch.setenv("AWS_ENDPOINT_URL", '"https://s3.mock.local"')
        monkeypatch.setenv("AWS_ACCESS_KEY_ID", "'quoted-key'")
        monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", '"quoted-secret"')
        get_settings.cache_clear()
        ms_mod.reset_mysword_runtime_caches()

        async def _fake_list_diag(prefix: str, bucket: str | None = None):
            if prefix in {"bibles/", "dictionary/"}:
                return [], ""
            # Root scan returns mixed-case folders
            return [
                {"key": "Bibles/kjv.bbl", "filename": "kjv.bbl", "size": 5000, "etag": "e1", "bucket": "daily-pause"},
                {"key": "Dictionary/thayer.dct", "filename": "thayer.dct", "size": 4000, "etag": "e2", "bucket": "daily-pause"},
            ], ""

        monkeypatch.setattr(ms_mod, "list_library_objects_with_diag", _fake_list_diag)

        res_root = client.get("/api/journal/scripture/modules?refresh=true").json()
        assert res_root["library_source"]["enabled"] is True
        assert res_root["library_source"]["error"] == ""
        codes = {m["code"]: m["module_type"] for m in res_root["modules"]}
        assert codes == {"KJV": "bible", "THAYER": "dictionary"}

        # 3. S3 error surfaces clearly and is not cached as an empty healthy state
        async def _fake_list_error(prefix: str, bucket: str | None = None):
            return [], "Neon S3 error (AccessDenied) on bucket 'daily-pause': Access Denied"

        monkeypatch.setattr(ms_mod, "list_library_objects_with_diag", _fake_list_error)
        res_err = client.get("/api/journal/scripture/modules?refresh=true").json()
        assert "AccessDenied" in res_err["library_source"]["error"]

















