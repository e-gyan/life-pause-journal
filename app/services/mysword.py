"""Native MySword (.bbl.mybible and .dct.mybible) offline SQLite reader and tenant-isolated module manager."""

from __future__ import annotations

import asyncio
import html
import re
import shutil
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.config import get_settings

SQLITE_MAGIC = b"SQLite format 3\x00"

# Canonical 66-book USFM -> 1-based MySword book number (Genesis=1 .. Revelation=66)
USFM_TO_BOOK_NUM: dict[str, int] = {
    "GEN": 1, "EXO": 2, "LEV": 3, "NUM": 4, "DEU": 5, "JOS": 6, "JDG": 7, "RUT": 8,
    "1SA": 9, "2SA": 10, "1KI": 11, "2KI": 12, "1CH": 13, "2CH": 14, "EZR": 15, "NEH": 16,
    "EST": 17, "JOB": 18, "PSA": 19, "PRO": 20, "ECC": 21, "SNG": 22, "ISA": 23, "JER": 24,
    "LAM": 25, "EZK": 26, "DAN": 27, "HOS": 28, "JOL": 29, "AMO": 30, "OBA": 31, "JON": 32,
    "MIC": 33, "NAM": 34, "HAB": 35, "ZEP": 36, "HAG": 37, "ZEC": 38, "MAL": 39,
    "MAT": 40, "MRK": 41, "LUK": 42, "JHN": 43, "ACT": 44, "ROM": 45, "1CO": 46, "2CO": 47,
    "GAL": 48, "EPH": 49, "PHP": 50, "COL": 51, "1TH": 52, "2TH": 53, "1TI": 54, "2TI": 55,
    "TIT": 56, "PHM": 57, "HEB": 58, "JAS": 59, "1PE": 60, "2PE": 61, "1JN": 62, "2JN": 63,
    "3JN": 64, "JUD": 65, "REV": 66,
}

# Standard MyBible book numbering (10..730) fallback when a 'books' table is absent
USFM_TO_MYBIBLE_NUM: dict[str, int] = {
    "GEN": 10, "EXO": 20, "LEV": 30, "NUM": 40, "DEU": 50, "JOS": 60, "JDG": 70, "RUT": 80,
    "1SA": 90, "2SA": 100, "1KI": 110, "2KI": 120, "1CH": 130, "2CH": 140, "EZR": 150, "NEH": 160,
    "EST": 190, "JOB": 220, "PSA": 230, "PRO": 240, "ECC": 250, "SNG": 260, "ISA": 290, "JER": 300,
    "LAM": 310, "EZK": 330, "DAN": 340, "HOS": 350, "JOL": 360, "AMO": 370, "OBA": 380, "JON": 390,
    "MIC": 400, "NAM": 410, "HAB": 420, "ZEP": 430, "HAG": 440, "ZEC": 450, "MAL": 460,
    "MAT": 470, "MRK": 480, "LUK": 490, "JHN": 500, "ACT": 510, "ROM": 520, "1CO": 530, "2CO": 540,
    "GAL": 550, "EPH": 560, "PHP": 570, "COL": 580, "1TH": 590, "2TH": 600, "1TI": 610, "2TI": 620,
    "TIT": 630, "PHM": 640, "HEB": 650, "JAS": 660, "1PE": 670, "2PE": 680, "1JN": 690, "2JN": 700,
    "3JN": 710, "JUD": 720, "REV": 730,
}

_SAFE_ID_RE = re.compile(r"[^A-Za-z0-9_-]+")
_SAFE_SLUG_RE = re.compile(r"[^A-Za-z0-9._-]+")
_STRONGS_TAG_RE = re.compile(r"<W([GH])0*(\d{1,5})>", re.IGNORECASE)
_STRONGS_HREF_RE = re.compile(r'href=["\']?S:([GH])0*(\d{1,5})["\']?', re.IGNORECASE)
_STRONGS_S_TAG_RE = re.compile(r"<S>0*(\d{1,5})</S>", re.IGNORECASE)
_STRONGS_TOKEN_RE = re.compile(r"\b([GH])0*(\d{1,5})\b", re.IGNORECASE)


