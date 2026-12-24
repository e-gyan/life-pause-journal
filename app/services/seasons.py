"""Christian liturgical and festive seasons calendar engine with AI and liturgical guidance."""

from __future__ import annotations

import asyncio
import re
from datetime import date, timedelta
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.config import get_settings
from app.services.extractor import _clean_card_sentence, _is_google_genai_installed

VALID_MOTIFS = {
    "christmas-star",
    "newyear-fireworks",
    "advent-candles",
    "epiphany-rays",
    "lent-olive",
    "holy-palms",
    "easter-sunrise",
    "pentecost-flame",
    "harvest-wheat",
    "ordinary-vine",
}

HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
MMDD_RE = re.compile(r"^(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$")


class _GeminiSeasonGuideSchema(BaseModel):
    short_label: str = Field(description="Brief 2 to 4 word seasonal badge label; omit '&' and em-dash.")
    description: str = Field(description="Concise 1-sentence meaning of this festive season; omit '&' and em-dash.")
    color_meaning: str = Field(description="Concise 1-sentence explanation of why these three colors match this celebration.")
    celebration_guide: str = Field(description="Practical 1 to 2 sentence guide on how to celebrate and reflect during this season.")
    reflection_prompt: str = Field(description="Warm 1-sentence hero journaling prompt for this season.")
    primary: str = Field(description="Hex color code like #1D6B4F representing the primary festive tone.")
    secondary: str = Field(description="Hex color code like #B83232 representing the complementary tone.")
    accent: str = Field(description="Hex color code like #D8A33B representing the highlight accent.")
    motif: Literal[
        "christmas-star",
        "newyear-fireworks",
        "advent-candles",
        "epiphany-rays",
        "lent-olive",
        "holy-palms",
        "easter-sunrise",
        "pentecost-flame",
        "harvest-wheat",
        "ordinary-vine",
    ] = "christmas-star"
    suggested_start_mmdd: str = Field(default="", description="Typical start date as MM-DD (e.g. 12-31) or empty if movable.")
    suggested_end_mmdd: str = Field(default="", description="Typical end date as MM-DD (e.g. 01-05) or empty if movable.")


def _hex_to_tint(hex_color: str, alpha: float = 0.14) -> str:
    clean = hex_color.strip().lstrip("#")
    if len(clean) != 6:
        return f"rgba(29, 107, 79, {alpha})"
    try:
        r = int(clean[0:2], 16)
        g = int(clean[2:4], 16)
        b = int(clean[4:6], 16)
        return f"rgba({r}, {g}, {b}, {alpha})"
    except ValueError:
        return f"rgba(29, 107, 79, {alpha})"


def _safe_hex(val: str, fallback: str) -> str:
    cleaned = str(val or "").strip()
    return cleaned if HEX_RE.match(cleaned) else fallback


def _safe_mmdd(val: str) -> str:
    cleaned = str(val or "").strip()
    return cleaned if MMDD_RE.match(cleaned) else ""


def gregorian_easter(year: int) -> date:
    """Compute Western (Gregorian) Easter Sunday for any year using Meeus/Jones/Butcher algorithm."""
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return date(year, month, day)


def advent_start(year: int) -> date:
    """Compute the First Sunday of Advent (4th Sunday before Christmas Day)."""
    christmas = date(year, 12, 25)
    days_since_sunday = (christmas.weekday() + 1) % 7
    fourth_sunday = christmas - timedelta(days=days_since_sunday if days_since_sunday > 0 else 7)
    return fourth_sunday - timedelta(days=21)


