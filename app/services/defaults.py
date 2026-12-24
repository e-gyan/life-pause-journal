"""Dynamic loader for user-editable theme and pillar configuration files."""

from __future__ import annotations

import json
from typing import Any

from app.config import get_settings


def load_theme_catalog() -> dict[str, Any]:
    path = get_settings().config_dir / "themes.json"
    return json.loads(path.read_text(encoding="utf-8"))


def load_default_pillars() -> list[dict[str, Any]]:
    path = get_settings().config_dir / "pillars.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get("pillars", [])


def default_privacy_config() -> dict[str, bool]:
    """Default per-user Privacy Vault AI consent and automation settings."""
    return {
        "ai_local_only": False,
        "ai_exclude_private": False,
        "pii_redaction_proxy": True,
        "weekly_auto_review": True,
        "auto_extract_business": False,
    }


def resolve_privacy_config(raw: dict[str, Any] | None) -> dict[str, bool]:
    base = default_privacy_config()
    if isinstance(raw, dict):
        for key in base:
            if key in raw:
                base[key] = bool(raw[key])
    return base


def is_external_ai_allowed(
    privacy_config: dict[str, Any] | None,
    *,
    domain: str = "personal",
    visibility: str = "private",
) -> bool:
    """Enforce user Privacy Vault AI consent controls before any external AI call."""
    cfg = resolve_privacy_config(privacy_config)
    if cfg["ai_local_only"]:
        return False
    if cfg["ai_exclude_private"] and domain == "personal" and visibility == "private":
        return False
    return True


def default_user_studio_config() -> dict[str, Any]:
    catalog = load_theme_catalog()
    default_id = catalog.get("default_theme_id", "sunlit-terracotta")
    themes = catalog.get("themes", [])
    chosen = next((t for t in themes if t["id"] == default_id), themes[0] if themes else {})
    return {
        "theme_id": chosen.get("id", "sunlit-terracotta"),
        "mode": chosen.get("mode", "light"),
        "colors": dict(chosen.get("colors", {})),
        "pattern": chosen.get("pattern", "linen-grain"),
        "banner": chosen.get("banner", "/static/assets/art/sunlit_botanical.jpg"),
        "font_id": "modern-atelier",
        "font_display": chosen.get("font_display", "'Bricolage Grotesque', system-ui, sans-serif"),
        "font_body": chosen.get("font_body", "'DM Sans', system-ui, sans-serif"),
        "density": "comfortable",
        "journal_title": "Life Pause 2027",
        "journal_subtitle": "Daily clarity with business precision.",
        "festive_season": {
            "mode": "auto",
            "manual_season_id": "christmas",
            "apply_colors": True,
            "show_decorations": True,
            "show_prompt": True,
        },
    }