@dataclass
class MySwordModuleInfo:
    module_id: str
    module_type: str  # "bible" | "dictionary"
    code: str
    name: str
    description: str
    language: str
    scope: str  # "private" | "local"
    removable: bool
    filename: str
    file_path: Path
    size_kb: int
    entry_count: int
    has_strongs: bool
    table_name: str
    columns: dict[str, str]

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "id": self.module_id,
            "module_type": self.module_type,
            "code": self.code,
            "name": self.name,
            "description": self.description,
            "language": self.language,
            "scope": self.scope,
            "removable": self.removable,
            "filename": self.filename,
            "size_kb": self.size_kb,
            "entry_count": self.entry_count,
            "has_strongs": self.has_strongs,
        }


def _safe_user_segment(user_id: str) -> str:
    cleaned = _SAFE_ID_RE.sub("", str(user_id or ""))
    if not cleaned:
        raise ValueError("Invalid user identifier.")
    return cleaned[:80]


def _user_modules_dir(user_id: str) -> Path:
    settings = get_settings()
    base = settings.bible_modules_dir.resolve()
    target = (base / "users" / _safe_user_segment(user_id)).resolve()
    if not target.is_relative_to(base):
        raise ValueError("Invalid module directory path.")
    return target


def _open_readonly_sqlite(path: Path) -> sqlite3.Connection:
    uri = f"file:{path.as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=2.0)
    conn.row_factory = sqlite3.Row
    return conn


def _read_metadata(conn: sqlite3.Connection, tables_lower: dict[str, str], fallback_stem: str) -> dict[str, Any]:
    abbr = ""
    title = ""
    desc = ""
    lang = "eng"
    has_strongs = False

    if "details" in tables_lower:
        tname = tables_lower["details"]
        try:
            row = conn.execute(f'SELECT * FROM "{tname}" LIMIT 1').fetchone()
            if row is not None:
                rmap = {k.lower(): row[k] for k in row.keys()}
                abbr = str(rmap.get("abbreviation") or "").strip()
                title = str(rmap.get("title") or rmap.get("description") or "").strip()
                desc = str(rmap.get("description") or rmap.get("comments") or "").strip()
                lang = str(rmap.get("language") or "eng").strip() or "eng"
                has_strongs = bool(rmap.get("strong") or rmap.get("strongs"))
        except sqlite3.Error:
            pass
    elif "info" in tables_lower:
        tname = tables_lower["info"]
        try:
            rows = conn.execute(f'SELECT * FROM "{tname}"').fetchall()
            imap: dict[str, str] = {}
            for r in rows:
                if len(r) >= 2:
                    imap[str(r[0] or "").strip().lower()] = str(r[1] or "").strip()
            abbr = imap.get("abbreviation") or imap.get("short_name") or ""
            title = imap.get("description") or imap.get("title") or imap.get("detailed_info") or ""
            desc = imap.get("detailed_info") or imap.get("description") or ""
            lang = imap.get("language") or "eng"
            has_strongs = imap.get("strong_numbers", "").lower() in {"true", "1", "yes"}
        except sqlite3.Error:
            pass

    clean_stem = re.sub(r"\.(bbl|dct)\.mybible$", "", fallback_stem, flags=re.IGNORECASE)
    clean_stem = re.sub(r"\.(mybible|sqlite3?|db)$", "", clean_stem, flags=re.IGNORECASE)
    code = re.sub(r"[^A-Za-z0-9_-]", "", (abbr or clean_stem)).upper()[:16] or "MOD"
    name = _strip_tags_brief(title) or code
    description = _strip_tags_brief(desc)[:240]
    return {
        "code": code,
        "name": name[:80],
        "description": description,
        "language": lang[:12],
        "has_strongs": has_strongs,
    }


def _strip_tags_brief(raw: str) -> str:
    txt = re.sub(r"<[^>]+>", " ", str(raw or ""))
    return re.sub(r"\s+", " ", html.unescape(txt)).strip()


