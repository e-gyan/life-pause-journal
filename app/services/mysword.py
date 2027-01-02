"""3-tier durable MySword (.bbl.mybible and .dct.mybible) engine: DB catalog, Neon S3 persistence, and <1ms warm SQLite cache."""

from __future__ import annotations

import asyncio
import hashlib
import html
import re
import shutil
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import UserScriptureModule, utc_now
from app.services.storage import (
    delete_user_bible_module,
    get_library_object,
    get_user_bible_module,
    list_library_objects,
    list_library_objects_with_diag,
    list_user_bible_module_filenames,
    put_user_bible_module,
)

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

# Per-(scope_owner, filename) async locks prevent duplicate concurrent S3 downloads during cold hydration
_HYDRATION_LOCKS: dict[tuple[str, str], asyncio.Lock] = {}
# Track users whose S3 orphan-reconciliation already ran in this process lifecycle
_RECONCILED_S3_USERS: set[str] = set()
# Cached listing of shared Neon library bucket (daily-pause/bibles/ and daily-pause/dictionary/)
_LIBRARY_CATALOG_CACHE: tuple[float, list[dict[str, Any]]] | None = None
_LIBRARY_CATALOG_TTL = 300.0
_LIBRARY_LAST_ERROR: str = ""
_LIBRARY_LAST_RAW_COUNT: int = 0

_KNOWN_LIBRARY_META: dict[str, tuple[str, str]] = {
    "asv": ("ASV", "American Standard Version"),
    "bbe": ("BBE", "Bible in Basic English"),
    "easyenglish": ("EASYENGLISH", "EasyEnglish Bible"),
    "erv": ("ERV", "English Revised Version"),
    "isv": ("ISV", "International Standard Version"),
    "kjv": ("KJV", "King James Version"),
    "kjvlite": ("KJVLITE", "King James Version Lite"),
    "ylt": ("YLT", "Young's Literal Translation"),
    "bdb-thayer": ("BDB-THAYER", "BDB Hebrew and Thayer Greek Lexicon"),
    "kjc": ("KJC", "King James Concordance and Dictionary"),
    "strong_lite": ("STRONG_LITE", "Strong's Hebrew and Greek Lite"),
    "thayer": ("THAYER", "Thayer's Greek Lexicon"),
}


def _hydration_lock(owner_key: str, filename: str) -> asyncio.Lock:
    key = (owner_key, filename)
    lock = _HYDRATION_LOCKS.get(key)
    if lock is None:
        if len(_HYDRATION_LOCKS) > 512:
            _HYDRATION_LOCKS.clear()
        lock = asyncio.Lock()
        _HYDRATION_LOCKS[key] = lock
    return lock


def reset_mysword_runtime_caches() -> None:
    """Clear in-process S3 reconciliation and shared library listing caches."""
    global _LIBRARY_CATALOG_CACHE, _LIBRARY_LAST_ERROR, _LIBRARY_LAST_RAW_COUNT
    _RECONCILED_S3_USERS.clear()
    _HYDRATION_LOCKS.clear()
    _LIBRARY_CATALOG_CACHE = None
    _LIBRARY_LAST_ERROR = ""
    _LIBRARY_LAST_RAW_COUNT = 0


def get_library_sync_diagnostics() -> dict[str, Any]:
    """Return safe, credential-free diagnostics for the shared Neon daily-pause library."""
    settings = get_settings()
    missing = settings.missing_object_storage_env()
    bucket = settings.neon_library_bucket.strip().strip('"').strip("'")
    enabled = (not missing) and bool(bucket)
    error = _LIBRARY_LAST_ERROR
    if not enabled and not error:
        if missing:
            error = f"Missing server environment variables: {', '.join(missing)}."
        elif not bucket:
            error = "NEON_LIBRARY_BUCKET is not set."
    return {
        "bucket": bucket,
        "bibles_prefix": settings.neon_bibles_prefix,
        "dictionaries_prefix": settings.neon_dictionaries_prefix,
        "enabled": enabled,
        "missing_env": missing,
        "error": error,
        "matched_count": _LIBRARY_LAST_RAW_COUNT,
    }