def compute_year_season_windows(year: int) -> dict[str, tuple[date, date]]:
    """Compute exact start and end dates for each built-in Christian festive season in a calendar year."""
    easter = gregorian_easter(year)
    ash_wed = easter - timedelta(days=46)
    palm_sun = easter - timedelta(days=7)
    holy_sat = easter - timedelta(days=1)
    pentecost = easter + timedelta(days=49)
    trinity = easter + timedelta(days=56)
    adv_start = advent_start(year)
    harvest_start = date(year, 10, 1)
    harvest_end = adv_start - timedelta(days=1)

    return {
        "christmas": (date(year, 12, 24), date(year, 12, 30)),
        "new_year": (date(year, 12, 31), date(year + 1, 1, 5)),
        "epiphany": (date(year, 1, 6), date(year, 1, 19)),
        "lent": (ash_wed, palm_sun - timedelta(days=1)),
        "holy_week": (palm_sun, holy_sat),
        "easter": (easter, pentecost - timedelta(days=1)),
        "pentecost": (pentecost, trinity),
        "harvest_thanksgiving": (harvest_start, harvest_end),
        "advent": (adv_start, date(year, 12, 23)),
        "ordinary_grace": (trinity + timedelta(days=1), harvest_start - timedelta(days=1)),
    }


def resolve_active_season_id(target_date: date | None = None) -> tuple[str, date, date]:
    """Resolve which built-in Christian festive season is active on target_date and its active window."""
    d = target_date or date.today()
    year = d.year

    # Jan 1 to Jan 5 continues the New Year and Watchnight celebration begun Dec 31
    if d.month == 1 and d.day <= 5:
        return "new_year", date(year - 1, 12, 31), date(year, 1, 5)

    windows = compute_year_season_windows(year)
    ordered_checks = [
        "new_year",
        "christmas",
        "advent",
        "holy_week",
        "lent",
        "easter",
        "pentecost",
        "epiphany",
        "harvest_thanksgiving",
    ]
    for sid in ordered_checks:
        start_d, end_d = windows[sid]
        if start_d <= d <= end_d:
            return sid, start_d, end_d

    easter = gregorian_easter(year)
    ash_wed = easter - timedelta(days=46)
    if date(year, 1, 20) <= d < ash_wed:
        return "ordinary_grace", date(year, 1, 20), ash_wed - timedelta(days=1)
    ord_start, ord_end = windows["ordinary_grace"]
    return "ordinary_grace", ord_start, ord_end


def enrich_festive_seasons_catalog(
    raw_seasons: list[dict[str, Any]],
    *,
    as_of: date | None = None,
) -> dict[str, Any]:
    """Attach computed date windows for the current year and 2027 plus today's active season."""
    today = as_of or date.today()
    active_id, active_start, active_end = resolve_active_season_id(today)
    windows_now = compute_year_season_windows(today.year)
    windows_2027 = compute_year_season_windows(2027)

    seasons_out: list[dict[str, Any]] = []
    for item in raw_seasons:
        sid = str(item.get("id", "")).strip()
        w_now = windows_now.get(sid)
        w_27 = windows_2027.get(sid)
        enriched = dict(item)
        enriched["is_builtin"] = True
        enriched["is_active_today"] = sid == active_id
        if w_now:
            enriched["window_current"] = {
                "start": w_now[0].isoformat(),
                "end": w_now[1].isoformat(),
            }
        if w_27:
            enriched["window_2027"] = {
                "start": w_27[0].isoformat(),
                "end": w_27[1].isoformat(),
            }
        seasons_out.append(enriched)

    return {
        "as_of": today.isoformat(),
        "active_season_id": active_id,
        "active_window": {
            "start": active_start.isoformat(),
            "end": active_end.isoformat(),
        },
        "seasons": seasons_out,
    }


