"""Christian liturgical and festive seasons calendar engine using the exact Gregorian Computus."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any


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
    # Python weekday(): Monday=0 .. Sunday=6
    days_since_sunday = (christmas.weekday() + 1) % 7
    fourth_sunday = christmas - timedelta(days=days_since_sunday if days_since_sunday > 0 else 7)
    return fourth_sunday - timedelta(days=21)


def compute_year_season_windows(year: int) -> dict[str, tuple[date, date]]:
    """Compute exact start and end dates for each Christian festive season in a calendar year."""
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
        "christmas": (date(year, 12, 24), date(year + 1, 1, 5)),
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
    """Resolve which Christian festive season is active on target_date and its active window."""
    d = target_date or date.today()
    year = d.year

    # Early January (Jan 1 to Jan 5) belongs to the 12 Days of Christmas started on Dec 24 of prior year
    if d.month == 1 and d.day <= 5:
        return "christmas", date(year - 1, 12, 24), date(year, 1, 5)

    windows = compute_year_season_windows(year)
    ordered_checks = [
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

    # Remaining weeks between Epiphany and Lent or between Trinity Sunday and Harvest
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