def _shared_modules_dir() -> Path:
    settings = get_settings()
    target = (settings.bible_modules_dir / "shared").resolve()
    target.mkdir(parents=True, exist_ok=True)
    return target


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
    user_id: str = ""
    storage_backend: str = "local"
    storage_key: str = ""
    etag: str = ""
    sha256: str = ""
    cached_locally: bool = True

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
            "storage_backend": self.storage_backend,
            "cached_locally": self.cached_locally,
            "sha256_short": self.sha256[:12] if self.sha256 else "",
            "download_url": f"/api/journal/scripture/modules/{self.module_id}/download",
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


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _strip_tags_brief(raw: str) -> str:
    txt = re.sub(r"<[^>]+>", " ", str(raw or ""))
    return re.sub(r"\s+", " ", html.unescape(txt)).strip()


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

    clean_stem = re.sub(r"\.(bbl|dct)(\.mybible)?$", "", fallback_stem, flags=re.IGNORECASE)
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


def _detect_schema(conn: sqlite3.Connection, tables_lower: dict[str, str], filename_hint: str) -> tuple[str, str, dict[str, str]] | None:
    """Detect whether a SQLite module is a MySword Bible (.bbl) or Dictionary (.dct) and map columns."""
    hint_low = filename_hint.lower()

    def _cols(tname: str) -> dict[str, str]:
        rows = conn.execute(f'PRAGMA table_info("{tname}")').fetchall()
        return {str(r[1]).lower(): str(r[1]) for r in rows}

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


def inspect_mysword_file(
    path: Path,
    *,
    scope: str,
    removable: bool,
    user_id: str = "",
    storage_backend: str = "local",
    compute_hash: bool = False,
) -> MySwordModuleInfo | None:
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
            prefix = "u" if scope == "private" else ("s" if scope == "library" else "l")
            digest = _sha256_file(path) if compute_hash else ""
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
                user_id=user_id,
                storage_backend=storage_backend,
                sha256=digest,
                cached_locally=True,
            )
        finally:
            conn.close()
    except (OSError, sqlite3.Error):
        return None


def _scan_dir_sync(
    directory: Path,
    *,
    scope: str,
    removable: bool,
    user_id: str = "",
) -> list[MySwordModuleInfo]:
    if not directory.is_dir():
        return []
    found: list[MySwordModuleInfo] = []
    for p in sorted(directory.iterdir(), key=lambda x: x.name.lower()):
        if not p.is_file():
            continue
        low = p.name.lower()
        if not (
            low.endswith(".mybible")
            or low.endswith(".bbl")
            or low.endswith(".dct")
            or low.endswith(".sqlite3")
            or low.endswith(".sqlite")
        ):
            continue
        info = inspect_mysword_file(p, scope=scope, removable=removable, user_id=user_id)
        if info is not None:
            found.append(info)
    return found


def list_mysword_modules_sync(user_id: str | None = None) -> list[MySwordModuleInfo]:
    """List local warm-cached private modules and shared local folder modules synchronously."""
    settings = get_settings()
    modules: list[MySwordModuleInfo] = []
    if user_id:
        try:
            udir = _user_modules_dir(user_id)
            modules.extend(_scan_dir_sync(udir, scope="private", removable=True, user_id=user_id))
        except ValueError:
            pass
    modules.extend(_scan_dir_sync(settings.bible_modules_dir, scope="local", removable=False))
    return modules


def _info_from_db_row(row: UserScriptureModule) -> MySwordModuleInfo:
    udir = _user_modules_dir(row.user_id)
    fpath = (udir / Path(row.filename).name).resolve()
    cached_locally = fpath.is_file()
    if cached_locally:
        live = inspect_mysword_file(
            fpath,
            scope="private",
            removable=True,
            user_id=row.user_id,
            storage_backend=row.storage_backend or "local",
        )
        if live is not None:
            live.sha256 = row.sha256 or live.sha256
            return live

    return MySwordModuleInfo(
        module_id=f"u:{row.filename}",
        module_type=row.module_type,
        code=row.code,
        name=row.name,
        description=row.description or "",
        language=row.language or "eng",
        scope="private",
        removable=True,
        filename=row.filename,
        file_path=fpath,
        size_kb=int(row.size_kb or 1),
        entry_count=int(row.entry_count or 0),
        has_strongs=bool(row.has_strongs),
        table_name="",
        columns={},
        user_id=row.user_id,
        storage_backend=row.storage_backend or "neon_object_storage",
        sha256=row.sha256 or "",
        cached_locally=False,
    )


