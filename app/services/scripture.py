"""Multi-version Scripture lookup proxy supporting open translations, API.Bible, ESV API, and Bible Gateway links."""

from __future__ import annotations

import asyncio
import re
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote_plus

import httpx

from app.config import get_settings
from app.services.mysword import MySwordModuleInfo, fetch_mysword_passage, list_mysword_modules, list_mysword_modules_sync

# Complete 66-book Bible canonical table: (Canonical Name, USFM 3-letter code, aliases)
_BOOK_DEFS: list[tuple[str, str, tuple[str, ...]]] = [
    ("Genesis", "GEN", ("genesis", "gen", "ge", "gn")),
    ("Exodus", "EXO", ("exodus", "exod", "ex", "exo")),
    ("Leviticus", "LEV", ("leviticus", "lev", "le", "lv")),
    ("Numbers", "NUM", ("numbers", "num", "nu", "nm", "nb")),
    ("Deuteronomy", "DEU", ("deuteronomy", "deut", "deu", "dt")),
    ("Joshua", "JOS", ("joshua", "josh", "jos", "jsh")),
    ("Judges", "JDG", ("judges", "judg", "jdg", "jg", "jdgs")),
    ("Ruth", "RUT", ("ruth", "rut", "rth", "ru")),
    ("1 Samuel", "1SA", ("1 samuel", "1 sam", "1sa", "1sam", "i samuel", "i sam")),
    ("2 Samuel", "2SA", ("2 samuel", "2 sam", "2sa", "2sam", "ii samuel", "ii sam")),
    ("1 Kings", "1KI", ("1 kings", "1 kgs", "1ki", "1kgs", "i kings", "i kgs")),
    ("2 Kings", "2KI", ("2 kings", "2 kgs", "2ki", "2kgs", "ii kings", "ii kgs")),
    ("1 Chronicles", "1CH", ("1 chronicles", "1 chron", "1 chr", "1ch", "1chr")),
    ("2 Chronicles", "2CH", ("2 chronicles", "2 chron", "2 chr", "2ch", "2chr")),
    ("Ezra", "EZR", ("ezra", "ezr")),
    ("Nehemiah", "NEH", ("nehemiah", "neh", "ne")),
    ("Esther", "EST", ("esther", "esth", "est", "es")),
    ("Job", "JOB", ("job", "jb")),
    ("Psalms", "PSA", ("psalms", "psalm", "psa", "ps", "psm", "pss")),
    ("Proverbs", "PRO", ("proverbs", "proverb", "prov", "pro", "pr", "prv")),
    ("Ecclesiastes", "ECC", ("ecclesiastes", "eccles", "eccl", "ecc", "ec")),
    ("Song of Solomon", "SNG", ("song of solomon", "song of songs", "song", "sng", "sos", "ss")),
    ("Isaiah", "ISA", ("isaiah", "isa", "is")),
    ("Jeremiah", "JER", ("jeremiah", "jer", "je", "jr")),
    ("Lamentations", "LAM", ("lamentations", "lam", "la")),
    ("Ezekiel", "EZK", ("ezekiel", "ezek", "ezk", "eze")),
    ("Daniel", "DAN", ("daniel", "dan", "da", "dn")),
    ("Hosea", "HOS", ("hosea", "hos", "ho")),
    ("Joel", "JOL", ("joel", "jol", "jl")),
    ("Amos", "AMO", ("amos", "amo", "am")),
    ("Obadiah", "OBA", ("obadiah", "obad", "oba", "ob")),
    ("Jonah", "JON", ("jonah", "jon", "jnh")),
    ("Micah", "MIC", ("micah", "mic", "mc")),
    ("Nahum", "NAM", ("nahum", "nah", "nam", "na")),
    ("Habakkuk", "HAB", ("habakkuk", "hab", "hb")),
    ("Zephaniah", "ZEP", ("zephaniah", "zeph", "zep", "zp")),
    ("Haggai", "HAG", ("haggai", "hag", "hg")),
    ("Zechariah", "ZEC", ("zechariah", "zech", "zec", "zc")),
    ("Malachi", "MAL", ("malachi", "mal", "ml")),
    ("Matthew", "MAT", ("matthew", "matt", "mat", "mt")),
    ("Mark", "MRK", ("mark", "mrk", "mk", "mr")),
    ("Luke", "LUK", ("luke", "luk", "lk")),
    ("John", "JHN", ("john", "joh", "jhn", "jn")),
    ("Acts", "ACT", ("acts", "act", "ac")),
    ("Romans", "ROM", ("romans", "rom", "ro", "rm")),
    ("1 Corinthians", "1CO", ("1 corinthians", "1 cor", "1co", "1cor")),
    ("2 Corinthians", "2CO", ("2 corinthians", "2 cor", "2co", "2cor")),
    ("Galatians", "GAL", ("galatians", "gal", "ga")),
    ("Ephesians", "EPH", ("ephesians", "eph", "ep")),
    ("Philippians", "PHP", ("philippians", "phil", "php", "pp")),
    ("Colossians", "COL", ("colossians", "col")),
    ("1 Thessalonians", "1TH", ("1 thessalonians", "1 thess", "1 th", "1th", "1thess")),
    ("2 Thessalonians", "2TH", ("2 thessalonians", "2 thess", "2 th", "2th", "2thess")),
    ("1 Timothy", "1TI", ("1 timothy", "1 tim", "1ti", "1tim")),
    ("2 Timothy", "2TI", ("2 timothy", "2 tim", "2ti", "2tim")),
    ("Titus", "TIT", ("titus", "tit", "ti")),
    ("Philemon", "PHM", ("philemon", "phlm", "phm", "pm")),
    ("Hebrews", "HEB", ("hebrews", "heb", "he")),
    ("James", "JAS", ("james", "jas", "jm")),
    ("1 Peter", "1PE", ("1 peter", "1 pet", "1 pt", "1pe", "1pet")),
    ("2 Peter", "2PE", ("2 peter", "2 pet", "2 pt", "2pe", "2pet")),
    ("1 John", "1JN", ("1 john", "1 joh", "1 jn", "1jn", "1john")),
    ("2 John", "2JN", ("2 john", "2 joh", "2 jn", "2jn", "2john")),
    ("3 John", "3JN", ("3 john", "3 joh", "3 jn", "3jn", "3john")),
    ("Jude", "JUD", ("jude", "jud", "jd")),
    ("Revelation", "REV", ("revelation", "revelations", "rev", "re")),
]