_SEASON_KNOWLEDGE_HINTS: list[tuple[tuple[str, ...], dict[str, Any]]] = [
    (
        ("new year", "watchnight", "crossover", "covenant"),
        {
            "short_label": "New Year Celebration",
            "description": "Watchnight gratitude, covenant renewal, and joyful dedication of the new year.",
            "color_meaning": "Midnight navy honors watchnight prayer; champagne gold celebrates hope; teal marks fresh momentum.",
            "celebration_guide": "Review last year's faithfulness, write your core vows for the new year, and celebrate with thanksgiving.",
            "reflection_prompt": "New Year grace; note one blessing you carry forward and one bold commitment for this year.",
            "primary": "#1E3A6D",
            "secondary": "#2A9D8F",
            "accent": "#E0B44C",
            "motif": "newyear-fireworks",
            "suggested_start_mmdd": "12-31",
            "suggested_end_mmdd": "01-05",
        },
    ),
    (
        ("ascension",),
        {
            "short_label": "Ascension Day",
            "description": "Celebration of Christ's Ascension, heavenly perspective, and commissioning.",
            "color_meaning": "Celestial azure reflects the heavens; luminous gold honors royal victory; soft ivory symbolizes peace.",
            "celebration_guide": "Step back for a high-altitude view of your calling and journal how daily work serves a higher purpose.",
            "reflection_prompt": "Ascension perspective; what enduring mission deserves your highest focus this season?",
            "primary": "#265999",
            "secondary": "#D6A02E",
            "accent": "#6FB3E0",
            "motif": "epiphany-rays",
            "suggested_start_mmdd": "05-06",
            "suggested_end_mmdd": "05-15",
        },
    ),
    (
        ("pentecost", "whitsun", "spirit"),
        {
            "short_label": "Pentecost Celebration",
            "description": "Bold spiritual renewal, empowerment, and joyful mission across communities.",
            "color_meaning": "Flame scarlet and ember amber symbolize tongues of fire; dove gold honors peace and inspiration.",
            "celebration_guide": "Capture courageous ideas, encourage others generously, and step boldly into new creative work.",
            "reflection_prompt": "Pentecost energy; what bold idea or act of service is stirring in you today?",
            "primary": "#C83E2B",
            "secondary": "#E68A2E",
            "accent": "#F2C14E",
            "motif": "pentecost-flame",
            "suggested_start_mmdd": "05-16",
            "suggested_end_mmdd": "05-23",
        },
    ),
    (
        ("easter", "resurrection", "pascha"),
        {
            "short_label": "Easter Celebration",
            "description": "Joyful celebration of Resurrection light, triumph, and fresh beginnings.",
            "color_meaning": "Radiant gold honors Resurrection light; lily emerald signifies renewed life; dawn coral marks Easter morning.",
            "celebration_guide": "Celebrate renewal, share joy with family and friends, and record victories and answered prayers.",
            "reflection_prompt": "Easter joy; capture a fresh beginning or breakthrough you are celebrating today.",
            "primary": "#C9931E",
            "secondary": "#2F855A",
            "accent": "#E07A5F",
            "motif": "easter-sunrise",
            "suggested_start_mmdd": "03-28",
            "suggested_end_mmdd": "04-11",
        },
    ),
    (
        ("all saints", "all souls", "saints", "reformation"),
        {
            "short_label": "All Saints Remembrance",
            "description": "Honoring faithful witnesses, spiritual heritage, and enduring legacy.",
            "color_meaning": "Royal gold and deep sapphire honor cloud-of-witnesses heritage; warm ivory represents peace.",
            "celebration_guide": "Write gratitude notes remembering mentors, family, and heroes of faith who shaped your journey.",
            "reflection_prompt": "Heritage and grace; whose wisdom or faithfulness inspires your path today?",
            "primary": "#2C4A7A",
            "secondary": "#C6952E",
            "accent": "#8F5A9E",
            "motif": "advent-candles",
            "suggested_start_mmdd": "11-01",
            "suggested_end_mmdd": "11-02",
        },
    ),
    (
        ("trinity", "transfiguration"),
        {
            "short_label": "Radiant Glory",
            "description": "Contemplation of divine unity, wonder, and luminous beauty.",
            "color_meaning": "Luminous gold and sky cobalt express radiance; emerald honors living harmony.",
            "celebration_guide": "Pause in stillness, notice beauty in creation, and reflect on harmony across your Life Themes.",
            "reflection_prompt": "Quiet wonder; record one moment of beauty or clarity that lifted your spirit today.",
            "primary": "#1E5B88",
            "secondary": "#2B7A5B",
            "accent": "#E2B23C",
            "motif": "epiphany-rays",
            "suggested_start_mmdd": "05-23",
            "suggested_end_mmdd": "05-24",
        },
    ),
    (
        ("palm", "good friday", "passion", "holy"),
        {
            "short_label": "Sacred Remembrance",
            "description": "Reverent devotion, stillness, and reflection on sacrificial love.",
            "color_meaning": "Deep crimson honors sacrifice; solemn violet invites stillness; bronze adds quiet dignity.",
            "celebration_guide": "Create space for unhurried prayer, reading, and sincere gratitude for grace received.",
            "reflection_prompt": "Sacred stillness; reflect on courage, humility, and what matters most today.",
            "primary": "#8C2434",
            "secondary": "#4A2552",
            "accent": "#B88346",
            "motif": "holy-palms",
            "suggested_start_mmdd": "03-21",
            "suggested_end_mmdd": "03-27",
        },
    ),
    (
        ("christmas", "nativity", "boxing day", "yule"),
        {
            "short_label": "Christmas Joy",
            "description": "Warm celebration of the Nativity, generosity, and peace on earth.",
            "color_meaning": "Evergreen symbolizes enduring life; crimson honors love; gold reflects the Star of Bethlehem.",
            "celebration_guide": "Practice cheerful generosity, savor time with loved ones, and journal moments of wonder.",
            "reflection_prompt": "Christmas light; note one act of generosity or moment of joy today.",
            "primary": "#1D6B4F",
            "secondary": "#B83232",
            "accent": "#D8A33B",
            "motif": "christmas-star",
            "suggested_start_mmdd": "12-24",
            "suggested_end_mmdd": "12-30",
        },
    ),
    (
        ("harvest", "thanksgiving", "tabernacles", "sukkot", "firstfruits"),
        {
            "short_label": "Thanksgiving Harvest",
            "description": "Joyful gratitude for provision, fruitful labor, and shared abundance.",
            "color_meaning": "Autumn amber and wheat gold celebrate abundant harvest; olive green honors steady provision.",
            "celebration_guide": "List tangible blessings from your year, thank key supporters, and share abundance with others.",
            "reflection_prompt": "Abundant gratitude; record three blessings or breakthroughs you are thankful for today.",
            "primary": "#C96A22",
            "secondary": "#4E7A48",
            "accent": "#DEA23C",
            "motif": "harvest-wheat",
            "suggested_start_mmdd": "10-01",
            "suggested_end_mmdd": "11-26",
        },
    ),
    (
        ("fast", "lent", "ash", "prayer", "retreat"),
        {
            "short_label": "Season of Focus",
            "description": "Intentional spiritual focus, quiet prayer, and disciplined simplicity.",
            "color_meaning": "Deep violet marks reflection; slate calms visual noise; soft gold sustains quiet hope.",
            "celebration_guide": "Simplify your schedule, protect quiet morning reflection, and note inner breakthroughs.",
            "reflection_prompt": "Focused stillness; what habit or prayer grounded you most clearly today?",
            "primary": "#5A367A",
            "secondary": "#6E657A",
            "accent": "#B5945B",
            "motif": "lent-olive",
            "suggested_start_mmdd": "02-10",
            "suggested_end_mmdd": "03-20",
        },
    ),
    (
        ("birthday", "anniversary", "jubilee", "dedication", "feast"),
        {
            "short_label": "Jubilee Celebration",
            "description": "Personal milestone of thanksgiving, celebration, and renewed vision.",
            "color_meaning": "Celebratory royal plum, festive coral, and champagne gold mark joy and milestone gratitude.",
            "celebration_guide": "Celebrate how far you have come, honor key people in your story, and write a blessing for the next chapter.",
            "reflection_prompt": "Milestone joy; capture what you are celebrating and the vision ahead.",
            "primary": "#7B3F8C",
            "secondary": "#D95D39",
            "accent": "#E6B43C",
            "motif": "newyear-fireworks",
            "suggested_start_mmdd": "",
            "suggested_end_mmdd": "",
        },
    ),
]