async def _upsert_catalog_row(db: AsyncSession, info: MySwordModuleInfo, *, storage_key: str) -> None:
    res = await db.execute(
        select(UserScriptureModule).where(
            UserScriptureModule.user_id == info.user_id,
            UserScriptureModule.filename == info.filename,
        )
    )
    existing = res.scalar_one_or_none()
    if existing is None:
        db.add(
            UserScriptureModule(
                user_id=info.user_id,
                module_type=info.module_type,
                code=info.code,
                name=info.name,
                description=info.description,
                language=info.language,
                filename=info.filename,
                storage_key=storage_key,
                storage_backend=info.storage_backend,
                sha256=info.sha256,
                size_kb=info.size_kb,
                entry_count=info.entry_count,
                has_strongs=info.has_strongs,
            )
        )
    else:
        existing.module_type = info.module_type
        existing.code = info.code
        existing.name = info.name
        existing.description = info.description
        existing.language = info.language
        existing.storage_key = storage_key
        existing.storage_backend = info.storage_backend
        existing.sha256 = info.sha256
        existing.size_kb = info.size_kb
        existing.entry_count = info.entry_count
        existing.has_strongs = info.has_strongs
        existing.updated_at = utc_now()
    await db.commit()


def _is_supported_library_filename(filename: str, expected_kind: str | None = None) -> bool:
    low = filename.lower()
    if expected_kind == "bible":
        return low.endswith((".bbl", ".bbl.mybible", ".mybible", ".sqlite3", ".sqlite"))
    if expected_kind == "dictionary":
        return low.endswith((".dct", ".dct.mybible", ".mybible", ".sqlite3", ".sqlite"))
    return low.endswith((".bbl", ".bbl.mybible", ".dct", ".dct.mybible", ".mybible", ".sqlite3", ".sqlite"))


def _classify_root_library_item(item: dict[str, Any]) -> str | None:
    key_low = str(item.get("key") or "").lower()
    fname_low = str(item.get("filename") or "").lower()
    if not _is_supported_library_filename(fname_low):
        return None
    if fname_low.endswith((".dct", ".dct.mybible")) or ".dct." in fname_low:
        return "dictionary"
    if fname_low.endswith((".bbl", ".bbl.mybible")) or ".bbl." in fname_low:
        return "bible"
    if "/dict" in f"/{key_low}" or "dictionary/" in key_low:
        return "dictionary"
    if "/bible" in f"/{key_low}" or "bibles/" in key_low:
        return "bible"
    return None


async def _fetch_prefix_safe(prefix: str, bucket: str) -> tuple[list[dict[str, Any]], str]:
    """Call list_library_objects_with_diag, preserving compatibility with monkeypatched list_library_objects in tests."""
    # If tests patched list_library_objects directly, honor that override
    if list_library_objects.__module__ != "app.services.storage":
        return await list_library_objects(prefix, bucket=bucket), ""
    return await list_library_objects_with_diag(prefix, bucket=bucket)