def _detect_schema(conn: sqlite3.Connection, tables_lower: dict[str, str], filename_hint: str) -> tuple[str, str, dict[str, str]] | None:
    """Detect whether a SQLite module is a MySword Bible (.bbl) or Dictionary (.dct) and map columns."""
    hint_low = filename_hint.lower()

    def _cols(tname: str) -> dict[str, str]:
        rows = conn.execute(f'PRAGMA table_info("{tname}")').fetchall()
        return {str(r[1]).lower(): str(r[1]) for r in rows}

    # 1. Check Bible tables (MySword 'Bible' or MyBible 'verses')
    bible_candidates = [tables_lower[k] for k in ("bible", "verses", "scripture") if k in tables_lower]
    for tname in bible_candidates:
        cols = _cols(tname)
        book_col = cols.get("book") or cols.get("book_number") or cols.get("book_id")
        chap_col = cols.get("chapter") or cols.get("chap")
        verse_col = cols.get("verse") or cols.get("vs")
        text_col = cols.get("scripture") or cols.get("text") or cols.get("verse_text")
        if book_col and chap_col and verse_col and text_col:
            return (
                "bible",
                tname,
                {"book": book_col, "chapter": chap_col, "verse": verse_col, "text": text_col},
            )

    # 2. Check Dictionary tables (MySword 'Dictionary' / 'Word' / 'Topics')
    dict_candidates = [tables_lower[k] for k in ("dictionary", "lexicon", "words", "word", "topics") if k in tables_lower]
    if not dict_candidates and ".dct" in hint_low:
        dict_candidates = [v for k, v in tables_lower.items() if k not in {"details", "info", "sqlite_sequence"}]

    for tname in dict_candidates:
        cols = _cols(tname)
        word_col = cols.get("word") or cols.get("topic") or cols.get("term") or cols.get("headword") or cols.get("key") or cols.get("strong")
        def_col = cols.get("data") or cols.get("definition") or cols.get("content") or cols.get("text") or cols.get("description") or cols.get("body")
        if word_col and def_col:
            return (
                "dictionary",
                tname,
                {"word": word_col, "definition": def_col},
            )

    return None


def inspect_mysword_file(path: Path, *, scope: str, removable: bool) -> MySwordModuleInfo | None:
    """Validate and inspect a .bbl.mybible or .dct.mybible SQLite file in read-only mode."""
    try:
        if not path.is_file() or path.stat().st_size < 100:
            return None
        with path.open("rb") as fh:
            if fh.read(16) != SQLITE_MAGIC:
                return None

        conn = _open_readonly_sqlite(path)
        try:
            tbl_rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            tables_lower = {str(r[0]).lower(): str(r[0]) for r in tbl_rows if r[0]}
            detected = _detect_schema(conn, tables_lower, path.name)
            if detected is None:
                return None
            mod_type, table_name, cols = detected
            count_row = conn.execute(f'SELECT COUNT(*) FROM "{table_name}"').fetchone()
            entry_count = int(count_row[0]) if count_row else 0
            if entry_count <= 0:
                return None

            meta = _read_metadata(conn, tables_lower, path.name)
            has_strongs = bool(meta["has_strongs"])
            if mod_type == "bible" and not has_strongs:
                sample = conn.execute(f'SELECT "{cols["text"]}" FROM "{table_name}" LIMIT 10').fetchall()
                joined = " ".join(str(r[0] or "") for r in sample)
                if _STRONGS_TAG_RE.search(joined) or _STRONGS_HREF_RE.search(joined) or _STRONGS_S_TAG_RE.search(joined):
                    has_strongs = True

            size_kb = max(1, int(round(path.stat().st_size / 1024)))
            prefix = "u" if scope == "private" else "l"
            return MySwordModuleInfo(
                module_id=f"{prefix}:{path.name}",
                module_type=mod_type,
                code=meta["code"],
                name=meta["name"],
                description=meta["description"],
                language=meta["language"],
                scope=scope,
                removable=removable,
                filename=path.name,
                file_path=path,
                size_kb=size_kb,
                entry_count=entry_count,
                has_strongs=has_strongs,
                table_name=table_name,
                columns=cols,
            )
        finally:
            conn.close()
    except (OSError, sqlite3.Error):
        return None


def _scan_dir_sync(directory: Path, *, scope: str, removable: bool) -> list[MySwordModuleInfo]:
    if not directory.is_dir():
        return []
    found: list[MySwordModuleInfo] = []
    for p in sorted(directory.iterdir(), key=lambda x: x.name.lower()):
        if not p.is_file():
            continue
        low = p.name.lower()
        if not (low.endswith(".mybible") or low.endswith(".sqlite3") or low.endswith(".sqlite")):
            continue
        info = inspect_mysword_file(p, scope=scope, removable=removable)
        if info is not None:
            found.append(info)
    return found


