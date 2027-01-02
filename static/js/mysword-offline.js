/* Life Pause Journal Airplane-Mode MySword Engine: in-browser WebAssembly SQLite (.bbl.mybible and .dct.mybible). */

(function () {
  const SQLITE_HEADER = "SQLite format 3\0";

  // Canonical 66-book table: [Canonical Name, MySword 1..66, MyBible 10..730, aliases]
  const BOOK_DEFS = [
    ["Genesis", 1, 10, ["genesis", "gen", "ge", "gn"]],
    ["Exodus", 2, 20, ["exodus", "exod", "ex", "exo"]],
    ["Leviticus", 3, 30, ["leviticus", "lev", "le", "lv"]],
    ["Numbers", 4, 40, ["numbers", "num", "nu", "nm", "nb"]],
    ["Deuteronomy", 5, 50, ["deuteronomy", "deut", "deu", "dt"]],
    ["Joshua", 6, 60, ["joshua", "josh", "jos", "jsh"]],
    ["Judges", 7, 70, ["judges", "judg", "jdg", "jg", "jdgs"]],
    ["Ruth", 8, 80, ["ruth", "rut", "rth", "ru"]],
    ["1 Samuel", 9, 90, ["1 samuel", "1 sam", "1sa", "1sam", "i samuel", "i sam"]],
    ["2 Samuel", 10, 100, ["2 samuel", "2 sam", "2sa", "2sam", "ii samuel", "ii sam"]],
    ["1 Kings", 11, 110, ["1 kings", "1 kgs", "1ki", "1kgs", "i kings", "i kgs"]],
    ["2 Kings", 12, 120, ["2 kings", "2 kgs", "2ki", "2kgs", "ii kings", "ii kgs"]],
    ["1 Chronicles", 13, 130, ["1 chronicles", "1 chron", "1 chr", "1ch", "1chr"]],
    ["2 Chronicles", 14, 140, ["2 chronicles", "2 chron", "2 chr", "2ch", "2chr"]],
    ["Ezra", 15, 150, ["ezra", "ezr"]],
    ["Nehemiah", 16, 160, ["nehemiah", "neh", "ne"]],
    ["Esther", 17, 190, ["esther", "esth", "est", "es"]],
    ["Job", 18, 220, ["job", "jb"]],
    ["Psalms", 19, 230, ["psalms", "psalm", "psa", "ps", "psm", "pss"]],
    ["Proverbs", 20, 240, ["proverbs", "proverb", "prov", "pro", "pr", "prv"]],
    ["Ecclesiastes", 21, 250, ["ecclesiastes", "eccles", "eccl", "ecc", "ec"]],
    ["Song of Solomon", 22, 260, ["song of solomon", "song of songs", "song", "sng", "sos", "ss"]],
    ["Isaiah", 23, 290, ["isaiah", "isa", "is"]],
    ["Jeremiah", 24, 300, ["jeremiah", "jer", "je", "jr"]],
    ["Lamentations", 25, 310, ["lamentations", "lam", "la"]],
    ["Ezekiel", 26, 330, ["ezekiel", "ezek", "ezk", "eze"]],
    ["Daniel", 27, 340, ["daniel", "dan", "da", "dn"]],
    ["Hosea", 28, 350, ["hosea", "hos", "ho"]],
    ["Joel", 29, 360, ["joel", "jol", "jl"]],
    ["Amos", 30, 370, ["amos", "amo", "am"]],
    ["Obadiah", 31, 380, ["obadiah", "obad", "oba", "ob"]],
    ["Jonah", 32, 390, ["jonah", "jon", "jnh"]],
    ["Micah", 33, 400, ["micah", "mic", "mc"]],
    ["Nahum", 34, 410, ["nahum", "nah", "nam", "na"]],
    ["Habakkuk", 35, 420, ["habakkuk", "hab", "hb"]],
    ["Zephaniah", 36, 430, ["zephaniah", "zeph", "zep", "zp"]],
    ["Haggai", 37, 440, ["haggai", "hag", "hg"]],
    ["Zechariah", 38, 450, ["zechariah", "zech", "zec", "zc"]],
    ["Malachi", 39, 460, ["malachi", "mal", "ml"]],
    ["Matthew", 40, 470, ["matthew", "matt", "mat", "mt"]],
    ["Mark", 41, 480, ["mark", "mrk", "mk", "mr"]],
    ["Luke", 42, 490, ["luke", "luk", "lk"]],
    ["John", 43, 500, ["john", "joh", "jhn", "jn"]],
    ["Acts", 44, 510, ["acts", "act", "ac"]],
    ["Romans", 45, 520, ["romans", "rom", "ro", "rm"]],
    ["1 Corinthians", 46, 530, ["1 corinthians", "1 cor", "1co", "1cor"]],
    ["2 Corinthians", 47, 540, ["2 corinthians", "2 cor", "2co", "2cor"]],
    ["Galatians", 48, 550, ["galatians", "gal", "ga"]],
    ["Ephesians", 49, 560, ["ephesians", "eph", "ep"]],
    ["Philippians", 50, 570, ["philippians", "phil", "php", "pp"]],
    ["Colossians", 51, 580, ["colossians", "col"]],
    ["1 Thessalonians", 52, 590, ["1 thessalonians", "1 thess", "1 th", "1th", "1thess"]],
    ["2 Thessalonians", 53, 600, ["2 thessalonians", "2 thess", "2 th", "2th", "2thess"]],
    ["1 Timothy", 54, 610, ["1 timothy", "1 tim", "1ti", "1tim"]],
    ["2 Timothy", 55, 620, ["2 timothy", "2 tim", "2ti", "2tim"]],
    ["Titus", 56, 630, ["titus", "tit", "ti"]],
    ["Philemon", 57, 640, ["philemon", "phlm", "phm", "pm"]],
    ["Hebrews", 58, 650, ["hebrews", "heb", "he"]],
    ["James", 59, 660, ["james", "jas", "jm"]],
    ["1 Peter", 60, 670, ["1 peter", "1 pet", "1 pt", "1pe", "1pet"]],
    ["2 Peter", 61, 680, ["2 peter", "2 pet", "2 pt", "2pe", "2pet"]],
    ["1 John", 62, 690, ["1 john", "1 joh", "1 jn", "1jn", "1john"]],
    ["2 John", 63, 700, ["2 john", "2 joh", "2 jn", "2jn", "2john"]],
    ["3 John", 64, 710, ["3 john", "3 joh", "3 jn", "3jn", "3john"]],
    ["Jude", 65, 720, ["jude", "jud", "jd"]],
    ["Revelation", 66, 730, ["revelation", "revelations", "rev", "re"]],
  ];

  const ALIAS_MAP = new Map();
  BOOK_DEFS.forEach(([name, num, mbNum, aliases]) => {
    const meta = { name, num, mbNum };
    ALIAS_MAP.set(name.toLowerCase(), meta);
    aliases.forEach((a) => ALIAS_MAP.set(a.toLowerCase(), meta));
  });

  let sqlJsPromise = null;
  const openDbs = new Map(); // key -> { db, schema }

  function loadSqlJs() {
    if (sqlJsPromise) return sqlJsPromise;
    sqlJsPromise = new Promise((resolve, reject) => {
      const startInit = () => {
        if (typeof window.initSqlJs !== "function") {
          reject(new Error("Offline SQLite engine failed to initialize."));
          return;
        }
        window
          .initSqlJs({ locateFile: () => "/static/js/vendor/sql-wasm.wasm" })
          .then(resolve)
          .catch(reject);
      };
      if (typeof window.initSqlJs === "function") {
        startInit();
        return;
      }
      const script = document.createElement("script");
      script.src = "/static/js/vendor/sql-wasm.js";
      script.async = true;
      script.onload = startInit;
      script.onerror = () => reject(new Error("Offline SQLite engine unavailable on this device."));
      document.head.appendChild(script);
    });
    return sqlJsPromise;
  }

  function decodeHtmlEntities(str) {
    const ta = document.createElement("textarea");
    ta.innerHTML = str;
    return ta.value;
  }

  function cleanVerseText(rawText, bookNum) {
    let text = String(rawText || "");
    const strongs = [];
    const addS = (c) => {
      if (c && !strongs.includes(c)) strongs.push(c);
    };
    for (const m of text.matchAll(/<W([GH])0*(\d{1,5})>/gi)) addS(`${m[1].toUpperCase()}${parseInt(m[2], 10)}`);
    for (const m of text.matchAll(/href=["']?S:([GH])0*(\d{1,5})["']?/gi)) addS(`${m[1].toUpperCase()}${parseInt(m[2], 10)}`);
    for (const m of text.matchAll(/<S>0*(\d{1,5})<\/S>/gi)) addS(`${bookNum <= 39 ? "H" : "G"}${parseInt(m[1], 10)}`);

    text = text
      .replace(/<RF\b[^>]*>[\s\S]*?<\/Rf>/gi, " ")
      .replace(/<TS\d*\b[^>]*>[\s\S]*?<\/Ts\d*>/gi, " ")
      .replace(/<W[GHMT][^>]*>/gi, "")
      .replace(/<S>[^<]*<\/S>/gi, "")
      .replace(/<\/?(?:FR|FI|FO|CM|CL|CI|PB|PF\d*|PI\d*|Q)\b[^>]*>/gi, " ")
      .replace(/<br\s*\/?>/gi, " ")
      .replace(/<[^>]+>/g, "");
    text = decodeHtmlEntities(text).replace(/\s+([,.;:!?])/g, "$1").replace(/\s+/g, " ").trim();
    return { text, strongs };
  }

  function sanitizeDictHtml(rawHtml) {
    let text = String(rawHtml || "").replace(/<(script|style|iframe|object|embed)\b[^>]*>[\s\S]*?<\/\1>/gi, " ");
    const related = [];
    const addRel = (c) => {
      if (c && !related.includes(c) && related.length < 12) related.push(c);
    };
    for (const m of text.matchAll(/<W([GH])0*(\d{1,5})>/gi)) addRel(`${m[1].toUpperCase()}${parseInt(m[2], 10)}`);
    for (const m of text.matchAll(/href=["']?S:([GH])0*(\d{1,5})["']?/gi)) addRel(`${m[1].toUpperCase()}${parseInt(m[2], 10)}`);
    for (const m of text.matchAll(/\b([GH])0*(\d{1,5})\b/gi)) addRel(`${m[1].toUpperCase()}${parseInt(m[2], 10)}`);

    text = text
      .replace(/<br\s*\/?>/gi, "\n")
      .replace(/<\/(?:p|div|li|tr|h[1-6]|dd|dt)>/gi, "\n")
      .replace(/<li\b[^>]*>/gi, "\n- ")
      .replace(/<[^>]+>/g, "");
    text = decodeHtmlEntities(text);
    const paragraphs = text
      .split(/\r?\n/)
      .map((l) => l.replace(/\s+/g, " ").trim())
      .filter(Boolean);
    return { paragraphs: paragraphs.slice(0, 24), text: paragraphs.join("\n").slice(0, 4000), related };
  }

  function parseRef(rawRef) {
    const cleaned = String(rawRef || "").trim().replace(/^[.,;:()[\]]+|[.,;:()[\]]+$/g, "").replace(/\s+/g, " ");
    const m = cleaned.match(/^((?:[1-3]\s*|I{1,3}\s+)?[A-Za-z][A-Za-z\s\.]{1,24}?)\s+(\d{1,3})(?::(\d{1,3}(?:[-–]\d{1,3})?(?:,\s*\d{1,3}(?:[-–]\d{1,3})?)*))?$/);
    if (!m) return null;
    const rawBook = m[1].replace(/\./g, "").replace(/\s+/g, " ").trim().toLowerCase();
    const book = ALIAS_MAP.get(rawBook);
    if (!book) return null;
    const chapter = Math.max(1, Math.min(150, parseInt(m[2], 10)));
    const verses = [];
    if (m[3]) {
      for (const part of m[3].split(",")) {
        const p = part.trim();
        if (!p) continue;
        if (/[-–]/.test(p)) {
          const [loS, hiS] = p.split(/[-–]/);
          const lo = Math.max(1, Math.min(176, parseInt(loS, 10)));
          const hi = Math.max(lo, Math.min(176, parseInt(hiS, 10)));
          for (let v = lo; v <= Math.min(hi, lo + 50); v += 1) {
            if (!verses.includes(v)) verses.push(v);
          }
        } else {
          const v = Math.max(1, Math.min(176, parseInt(p, 10)));
          if (!verses.includes(v)) verses.push(v);
        }
      }
    }
    let display = `${book.name} ${chapter}`;
    if (verses.length === 1) display = `${book.name} ${chapter}:${verses[0]}`;
    else if (verses.length > 1) {
      const contiguous = verses.every((v, idx) => idx === 0 || v === verses[idx - 1] + 1);
      display = contiguous
        ? `${book.name} ${chapter}:${verses[0]}-${verses[verses.length - 1]}`
        : `${book.name} ${chapter}:${verses.join(", ")}`;
    }
    return { book, chapter, verses, canonical: display };
  }

  function inspectSchema(db) {
    const tables = {};
    const tRes = db.exec("SELECT name FROM sqlite_master WHERE type='table'");
    if (tRes.length && tRes[0].values) {
      tRes[0].values.forEach(([n]) => {
        if (n) tables[String(n).toLowerCase()] = String(n);
      });
    }
    const getCols = (tname) => {
      const cols = {};
      const r = db.exec(`PRAGMA table_info("${tname}")`);
      if (r.length && r[0].values) {
        r[0].values.forEach((row) => {
          cols[String(row[1]).toLowerCase()] = String(row[1]);
        });
      }
      return cols;
    };

    for (const cand of ["bible", "verses", "scripture"]) {
      if (!tables[cand]) continue;
      const cols = getCols(tables[cand]);
      const book = cols.book || cols.book_number || cols.book_id;
      const chapter = cols.chapter || cols.chap;
      const verse = cols.verse || cols.vs;
      const text = cols.scripture || cols.text || cols.verse_text;
      if (book && chapter && verse && text) {
        return { type: "bible", table: tables[cand], cols: { book, chapter, verse, text } };
      }
    }
    for (const cand of ["dictionary", "lexicon", "words", "word", "topics"]) {
      if (!tables[cand]) continue;
      const cols = getCols(tables[cand]);
      const word = cols.word || cols.topic || cols.term || cols.headword || cols.key || cols.strong;
      const def = cols.data || cols.definition || cols.content || cols.text || cols.description || cols.body;
      if (word && def) {
        return { type: "dictionary", table: tables[cand], cols: { word, def } };
      }
    }
    return null;
  }

  async function openModuleDb(userId, moduleId) {
    const cacheKey = `${userId || "anon"}::${moduleId}`;
    if (openDbs.has(cacheKey)) return openDbs.get(cacheKey);
    if (!window.LPJOffline || !window.LPJOffline.moduleBlobGet) return null;
    const rec = await window.LPJOffline.moduleBlobGet(userId, moduleId);
    if (!rec || !rec.blob) return null;
    const SQL = await loadSqlJs();
    const db = new SQL.Database(new Uint8Array(rec.blob));
    const schema = inspectSchema(db);
    if (!schema) {
      db.close();
      return null;
    }
    const handle = { db, schema, meta: rec };
    openDbs.set(cacheKey, handle);
    return handle;
  }

  async function downloadModule(userId, modMeta) {
    if (!window.LPJOffline || !window.LPJOffline.moduleBlobPut) {
      throw new Error("Offline device storage is unavailable in this browser.");
    }
    const url = modMeta.download_url || `/api/journal/scripture/modules/${encodeURIComponent(modMeta.id)}/download`;
    const res = await fetch(url, { credentials: "same-origin" });
    if (!res.ok) {
      throw new Error(`Unable to download ${modMeta.code} (HTTP ${res.status}).`);
    }
    const buf = await res.arrayBuffer();
    const magic = new TextDecoder("latin1").decode(new Uint8Array(buf.slice(0, 16)));
    if (magic !== SQLITE_HEADER) {
      throw new Error("Downloaded file is not a valid SQLite module.");
    }
    await window.LPJOffline.moduleBlobPut(userId, modMeta, buf);
    // Evict any stale open handle
    const cacheKey = `${userId || "anon"}::${modMeta.id}`;
    if (openDbs.has(cacheKey)) {
      try { openDbs.get(cacheKey).db.close(); } catch (_) {}
      openDbs.delete(cacheKey);
    }
    return { sizeKb: Math.max(1, Math.round(buf.byteLength / 1024)) };
  }

  async function removeOfflineModule(userId, moduleId) {
    const cacheKey = `${userId || "anon"}::${moduleId}`;
    if (openDbs.has(cacheKey)) {
      try { openDbs.get(cacheKey).db.close(); } catch (_) {}
      openDbs.delete(cacheKey);
    }
    if (window.LPJOffline && window.LPJOffline.moduleBlobDelete) {
      await window.LPJOffline.moduleBlobDelete(userId, moduleId);
    }
  }

  async function listOfflineModules(userId) {
    if (!window.LPJOffline || !window.LPJOffline.moduleBlobList) return [];
    return window.LPJOffline.moduleBlobList(userId);
  }

  async function queryPassage(userId, rawRef, versionCode) {
    const parsed = parseRef(rawRef);
    if (!parsed) return null;
    const codeUp = String(versionCode || "").trim().toUpperCase();
    const saved = await listOfflineModules(userId);
    const match = saved.find((m) => m.moduleType === "bible" && m.code === codeUp);
    if (!match) return null;

    const handle = await openModuleDb(userId, match.moduleId);
    if (!handle || handle.schema.type !== "bible") return null;

    const { db, schema } = handle;
    const { book: cBook, chapter: cChap, verse: cVerse, text: cText } = schema.cols;
    let bnum = parsed.book.num;
    const probe = db.exec(`SELECT 1 FROM "${schema.table}" WHERE "${cBook}" = ${bnum} LIMIT 1`);
    if (!probe.length || !probe[0].values.length) {
      bnum = parsed.book.mbNum;
    }

    const stmt = parsed.verses.length
      ? db.prepare(
          `SELECT "${cVerse}", "${cText}" FROM "${schema.table}" WHERE "${cBook}" = ? AND "${cChap}" = ? AND "${cVerse}" IN (${parsed.verses.map(() => "?").join(",")}) ORDER BY "${cVerse}" ASC`
        )
      : db.prepare(
          `SELECT "${cVerse}", "${cText}" FROM "${schema.table}" WHERE "${cBook}" = ? AND "${cChap}" = ? ORDER BY "${cVerse}" ASC`
        );

    const versesOut = [];
    const allStrongs = [];
    try {
      stmt.bind(parsed.verses.length ? [bnum, parsed.chapter, ...parsed.verses] : [bnum, parsed.chapter]);
      while (stmt.step()) {
        const row = stmt.get();
        const vnum = Number(row[0]);
        const cleaned = cleanVerseText(row[1], parsed.book.num);
        if (!cleaned.text) continue;
        cleaned.strongs.forEach((s) => {
          if (!allStrongs.includes(s)) allStrongs.push(s);
        });
        versesOut.push({ number: vnum, text: cleaned.text, strongs: cleaned.strongs });
      }
    } finally {
      stmt.free();
    }
    if (!versesOut.length) return null;

    return {
      reference: parsed.canonical,
      version: match.code,
      version_name: match.name,
      verses: versesOut,
      strongs: allStrongs,
      text: versesOut.map((v) => `${v.number} ${v.text}`).join(" "),
      provider: "browser-offline-sqlite",
      available_inline: true,
      requires_api_key: false,
      attribution: `${match.name} (${match.code}) ; Saved on This Device (100% Offline SQLite).`,
      bible_gateway_url: `https://www.biblegateway.com/passage/?search=${encodeURIComponent(parsed.canonical)}&version=${encodeURIComponent(match.code)}`,
    };
  }

  async function queryDictionary(userId, query, moduleCode = "ALL", limit = 15) {
    const q = String(query || "").trim();
    if (!q) return { query: "", entries: [], offline_dictionaries: [] };
    const saved = await listOfflineModules(userId);
    const dicts = saved.filter((m) => m.moduleType === "dictionary");
    const targetCode = String(moduleCode || "ALL").trim().toUpperCase();
    const chosen = targetCode && targetCode !== "ALL" ? dicts.filter((d) => d.code === targetCode) : dicts;
    if (!chosen.length) return null;

    const strongsMatch = q.match(/^([GH])0*(\d{1,5})$/i);
    const strongsKeys = strongsMatch
      ? [
          `${strongsMatch[1].toUpperCase()}${parseInt(strongsMatch[2], 10)}`,
          `${strongsMatch[1].toUpperCase()}${String(parseInt(strongsMatch[2], 10)).padStart(4, "0")}`,
          `${strongsMatch[1].toUpperCase()}${String(parseInt(strongsMatch[2], 10)).padStart(5, "0")}`,
        ]
      : [];

    const ranked = [];
    for (const dMeta of chosen) {
      const handle = await openModuleDb(userId, dMeta.moduleId);
      if (!handle || handle.schema.type !== "dictionary") continue;
      const { db, schema } = handle;
      const { word: cWord, def: cDef } = schema.cols;
      const seen = new Set();

      const runQuery = (sql, params, rank) => {
        const stmt = db.prepare(sql);
        try {
          stmt.bind(params);
          while (stmt.step()) {
            const [wRaw, defRaw] = stmt.get();
            const word = String(wRaw || "").trim();
            if (!word || seen.has(word.toLowerCase())) continue;
            seen.add(word.toLowerCase());
            const clean = sanitizeDictHtml(defRaw);
            if (!clean.paragraphs.length) continue;
            ranked.push({
              rank,
              entry: {
                word,
                module_code: dMeta.code,
                module_name: dMeta.name,
                module_scope: "device_offline",
                paragraphs: clean.paragraphs,
                text: clean.text,
                related_strongs: clean.related.filter((s) => s.toLowerCase() !== word.toLowerCase()),
              },
            });
          }
        } finally {
          stmt.free();
        }
      };

      runQuery(`SELECT "${cWord}", "${cDef}" FROM "${schema.table}" WHERE lower("${cWord}") = lower(?) LIMIT 5`, [q], 0);
      if (strongsKeys.length) {
        runQuery(
          `SELECT "${cWord}", "${cDef}" FROM "${schema.table}" WHERE upper("${cWord}") IN (${strongsKeys.map(() => "?").join(",")}) LIMIT 6`,
          strongsKeys,
          1
        );
      }
      if (ranked.length < limit) {
        runQuery(
          `SELECT "${cWord}", "${cDef}" FROM "${schema.table}" WHERE "${cWord}" LIKE ? COLLATE NOCASE ORDER BY length("${cWord}") ASC LIMIT ?`,
          [`${q}%`, limit],
          2
        );
      }
      if (ranked.length < limit && q.length >= 3) {
        runQuery(
          `SELECT "${cWord}", "${cDef}" FROM "${schema.table}" WHERE "${cWord}" LIKE ? COLLATE NOCASE ORDER BY length("${cWord}") ASC LIMIT ?`,
          [`%${q}%`, limit],
          3
        );
      }
    }

    ranked.sort((a, b) => a.rank - b.rank || a.entry.word.length - b.entry.word.length);
    return {
      query: q,
      entries: ranked.slice(0, limit).map((x) => x.entry),
      offline_dictionaries: dicts,
    };
  }

  window.LPJOfflineBible = {
    downloadModule,
    removeOfflineModule,
    listOfflineModules,
    queryPassage,
    queryDictionary,
  };
})();