async def _list_shared_neon_library_modules(*, force_refresh: bool = False) -> list[MySwordModuleInfo]:
    """Discover shared .bbl and .dct files from the configured Neon library bucket (e.g. daily-pause)."""
    global _LIBRARY_CATALOG_CACHE, _LIBRARY_LAST_ERROR, _LIBRARY_LAST_RAW_COUNT
    settings = get_settings()
    bucket = settings.neon_library_bucket.strip().strip('"').strip("'")
    if not settings.is_object_storage_enabled() or not bucket:
        missing = settings.missing_object_storage_env()
        _LIBRARY_LAST_ERROR = (
            f"Missing server environment variables: {', '.join(missing)}."
            if missing
            else "NEON_LIBRARY_BUCKET is not set."
        )
        _LIBRARY_LAST_RAW_COUNT = 0
        return []

    now = time.monotonic()
    if not force_refresh and _LIBRARY_CATALOG_CACHE is not None and (now - _LIBRARY_CATALOG_CACHE[0]) < _LIBRARY_CATALOG_TTL:
        raw_items = _LIBRARY_CATALOG_CACHE[1]
    else:
        (bibles_raw, err_b), (dicts_raw, err_d) = await asyncio.gather(
            _fetch_prefix_safe(settings.neon_bibles_prefix, bucket),
            _fetch_prefix_safe(settings.neon_dictionaries_prefix, bucket),
        )
        errors = [e for e in (err_b, err_d) if e]
        raw_items = []
        for item in bibles_raw:
            if _is_supported_library_filename(item["filename"], "bible"):
                raw_items.append(dict(item, module_type="bible"))
        for item in dicts_raw:
            if _is_supported_library_filename(item["filename"], "dictionary"):
                raw_items.append(dict(item, module_type="dictionary"))

        # Case-insensitive / alternate-folder fallback: scan bucket root if configured prefixes returned nothing
        if not raw_items and not errors:
            root_raw, err_r = await _fetch_prefix_safe("", bucket)
            if err_r:
                errors.append(err_r)
            for item in root_raw:
                kind = _classify_root_library_item(item)
                if kind is not None:
                    raw_items.append(dict(item, module_type=kind))

        _LIBRARY_LAST_ERROR = errors[0] if errors else ""
        _LIBRARY_LAST_RAW_COUNT = len(raw_items)
        if not errors:
            _LIBRARY_CATALOG_CACHE = (now, raw_items)
        else:
            _LIBRARY_CATALOG_CACHE = None

    sdir = _shared_modules_dir()
    out: list[MySwordModuleInfo] = []
    for item in raw_items:
        fname = Path(item["filename"]).name
        fpath = (sdir / fname).resolve()
        etag = str(item.get("etag") or "")
        etag_file = sdir / f"{fname}.etag"
        etag_matches = False
        if fpath.is_file():
            if not etag:
                etag_matches = True
            elif etag_file.is_file():
                try:
                    etag_matches = etag_file.read_text(encoding="utf-8").strip() == etag
                except OSError:
                    etag_matches = False

        if fpath.is_file() and etag_matches:
            warm = await asyncio.to_thread(
                inspect_mysword_file,
                fpath,
                scope="library",
                removable=False,
                storage_backend="neon_library",
            )
            if warm is not None:
                warm.storage_key = item["key"]
                warm.etag = etag
                out.append(warm)
                continue

        stem = re.sub(r"\.(bbl|dct)(\.mybible)?$", "", fname, flags=re.IGNORECASE)
        stem = re.sub(r"\.(mybible|sqlite3?|db)$", "", stem, flags=re.IGNORECASE)
        known = _KNOWN_LIBRARY_META.get(stem.lower())
        if known:
            code, name = known
        else:
            code = re.sub(r"[^A-Za-z0-9_-]", "", stem).upper()[:16] or "MOD"
            name = stem.replace("_", " ").replace("-", " ").title()[:80]
        size_kb = max(1, int(round(int(item.get("size") or 0) / 1024)))
        out.append(
            MySwordModuleInfo(
                module_id=f"s:{fname}",
                module_type=item["module_type"],
                code=code,
                name=name,
                description=f"Shared library module from Neon {settings.neon_library_bucket}",
                language="eng",
                scope="library",
                removable=False,
                filename=fname,
                file_path=fpath,
                size_kb=size_kb,
                entry_count=0,
                has_strongs=False,
                table_name="",
                columns={},
                user_id="",
                storage_backend="neon_library",
                storage_key=item["key"],
                etag=etag,
                cached_locally=False,
            )
        )
    return out