_ALIAS_TO_BOOK: dict[str, tuple[str, str]] = {}
for _canon, _usfm, _aliases in _BOOK_DEFS:
    _ALIAS_TO_BOOK[_canon.lower()] = (_canon, _usfm)
    _ALIAS_TO_BOOK[_usfm.lower()] = (_canon, _usfm)
    for _al in _aliases:
        _ALIAS_TO_BOOK[_al.lower()] = (_canon, _usfm)

# Supported Bible versions catalog (Open inline + Licensed modern translations)
BIBLE_VERSIONS: list[dict[str, Any]] = [
    {"code": "BSB", "name": "Berean Standard Bible", "category": "open", "helloao_id": "BSB", "bible_api_slug": None, "bg_code": "BSB"},
    {"code": "NIV", "name": "New International Version", "category": "licensed", "helloao_id": None, "bible_api_slug": None, "bg_code": "NIV"},
    {"code": "NLT", "name": "New Living Translation", "category": "licensed", "helloao_id": None, "bible_api_slug": None, "bg_code": "NLT"},
    {"code": "NKJV", "name": "New King James Version", "category": "licensed", "helloao_id": None, "bible_api_slug": None, "bg_code": "NKJV"},
    {"code": "ESV", "name": "English Standard Version", "category": "licensed", "helloao_id": None, "bible_api_slug": None, "bg_code": "ESV"},
    {"code": "ISV", "name": "International Standard Version", "category": "licensed", "helloao_id": None, "bible_api_slug": None, "bg_code": "ISV"},
    {"code": "KJV", "name": "King James Version", "category": "open", "helloao_id": "eng_kjv", "bible_api_slug": "kjv", "bg_code": "KJV"},
    {"code": "WEB", "name": "World English Bible", "category": "open", "helloao_id": "ENGWEBP", "bible_api_slug": "web", "bg_code": "WEB"},
    {"code": "ASV", "name": "American Standard Version", "category": "open", "helloao_id": "eng_asv", "bible_api_slug": "asv", "bg_code": "ASV"},
    {"code": "AMP", "name": "Amplified Bible", "category": "licensed", "helloao_id": None, "bible_api_slug": None, "bg_code": "AMP"},
    {"code": "CSB", "name": "Christian Standard Bible", "category": "licensed", "helloao_id": None, "bible_api_slug": None, "bg_code": "CSB"},
    {"code": "GNT", "name": "Good News Translation", "category": "licensed", "helloao_id": None, "bible_api_slug": None, "bg_code": "GNT"},
    {"code": "YLT", "name": "Young's Literal Translation", "category": "open", "helloao_id": None, "bible_api_slug": "ylt", "bg_code": "YLT"},
    {"code": "BBE", "name": "Bible in Basic English", "category": "open", "helloao_id": "eng_bbe", "bible_api_slug": "bbe", "bg_code": "BBE"},
]
_VERSION_BY_CODE: dict[str, dict[str, Any]] = {v["code"]: v for v in BIBLE_VERSIONS}