def list_mysword_modules_sync(user_id: str | None = None) -> list[MySwordModuleInfo]:
    """List tenant-private uploaded modules first, followed by local BIBLE_MODULES_DIR modules."""
    settings = get_settings()
    modules: list[MySwordModuleInfo] = []
    if user_id:
        try:
            udir = _user_modules_dir(user_id)
            modules.extend(_scan_dir_sync(udir, scope="private", removable=True))
        except ValueError:
            pass
    modules.extend(_scan_dir_sync(settings.bible_modules_dir, scope="local", removable=False))
    return modules


async def list_mysword_modules(user_id: str | None = None) -> list[MySwordModuleInfo]:
    return await asyncio.to_thread(list_mysword_modules_sync, user_id)


def clean_mysword_verse_text(raw_text: str, *, book_num: int = 1) -> tuple[str, list[str]]:
    """Strip MySword formatting, footnotes, and morphology tags while extracting Strong's codes."""
    text = str(raw_text or "")
    strongs: list[str] = []

    for m in _STRONGS_TAG_RE.finditer(text):
        code = f"{m.group(1).upper()}{int(m.group(2))}"
        if code not in strongs:
            strongs.append(code)
    for m in _STRONGS_HREF_RE.finditer(text):
        code = f"{m.group(1).upper()}{int(m.group(2))}"
        if code not in strongs:
            strongs.append(code)
    for m in _STRONGS_S_TAG_RE.finditer(text):
        prefix = "H" if book_num <= 39 else "G"
        code = f"{prefix}{int(m.group(1))}"
        if code not in strongs:
            strongs.append(code)

    # Remove footnotes (<RF>...</Rf>) and embedded section headings (<TS>...</Ts>)
    text = re.sub(r"<RF\b[^>]*>.*?</Rf>", " ", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<TS\d*\b[^>]*>.*?</Ts\d*>", " ", text, flags=re.IGNORECASE | re.DOTALL)
    # Remove Strong's / morphology inline tags
    text = re.sub(r"<W[GHMT][^>]*>", "", text, flags=re.IGNORECASE)
    text = re.sub(r"<S>[^<]*</S>", "", text, flags=re.IGNORECASE)
    # Remove MySword paragraph/red-letter/italic directives and remaining HTML tags
    text = re.sub(r"</?(?:FR|FI|FO|CM|CL|CI|PB|PF\d*|PI\d*|Q)\b[^>]*>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"<br\s*/?>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    text = re.sub(r"\s+([,.;:!?])", r"\1", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text, strongs


def _resolve_book_number_in_db(conn: sqlite3.Connection, usfm_book: str, book_name: str, table_name: str, book_col: str) -> int | None:
    """Resolve canonical book index (1..66) or MyBible book_number inside a specific SQLite module."""
    tables_lower = {
        str(r[0]).lower(): str(r[0])
        for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        if r[0]
    }
    if "books" in tables_lower:
        bt = tables_lower["books"]
        bcols = {str(r[1]).lower(): str(r[1]) for r in conn.execute(f'PRAGMA table_info("{bt}")').fetchall()}
        num_c = bcols.get("book_number") or bcols.get("id") or bcols.get("book")
        long_c = bcols.get("long_name") or bcols.get("name") or bcols.get("title")
        short_c = bcols.get("short_name") or bcols.get("abbreviation")
        if num_c and (long_c or short_c):
            for col in (long_c, short_c):
                if not col:
                    continue
                for target in (book_name, usfm_book):
                    row = conn.execute(
                        f'SELECT "{num_c}" FROM "{bt}" WHERE lower("{col}") = lower(?) LIMIT 1',
                        (target,),
                    ).fetchone()
                    if row is not None:
                        return int(row[0])

    # Default canonical 1..66 vs MyBible 10..730
    std_num = USFM_TO_BOOK_NUM.get(usfm_book.upper())
    if std_num is None:
        return None
    probe = conn.execute(
        f'SELECT 1 FROM "{table_name}" WHERE "{book_col}" = ? LIMIT 1',
        (std_num,),
    ).fetchone()
    if probe is not None:
        return std_num
    mb_num = USFM_TO_MYBIBLE_NUM.get(usfm_book.upper())
    if mb_num is not None:
        probe_mb = conn.execute(
            f'SELECT 1 FROM "{table_name}" WHERE "{book_col}" = ? LIMIT 1',
            (mb_num,),
        ).fetchone()
        if probe_mb is not None:
            return mb_num
    return std_num


def _fetch_bible_verses_sync(
    mod: MySwordModuleInfo,
    usfm_book: str,
    book_name: str,
    chapter: int,
    verses: list[int],
) -> tuple[list[dict[str, Any]], list[str]]:
    conn = _open_readonly_sqlite(mod.file_path)
    try:
        bnum = _resolve_book_number_in_db(conn, usfm_book, book_name, mod.table_name, mod.columns["book"])
        if bnum is None:
            return [], []
        c_book = mod.columns["book"]
        c_chap = mod.columns["chapter"]
        c_verse = mod.columns["verse"]
        c_text = mod.columns["text"]

        if verses:
            placeholders = ",".join("?" for _ in verses)
            rows = conn.execute(
                f'SELECT "{c_verse}", "{c_text}" FROM "{mod.table_name}" '
                f'WHERE "{c_book}" = ? AND "{c_chap}" = ? AND "{c_verse}" IN ({placeholders}) '
                f'ORDER BY "{c_verse}" ASC',
                [bnum, chapter, *verses],
            ).fetchall()
        else:
            rows = conn.execute(
                f'SELECT "{c_verse}", "{c_text}" FROM "{mod.table_name}" '
                f'WHERE "{c_book}" = ? AND "{c_chap}" = ? ORDER BY "{c_verse}" ASC',
                [bnum, chapter],
            ).fetchall()

        std_book_num = USFM_TO_BOOK_NUM.get(usfm_book.upper(), 1)
        verses_out: list[dict[str, Any]] = []
        all_strongs: list[str] = []
        for r in rows:
            vnum = int(r[0])
            clean_txt, v_strongs = clean_mysword_verse_text(str(r[1] or ""), book_num=std_book_num)
            if not clean_txt:
                continue
            for sc in v_strongs:
                if sc not in all_strongs:
                    all_strongs.append(sc)
            verses_out.append({"number": vnum, "text": clean_txt, "strongs": v_strongs})
        return verses_out, all_strongs
    finally:
        conn.close()


async def fetch_mysword_passage(
    *,
    user_id: str | None,
    version_code: str,
    usfm_book: str,
    book_name: str,
    chapter: int,
    verses: list[int],
    canonical_display: str,
    bg_url: str,
) -> dict[str, Any] | None:
    """Query user-private or local MySword .bbl.mybible modules for an instant offline passage."""
    code_up = version_code.strip().upper()
    modules = await list_mysword_modules(user_id)
    target = next((m for m in modules if m.module_type == "bible" and m.code.upper() == code_up), None)
    if target is None:
        return None

    verses_out, strongs = await asyncio.to_thread(
        _fetch_bible_verses_sync, target, usfm_book, book_name, chapter, verses
    )
    if not verses_out:
        return None

    scope_label = "Private MySword Module" if target.scope == "private" else "Local MySword Module"
    return {
        "reference": canonical_display,
        "version": target.code,
        "version_name": target.name,
        "verses": verses_out,
        "strongs": strongs,
        "text": " ".join(f"{v['number']} {v['text']}" for v in verses_out),
        "provider": "mysword-local",
        "module_scope": target.scope,
        "available_inline": True,
        "requires_api_key": False,
        "attribution": f"{target.name} ({target.code}) ; {scope_label} (Offline SQLite).",
        "bible_gateway_url": bg_url,
    }


def sanitize_dictionary_definition(raw_html: str) -> tuple[list[str], str, list[str]]:
    """Convert MySword .dct HTML safely into clean paragraphs, plain text, and related Strong's codes."""
    text = str(raw_html or "")
    # Strip executable/style blocks completely before parsing
    text = re.sub(r"<(script|style|iframe|object|embed)\b[^>]*>.*?</\1>", " ", text, flags=re.IGNORECASE | re.DOTALL)

    related_strongs: list[str] = []
    for regex in (_STRONGS_TAG_RE, _STRONGS_HREF_RE, _STRONGS_TOKEN_RE):
        for m in regex.finditer(text):
            code = f"{m.group(1).upper()}{int(m.group(2))}"
            if code not in related_strongs and len(related_strongs) < 12:
                related_strongs.append(code)

    # Convert structural block breaks into newlines
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"</(?:p|div|li|tr|h[1-6]|dd|dt)>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<li\b[^>]*>", "\n- ", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)

    paragraphs: list[str] = []
    for line in text.splitlines():
        cleaned = re.sub(r"\s+", " ", line).strip()
        if cleaned:
            paragraphs.append(cleaned)

    plain = "\n".join(paragraphs)
    return paragraphs, plain, related_strongs


def _strongs_query_variants(raw_q: str) -> list[str]:
    """Expand Strong's numbers like G25 or H0430 into padded and unpadded lookup keys."""
    m = re.match(r"^\s*([GH])0*(\d{1,5})\s*$", raw_q, flags=re.IGNORECASE)
    if not m:
        return []
    letter = m.group(1).upper()
    num = int(m.group(2))
    candidates = [
        f"{letter}{num}",
        f"{letter}{num:04d}",
        f"{letter}{num:05d}",
        f"{letter}{num:03d}",
    ]
    return list(dict.fromkeys(candidates))


def _search_dictionaries_sync(
    modules: list[MySwordModuleInfo],
    query: str,
    *,
    limit: int = 15,
) -> list[dict[str, Any]]:
    q = str(query or "").strip()
    if not q:
        return []
    strongs_variants = _strongs_query_variants(q)
    results: list[tuple[int, dict[str, Any]]] = []

    for mod in modules:
        c_word = mod.columns["word"]
        c_def = mod.columns["definition"]
        conn = _open_readonly_sqlite(mod.file_path)
        try:
            seen_words: set[str] = set()

            def _add_rows(rows: list[sqlite3.Row], rank: int) -> None:
                for r in rows:
                    word = str(r[0] or "").strip()
                    if not word:
                        continue
                    dedup_key = f"{mod.code}:{word.lower()}"
                    if dedup_key in seen_words:
                        continue
                    seen_words.add(dedup_key)
                    paragraphs, plain, related = sanitize_dictionary_definition(str(r[1] or ""))
                    if not paragraphs:
                        continue
                    results.append(
                        (
                            rank,
                            {
                                "word": word,
                                "module_code": mod.code,
                                "module_name": mod.name,
                                "module_scope": mod.scope,
                                "paragraphs": paragraphs[:24],
                                "text": plain[:4000],
                                "related_strongs": [s for s in related if s.lower() != word.lower()],
                            },
                        )
                    )

            # Tier 0: Exact match (case-insensitive)
            exact_rows = conn.execute(
                f'SELECT "{c_word}", "{c_def}" FROM "{mod.table_name}" WHERE lower("{c_word}") = lower(?) LIMIT 5',
                (q,),
            ).fetchall()
            _add_rows(exact_rows, 0)

            # Tier 1: Strong's zero-padded / unpadded variants (e.g. G25 <-> G0025)
            if strongs_variants:
                placeholders = ",".join("?" for _ in strongs_variants)
                st_rows = conn.execute(
                    f'SELECT "{c_word}", "{c_def}" FROM "{mod.table_name}" '
                    f'WHERE upper("{c_word}") IN ({placeholders}) LIMIT 6',
                    strongs_variants,
                ).fetchall()
                _add_rows(st_rows, 1)

            # Tier 2: Prefix match
            if len(results) < limit:
                pref_rows = conn.execute(
                    f'SELECT "{c_word}", "{c_def}" FROM "{mod.table_name}" '
                    f'WHERE "{c_word}" LIKE ? COLLATE NOCASE ORDER BY length("{c_word}") ASC LIMIT ?',
                    (f"{q}%", limit),
                ).fetchall()
                _add_rows(pref_rows, 2)

            # Tier 3: Substring headword match
            if len(results) < limit and len(q) >= 3:
                sub_rows = conn.execute(
                    f'SELECT "{c_word}", "{c_def}" FROM "{mod.table_name}" '
                    f'WHERE "{c_word}" LIKE ? COLLATE NOCASE ORDER BY length("{c_word}") ASC LIMIT ?',
                    (f"%{q}%", limit),
                ).fetchall()
                _add_rows(sub_rows, 3)
        except sqlite3.Error:
            continue
        finally:
            conn.close()

    results.sort(key=lambda item: (item[0], len(item[1]["word"]), item[1]["word"].lower()))
    return [item[1] for item in results[:limit]]


async def lookup_mysword_dictionary(
    *,
    user_id: str | None,
    query: str,
    module_code: str | None = None,
    limit: int = 15,
) -> dict[str, Any]:
    """Search user-private and local MySword .dct.mybible dictionaries."""
    all_mods = await list_mysword_modules(user_id)
    dicts = [m for m in all_mods if m.module_type == "dictionary"]
    selected = dicts
    if module_code and module_code.strip().upper() not in {"", "ALL"}:
        target_code = module_code.strip().upper()
        selected = [m for m in dicts if m.code.upper() == target_code]

    entries = await asyncio.to_thread(_search_dictionaries_sync, selected, query, limit=max(1, min(30, limit)))
    return {
        "query": query.strip(),
        "entries": entries,
        "dictionaries": [m.to_public_dict() for m in dicts],
    }


def _save_user_module_sync(user_id: str, original_filename: str, payload: bytes) -> MySwordModuleInfo:
    settings = get_settings()
    max_bytes = settings.max_bible_module_mb * 1024 * 1024
    if not payload or len(payload) < 100:
        raise ValueError("Uploaded file is empty or too small to be a MySword SQLite module.")
    if len(payload) > max_bytes:
        raise ValueError(f"Module exceeds the {settings.max_bible_module_mb} MB upload limit.")
    if payload[:16] != SQLITE_MAGIC:
        raise ValueError("File is not a valid SQLite MySword module (.bbl.mybible or .dct.mybible).")

    raw_name = Path(original_filename or "module.mybible").name
    low = raw_name.lower()
    if not (low.endswith(".bbl.mybible") or low.endswith(".dct.mybible") or low.endswith(".mybible") or low.endswith(".sqlite3") or low.endswith(".sqlite")):
        raise ValueError("Unsupported file type. Upload a .bbl.mybible (Bible) or .dct.mybible (Dictionary) file.")

    udir = _user_modules_dir(user_id)
    udir.mkdir(parents=True, exist_ok=True)
    tmp_path = udir / f".upload_{abs(hash((raw_name, len(payload))))}.tmp.mybible"
    tmp_path.write_bytes(payload)

    try:
        inspected = inspect_mysword_file(tmp_path, scope="private", removable=True)
        if inspected is None:
            raise ValueError(
                "Could not find a valid MySword Bible (Bible/verses) or Dictionary (Dictionary) table inside this SQLite file."
            )

        suffix = ".bbl.mybible" if inspected.module_type == "bible" else ".dct.mybible"
        base_stem = re.sub(r"\.(bbl|dct)\.mybible$", "", raw_name, flags=re.IGNORECASE)
        base_stem = re.sub(r"\.(mybible|sqlite3?|db)$", "", base_stem, flags=re.IGNORECASE)
        safe_stem = _SAFE_SLUG_RE.sub("_", base_stem).strip("._-")[:64] or inspected.code.lower()
        final_path = (udir / f"{safe_stem}{suffix}").resolve()
        if not final_path.is_relative_to(udir.resolve()):
            raise ValueError("Invalid target filename.")

        if final_path.exists():
            final_path.unlink()
        tmp_path.replace(final_path)
        final_info = inspect_mysword_file(final_path, scope="private", removable=True)
        if final_info is None:
            raise ValueError("Failed to verify saved MySword module.")
        return final_info
    except Exception:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise


async def save_user_mysword_module(user_id: str, original_filename: str, payload: bytes) -> MySwordModuleInfo:
    return await asyncio.to_thread(_save_user_module_sync, user_id, original_filename, payload)


def _delete_user_module_sync(user_id: str, module_id: str) -> bool:
    if not module_id.startswith("u:"):
        return False
    fname = Path(module_id[2:]).name
    if not fname or fname != module_id[2:]:
        return False
    udir = _user_modules_dir(user_id).resolve()
    target = (udir / fname).resolve()
    if not target.is_relative_to(udir) or not target.is_file():
        return False
    target.unlink()
    return True


async def delete_user_mysword_module(user_id: str, module_id: str) -> bool:
    return await asyncio.to_thread(_delete_user_module_sync, user_id, module_id)


def _delete_all_user_modules_sync(user_id: str) -> None:
    try:
        udir = _user_modules_dir(user_id)
        if udir.is_dir():
            shutil.rmtree(udir, ignore_errors=True)
    except ValueError:
        pass


async def delete_user_mysword_modules(user_id: str) -> None:
    """Purge all private MySword modules for a user on GDPR account erasure."""
    await asyncio.to_thread(_delete_all_user_modules_sync, user_id)