async def ensure_module_hydrated_locally(mod: MySwordModuleInfo) -> MySwordModuleInfo | None:
    """Ensure a private or shared-library SQLite file is warm on local disk, self-hydrating from Neon S3 safely."""
    if mod.scope == "local":
        return mod if mod.file_path.is_file() else None

    if mod.file_path.is_file() and mod.table_name and mod.columns and mod.cached_locally:
        return mod

    if mod.scope == "library":
        lock = _hydration_lock("__library__", mod.filename)
        async with lock:
            sdir = _shared_modules_dir()
            final_path = (sdir / Path(mod.filename).name).resolve()
            etag_file = sdir / f"{Path(mod.filename).name}.etag"
            if final_path.is_file():
                cached_etag = etag_file.read_text(encoding="utf-8").strip() if etag_file.is_file() else ""
                if not mod.etag or cached_etag == mod.etag:
                    inspected = await asyncio.to_thread(
                        inspect_mysword_file,
                        final_path,
                        scope="library",
                        removable=False,
                        storage_backend="neon_library",
                    )
                    if inspected is not None:
                        inspected.storage_key = mod.storage_key
                        inspected.etag = mod.etag
                        return inspected

            settings = get_settings()
            raw = await get_library_object(mod.storage_key, bucket=settings.neon_library_bucket)
            if not raw or len(raw) < 100 or raw[:16] != SQLITE_MAGIC:
                return None

            def _write_shared_atomic() -> MySwordModuleInfo | None:
                sdir.mkdir(parents=True, exist_ok=True)
                if not final_path.is_relative_to(sdir.resolve()):
                    return None
                tmp_path = sdir / f".hydrate_{abs(hash((mod.filename, len(raw))))}.tmp.mybible"
                tmp_path.write_bytes(raw)
                try:
                    if final_path.exists():
                        final_path.unlink()
                    tmp_path.replace(final_path)
                    if mod.etag:
                        etag_file.write_text(mod.etag, encoding="utf-8")
                    inspected = inspect_mysword_file(
                        final_path,
                        scope="library",
                        removable=False,
                        storage_backend="neon_library",
                    )
                    if inspected is not None:
                        inspected.storage_key = mod.storage_key
                        inspected.etag = mod.etag
                    return inspected
                except Exception:
                    if tmp_path.exists():
                        try:
                            tmp_path.unlink()
                        except OSError:
                            pass
                    return None

            return await asyncio.to_thread(_write_shared_atomic)

    lock = _hydration_lock(mod.user_id, mod.filename)
    async with lock:
        # Re-check after acquiring lock in case another concurrent request already hydrated it
        if mod.file_path.is_file():
            inspected = await asyncio.to_thread(
                inspect_mysword_file,
                mod.file_path,
                scope="private",
                removable=True,
                user_id=mod.user_id,
                storage_backend=mod.storage_backend,
            )
            if inspected is not None:
                inspected.sha256 = mod.sha256 or inspected.sha256
                return inspected

        raw = await get_user_bible_module(mod.user_id, mod.filename)
        if not raw or len(raw) < 100 or raw[:16] != SQLITE_MAGIC:
            return None

        actual_hash = hashlib.sha256(raw).hexdigest()
        if mod.sha256 and actual_hash != mod.sha256:
            return None

        def _write_atomic() -> MySwordModuleInfo | None:
            udir = _user_modules_dir(mod.user_id)
            udir.mkdir(parents=True, exist_ok=True)
            final_path = (udir / Path(mod.filename).name).resolve()
            if not final_path.is_relative_to(udir.resolve()):
                return None
            tmp_path = udir / f".hydrate_{abs(hash((mod.filename, len(raw))))}.tmp.mybible"
            tmp_path.write_bytes(raw)
            try:
                if final_path.exists():
                    final_path.unlink()
                tmp_path.replace(final_path)
                inspected = inspect_mysword_file(
                    final_path,
                    scope="private",
                    removable=True,
                    user_id=mod.user_id,
                    storage_backend=mod.storage_backend,
                )
                if inspected is not None:
                    inspected.sha256 = actual_hash
                return inspected
            except Exception:
                if tmp_path.exists():
                    try:
                        tmp_path.unlink()
                    except OSError:
                        pass
                return None

        return await asyncio.to_thread(_write_atomic)