# Immutable scripture passage cache (24h TTL) and API.Bible version map cache
_PASSAGE_CACHE: dict[tuple[str, str], tuple[float, dict[str, Any]]] = {}
_PASSAGE_CACHE_TTL = 86400.0
_API_BIBLE_MAP_CACHE: tuple[float, dict[str, str]] | None = None

_REF_PARSE_RE = re.compile(
    r"^\s*(?P<book>(?:[1-3]\s*|I{1,3}\s+)?[A-Za-z][A-Za-z\s\.]{1,24}?)\s+"
    r"(?P<chapter>\d{1,3})"
    r"(?::(?P<verses>\d{1,3}(?:[\-–]\d{1,3})?(?:,\s*\d{1,3}(?:[\-–]\d{1,3})?)*))?\s*$"
)


@dataclass
class ParsedScriptureRef:
    book_name: str
    usfm_book: str
    chapter: int
    verses: list[int]  # Empty list means whole chapter
    canonical_display: str
    usfm_passage_id: str


def _expand_verse_spec(spec: str | None) -> list[int]:
    if not spec:
        return []
    out: list[int] = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part or "–" in part:
            lo_s, hi_s = re.split(r"[\-–]", part, maxsplit=1)
            lo = max(1, min(176, int(lo_s.strip())))
            hi = max(lo, min(176, int(hi_s.strip())))
            out.extend(range(lo, min(hi, lo + 50) + 1))
        else:
            out.append(max(1, min(176, int(part))))
    # Preserve order while deduplicating
    return list(dict.fromkeys(out))


def parse_scripture_reference(raw_ref: str) -> ParsedScriptureRef | None:
    """Parse flexible scripture strings such as 'Joh 16:2', '1 Cor 13:4-7', or 'Ps 23' into canonical form."""
    cleaned = re.sub(r"\s+", " ", str(raw_ref or "").strip().strip(".,;:()[]"))
    if not cleaned:
        return None
    m = _REF_PARSE_RE.match(cleaned)
    if not m:
        return None

    raw_book = re.sub(r"\.", "", m.group("book")).strip().lower()
    raw_book = re.sub(r"\s+", " ", raw_book)
    book_hit = _ALIAS_TO_BOOK.get(raw_book)
    if book_hit is None:
        return None

    book_name, usfm_book = book_hit
    chapter = max(1, min(150, int(m.group("chapter"))))
    verses_spec = m.group("verses")
    verses = _expand_verse_spec(verses_spec)

    if verses:
        if len(verses) == 1:
            v_str = str(verses[0])
            usfm_id = f"{usfm_book}.{chapter}.{verses[0]}"
        elif verses == list(range(verses[0], verses[-1] + 1)):
            v_str = f"{verses[0]}-{verses[-1]}"
            usfm_id = f"{usfm_book}.{chapter}.{verses[0]}-{usfm_book}.{chapter}.{verses[-1]}"
        else:
            v_str = ", ".join(str(v) for v in verses)
            usfm_id = f"{usfm_book}.{chapter}.{verses[0]}-{usfm_book}.{chapter}.{verses[-1]}"
        canonical = f"{book_name} {chapter}:{v_str}"
    else:
        canonical = f"{book_name} {chapter}"
        usfm_id = f"{usfm_book}.{chapter}"

    return ParsedScriptureRef(
        book_name=book_name,
        usfm_book=usfm_book,
        chapter=chapter,
        verses=verses,
        canonical_display=canonical,
        usfm_passage_id=usfm_id,
    )