def _local_season_guide(name: str, notes: str = "") -> dict[str, Any]:
    low = f"{name} {notes}".lower()
    for keywords, template in _SEASON_KNOWLEDGE_HINTS:
        if any(k in low for k in keywords):
            out = dict(template)
            out["short_label"] = _clean_card_sentence(name.strip()[:28]) or out["short_label"]
            out["colors"] = {
                "primary": out.pop("primary"),
                "secondary": out.pop("secondary"),
                "accent": out.pop("accent"),
            }
            out["colors"]["tint"] = _hex_to_tint(out["colors"]["primary"])
            out["source"] = "knowledge-guide"
            return out

    clean_name = name.strip()[:36] or "Festive Celebration"
    return {
        "short_label": clean_name[:28],
        "description": _clean_card_sentence(
            f"Dedicated celebration of {clean_name} honoring gratitude, renewal, and purposeful living."
        ),
        "color_meaning": "Deep sapphire reflects reverence; emerald celebrates living growth; warm gold marks joyful festivity.",
        "celebration_guide": _clean_card_sentence(
            f"Honor {clean_name} with unhurried thanksgiving, encouraging others, and documenting meaningful memories."
        ),
        "reflection_prompt": _clean_card_sentence(
            f"{clean_name}; record one grace, insight, or joyful moment from today."
        ),
        "colors": {
            "primary": "#265999",
            "secondary": "#2B7A5B",
            "accent": "#D9A441",
            "tint": _hex_to_tint("#265999"),
        },
        "motif": "christmas-star",
        "suggested_start_mmdd": "",
        "suggested_end_mmdd": "",
        "source": "knowledge-guide",
    }