async def list_mysword_modules(
    user_id: str | None = None,
    db: AsyncSession | None = None,
    *,
    force_refresh: bool = False,
) -> list[MySwordModuleInfo]:
    """List durable modules in priority order: 1. User private uploads -> 2. Neon shared library -> 3. Local folder."""
    settings = get_settings()
    private_mods: list[MySwordModuleInfo] = []
    seen_files: set[str] = set()

    if user_id and db is not None:
        rows = (
            await db.execute(
                select(UserScriptureModule)
                .where(UserScriptureModule.user_id == user_id)
                .order_by(UserScriptureModule.created_at.asc())
            )
        ).scalars().all()

        for row in rows:
            info = await asyncio.to_thread(_info_from_db_row, row)
            # Keep catalog rows backed by Neon S3 even when local disk is cold after a redeploy
            if info.cached_locally or row.storage_backend == "neon_object_storage":
                private_mods.append(info)
                seen_files.add(row.filename.lower())

        # Self-heal any pre-existing local disk uploads not yet in the DB catalog
        try:
            udir = _user_modules_dir(user_id)
            disk_mods = await asyncio.to_thread(_scan_dir_sync, udir, scope="private", removable=True, user_id=user_id)
        except ValueError:
            disk_mods = []
        for dm in disk_mods:
            if dm.filename.lower() not in seen_files:
                dm.sha256 = await asyncio.to_thread(_sha256_file, dm.file_path)
                if settings.is_object_storage_enabled():
                    try:
                        s3_meta = await put_user_bible_module(user_id, dm.filename, await asyncio.to_thread(dm.file_path.read_bytes))
                        dm.storage_backend = s3_meta["backend"]
                    except Exception:
                        dm.storage_backend = "local"
                await _upsert_catalog_row(db, dm, storage_key=f"users/{user_id}/bible_modules/{dm.filename}")
                private_mods.append(dm)
                seen_files.add(dm.filename.lower())

        # One-time S3 orphan recovery if a fresh DB starts against an existing Neon Object Storage bucket
        if not private_mods and settings.is_object_storage_enabled() and user_id not in _RECONCILED_S3_USERS:
            _RECONCILED_S3_USERS.add(user_id)
            s3_names = await list_user_bible_module_filenames(user_id)
            for fname in s3_names:
                if fname.lower() in seen_files:
                    continue
                stub = MySwordModuleInfo(
                    module_id=f"u:{fname}",
                    module_type="dictionary" if ".dct" in fname.lower() else "bible",
                    code=Path(fname).stem.upper()[:16],
                    name=fname,
                    description="",
                    language="eng",
                    scope="private",
                    removable=True,
                    filename=fname,
                    file_path=(_user_modules_dir(user_id) / fname).resolve(),
                    size_kb=1,
                    entry_count=0,
                    has_strongs=False,
                    table_name="",
                    columns={},
                    user_id=user_id,
                    storage_backend="neon_object_storage",
                    cached_locally=False,
                )
                hydrated = await ensure_module_hydrated_locally(stub)
                if hydrated is not None:
                    await _upsert_catalog_row(db, hydrated, storage_key=f"users/{user_id}/bible_modules/{hydrated.filename}")
                    private_mods.append(hydrated)
                    seen_files.add(hydrated.filename.lower())
    elif user_id:
        try:
            udir = _user_modules_dir(user_id)
            private_mods = await asyncio.to_thread(_scan_dir_sync, udir, scope="private", removable=True, user_id=user_id)
        except ValueError:
            private_mods = []

    library_mods = await _list_shared_neon_library_modules(force_refresh=force_refresh)
    local_mods = await asyncio.to_thread(_scan_dir_sync, settings.bible_modules_dir, scope="local", removable=False)

    # Deduplicate by normalized code and filename preserving priority: Private > Neon Shared Library > Local Folder
    combined: list[MySwordModuleInfo] = []
    seen_codes: set[tuple[str, str]] = set()
    seen_filenames: set[tuple[str, str]] = set()
    for mod in private_mods + library_mods + local_mods:
        norm_code = re.sub(r"[^A-Z0-9]", "", mod.code.upper()) or mod.code.upper()
        ck = (mod.module_type, norm_code)
        fk = (mod.module_type, mod.filename.lower())
        if ck in seen_codes or fk in seen_filenames:
            continue
        seen_codes.add(ck)
        seen_filenames.add(fk)
        combined.append(mod)
    return combined