def bible_gateway_url(canonical_ref: str, version_code: str) -> str:
    """Build an official Bible Gateway deep link for any translation."""
    v = _VERSION_BY_CODE.get(version_code.upper(), {"bg_code": version_code.upper() or "NIV"})
    return f"https://www.biblegateway.com/passage/?search={quote_plus(canonical_ref)}&version={quote_plus(v['bg_code'])}"


def list_bible_versions(
    user_id: str | None = None,
    *,
    modules_override: list[MySwordModuleInfo] | None = None,
) -> list[dict[str, Any]]:
    """Return available Bible versions (merging durable offline MySword .bbl modules with built-in catalog)."""
    settings = get_settings()
    has_api_bible = bool(settings.api_bible_key.strip())
    has_esv = bool(settings.esv_api_key.strip())

    mods = modules_override if modules_override is not None else list_mysword_modules_sync(user_id)
    mysword_bibles: dict[str, Any] = {}
    for mod in mods:
        if mod.module_type == "bible" and mod.code.upper() not in mysword_bibles:
            mysword_bibles[mod.code.upper()] = mod

    out: list[dict[str, Any]] = []
    seen_codes: set[str] = set()
    for item in BIBLE_VERSIONS:
        code = item["code"]
        seen_codes.add(code)
        ms = mysword_bibles.get(code)
        inline_ready = (
            ms is not None
            or item["category"] == "open"
            or (code == "ESV" and (has_esv or has_api_bible))
            or (item["category"] == "licensed" and has_api_bible)
        )
        out.append(
            {
                "code": code,
                "name": ms.name if ms is not None else item["name"],
                "category": "mysword" if ms is not None else item["category"],
                "inline_ready": inline_ready,
                "offline_ready": ms is not None,
                "source": "mysword" if ms is not None else item["category"],
                "storage_backend": ms.storage_backend if ms is not None else "",
                "has_strongs": bool(ms.has_strongs) if ms is not None else False,
            }
        )

    for code, ms in mysword_bibles.items():
        if code in seen_codes:
            continue
        out.append(
            {
                "code": ms.code,
                "name": ms.name,
                "category": "mysword",
                "inline_ready": True,
                "offline_ready": True,
                "source": "mysword",
                "storage_backend": ms.storage_backend,
                "has_strongs": bool(ms.has_strongs),
            }
        )
    return out


def _flatten_helloao_content(parts: Any) -> str:
    if isinstance(parts, str):
        return parts
    if not isinstance(parts, list):
        return ""
    buf: list[str] = []
    for item in parts:
        if isinstance(item, str):
            buf.append(item)
        elif isinstance(item, dict):
            if "text" in item and isinstance(item["text"], str):
                buf.append(item["text"])
            elif "lineBreak" in item:
                buf.append(" ")
    return re.sub(r"\s+", " ", " ".join(buf)).strip()


async def _fetch_helloao(parsed: ParsedScriptureRef, version_meta: dict[str, Any]) -> dict[str, Any] | None:
    trans_id = version_meta.get("helloao_id")
    if not trans_id:
        return None
    url = f"https://bible.helloao.org/api/{trans_id}/{parsed.usfm_book}/{parsed.chapter}.json"
    async with httpx.AsyncClient(timeout=9.0) as client:
        res = await client.get(url, headers={"Accept": "application/json"})
        if res.status_code != 200:
            return None
        data = res.json()

    chapter_content = (data.get("chapter") or {}).get("content") or []
    wanted = set(parsed.verses)
    verses_out: list[dict[str, Any]] = []
    for node in chapter_content:
        if not isinstance(node, dict) or node.get("type") != "verse":
            continue
        vnum = int(node.get("number") or 0)
        if not vnum:
            continue
        if wanted and vnum not in wanted:
            continue
        txt = _flatten_helloao_content(node.get("content"))
        if txt:
            verses_out.append({"number": vnum, "text": txt})

    if not verses_out:
        return None

    return {
        "reference": parsed.canonical_display,
        "version": version_meta["code"],
        "version_name": version_meta["name"],
        "verses": verses_out,
        "text": " ".join(f"{v['number']} {v['text']}" for v in verses_out),
        "provider": "helloao",
        "available_inline": True,
        "requires_api_key": False,
        "attribution": f"{version_meta['name']} ({version_meta['code']}) via Free Use Bible API.",
        "bible_gateway_url": bible_gateway_url(parsed.canonical_display, version_meta["code"]),
    }