async def guide_festive_season_ai(
    name: str,
    *,
    notes: str = "",
    allow_external_ai: bool = True,
) -> dict[str, Any]:
    """Guide authentic colors, celebration meaning, motif, and reflection prompt for any festive season."""
    local = _local_season_guide(name, notes=notes)
    settings = get_settings()
    provider = settings.ai_provider.strip().lower()
    if (
        not allow_external_ai
        or provider == "local"
        or not settings.is_gemini_enabled()
        or not _is_google_genai_installed()
    ):
        return local

    prompt = (
        f"Festive season or celebration name: {name.strip()}\n"
        f"User context: {notes.strip() or 'Christian and joyful seasonal celebration for a personal and business journal.'}\n\n"
        "Guide authentic colors (3 harmonious hex codes), explain their symbolic meaning, provide a concise celebration guide, "
        "a warm 1-line reflection prompt, the best matching decorative motif, and typical MM-DD dates if fixed. "
        "Keep writing simple, clear, brief, minimalist, and warm; NEVER use '&' or em-dash; use ';' or 'and' instead."
    )

    try:
        from google import genai

        client = genai.Client(api_key=settings.resolved_gemini_api_key())
        interaction = await asyncio.to_thread(
            client.interactions.create,
            model=settings.gemini_model.strip() or "gemini-4-carbon",
            input=prompt,
            store=False,
            timeout=15.0,
            generation_config={"thinking_level": settings.gemini_suggest_thinking_level or "low"},
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": _GeminiSeasonGuideSchema.model_json_schema(),
            },
        )
        raw_out = getattr(interaction, "output_text", None) or ""
        if raw_out:
            parsed = _GeminiSeasonGuideSchema.model_validate_json(raw_out)
            prim = _safe_hex(parsed.primary, local["colors"]["primary"])
            sec = _safe_hex(parsed.secondary, local["colors"]["secondary"])
            acc = _safe_hex(parsed.accent, local["colors"]["accent"])
            motif = parsed.motif if parsed.motif in VALID_MOTIFS else local["motif"]
            return {
                "short_label": _clean_card_sentence(parsed.short_label)[:32] or local["short_label"],
                "description": _clean_card_sentence(parsed.description) or local["description"],
                "color_meaning": _clean_card_sentence(parsed.color_meaning) or local["color_meaning"],
                "celebration_guide": _clean_card_sentence(parsed.celebration_guide) or local["celebration_guide"],
                "reflection_prompt": _clean_card_sentence(parsed.reflection_prompt) or local["reflection_prompt"],
                "colors": {
                    "primary": prim,
                    "secondary": sec,
                    "accent": acc,
                    "tint": _hex_to_tint(prim),
                },
                "motif": motif,
                "suggested_start_mmdd": _safe_mmdd(parsed.suggested_start_mmdd) or local["suggested_start_mmdd"],
                "suggested_end_mmdd": _safe_mmdd(parsed.suggested_end_mmdd) or local["suggested_end_mmdd"],
                "source": f"gemini:{settings.gemini_model.strip() or 'gemini-4-carbon'}",
            }
    except Exception:
        pass

    return local