async def get_module_for_download(
    user_id: str,
    module_id: str,
    db: AsyncSession | None = None,
) -> MySwordModuleInfo | None:
    """Resolve and hydrate an authorized MySword module for browser offline download (never exposes S3 creds)."""
    mods = await list_mysword_modules(user_id, db=db)
    target = next((m for m in mods if m.module_id == module_id), None)
    if target is None:
        return None
    if target.scope == "private" and target.user_id != user_id:
        return None
    return await ensure_module_hydrated_locally(target)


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

    text = re.sub(r"<RF\b[^>]*>.*?</Rf>", " ", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<TS\d*\b[^>]*>.*?</Ts\d*>", " ", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<W[GHMT][^>]*>", "", text, flags=re.IGNORECASE)
    text = re.sub(r"<S>[^<]*</S>", "", text, flags=re.IGNORECASE)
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
    db: AsyncSession | None = None,
) -> dict[str, Any] | None:
    """Query durable user-private (auto-hydrating from Neon S3 if cold) or local MySword .bbl.mybible modules."""
    code_up = version_code.strip().upper()
    modules = await list_mysword_modules(user_id, db=db)
    target = next((m for m in modules if m.module_type == "bible" and m.code.upper() == code_up), None)
    if target is None:
        return None

    hydrated = await ensure_module_hydrated_locally(target)
    if hydrated is None:
        return None

    verses_out, strongs = await asyncio.to_thread(
        _fetch_bible_verses_sync, hydrated, usfm_book, book_name, chapter, verses
    )
    if not verses_out:
        return None

    scope_label = (
        f"Neon Cloud Library ({get_settings().neon_library_bucket})"
        if hydrated.scope == "library"
        else (
            "Private Cloud-Synced MySword Module"
            if hydrated.scope == "private" and hydrated.storage_backend == "neon_object_storage"
            else ("Private MySword Module" if hydrated.scope == "private" else "Local MySword Module")
        )
    )
    return {
        "reference": canonical_display,
        "version": hydrated.code,
        "version_name": hydrated.name,
        "verses": verses_out,
        "strongs": strongs,
        "text": " ".join(f"{v['number']} {v['text']}" for v in verses_out),
        "provider": "mysword-local",
        "module_scope": hydrated.scope,
        "storage_backend": hydrated.storage_backend,
        "available_inline": True,
        "requires_api_key": False,
        "attribution": f"{hydrated.name} ({hydrated.code}) ; {scope_label} (Offline SQLite).",
        "bible_gateway_url": bg_url,
    }


def sanitize_dictionary_definition(raw_html: str) -> tuple[list[str], str, list[str]]:
    """Convert MySword .dct HTML safely into clean paragraphs, plain text, and related Strong's codes."""
    text = str(raw_html or "")
    text = re.sub(r"<(script|style|iframe|object|embed)\b[^>]*>.*?</\1>", " ", text, flags=re.IGNORECASE | re.DOTALL)

    related_strongs: list[str] = []
    for regex in (_STRONGS_TAG_RE, _STRONGS_HREF_RE, _STRONGS_TOKEN_RE):
        for m in regex.finditer(text):
            code = f"{m.group(1).upper()}{int(m.group(2))}"
            if code not in related_strongs and len(related_strongs) < 12:
                related_strongs.append(code)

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
        if not mod.table_name or not mod.columns or not mod.file_path.is_file():
            continue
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

            exact_rows = conn.execute(
                f'SELECT "{c_word}", "{c_def}" FROM "{mod.table_name}" WHERE lower("{c_word}") = lower(?) LIMIT 5',
                (q,),
            ).fetchall()
            _add_rows(exact_rows, 0)

            if strongs_variants:
                placeholders = ",".join("?" for _ in strongs_variants)
                st_rows = conn.execute(
                    f'SELECT "{c_word}", "{c_def}" FROM "{mod.table_name}" '
                    f'WHERE upper("{c_word}") IN ({placeholders}) LIMIT 6',
                    strongs_variants,
                ).fetchall()
                _add_rows(st_rows, 1)

            if len(results) < limit:
                pref_rows = conn.execute(
                    f'SELECT "{c_word}", "{c_def}" FROM "{mod.table_name}" '
                    f'WHERE "{c_word}" LIKE ? COLLATE NOCASE ORDER BY length("{c_word}") ASC LIMIT ?',
                    (f"{q}%", limit),
                ).fetchall()
                _add_rows(pref_rows, 2)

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
    db: AsyncSession | None = None,
) -> dict[str, Any]:
    """Search durable user-private (auto-hydrating from Neon S3 if cold) and local MySword .dct.mybible dictionaries."""
    all_mods = await list_mysword_modules(user_id, db=db)
    dicts = [m for m in all_mods if m.module_type == "dictionary"]
    selected = dicts
    if module_code and module_code.strip().upper() not in {"", "ALL"}:
        target_code = module_code.strip().upper()
        selected = [m for m in dicts if m.code.upper() == target_code]

    hydrated_selected: list[MySwordModuleInfo] = []
    for m in selected:
        h = await ensure_module_hydrated_locally(m)
        if h is not None:
            hydrated_selected.append(h)

    entries = await asyncio.to_thread(_search_dictionaries_sync, hydrated_selected, query, limit=max(1, min(30, limit)))
    return {
        "query": query.strip(),
        "entries": entries,
        "dictionaries": [m.to_public_dict() for m in dicts],
    }