async def _fetch_bible_api_com(parsed: ParsedScriptureRef, version_meta: dict[str, Any]) -> dict[str, Any] | None:
    slug = version_meta.get("bible_api_slug")
    if not slug:
        return None
    url = f"https://bible-api.com/{quote_plus(parsed.canonical_display)}?translation={quote_plus(slug)}"
    async with httpx.AsyncClient(timeout=9.0) as client:
        res = await client.get(url, headers={"Accept": "application/json"})
        if res.status_code != 200:
            return None
        data = res.json()

    raw_verses = data.get("verses") or []
    verses_out = [
        {"number": int(v.get("verse") or 0), "text": re.sub(r"\s+", " ", str(v.get("text") or "")).strip()}
        for v in raw_verses
        if str(v.get("text") or "").strip()
    ]
    if not verses_out:
        fallback_txt = re.sub(r"\s+", " ", str(data.get("text") or "")).strip()
        if not fallback_txt:
            return None
        verses_out = [{"number": parsed.verses[0] if parsed.verses else 1, "text": fallback_txt}]

    return {
        "reference": parsed.canonical_display,
        "version": version_meta["code"],
        "version_name": version_meta["name"],
        "verses": verses_out,
        "text": " ".join(f"{v['number']} {v['text']}" for v in verses_out),
        "provider": "bible-api",
        "available_inline": True,
        "requires_api_key": False,
        "attribution": f"{version_meta['name']} ({version_meta['code']}) ; Public Domain / Open License.",
        "bible_gateway_url": bible_gateway_url(parsed.canonical_display, version_meta["code"]),
    }


async def _fetch_esv_api(parsed: ParsedScriptureRef, version_meta: dict[str, Any], api_key: str) -> dict[str, Any] | None:
    url = "https://api.esv.org/v3/passage/text/"
    params = {
        "q": parsed.canonical_display,
        "include-headings": "false",
        "include-footnotes": "false",
        "include-verse-numbers": "true",
        "include-short-copyright": "false",
        "include-passage-references": "false",
    }
    async with httpx.AsyncClient(timeout=10.0) as client:
        res = await client.get(url, params=params, headers={"Authorization": f"Token {api_key}"})
        if res.status_code != 200:
            return None
        data = res.json()

    passages = data.get("passages") or []
    raw_txt = re.sub(r"\s+", " ", str(passages[0] if passages else "")).strip()
    if not raw_txt:
        return None

    # Parse [2] ... [3] ... verse markers from ESV response
    chunks = re.split(r"\[(\d+)\]\s*", raw_txt)
    verses_out: list[dict[str, Any]] = []
    if len(chunks) >= 3:
        for i in range(1, len(chunks) - 1, 2):
            vnum = int(chunks[i])
            vtxt = chunks[i + 1].strip()
            if vtxt:
                verses_out.append({"number": vnum, "text": vtxt})
    if not verses_out:
        verses_out = [{"number": parsed.verses[0] if parsed.verses else 1, "text": raw_txt}]

    return {
        "reference": parsed.canonical_display,
        "version": "ESV",
        "version_name": version_meta["name"],
        "verses": verses_out,
        "text": raw_txt,
        "provider": "esv-api",
        "available_inline": True,
        "requires_api_key": False,
        "attribution": "Scripture quotations are from the ESV Bible (Crossway); read-only display.",
        "bible_gateway_url": bible_gateway_url(parsed.canonical_display, "ESV"),
    }


async def _resolve_api_bible_map(api_key: str) -> dict[str, str]:
    global _API_BIBLE_MAP_CACHE
    now = time.monotonic()
    if _API_BIBLE_MAP_CACHE is not None and (now - _API_BIBLE_MAP_CACHE[0]) < 3600.0:
        return _API_BIBLE_MAP_CACHE[1]

    mapping: dict[str, str] = {}
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            res = await client.get(
                "https://api.scripture.api.bible/v1/bibles",
                params={"language": "eng"},
                headers={"api-key": api_key, "Accept": "application/json"},
            )
            if res.status_code == 200:
                for b in (res.json().get("data") or []):
                    abbr = str(b.get("abbreviationLocal") or b.get("abbreviation") or "").strip().upper()
                    bid = str(b.get("id") or "").strip()
                    if abbr and bid and abbr not in mapping:
                        mapping[abbr] = bid
    except Exception:
        pass

    _API_BIBLE_MAP_CACHE = (now, mapping)
    return mapping


async def _fetch_api_bible(parsed: ParsedScriptureRef, version_meta: dict[str, Any], api_key: str) -> dict[str, Any] | None:
    vmap = await _resolve_api_bible_map(api_key)
    bible_id = vmap.get(version_meta["code"].upper())
    if not bible_id:
        return None
    url = f"https://api.scripture.api.bible/v1/bibles/{bible_id}/passages/{parsed.usfm_passage_id}"
    params = {
        "content-type": "text",
        "include-notes": "false",
        "include-titles": "false",
        "include-chapter-numbers": "false",
        "include-verse-numbers": "true",
    }
    async with httpx.AsyncClient(timeout=10.0) as client:
        res = await client.get(url, params=params, headers={"api-key": api_key, "Accept": "application/json"})
        if res.status_code != 200:
            return None
        payload = (res.json().get("data") or {})

    raw_txt = re.sub(r"\s+", " ", str(payload.get("content") or "")).strip()
    if not raw_txt:
        return None

    chunks = re.split(r"\[(\d+)\]\s*", raw_txt)
    verses_out: list[dict[str, Any]] = []
    if len(chunks) >= 3:
        for i in range(1, len(chunks) - 1, 2):
            vnum = int(chunks[i])
            vtxt = chunks[i + 1].strip()
            if vtxt:
                verses_out.append({"number": vnum, "text": vtxt})
    if not verses_out:
        verses_out = [{"number": parsed.verses[0] if parsed.verses else 1, "text": raw_txt}]

    return {
        "reference": parsed.canonical_display,
        "version": version_meta["code"],
        "version_name": version_meta["name"],
        "verses": verses_out,
        "text": raw_txt,
        "provider": "api-bible",
        "available_inline": True,
        "requires_api_key": False,
        "attribution": str(payload.get("copyright") or f"{version_meta['name']} via API.Bible.").strip(),
        "bible_gateway_url": bible_gateway_url(parsed.canonical_display, version_meta["code"]),
    }