def _save_user_module_local_sync(user_id: str, original_filename: str, payload: bytes) -> MySwordModuleInfo:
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
        inspected = inspect_mysword_file(tmp_path, scope="private", removable=True, user_id=user_id)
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
        final_info = inspect_mysword_file(
            final_path,
            scope="private",
            removable=True,
            user_id=user_id,
            compute_hash=True,
        )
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


async def save_user_mysword_module(
    user_id: str,
    original_filename: str,
    payload: bytes,
    db: AsyncSession | None = None,
) -> MySwordModuleInfo:
    """Validate, cache locally, persist durably to Neon Object Storage, and record SHA-256 metadata in DB."""
    saved = await asyncio.to_thread(_save_user_module_local_sync, user_id, original_filename, payload)
    storage_key = f"users/{user_id}/bible_modules/{saved.filename}"
    try:
        s3_meta = await put_user_bible_module(user_id, saved.filename, payload)
        saved.storage_backend = s3_meta["backend"]
        storage_key = s3_meta["key"]
    except Exception:
        saved.storage_backend = "local"

    if db is not None:
        await _upsert_catalog_row(db, saved, storage_key=storage_key)
    return saved


def _delete_user_module_local_sync(user_id: str, fname: str) -> bool:
    udir = _user_modules_dir(user_id).resolve()
    target = (udir / fname).resolve()
    if not target.is_relative_to(udir) or not target.is_file():
        return False
    target.unlink()
    return True


async def delete_user_mysword_module(
    user_id: str,
    module_id: str,
    db: AsyncSession | None = None,
) -> bool:
    """Delete a user's private MySword module from DB catalog, Neon Object Storage, and local warm cache."""
    if not module_id.startswith("u:"):
        return False
    fname = Path(module_id[2:]).name
    if not fname or fname != module_id[2:]:
        return False

    removed_any = False
    if db is not None:
        res = await db.execute(
            delete(UserScriptureModule).where(
                UserScriptureModule.user_id == user_id,
                UserScriptureModule.filename == fname,
            )
        )
        if (res.rowcount or 0) > 0:
            removed_any = True
        await db.commit()

    s3_deleted = await delete_user_bible_module(user_id, fname)
    if s3_deleted > 0:
        removed_any = True

    local_deleted = await asyncio.to_thread(_delete_user_module_local_sync, user_id, fname)
    if local_deleted:
        removed_any = True

    return removed_any


def _delete_all_user_modules_sync(user_id: str) -> None:
    try:
        udir = _user_modules_dir(user_id)
        if udir.is_dir():
            shutil.rmtree(udir, ignore_errors=True)
    except ValueError:
        pass


async def delete_user_mysword_modules(user_id: str, db: AsyncSession | None = None) -> None:
    """Purge all private MySword modules from DB, Neon Object Storage, and local disk on GDPR account erasure."""
    if db is not None:
        await db.execute(delete(UserScriptureModule).where(UserScriptureModule.user_id == user_id))
    await delete_user_bible_module(user_id, None)
    await asyncio.to_thread(_delete_all_user_modules_sync, user_id)
    _RECONCILED_S3_USERS.discard(user_id)