async def fetch_scripture_passage(
    raw_ref: str,
    *,
    version: str = "BSB",
    user_id: str | None = None,
    db: Any = None,
) -> dict[str, Any]:
    """Fetch a scripture passage: Priority 0 durable MySword SQLite, then API.Bible/ESV, then open APIs and Bible Gateway."""
    parsed = parse_scripture_reference(raw_ref)
    if parsed is None:
        raise ValueError("Enter a Bible reference with book and chapter, such as John 16:2 or John 16:2-5.")

    ver_code = str(version or "BSB").strip().upper()
    bg_url = bible_gateway_url(parsed.canonical_display, ver_code)

    # 0. Priority 0 (< 1 ms warm; auto-hydrates from Neon Object Storage if cold): Private or local MySword .bbl modules
    mysword_hit = await fetch_mysword_passage(
        user_id=user_id,
        version_code=ver_code,
        usfm_book=parsed.usfm_book,
        book_name=parsed.book_name,
        chapter=parsed.chapter,
        verses=parsed.verses,
        canonical_display=parsed.canonical_display,
        bg_url=bg_url,
        db=db,
    )
    if mysword_hit is not None:
        return mysword_hit

    version_meta = _VERSION_BY_CODE.get(ver_code, _VERSION_BY_CODE["BSB"])
    ver_code = version_meta["code"]

    cache_key = (parsed.canonical_display.lower(), ver_code)
    now = time.monotonic()
    hit = _PASSAGE_CACHE.get(cache_key)
    if hit is not None and (now - hit[0]) < _PASSAGE_CACHE_TTL:
        return dict(hit[1])

    settings = get_settings()
    api_bible_key = settings.api_bible_key.strip()
    esv_api_key = settings.esv_api_key.strip()

    result: dict[str, Any] | None = None

    # 1. Licensed or API.Bible / ESV API lookup when configured
    if ver_code == "ESV" and esv_api_key:
        try:
            result = await _fetch_esv_api(parsed, version_meta, esv_api_key)
        except Exception:
            result = None

    if result is None and api_bible_key:
        try:
            result = await _fetch_api_bible(parsed, version_meta, api_bible_key)
        except Exception:
            result = None

    # 2. Open / Public Domain providers (HelloAO -> bible-api.com)
    if result is None and version_meta["category"] == "open":
        try:
            result = await _fetch_helloao(parsed, version_meta)
        except Exception:
            result = None
        if result is None:
            try:
                result = await _fetch_bible_api_com(parsed, version_meta)
            except Exception:
                result = None

    # 3. Graceful response for licensed versions (NIV, NLT, NKJV, ISV, ESV, AMP, CSB, GNT) when no publisher key is set
    if result is None and version_meta["category"] == "licensed":
        # Also fetch an instant open BSB preview so the reader always has immediate inline text alongside the Bible Gateway link
        bsb_preview = None
        try:
            bsb_preview = await _fetch_helloao(parsed, _VERSION_BY_CODE["BSB"])
        except Exception:
            bsb_preview = None
        if bsb_preview is None:
            try:
                bsb_preview = await _fetch_bible_api_com(parsed, _VERSION_BY_CODE["WEB"])
            except Exception:
                bsb_preview = None

        key_hint = "ESV_API_KEY or API_BIBLE_KEY" if ver_code == "ESV" else "API_BIBLE_KEY"
        return {
            "reference": parsed.canonical_display,
            "version": ver_code,
            "version_name": version_meta["name"],
            "verses": [],
            "text": "",
            "provider": "bible-gateway-link",
            "available_inline": False,
            "requires_api_key": True,
            "message": (
                f"{version_meta['name']} ({ver_code}) is publisher-licensed. "
                f"Tap 'Open on Bible Gateway', upload your private {ver_code} .bbl.mybible module in Studio, or add {key_hint} for inline loading."
            ),
            "attribution": f"{version_meta['name']} ({ver_code}) copyright held by its publisher.",
            "bible_gateway_url": bible_gateway_url(parsed.canonical_display, ver_code),
            "fallback_passage": bsb_preview,
        }

    if result is None:
        return {
            "reference": parsed.canonical_display,
            "version": ver_code,
            "version_name": version_meta["name"],
            "verses": [],
            "text": "",
            "provider": "offline-fallback",
            "available_inline": False,
            "requires_api_key": False,
            "message": f"Unable to reach the Bible service for {parsed.canonical_display} ({ver_code}) right now. Open on Bible Gateway or upload an offline .bbl.mybible module in Studio.",
            "attribution": "",
            "bible_gateway_url": bible_gateway_url(parsed.canonical_display, ver_code),
            "fallback_passage": None,
        }

    if len(_PASSAGE_CACHE) >= 256:
        _PASSAGE_CACHE.clear()
    _PASSAGE_CACHE[cache_key] = (now, result)
    return dict(result)


async def fetch_scripture_with_optional_compare(
    raw_ref: str,
    *,
    version: str = "BSB",
    compare_version: str | None = None,
    user_id: str | None = None,
    db: Any = None,
) -> dict[str, Any]:
    """Fetch primary scripture passage and optional side-by-side comparison version."""
    mods = await list_mysword_modules(user_id, db=db)
    if compare_version and compare_version.strip().upper() != version.strip().upper():
        primary = await fetch_scripture_passage(raw_ref, version=version, user_id=user_id, db=db)
        comparison = await fetch_scripture_passage(raw_ref, version=compare_version, user_id=user_id, db=db)
        return {
            "primary": primary,
            "comparison": comparison,
            "versions": list_bible_versions(user_id=user_id, modules_override=mods),
        }
    primary = await fetch_scripture_passage(raw_ref, version=version, user_id=user_id, db=db)
    return {
        "primary": primary,
        "comparison": None,
        "versions": list_bible_versions(user_id=user_id, modules_override=mods),
    }
