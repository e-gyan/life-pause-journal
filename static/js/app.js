/* Life Pause Journal PWA Client: swift, zero-bloat, customizable UI engine. */

function localIsoDate(d = new Date()) {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

const state = {
  user: null,
  csrfToken: "",
  catalog: null,
  demoInfo: null,
  activeView: "today",
  activeDate: localIsoDate(),
  isSavingCapture: false,
  activeDomain: "personal",
  streamGrouping: "timeline",
  streamStage: "bookshelf",
  refStreamTheme: "all",
  refStreamDomain: "all",
  refStreamModality: "all",
  refStreamQuery: "",
  streamThemeLayout: "grid",
  streamThemeSort: "count",
  streamEntrySort: "pinned_first",
  streamPinnedOnly: false,
  expandedCaptures: {},
  streamSummary: null,
  streamEntries: [],
  streamTotal: 0,
  streamHasMore: false,
  streamNextOffset: 0,
  selectedCaptureId: null,
  mobileDetailOpen: false,
  suggestTimer: null,
  editingCaptureId: null,
  pendingConfirmAction: null,
  isSyncing: false,
  syncProgress: null,
  syncRetryCount: 0,
  syncRetryTimer: null,
  syncLastError: "",
  syncNeedsAuth: false,
  syncLastSuccessAt: null,
  syncJustSynced: false,
  syncJustSyncedTimer: null,
  reviewingDecisionId: null,
  reviewingDecisionScore: 4,
  bizData: null,
  bizTimelineFilter: "all",
  analyticsDays: 3,
  analyticsRangeMode: "preset",
  analyticsStartDate: null,
  analyticsEndDate: null,
  analyticsData: null,
  analyticsPanel: null,
  businessPanel: null,
  studioPanel: null,
  aiStatus: null,
  aiCardCopy: {},
  closeoutDraft: null,
  closeoutPulse: { mood_pm: 4, focus_pm: 4, stress_pm: 2, fulfillment_pm: 4 },
  expandedSignalByCapture: {},
  selectedRadarIdx: 0,
  trendMetrics: ["energy_am", "focus_pm", "mood_pm"],
  selectedTrendIdx: null,
  selectedEntityIdx: 0,
  entityTypeFilter: "all",
  chapter: null,
  memCache: new Map(),
  pendingMediaUrl: null,
  pendingModality: "text",
  pendingAudioDuration: null,
  pendingAudioBlob: null,
  pendingAudioExt: ".webm",
  pendingAudioObjectUrl: null,
  pendingBrowserTranscript: "",
  pendingAudioTranscribed: false,
  recordingTimer: null,
  recorder: null,
  speechRec: null,
  recordingStart: 0,
};

const $ = (id) => document.getElementById(id);

function escapeHtml(value) {
  return String(value == null ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

const SCRIPTURE_BOOK_PATTERN =
  "(?:[1-3]\\s*)?(?:Genesis|Gen|Exodus|Exod|Ex|Leviticus|Lev|Numbers|Num|Deuteronomy|Deut|Dt|Joshua|Josh|Judges|Judg|Ruth|Samuel|Sam|Kings|Kgs|Chronicles|Chr|Ezra|Nehemiah|Neh|Esther|Esth|Job|Psalms?|Psa|Ps|Proverbs?|Prov|Pr|Ecclesiastes|Eccl|Ecc|Song(?:\\s+of\\s+Solomon)?|Isaiah|Isa|Jeremiah|Jer|Lamentations|Lam|Ezekiel|Ezek|Daniel|Dan|Hosea|Hos|Joel|Amos|Obadiah|Obad|Jonah|Jon|Micah|Mic|Nahum|Nah|Habakkuk|Hab|Zephaniah|Zeph|Haggai|Hag|Zechariah|Zech|Malachi|Mal|Matthew|Matt|Mt|Mark|Mk|Luke|Lk|John|Joh|Jn|Acts|Romans|Rom|Corinthians|Cor|Galatians|Gal|Ephesians|Eph|Philippians|Phil|Colossians|Col|Thessalonians|Thess|Th|Timothy|Tim|Titus|Tit|Philemon|Phlm|Hebrews|Heb|James|Jas|Peter|Pet|Pt|Jude|Revelation|Rev)";

const SCRIPTURE_VERSE_SPEC_PATTERN =
  "[1-9]\\d{0,2}:[1-9]\\d{0,2}(?:[-–][1-9]\\d{0,2})?(?:,\\s*[1-9]\\d{0,2}(?:[-–][1-9]\\d{0,2})?)*";

const SCRIPTURE_NAMED_RE = new RegExp(
  `\\b(${SCRIPTURE_BOOK_PATTERN}\\.?\\s+${SCRIPTURE_VERSE_SPEC_PATTERN})`,
  "gi"
);

const SCRIPTURE_RANGE_RE = /\b([1-9]\d{0,2}:[1-9]\d{0,2}[-–][1-9]\d{0,2})\b/g;

// Single-pass left-to-right matcher for named citations ("Job 33:4", "John 14:12, 13")
// and standalone chapter:verse citations ("26:13", "23:12", "16:2-5").
const SCRIPTURE_COMBINED_RE = new RegExp(
  `\\b((${SCRIPTURE_BOOK_PATTERN})\\.?\\s+(${SCRIPTURE_VERSE_SPEC_PATTERN}))|\\b(${SCRIPTURE_VERSE_SPEC_PATTERN})`,
  "gi"
);

const SCRIPTURE_QUOTE_AFTER_RE = /^\s*(?:&quot;(?:(?!&quot;).)+&quot;|&#39;(?:(?!&#39;).)+&#39;)/;
const CLOCK_PREFIX_RE = /(?:^|[\s(;,])(?:at|by|around|before|after|until|till|from|since|between|meeting|call|alarm|wake|woke|slept|sleep|time)\s+$/i;
const ISO_DATE_PREFIX_RE = /\d{4}-\d{2}-\d{2}[T\s]$/;
const CLOCK_SUFFIX_RE = /^\s*(?:a\.?m\.?|p\.?m\.?)\b/i;

function defaultScriptureStyle() {
  return {
    enabled: true,
    scope: "full_line",
    match_books: true,
    match_verse_ranges: true,
    match_wrapper: true,
    custom_triggers: "Verse:, Scripture:, Bible:, KJV, NIV, NKJV, ESV, NLT",
    default_version: "BSB",
    bold: true,
    italic: false,
    soft_bg: false,
    color: "#C92A2A",
  };
}

function getScriptureStyle(studioConfig) {
  const base = defaultScriptureStyle();
  const raw = (studioConfig && studioConfig.scripture_style) || {};
  return {
    enabled: raw.enabled !== false,
    scope: ["full_line", "verse_quote", "reference"].includes(raw.scope) ? raw.scope : base.scope,
    match_books: raw.match_books !== false,
    match_verse_ranges: raw.match_verse_ranges !== false,
    match_wrapper: raw.match_wrapper !== false,
    custom_triggers: typeof raw.custom_triggers === "string" ? raw.custom_triggers : base.custom_triggers,
    default_version: String(raw.default_version || base.default_version).toUpperCase(),
    bold: raw.bold !== false,
    italic: Boolean(raw.italic),
    soft_bg: Boolean(raw.soft_bg),
    color: /^#[0-9a-fA-F]{6}$/.test(String(raw.color || "")) ? raw.color : base.color,
  };
}

function renderScriptureLiveTester() {
  const preview = $("scripture-live-preview");
  const input = $("scripture-test-input");
  if (!preview || !input) return;
  preview.innerHTML = renderFormattedText(input.value || "");
}

function applyScriptureStyle(studioConfig) {
  const cfg = getScriptureStyle(studioConfig);
  const root = document.documentElement;
  document.body.dataset.scriptureEnabled = cfg.enabled ? "true" : "false";
  document.body.dataset.scriptureSoftBg = cfg.soft_bg ? "true" : "false";
  root.style.setProperty("--scripture-color", cfg.color);
  root.style.setProperty("--scripture-weight", cfg.bold ? "700" : "500");
  root.style.setProperty("--scripture-style", cfg.italic ? "italic" : "normal");

  if ($("scripture-enabled")) $("scripture-enabled").checked = cfg.enabled;
  if ($("scripture-match-books")) $("scripture-match-books").checked = cfg.match_books;
  if ($("scripture-match-ranges")) $("scripture-match-ranges").checked = cfg.match_verse_ranges;
  if ($("scripture-match-wrapper")) $("scripture-match-wrapper").checked = cfg.match_wrapper;
  if ($("scripture-custom-triggers") && document.activeElement !== $("scripture-custom-triggers")) {
    $("scripture-custom-triggers").value = cfg.custom_triggers;
  }
  if ($("scripture-bold")) $("scripture-bold").checked = cfg.bold;
  if ($("scripture-italic")) $("scripture-italic").checked = cfg.italic;
  if ($("scripture-soft-bg")) $("scripture-soft-bg").checked = cfg.soft_bg;
  if ($("scripture-color")) $("scripture-color").value = cfg.color;
  if ($("scripture-default-version")) $("scripture-default-version").value = cfg.default_version;
  document.querySelectorAll("#scripture-scope-selector .seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.scriptureScope === cfg.scope);
  });
  if ($("scripture-status-pill")) {
    $("scripture-status-pill").textContent = cfg.enabled
      ? (cfg.scope === "full_line" ? "Active ; Full Text" : cfg.scope === "verse_quote" ? "Active ; Ref + Quote" : "Active ; Ref Only")
      : "Disabled";
  }
  renderScriptureLiveTester();
}

function escapeRegExpLiteral(str) {
  return String(str || "").replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function parseCustomScriptureTriggers(triggerCsv) {
  return String(triggerCsv || "")
    .split(/[,;\n]+/)
    .map((s) => s.trim())
    .filter((s) => s.length >= 2);
}

function isValidScriptureNumbers(verseSpec) {
  const m = String(verseSpec || "").match(/^(\d{1,3}):(\d{1,3})/);
  if (!m) return false;
  const chap = parseInt(m[1], 10);
  const verse = parseInt(m[2], 10);
  return chap >= 1 && chap <= 150 && verse >= 1 && verse <= 176;
}

function isLikelyClockOrTimestamp(fullText, matchStart, matchEnd) {
  const before = fullText.slice(Math.max(0, matchStart - 24), matchStart);
  const after = fullText.slice(matchEnd, matchEnd + 16);
  if (CLOCK_SUFFIX_RE.test(after)) return true;
  if (/^:\d/.test(after)) return true;
  if (/^[-–]\s*\d{1,3}:\d{2}\b/.test(after)) return true;
  if (/^\d{1,3}:\d{2}\s*[-–]\s*$/.test(before)) return true;
  if (ISO_DATE_PREFIX_RE.test(before)) return true;
  if (CLOCK_PREFIX_RE.test(before)) return true;
  if (/@\s*$/.test(before)) return true;
  return false;
}

function hasCustomScriptureTrigger(escapedText, cfg) {
  const customList = parseCustomScriptureTriggers(cfg.custom_triggers);
  for (const trig of customList) {
    const esc = escapeRegExpLiteral(trig);
    const pattern = /:$/.test(trig) ? new RegExp(`(?:^|\\s)${esc}`, "i") : new RegExp(`\\b${esc}\\b`, "i");
    if (pattern.test(escapedText)) return true;
  }
  return false;
}

function wrapScriptureSpan(innerHtml, citation) {
  if (!citation) {
    return `<span class="scripture-ref">${innerHtml}</span>`;
  }
  return `<span class="scripture-ref scripture-tap" role="button" tabindex="0" data-open-scripture="${escapeHtml(citation)}" title="Tap to read ${escapeHtml(citation)} in multiple Bible versions">${innerHtml}</span>`;
}

function wrapScriptureTapInner(innerHtml, citation) {
  if (!citation) return innerHtml;
  return `<span class="scripture-tap" role="button" tabindex="0" data-open-scripture="${escapeHtml(citation)}" title="Tap to read ${escapeHtml(citation)} in multiple Bible versions">${innerHtml}</span>`;
}

function annotateScriptureCitations(escapedText, inheritedBook = "", cfg = null, options = {}) {
  const styleCfg = cfg || getScriptureStyle(state.user && state.user.studio_config);
  const re = new RegExp(SCRIPTURE_COMBINED_RE.source, "gi");
  const innerOnly = Boolean(options.innerOnly);
  const includeQuote = Boolean(options.includeQuote);
  const stashFn = typeof options.stash === "function" ? options.stash : null;

  let activeBook = String(inheritedBook || "").trim();
  const citations = [];
  let out = "";
  let cursor = 0;
  let m;

  while ((m = re.exec(escapedText)) !== null) {
    const matchStart = m.index;
    let matchEnd = matchStart + m[0].length;
    if (matchStart < cursor) continue;

    let resolvedCite = "";
    if (m[1]) {
      // Named book citation (e.g. "Job 33:4", "John 14:12, 13", "1 Cor 13:4-7")
      if (styleCfg.match_books && isValidScriptureNumbers(m[3])) {
        const bookClean = String(m[2] || "").replace(/\.$/, "").trim();
        if (bookClean) activeBook = bookClean;
        resolvedCite = m[1].trim();
      }
    } else if (m[4]) {
      // Standalone chapter:verse (e.g. "26:13", "23:12", "16:2-5")
      const spec = m[4].trim();
      if (isValidScriptureNumbers(spec) && !isLikelyClockOrTimestamp(escapedText, matchStart, matchEnd)) {
        if (activeBook && styleCfg.match_books) {
          resolvedCite = `${activeBook} ${spec}`;
        } else if (!activeBook && styleCfg.match_verse_ranges && /[-–]/.test(spec)) {
          resolvedCite = spec;
        }
      }
    }

    if (!resolvedCite) continue;

    if (includeQuote) {
      const rest = escapedText.slice(matchEnd);
      const qm = rest.match(SCRIPTURE_QUOTE_AFTER_RE);
      if (qm) matchEnd += qm[0].length;
    }

    const displayText = escapedText.slice(matchStart, matchEnd);
    const wrapped = innerOnly
      ? wrapScriptureTapInner(displayText, resolvedCite)
      : wrapScriptureSpan(displayText, resolvedCite);

    out += escapedText.slice(cursor, matchStart);
    out += stashFn ? stashFn(wrapped) : wrapped;
    citations.push(resolvedCite);
    cursor = matchEnd;
    re.lastIndex = matchEnd;
  }

  out += escapedText.slice(cursor);
  return { html: out, lastBook: activeBook, citations };
}

function highlightScriptureLine(escapedText, inheritedBook = "") {
  const cfg = getScriptureStyle(state.user && state.user.studio_config);
  const startBook = String(inheritedBook || "").trim();
  if (!cfg.enabled) {
    return {
      html: escapedText.replace(/\[\[([^\]]+)\]\]/g, "$1").replace(/^\s*&gt;&gt;\s+/, ""),
      lastBook: startBook,
    };
  }

  // Handle explicit >> prefix as full scripture text with individually tappable citations
  if (cfg.match_wrapper && /^\s*&gt;&gt;\s+/.test(escapedText)) {
    const stripped = escapedText.replace(/^\s*&gt;&gt;\s+/, "");
    const scanned = annotateScriptureCitations(stripped, startBook, cfg, { innerOnly: true });
    if (scanned.citations.length === 1) {
      return { html: wrapScriptureSpan(stripped, scanned.citations[0]), lastBook: scanned.lastBook };
    }
    return { html: `<span class="scripture-ref">${scanned.html}</span>`, lastBook: scanned.lastBook };
  }

  // Scope: full_line colors the entire scripture line completely while keeping every citation individually tappable
  if (cfg.scope === "full_line") {
    const hasManualWrap = cfg.match_wrapper && /\[\[[^\]]+\]\]/.test(escapedText);
    const cleaned = cfg.match_wrapper ? escapedText.replace(/\[\[([^\]]+)\]\]/g, "$1") : escapedText;
    const scanned = annotateScriptureCitations(cleaned, startBook, cfg, { innerOnly: true });
    const hasTrigger = hasCustomScriptureTrigger(cleaned, cfg);
    if (hasManualWrap || scanned.citations.length > 0 || hasTrigger) {
      if (scanned.citations.length === 1) {
        return { html: wrapScriptureSpan(cleaned, scanned.citations[0]), lastBook: scanned.lastBook };
      }
      return { html: `<span class="scripture-ref">${scanned.html}</span>`, lastBook: scanned.lastBook };
    }
    return { html: escapedText, lastBook: startBook };
  }

  const tokens = [];
  const stash = (html) => {
    const idx = tokens.length;
    tokens.push(html);
    return `@@SCR_${idx}@@`;
  };

  let out = escapedText;
  let activeBook = startBook;

  // Explicit [[...]] manual scripture wrapper always colors enclosed text completely
  if (cfg.match_wrapper) {
    out = out.replace(/\[\[([^\]]+)\]\]/g, (_, inner) => {
      const innerScan = annotateScriptureCitations(inner, activeBook, cfg, { innerOnly: true });
      activeBook = innerScan.lastBook;
      if (innerScan.citations.length === 1) {
        return stash(wrapScriptureSpan(inner, innerScan.citations[0]));
      }
      return stash(`<span class="scripture-ref">${innerScan.html}</span>`);
    });
  }

  // Sequential single-pass citation scan supporting book-inherited chains (e.g. "Job 33:4; 26:13;" and "John 14:12, 13; ... 23:12")
  const scanned = annotateScriptureCitations(out, activeBook, cfg, {
    includeQuote: cfg.scope === "verse_quote",
    stash,
  });
  out = scanned.html;
  activeBook = scanned.lastBook;

  // Custom trigger words/prefixes
  const customList = parseCustomScriptureTriggers(cfg.custom_triggers);
  for (const trig of customList) {
    const esc = escapeRegExpLiteral(trig);
    if (/:$/.test(trig)) {
      out = out.replace(new RegExp(`((?:^|\\s)${esc}.*)$`, "i"), (match) => {
        const leadingWs = (match.match(/^\s*/) || [""])[0];
        const body = match.trim();
        return leadingWs + stash(`<span class="scripture-ref">${body}</span>`);
      });
    } else {
      out = out.replace(new RegExp(`\\b(${esc})\\b`, "gi"), (match) => stash(wrapScriptureSpan(match, "")));
    }
  }

  return {
    html: out.replace(/@@SCR_(\d+)@@/g, (_, i) => tokens[parseInt(i, 10)] || ""),
    lastBook: activeBook,
  };
}

function highlightScriptureRefs(escapedText, inheritedBook = "") {
  return highlightScriptureLine(escapedText, inheritedBook).html;
}

function highlightScripturePreview(rawSnippet) {
  const lines = String(rawSnippet || "").split(/\r?\n/);
  let runningBook = "";
  const parts = [];
  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed) continue;
    const res = highlightScriptureLine(escapeHtml(trimmed), runningBook);
    runningBook = res.lastBook;
    parts.push(res.html);
  }
  return parts.join(" ");
}

function formatInlineMarkdownWithBook(escapedLine, inheritedBook = "") {
  const scr = highlightScriptureLine(escapedLine, inheritedBook);
  const html = scr.html
    .replace(/\{color:(#[0-9a-fA-F]{6})\}([\s\S]*?)\{\/color\}/g, '<span class="fmt-text-color" style="color:$1">$2</span>')
    .replace(/==(yellow|mint|coral|sky|lavender):([^=]+)==/g, '<mark class="hl-mark hl-$1">$2</mark>')
    .replace(/==([^=]+)==/g, '<mark class="hl-mark hl-yellow">$1</mark>')
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/\*([^*]+)\*/g, "<em>$1</em>")
    .replace(/(^|\s)(#[A-Za-z][A-Za-z0-9_-]{1,30})/g, '$1<span class="fmt-tag">$2</span>')
    .replace(/(^|\s)(@[A-Z][A-Za-z0-9_-]{1,30})/g, '$1<button type="button" class="fmt-mention fmt-mention-btn" data-open-person="$2" title="Open Relationship Memory Card">$2</button>');
  return { html, lastBook: scr.lastBook };
}

function formatInlineMarkdown(escapedLine, inheritedBook = "") {
  return formatInlineMarkdownWithBook(escapedLine, inheritedBook).html;
}

function renderFormattedText(raw) {
  const lines = String(raw || "").split(/\r?\n/);
  const html = [];
  let inOl = false;
  let inUl = false;
  let lastBookInEntry = "";

  const closeLists = () => {
    if (inOl) { html.push("</ol>"); inOl = false; }
    if (inUl) { html.push("</ul>"); inUl = false; }
  };

  const renderInline = (plainText) => {
    const res = formatInlineMarkdownWithBook(escapeHtml(plainText), lastBookInEntry);
    lastBookInEntry = res.lastBook;
    return res.html;
  };

  lines.forEach((line) => {
    const trimmed = line.trim();
    if (!trimmed) {
      closeLists();
      return;
    }

    const numMatch = trimmed.match(/^(\d+)\.\s+(.*)$/);
    const checkMatch = trimmed.match(/^-\s+\[([ xX])\]\s+(.*)$/);
    const bulletMatch = !checkMatch && trimmed.match(/^[-*]\s+(.*)$/);
    const headingMatch = trimmed.match(/^#{1,3}\s+(.*)$/);
    const quoteMatch = trimmed.match(/^>\s+(.*)$/);

    if (numMatch) {
      if (inUl) { html.push("</ul>"); inUl = false; }
      if (!inOl) { html.push("<ol>"); inOl = true; }
      html.push(`<li>${renderInline(numMatch[2])}</li>`);
    } else if (checkMatch) {
      if (inOl) { html.push("</ol>"); inOl = false; }
      if (!inUl) { html.push("<ul>"); inUl = true; }
      const checked = checkMatch[1].toLowerCase() === "x";
      html.push(`<li class="fmt-check-item"><span class="fmt-check-box">${checked ? "✓" : ""}</span><span>${renderInline(checkMatch[2])}</span></li>`);
    } else if (bulletMatch) {
      if (inOl) { html.push("</ol>"); inOl = false; }
      if (!inUl) { html.push("<ul>"); inUl = true; }
      html.push(`<li>${renderInline(bulletMatch[1])}</li>`);
    } else if (headingMatch) {
      closeLists();
      html.push(`<h4>${renderInline(headingMatch[1])}</h4>`);
    } else if (quoteMatch) {
      closeLists();
      html.push(`<blockquote>${renderInline(quoteMatch[1])}</blockquote>`);
    } else {
      closeLists();
      html.push(`<p>${renderInline(trimmed)}</p>`);
    }
  });

  closeLists();
  return html.join("") || '<p class="muted-label">Empty entry.</p>';
}

function applyFormat(textarea, action) {
  if (!textarea) return;
  const start = textarea.selectionStart;
  const end = textarea.selectionEnd;
  const text = textarea.value;
  const selected = text.slice(start, end);

  const insertWrapped = (before, after, placeholder) => {
    const content = selected || placeholder;
    const replacement = `${before}${content}${after}`;
    textarea.setRangeText(replacement, start, end, "select");
    textarea.focus();
  };

  const prefixLines = (prefixFn) => {
    const lineStart = text.lastIndexOf("\n", Math.max(0, start - 1)) + 1;
    const lineEndIdx = text.indexOf("\n", end);
    const lineEnd = lineEndIdx === -1 ? text.length : lineEndIdx;
    const block = text.slice(lineStart, lineEnd);
    const lines = block.split("\n");
    const updated = lines.map((line, i) => prefixFn(line, i)).join("\n");
    textarea.setRangeText(updated, lineStart, lineEnd, "end");
    textarea.focus();
  };

  if (action === "bold") insertWrapped("**", "**", "bold text");
  else if (action === "italic") insertWrapped("*", "*", "italic text");
  else if (action === "heading") prefixLines((l) => (l.startsWith("### ") ? l : `### ${l || "Heading"}`));
  else if (action === "number") prefixLines((l, i) => `${i + 1}. ${l.replace(/^\d+\.\s+/, "")}`);
  else if (action === "bullet") prefixLines((l) => `- ${l.replace(/^[-*]\s+/, "")}`);
  else if (action === "check") prefixLines((l) => `- [ ] ${l.replace(/^-\s+\[[ xX]\]\s+/, "")}`);
  else if (action === "quote") prefixLines((l) => `> ${l.replace(/^>\s+/, "")}`);
  else if (action === "scripture") insertWrapped("[[", "]]", "Joh 16:2 Scripture verse");
  textarea.dispatchEvent(new Event("input"));
}

function applyTextColor(textarea, hexColor = "#C92A2A") {
  if (!textarea) return;
  const safeHex = /^#[0-9a-fA-F]{6}$/.test(String(hexColor || "")) ? hexColor : "#C92A2A";
  const start = textarea.selectionStart;
  const end = textarea.selectionEnd;
  const selected = textarea.value.slice(start, end) || "colored text";
  const replacement = `{color:${safeHex}}${selected}{/color}`;
  textarea.setRangeText(replacement, start, end, "select");
  textarea.focus();
  textarea.dispatchEvent(new Event("input"));
}

function applyHighlight(textarea, color = "yellow") {
  if (!textarea) return;
  const safeColor = ["yellow", "mint", "coral", "sky", "lavender"].includes(color) ? color : "yellow";
  const start = textarea.selectionStart;
  const end = textarea.selectionEnd;
  const selected = textarea.value.slice(start, end) || "highlighted note";
  const replacement = `==${safeColor}:${selected}==`;
  textarea.setRangeText(replacement, start, end, "select");
  textarea.focus();
  textarea.dispatchEvent(new Event("input"));
}

function handleFormattedKeydown(ev) {
  const ta = ev.target;
  if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === "b") {
    ev.preventDefault();
    applyFormat(ta, "bold");
    return;
  }
  if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === "i") {
    ev.preventDefault();
    applyFormat(ta, "italic");
    return;
  }
  if (ev.key !== "Enter" || ev.shiftKey) return;

  const pos = ta.selectionStart;
  if (pos !== ta.selectionEnd) return;
  const lineStart = ta.value.lastIndexOf("\n", Math.max(0, pos - 1)) + 1;
  const currentLine = ta.value.slice(lineStart, pos);

  const numMatch = currentLine.match(/^(\d+)\.\s+(.*)$/);
  const checkMatch = currentLine.match(/^-\s+\[[ xX]\]\s+(.*)$/);
  const bulletMatch = !checkMatch && currentLine.match(/^-\s+(.*)$/);

  if (numMatch) {
    ev.preventDefault();
    if (!numMatch[2].trim()) {
      ta.setRangeText("", lineStart, pos, "end");
    } else {
      const nextNum = parseInt(numMatch[1], 10) + 1;
      ta.setRangeText(`\n${nextNum}. `, pos, pos, "end");
    }
  } else if (checkMatch) {
    ev.preventDefault();
    if (!checkMatch[1].trim()) {
      ta.setRangeText("", lineStart, pos, "end");
    } else {
      ta.setRangeText("\n- [ ] ", pos, pos, "end");
    }
  } else if (bulletMatch) {
    ev.preventDefault();
    if (!bulletMatch[1].trim()) {
      ta.setRangeText("", lineStart, pos, "end");
    } else {
      ta.setRangeText("\n- ", pos, pos, "end");
    }
  }
}

function toast(message) {
  const root = $("toast-root");
  const el = document.createElement("div");
  el.className = "toast";
  el.textContent = message;
  root.appendChild(el);
  setTimeout(() => el.remove(), 3000);
}

function softHaptic(ms = 12) {
  if (navigator.vibrate) {
    try { navigator.vibrate(ms); } catch (_) {}
  }
}

function celebrateSpark(anchorEl) {
  if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const root = $("celebrate-root");
  if (!root) return;
  const rect = anchorEl && anchorEl.getBoundingClientRect
    ? anchorEl.getBoundingClientRect()
    : { left: window.innerWidth / 2, top: window.innerHeight / 3, width: 0, height: 0 };
  const cx = rect.left + rect.width / 2;
  const cy = rect.top + rect.height / 2;
  const palette = ["#D95D39", "#169873", "#E8A838", "#7C5CFF", "#E05286", "#1D6FA5"];

  for (let i = 0; i < 12; i += 1) {
    const dot = document.createElement("span");
    dot.className = "spark-dot";
    const angle = (Math.PI * 2 * i) / 12 + (Math.random() * 0.35);
    const dist = 28 + Math.random() * 44;
    dot.style.left = `${cx}px`;
    dot.style.top = `${cy}px`;
    dot.style.background = palette[i % palette.length];
    dot.style.setProperty("--dx", `${Math.cos(angle) * dist}px`);
    dot.style.setProperty("--dy", `${Math.sin(angle) * dist - 14}px`);
    root.appendChild(dot);
    setTimeout(() => dot.remove(), 750);
  }
}

const SLIDER_DESCRIPTORS = {
  energy: ["Low", "Gentle", "Steady", "Strong", "Peak"],
  clarity: ["Foggy", "Hazy", "Steady", "Sharp", "Crystal"],
  mood: ["Heavy", "Quiet", "Steady", "Bright", "Radiant"],
  focus: ["Scattered", "Drifting", "Steady", "Locked", "Deep Flow"],
  stress: ["Calm", "Light", "Moderate", "Elevated", "High"],
  fulfillment: ["Low", "Fair", "Steady", "Rewarding", "Thriving"],
};

function updateSliderDescriptor(key, val) {
  const num = Math.max(1, Math.min(5, parseInt(val, 10) || 3));
  const vEl = $(`v-${key}`);
  const lEl = $(`l-${key}`);
  if (vEl) vEl.textContent = num;
  if (lEl && SLIDER_DESCRIPTORS[key]) {
    lEl.textContent = SLIDER_DESCRIPTORS[key][num - 1];
  }
}

function autoSizeTextarea(el) {
  if (!el || el.tagName !== "TEXTAREA") return;
  el.style.height = "auto";
  if (el.scrollHeight > 0) {
    el.style.height = `${el.scrollHeight}px`;
  } else {
    el.style.height = "";
  }
}

function refreshAutoWrapFields(root = document) {
  root.querySelectorAll("textarea.auto-wrap-field, #capture-input, .edit-capture-textarea").forEach(autoSizeTextarea);
}

function activeOfflineUserId() {
  return (state.user && state.user.id) || "anon";
}

function memCacheKey(path) {
  return `${activeOfflineUserId()}::${path}`;
}

function memCacheGet(path) {
  const entry = state.memCache.get(memCacheKey(path));
  if (!entry) return null;
  if (Date.now() - entry.ts > 60000) {
    state.memCache.delete(memCacheKey(path));
    return null;
  }
  return entry.value;
}

function memCacheSet(path, value) {
  if (state.memCache.size > 120) state.memCache.clear();
  state.memCache.set(memCacheKey(path), { ts: Date.now(), value });
}

function memCacheInvalidateAll() {
  state.memCache.clear();
}

function describeQueuedItem(item) {
  if (item && item.label) return item.label;
  let parsed = {};
  try { parsed = item && item.body ? JSON.parse(item.body) : {}; } catch (_) {}
  const p = (item && item.path) || "";
  const m = (item && item.method) || "";
  if (p === "/api/journal/captures" && m === "POST") {
    const snippet = String(parsed.raw_text || parsed.transcript || "Journal entry").split(/\r?\n/)[0].slice(0, 64);
    return `Journal entry (${parsed.entry_date || "Today"}): ${snippet}`;
  }
  if (p === "/api/journal/chapter" && m === "PUT") {
    return `Daily Pulse (${parsed.entry_date || "Today"})`;
  }
  if (p.startsWith("/api/journal/captures/") && m === "PATCH") {
    return p.endsWith("/pin") ? "Pin toggle" : "Entry edit";
  }
  if (p.startsWith("/api/journal/captures/") && m === "DELETE") {
    return "Entry removal";
  }
  if (p.startsWith("/api/journal/decisions")) {
    return parsed.title ? `Decision: ${String(parsed.title).slice(0, 50)}` : "Decision update";
  }
  if (p.startsWith("/api/studio/preferences")) {
    return "Design Studio preferences";
  }
  return "Pending journal update";
}

function clearSyncRetryTimer() {
  if (state.syncRetryTimer) {
    clearTimeout(state.syncRetryTimer);
    state.syncRetryTimer = null;
  }
}

function scheduleSmartSyncRetry() {
  clearSyncRetryTimer();
  if (!navigator.onLine || state.syncNeedsAuth || !state.user) return;
  const delays = [4000, 10000, 25000, 60000];
  const delay = delays[Math.min(state.syncRetryCount, delays.length - 1)];
  state.syncRetryCount += 1;
  state.syncRetryTimer = setTimeout(() => {
    state.syncRetryTimer = null;
    if (navigator.onLine && state.user && !state.isSyncing && !state.syncNeedsAuth) {
      syncOfflineQueue(false);
    }
  }, delay);
}

function flashSyncedPill() {
  state.syncJustSynced = true;
  if (state.syncJustSyncedTimer) clearTimeout(state.syncJustSyncedTimer);
  updateSyncStatusPill();
  state.syncJustSyncedTimer = setTimeout(() => {
    state.syncJustSynced = false;
    state.syncJustSyncedTimer = null;
    updateSyncStatusPill();
  }, 2600);
}

async function updateSyncStatusPill() {
  const pill = $("btn-sync-status");
  if (!pill) return;
  const offline = !navigator.onLine;
  const queued = (window.LPJOffline && state.user)
    ? await window.LPJOffline.queueList(state.user.id)
    : [];
  const count = queued.length;

  pill.classList.remove("offline", "syncing", "synced", "attention");
  if (state.isSyncing) {
    const prog = state.syncProgress;
    pill.textContent = prog && prog.total > 1
      ? `Syncing ${prog.current} of ${prog.total}...`
      : `Syncing (${Math.max(1, count)})...`;
    pill.classList.add("syncing");
    pill.classList.remove("hidden");
  } else if (state.syncNeedsAuth && count > 0) {
    pill.textContent = `Sign in to sync (${count})`;
    pill.classList.add("attention");
    pill.classList.remove("hidden");
  } else if (offline) {
    pill.textContent = count ? `Offline ; ${count} saved locally` : "Offline Mode";
    pill.classList.add("offline");
    pill.classList.remove("hidden");
  } else if (count > 0) {
    pill.textContent = state.syncLastError
      ? `Sync paused ; ${count} waiting`
      : `Syncing soon (${count})`;
    if (state.syncLastError) pill.classList.add("attention");
    pill.classList.remove("hidden");
  } else if (state.syncJustSynced) {
    pill.textContent = "✓ Synced";
    pill.classList.add("synced");
    pill.classList.remove("hidden");
  } else {
    pill.classList.add("hidden");
  }

  const syncModal = $("sync-modal");
  if (syncModal && !syncModal.classList.contains("hidden")) {
    renderSyncModal(queued);
  }
}

async function renderSyncModal(preloadedItems = null) {
  const listEl = $("sync-queue-list");
  const chip = $("sync-conn-chip");
  const sub = $("sync-modal-subtitle");
  const banner = $("sync-pause-banner");
  const clearFailedBtn = $("btn-sync-clear-failed");
  const syncNowBtn = $("btn-sync-now");
  if (!listEl) return;

  const items = preloadedItems != null
    ? preloadedItems
    : ((window.LPJOffline && state.user) ? await window.LPJOffline.queueList(state.user.id) : []);

  const online = navigator.onLine;
  if (chip) {
    chip.textContent = state.isSyncing ? "Syncing..." : online ? "Online" : "Offline";
  }
  if (sub) {
    const lastStr = state.syncLastSuccessAt
      ? ` Last synced at ${new Date(state.syncLastSuccessAt).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}.`
      : "";
    sub.textContent = items.length
      ? `${items.length} ${items.length === 1 ? "item is" : "items are"} safely stored on this device and visible in your stream.${lastStr}`
      : `All entries are safely synced with the database.${lastStr}`;
  }

  if (banner) {
    if (state.syncNeedsAuth) {
      banner.textContent = "Your session expired; sign in again and your pending entries will sync automatically.";
      banner.classList.remove("hidden");
    } else if (!online) {
      banner.textContent = "You are offline. Keep writing normally; changes sync automatically as soon as you reconnect.";
      banner.classList.remove("hidden");
    } else if (state.syncLastError) {
      banner.textContent = `Sync paused: ${state.syncLastError}`;
      banner.classList.remove("hidden");
    } else {
      banner.classList.add("hidden");
    }
  }

  const hasFailed = items.some((it) => Boolean(it.lastError));
  if (clearFailedBtn) clearFailedBtn.classList.toggle("hidden", !hasFailed);
  if (syncNowBtn) {
    syncNowBtn.disabled = state.isSyncing || !online || !items.length;
    syncNowBtn.textContent = state.isSyncing ? "Syncing..." : "Sync Now";
  }

  if (!items.length) {
    listEl.innerHTML = '<p class="muted-label">No pending items waiting to sync.</p>';
    return;
  }

  listEl.innerHTML = items
    .map((item) => {
      const timeStr = new Date(item.createdAt || Date.now()).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
      const attemptsNote = item.attempts ? ` ; ${item.attempts} ${item.attempts === 1 ? "attempt" : "attempts"}` : "";
      return `
        <div class="sync-item-card">
          <div>
            <strong>${escapeHtml(describeQueuedItem(item))}</strong>
            <div class="muted-label">Saved locally at ${escapeHtml(timeStr)}${escapeHtml(attemptsNote)}</div>
            ${item.lastError ? `<div class="sync-item-error">${escapeHtml(item.lastError)}</div>` : ""}
          </div>
          <div class="btn-group">
            <button type="button" class="btn btn-secondary btn-sm" data-sync-item="${escapeHtml(item.id)}" ${!online || state.isSyncing ? "disabled" : ""}>Retry</button>
            <button type="button" class="btn btn-ghost btn-sm" data-drop-sync-item="${escapeHtml(item.id)}">Discard</button>
          </div>
        </div>`;
    })
    .join("");
}

async function openSyncModal() {
  const modal = $("sync-modal");
  if (!modal) return;
  await renderSyncModal();
  modal.classList.remove("hidden");
}

function closeSyncModal() {
  const modal = $("sync-modal");
  if (modal) modal.classList.add("hidden");
}

async function fetchWithTimeout(url, options = {}, timeoutMs = 20000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, Object.assign({}, options, { signal: controller.signal }));
  } finally {
    clearTimeout(timer);
  }
}

async function buildPendingCaptureCards(targetDate = null) {
  if (!window.LPJOffline || !state.user) return [];
  const items = await window.LPJOffline.queueList(state.user.id);
  const pending = [];
  for (const item of items) {
    if (item.path !== "/api/journal/captures" || item.method !== "POST") continue;
    let parsed = {};
    try { parsed = item.body ? JSON.parse(item.body) : {}; } catch (_) {}
    const entryDate = parsed.entry_date || state.activeDate;
    if (targetDate && entryDate !== targetDate) continue;
    const rawText = String(parsed.raw_text || parsed.transcript || "").trim();
    if (!rawText) continue;
    const pId = parsed.pillar_hint || (parsed.domain === "business" ? "work_business" : "mind");
    pending.push({
      id: `pending-${item.id}`,
      _offlineQueued: true,
      _pendingQueueId: item.id,
      entry_date: entryDate,
      captured_at: new Date(item.createdAt || Date.now()).toISOString(),
      modality: parsed.modality || "text",
      raw_text: rawText,
      transcript: parsed.transcript || null,
      media_url: parsed.media_url || null,
      audio_duration_sec: parsed.audio_duration_sec || null,
      domain: parsed.domain || "personal",
      visibility: parsed.visibility || "private",
      enrichment_status: "queued",
      sentiment_score: 0,
      is_pinned: false,
      signals: [
        {
          id: `psig-${item.id}`,
          capture_id: `pending-${item.id}`,
          entry_date: entryDate,
          pillar: pId,
          domain: parsed.domain || "personal",
          signal_type: "pending_sync",
          title: rawText.slice(0, 80),
          detail: rawText,
          sentiment: 0,
          energy_impact: 0,
          business_value_score: 0,
          status: "active",
          tags: ["pending-sync"],
        },
      ],
    });
  }
  return pending.reverse();
}

async function syncOfflineQueue(showToast = true, options = {}) {
  if (!navigator.onLine || !window.LPJOffline || !state.user || state.isSyncing) {
    await updateSyncStatusPill();
    return;
  }
  const allItems = await window.LPJOffline.queueList(state.user.id);
  const items = options.onlyItemId != null
    ? allItems.filter((it) => it.id === options.onlyItemId)
    : allItems;
  if (!items.length) {
    state.syncLastError = "";
    state.syncNeedsAuth = false;
    state.syncRetryCount = 0;
    clearSyncRetryTimer();
    await updateSyncStatusPill();
    return;
  }

  clearSyncRetryTimer();
  state.isSyncing = true;
  state.syncNeedsAuth = false;
  state.syncLastError = "";
  state.syncProgress = { current: 1, total: items.length };
  await updateSyncStatusPill();

  let synced = 0;
  let droppedInvalid = 0;
  let failureReason = "";
  let networkDropped = false;
  try {
    // Refresh live CSRF token before replaying queued writes
    const freshMe = await fetchWithTimeout(
      "/api/auth/me",
      { credentials: "same-origin", cache: "no-store" },
      10000
    );
    if (freshMe.ok) {
      const profile = await freshMe.json();
      state.csrfToken = profile.csrf_token || state.csrfToken;
    } else if (freshMe.status === 401) {
      state.syncNeedsAuth = true;
      failureReason = "Session expired; sign in again to sync pending entries.";
    }

    if (!failureReason) {
      for (let idx = 0; idx < items.length; idx += 1) {
        const item = items[idx];
        state.syncProgress = { current: idx + 1, total: items.length };
        await updateSyncStatusPill();

        const headers = { "Content-Type": "application/json" };
        if (state.csrfToken) headers["X-CSRF-Token"] = state.csrfToken;
        let bodyToSend = item.body || undefined;
        if (item.path === "/api/journal/captures" && item.method === "POST" && bodyToSend) {
          try {
            const parsedBody = JSON.parse(bodyToSend);
            parsedBody.extraction_mode = "instant";
            parsedBody.defer_enrichment = false;
            bodyToSend = JSON.stringify(parsedBody);
          } catch (_) {}
        }

        try {
          const res = await fetchWithTimeout(
            item.path,
            {
              method: item.method,
              credentials: "same-origin",
              headers,
              body: bodyToSend,
            },
            15000
          );
          if (res.ok || res.status === 404 || res.status === 409) {
            await window.LPJOffline.queueDelete(item.id);
            if (res.ok) synced += 1;
          } else if (res.status === 400 || res.status === 422) {
            await window.LPJOffline.queueDelete(item.id);
            droppedInvalid += 1;
          } else if (res.status === 401 || res.status === 403) {
            state.syncNeedsAuth = true;
            failureReason = "Session expired; sign in again to sync pending entries.";
            await window.LPJOffline.queueUpdate(item.id, {
              attempts: (item.attempts || 0) + 1,
              lastAttemptAt: Date.now(),
              lastError: failureReason,
            });
            break;
          } else {
            const errData = await res.json().catch(() => ({}));
            const msg = errData.detail || `Server returned HTTP ${res.status}.`;
            failureReason = msg;
            await window.LPJOffline.queueUpdate(item.id, {
              attempts: (item.attempts || 0) + 1,
              lastAttemptAt: Date.now(),
              lastError: msg,
            });
            // Continue attempting other independent items instead of jamming the whole queue
          }
        } catch (itemErr) {
          const msg = itemErr && itemErr.name === "AbortError"
            ? "Request timed out; will retry automatically."
            : "Connection interrupted; entries stay safe on this device.";
          failureReason = msg;
          networkDropped = true;
          await window.LPJOffline.queueUpdate(item.id, {
            attempts: (item.attempts || 0) + 1,
            lastAttemptAt: Date.now(),
            lastError: msg,
          });
          break;
        }
      }
    }
  } catch (err) {
    networkDropped = true;
    failureReason = err && err.name === "AbortError"
      ? "Sync timed out; retrying automatically."
      : "Connection interrupted; entries stay safe locally until online.";
  } finally {
    state.isSyncing = false;
    state.syncProgress = null;
    state.syncLastError = failureReason;
    if (synced > 0) {
      state.syncLastSuccessAt = Date.now();
    }
    const remaining = await window.LPJOffline.queueList(state.user.id);
    if (remaining.length === 0) {
      state.syncLastError = "";
      state.syncNeedsAuth = false;
      state.syncRetryCount = 0;
      clearSyncRetryTimer();
      if (synced > 0) flashSyncedPill();
    } else if (!state.syncNeedsAuth && navigator.onLine) {
      scheduleSmartSyncRetry();
    }
    await updateSyncStatusPill();
  }

  if (synced > 0) {
    if (showToast) toast(`Synced ${synced} ${synced === 1 ? "entry" : "entries"} cleanly.`);
    if (!state.editingCaptureId) {
      await loadChapter();
      if (state.activeView === "stream") {
        if (state.streamStage === "reader") await loadStreamPage(true, state.selectedCaptureId);
        else await loadBookshelfSummary();
      } else if (state.activeView === "analytics") {
        await loadPersonalAnalytics();
      } else if (state.activeView === "business") {
        await loadBusinessCockpit();
      }
    }
  } else if (droppedInvalid > 0 && showToast) {
    toast(`Cleared ${droppedInvalid} invalid queued ${droppedInvalid === 1 ? "item" : "items"}.`);
    await loadChapter();
  } else if (failureReason && showToast && !networkDropped) {
    toast(`Sync paused: ${failureReason}`);
  }
}

function isQueueableOfflineWrite(path, method, body) {
  if (!method || method === "GET" || body instanceof FormData) return false;
  return (
    path.startsWith("/api/journal/captures") ||
    path.startsWith("/api/journal/chapter") ||
    path.startsWith("/api/journal/decisions") ||
    path.startsWith("/api/journal/signals") ||
    path.startsWith("/api/studio/preferences")
  );
}

async function applyOptimisticOfflineWrite(path, method, bodyStr) {
  const uid = activeOfflineUserId();
  let parsed = {};
  try { parsed = bodyStr ? JSON.parse(bodyStr) : {}; } catch (_) {}

  if (path === "/api/journal/chapter" && method === "PUT" && parsed.entry_date) {
    const chapterPath = `/api/journal/chapter/${parsed.entry_date}`;
    const existing = (await window.LPJOffline.cacheGet(uid, chapterPath)) || {
      id: "offline-chapter",
      entry_date: parsed.entry_date,
      top_outcomes: [],
      captures: [],
    };
    const merged = Object.assign({}, existing, parsed);
    await window.LPJOffline.cachePut(uid, chapterPath, merged);
    return merged;
  }

  if (path === "/api/journal/captures" && method === "POST") {
    const targetDate = parsed.entry_date || state.activeDate;
    const chapterPath = `/api/journal/chapter/${targetDate}`;
    const existing = (await window.LPJOffline.cacheGet(uid, chapterPath)) || {
      id: "offline-chapter",
      entry_date: targetDate,
      top_outcomes: [],
      captures: [],
    };
    const offlineCap = {
      id: `offline-${Date.now()}`,
      _offlineQueued: true,
      entry_date: targetDate,
      captured_at: new Date().toISOString(),
      modality: parsed.modality || "text",
      raw_text: parsed.raw_text || "",
      transcript: parsed.transcript || null,
      media_url: null,
      audio_duration_sec: null,
      domain: parsed.domain || "personal",
      visibility: parsed.visibility || "private",
      sentiment_score: 0,
      is_pinned: false,
      signals: [
        {
          id: `osig-${Date.now()}`,
          capture_id: `offline-${Date.now()}`,
          entry_date: targetDate,
          pillar: parsed.pillar_hint || (parsed.domain === "business" ? "work_business" : "mind"),
          domain: parsed.domain || "personal",
          signal_type: "queued",
          title: (parsed.raw_text || "").slice(0, 80),
          detail: parsed.raw_text || "",
          sentiment: 0,
          energy_impact: 0,
          business_value_score: 0,
          status: "active",
          tags: ["offline-queued"],
        },
      ],
    };
    existing.captures = [offlineCap].concat(existing.captures || []);
    await window.LPJOffline.cachePut(uid, chapterPath, existing);
    return offlineCap;
  }

  if (path.startsWith("/api/journal/captures/") && method === "PATCH" && !path.endsWith("/pin")) {
    const capId = path.split("/").pop();
    const matchInStream = Array.isArray(state.streamEntries)
      ? state.streamEntries.find((c) => c.id === capId)
      : null;
    const matchInChapter = (state.chapter && Array.isArray(state.chapter.captures))
      ? state.chapter.captures.find((c) => c.id === capId)
      : null;
    const baseCap = matchInStream || matchInChapter;
    if (baseCap) {
      const nextPillar = parsed.pillar_hint || getCapturePrimaryPillar(baseCap);
      const nextDomain = parsed.domain || baseCap.domain || "personal";
      const nextText = typeof parsed.raw_text === "string" ? parsed.raw_text : (baseCap.raw_text || "");
      const nextSignals = (Array.isArray(baseCap.signals) && baseCap.signals.length)
        ? baseCap.signals.map((s, idx) => (idx === 0 ? Object.assign({}, s, { pillar: nextPillar, domain: nextDomain }) : s))
        : [{
            id: `osig-${Date.now()}`,
            capture_id: capId,
            entry_date: baseCap.entry_date,
            pillar: nextPillar,
            domain: nextDomain,
            signal_type: "reflection",
            title: nextText.slice(0, 80),
            detail: nextText,
            sentiment: 0,
            energy_impact: 0,
            business_value_score: 0,
            status: "active",
            tags: ["offline-queued"],
          }];
      const updatedOffline = Object.assign({}, baseCap, {
        raw_text: nextText,
        domain: nextDomain,
        visibility: parsed.visibility || baseCap.visibility || "private",
        signals: nextSignals,
        _offlineQueued: true,
      });
      if (baseCap.entry_date) {
        const chapterPath = `/api/journal/chapter/${baseCap.entry_date}`;
        const cachedChap = await window.LPJOffline.cacheGet(uid, chapterPath);
        if (cachedChap && Array.isArray(cachedChap.captures)) {
          cachedChap.captures = cachedChap.captures.map((c) => (c.id === capId ? updatedOffline : c));
          await window.LPJOffline.cachePut(uid, chapterPath, cachedChap);
        }
      }
      return updatedOffline;
    }
  }

  if (path === "/api/studio/preferences" && method === "PATCH") {
    const nextStudio = parsed.studio_config
      ? Object.assign({}, state.user.studio_config, parsed.studio_config)
      : state.user.studio_config;
    const nextPillars = parsed.pillars_config || state.user.pillars_config;
    if (state.user) {
      state.user.studio_config = nextStudio;
      state.user.pillars_config = nextPillars;
      await window.LPJOffline.cachePut("global", "__last_profile__", state.user);
    }
    return { studio_config: nextStudio, pillars_config: nextPillars };
  }

  return { status: "queued_offline" };
}

async function api(path, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const headers = Object.assign({}, options.headers || {});
  if (state.csrfToken && method !== "GET") {
    headers["X-CSRF-Token"] = state.csrfToken;
  }
  if (options.body && !(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }

  try {
    if (!navigator.onLine) {
      throw new TypeError("Browser is offline.");
    }
    const timeoutMs = options.timeoutMs || (method === "GET" ? 20000 : 22000);
    const fetchOpts = Object.assign({ credentials: "same-origin", cache: "no-store" }, options, { headers });
    delete fetchOpts.timeoutMs;
    let res;
    try {
      res = await fetchWithTimeout(path, fetchOpts, timeoutMs);
    } catch (firstErr) {
      // Quietly retry once after 650ms for transient cloud hiccups before falling back to offline queue
      const transient = navigator.onLine && (firstErr instanceof TypeError || (firstErr && firstErr.name === "AbortError"));
      if (transient && isQueueableOfflineWrite(path, method, options.body)) {
        await new Promise((r) => setTimeout(r, 650));
        res = await fetchWithTimeout(path, fetchOpts, timeoutMs);
      } else {
        throw firstErr;
      }
    }
    if (res.status === 204) return null;
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.detail || `Request failed (HTTP ${res.status}).`);
    }
    if (method === "GET") {
      memCacheSet(path, data);
      if (window.LPJOffline) {
        const uid = path.startsWith("/api/studio/catalog") ? "global" : activeOfflineUserId();
        window.LPJOffline.cachePut(uid, path, data);
        if (path === "/api/auth/me" && data && data.id) {
          window.LPJOffline.cachePut("global", "__last_profile__", data);
        }
      }
    } else if (path !== "/api/journal/suggest" && path !== "/api/journal/card-descriptions" && path !== "/api/analytics/ask") {
      memCacheInvalidateAll();
    }
    return data;
  } catch (err) {
    const isNetworkErr = !navigator.onLine || err instanceof TypeError || (err && err.name === "AbortError");
    if (!isNetworkErr || !window.LPJOffline) {
      throw err;
    }

    if (method === "GET") {
      const uid = path.startsWith("/api/studio/catalog") ? "global" : activeOfflineUserId();
      const cached = await window.LPJOffline.cacheGet(uid, path);
      if (cached !== null) {
        updateSyncStatusPill();
        return cached;
      }
      if (path.startsWith("/api/journal/chapter/")) {
        const entryDate = path.split("/").pop();
        updateSyncStatusPill();
        return { id: "", entry_date: entryDate, top_outcomes: [], captures: [] };
      }
      if (path === "/api/auth/me") {
        const lastProfile = await window.LPJOffline.cacheGet("global", "__last_profile__");
        if (lastProfile) {
          updateSyncStatusPill();
          return lastProfile;
        }
      }
      throw new Error("Offline; this view has not been cached yet.");
    }

    if (isQueueableOfflineWrite(path, method, options.body) && state.user) {
      const bodyStr = typeof options.body === "string" ? options.body : null;
      const qId = await window.LPJOffline.queueAdd(state.user.id, {
        path,
        method,
        body: bodyStr,
        label: describeQueuedItem({ path, method, body: bodyStr }),
      });
      const optimistic = await applyOptimisticOfflineWrite(path, method, bodyStr);
      if (optimistic && typeof optimistic === "object") {
        optimistic._offlineQueued = true;
        optimistic._pendingQueueId = qId;
      }
      state.syncRetryCount = 0;
      if (navigator.onLine) {
        scheduleSmartSyncRetry();
      }
      await updateSyncStatusPill();
      toast(
        navigator.onLine
          ? "Saved on device; retrying sync automatically."
          : "Saved locally; will sync automatically when online."
      );
      return optimistic;
    }

    throw new Error("Offline; connect to the internet to complete this action.");
  }
}

function defaultFestiveSeasonPrefs() {
  return {
    mode: "auto",
    last_active_mode: "auto",
    manual_season_id: "christmas",
    apply_colors: true,
    show_decorations: true,
    show_prompt: true,
    custom_seasons: [],
    season_overrides: {},
    disabled_seasons: [],
  };
}

function getFestiveSeasonPrefs(studioConfig) {
  const base = defaultFestiveSeasonPrefs();
  const raw = (studioConfig && studioConfig.festive_season) || {};
  return {
    mode: ["off", "auto", "manual"].includes(raw.mode) ? raw.mode : base.mode,
    last_active_mode: ["auto", "manual"].includes(raw.last_active_mode) ? raw.last_active_mode : "auto",
    manual_season_id: raw.manual_season_id || base.manual_season_id,
    apply_colors: raw.apply_colors !== false,
    show_decorations: raw.show_decorations !== false,
    show_prompt: raw.show_prompt !== false,
    custom_seasons: Array.isArray(raw.custom_seasons) ? raw.custom_seasons : [],
    season_overrides: raw.season_overrides && typeof raw.season_overrides === "object" ? raw.season_overrides : {},
    disabled_seasons: Array.isArray(raw.disabled_seasons) ? raw.disabled_seasons : [],
  };
}

function hexToSeasonTint(hex, alpha = 0.14) {
  const clean = String(hex || "").replace(/^#/, "");
  if (!/^[0-9a-fA-F]{6}$/.test(clean)) return `rgba(29, 107, 79, ${alpha})`;
  const r = parseInt(clean.slice(0, 2), 16);
  const g = parseInt(clean.slice(2, 4), 16);
  const b = parseInt(clean.slice(4, 6), 16);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

function mmddMatchesDate(startMmdd, endMmdd, isoDateStr) {
  const re = /^(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$/;
  if (!re.test(String(startMmdd || "")) || !re.test(String(endMmdd || ""))) return false;
  const mmdd = String(isoDateStr || localIsoDate()).slice(5, 10);
  if (startMmdd <= endMmdd) {
    return mmdd >= startMmdd && mmdd <= endMmdd;
  }
  // Year-wrap window such as 12-31 to 01-05
  return mmdd >= startMmdd || mmdd <= endMmdd;
}

function getMergedFestiveSeasons(studioConfig) {
  const prefs = getFestiveSeasonPrefs(studioConfig);
  const cal = (state.catalog && state.catalog.festive_calendar) || null;
  const builtins = (cal && cal.seasons) || (state.catalog && state.catalog.themes && state.catalog.themes.festive_seasons) || [];
  const overrides = prefs.season_overrides || {};

  const mergedBuiltins = builtins.map((b) => {
    const ov = overrides[b.id];
    if (!ov) return Object.assign({ is_builtin: true, is_modified: false }, b);
    const nextColors = Object.assign({}, b.colors || {}, ov.colors || {});
    if (nextColors.primary && !ov.colors?.tint) {
      nextColors.tint = hexToSeasonTint(nextColors.primary);
    }
    return Object.assign({}, b, ov, {
      id: b.id,
      colors: nextColors,
      is_builtin: true,
      is_modified: true,
    });
  });

  const customList = (prefs.custom_seasons || []).map((c) => {
    const nextColors = Object.assign({ primary: "#265999", secondary: "#2B7A5B", accent: "#D9A441" }, c.colors || {});
    if (!nextColors.tint) nextColors.tint = hexToSeasonTint(nextColors.primary);
    return Object.assign({}, c, {
      colors: nextColors,
      is_builtin: false,
      is_modified: false,
    });
  });

  return mergedBuiltins.concat(customList);
}

function resolveActiveFestiveSeason(studioConfig) {
  const prefs = getFestiveSeasonPrefs(studioConfig);
  const cal = (state.catalog && state.catalog.festive_calendar) || null;
  const seasons = getMergedFestiveSeasons(studioConfig);
  const disabledSet = new Set(prefs.disabled_seasons || []);
  const enabledSeasons = seasons.filter((s) => !disabledSet.has(s.id));
  const todayIso = localIsoDate();
  let autoId = (cal && cal.active_season_id) || "christmas";

  // Custom seasons or user-edited date windows take precedence on matching dates in Auto mode (ignoring disabled seasons)
  const customMatch = enabledSeasons.find(
    (s) => !s.is_builtin && s.start_mmdd && s.end_mmdd && mmddMatchesDate(s.start_mmdd, s.end_mmdd, todayIso)
  );
  const overrideDateMatch = !customMatch
    ? enabledSeasons.find(
        (s) => s.is_builtin && s.is_modified && s.start_mmdd && s.end_mmdd && mmddMatchesDate(s.start_mmdd, s.end_mmdd, todayIso)
      )
    : null;
  if (customMatch) autoId = customMatch.id;
  else if (overrideDateMatch) autoId = overrideDateMatch.id;

  if (prefs.mode === "off" || !enabledSeasons.length) {
    return { prefs, season: null, autoSeasonId: autoId };
  }
  if (prefs.mode === "auto" && disabledSet.has(autoId)) {
    return { prefs, season: null, autoSeasonId: autoId };
  }
  const targetId = prefs.mode === "manual" ? prefs.manual_season_id : autoId;
  if (disabledSet.has(targetId)) {
    return { prefs, season: null, autoSeasonId: autoId };
  }
  const season = enabledSeasons.find((s) => s.id === targetId) || enabledSeasons[0] || null;
  return { prefs, season, autoSeasonId: autoId };
}

function buildSeasonDecorationSvg(season) {
  if (!season) return "";
  const p = (season.colors && season.colors.primary) || "#D9A441";
  const s = (season.colors && season.colors.secondary) || "#2E7D6B";
  const a = (season.colors && season.colors.accent) || "#F2C14E";
  const motif = season.motif || "christmas-star";

  if (motif === "newyear-fireworks") {
    return `
      <svg class="hero-season-svg" viewBox="0 0 320 180" fill="none">
        <defs>
          <radialGradient id="nyGlow" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stop-color="${a}" stop-opacity="0.55"/>
            <stop offset="100%" stop-color="${a}" stop-opacity="0"/>
          </radialGradient>
        </defs>
        <circle cx="236" cy="64" r="56" fill="url(#nyGlow)"/>
        <g stroke="${a}" stroke-width="2.2" stroke-linecap="round" opacity="0.92">
          <line x1="236" y1="22" x2="236" y2="46"/>
          <line x1="236" y1="82" x2="236" y2="106"/>
          <line x1="194" y1="64" x2="218" y2="64"/>
          <line x1="254" y1="64" x2="278" y2="64"/>
          <line x1="206" y1="34" x2="222" y2="50"/>
          <line x1="250" y1="78" x2="266" y2="94"/>
          <line x1="266" y1="34" x2="250" y2="50"/>
          <line x1="222" y1="78" x2="206" y2="94"/>
        </g>
        <g stroke="${s}" stroke-width="1.8" stroke-linecap="round" opacity="0.85">
          <line x1="158" y1="86" x2="158" y2="104"/>
          <line x1="158" y1="120" x2="158" y2="138"/>
          <line x1="132" y1="112" x2="150" y2="112"/>
          <line x1="166" y1="112" x2="184" y2="112"/>
          <line x1="140" y1="94" x2="151" y2="105"/>
          <line x1="165" y1="119" x2="176" y2="130"/>
          <line x1="176" y1="94" x2="165" y2="105"/>
          <line x1="151" y1="119" x2="140" y2="130"/>
        </g>
        <circle cx="236" cy="64" r="6" fill="#FFFDF5"/>
        <circle cx="158" cy="112" r="4" fill="${a}"/>
        <circle cx="122" cy="48" r="2.8" fill="#FFFFFF" opacity="0.82"/>
        <circle cx="292" cy="46" r="3" fill="${a}" opacity="0.85"/>
        <circle cx="282" cy="126" r="2.4" fill="#FFFDF5" opacity="0.78"/>
        <circle cx="192" cy="146" r="2.2" fill="${s}" opacity="0.82"/>
      </svg>`;
  }

  if (motif === "christmas-star") {
    return `
      <svg class="hero-season-svg" viewBox="0 0 320 180" fill="none">
        <defs>
          <radialGradient id="xmasGlow" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stop-color="${a}" stop-opacity="0.55"/>
            <stop offset="100%" stop-color="${a}" stop-opacity="0"/>
          </radialGradient>
        </defs>
        <circle cx="235" cy="54" r="54" fill="url(#xmasGlow)"/>
        <path d="M235 14 L242 47 L275 54 L242 61 L235 94 L228 61 L195 54 L228 47 Z" fill="${a}" fill-opacity="0.92"/>
        <path d="M235 28 L239 50 L261 54 L239 58 L235 80 L231 58 L209 54 L231 50 Z" fill="#FFFDF5" fill-opacity="0.9"/>
        <path d="M125 162 Q210 120 308 142" stroke="${p}" stroke-width="4" stroke-linecap="round" opacity="0.65"/>
        <circle cx="176" cy="142" r="5" fill="${s}" opacity="0.9"/>
        <circle cx="187" cy="137" r="4.2" fill="${s}" opacity="0.85"/>
        <circle cx="268" cy="133" r="4.8" fill="${s}" opacity="0.9"/>
        <circle cx="115" cy="40" r="2.6" fill="#FFFFFF" opacity="0.72"/>
        <circle cx="164" cy="26" r="2" fill="#FFFFFF" opacity="0.65"/>
        <circle cx="290" cy="36" r="2.8" fill="${a}" opacity="0.82"/>
        <circle cx="145" cy="86" r="2.2" fill="#FFFFFF" opacity="0.58"/>
        <circle cx="288" cy="96" r="2.4" fill="#FFFFFF" opacity="0.7"/>
      </svg>`;
  }

  if (motif === "advent-candles") {
    return `
      <svg class="hero-season-svg" viewBox="0 0 320 180" fill="none">
        <g opacity="0.9">
          <rect x="160" y="92" width="18" height="62" rx="4" fill="${p}" stroke="rgba(255,255,255,0.4)"/>
          <path d="M169 72 Q175 82 169 89 Q163 82 169 72 Z" fill="${a}"/>
          <rect x="192" y="84" width="18" height="70" rx="4" fill="${p}" stroke="rgba(255,255,255,0.4)"/>
          <path d="M201 64 Q207 74 201 81 Q195 74 201 64 Z" fill="${a}"/>
          <rect x="224" y="76" width="18" height="78" rx="4" fill="${s}" stroke="rgba(255,255,255,0.45)"/>
          <path d="M233 56 Q239 66 233 73 Q227 66 233 56 Z" fill="#FFF7D6"/>
          <rect x="256" y="88" width="18" height="66" rx="4" fill="${p}" stroke="rgba(255,255,255,0.4)"/>
          <path d="M265 68 Q271 78 265 85 Q259 78 265 68 Z" fill="${a}"/>
          <circle cx="132" cy="42" r="2.4" fill="${a}" opacity="0.8"/>
          <circle cx="286" cy="40" r="2.6" fill="#FFFFFF" opacity="0.75"/>
          <circle cx="182" cy="34" r="2" fill="#FFFFFF" opacity="0.7"/>
        </g>
      </svg>`;
  }

  if (motif === "epiphany-rays") {
    return `
      <svg class="hero-season-svg" viewBox="0 0 320 180" fill="none">
        <g stroke="${a}" stroke-linecap="round" opacity="0.78">
          <line x1="238" y1="54" x2="112" y2="118" stroke-width="2"/>
          <line x1="238" y1="54" x2="146" y2="152" stroke-width="1.6"/>
          <line x1="238" y1="54" x2="205" y2="164" stroke-width="1.6"/>
          <line x1="238" y1="54" x2="296" y2="132" stroke-width="1.5"/>
        </g>
        <path d="M238 18 L244 48 L274 54 L244 60 L238 90 L232 60 L202 54 L232 48 Z" fill="${a}"/>
        <circle cx="238" cy="54" r="8" fill="#FFFDF5"/>
      </svg>`;
  }

  if (motif === "easter-sunrise") {
    return `
      <svg class="hero-season-svg" viewBox="0 0 320 180" fill="none">
        <circle cx="236" cy="138" r="68" fill="${a}" fill-opacity="0.22"/>
        <circle cx="236" cy="138" r="44" fill="${a}" fill-opacity="0.34"/>
        <circle cx="236" cy="138" r="24" fill="#FFFDF5" fill-opacity="0.75"/>
        <path d="M168 152 Q204 114 236 136 Q268 114 304 152" stroke="${s}" stroke-width="3" fill="none" opacity="0.78"/>
        <circle cx="186" cy="52" r="2.6" fill="#FFFDF5" opacity="0.8"/>
        <circle cx="274" cy="44" r="3" fill="${a}" opacity="0.85"/>
      </svg>`;
  }

  if (motif === "pentecost-flame") {
    return `
      <svg class="hero-season-svg" viewBox="0 0 320 180" fill="none">
        <path d="M232 24 C264 62 276 96 252 134 C242 150 222 154 212 136 C198 110 212 68 232 24 Z" fill="${p}" fill-opacity="0.42"/>
        <path d="M232 54 C252 80 256 106 242 128 C236 138 224 138 220 126 C212 108 220 82 232 54 Z" fill="${a}" fill-opacity="0.8"/>
        <path d="M150 112 Q196 86 230 98 Q266 78 302 102" stroke="#FFFDF5" stroke-width="2.4" stroke-linecap="round" opacity="0.72"/>
        <circle cx="184" cy="58" r="3" fill="${a}" opacity="0.85"/>
        <circle cx="278" cy="52" r="2.5" fill="${s}" opacity="0.85"/>
      </svg>`;
  }

  if (motif === "holy-palms") {
    return `
      <svg class="hero-season-svg" viewBox="0 0 320 180" fill="none">
        <path d="M160 156 Q216 102 284 44" stroke="${a}" stroke-width="3" stroke-linecap="round" opacity="0.82"/>
        <path d="M280 156 Q226 102 164 46" stroke="${p}" stroke-width="3" stroke-linecap="round" opacity="0.78"/>
        <path d="M206 112 L222 86 M226 94 L244 72 M244 76 L264 58 M206 112 L236 114 M228 92 L258 96" stroke="${a}" stroke-width="2" stroke-linecap="round" opacity="0.7"/>
      </svg>`;
  }

  if (motif === "harvest-wheat") {
    return `
      <svg class="hero-season-svg" viewBox="0 0 320 180" fill="none">
        <path d="M196 164 Q212 102 244 36" stroke="${a}" stroke-width="2.6" stroke-linecap="round"/>
        <path d="M236 164 Q252 110 278 52" stroke="${p}" stroke-width="2.4" stroke-linecap="round"/>
        <ellipse cx="226" cy="76" rx="6" ry="12" transform="rotate(-24 226 76)" fill="${a}" fill-opacity="0.85"/>
        <ellipse cx="242" cy="64" rx="6" ry="12" transform="rotate(24 242 64)" fill="${a}" fill-opacity="0.85"/>
        <ellipse cx="216" cy="100" rx="6" ry="12" transform="rotate(-24 216 100)" fill="${a}" fill-opacity="0.8"/>
        <ellipse cx="264" cy="86" rx="5.5" ry="11" transform="rotate(20 264 86)" fill="${s}" fill-opacity="0.85"/>
      </svg>`;
  }

  // Lent olive or Ordinary Time graceful vine
  return `
    <svg class="hero-season-svg" viewBox="0 0 320 180" fill="none">
      <path d="M138 156 Q204 108 296 58" stroke="${a}" stroke-width="2.4" stroke-linecap="round" opacity="0.75"/>
      <ellipse cx="188" cy="122" rx="14" ry="7" transform="rotate(-28 188 122)" fill="${s}" fill-opacity="0.72"/>
      <ellipse cx="222" cy="102" rx="14" ry="7" transform="rotate(18 222 102)" fill="${p}" fill-opacity="0.72"/>
      <ellipse cx="256" cy="80" rx="13" ry="6.5" transform="rotate(-25 256 80)" fill="${a}" fill-opacity="0.75"/>
      <circle cx="282" cy="48" r="3" fill="#FFFDF5" opacity="0.75"/>
    </svg>`;
}

function applyFestiveSeasonOverlay(studioConfig) {
  const root = document.documentElement;
  const { prefs, season } = resolveActiveFestiveSeason(studioConfig);
  const decorEl = $("hero-season-decor");
  const badgeEl = $("hero-season-badge");
  const promptEl = $("hero-season-prompt");
  const authDecor = $("auth-season-decor");
  const authBadge = $("auth-season-badge");
  const authPrompt = $("auth-season-prompt");
  const lockDecor = $("lock-season-decor");
  const lockBadge = $("lock-season-badge");

  if (!season || prefs.mode === "off") {
    document.body.dataset.seasonActive = "false";
    document.body.dataset.seasonId = "";
    root.style.removeProperty("--season-tint");
    [decorEl, authDecor, lockDecor].forEach((el) => {
      if (el) {
        el.innerHTML = "";
        el.classList.add("hidden");
      }
    });
    [badgeEl, promptEl, authBadge, authPrompt, lockBadge].forEach((el) => {
      if (el) el.classList.add("hidden");
    });
    return;
  }

  document.body.dataset.seasonActive = "true";
  document.body.dataset.seasonId = season.id;

  if (prefs.apply_colors && season.colors) {
    if (season.colors.primary) root.style.setProperty("--primary", season.colors.primary);
    if (season.colors.secondary) root.style.setProperty("--secondary", season.colors.secondary);
    if (season.colors.accent) root.style.setProperty("--accent", season.colors.accent);
    if (season.colors.tint) root.style.setProperty("--season-tint", season.colors.tint);
    const metaTheme = document.querySelector('meta[name="theme-color"]');
    if (metaTheme && season.colors.primary) metaTheme.setAttribute("content", season.colors.primary);
  } else {
    root.style.removeProperty("--season-tint");
  }

  const svgMarkup = prefs.show_decorations ? buildSeasonDecorationSvg(season) : "";
  [decorEl, authDecor, lockDecor].forEach((el) => {
    if (!el) return;
    if (svgMarkup) {
      el.innerHTML = svgMarkup;
      el.classList.remove("hidden");
    } else {
      el.innerHTML = "";
      el.classList.add("hidden");
    }
  });

  const labelText = season.short_label || season.name;
  [badgeEl, authBadge, lockBadge].forEach((el) => {
    if (!el) return;
    el.textContent = labelText;
    el.classList.remove("hidden");
  });

  [promptEl, authPrompt].forEach((el) => {
    if (!el) return;
    if (prefs.show_prompt && season.reflection_prompt) {
      el.textContent = season.reflection_prompt;
      el.classList.remove("hidden");
    } else {
      el.classList.add("hidden");
    }
  });
}

/* Theme and Design Studio Application */
function applyStudioTheme(studioConfig) {
  if (!studioConfig) return;
  const root = document.documentElement;
  const colors = studioConfig.colors || {};
  const map = {
    primary: "--primary",
    secondary: "--secondary",
    accent: "--accent",
    canvas: "--canvas",
    surface: "--surface",
    surface_alt: "--surface-alt",
    ink: "--ink",
    ink_muted: "--ink-muted",
    border: "--border",
  };
  Object.keys(map).forEach((key) => {
    if (colors[key]) root.style.setProperty(map[key], colors[key]);
  });
  const defaultDisplay = "'Bricolage Grotesque', system-ui, -apple-system, sans-serif";
  const defaultBody = "'DM Sans', system-ui, -apple-system, sans-serif";
  if (studioConfig.font_id) {
    if (studioConfig.font_display) root.style.setProperty("--font-display", studioConfig.font_display);
    if (studioConfig.font_body) root.style.setProperty("--font-body", studioConfig.font_body);
  } else {
    root.style.setProperty("--font-display", defaultDisplay);
    root.style.setProperty("--font-body", defaultBody);
  }

  document.body.dataset.pattern = studioConfig.pattern || "linen-grain";
  document.body.dataset.mode = studioConfig.mode || "light";
  document.body.dataset.density = studioConfig.density || "comfortable";

  const bannerEl = $("hero-banner");
  if (bannerEl) {
    bannerEl.classList.remove("gradient-mode", "gradient-sunset-mode");
    if (studioConfig.banner === "gradient") {
      bannerEl.classList.add("gradient-mode");
      bannerEl.style.backgroundImage = "";
    } else if (studioConfig.banner === "gradient-sunset") {
      bannerEl.classList.add("gradient-sunset-mode");
      bannerEl.style.backgroundImage = "";
    } else {
      const url = studioConfig.banner || "/static/assets/art/sunlit_botanical.jpg";
      bannerEl.style.backgroundImage = `url('${url}')`;
    }
  }

  if ($("nav-journal-title")) {
    $("nav-journal-title").textContent = studioConfig.journal_title || "Life Pause 2027";
  }
  if ($("nav-journal-subtitle")) {
    $("nav-journal-subtitle").textContent = studioConfig.journal_subtitle || "Daily clarity with business precision.";
  }
  const metaTheme = document.querySelector('meta[name="theme-color"]');
  if (metaTheme && colors.primary) metaTheme.setAttribute("content", colors.primary);

  applyScriptureStyle(studioConfig);
  applyFestiveSeasonOverlay(studioConfig);
}

function populatePillarSelect() {
  const select = $("pillar-hint");
  if (!select || !state.user) return;
  const pillars = state.user.pillars_config || [];
  select.innerHTML = '<option value="">Auto Life Theme</option>' +
    pillars.map((p) => `<option value="${escapeHtml(p.id)}">${escapeHtml(p.name)}</option>`).join("");
}

function getPillarMeta(pillarId) {
  const pillars = (state.user && state.user.pillars_config) || [];
  return pillars.find((p) => p.id === pillarId) || { name: pillarId, short: pillarId, color: "#D95D39" };
}

/* Date Formatting */
function updateHeroDate() {
  const d = new Date(state.activeDate + "T12:00:00");
  const startOfYear = new Date(d.getFullYear(), 0, 0);
  const dayOfYear = Math.floor((d - startOfYear) / 86400000);
  $("hero-day-badge").textContent = `Day ${dayOfYear} of 365`;
  $("hero-date-label").textContent = d.toLocaleDateString(undefined, {
    weekday: "long",
    month: "long",
    day: "numeric",
    year: "numeric",
  });
  $("active-date").value = state.activeDate;
}

function shiftDate(deltaDays) {
  const d = new Date(state.activeDate + "T12:00:00");
  d.setDate(d.getDate() + deltaDays);
  state.activeDate = localIsoDate(d);
  updateHeroDate();
  loadChapter();
}

/* View Routing */
function syncHeroForView(viewName) {
  const dateControls = $("hero-date-controls");
  if (dateControls) {
    dateControls.classList.toggle("hidden", viewName !== "today");
  }
  if (viewName === "today") {
    updateHeroDate();
    if (state.chapter && state.chapter.headline) {
      $("hero-tagline").textContent = state.chapter.headline;
    } else {
      $("hero-tagline").textContent = "Capture life as it unfolds; turn daily moments into clear insight.";
    }
  } else if (viewName === "stream") {
    $("hero-date-label").textContent = "Journal Stream";
    $("hero-tagline").textContent = "All documented journals organized by Life Theme across your entire journey.";
  } else if (viewName === "analytics") {
    $("hero-date-label").textContent = "Personal Analytics";
    $("hero-tagline").textContent = "Life Theme balance, rhythm trends, correlations, and entity energy.";
  } else if (viewName === "business") {
    $("hero-date-label").textContent = "Business Cockpit";
    $("hero-tagline").textContent = "Executive briefing, momentum, chronicle, opportunities, and decisions.";
  } else if (viewName === "studio") {
    $("hero-date-label").textContent = "Design Studio";
    $("hero-tagline").textContent = "Personalize palettes, textures, cover artwork, and your custom Life Themes.";
  }
}

function switchView(viewName) {
  state.activeView = viewName;
  state.editingCaptureId = null;
  document.querySelectorAll(".view-section").forEach((sec) => {
    sec.classList.toggle("hidden", sec.id !== `view-${viewName}`);
  });
  document.querySelectorAll(".nav-pill, .dock-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === viewName);
  });
  syncHeroForView(viewName);
  if (viewName === "today" && state.chapter) renderCaptures(state.chapter.captures || []);
  if (viewName === "stream") {
    if (state.streamStage === "reader") loadStreamPage(true);
    else loadBookshelfSummary();
  }
  if (viewName === "analytics") loadPersonalAnalytics();
  if (viewName === "business") loadBusinessCockpit();
  if (viewName === "studio") {
    renderDesignStudio();
    loadMySwordModules();
  }
}

/* Daily Chapter and Stream */
let chapterReqSeq = 0;

async function mergePendingIntoChapter(chapter, targetDate) {
  const serverCaptures = Array.isArray(chapter.captures) ? chapter.captures : [];
  const pendingForDay = await buildPendingCaptureCards(targetDate);
  const existingKeys = new Set(serverCaptures.map((c) => `${c.entry_date}|${(c.raw_text || "").trim()}`));
  const uniquePending = pendingForDay.filter(
    (p) => !existingKeys.has(`${p.entry_date}|${(p.raw_text || "").trim()}`)
  );
  return Object.assign({}, chapter, { captures: uniquePending.concat(serverCaptures) });
}

async function loadChapter() {
  const targetDate = state.activeDate;
  const path = `/api/journal/chapter/${targetDate}`;
  const reqId = ++chapterReqSeq;

  // 0ms instant render from in-memory SWR cache before revalidating
  const fastCached = memCacheGet(path);
  if (fastCached) {
    const mergedFast = await mergePendingIntoChapter(fastCached, targetDate);
    if (reqId === chapterReqSeq && state.activeDate === targetDate) {
      state.chapter = mergedFast;
      renderChapter(mergedFast);
    }
  }

  try {
    const chapter = await api(path);
    if (reqId !== chapterReqSeq || state.activeDate !== targetDate) return;
    const merged = await mergePendingIntoChapter(chapter, targetDate);
    state.chapter = merged;
    renderChapter(merged);
    loadDailyCompanionBrief();
  } catch (err) {
    if (reqId === chapterReqSeq && !fastCached) toast(err.message);
  }
}

/* =========================================================================
   2027 Human-Intelligent Suite: Companion, Flashback, People Dossier, Book, Lock
   ========================================================================= */
const dismissedStalledOutcomes = new Set();
let lastChaptersBookData = null;

async function addOutcomeQuick(title, domain = "personal") {
  if (!title || !state.chapter) return;
  const list = (state.chapter.top_outcomes || []).slice();
  if (list.length >= 3) {
    toast("Top 3 Outcomes are already full; complete or remove one first.");
    return;
  }
  list.push({ id: "o" + Date.now(), title: title.slice(0, 200), domain: domain || "personal", done: false });
  state.chapter.top_outcomes = list;
  renderOutcomes(list);
  await savePulse(true);
  loadDailyCompanionBrief();
}

function renderDailyCompanionCard(brief) {
  const host = $("today-companion-card");
  if (!host || !brief) return;

  // Evening closeout soft glow
  const closeoutBtn = $("btn-evening-closeout");
  if (closeoutBtn) {
    closeoutBtn.classList.toggle("evening-pulse-glow", Boolean(brief.highlight_closeout));
  }

  // Graceful streak badge update
  if (brief.streak && $("hero-streak-badge")) {
    const st = brief.streak;
    const sabbathTag = st.sabbath_mode !== "strict" ? " ; Sabbath Safe" : "";
    $("hero-streak-badge").textContent = `${st.graceful_streak}-day rhythm${sabbathTag}`;
  }

  const promptObj = (brief.adaptive_prompts || [])[0] || null;
  const carryovers = brief.yesterday_carryovers || [];
  const stalled = (brief.stalled_outcomes || []).filter((s) => !dismissedStalledOutcomes.has(s.title));
  const fb = brief.flashback || null;

  const hasNotableIntel = Boolean(stalled.length || carryovers.length || fb || brief.highlight_closeout);
  if ($("today-intel-dot")) $("today-intel-dot").classList.toggle("hidden", !hasNotableIntel);

  const promptHtml = promptObj
    ? `
      <div class="companion-prompt-box">
        <div><strong>Adaptive Cue:</strong> ${escapeHtml(promptObj.text)}</div>
        <button type="button" class="btn btn-soft btn-sm" data-use-prompt-pillar="${escapeHtml(promptObj.pillar_id || "")}">Write Now</button>
      </div>`
    : "";

  const carryoverHtml =
    brief.phase === "morning" && carryovers.length
      ? `
      <div class="stalled-outcome-box">
        <strong>From Yesterday's Top Outcomes</strong>
        ${carryovers
          .map(
            (c) => `
          <div class="stalled-outcome-item">
            <span>${escapeHtml(c.title)} <span class="muted-label">(${escapeHtml(c.domain)})</span></span>
            <button type="button" class="btn btn-secondary btn-sm" data-carry-bring="${escapeHtml(c.title)}" data-carry-domain="${escapeHtml(c.domain)}">Bring Today</button>
          </div>`
          )
          .join("")}
      </div>`
      : "";

  const stalledHtml = stalled.length
    ? `
      <div class="stalled-outcome-box">
        <strong>Outcome Carryover Intelligence (3+ Days Deferred)</strong>
        ${stalled
          .map(
            (s) => `
          <div class="stalled-outcome-item">
            <span><strong>${escapeHtml(s.title)}</strong> <span class="muted-label">(${s.days_carried} days)</span></span>
            <div class="btn-group">
              <button type="button" class="btn btn-secondary btn-sm" data-stall-break="${escapeHtml(s.title)}" data-stall-domain="${escapeHtml(s.domain)}">Break Smaller</button>
              <button type="button" class="btn btn-soft btn-sm" data-stall-delegate="${escapeHtml(s.title)}">Delegate</button>
              <button type="button" class="btn btn-ghost btn-sm" data-stall-drop="${escapeHtml(s.title)}">Drop</button>
            </div>
          </div>`
          )
          .join("")}
      </div>`
    : "";

  const flashbackHtml = fb
    ? `
      <div class="flashback-box">
        <div class="card-header">
          <strong>Reflection Flashback ; ${escapeHtml(fb.label)} (${escapeHtml(fb.entry_date)})</strong>
          <button type="button" class="btn btn-soft btn-sm" data-flashback-date="${escapeHtml(fb.entry_date)}">Open Day →</button>
        </div>
        <div class="muted-label">${escapeHtml(fb.excerpt)}</div>
      </div>`
    : "";

  const sabbathChip = brief.streak
    ? `<span class="art-chip">${escapeHtml(brief.streak.label)}</span>`
    : "";

  host.innerHTML = `
    <div class="card-header">
      <div>
        <h4>${escapeHtml(brief.phase_title || "Daily Rhythm")}</h4>
        <p class="muted-label">${escapeHtml(brief.phase_guidance || "")}</p>
      </div>
      <div class="btn-group">
        ${sabbathChip}
        ${brief.highlight_closeout ? '<button type="button" class="btn btn-primary btn-sm" data-companion-closeout="1">Start 30s Closeout</button>' : ""}
      </div>
    </div>
    ${promptHtml}
    ${carryoverHtml}
    ${stalledHtml}
    ${flashbackHtml}`;
  host.classList.remove("hidden");

  host.onclick = async (ev) => {
    const promptBtn = ev.target.closest("[data-use-prompt-pillar]");
    if (promptBtn) {
      if ($("today-intel-modal")) $("today-intel-modal").classList.add("hidden");
      const pid = promptBtn.dataset.usePromptPillar;
      if (pid && $("pillar-hint")) {
        $("pillar-hint").value = pid;
        loadThemeTagSuggestions(pid);
      }
      if ($("capture-input")) $("capture-input").focus();
      return;
    }
    const bringBtn = ev.target.closest("[data-carry-bring]");
    if (bringBtn) {
      await addOutcomeQuick(bringBtn.dataset.carryBring, bringBtn.dataset.carryDomain);
      toast("Carried outcome into today's Top 3.");
      return;
    }
    const breakBtn = ev.target.closest("[data-stall-break]");
    if (breakBtn) {
      const orig = breakBtn.dataset.stallBreak;
      dismissedStalledOutcomes.add(orig);
      await addOutcomeQuick(`First 15m step: ${orig}`, breakBtn.dataset.stallDomain);
      toast("Broken into a small 15-minute starter step.");
      return;
    }
    const delBtn = ev.target.closest("[data-stall-delegate]");
    if (delBtn) {
      if ($("today-intel-modal")) $("today-intel-modal").classList.add("hidden");
      const orig = delBtn.dataset.stallDelegate;
      dismissedStalledOutcomes.add(orig);
      if ($("capture-input")) {
        $("capture-input").value = `Delegated outcome "${orig}" to @`;
        $("capture-input").focus();
      }
      renderDailyCompanionCard(brief);
      toast("Ready to tag the teammate you are delegating to.");
      return;
    }
    const dropBtn = ev.target.closest("[data-stall-drop]");
    if (dropBtn) {
      const orig = dropBtn.dataset.stallDrop;
      dismissedStalledOutcomes.add(orig);
      renderDailyCompanionCard(brief);
      toast(`Intentionally dropped "${orig}" to protect focus.`);
      return;
    }
    const fbBtn = ev.target.closest("[data-flashback-date]");
    if (fbBtn) {
      if ($("today-intel-modal")) $("today-intel-modal").classList.add("hidden");
      state.activeDate = fbBtn.dataset.flashbackDate;
      updateHeroDate();
      loadChapter();
      return;
    }
    if (ev.target.closest("[data-companion-closeout]")) {
      if ($("today-intel-modal")) $("today-intel-modal").classList.add("hidden");
      openEveningCloseoutModal();
    }
  };
}

async function loadDailyCompanionBrief() {
  if (!state.user) return;
  try {
    const hour = new Date().getHours();
    const brief = await api(
      `/api/journal/rhythm-brief?target_date=${encodeURIComponent(state.activeDate)}&local_hour=${hour}`
    );
    renderDailyCompanionCard(brief);
  } catch (_) {}
}

async function openPersonDossier(rawName) {
  const clean = String(rawName || "").replace(/^@+/, "").trim();
  if (!clean) return;
  const modal = $("person-modal");
  if (!modal) return;
  $("person-modal-title").textContent = `@${clean}`;
  $("person-modal-subtitle").textContent = "Loading relationship memory card...";
  $("person-stats-row").innerHTML = "";
  $("person-promises-section").classList.add("hidden");
  $("person-history-list").innerHTML = '<p class="muted-label">Loading shared history...</p>';
  modal.classList.remove("hidden");
  if ($("btn-person-search-stream")) {
    $("btn-person-search-stream").onclick = () => {
      closePersonModal();
      state.refStreamQuery = clean;
      if ($("stream-search-input")) $("stream-search-input").value = clean;
      switchView("stream");
      openThemeReader("all");
    };
  }

  try {
    const data = await api(`/api/analytics/people/${encodeURIComponent(clean)}`);
    $("person-modal-title").textContent = `@${data.name}`;
    $("person-modal-subtitle").textContent = data.last_seen
      ? `First noted ${data.first_seen} ; Last interaction ${data.last_seen}`
      : "No recorded entries mentioning this person yet.";
    if ($("person-verdict-pill")) {
      $("person-verdict-pill").textContent = `${data.energy_verdict} (${data.avg_energy_impact >= 0 ? "+" : ""}${data.avg_energy_impact} energy)`;
    }
    $("person-stats-row").innerHTML = [
      `<span class="art-chip">${data.mention_count} ${data.mention_count === 1 ? "mention" : "mentions"}</span>`,
      `<span class="art-chip">Sentiment ${data.avg_sentiment >= 0 ? "+" : ""}${data.avg_sentiment}</span>`,
      ...Object.entries(data.domain_breakdown || {}).map(([dom, cnt]) => `<span class="art-chip">${escapeHtml(dom)}: ${cnt}</span>`),
    ].join("");

    const promises = data.promises_and_followups || [];
    if (promises.length) {
      $("person-promises-section").classList.remove("hidden");
      $("person-promises-list").innerHTML = promises
        .map(
          (p) => `
          <div class="person-history-item">
            <div class="card-header">
              <strong>${escapeHtml(p.entry_date)}</strong>
              <button type="button" class="btn btn-ghost btn-sm" data-person-jump="${escapeHtml(p.entry_date)}">Open Day</button>
            </div>
            <div>${escapeHtml(p.text)}</div>
          </div>`
        )
        .join("");
    } else {
      $("person-promises-section").classList.add("hidden");
    }

    const hist = data.history || [];
    $("person-history-list").innerHTML = hist.length
      ? hist
          .map(
            (h) => `
            <div class="person-history-item">
              <div class="card-header">
                <span class="muted-label"><strong>${escapeHtml(h.entry_date)}</strong> ; ${escapeHtml(h.domain)}${h.is_pinned ? " ; Pinned" : ""}</span>
                <button type="button" class="btn btn-ghost btn-sm" data-person-jump="${escapeHtml(h.entry_date)}">Open Day</button>
              </div>
              <div>${escapeHtml(h.raw_text)}</div>
            </div>`
          )
          .join("")
      : '<p class="muted-label">Tag @' + escapeHtml(clean) + ' in Quick Capture to build this relationship memory card.</p>';
  } catch (err) {
    $("person-history-list").innerHTML = `<p class="error-text">${escapeHtml(err.message)}</p>`;
  }
}

/* Multi-Version Tap-to-Read Scripture Reader Modal */
const DEFAULT_BIBLE_VERSIONS = [
  { code: "BSB", name: "Berean Standard Bible", category: "open", inline_ready: true },
  { code: "NIV", name: "New International Version", category: "licensed", inline_ready: false },
  { code: "NLT", name: "New Living Translation", category: "licensed", inline_ready: false },
  { code: "NKJV", name: "New King James Version", category: "licensed", inline_ready: false },
  { code: "ESV", name: "English Standard Version", category: "licensed", inline_ready: false },
  { code: "ISV", name: "International Standard Version", category: "licensed", inline_ready: false },
  { code: "KJV", name: "King James Version", category: "open", inline_ready: true },
  { code: "WEB", name: "World English Bible", category: "open", inline_ready: true },
  { code: "ASV", name: "American Standard Version", category: "open", inline_ready: true },
  { code: "AMP", name: "Amplified Bible", category: "licensed", inline_ready: false },
  { code: "CSB", name: "Christian Standard Bible", category: "licensed", inline_ready: false },
  { code: "GNT", name: "Good News Translation", category: "licensed", inline_ready: false },
  { code: "YLT", name: "Young's Literal Translation", category: "open", inline_ready: true },
  { code: "BBE", name: "Bible in Basic English", category: "open", inline_ready: true },
];

const scriptureReaderState = {
  ref: "",
  version: "BSB",
  compareOn: false,
  compareVersion: "KJV",
  versions: DEFAULT_BIBLE_VERSIONS.slice(),
  dictionaries: [],
  modules: [],
  librarySource: null,
  deviceOfflineMap: new Map(),
  activeTab: "verses",
  selectedDict: "ALL",
  dictQuery: "",
  lastPrimary: null,
  lastDictEntries: [],
};

const DICT_STOPWORDS = new Set([
  "that", "this", "with", "from", "they", "them", "their", "there", "these", "those",
  "have", "will", "shall", "were", "been", "being", "into", "unto", "upon", "also",
  "then", "than", "when", "what", "which", "whom", "whose", "because", "before",
  "after", "about", "again", "against", "your", "yours", "mine", "ours", "himself",
  "herself", "itself", "themselves", "very", "more", "most", "much", "many", "some",
  "such", "only", "even", "ever", "never", "neither", "either", "both", "each",
]);

function syncDefaultBibleVersionSelect() {
  const sel = $("scripture-default-version");
  if (!sel) return;
  const scrCfg = getScriptureStyle(state.user && state.user.studio_config);
  const current = scrCfg.default_version || sel.value || "BSB";
  sel.innerHTML = scriptureReaderState.versions
    .map((v) => {
      const tag = v.offline_ready
        ? "Offline MySword"
        : v.inline_ready
          ? "Instant Inline"
          : "Bible Gateway / Key";
      return `<option value="${escapeHtml(v.code)}" ${v.code === current ? "selected" : ""}>${escapeHtml(v.code)} ; ${escapeHtml(v.name)} (${tag})</option>`;
    })
    .join("");
  if ([...sel.options].some((o) => o.value === current)) {
    sel.value = current;
  }
}

function formatSizeMb(sizeKb) {
  const kb = Number(sizeKb || 0);
  if (kb >= 1024) return `${(kb / 1024).toFixed(1)} MB`;
  return `${Math.max(1, kb)} KB`;
}

async function refreshDeviceOfflineModules() {
  if (!state.user || !window.LPJOfflineBible) return;
  try {
    const saved = await window.LPJOfflineBible.listOfflineModules(state.user.id);
    const nextMap = new Map();
    let totalKb = 0;
    saved.forEach((item) => {
      nextMap.set(item.moduleId, item);
      totalKb += Number(item.sizeKb || 0);
    });
    scriptureReaderState.deviceOfflineMap = nextMap;
    const pill = $("mysword-device-storage-pill");
    if (pill) {
      pill.textContent = saved.length
        ? `${saved.length} on device ; ${formatSizeMb(totalKb)}`
        : "0 on device";
    }
    renderMySwordModulesPanel();
    renderScriptureVersionControls();
  } catch (_) {}
}

function renderMySwordModulesPanel() {
  const host = $("mysword-modules-list");
  const countPill = $("mysword-module-count");
  const mods = scriptureReaderState.modules || [];
  const bibles = mods.filter((m) => m.module_type === "bible");
  const dicts = mods.filter((m) => m.module_type === "dictionary");
  if (countPill) {
    countPill.textContent = mods.length
      ? `${bibles.length} Bibles ; ${dicts.length} Dictionaries`
      : "0 ready";
  }
  syncDefaultBibleVersionSelect();
  if (!host) return;
  if (!mods.length) {
    const src = scriptureReaderState.librarySource || {};
    const missingEnv = Array.isArray(src.missing_env) ? src.missing_env : [];
    if (missingEnv.length) {
      host.innerHTML = `
        <div class="scripture-licensed-box">
          <div><strong>Neon Object Storage credentials are not set on this server yet.</strong></div>
          <div class="muted-label">Add these environment variables from your Neon project (or local <code>.env.local</code>) to your deployed platform settings, then redeploy and tap <strong>Sync Neon Library</strong>:</div>
          <div class="btn-group">${missingEnv.map((k) => `<span class="art-chip"><code>${escapeHtml(k)}</code></span>`).join("")}<span class="art-chip"><code>AWS_REGION=auto</code></span></div>
        </div>`;
    } else if (src.error) {
      host.innerHTML = `
        <div class="scripture-licensed-box">
          <div><strong>Could not read Neon bucket <code>${escapeHtml(src.bucket || "daily-pause")}</code>.</strong></div>
          <div class="muted-label">${escapeHtml(src.error)}</div>
        </div>`;
    } else {
      host.innerHTML = '<p class="muted-label">No Bibles or Dictionaries found in Neon bucket <code>daily-pause</code> yet. Place <code>.bbl</code> files in <code>daily-pause/bibles/</code> and <code>.dct</code> files in <code>daily-pause/dictionary/</code>, then tap <strong>Sync Neon Library</strong>.</p>';
    }
    return;
  }

  const renderRow = (m) => {
    const typeLabel = m.module_type === "bible" ? "Bible (.bbl)" : "Dictionary (.dct)";
    const scopeLabel =
      m.scope === "library"
        ? "Neon daily-pause"
        : m.scope === "private" && m.storage_backend === "neon_object_storage"
          ? "Cloud Synced"
          : (m.scope === "private" ? "Private Local" : "Local Folder");
    const isSavedOnDevice = scriptureReaderState.deviceOfflineMap.has(m.id);
    const countText = Number(m.entry_count || 0) > 0
      ? ` ; ${Number(m.entry_count).toLocaleString()} ${m.module_type === "bible" ? "verses" : "entries"}`
      : "";
    return `
      <div class="mysword-module-row">
        <div class="mysword-module-meta">
          <div class="btn-group">
            <strong>${escapeHtml(m.code)}</strong>
            <span class="art-chip">${typeLabel}</span>
            <span class="art-chip">${scopeLabel}</span>
            ${isSavedOnDevice ? '<span class="art-chip">Saved Offline</span>' : ""}
            ${m.has_strongs ? '<span class="art-chip">Strong\'s</span>' : ""}
          </div>
          <div class="muted-label">${escapeHtml(m.name)}${countText} ; ${escapeHtml(formatSizeMb(m.size_kb))}</div>
        </div>
        <div class="btn-group">
          ${isSavedOnDevice
            ? `<button type="button" class="btn btn-soft btn-sm" data-rm-offline-mod="${escapeHtml(m.id)}">Remove Offline</button>`
            : `<button type="button" class="btn btn-secondary btn-sm" data-dl-offline-mod="${escapeHtml(m.id)}">Download Offline (${escapeHtml(formatSizeMb(m.size_kb))})</button>`}
          ${m.module_type === "dictionary" ? `<button type="button" class="btn btn-soft btn-sm" data-open-dict-mod="${escapeHtml(m.code)}">Search</button>` : ""}
          ${m.removable ? `<button type="button" class="btn btn-ghost btn-sm" data-del-mysword="${escapeHtml(m.id)}">Remove</button>` : ""}
        </div>
      </div>`;
  };

  const sections = [];
  if (bibles.length) {
    sections.push(`
      <div class="stack-sm">
        <div class="muted-label"><strong>Bibles</strong> (<code>daily-pause/bibles/</code> ; ${bibles.length})</div>
        ${bibles.map(renderRow).join("")}
      </div>`);
  }
  if (dicts.length) {
    sections.push(`
      <div class="stack-sm">
        <div class="muted-label"><strong>Dictionaries</strong> (<code>daily-pause/dictionary/</code> ; ${dicts.length})</div>
        ${dicts.map(renderRow).join("")}
      </div>`);
  }
  host.innerHTML = sections.join("");
}

function applyMySwordModulesPayload(data) {
  if (!data || typeof data !== "object") return;
  if (Array.isArray(data.modules)) scriptureReaderState.modules = data.modules;
  if (Array.isArray(data.versions) && data.versions.length) scriptureReaderState.versions = data.versions;
  if (Array.isArray(data.dictionaries)) scriptureReaderState.dictionaries = data.dictionaries;
  if (data.library_source && typeof data.library_source === "object") {
    scriptureReaderState.librarySource = data.library_source;
  }
  renderMySwordModulesPanel();
  renderScriptureVersionControls();
  renderScriptureDictPills();
}

async function loadMySwordModules(showToast = false, forceRefresh = false) {
  if (!state.user) return;
  const cachePath = "/api/journal/scripture/modules";

  // 0ms hydration from tenant-scoped IndexedDB (skipped when user explicitly taps Sync Neon Library)
  if (!forceRefresh && window.LPJOffline) {
    try {
      const cached = await window.LPJOffline.cacheGet(state.user.id, cachePath);
      if (cached) applyMySwordModulesPayload(cached);
    } catch (_) {}
  }
  await refreshDeviceOfflineModules();

  if (!navigator.onLine) {
    if (showToast) toast("Offline; showing modules cached on this device.");
    return;
  }

  const refreshBtn = forceRefresh ? $("btn-mysword-refresh") : null;
  const origBtnLabel = refreshBtn ? refreshBtn.textContent : "";
  if (refreshBtn) {
    refreshBtn.disabled = true;
    refreshBtn.textContent = "Syncing...";
  }
  try {
    const reqPath = forceRefresh ? `${cachePath}?refresh=true&_t=${Date.now()}` : cachePath;
    const data = await api(reqPath);
    applyMySwordModulesPayload(data);
    if (window.LPJOffline && state.user) {
      window.LPJOffline.cachePut(state.user.id, cachePath, data).catch(() => {});
    }
    if (showToast) {
      const src = data.library_source || {};
      if (!scriptureReaderState.modules.length && src.error) {
        toast(src.error);
      } else {
        toast(`Synced ${scriptureReaderState.modules.length} module(s) from Neon ${src.bucket || "daily-pause"}.`);
      }
    }
  } catch (err) {
    if (showToast) toast(err.message);
  } finally {
    if (refreshBtn) {
      refreshBtn.disabled = false;
      refreshBtn.textContent = origBtnLabel || "Sync Neon Library";
    }
  }
}

function setScriptureModalTab(tabName) {
  const tab = tabName === "dictionary" ? "dictionary" : "verses";
  scriptureReaderState.activeTab = tab;
  document.querySelectorAll("#scripture-modal-tabs [data-scripture-tab]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.scriptureTab === tab);
  });
  if ($("scripture-verses-panel")) $("scripture-verses-panel").classList.toggle("hidden", tab !== "verses");
  if ($("scripture-dict-panel")) $("scripture-dict-panel").classList.toggle("hidden", tab !== "dictionary");
  if ($("btn-scripture-compare")) $("btn-scripture-compare").classList.toggle("hidden", tab !== "verses");

  if (tab === "dictionary") {
    renderScriptureDictPills();
    renderScriptureDictQuickWords();
    if ($("scripture-modal-subtitle")) {
      $("scripture-modal-subtitle").textContent = scriptureReaderState.dictionaries.length
        ? "Search words, topics, or Strong's numbers from your Neon daily-pause dictionaries."
        : "Sync your Neon daily-pause/dictionary/ folder in Design Studio to unlock instant word study.";
    }
    if ($("scripture-dict-input") && !$("scripture-dict-input").value.trim() && scriptureReaderState.dictQuery) {
      $("scripture-dict-input").value = scriptureReaderState.dictQuery;
    }
    if (!scriptureReaderState.dictionaries.length) {
      renderEmptyDictState();
    } else if ($("scripture-dict-input")) {
      $("scripture-dict-input").focus();
    }
  } else if ($("scripture-modal-subtitle")) {
    $("scripture-modal-subtitle").textContent = scriptureReaderState.compareOn
      ? `Comparing ${scriptureReaderState.version} and ${scriptureReaderState.compareVersion}`
      : "Tap any version pill to switch translations instantly.";
  }
}

function renderScriptureDictPills() {
  const host = $("scripture-dict-pills");
  if (!host) return;
  const dicts = scriptureReaderState.dictionaries || [];
  if (!dicts.length) {
    host.innerHTML = "";
    return;
  }
  const pills = [{ code: "ALL", name: "All Installed Dictionaries" }, ...dicts];
  host.innerHTML = pills
    .map(
      (d) => `
      <button type="button" class="version-pill-btn ${d.code === scriptureReaderState.selectedDict ? "active" : ""}" data-dict-mod="${escapeHtml(d.code)}" title="${escapeHtml(d.name)}">
        <span class="version-live-dot" aria-hidden="true"></span>
        <span>${escapeHtml(d.code === "ALL" ? "All Dictionaries" : d.code)}</span>
      </button>`
    )
    .join("");
}

function renderScriptureDictQuickWords() {
  const host = $("scripture-dict-quickwords");
  if (!host) return;
  const p = scriptureReaderState.lastPrimary;
  const src = (p && p.available_inline && p.text) ? p : (p && p.fallback_passage);
  const chips = [];
  if (src && Array.isArray(src.strongs)) {
    src.strongs.slice(0, 6).forEach((s) => chips.push(s));
  }
  if (src && src.text) {
    const words = String(src.text).match(/[A-Za-z]{4,18}/g) || [];
    for (const w of words) {
      const low = w.toLowerCase();
      if (DICT_STOPWORDS.has(low)) continue;
      if (!chips.some((c) => c.toLowerCase() === low)) {
        chips.push(w);
      }
      if (chips.length >= 10) break;
    }
  }
  if (!chips.length) {
    host.classList.add("hidden");
    host.innerHTML = "";
    return;
  }
  host.classList.remove("hidden");
  host.innerHTML = `<span class="muted-label">From passage:</span>` + chips
    .map((w) => `<button type="button" class="strongs-chip" data-lookup-dict="${escapeHtml(w)}">${escapeHtml(w)}</button>`)
    .join("");
}

function renderEmptyDictState() {
  const body = $("scripture-dict-body");
  if (!body) return;
  body.innerHTML = `
    <div class="scripture-licensed-box">
      <div><strong>No Dictionaries loaded from Neon <code>daily-pause/dictionary/</code> yet.</strong></div>
      <div class="muted-label">Add <code>.dct</code> or <code>.dct.mybible</code> files inside <code>daily-pause/dictionary/</code> on Neon Storage, then sync the library in Design Studio -> Scripture Design.</div>
      <div class="btn-group">
        <button type="button" class="btn btn-primary btn-sm" data-go-studio-scripture="true">Open Neon Library in Studio</button>
      </div>
    </div>`;
}

async function searchScriptureDictionary(rawQuery) {
  const body = $("scripture-dict-body");
  if (!body) return;
  const q = String(rawQuery || "").trim();
  scriptureReaderState.dictQuery = q;
  if ($("scripture-dict-input")) $("scripture-dict-input").value = q;
  if (!q) {
    if (!scriptureReaderState.dictionaries.length) renderEmptyDictState();
    else body.innerHTML = '<p class="muted-label">Enter a word, topic, or Strong\'s number (such as <strong>grace</strong>, <strong>G25</strong>, or <strong>H430</strong>).</p>';
    return;
  }

  body.innerHTML = `<p class="muted-label">Looking up "${escapeHtml(q)}"...</p>`;

  const renderDictEntries = (entries) => {
    scriptureReaderState.lastDictEntries = entries;
    if (!entries.length) {
      body.innerHTML = `<p class="muted-label">No dictionary entry matched <strong>${escapeHtml(q)}</strong>. Try a root word or Strong's code like <strong>G25</strong> or <strong>H430</strong>.</p>`;
      return;
    }
    body.innerHTML = entries
      .map((item, idx) => {
        const paras = (item.paragraphs || []).map((p) => `<p>${escapeHtml(p)}</p>`).join("");
        const strongChips = (item.related_strongs || []).length
          ? `<div class="strongs-chip-row"><span class="muted-label">Related:</span>${item.related_strongs
              .map((s) => `<button type="button" class="strongs-chip" data-lookup-dict="${escapeHtml(s)}">${escapeHtml(s)}</button>`)
              .join("")}</div>`
          : "";
        return `
          <div class="dict-entry-card">
            <div class="card-header">
              <strong>${escapeHtml(item.word)}</strong>
              <span class="art-chip">${escapeHtml(item.module_code)} ; ${escapeHtml(item.module_name)}</span>
            </div>
            <div class="dict-entry-body">${paras}</div>
            ${strongChips}
            <div class="btn-group">
              <button type="button" class="btn btn-soft btn-sm" data-copy-dict="${idx}">Copy Definition</button>
              <button type="button" class="btn btn-secondary btn-sm" data-insert-dict="${idx}">Insert Note</button>
            </div>
          </div>`;
      })
      .join("");
  };

  // Priority 0: Instant in-browser SQLite WASM lookup when offline or when selected dictionary is saved on this device
  if (state.user && window.LPJOfflineBible) {
    try {
      const localRes = await window.LPJOfflineBible.queryDictionary(
        state.user.id,
        q,
        scriptureReaderState.selectedDict || "ALL"
      );
      if (localRes && ((localRes.entries && localRes.entries.length) || !navigator.onLine)) {
        renderDictEntries(localRes.entries || []);
        return;
      }
    } catch (_) {}
  }

  const modParam = scriptureReaderState.selectedDict && scriptureReaderState.selectedDict !== "ALL"
    ? `&module=${encodeURIComponent(scriptureReaderState.selectedDict)}`
    : "";
  try {
    const data = await api(`/api/journal/scripture/dictionary?q=${encodeURIComponent(q)}${modParam}`);
    if (Array.isArray(data.dictionaries)) {
      scriptureReaderState.dictionaries = data.dictionaries;
      renderScriptureDictPills();
    }
    if (!scriptureReaderState.dictionaries.length) {
      renderEmptyDictState();
      return;
    }
    renderDictEntries(data.entries || []);
  } catch (err) {
    body.innerHTML = `<p class="error-text">${escapeHtml(err.message)}</p>`;
  }
}

function renderScriptureVersionControls() {
  const pillsHost = $("scripture-version-pills");
  if (pillsHost) {
    pillsHost.innerHTML = scriptureReaderState.versions
      .map(
        (v) => `
        <button type="button" class="version-pill-btn ${v.code === scriptureReaderState.version ? "active" : ""}" data-scripture-ver="${escapeHtml(v.code)}" title="${escapeHtml(v.name)}${v.offline_ready ? " (Offline MySword module)" : v.inline_ready ? " (Instant inline)" : " (Bible Gateway or API key)"}">
          ${v.inline_ready ? '<span class="version-live-dot" aria-hidden="true"></span>' : ""}
          <span>${escapeHtml(v.code)}</span>
        </button>`
      )
      .join("");
  }
  const cmpSel = $("scripture-compare-select");
  if (cmpSel) {
    cmpSel.innerHTML = scriptureReaderState.versions
      .map((v) => `<option value="${escapeHtml(v.code)}" ${v.code === scriptureReaderState.compareVersion ? "selected" : ""}>${escapeHtml(v.code)} ; ${escapeHtml(v.name)}</option>`)
      .join("");
  }
  if ($("scripture-compare-bar")) {
    $("scripture-compare-bar").classList.toggle("hidden", !scriptureReaderState.compareOn);
  }
  if ($("btn-scripture-compare")) {
    $("btn-scripture-compare").classList.toggle("btn-primary", scriptureReaderState.compareOn);
    $("btn-scripture-compare").classList.toggle("btn-soft", !scriptureReaderState.compareOn);
  }
}

function renderSingleScripturePane(passage) {
  if (!passage) return "";
  const versesHtml = (passage.verses || [])
    .map((v) => `<span><sup class="verse-num">${escapeHtml(v.number)}</sup>${escapeHtml(v.text)} </span>`)
    .join("");
  const strongsBar = Array.isArray(passage.strongs) && passage.strongs.length
    ? `<div class="strongs-chip-row"><span class="muted-label">Strong's:</span>${passage.strongs
        .slice(0, 12)
        .map((s) => `<button type="button" class="strongs-chip" data-lookup-dict="${escapeHtml(s)}" title="Look up ${escapeHtml(s)} in .dct dictionary">${escapeHtml(s)}</button>`)
        .join("")}</div>`
    : "";

  if (passage.available_inline && versesHtml) {
    return `
      <div class="scripture-passage-pane">
        <div class="card-header">
          <strong>${escapeHtml(passage.reference)} (${escapeHtml(passage.version)})</strong>
          <div class="btn-group">
            ${passage.provider === "browser-offline-sqlite" ? '<span class="art-chip">On Device ; Offline</span>' : passage.provider === "mysword-local" ? '<span class="art-chip">Offline MySword</span>' : ""}
            <span class="art-chip">${escapeHtml(passage.version_name || passage.version)}</span>
          </div>
        </div>
        <div class="scripture-verses-text">${versesHtml}</div>
        ${strongsBar}
        <div class="muted-label">${escapeHtml(passage.attribution || "")}</div>
      </div>`;
  }

  const fb = passage.fallback_passage;
  const fbVerses = fb && (fb.verses || []).length
    ? fb.verses.map((v) => `<span><sup class="verse-num">${escapeHtml(v.number)}</sup>${escapeHtml(v.text)} </span>`).join("")
    : "";

  return `
    <div class="scripture-passage-pane">
      <div class="card-header">
        <strong>${escapeHtml(passage.reference)} (${escapeHtml(passage.version)})</strong>
        <span class="art-chip">${escapeHtml(passage.version_name || passage.version)}</span>
      </div>
      <div class="scripture-licensed-box">
        <div>${escapeHtml(passage.message || "Open on Bible Gateway to read this licensed translation.")}</div>
        <div class="btn-group">
          <a class="btn btn-primary btn-sm" href="${escapeHtml(passage.bible_gateway_url || "https://www.biblegateway.com/")}" target="_blank" rel="noopener noreferrer">Read ${escapeHtml(passage.version)} on Bible Gateway →</a>
          <button type="button" class="btn btn-soft btn-sm" data-scripture-ver="BSB">Switch to BSB Inline</button>
          <button type="button" class="btn btn-soft btn-sm" data-go-studio-scripture="true">Open Neon Library</button>
        </div>
      </div>
      ${fbVerses ? `
        <div class="stack-sm">
          <div class="muted-label"><strong>Immediate Inline Reading (${escapeHtml(fb.version)} ; ${escapeHtml(fb.version_name)}):</strong></div>
          <div class="scripture-verses-text">${fbVerses}</div>
        </div>` : ""}
    </div>`;
}

async function fetchAndRenderScriptureReader() {
  const body = $("scripture-reader-body");
  if (!body) return;
  const ref = String(scriptureReaderState.ref || "").trim();
  renderScriptureVersionControls();

  if (!ref || /^\d{1,3}:\d{1,3}/.test(ref)) {
    $("scripture-modal-title").textContent = ref ? `Select Book for ${ref}` : "Scripture Reader";
    $("scripture-modal-subtitle").textContent = "Add a book name (for example John " + (ref || "16:2-5") + ") and tap Read.";
    body.classList.remove("compare-active");
    body.innerHTML = `<p class="muted-label">Tip: include the book name above (such as <strong>John ${escapeHtml(ref || "16:2-5")}</strong> or <strong>Psalm 23:1-4</strong>) to read across versions.</p>`;
    if ($("scripture-ref-input")) {
      $("scripture-ref-input").value = ref ? `John ${ref}` : "";
      $("scripture-ref-input").focus();
    }
    return;
  }

  $("scripture-modal-title").textContent = `${ref} (${scriptureReaderState.version})`;
  $("scripture-modal-subtitle").textContent = scriptureReaderState.compareOn
    ? `Comparing ${scriptureReaderState.version} and ${scriptureReaderState.compareVersion}`
    : "Tap any version pill to switch translations instantly.";
  body.classList.toggle("compare-active", Boolean(scriptureReaderState.compareOn));
  body.innerHTML = '<p class="muted-label">Loading scripture passage...</p>';

  // Priority 0: Instant in-browser WebAssembly SQLite lookup when version is downloaded on this device
  if (state.user && window.LPJOfflineBible) {
    try {
      const localPrimary = await window.LPJOfflineBible.queryPassage(state.user.id, ref, scriptureReaderState.version);
      let localCompare = null;
      if (scriptureReaderState.compareOn && scriptureReaderState.compareVersion !== scriptureReaderState.version) {
        localCompare = await window.LPJOfflineBible.queryPassage(state.user.id, ref, scriptureReaderState.compareVersion);
      }
      if (localPrimary && (!scriptureReaderState.compareOn || localCompare || !navigator.onLine)) {
        scriptureReaderState.lastPrimary = localPrimary;
        $("scripture-modal-title").textContent = `${localPrimary.reference} (${localPrimary.version})`;
        if ($("scripture-ref-input")) $("scripture-ref-input").value = localPrimary.reference;
        if ($("scripture-bg-link") && localPrimary.bible_gateway_url) {
          $("scripture-bg-link").href = localPrimary.bible_gateway_url;
          $("scripture-bg-link").textContent = `Open ${localPrimary.version} on Bible Gateway →`;
        }
        body.classList.toggle("compare-active", Boolean(scriptureReaderState.compareOn && localCompare));
        body.innerHTML = renderSingleScripturePane(localPrimary) + (localCompare ? renderSingleScripturePane(localCompare) : "");
        renderScriptureDictQuickWords();
        return;
      }
    } catch (_) {}
  }

  const cmpParam = scriptureReaderState.compareOn
    ? `&compare_version=${encodeURIComponent(scriptureReaderState.compareVersion)}`
    : "";
  const path = `/api/journal/scripture?ref=${encodeURIComponent(ref)}&version=${encodeURIComponent(scriptureReaderState.version)}${cmpParam}`;

  try {
    const data = await api(path);
    if (Array.isArray(data.versions) && data.versions.length) {
      scriptureReaderState.versions = data.versions;
      renderScriptureVersionControls();
      syncDefaultBibleVersionSelect();
    }
    if (Array.isArray(data.dictionaries)) {
      scriptureReaderState.dictionaries = data.dictionaries;
      renderScriptureDictPills();
    }
    const primary = data.primary;
    const comparison = data.comparison;
    scriptureReaderState.lastPrimary = primary;
    if (primary && primary.reference) {
      $("scripture-modal-title").textContent = `${primary.reference} (${primary.version})`;
      if ($("scripture-ref-input")) $("scripture-ref-input").value = primary.reference;
      if ($("scripture-bg-link") && primary.bible_gateway_url) {
        $("scripture-bg-link").href = primary.bible_gateway_url;
        $("scripture-bg-link").textContent = `Open ${primary.version} on Bible Gateway →`;
      }
    }
    body.classList.toggle("compare-active", Boolean(scriptureReaderState.compareOn && comparison));
    body.innerHTML = renderSingleScripturePane(primary) + (comparison ? renderSingleScripturePane(comparison) : "");
    renderScriptureDictQuickWords();
  } catch (err) {
    body.classList.remove("compare-active");
    const offlineBibles = [...scriptureReaderState.deviceOfflineMap.values()].filter((m) => m.moduleType === "bible");
    const quickSwitchHtml = offlineBibles.length
      ? `<div class="stack-sm"><div class="muted-label">Available 100% offline on this device:</div><div class="btn-group">${offlineBibles
          .map((m) => `<button type="button" class="btn btn-secondary btn-sm" data-scripture-ver="${escapeHtml(m.code)}">Read in ${escapeHtml(m.code)}</button>`)
          .join("")}</div></div>`
      : `<div class="btn-group"><button type="button" class="btn btn-soft btn-sm" data-go-studio-scripture="true">Download a Bible for Offline Use in Studio</button></div>`;
    body.innerHTML = `<div class="scripture-licensed-box"><div class="error-text">${escapeHtml(err.message)}</div>${quickSwitchHtml}</div>`;
  }
}

function openScriptureModal(rawCitation, initialTab = "verses", initialDictQuery = "") {
  const modal = $("scripture-modal");
  if (!modal) return;
  const scrCfg = getScriptureStyle(state.user && state.user.studio_config);
  scriptureReaderState.ref = String(rawCitation || "").trim();
  scriptureReaderState.version = scrCfg.default_version || "BSB";
  scriptureReaderState.compareVersion = scriptureReaderState.version === "KJV" ? "BSB" : "KJV";
  if ($("scripture-ref-input")) $("scripture-ref-input").value = scriptureReaderState.ref;
  modal.classList.remove("hidden");
  setScriptureModalTab(initialTab);
  if (initialTab === "dictionary") {
    if (initialDictQuery) searchScriptureDictionary(initialDictQuery);
    else loadMySwordModules();
  } else {
    fetchAndRenderScriptureReader();
  }
}

function closeScriptureModal() {
  const modal = $("scripture-modal");
  if (modal) modal.classList.add("hidden");
}

function closePersonModal() {
  const modal = $("person-modal");
  if (modal) modal.classList.add("hidden");
}

function renderChaptersBook(book) {
  const host = $("chapters-book-preview");
  if (!host || !book) return;
  lastChaptersBookData = book;
  const st = book.stats || {};

  const gemsHtml = (book.pinned_gems || []).length
    ? book.pinned_gems
        .map((g) => `<div class="person-history-item"><strong>${escapeHtml(g.entry_date)}</strong> (${escapeHtml(g.domain)}): ${escapeHtml(g.text)}</div>`)
        .join("")
    : (book.headlines || []).length
      ? book.headlines.map((h) => `<div class="person-history-item"><strong>${escapeHtml(h.entry_date)}:</strong> ${escapeHtml(h.headline)}</div>`).join("")
      : '<p class="muted-label">Pin meaningful entries or write chapter headlines to highlight them here.</p>';

  const themesHtml = (book.theme_trajectories || []).length
    ? book.theme_trajectories
        .map(
          (t) => `
          <div class="person-history-item" style="border-left:4px solid ${escapeHtml(t.color || "#D95D39")}">
            <strong>${escapeHtml(t.name)}</strong> <span class="muted-label">(${t.count} signals ; ${t.share_pct}% share)</span>
            ${(t.highlights || []).map((hi) => `<div class="muted-label">• [${escapeHtml(hi.entry_date)}] ${escapeHtml(hi.title)}</div>`).join("")}
          </div>`
        )
        .join("")
    : '<p class="muted-label">No Life Theme signals recorded in this window yet.</p>';

  const winsHtml = (book.business_wins || []).length
    ? book.business_wins
        .slice(0, 10)
        .map((w) => `<div class="person-history-item"><strong>${escapeHtml(w.entry_date)}</strong> (Value ${w.business_value_score}/5): ${escapeHtml(w.title)}</div>`)
        .join("")
    : '<p class="muted-label">No business wins recorded in this period yet.</p>';

  const decsHtml = (book.decisions || []).length
    ? book.decisions
        .map(
          (d) => `
          <div class="person-history-item">
            <strong>[${escapeHtml(d.entry_date)}] ${escapeHtml(d.title)}</strong>
            <div class="muted-label">Confidence ${d.confidence_score}/10${d.outcome_score != null ? ` ; Outcome ${d.outcome_score}/5` : " ; Open"}</div>
            ${d.actual_outcome ? `<div>Outcome: ${escapeHtml(d.actual_outcome)}</div>` : ""}
          </div>`
        )
        .join("")
    : '<p class="muted-label">No strategic decisions recorded in this period yet.</p>';

  host.innerHTML = `
    <div>
      <h3>${escapeHtml(book.title)}</h3>
      <p class="muted-label">${escapeHtml(book.start_date)} to ${escapeHtml(book.end_date)} ; ${st.days_logged || 0} days logged ; ${st.captures_count || 0} entries ; ${st.total_deep_work || 0}h deep work ; ${st.outcomes_completion_pct || 0}% outcomes hit</p>
    </div>
    <div class="book-section-block stack-sm">
      <h4>1. Defining Headlines and Pinned Gems</h4>
      ${gemsHtml}
    </div>
    <div class="book-section-block stack-sm">
      <h4>2. Life Theme Trajectories</h4>
      ${themesHtml}
    </div>
    <div class="book-section-block stack-sm">
      <h4>3. Business Wins and Strategic Signals</h4>
      ${winsHtml}
    </div>
    <div class="book-section-block stack-sm">
      <h4>4. Decision Ledger and Calibration</h4>
      ${decsHtml}
    </div>`;
}

async function loadChaptersBook() {
  if (!state.user) return;
  const year = ($("book-year-select") && $("book-year-select").value) || String(new Date().getFullYear());
  const period = ($("book-period-select") && $("book-period-select").value) || "YEAR";
  const host = $("chapters-book-preview");
  if (host) host.innerHTML = '<p class="muted-label">Compiling your Chapters Book...</p>';
  try {
    const book = await api(`/api/analytics/chapters-book?year=${encodeURIComponent(year)}&period=${encodeURIComponent(period)}`);
    renderChaptersBook(book);
  } catch (err) {
    if (host) host.innerHTML = `<p class="error-text">${escapeHtml(err.message)}</p>`;
  }
}

/* Quick Privacy Lock (Salted SHA-256 PIN + Optional Device WebAuthn Passkey) */
function pinStorageKey() {
  return state.user ? `lpj_privacy_lock_${state.user.id}` : null;
}

function getPinLockConfig() {
  const key = pinStorageKey();
  if (!key) return null;
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : null;
  } catch (_) {
    return null;
  }
}

function savePinLockConfig(cfg) {
  const key = pinStorageKey();
  if (!key) return;
  if (!cfg) localStorage.removeItem(key);
  else localStorage.setItem(key, JSON.stringify(cfg));
}

async function hashPinWithSalt(pin, salt) {
  const data = new TextEncoder().encode(`${salt}:${pin}`);
  const buf = await crypto.subtle.digest("SHA-256", data);
  return Array.from(new Uint8Array(buf))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

function renderPinLockStatus() {
  const cfg = getPinLockConfig();
  const enabled = Boolean(cfg && cfg.pinHash);
  if ($("lock-menu-label")) {
    $("lock-menu-label").textContent = enabled ? "Lock Journal" : "Set Privacy Lock";
  }
  if ($("btn-clear-pin-lock")) $("btn-clear-pin-lock").classList.toggle("hidden", !enabled);
  if ($("pin-autolock-toggle")) $("pin-autolock-toggle").checked = Boolean(cfg && cfg.autoLock);
  if ($("pin-lock-status-pill")) {
    $("pin-lock-status-pill").textContent = enabled
      ? (cfg.passkeyId ? "PIN + Biometric Active" : "PIN Lock Active")
      : "Disabled";
  }
}

function lockAppScreen() {
  const cfg = getPinLockConfig();
  if (!cfg || !cfg.pinHash) {
    switchView("studio");
    setHubPanel("studio", "privacy");
    toast("Set a 4 to 6 digit PIN here to enable Quick Privacy Lock.");
    return;
  }
  const overlay = $("privacy-lock-overlay");
  if (!overlay) return;
  if ($("privacy-unlock-pin")) $("privacy-unlock-pin").value = "";
  if ($("privacy-unlock-error")) $("privacy-unlock-error").classList.add("hidden");
  if ($("btn-unlock-biometric")) {
    $("btn-unlock-biometric").classList.toggle("hidden", !cfg.passkeyId);
  }
  applyFestiveSeasonOverlay(state.user && state.user.studio_config);
  overlay.classList.remove("hidden");
  if ($("privacy-unlock-pin")) $("privacy-unlock-pin").focus();
}

function unlockAppScreen() {
  const overlay = $("privacy-lock-overlay");
  if (overlay) overlay.classList.add("hidden");
  if ($("privacy-unlock-pin")) $("privacy-unlock-pin").value = "";
}

function b64UrlEncode(buf) {
  const bytes = new Uint8Array(buf);
  let bin = "";
  bytes.forEach((b) => { bin += String.fromCharCode(b); });
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function b64UrlDecode(str) {
  const pad = "=".repeat((4 - (str.length % 4)) % 4);
  const b64 = (str + pad).replace(/-/g, "+").replace(/_/g, "/");
  const bin = atob(b64);
  const arr = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i += 1) arr[i] = bin.charCodeAt(i);
  return arr.buffer;
}

async function registerBiometricPasskey() {
  const cfg = getPinLockConfig();
  if (!cfg || !cfg.pinHash) {
    toast("Enable a 4 to 6 digit PIN lock first as your fallback.");
    return;
  }
  if (!window.PublicKeyCredential || !navigator.credentials) {
    toast("Biometric Passkey is not supported on this browser; PIN lock remains active.");
    return;
  }
  try {
    const challenge = crypto.getRandomValues(new Uint8Array(32));
    const userIdBytes = new TextEncoder().encode(state.user.id.slice(0, 32));
    const cred = await navigator.credentials.create({
      publicKey: {
        challenge,
        rp: { name: "Life Pause Journal" },
        user: {
          id: userIdBytes,
          name: state.user.email || "member",
          displayName: state.user.full_name || "Journal Member",
        },
        pubKeyCredParams: [{ alg: -7, type: "public-key" }, { alg: -257, type: "public-key" }],
        authenticatorSelection: { authenticatorAttachment: "platform", userVerification: "required" },
        timeout: 45000,
      },
    });
    if (cred && cred.rawId) {
      cfg.passkeyId = b64UrlEncode(cred.rawId);
      savePinLockConfig(cfg);
      renderPinLockStatus();
      toast("Biometric Passkey linked to Quick Privacy Lock.");
    }
  } catch (err) {
    toast("Biometric setup cancelled or unavailable on this device.");
  }
}

async function unlockWithBiometricPasskey() {
  const cfg = getPinLockConfig();
  if (!cfg || !cfg.passkeyId || !navigator.credentials) return;
  try {
    const challenge = crypto.getRandomValues(new Uint8Array(32));
    const assertion = await navigator.credentials.get({
      publicKey: {
        challenge,
        allowCredentials: [{ type: "public-key", id: b64UrlDecode(cfg.passkeyId) }],
        userVerification: "required",
        timeout: 45000,
      },
    });
    if (assertion) {
      unlockAppScreen();
      toast("Unlocked via device biometrics.");
    }
  } catch (_) {
    if ($("privacy-unlock-error")) {
      $("privacy-unlock-error").textContent = "Biometric verification cancelled; enter your PIN.";
      $("privacy-unlock-error").classList.remove("hidden");
    }
  }
}

function renderChapter(chapter) {
  $("pulse-headline").value = chapter.headline || "";
  $("m-sleep").value = chapter.sleep_hours != null ? chapter.sleep_hours : "";
  $("m-deep").value = chapter.deep_work_hours != null ? chapter.deep_work_hours : "";

  const sliderMap = [
    ["energy", chapter.energy_am || 3],
    ["clarity", chapter.clarity_am || 3],
    ["mood", chapter.mood_pm || 3],
    ["focus", chapter.focus_pm || 3],
    ["stress", chapter.stress_pm || 2],
    ["fulfillment", chapter.fulfillment_pm || 3],
  ];
  sliderMap.forEach(([key, val]) => {
    $(`m-${key}`).value = val;
    updateSliderDescriptor(key, val);
  });

  if (state.activeView === "today") {
    if (chapter.headline) {
      $("hero-tagline").textContent = chapter.headline;
    } else {
      $("hero-tagline").textContent = "Capture life as it unfolds; turn daily moments into clear insight.";
    }
  }

  renderOutcomes(chapter.top_outcomes || []);
  renderCaptures(chapter.captures || []);
  refreshAutoWrapFields();
}

function renderOutcomes(outcomes) {
  const list = $("outcomes-list");
  const doneCnt = (outcomes || []).filter((o) => o.done).length;
  if ($("fab-outcomes-badge")) {
    $("fab-outcomes-badge").textContent = `${doneCnt}/${Math.max(3, (outcomes || []).length)}`;
  }
  if (!outcomes.length) {
    list.innerHTML = '<p class="muted-label">Add up to 3 high-leverage outcomes for today.</p>';
    return;
  }
  list.innerHTML = outcomes
    .map(
      (item, idx) => `
      <div class="outcome-row ${item.done ? "done" : ""}">
        <label class="outcome-left">
          <input type="checkbox" data-outcome-toggle="${idx}" ${item.done ? "checked" : ""}>
          <span>${escapeHtml(item.title)}</span>
        </label>
        <div class="btn-group">
          <span class="signal-chip">${escapeHtml(item.domain)}</span>
          <button type="button" class="btn btn-ghost btn-sm" data-outcome-del="${idx}">x</button>
        </div>
      </div>`
    )
    .join("");
}

function getCapturePrimaryPillar(cap) {
  if (cap.signals && cap.signals.length > 0 && cap.signals[0].pillar) {
    return cap.signals[0].pillar;
  }
  return cap.domain === "business" ? "work_business" : "mind";
}

function describeSignalAnalyticsBridge(sig) {
  const sp = getPillarMeta(sig.pillar);
  const parts = [`${sp.name} Balance`];
  if (sig.energy_impact !== 0) parts.push("Energy and Rhythm");
  if (sig.domain === "business" || sig.domain === "both") {
    if (sig.signal_type === "business_idea" || sig.signal_type === "market_signal") {
      parts.push("Opportunity Radar");
    } else if (sig.signal_type === "win" || sig.signal_type === "blocker") {
      parts.push("Wins and Friction");
    } else {
      parts.push("Business Cockpit");
    }
  }
  return `Feeds ${parts.join(", ")}`;
}

function renderSingleCaptureCard(cap, options = {}) {
  const showDate = Boolean(options.showDate);
  const alwaysExpanded = Boolean(options.alwaysExpanded);
  const timeStr = new Date(cap.captured_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  const datePretty = showDate
    ? new Date(cap.entry_date + "T12:00:00").toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric", year: "numeric" })
    : "";
  const primaryPillarId = getCapturePrimaryPillar(cap);
  const primaryPillar = getPillarMeta(primaryPillarId);
  const cardColor = primaryPillar.color || "#D95D39";

  if (state.editingCaptureId === cap.id) {
    const activePillars = (state.user && state.user.pillars_config) || [];
    const archivedPillars = (state.user && state.user.studio_config && state.user.studio_config.archived_pillars) || [];
    const allChoices = activePillars.slice();
    if (primaryPillarId && !allChoices.some((p) => p.id === primaryPillarId)) {
      const archHit = archivedPillars.find((a) => a.id === primaryPillarId);
      allChoices.unshift(archHit || { id: primaryPillarId, name: primaryPillar.name || primaryPillarId });
    }
    const pillarOpts = allChoices
      .map((p) => `<option value="${escapeHtml(p.id)}" ${p.id === primaryPillarId ? "selected" : ""}>${escapeHtml(p.name)}</option>`)
      .join("");
    const rawVal = cap.raw_text || cap.transcript || "";
    return `
      <article class="capture-item" style="--card-pillar:${escapeHtml(cardColor)}" data-edit-card="${escapeHtml(cap.id)}">
        <div class="capture-edit-box">
          <div class="card-header">
            <span class="capture-pillar-pill">Editing ; ${escapeHtml(primaryPillar.name)}</span>
            <span class="muted-label">${showDate ? escapeHtml(datePretty) : escapeHtml(timeStr)}</span>
          </div>
          <div class="format-toolbar sticky-format-bar" data-edit-toolbar="${escapeHtml(cap.id)}">
            <button type="button" class="fmt-btn" data-edit-fmt="bold"><strong>B</strong></button>
            <button type="button" class="fmt-btn" data-edit-fmt="italic"><em>I</em></button>
            <button type="button" class="fmt-btn" data-edit-fmt="heading">H</button>
            <button type="button" class="fmt-btn" data-edit-fmt="number">1. List</button>
            <button type="button" class="fmt-btn" data-edit-fmt="bullet">• List</button>
            <button type="button" class="fmt-btn" data-edit-fmt="check">Task</button>
            <button type="button" class="fmt-btn" data-edit-fmt="quote">Quote</button>
            <button type="button" class="fmt-btn fmt-scripture-btn" data-edit-fmt="scripture" title="Mark selected text as Scripture">Scripture</button>
            <div class="textcolor-picker-group" role="group" aria-label="Edit text colors">
              <span class="hl-label">A</span>
              <button type="button" class="tc-swatch" data-edit-tc="#C92A2A" style="--tc:#C92A2A" title="Red text">A</button>
              <button type="button" class="tc-swatch" data-edit-tc="#1D4ED8" style="--tc:#1D4ED8" title="Blue text">A</button>
              <button type="button" class="tc-swatch" data-edit-tc="#15803D" style="--tc:#15803D" title="Green text">A</button>
              <button type="button" class="tc-swatch" data-edit-tc="#7C3AED" style="--tc:#7C3AED" title="Purple text">A</button>
              <button type="button" class="tc-swatch" data-edit-tc="#B45309" style="--tc:#B45309" title="Amber text">A</button>
              <label class="tc-custom-label" title="Pick custom text color">
                <span>+</span>
                <input type="color" class="tc-custom-input edit-custom-tc" value="#C92A2A" aria-label="Custom edit text color">
              </label>
            </div>
            <div class="highlight-picker-group">
              <span class="hl-label">HL</span>
              <button type="button" class="hl-swatch hl-yellow" data-edit-hl="yellow" title="Highlight yellow"></button>
              <button type="button" class="hl-swatch hl-mint" data-edit-hl="mint" title="Highlight mint"></button>
              <button type="button" class="hl-swatch hl-coral" data-edit-hl="coral" title="Highlight coral"></button>
              <button type="button" class="hl-swatch hl-sky" data-edit-hl="sky" title="Highlight sky"></button>
              <button type="button" class="hl-swatch hl-lavender" data-edit-hl="lavender" title="Highlight lavender"></button>
            </div>
          </div>
          <textarea class="edit-capture-textarea capture-textarea-flex" rows="5">${escapeHtml(rawVal)}</textarea>
          <div class="edit-floating-bar">
            <div class="composer-tools">
              <select class="edit-capture-pillar">${pillarOpts}</select>
              <select class="edit-capture-domain">
                <option value="personal" ${cap.domain === "personal" ? "selected" : ""}>Personal</option>
                <option value="business" ${cap.domain === "business" ? "selected" : ""}>Business</option>
                <option value="both" ${cap.domain === "both" ? "selected" : ""}>Both</option>
              </select>
              <select class="edit-capture-visibility">
                <option value="private" ${cap.visibility === "private" ? "selected" : ""}>Private</option>
                <option value="business_workspace" ${cap.visibility === "business_workspace" ? "selected" : ""}>Business View</option>
                <option value="shareable" ${cap.visibility === "shareable" ? "selected" : ""}>Shareable</option>
              </select>
            </div>
            <div class="btn-group">
              <button type="button" class="btn btn-soft btn-sm" data-cancel-edit="${escapeHtml(cap.id)}">Cancel</button>
              <button type="button" class="btn btn-primary btn-sm" data-save-edit="${escapeHtml(cap.id)}">Save Changes</button>
            </div>
          </div>
        </div>
      </article>`;
  }

  const signals = cap.signals || [];
  const activeSigId = state.expandedSignalByCapture[cap.id] || null;
  const activeSig = signals.find((s) => s.id === activeSigId) || null;
  const isExpanded = alwaysExpanded || Boolean(state.expandedCaptures[cap.id]) || Boolean(activeSig);

  const chips = signals
    .map((s) => {
      const p = getPillarMeta(s.pillar);
      const isSelected = activeSig && activeSig.id === s.id;
      const toneWord = s.sentiment >= 0.25 ? "Positive" : s.sentiment <= -0.25 ? "Friction" : "Steady";
      const valTag = s.business_value_score > 0 ? ` ; Value ${s.business_value_score}/5` : "";
      const typeLabel = String(s.signal_type || "signal").replace(/_/g, " ");
      const capType = typeLabel.charAt(0).toUpperCase() + typeLabel.slice(1);
      return `<button type="button" class="signal-summary-pill ${isSelected ? "active" : ""}" style="--sig-color:${escapeHtml(p.color)}" data-inspect-signal="${escapeHtml(s.id)}" data-inspect-capture="${escapeHtml(cap.id)}" title="Click to inspect how this signal links to Analytics and Intelligence"><span class="signal-chip-dot" style="background:${escapeHtml(p.color)}"></span><span>${escapeHtml(capType)} ; ${escapeHtml(toneWord)}${escapeHtml(valTag)}</span></button>`;
    })
    .join("");

  let inspectorHtml = "";
  if (activeSig) {
    const sp = getPillarMeta(activeSig.pillar);
    const sentPct = Math.round(((activeSig.sentiment + 1) / 2) * 100);
    const sentLeft = activeSig.sentiment >= 0 ? 50 : sentPct;
    const sentWidth = Math.max(4, Math.abs(sentPct - 50));
    const sentColor = activeSig.sentiment >= 0.2 ? "#169873" : activeSig.sentiment <= -0.2 ? "#D95D39" : "#E8A838";
    const sentWord = activeSig.sentiment >= 0.25 ? "Positive" : activeSig.sentiment <= -0.25 ? "Friction" : "Balanced";
    const energyLabel =
      activeSig.energy_impact >= 2
        ? "+2 Peak Boost"
        : activeSig.energy_impact === 1
          ? "+1 Energizing"
          : activeSig.energy_impact === -1
            ? "-1 Light Drain"
            : activeSig.energy_impact <= -2
              ? "-2 Heavy Drain"
              : "0 Neutral";
    const tagLinks = (activeSig.tags || [])
      .map((t) => `<button type="button" class="signal-tag-link" data-filter-tag="${escapeHtml(t)}">#${escapeHtml(t)}</button>`)
      .join("");
    const bridgeLabel = describeSignalAnalyticsBridge(activeSig);
    const isBizSig = activeSig.domain === "business" || activeSig.domain === "both";
    inspectorHtml = `
      <div class="signal-inspector-drawer" style="--card-pillar:${escapeHtml(sp.color)}">
        <div class="signal-inspector-head">
          <div>
            <div class="signal-inspector-title">${escapeHtml(activeSig.title || sp.name)}</div>
            <div class="muted-label">${escapeHtml(sp.name)} ; ${escapeHtml(String(activeSig.signal_type).replace(/_/g, " "))} ; ${escapeHtml(activeSig.domain)}</div>
          </div>
          <div class="btn-group">
            <button type="button" class="btn btn-soft btn-sm" data-inline-signal-status="${escapeHtml(activeSig.id)}" data-inline-signal-capture="${escapeHtml(cap.id)}" title="Click to cycle signal status">${escapeHtml(activeSig.status || "active")}</button>
            <button type="button" class="btn btn-ghost btn-sm" data-inspect-signal="${escapeHtml(activeSig.id)}" data-inspect-capture="${escapeHtml(cap.id)}">Close</button>
          </div>
        </div>
        <div class="signal-analytics-bridge">
          <span><strong>Analytics Link:</strong> ${escapeHtml(bridgeLabel)}</span>
          <div class="btn-group">
            <button type="button" class="btn btn-soft btn-sm" data-signal-go-stats="${escapeHtml(activeSig.pillar)}">View in Stats →</button>
            ${isBizSig ? '<button type="button" class="btn btn-secondary btn-sm" data-signal-go-biz="1">View in Business →</button>' : ""}
          </div>
        </div>
        ${activeSig.detail ? `<div class="signal-inspector-detail">${escapeHtml(activeSig.detail)}</div>` : ""}
        <div class="signal-meters-grid">
          <div class="signal-meter-box">
            <div class="signal-meter-label"><span>Sentiment</span><span>${escapeHtml(sentWord)} (${activeSig.sentiment >= 0 ? "+" : ""}${activeSig.sentiment})</span></div>
            <div class="sentiment-track"><span class="sentiment-mid"></span><span class="sentiment-fill" style="left:${sentLeft}%;width:${sentWidth}%;background:${sentColor}"></span></div>
          </div>
          <div class="signal-meter-box">
            <div class="signal-meter-label"><span>Energy Impact</span><span>${escapeHtml(energyLabel)}</span></div>
            <div class="sentiment-track"><span class="sentiment-mid"></span><span class="sentiment-fill" style="left:${activeSig.energy_impact >= 0 ? 50 : 50 + activeSig.energy_impact * 25}%;width:${Math.max(4, Math.abs(activeSig.energy_impact) * 25)}%;background:${activeSig.energy_impact >= 0 ? "#169873" : "#D95D39"}"></span></div>
          </div>
          <div class="signal-meter-box">
            <div class="signal-meter-label"><span>Business Leverage</span><span>${activeSig.business_value_score}/5</span></div>
            <div>${renderValuePips(activeSig.business_value_score)}</div>
          </div>
        </div>
        ${tagLinks ? `<div class="chip-row">${tagLinks}</div>` : ""}
      </div>`;
  }

  let mediaHtml = "";
  if (cap.media_url) {
    if (cap.modality === "voice") {
      mediaHtml = `<audio controls src="${escapeHtml(cap.media_url)}"></audio>`;
    } else {
      mediaHtml = `<img class="capture-photo" src="${escapeHtml(cap.media_url)}" alt="Journal memory">`;
    }
  }

  const isPendingSync = Boolean(cap._offlineQueued);
  const isEnriching = cap.enrichment_status === "enriching";
  const isAiEnriched = cap.enrichment_status === "ai_enriched";
  const extractLabel = isAiEnriched ? "Re-analyze" : "Extract";
  const pinSvg = cap.is_pinned
    ? '<svg class="sf-icon-xs" viewBox="0 0 24 24" fill="currentColor" stroke="currentColor" stroke-width="1.8"><path d="M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z"/></svg>'
    : '<svg class="sf-icon-xs" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z"/></svg>';

  const rawTextPlain = String(cap.raw_text || cap.transcript || "")
    .replace(/\{color:#[0-9a-fA-F]{6}\}/g, "")
    .replace(/\{\/color\}/g, "")
    .replace(/==(yellow|mint|coral|sky|lavender):/g, "")
    .replace(/==/g, "");
  const actionsHtml = isPendingSync
    ? `
      <span class="pending-sync-badge">Pending Sync</span>
      <button type="button" class="btn btn-secondary btn-sm" data-retry-pending="${escapeHtml(cap._pendingQueueId || "")}">Retry</button>
      <button type="button" class="btn btn-ghost btn-sm" data-discard-pending="${escapeHtml(cap._pendingQueueId || "")}">Discard</button>`
    : `
      ${!alwaysExpanded ? `<button type="button" class="btn btn-soft btn-sm" data-toggle-expand="${escapeHtml(cap.id)}">${isExpanded ? "Collapse" : "Expand"}</button>` : ""}
      <button type="button" class="btn btn-soft btn-sm" data-extract-capture="${escapeHtml(cap.id)}" title="Run intentional AI signal extraction on this entry">${extractLabel}</button>
      <button type="button" class="btn btn-soft btn-sm ${cap.is_pinned ? "btn-pin-active" : ""}" data-pin-capture="${escapeHtml(cap.id)}" title="${cap.is_pinned ? "Unpin entry" : "Pin entry"}">${pinSvg}<span>${cap.is_pinned ? "Pinned" : "Pin"}</span></button>
      ${showDate ? `<button type="button" class="btn btn-ghost btn-sm" data-jump-date="${escapeHtml(cap.entry_date)}">Open Day</button>` : ""}
      <button type="button" class="btn btn-soft btn-sm" data-edit-capture="${escapeHtml(cap.id)}">Edit</button>
      <button type="button" class="btn btn-ghost btn-sm" data-del-capture="${escapeHtml(cap.id)}">Remove</button>`;

  if (!isExpanded) {
    return `
      <article class="capture-item is-collapsed ${isPendingSync ? "capture-pending" : ""}" style="--card-pillar:${escapeHtml(cardColor)}" data-domain="${escapeHtml(cap.domain)}">
        <div class="capture-vital-summary">
          <div class="btn-group">
            <span class="capture-pillar-pill">${escapeHtml(primaryPillar.name)}</span>
            ${showDate ? `<span class="stream-date-pill">${escapeHtml(datePretty)}</span>` : ""}
            <span class="muted-label">${escapeHtml(timeStr)} ; ${escapeHtml(cap.domain)}${cap.modality !== "text" ? ` ; ${escapeHtml(cap.modality)}` : ""}</span>
            ${cap.is_pinned ? '<span class="art-chip">Pinned</span>' : ""}
          </div>
          <div class="btn-group">
            ${!isPendingSync ? `<button type="button" class="btn btn-soft btn-sm" data-edit-capture="${escapeHtml(cap.id)}">Edit</button>` : ""}
            <button type="button" class="btn btn-secondary btn-sm" data-toggle-expand="${escapeHtml(cap.id)}">Expand</button>
          </div>
        </div>
        <div class="capture-body-preview" data-toggle-expand="${escapeHtml(cap.id)}" title="Tap to expand full entry">${highlightScripturePreview(rawTextPlain.slice(0, 180))}${rawTextPlain.length > 180 ? "..." : ""}</div>
        ${chips ? `<div class="chip-row">${chips}</div>` : ""}
      </article>`;
  }

  return `
    <article class="capture-item ${isPendingSync ? "capture-pending" : ""}" style="--card-pillar:${escapeHtml(cardColor)}" data-domain="${escapeHtml(cap.domain)}">
      <div class="capture-head">
        <div class="btn-group">
          <span class="capture-pillar-pill">${escapeHtml(primaryPillar.name)}</span>
          ${showDate ? `<span class="stream-date-pill">${escapeHtml(datePretty)}</span>` : ""}
          <span>${escapeHtml(timeStr)} ; ${escapeHtml(cap.modality)} ; ${escapeHtml(cap.domain)}</span>
          ${isEnriching ? '<span class="art-chip">Refining AI...</span>' : isAiEnriched ? '<span class="art-chip">AI Signals</span>' : ""}
        </div>
        <div class="capture-actions">
          ${actionsHtml}
        </div>
      </div>
      <div class="capture-body formatted-body">${renderFormattedText(cap.raw_text || cap.transcript || "")}</div>
      ${mediaHtml}
      <div class="chip-row">${chips}</div>
      ${inspectorHtml}
    </article>`;
}

function renderGroupedCapturesInto(containerEl, captures, groupingMode, options = {}) {
  if (!captures.length) {
    containerEl.innerHTML = `
      <div class="card">
        <p class="muted-label">${escapeHtml(options.emptyMessage || "No entries logged yet.")}</p>
      </div>`;
    return;
  }

  if (groupingMode === "timeline") {
    containerEl.innerHTML = captures.map((cap) => renderSingleCaptureCard(cap, options)).join("");
    return;
  }

  const groups = new Map();
  captures.forEach((cap) => {
    const pid = getCapturePrimaryPillar(cap);
    if (!groups.has(pid)) groups.set(pid, []);
    groups.get(pid).push(cap);
  });

  const orderedIds = ((state.user && state.user.pillars_config) || []).map((p) => p.id);
  const sortedKeys = Array.from(groups.keys()).sort((a, b) => {
    const ia = orderedIds.indexOf(a);
    const ib = orderedIds.indexOf(b);
    return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib);
  });

  containerEl.innerHTML = sortedKeys
    .map((pid) => {
      const pMeta = getPillarMeta(pid);
      const items = groups.get(pid);
      return `
        <section class="pillar-group" style="--group-pillar:${escapeHtml(pMeta.color || "#D95D39")}">
          <div class="pillar-group-header">
            <span class="pillar-group-title"><span class="pillar-dot"></span>${escapeHtml(pMeta.name)}</span>
            <span class="muted-label">${items.length} ${items.length === 1 ? "entry" : "entries"}</span>
          </div>
          <div class="stack-sm">${items.map((cap) => renderSingleCaptureCard(cap, options)).join("")}</div>
        </section>`;
    })
    .join("");
}

function renderCaptures(captures) {
  $("stream-count").textContent = `${captures.length} ${captures.length === 1 ? "entry" : "entries"}`;
  renderGroupedCapturesInto($("captures-list"), captures, state.streamGrouping, {
    showDate: false,
    emptyMessage: "No entries logged for this day yet. Write a quick note or record a voice pause above.",
  });
}

/* Live Quick Capture Intelligence Suggestions */
let suggestReqSeq = 0;

function scheduleDraftSuggestions() {
  if (state.suggestTimer) clearTimeout(state.suggestTimer);
  const text = ($("capture-input") && $("capture-input").value) || "";
  if (text.trim().length < 6) {
    suggestReqSeq += 1;
    if ($("capture-suggestions")) {
      $("capture-suggestions").classList.add("hidden");
      $("capture-suggestions").innerHTML = "";
    }
    return;
  }
  state.suggestTimer = setTimeout(fetchDraftSuggestions, 420);
}

async function fetchDraftSuggestions() {
  const box = $("capture-suggestions");
  if (!box || !state.user) return;
  const rawText = $("capture-input").value.trim();
  if (rawText.length < 6) {
    box.classList.add("hidden");
    box.innerHTML = "";
    return;
  }
  const reqId = ++suggestReqSeq;
  try {
    const res = await api("/api/journal/suggest", {
      method: "POST",
      body: JSON.stringify({ raw_text: rawText, domain: state.activeDomain }),
    });
    if (reqId !== suggestReqSeq) return;
    renderDraftSuggestions(res);
  } catch (_) {}
}

function renderDraftSuggestions(data) {
  const box = $("capture-suggestions");
  if (!box || !data) return;
  const tags = data.tags || [];
  const mentions = data.mentions || [];
  const suggestedPillar = data.suggested_pillar;
  const pillarReason = data.pillar_reason || "";
  const currentHint = $("pillar-hint") ? $("pillar-hint").value : "";

  const parts = [];
  if (suggestedPillar && !currentHint) {
    const pMeta = getPillarMeta(suggestedPillar);
    const reasonAttr = pillarReason ? ` title="${escapeHtml(pillarReason)}"` : "";
    parts.push(`<button type="button" class="suggest-chip theme-hint" data-set-theme="${escapeHtml(suggestedPillar)}"${reasonAttr}>Theme: ${escapeHtml(pMeta.name)}</button>`);
  }
  tags.forEach((t) => {
    parts.push(`<button type="button" class="suggest-chip" data-add-tag="${escapeHtml(t)}">+ #${escapeHtml(t)}</button>`);
  });
  mentions.forEach((m) => {
    parts.push(`<button type="button" class="suggest-chip mention" data-add-mention="${escapeHtml(m)}">+ @${escapeHtml(m)}</button>`);
  });

  if (!parts.length) {
    box.classList.add("hidden");
    box.innerHTML = "";
    return;
  }
  const label = data.source && data.source !== "local" ? "AI Smart Suggestions" : "Smart Suggestions";
  box.innerHTML = `<span class="suggest-label">${label}</span>${parts.join("")}`;
  box.classList.remove("hidden");
}

/* Option 1: Life Theme Bookshelf and Master-Detail Focused Reader */
function setStreamStage(stage) {
  state.streamStage = stage;
  $("stream-bookshelf-stage").classList.toggle("hidden", stage !== "bookshelf");
  $("stream-reader-stage").classList.toggle("hidden", stage !== "reader");
}

function updateMobileReaderSplit() {
  const split = $("stream-split-layout");
  const backList = $("btn-mobile-back-list");
  if (!split) return;
  split.classList.toggle("mobile-detail-open", Boolean(state.mobileDetailOpen));
  if (backList) {
    backList.classList.toggle("hidden", !state.mobileDetailOpen);
    backList.classList.toggle("visible", Boolean(state.mobileDetailOpen));
  }
}

let bookshelfReqSeq = 0;

async function loadBookshelfSummary() {
  setStreamStage("bookshelf");
  const qs = state.refStreamDomain !== "all" ? `?domain=${encodeURIComponent(state.refStreamDomain)}` : "";
  const path = `/api/journal/stream/summary${qs}`;
  const reqId = ++bookshelfReqSeq;

  const fastCached = memCacheGet(path);
  if (fastCached) {
    state.streamSummary = fastCached;
    renderBookshelf(fastCached);
  }

  try {
    const summary = await api(path);
    if (reqId !== bookshelfReqSeq || state.streamStage !== "bookshelf") return;
    state.streamSummary = summary;
    renderBookshelf(summary);
  } catch (err) {
    if (reqId === bookshelfReqSeq && state.streamStage === "bookshelf" && !fastCached) toast(err.message);
  }
}

function getCachedCardCopy(section, id, title, fallback) {
  const key = `${section}:${id}:${title}`;
  return state.aiCardCopy[key] || fallback;
}

async function hydrateEmptyCardDescriptions(section, emptyCards) {
  if (!state.user || !navigator.onLine || !emptyCards || !emptyCards.length) return;
  const uncached = emptyCards.filter((c) => !state.aiCardCopy[`${section}:${c.id}:${c.title}`]);
  if (!uncached.length) return;
  try {
    const res = await api("/api/journal/card-descriptions", {
      method: "POST",
      body: JSON.stringify({
        section,
        cards: uncached.map((c) => ({ id: c.id, title: c.title, context: c.context || "" })),
      }),
    });
    const map = (res && res.descriptions) || {};
    uncached.forEach((c) => {
      const generated = map[c.id];
      if (!generated) return;
      state.aiCardCopy[`${section}:${c.id}:${c.title}`] = generated;
      const slot = document.querySelector(`[data-ai-card-slot="${CSS.escape(`${section}:${c.id}`)}"]`);
      if (slot) slot.textContent = generated;
    });
  } catch (_) {}
}

function renderBookshelf(summary) {
  if (!summary) return;
  const summaryEl = $("stream-ref-summary");
  if (summaryEl) {
    summaryEl.textContent = `${summary.all_count} documented entries across ${summary.books.length} Life Themes ; ${summary.pinned_count} pinned.`;
  }

  const pinnedStrip = $("stream-pinned-strip");
  const gems = summary.pinned_preview || [];
  if (gems.length) {
    pinnedStrip.classList.remove("hidden");
    pinnedStrip.innerHTML = `
      <div class="pinned-strip-title">Pinned Reference Gems</div>
      <div class="pinned-gems-row">
        ${gems
          .map(
            (g) => `
            <button type="button" class="pinned-gem-chip" style="--gem-color:${escapeHtml(g.pillar_color)}" data-open-gem="${escapeHtml(g.id)}" data-gem-pillar="${escapeHtml(g.pillar)}">
              <span>${escapeHtml(g.snippet || g.pillar_name)}</span>
            </button>`
          )
          .join("")}
      </div>`;
  } else {
    pinnedStrip.classList.add("hidden");
    pinnedStrip.innerHTML = "";
  }

  const gridEl = $("stream-bookshelf-grid");
  if (gridEl) {
    gridEl.classList.remove("layout-compact", "layout-gallery");
    if (state.streamThemeLayout === "compact") gridEl.classList.add("layout-compact");
    else if (state.streamThemeLayout === "gallery") gridEl.classList.add("layout-gallery");
  }

  const emptyCards = [];
  const allFallback = "Every journal entry across all Life Themes in one calm searchable stream.";
  const allSnippet = summary.all_count === 0
    ? getCachedCardCopy("journal", "all", "All Life Themes", allFallback)
    : allFallback;
  if (summary.all_count === 0) {
    emptyCards.push({ id: "all", title: "All Life Themes", context: "" });
  }

  const allCard = `
    <button type="button" class="theme-book-card" style="--book-color:var(--primary)" data-open-book="all">
      <div class="book-card-top">
        <div class="book-card-title">All Life Themes</div>
        <span class="book-count-pill">${summary.all_count}</span>
      </div>
      <div class="book-snippet" ${summary.all_count === 0 ? 'data-ai-card-slot="journal:all"' : ""}>${escapeHtml(allSnippet)}</div>
      <div class="book-card-foot">
        <span>${summary.pinned_count ? `${summary.pinned_count} pinned` : "Complete archive"}</span>
        <span>Open →</span>
      </div>
    </button>`;

  const sortedBooks = (summary.books || []).slice();
  if (state.streamThemeSort === "alpha") {
    sortedBooks.sort((a, b) => String(a.name || "").localeCompare(String(b.name || "")));
  } else if (state.streamThemeSort === "recent") {
    sortedBooks.sort((a, b) => String(b.last_entry_date || "").localeCompare(String(a.last_entry_date || "")));
  } else if (state.streamThemeSort === "count") {
    sortedBooks.sort((a, b) => (b.count || 0) - (a.count || 0));
  }

  const bookCards = sortedBooks
    .map((b) => {
      const tagsHtml = (b.top_tags || [])
        .map((t) => `<span class="signal-chip">#${escapeHtml(t)}</span>`)
        .join("");
      const lastDate = b.last_entry_date
        ? new Date(b.last_entry_date + "T12:00:00").toLocaleDateString(undefined, { month: "short", day: "numeric" })
        : "No entries yet";
      const isEmpty = !b.count;
      const fallbackText = b.description || "Tap to view entries documented under this Life Theme.";
      const snippetText = isEmpty
        ? getCachedCardCopy("journal", b.id, b.name, fallbackText)
        : (b.latest_snippet || fallbackText);
      if (isEmpty) {
        emptyCards.push({ id: b.id, title: b.name, context: b.description || "" });
      }
      return `
        <button type="button" class="theme-book-card" style="--book-color:${escapeHtml(b.color)}" data-open-book="${escapeHtml(b.id)}">
          <div class="book-card-top">
            <div class="book-card-title">${escapeHtml(b.name)}</div>
            <span class="book-count-pill">${b.count} ${b.count === 1 ? "entry" : "entries"}</span>
          </div>
          <div class="book-snippet" ${isEmpty ? `data-ai-card-slot="${escapeHtml(`journal:${b.id}`)}"` : ""}>${escapeHtml(snippetText)}</div>
          ${tagsHtml ? `<div class="chip-row">${tagsHtml}</div>` : ""}
          <div class="book-card-foot">
            <span>${b.pinned_count ? `${b.pinned_count} pinned ; ` : ""}${escapeHtml(lastDate)}</span>
            <span>Open →</span>
          </div>
        </button>`;
    })
    .join("");

  $("stream-bookshelf-grid").innerHTML = allCard + bookCards;
  if (emptyCards.length) {
    hydrateEmptyCardDescriptions("journal", emptyCards);
  }
}

let themeBriefSeq = 0;

async function loadLivingThemeBrief(themeId) {
  const card = $("stream-theme-brief");
  if (!card || !state.user) return;
  const reqId = ++themeBriefSeq;
  const pMeta = themeId && themeId !== "all" ? getPillarMeta(themeId) : { name: "All Life Themes", color: "var(--primary)" };
  card.style.setProperty("--brief-color", pMeta.color || "var(--primary)");
  card.innerHTML = `<div class="muted-label">Synthesizing Living Theme Brief for ${escapeHtml(pMeta.name)}...</div>`;
  card.classList.remove("hidden");

  try {
    const brief = await api("/api/journal/stream/theme-brief", {
      method: "POST",
      body: JSON.stringify({ pillar: themeId || "all" }),
    });
    if (reqId !== themeBriefSeq) return;
    const patternsHtml = (brief.recurring_patterns || []).length
      ? `<ul class="theme-brief-list">${brief.recurring_patterns.map((p) => `<li>${escapeHtml(p)}</li>`).join("")}</ul>`
      : "";
    const srcBadge = brief.source === "gemini" ? `${brief.model}` : "Living Summary";
    card.innerHTML = `
      <div class="theme-brief-head">
        <div>
          <div class="theme-brief-kicker">Living Theme Brief ; Chapter So Far</div>
          <strong>${escapeHtml(brief.pillar_name)}</strong>
        </div>
        <div class="btn-group">
          <span class="art-chip">${escapeHtml(brief.momentum_tone || "Steady")}</span>
          <span class="art-chip">${escapeHtml(srcBadge)}</span>
        </div>
      </div>
      <p class="theme-brief-narrative">${escapeHtml(brief.chapter_so_far || "")}</p>
      ${patternsHtml}
      ${brief.open_thread ? `<div class="muted-label"><strong>Open Thread:</strong> ${escapeHtml(brief.open_thread)}</div>` : ""}`;
  } catch (_) {
    if (reqId === themeBriefSeq) card.classList.add("hidden");
  }
}

async function openThemeReader(themeId, options = {}) {
  state.refStreamTheme = themeId || "all";
  state.editingCaptureId = null;
  state.mobileDetailOpen = Boolean(options.focusCaptureId);
  setStreamStage("reader");
  loadLivingThemeBrief(state.refStreamTheme);
  await loadStreamPage(true, options.focusCaptureId || null);
}

let streamPageReqSeq = 0;

async function loadStreamPage(reset = true, focusCaptureId = null) {
  const reqId = ++streamPageReqSeq;
  const offset = reset ? 0 : state.streamNextOffset;
  const params = [`limit=25`, `offset=${offset}`, `sort=${encodeURIComponent(state.streamEntrySort || "pinned_first")}`];
  if (state.refStreamTheme && state.refStreamTheme !== "all") {
    params.push(`pillar=${encodeURIComponent(state.refStreamTheme)}`);
  }
  if (state.refStreamDomain && state.refStreamDomain !== "all") {
    params.push(`domain=${encodeURIComponent(state.refStreamDomain)}`);
  }
  if (state.refStreamModality && state.refStreamModality !== "all") {
    params.push(`modality=${encodeURIComponent(state.refStreamModality)}`);
  }
  if (state.refStreamQuery.trim()) {
    params.push(`q=${encodeURIComponent(state.refStreamQuery.trim())}`);
  }
  if (state.streamPinnedOnly) {
    params.push("pinned_only=true");
  }

  try {
    const data = await api(`/api/journal/stream?${params.join("&")}`);
    // Ignore stale out-of-order responses or background fetches while the user is actively editing
    if (reqId !== streamPageReqSeq || state.streamStage !== "reader") return;
    if (state.editingCaptureId && reset && !focusCaptureId) return;

    const activeEditBackup = state.editingCaptureId
      ? state.streamEntries.find((c) => c.id === state.editingCaptureId)
      : null;

    if (reset) {
      state.streamEntries = data.captures || [];
    } else {
      const seen = new Set(state.streamEntries.map((c) => c.id));
      (data.captures || []).forEach((c) => {
        if (!seen.has(c.id)) state.streamEntries.push(c);
      });
    }
    if (activeEditBackup && !state.streamEntries.some((c) => c.id === activeEditBackup.id)) {
      state.streamEntries.unshift(activeEditBackup);
    }

    state.streamTotal = data.total || 0;
    state.streamHasMore = Boolean(data.has_more);
    state.streamNextOffset = data.next_offset || state.streamEntries.length;

    const preferredId = state.editingCaptureId || focusCaptureId || state.selectedCaptureId;
    if (preferredId && state.streamEntries.some((c) => c.id === preferredId)) {
      state.selectedCaptureId = preferredId;
    } else {
      state.selectedCaptureId = state.streamEntries.length ? state.streamEntries[0].id : null;
    }
    if (state.streamEntries.length === 1 || state.editingCaptureId) {
      state.mobileDetailOpen = true;
    }
    renderStreamReader();
  } catch (err) {
    if (reqId === streamPageReqSeq) toast(err.message);
  }
}

function renderStreamReader() {
  const badge = $("reader-theme-badge");
  if (state.refStreamTheme === "all") {
    badge.textContent = state.streamPinnedOnly ? "All Pinned Entries" : "All Life Themes";
    badge.style.setProperty("--card-pillar", "var(--primary)");
  } else {
    const pMeta = getPillarMeta(state.refStreamTheme);
    badge.textContent = pMeta.name;
    badge.style.setProperty("--card-pillar", pMeta.color || "#D95D39");
  }

  $("reader-count-label").textContent = `${state.streamEntries.length} of ${state.streamTotal} ${state.streamTotal === 1 ? "entry" : "entries"}`;

  const masterList = $("stream-master-list");
  if (!state.streamEntries.length) {
    masterList.innerHTML = '<p class="muted-label">No entries match this filter yet.</p>';
    $("stream-detail-content").innerHTML = `
      <div class="card">
        <p class="muted-label">Select a Life Theme with entries or document a new pause in Today.</p>
      </div>`;
    $("btn-stream-load-more").classList.add("hidden");
    updateMobileReaderSplit();
    return;
  }

  masterList.innerHTML = state.streamEntries
    .map((cap) => {
      const pid = getCapturePrimaryPillar(cap);
      const pMeta = getPillarMeta(pid);
      const dateShort = new Date(cap.entry_date + "T12:00:00").toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
      const firstLine = String(cap.raw_text || cap.transcript || "").split(/\r?\n/)[0].replace(/^[#>*\-\d.\s]+/, "").trim() || "Journal entry";
      return `
        <button type="button" class="master-row ${cap.id === state.selectedCaptureId ? "active" : ""}" style="--row-color:${escapeHtml(pMeta.color || "#D95D39")}" data-select-entry="${escapeHtml(cap.id)}">
          <div class="master-row-head">
            <span>${cap.is_pinned ? "Pinned ; " : ""}${escapeHtml(dateShort)}</span>
            <span>${escapeHtml(cap.domain)}</span>
          </div>
          <div class="master-row-snippet">${escapeHtml(firstLine)}</div>
        </button>`;
    })
    .join("");

  $("btn-stream-load-more").classList.toggle("hidden", !state.streamHasMore);

  const selected =
    (state.editingCaptureId && state.streamEntries.find((c) => c.id === state.editingCaptureId)) ||
    state.streamEntries.find((c) => c.id === state.selectedCaptureId) ||
    state.streamEntries[0];
  if (selected) {
    state.selectedCaptureId = selected.id;
    $("stream-detail-content").innerHTML = renderSingleCaptureCard(selected, { showDate: true, alwaysExpanded: true });
    refreshAutoWrapFields($("stream-detail-pane"));
  }
  updateMobileReaderSplit();
}

async function togglePinCapture(captureId, anchorEl) {
  // 0ms optimistic flip in local chapter and stream state
  const flipInList = (list) => {
    if (!Array.isArray(list)) return null;
    const item = list.find((c) => c.id === captureId);
    if (item) {
      item.is_pinned = !item.is_pinned;
      return item.is_pinned;
    }
    return null;
  };
  const optimisticPin = flipInList(state.chapter && state.chapter.captures) ?? flipInList(state.streamEntries);
  if (state.chapter) renderCaptures(state.chapter.captures || []);
  if (state.activeView === "stream" && state.streamStage === "reader") renderStreamReader();
  softHaptic(12);
  if (optimisticPin) celebrateSpark(anchorEl);

  try {
    const res = await api(`/api/journal/captures/${captureId}/pin`, { method: "PATCH" });
    toast(res.is_pinned ? "Pinned for quick reference." : "Removed pin.");
    if (state.activeView === "stream") {
      if (state.streamStage === "reader") loadStreamPage(true, captureId);
      else loadBookshelfSummary();
    }
  } catch (err) {
    // Revert optimistic flip on failure
    flipInList(state.chapter && state.chapter.captures);
    flipInList(state.streamEntries);
    if (state.chapter) renderCaptures(state.chapter.captures || []);
    if (state.activeView === "stream" && state.streamStage === "reader") renderStreamReader();
    toast(err.message);
  }
}

async function savePulse(customOutcomes = null) {
  const outcomes = customOutcomes != null ? customOutcomes : ((state.chapter && state.chapter.top_outcomes) || []);
  const body = {
    entry_date: state.activeDate,
    headline: $("pulse-headline").value.trim() || null,
    sleep_hours: $("m-sleep").value ? parseFloat($("m-sleep").value) : null,
    deep_work_hours: $("m-deep").value ? parseFloat($("m-deep").value) : null,
    energy_am: parseInt($("m-energy").value, 10),
    clarity_am: parseInt($("m-clarity").value, 10),
    mood_pm: parseInt($("m-mood").value, 10),
    focus_pm: parseInt($("m-focus").value, 10),
    stress_pm: parseInt($("m-stress").value, 10),
    fulfillment_pm: parseInt($("m-fulfillment").value, 10),
    top_outcomes: outcomes,
  };
  try {
    const updated = await api("/api/journal/chapter", { method: "PUT", body: JSON.stringify(body) });
    state.chapter = updated;
    renderChapter(updated);
    softHaptic(10);
    toast("Daily pulse saved.");
  } catch (err) {
    toast(err.message);
  }
}

async function saveCapture() {
  if (state.isSavingCapture) return;
  const text = $("capture-input").value.trim();
  const hasAudioBlob = Boolean(state.pendingAudioBlob);
  const hasMedia = Boolean(state.pendingMediaUrl || hasAudioBlob);
  if (!text && !hasMedia) {
    toast("Write a note, attach a photo, or record a voice thought first.");
    return;
  }
  const saveBtn = $("btn-save-capture");
  const prevLabel = saveBtn ? saveBtn.textContent : "Save Entry";
  state.isSavingCapture = true;
  if (saveBtn) {
    saveBtn.disabled = true;
    saveBtn.textContent = "Saving...";
  }
  try {
    // If user recorded a voice note and clicked Save Entry directly without transcribing, upload audio-only first
    if (state.pendingAudioBlob && !state.pendingMediaUrl) {
      const uploaded = await uploadVoiceAudioOnly();
      if (!uploaded) {
        return;
      }
    }

    const durSec = state.pendingAudioDuration || null;
    const isVoice = state.pendingModality === "voice";
    const wasTranscribed = Boolean(state.pendingAudioTranscribed);
    const resolvedText =
      text ||
      (isVoice
        ? `Voice note${durSec ? ` (${formatDuration(durSec)})` : ""}`
        : "Photo memory");

    const payload = {
      entry_date: state.activeDate,
      modality: state.pendingModality,
      raw_text: resolvedText,
      transcript: isVoice && wasTranscribed && text ? text : null,
      media_url: state.pendingMediaUrl,
      audio_duration_sec: durSec,
      domain: state.activeDomain,
      visibility: $("visibility-select").value,
      pillar_hint: $("pillar-hint").value || null,
      extraction_mode: "instant",
      defer_enrichment: false,
    };

    const saved = await api("/api/journal/captures", { method: "POST", body: JSON.stringify(payload) });
    $("capture-input").value = "";
    autoSizeTextarea($("capture-input"));
    $("capture-preview").classList.add("hidden");
    $("capture-input").classList.remove("hidden");
    $("btn-toggle-preview").classList.remove("active");
    $("btn-toggle-preview").textContent = "Preview";
    if ($("capture-suggestions")) {
      $("capture-suggestions").classList.add("hidden");
      $("capture-suggestions").innerHTML = "";
    }
    clearPendingMedia();
    softHaptic(14);
    celebrateSpark(saveBtn);

    // Immediately render the newly saved (or locally queued) entry so it is visible at once
    if (!state.chapter || state.chapter.entry_date !== state.activeDate) {
      state.chapter = {
        id: "",
        entry_date: state.activeDate,
        top_outcomes: [],
        captures: [],
      };
    }
    const existingCaps = Array.isArray(state.chapter.captures) ? state.chapter.captures : [];
    if (saved && saved.id) {
      state.chapter.captures = [saved].concat(existingCaps.filter((c) => c.id !== saved.id));
      renderChapter(state.chapter);
      memCacheSet(`/api/journal/chapter/${state.activeDate}`, state.chapter);
      if (window.LPJOffline && state.user) {
        window.LPJOffline.cachePut(state.user.id, `/api/journal/chapter/${state.activeDate}`, state.chapter);
      }
    }

    if (!saved || !saved._offlineQueued) {
      toast(
        saved && saved.enrichment_status === "enriching"
          ? "Entry saved; refining business AI signals in background."
          : isVoice && !wasTranscribed
            ? "Voice note saved."
            : "Entry saved. Tap Extract anytime for AI signals."
      );
      if (saved && saved.enrichment_status === "enriching") {
        const savedDate = saved.entry_date || state.activeDate;
        setTimeout(() => {
          if (state.user && state.activeView === "today" && state.activeDate === savedDate) {
            loadChapter();
          }
        }, 4000);
      }
    }
  } catch (err) {
    toast(err.message);
  } finally {
    state.isSavingCapture = false;
    if (saveBtn) {
      saveBtn.disabled = false;
      saveBtn.textContent = prevLabel;
    }
  }
}

function formatDuration(sec) {
  const total = Math.max(0, Math.round(Number(sec) || 0));
  const m = Math.floor(total / 60);
  const s = String(total % 60).padStart(2, "0");
  return `${m}:${s}`;
}

function pickSupportedAudioMime() {
  if (typeof MediaRecorder === "undefined" || !MediaRecorder.isTypeSupported) {
    return { mime: "audio/webm", ext: ".webm" };
  }
  const candidates = [
    { mime: "audio/webm;codecs=opus", ext: ".webm" },
    { mime: "audio/webm", ext: ".webm" },
    { mime: "audio/mp4", ext: ".mp4" },
    { mime: "audio/ogg;codecs=opus", ext: ".ogg" },
    { mime: "audio/ogg", ext: ".ogg" },
  ];
  for (const c of candidates) {
    try {
      if (MediaRecorder.isTypeSupported(c.mime)) return c;
    } catch (_) {}
  }
  return { mime: "", ext: ".webm" };
}

function clearPendingMedia() {
  if (state.pendingAudioObjectUrl) {
    try { URL.revokeObjectURL(state.pendingAudioObjectUrl); } catch (_) {}
  }
  state.pendingMediaUrl = null;
  state.pendingModality = "text";
  state.pendingAudioDuration = null;
  state.pendingAudioBlob = null;
  state.pendingAudioExt = ".webm";
  state.pendingAudioObjectUrl = null;
  state.pendingBrowserTranscript = "";
  state.pendingAudioTranscribed = false;
  $("capture-media-preview").classList.add("hidden");
  $("capture-media-preview").innerHTML = "";
}

async function uploadVoiceAudioOnly() {
  if (!state.pendingAudioBlob) return state.pendingMediaUrl;
  const fd = new FormData();
  const ext = state.pendingAudioExt || ".webm";
  fd.append("file", state.pendingAudioBlob, `voice_pause${ext}`);
  const uploaded = await api("/api/journal/media", { method: "POST", body: fd, timeoutMs: 25000 });
  state.pendingMediaUrl = uploaded.media_url;
  state.pendingModality = "voice";
  return uploaded.media_url;
}

async function transcribePendingVoice() {
  if (!state.pendingAudioBlob) {
    toast("Record a voice note first.");
    return;
  }
  const statusEl = $("voice-preview-status");
  const transcribeBtn = $("btn-voice-transcribe");
  if (transcribeBtn) {
    transcribeBtn.disabled = true;
    transcribeBtn.textContent = "Transcribing...";
  }
  if (statusEl) statusEl.textContent = "Transcribing audio and analyzing signals...";

  try {
    const fd = new FormData();
    const ext = state.pendingAudioExt || ".webm";
    fd.append("file", state.pendingAudioBlob, `voice_pause${ext}`);
    fd.append("domain", state.activeDomain || "personal");
    if (state.pendingBrowserTranscript) {
      fd.append("browser_transcript", state.pendingBrowserTranscript);
    }
    const uploaded = await api("/api/journal/voice-transcribe", { method: "POST", body: fd, timeoutMs: 35000 });
    state.pendingMediaUrl = uploaded.media_url;
    state.pendingModality = "voice";

    const box = $("capture-input");
    const cleanTranscript = (uploaded.transcript || state.pendingBrowserTranscript || "").trim();
    if (cleanTranscript) {
      state.pendingAudioTranscribed = true;
      box.value = box.value.trim() ? `${box.value.trim()}\n${cleanTranscript}` : cleanTranscript;
      autoSizeTextarea(box);
      const srcLabel =
        uploaded.transcription_source && uploaded.transcription_source !== "fallback"
          ? uploaded.transcription_source
          : "live dictation";
      if (statusEl) statusEl.textContent = `Transcribed via ${srcLabel} ; audio attached (${formatDuration(state.pendingAudioDuration)})`;
      toast("Voice transcribed and ready to save.");
    } else {
      if (statusEl) statusEl.textContent = `Audio attached (${formatDuration(state.pendingAudioDuration)}) ; no speech detected, save audio or type a note.`;
      toast("Audio attached; no speech detected for transcription.");
    }

    if (uploaded.suggestions && ((uploaded.suggestions.tags || []).length || (uploaded.suggestions.mentions || []).length || uploaded.suggestions.suggested_pillar)) {
      renderDraftSuggestions(uploaded.suggestions);
    } else if (cleanTranscript) {
      scheduleDraftSuggestions();
    }
  } catch (err) {
    if (statusEl) statusEl.textContent = `Audio ready (${formatDuration(state.pendingAudioDuration)}) ; transcription paused.`;
    toast(err.message);
  } finally {
    if (transcribeBtn) {
      transcribeBtn.disabled = false;
      transcribeBtn.textContent = "Transcribe";
    }
  }
}

function renderVoiceChoicePreview() {
  const wrap = $("capture-media-preview");
  if (!wrap || !state.pendingAudioObjectUrl) return;
  const durStr = formatDuration(state.pendingAudioDuration || 1);
  wrap.classList.remove("hidden");
  wrap.innerHTML = `
    <div class="voice-preview-bar">
      <div class="voice-preview-top">
        <strong id="voice-preview-status">Voice note recorded (${escapeHtml(durStr)}) ; choose Save Audio or Transcribe</strong>
        <button type="button" id="btn-clear-media" class="btn btn-ghost btn-sm">Discard</button>
      </div>
      <audio class="voice-preview-audio" controls src="${escapeHtml(state.pendingAudioObjectUrl)}"></audio>
      <div class="voice-preview-actions">
        <button type="button" id="btn-voice-save-only" class="btn btn-secondary btn-sm">Save Audio Only</button>
        <button type="button" id="btn-voice-transcribe" class="btn btn-primary btn-sm">Transcribe</button>
      </div>
    </div>`;

  $("btn-clear-media").onclick = clearPendingMedia;
  $("btn-voice-transcribe").onclick = transcribePendingVoice;
  $("btn-voice-save-only").onclick = async () => {
    const btn = $("btn-voice-save-only");
    if (btn) {
      btn.disabled = true;
      btn.textContent = "Saving Audio...";
    }
    try {
      state.pendingAudioTranscribed = false;
      await saveCapture();
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.textContent = "Save Audio Only";
      }
    }
  };
}

/* Voice Recording with Explicit Save Audio vs. Transcribe Choice */
async function toggleVoiceCapture() {
  const btn = $("btn-voice");
  if (state.recorder && state.recorder.state === "recording") {
    if (state.recordingTimer) {
      clearInterval(state.recordingTimer);
      state.recordingTimer = null;
    }
    state.recorder.stop();
    if (state.speechRec) {
      try { state.speechRec.stop(); } catch (_) {}
    }
    btn.classList.remove("btn-recording");
    btn.innerHTML = `<svg class="sf-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10a7 7 0 0 0 14 0"/><line x1="12" y1="17" x2="12" y2="21"/></svg><span>Voice</span>`;
    return;
  }

  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    toast("Microphone capture is unavailable in this browser.");
    return;
  }

  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const chunks = [];
    const format = pickSupportedAudioMime();
    state.recordingStart = Date.now();
    state.pendingBrowserTranscript = "";
    state.pendingAudioTranscribed = false;

    state.recorder = format.mime
      ? new MediaRecorder(stream, { mimeType: format.mime })
      : new MediaRecorder(stream);

    state.recorder.ondataavailable = (ev) => {
      if (ev.data && ev.data.size > 0) chunks.push(ev.data);
    };
    state.recorder.onstop = () => {
      stream.getTracks().forEach((t) => t.stop());
      if (state.recordingTimer) {
        clearInterval(state.recordingTimer);
        state.recordingTimer = null;
      }
      const duration = Math.max(1, Math.round((Date.now() - state.recordingStart) / 1000));
      const actualMime = (state.recorder && state.recorder.mimeType) || format.mime || "audio/webm";
      const blob = new Blob(chunks, { type: actualMime });
      if (state.pendingAudioObjectUrl) {
        try { URL.revokeObjectURL(state.pendingAudioObjectUrl); } catch (_) {}
      }
      state.pendingAudioBlob = blob;
      state.pendingAudioExt = actualMime.includes("mp4") ? ".mp4" : actualMime.includes("ogg") ? ".ogg" : format.ext || ".webm";
      state.pendingAudioObjectUrl = URL.createObjectURL(blob);
      state.pendingAudioDuration = duration;
      state.pendingModality = "voice";
      state.pendingMediaUrl = null;
      renderVoiceChoicePreview();
      toast(`Voice note ready (${formatDuration(duration)}). Choose Save Audio Only or Transcribe.`);
    };

    // Quietly capture browser SpeechRecognition as an instant fallback if the user chooses Transcribe
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (SpeechRec) {
      state.speechRec = new SpeechRec();
      state.speechRec.continuous = true;
      state.speechRec.interimResults = false;
      state.speechRec.onresult = (event) => {
        const latest = event.results[event.results.length - 1][0].transcript;
        if (latest && latest.trim()) {
          state.pendingBrowserTranscript = (
            state.pendingBrowserTranscript
              ? `${state.pendingBrowserTranscript} ${latest.trim()}`
              : latest.trim()
          ).trim();
        }
      };
      try { state.speechRec.start(); } catch (_) {}
    }

    state.recorder.start(250);
    btn.classList.add("btn-recording");
    btn.textContent = "Stop (0:00)";
    state.recordingTimer = setInterval(() => {
      const elapsed = Math.floor((Date.now() - state.recordingStart) / 1000);
      btn.textContent = `Stop (${formatDuration(elapsed)})`;
    }, 500);
  } catch (_) {
    toast("Microphone permission denied.");
  }
}

/* Personal Analytics Rendering (Default 3d; strictly anchored inside current calendar year) */
function currentYearBounds() {
  const y = new Date().getFullYear();
  return { min: `${y}-01-01`, max: `${y}-12-31`, year: y };
}

function clampIsoToCurrentYear(iso) {
  const { min, max } = currentYearBounds();
  if (!iso) return localIsoDate();
  if (iso < min) return min;
  if (iso > max) return max;
  return iso;
}

function buildAnalyticsQuery() {
  const { min, max } = currentYearBounds();
  if (state.analyticsRangeMode === "custom" && state.analyticsStartDate && state.analyticsEndDate) {
    const s = clampIsoToCurrentYear(state.analyticsStartDate);
    const e = clampIsoToCurrentYear(state.analyticsEndDate);
    return `start_date=${encodeURIComponent(s <= e ? s : e)}&end_date=${encodeURIComponent(s <= e ? e : s)}`;
  }
  const todayStr = clampIsoToCurrentYear(localIsoDate());
  const endObj = new Date(todayStr + "T12:00:00");
  const startObj = new Date(endObj);
  startObj.setDate(endObj.getDate() - (Math.max(1, state.analyticsDays || 3) - 1));
  const startStr = clampIsoToCurrentYear(localIsoDate(startObj));
  return `start_date=${encodeURIComponent(startStr < min ? min : startStr)}&end_date=${encodeURIComponent(todayStr > max ? max : todayStr)}`;
}

function syncFilterInputs(startDate, endDate) {
  const { min, max } = currentYearBounds();
  ["analytics-start", "analytics-end", "business-start", "business-end"].forEach((id) => {
    if ($(id)) {
      $(id).min = min;
      $(id).max = max;
    }
  });
  if ($("analytics-start")) $("analytics-start").value = startDate;
  if ($("analytics-end")) $("analytics-end").value = endDate;
  if ($("business-start")) $("business-start").value = startDate;
  if ($("business-end")) $("business-end").value = endDate;

  const fmt = (iso) => new Date(iso + "T12:00:00").toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
  const label = startDate === endDate ? `Showing ${fmt(startDate)}` : `Showing ${fmt(startDate)} to ${fmt(endDate)}`;
  if ($("analytics-range-label")) $("analytics-range-label").textContent = label;
  if ($("business-range-label")) $("business-range-label").textContent = `${label} ; private reflections remain hidden.`;
}

function highlightActiveWindowButtons() {
  document.querySelectorAll("#analytics-window .seg-btn, #business-window .seg-btn").forEach((b) => {
    const match = state.analyticsRangeMode === "preset" && parseInt(b.dataset.days, 10) === state.analyticsDays;
    b.classList.toggle("active", match);
  });
}

function setHubPanel(hub, panelKey) {
  const hubStage = $(`${hub}-hub-stage`);
  const detailStage = $(`${hub}-detail-stage`);
  if (!hubStage || !detailStage) return;

  if (hub === "analytics") state.analyticsPanel = panelKey;
  if (hub === "business") state.businessPanel = panelKey;
  if (hub === "studio") state.studioPanel = panelKey;

  const isDetail = Boolean(panelKey);
  hubStage.classList.toggle("hidden", isDetail);
  detailStage.classList.toggle("hidden", !isDetail);

  if (isDetail) {
    document.querySelectorAll(`[data-${hub}-view]`).forEach((el) => {
      el.classList.toggle("hidden", el.dataset[`${hub}View`] !== panelKey);
    });
    document.querySelectorAll(`[data-${hub}-panel]`).forEach((btn) => {
      btn.classList.toggle("active", btn.dataset[`${hub}Panel`] === panelKey);
    });
    refreshAutoWrapFields(detailStage);
    if (hub === "studio" && panelKey === "privacy") {
      loadPrivacyVaultStatus();
    }
    if (hub === "studio" && panelKey === "scripture") {
      applyScriptureStyle(state.user && state.user.studio_config);
    }
    if (hub === "analytics" && panelKey === "book") {
      if ($("book-year-select")) {
        const curY = String(new Date().getFullYear());
        if (Array.from($("book-year-select").options).some((o) => o.value === curY)) {
          $("book-year-select").value = curY;
        }
      }
      loadChaptersBook();
    }
  }
}

function renderAnalyticsBentoHub(data) {
  const grid = $("analytics-hub-stage");
  if (!grid || !data) return;
  const pillars = data.pillar_radar || [];
  const topPillar = pillars.slice().sort((a, b) => (b.count || 0) - (a.count || 0))[0];
  const topCorr = (data.correlations || [])[0];
  const trends = data.trends || [];
  const entities = data.entity_matrix || [];
  const topEnt = entities[0];
  const hasAnySignal = Boolean(topPillar && topPillar.count > 0);

  const cards = [
    {
      panel: "balance",
      color: (topPillar && topPillar.color) || "var(--primary)",
      title: "Life Themes Balance",
      badge: `${pillars.length} active`,
      isEmpty: !hasAnySignal,
      snippet: hasAnySignal
        ? `Leading theme: ${topPillar.name} (${topPillar.count} signals). ${(data.drift_alerts || []).length ? `${data.drift_alerts.length} drift alerts.` : "Balanced momentum."}`
        : getCachedCardCopy("analytics", "balance", "Life Themes Balance", "Visualize distribution and drift alerts across all your Life Themes."),
      foot: "Radar and Drift",
    },
    {
      panel: "rhythm",
      color: "var(--secondary)",
      title: "Rhythm and Drivers",
      badge: `${trends.length} days`,
      isEmpty: !topCorr && !trends.length,
      snippet: topCorr
        ? `${topCorr.title}: ${topCorr.metric}. ${topCorr.detail}`
        : getCachedCardCopy("analytics", "rhythm", "Rhythm and Drivers", "Daily energy, focus trends, and sleep-to-focus correlations."),
      foot: "Charts and Lift",
    },
    {
      panel: "entities",
      color: "var(--accent)",
      title: "People and Energy",
      badge: `${entities.length} tracked`,
      isEmpty: !topEnt,
      snippet: topEnt
        ? `Most frequent: ${topEnt.name} (${topEnt.mention_count}x ; energy ${topEnt.avg_energy_impact >= 0 ? "+" : ""}${topEnt.avg_energy_impact}).`
        : getCachedCardCopy("analytics", "entities", "People and Energy", "Discover which people, habits, and topics energize or drain you."),
      foot: "Energy Matrix",
    },
    {
      panel: "search",
      color: "#7C5CFF",
      title: "Ask My Year",
      badge: "Instant Search",
      isEmpty: !hasAnySignal,
      snippet: hasAnySignal
        ? "Search every decrypted reflection, win, blocker, person, or strategic decision across your year."
        : getCachedCardCopy("analytics", "search", "Ask My Year", "Search every decrypted reflection, win, blocker, person, or strategic decision across your year."),
      foot: "Search Archive",
    },
    {
      panel: "book",
      color: "#1E3A6D",
      title: "Chapters of 2027 Book",
      badge: "PDF and Markdown",
      isEmpty: false,
      snippet: "Compile any month, quarter (Q1 to Q4), or full year into a clean printable personal and executive memoir.",
      foot: "Compile Memoir",
    },
  ];

  grid.innerHTML = cards
    .map(
      (c) => `
      <button type="button" class="theme-book-card" style="--book-color:${escapeHtml(c.color)}" data-open-analytics="${escapeHtml(c.panel)}">
        <div class="book-card-top">
          <div class="book-card-title">${escapeHtml(c.title)}</div>
          <span class="book-count-pill">${escapeHtml(c.badge)}</span>
        </div>
        <div class="book-snippet" ${c.isEmpty ? `data-ai-card-slot="${escapeHtml(`analytics:${c.panel}`)}"` : ""}>${escapeHtml(c.snippet)}</div>
        <div class="book-card-foot">
          <span>${escapeHtml(c.foot)}</span>
          <span>Open →</span>
        </div>
      </button>`
    )
    .join("");

  const emptyCards = cards
    .filter((c) => c.isEmpty)
    .map((c) => ({ id: c.panel, title: c.title, context: c.foot }));
  if (emptyCards.length) {
    hydrateEmptyCardDescriptions("analytics", emptyCards);
  }
}

function renderBusinessBentoHub(data) {
  const grid = $("business-bento-grid");
  if (!grid || !data) return;
  const timeline = data.timeline || [];
  const ideas = data.ideas_and_market || [];
  const wins = data.wins || [];
  const blockers = data.blockers || [];
  const decisions = data.decisions || [];
  const dueCount = (data.summary && data.summary.due_reviews) || 0;

  const cards = [
    {
      panel: "chronicle",
      color: "var(--secondary)",
      title: "What Has Been Happening",
      badge: `${timeline.length} entries`,
      isEmpty: !timeline.length,
      snippet: timeline[0]
        ? String(timeline[0].raw_text || "").split(/\r?\n/)[0].slice(0, 120)
        : getCachedCardCopy("business", "chronicle", "What Has Been Happening", "Chronological business story feed separated strictly from private notes."),
      foot: "Editorial Chronicle",
    },
    {
      panel: "opportunities",
      color: "#1D6FA5",
      title: "Opportunity Radar",
      badge: `${ideas.length} signals`,
      isEmpty: !ideas.length,
      snippet: ideas[0]
        ? `Top signal (${ideas[0].business_value_score}/5): ${ideas[0].title}`
        : getCachedCardCopy("business", "opportunities", "Opportunity Radar", "Market signals and business ideas ranked by strategic value."),
      foot: "Value Pipeline",
    },
    {
      panel: "execution",
      color: "#169873",
      title: "Wins and Friction",
      badge: `${wins.length} wins ; ${blockers.length} blockers`,
      isEmpty: !wins.length && !blockers.length,
      snippet: blockers[0]
        ? `Watch friction: ${blockers[0].title}`
        : wins[0]
          ? `Recent win: ${wins[0].title}`
          : getCachedCardCopy("business", "execution", "Wins and Friction", "Delivered traction paired with active operational blockers."),
      foot: "Execution Health",
    },
    {
      panel: "decisions",
      color: "var(--accent)",
      title: "Decision Ledger",
      badge: dueCount ? `${dueCount} due` : `${decisions.length} logged`,
      isEmpty: !decisions.length,
      snippet: decisions[0]
        ? `Active call: ${decisions[0].title} (${decisions[0].confidence_score}/10 confidence).`
        : getCachedCardCopy("business", "decisions", "Decision Ledger", "Log strategic calls and score real outcomes to calibrate judgment."),
      foot: data.summary && data.summary.calibration_pct != null ? `Calibration ${data.summary.calibration_pct}%` : "Judgment Calibration",
    },
  ];

  grid.innerHTML = cards
    .map(
      (c) => `
      <button type="button" class="theme-book-card" style="--book-color:${escapeHtml(c.color)}" data-open-business="${escapeHtml(c.panel)}">
        <div class="book-card-top">
          <div class="book-card-title">${escapeHtml(c.title)}</div>
          <span class="book-count-pill">${escapeHtml(c.badge)}</span>
        </div>
        <div class="book-snippet" ${c.isEmpty ? `data-ai-card-slot="${escapeHtml(`business:${c.panel}`)}"` : ""}>${escapeHtml(c.snippet)}</div>
        <div class="book-card-foot">
          <span>${escapeHtml(c.foot)}</span>
          <span>Open →</span>
        </div>
      </button>`
    )
    .join("");

  const emptyCards = cards
    .filter((c) => c.isEmpty)
    .map((c) => ({ id: c.panel, title: c.title, context: c.foot }));
  if (emptyCards.length) {
    hydrateEmptyCardDescriptions("business", emptyCards);
  }
}

function renderStudioBentoHub() {
  const grid = $("studio-hub-stage");
  if (!grid || !state.user || !state.catalog) return;
  const studio = state.user.studio_config || {};
  const colors = studio.colors || {};
  const pillars = state.user.pillars_config || [];
  const fonts = state.catalog.themes.fonts || [];
  const activeFont = fonts.find((f) => f.id === (studio.font_id || "modern-atelier")) || fonts[0];
  const patterns = state.catalog.themes.patterns || [];
  const activePattern = patterns.find((p) => p.id === studio.pattern) || patterns[0];

  const bannerStyle = studio.banner === "gradient"
    ? "background:linear-gradient(125deg, var(--primary), var(--accent), var(--secondary));"
    : studio.banner === "gradient-sunset"
      ? "background:linear-gradient(130deg, #B84A27, #E8A838, #6F42C1);"
      : `background-image:url('${escapeHtml(studio.banner || "/static/assets/art/sunlit_botanical.jpg")}');`;

  const pillarDots = pillars.slice(0, 7)
    .map((p) => `<span class="swatch-dot" style="background:${escapeHtml(p.color)}" title="${escapeHtml(p.name)}"></span>`)
    .join("");

  grid.innerHTML = `
    <button type="button" class="theme-book-card" style="--book-color:var(--primary)" data-open-studio="colors">
      <div class="book-card-top">
        <div class="book-card-title">Colors and Fonts</div>
        <span class="book-count-pill">10 palettes</span>
      </div>
      <div class="swatch-row">
        <span class="swatch-dot" style="background:${escapeHtml(colors.primary || "#D95D39")}"></span>
        <span class="swatch-dot" style="background:${escapeHtml(colors.secondary || "#2E7D6B")}"></span>
        <span class="swatch-dot" style="background:${escapeHtml(colors.accent || "#E8A838")}"></span>
        <span class="swatch-dot" style="background:${escapeHtml(colors.canvas || "#FBF7F0")}"></span>
      </div>
      <div class="book-snippet">Typography: ${escapeHtml(activeFont ? activeFont.name : "Modern Atelier")}. Customize palette, fonts, and journal title.</div>
      <div class="book-card-foot"><span>5 font pairings</span><span>Open →</span></div>
    </button>

    <button type="button" class="theme-book-card" style="--book-color:var(--secondary)" data-open-studio="surfaces">
      <div class="book-card-top">
        <div class="book-card-title">Textures and Art</div>
        <span class="book-count-pill">12 textures</span>
      </div>
      <div class="studio-mini-banner" style="${bannerStyle}"></div>
      <div class="book-snippet">Surface: ${escapeHtml(activePattern ? activePattern.name : "Warm Linen Paper")}. Choose from ${(state.catalog.themes.banners || []).length} minimalist and editorial covers or upload custom art.</div>
      <div class="book-card-foot"><span>Custom cover upload</span><span>Open →</span></div>
    </button>

    ${(() => {
      const scr = getScriptureStyle(studio);
      const scopeName = scr.scope === "full_line" ? "Full Text" : scr.scope === "verse_quote" ? "Ref + Quote" : "Ref Only";
      return `
      <button type="button" class="theme-book-card" style="--book-color:${escapeHtml(scr.color)}" data-open-studio="scripture">
        <div class="book-card-top">
          <div class="book-card-title">Scripture Design</div>
          <span class="book-count-pill">${scr.enabled ? `Active ; ${scopeName}` : "Disabled"}</span>
        </div>
        <div class="swatch-row">
          <span class="swatch-dot" style="background:${escapeHtml(scr.color)}"></span>
        </div>
        <div class="book-snippet">Define how Bible verses (Joh 16:2, 16:2-5, custom words, or [[...]] markers) are recognized and colored completely across existing and new entries.</div>
        <div class="book-card-foot"><span>Recognition and Color</span><span>Open →</span></div>
      </button>`;
    })()}

    ${(() => {
      const { prefs, season } = resolveActiveFestiveSeason(studio);
      const allSeasons = getMergedFestiveSeasons(studio);
      const badge = prefs.mode === "off"
        ? "Off"
        : prefs.mode === "manual"
          ? `Manual ; ${(season && season.name) || "Season"}`
          : `Auto ; ${(season && season.name) || "Calendar"}`;
      const sColors = (season && season.colors) || { primary: "#1D6B4F", secondary: "#B83232", accent: "#D8A33B" };
      return `
      <button type="button" class="theme-book-card" style="--book-color:${escapeHtml(sColors.primary)}" data-open-studio="seasons">
        <div class="book-card-top">
          <div class="book-card-title">Festive Seasons</div>
          <span class="book-count-pill">${escapeHtml(badge)}</span>
        </div>
        <div class="swatch-row">
          <span class="swatch-dot" style="background:${escapeHtml(sColors.primary)}"></span>
          <span class="swatch-dot" style="background:${escapeHtml(sColors.secondary)}"></span>
          <span class="swatch-dot" style="background:${escapeHtml(sColors.accent)}"></span>
        </div>
        <div class="book-snippet">Celebrate New Year, Christmas, Lent, Easter, Pentecost, Harvest, and your own custom seasons with AI color guidance.</div>
        <div class="book-card-foot"><span>${allSeasons.length} seasons</span><span>Open →</span></div>
      </button>`;
    })()}

    <button type="button" class="theme-book-card" style="--book-color:var(--accent)" data-open-studio="themes">
      <div class="book-card-top">
        <div class="book-card-title">Life Themes</div>
        <span class="book-count-pill">${pillars.length} active</span>
      </div>
      <div class="swatch-row">${pillarDots}</div>
      <div class="book-snippet">Add, rename, recolor, or remove unlimited custom Life Themes with confirmation alerts.</div>
      <div class="book-card-foot"><span>No limit</span><span>Open →</span></div>
    </button>

    <button type="button" class="theme-book-card" style="--book-color:#7C5CFF" data-open-studio="privacy">
      <div class="book-card-top">
        <div class="book-card-title">Privacy and Vault</div>
        <span class="book-count-pill">${escapeHtml(state.user.envelope_encryption ? `DEK v${state.user.encryption_version || 2}` : "AES Vault")}</span>
      </div>
      <div class="book-snippet">${escapeHtml(
        state.user.privacy_config && state.user.privacy_config.ai_local_only
          ? "Local-Only AI active; zero external AI calls. Manage per-user keys, active sessions, and GDPR controls."
          : "AI consent toggles, per-user envelope DEK rotation, session revocation, and GDPR portability."
      )}</div>
      <div class="book-card-foot"><span>Enterprise Trust</span><span>Open →</span></div>
    </button>`;
}

function renderBurnoutBanner(containerId, warning) {
  const host = $(containerId);
  if (!host) return;
  if (!warning) {
    host.classList.add("hidden");
    return;
  }
  const level = warning.level || "low";
  const signalsHtml = (warning.signals || []).length
    ? `<ul class="theme-brief-list">${warning.signals.map((s) => `<li>${escapeHtml(s)}</li>`).join("")}</ul>`
    : "";
  const actionsHtml = (warning.recommended_actions || []).length
    ? `<div class="muted-label"><strong>Next Step:</strong> ${escapeHtml(warning.recommended_actions[0])}</div>`
    : "";
  host.classList.remove("hidden");
  host.innerHTML = `
    <article class="burnout-card" data-level="${escapeHtml(level)}">
      <div class="burnout-head">
        <div>
          <strong>Burnout Early Warning</strong>
          <div class="muted-label">${escapeHtml(warning.headline || "")}</div>
        </div>
        <span class="burnout-pill">${escapeHtml(warning.label || "Sustainable Pace")} ; Risk ${Number(warning.risk_score || 0)}/100</span>
      </div>
      ${signalsHtml}
      ${actionsHtml}
    </article>`;
}

let analyticsReqSeq = 0;

function applyPersonalAnalyticsPayload(data) {
  state.analyticsData = data;
  if (data.start_date && data.end_date) {
    syncFilterInputs(data.start_date, data.end_date);
  }
  highlightActiveWindowButtons();
  const sabbathTag = data.kpis.sabbath_mode && data.kpis.sabbath_mode !== "strict" ? " ; Sabbath Safe" : "";
  $("hero-streak-badge").textContent = `${data.kpis.current_streak}-day rhythm${sabbathTag}`;

  const pBar = $("analytics-period-summary");
  if (pBar && data.period_summary) {
    const ps = data.period_summary;
    const sentStr = ps.avg_sentiment != null ? ` ; Avg sentiment ${ps.avg_sentiment >= 0 ? "+" : ""}${ps.avg_sentiment}` : "";
    pBar.classList.remove("hidden");
    pBar.innerHTML = `
      <div><strong>Period Insights (${escapeHtml(ps.start_date)} to ${escapeHtml(ps.end_date)}):</strong> ${escapeHtml(ps.headline || "")}</div>
      <span class="art-chip">${ps.window_days}d window${escapeHtml(sentStr)}</span>`;
  }

  renderAnalyticsKpis(data.kpis);
  renderBurnoutBanner("analytics-burnout-banner", data.burnout_warning);
  renderAnalyticsBentoHub(data);
  renderRadarSvg(data.pillar_radar);
  renderDriftAlerts(data.drift_alerts);
  renderTrendsSvg(data.trends);
  renderCorrelations(data.correlations);
  renderEntityMatrix(data.entity_matrix);
}

async function loadPersonalAnalytics() {
  const path = `/api/analytics/personal?${buildAnalyticsQuery()}`;
  const reqId = ++analyticsReqSeq;
  state.selectedRadarIdx = 0;
  state.selectedTrendIdx = null;
  state.selectedEntityIdx = 0;

  // 0ms instant paint from in-memory SWR cache when revisiting a date period
  const fastCached = memCacheGet(path);
  if (fastCached) {
    applyPersonalAnalyticsPayload(fastCached);
  }

  try {
    const data = await api(path);
    if (reqId !== analyticsReqSeq) return;
    applyPersonalAnalyticsPayload(data);
  } catch (err) {
    if (reqId === analyticsReqSeq && !fastCached) toast(err.message);
  }
}

function renderAnalyticsKpis(k) {
  const tiles = [
    ["Days Logged", k.days_logged],
    [k.sabbath_mode && k.sabbath_mode !== "strict" ? "Graceful Rhythm" : "Current Streak", `${k.current_streak}d`],
    ["Signals Extracted", k.total_signals],
    ["Avg Energy", k.avg_energy != null ? `${k.avg_energy}/5` : "n/a"],
    ["Avg Focus", k.avg_focus != null ? `${k.avg_focus}/5` : "n/a"],
    ["Deep Work", `${k.total_deep_work}h`],
    ["Outcomes Hit", `${k.outcomes_completion_pct}%`],
  ];
  $("analytics-kpis").innerHTML = tiles
    .map(([label, val]) => `<div class="kpi-tile"><div class="kpi-label">${escapeHtml(label)}</div><div class="kpi-value">${escapeHtml(val)}</div></div>`)
    .join("");
}

function renderRadarSvg(pillars) {
  const host = $("radar-chart");
  if (!host) return;
  if (!pillars || !pillars.length) {
    host.innerHTML = '<p class="muted-label">Add life themes in Design Studio to view balance.</p>';
    return;
  }

  const totalSignals = pillars.reduce((acc, p) => acc + (p.count || 0), 0);
  if (state.selectedRadarIdx >= pillars.length || state.selectedRadarIdx < 0) {
    state.selectedRadarIdx = 0;
  }
  const active = pillars[state.selectedRadarIdx] || pillars[0];
  const sharePct = totalSignals ? Math.round(((active.count || 0) / totalSignals) * 100) : 0;
  const healthBadge =
    (active.score || 0) >= 70
      ? "Thriving"
      : (active.score || 0) >= 35
        ? "Balanced"
        : "Needs Attention";

  const spotlightHtml = `
    <div class="viz-spotlight-card" style="--spot-color:${escapeHtml(active.color || "#D95D39")}">
      <div class="viz-spotlight-top">
        <div class="viz-spotlight-title">${escapeHtml(active.name)}</div>
        <span class="art-chip">${escapeHtml(healthBadge)}</span>
      </div>
      <div class="muted-label">${active.count || 0} extracted ${active.count === 1 ? "signal" : "signals"} ; ${sharePct}% of total focus ; Score ${active.score || 0}%</div>
      <div class="viz-progress-bar"><div class="viz-progress-fill" style="width:${Math.max(4, active.score || 0)}%"></div></div>
      <div class="viz-pill-rail">
        ${pillars
          .map(
            (p, idx) => `
          <button type="button" class="viz-pill-btn ${idx === state.selectedRadarIdx ? "active" : ""}" style="--pill-color:${escapeHtml(p.color)}" data-radar-idx="${idx}">
            <span class="signal-chip-dot" style="background:${escapeHtml(p.color)}"></span>
            <span>${escapeHtml(p.short)} (${p.count || 0})</span>
          </button>`
          )
          .join("")}
      </div>
      <div class="btn-group">
        <button type="button" class="btn btn-soft btn-sm" data-radar-open-theme="${escapeHtml(active.id)}">Open Theme in Stream →</button>
      </div>
    </div>`;

  let chartVisualHtml = "";
  if (pillars.length < 3 || pillars.length > 10) {
    chartVisualHtml =
      '<div style="width:100%;display:flex;flex-direction:column;gap:8px;">' +
      pillars
        .map(
          (p, idx) => `
          <button type="button" class="viz-pill-btn ${idx === state.selectedRadarIdx ? "active" : ""}" style="width:100%;flex-direction:column;align-items:stretch;padding:10px 12px;border-radius:14px;--pill-color:${escapeHtml(p.color)}" data-radar-idx="${idx}">
            <div style="display:flex;justify-content:space-between;font-size:0.84rem;font-weight:700;margin-bottom:4px;">
              <span>${escapeHtml(p.name)}</span>
              <span>${p.score || 0}% (${p.count || 0})</span>
            </div>
            <div style="height:9px;border-radius:999px;background:var(--surface-alt);overflow:hidden;">
              <div style="height:100%;width:${Math.max(6, p.score || 0)}%;background:${escapeHtml(p.color)};border-radius:999px;"></div>
            </div>
          </button>`
        )
        .join("") +
      "</div>";
  } else {
    const size = 288;
    const cx = size / 2;
    const cy = size / 2;
    const radius = 96;
    const n = pillars.length;

    const rings = [0.25, 0.5, 0.75, 1.0].map((r) => {
      const pts = pillars
        .map((_, i) => {
          const angle = (Math.PI * 2 * i) / n - Math.PI / 2;
          return `${cx + Math.cos(angle) * radius * r},${cy + Math.sin(angle) * radius * r}`;
        })
        .join(" ");
      return `<polygon points="${pts}" fill="none" stroke="var(--border)" stroke-width="1" stroke-dasharray="${r === 1 ? "" : "3 3"}"/>`;
    });

    const axes = pillars.map((p, i) => {
      const angle = (Math.PI * 2 * i) / n - Math.PI / 2;
      const x2 = cx + Math.cos(angle) * radius;
      const y2 = cy + Math.sin(angle) * radius;
      const lx = cx + Math.cos(angle) * (radius + 26);
      const ly = cy + Math.sin(angle) * (radius + 26);
      const isAct = i === state.selectedRadarIdx;
      return `
        <line x1="${cx}" y1="${cy}" x2="${x2}" y2="${y2}" stroke="${isAct ? escapeHtml(p.color) : "var(--border)"}" stroke-width="${isAct ? 2.2 : 1}"/>
        <text class="radar-axis-label" data-radar-idx="${i}" x="${lx}" y="${ly}" text-anchor="middle" dominant-baseline="middle" font-size="${isAct ? 12 : 10.5}" font-weight="${isAct ? 800 : 600}" fill="${isAct ? escapeHtml(p.color) : "var(--ink)"}">${escapeHtml(p.short)}</text>`;
    });

    const dataPts = pillars
      .map((p, i) => {
        const ratio = Math.max(0.12, (p.score || 0) / 100);
        const angle = (Math.PI * 2 * i) / n - Math.PI / 2;
        return `${cx + Math.cos(angle) * radius * ratio},${cy + Math.sin(angle) * radius * ratio}`;
      })
      .join(" ");

    const dots = pillars.map((p, i) => {
      const ratio = Math.max(0.12, (p.score || 0) / 100);
      const angle = (Math.PI * 2 * i) / n - Math.PI / 2;
      const x = cx + Math.cos(angle) * radius * ratio;
      const y = cy + Math.sin(angle) * radius * ratio;
      const isAct = i === state.selectedRadarIdx;
      return `
        ${isAct ? `<circle cx="${x}" cy="${y}" r="11" fill="${escapeHtml(p.color)}" fill-opacity="0.22"/>` : ""}
        <circle class="radar-hit-node" data-radar-idx="${i}" cx="${x}" cy="${y}" r="${isAct ? 7 : 5}" fill="${escapeHtml(p.color)}" stroke="#fff" stroke-width="2"><title>${escapeHtml(p.name)}: ${p.score || 0}% (${p.count || 0})</title></circle>`;
    });

    chartVisualHtml = `
      <div class="viz-radar-svg-box">
        <svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" role="img" aria-label="Interactive Life Themes Balance">
          ${rings.join("")}
          ${axes.join("")}
          <polygon points="${dataPts}" fill="var(--primary)" fill-opacity="0.2" stroke="var(--primary)" stroke-width="2.5"/>
          ${dots.join("")}
        </svg>
      </div>`;
  }

  host.innerHTML = `<div class="viz-radar-layout">${chartVisualHtml}${spotlightHtml}</div>`;

  host.onclick = (ev) => {
    const idxEl = ev.target.closest("[data-radar-idx]");
    if (idxEl) {
      state.selectedRadarIdx = parseInt(idxEl.dataset.radarIdx, 10) || 0;
      renderRadarSvg(pillars);
      return;
    }
    const openBtn = ev.target.closest("[data-radar-open-theme]");
    if (openBtn) {
      switchView("stream");
      openThemeReader(openBtn.dataset.radarOpenTheme);
    }
  };
}

function renderDriftAlerts(alerts) {
  $("drift-alerts").innerHTML = alerts.length
    ? alerts.map((a) => `<div class="alert-box">${escapeHtml(a)}</div>`).join("")
    : '<div class="insight-box">All active life themes are balanced within this window.</div>';
}

const TREND_METRIC_CATALOG = [
  { key: "energy_am", label: "Energy (AM)", color: "#D95D39", max: 5, unit: "/5" },
  { key: "focus_pm", label: "Focus (PM)", color: "#169873", max: 5, unit: "/5" },
  { key: "mood_pm", label: "Mood (PM)", color: "#7C5CFF", max: 5, unit: "/5" },
  { key: "stress_pm", label: "Stress (PM)", color: "#E05286", max: 5, unit: "/5" },
  { key: "sleep_hours", label: "Sleep", color: "#1D6FA5", max: 10, unit: "h" },
  { key: "deep_work_hours", label: "Deep Work", color: "#E8A838", max: 8, unit: "h" },
];

function renderTrendsSvg(trends) {
  const host = $("trends-chart");
  if (!host) return;
  if (!trends.length) {
    host.innerHTML = '<p class="muted-label">No Daily Pulse entries logged in this date range.</p>';
    return;
  }

  const slice = trends.slice(-24);
  if (state.selectedTrendIdx == null || state.selectedTrendIdx >= slice.length || state.selectedTrendIdx < 0) {
    state.selectedTrendIdx = slice.length - 1;
  }
  const activeMetrics = TREND_METRIC_CATALOG.filter((m) => state.trendMetrics.includes(m.key));
  const metricsToDraw = activeMetrics.length ? activeMetrics : [TREND_METRIC_CATALOG[0]];

  const width = 560;
  const height = 210;
  const padL = 32;
  const padR = 16;
  const padT = 16;
  const padB = 30;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;
  const stepX = slice.length > 1 ? plotW / (slice.length - 1) : 0;

  const gridLines = [0, 0.25, 0.5, 0.75, 1].map((frac) => {
    const y = padT + plotH * (1 - frac);
    const val = Math.round(frac * 5);
    return `
      <line x1="${padL}" y1="${y}" x2="${width - padR}" y2="${y}" stroke="var(--border)" stroke-width="1" stroke-dasharray="${frac === 0 ? "" : "3 3"}"/>
      <text x="${padL - 8}" y="${y + 3}" text-anchor="end" font-size="9" fill="var(--ink-muted)">${val}</text>`;
  });

  const seriesHtml = metricsToDraw
    .map((metric) => {
      const pts = slice
        .map((row, idx) => {
          const raw = row[metric.key];
          if (raw == null) return null;
          const x = slice.length > 1 ? padL + idx * stepX : padL + plotW / 2;
          const norm = Math.max(0, Math.min(1, Number(raw) / metric.max));
          const y = padT + plotH * (1 - norm);
          return { x, y, val: raw, idx };
        })
        .filter(Boolean);

      if (!pts.length) return "";
      const poly = pts.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
      const area =
        pts.length > 1
          ? `<polygon points="${pts[0].x.toFixed(1)},${(padT + plotH).toFixed(1)} ${poly} ${pts[pts.length - 1].x.toFixed(1)},${(padT + plotH).toFixed(1)}" fill="${metric.color}" fill-opacity="0.09"/>`
          : "";
      const circles = pts
        .map((p) => {
          const isSel = p.idx === state.selectedTrendIdx;
          return `<circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="${isSel ? 5.5 : 3.2}" fill="${metric.color}" stroke="#fff" stroke-width="${isSel ? 2 : 1.2}"/>`;
        })
        .join("");

      return `${area}<polyline points="${poly}" fill="none" stroke="${metric.color}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>${circles}`;
    })
    .join("");

  const selX = slice.length > 1 ? padL + state.selectedTrendIdx * stepX : padL + plotW / 2;
  const hitSlotW = slice.length > 1 ? Math.max(16, stepX) : plotW;
  const hitsAndLabels = slice
    .map((row, idx) => {
      const x = slice.length > 1 ? padL + idx * stepX : padL + plotW / 2;
      const showLabel = slice.length <= 10 || idx === 0 || idx === slice.length - 1 || idx % Math.ceil(slice.length / 7) === 0 || idx === state.selectedTrendIdx;
      return `
        <rect class="viz-trend-hit" data-trend-idx="${idx}" x="${(x - hitSlotW / 2).toFixed(1)}" y="${padT}" width="${hitSlotW.toFixed(1)}" height="${plotH + 20}"/>
        ${showLabel ? `<text x="${x.toFixed(1)}" y="${height - 9}" text-anchor="middle" font-size="9.5" font-weight="${idx === state.selectedTrendIdx ? 700 : 500}" fill="${idx === state.selectedTrendIdx ? "var(--primary)" : "var(--ink-muted)"}">${escapeHtml(row.date.slice(5))}</text>` : ""}`;
    })
    .join("");

  const selRow = slice[state.selectedTrendIdx];
  const dayPretty = new Date(selRow.date + "T12:00:00").toLocaleDateString(undefined, {
    weekday: "short",
    month: "short",
    day: "numeric",
  });

  const metricChips = [
    selRow.energy_am != null ? `Energy ${selRow.energy_am}/5` : null,
    selRow.focus_pm != null ? `Focus ${selRow.focus_pm}/5` : null,
    selRow.mood_pm != null ? `Mood ${selRow.mood_pm}/5` : null,
    selRow.stress_pm != null ? `Stress ${selRow.stress_pm}/5` : null,
    selRow.sleep_hours != null ? `Sleep ${selRow.sleep_hours}h` : null,
    selRow.deep_work_hours != null ? `Deep Work ${selRow.deep_work_hours}h` : null,
    selRow.sentiment != null ? `Sentiment ${selRow.sentiment >= 0 ? "+" : ""}${selRow.sentiment}` : null,
  ]
    .filter(Boolean)
    .map((txt) => `<span class="viz-day-chip">${escapeHtml(txt)}</span>`)
    .join("");

  const togglesHtml = TREND_METRIC_CATALOG.map((m) => {
    const on = state.trendMetrics.includes(m.key);
    return `<button type="button" class="viz-pill-btn ${on ? "active" : ""}" style="--pill-color:${m.color}" data-toggle-metric="${m.key}"><span class="signal-chip-dot" style="background:${m.color}"></span><span>${escapeHtml(m.label)}</span></button>`;
  }).join("");

  host.innerHTML = `
    <div class="viz-trends-shell">
      <div class="viz-metric-toggles">${togglesHtml}</div>
      <div class="viz-trend-svg-wrap">
        <svg width="100%" viewBox="0 0 ${width} ${height}" role="img" aria-label="Interactive Daily Rhythm Chart">
          ${gridLines.join("")}
          <line x1="${selX.toFixed(1)}" y1="${padT}" x2="${selX.toFixed(1)}" y2="${padT + plotH}" stroke="var(--primary)" stroke-width="1.4" stroke-dasharray="4 3" opacity="0.7"/>
          ${seriesHtml}
          ${hitsAndLabels}
        </svg>
      </div>
      <div class="viz-day-inspector">
        <div class="stack-sm" style="gap:6px;">
          <strong>${escapeHtml(dayPretty)} (${escapeHtml(selRow.date)})</strong>
          <div class="viz-day-metrics">${metricChips || '<span class="muted-label">No pulse scores recorded on this day.</span>'}</div>
        </div>
        <button type="button" class="btn btn-soft btn-sm" data-trend-open-day="${escapeHtml(selRow.date)}">Open Day →</button>
      </div>
    </div>`;

  host.onclick = (ev) => {
    const toggleBtn = ev.target.closest("[data-toggle-metric]");
    if (toggleBtn) {
      const key = toggleBtn.dataset.toggleMetric;
      if (state.trendMetrics.includes(key)) {
        if (state.trendMetrics.length > 1) {
          state.trendMetrics = state.trendMetrics.filter((k) => k !== key);
        }
      } else {
        state.trendMetrics = state.trendMetrics.concat([key]);
      }
      renderTrendsSvg(trends);
      return;
    }
    const hit = ev.target.closest("[data-trend-idx]");
    if (hit) {
      state.selectedTrendIdx = parseInt(hit.dataset.trendIdx, 10) || 0;
      renderTrendsSvg(trends);
      return;
    }
    const openDay = ev.target.closest("[data-trend-open-day]");
    if (openDay) {
      state.activeDate = openDay.dataset.trendOpenDay;
      updateHeroDate();
      switchView("today");
      loadChapter();
    }
  };
}

function renderCorrelations(items) {
  $("correlations-list").innerHTML = items
    .map(
      (c) => `
      <div class="insight-box">
        <strong>${escapeHtml(c.title)}: ${escapeHtml(c.metric)}</strong>
        <div class="muted-label">${escapeHtml(c.detail)}</div>
      </div>`
    )
    .join("");
}

function renderEntityMatrix(entities) {
  const wrap = $("entity-matrix");
  if (!wrap) return;
  if (!entities.length) {
    wrap.innerHTML = '<p class="muted-label">Use @Name or #topic in your notes to populate your Life Graph.</p>';
    return;
  }

  const typeColors = { person: "#D95D39", topic: "#169873", habit: "#7C5CFF", project: "#1D6FA5" };
  const typesPresent = ["all"].concat(Array.from(new Set(entities.map((e) => e.entity_type))));
  const filtered =
    state.entityTypeFilter === "all"
      ? entities
      : entities.filter((e) => e.entity_type === state.entityTypeFilter);
  const list = filtered.length ? filtered : entities;
  if (state.selectedEntityIdx >= list.length || state.selectedEntityIdx < 0) {
    state.selectedEntityIdx = 0;
  }
  const active = list[state.selectedEntityIdx] || list[0];

  const qW = 360;
  const qH = 220;
  const pad = 28;
  const midX = qW / 2;
  const midY = qH / 2;
  const maxMentions = Math.max(1, ...list.map((e) => e.mention_count || 1));

  const bubbles = list
    .map((e, idx) => {
      const sent = Math.max(-1, Math.min(1, Number(e.avg_sentiment) || 0));
      const eng = Math.max(-2, Math.min(2, Number(e.avg_energy_impact) || 0));
      const cx = pad + ((sent + 1) / 2) * (qW - pad * 2);
      const cy = pad + ((2 - eng) / 4) * (qH - pad * 2);
      const r = 6 + ((e.mention_count || 1) / maxMentions) * 11;
      const col = typeColors[e.entity_type] || "#D95D39";
      const isAct = idx === state.selectedEntityIdx;
      return `
        ${isAct ? `<circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="${(r + 5).toFixed(1)}" fill="${col}" fill-opacity="0.22"/>` : ""}
        <circle class="quadrant-bubble" data-entity-idx="${idx}" cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="${r.toFixed(1)}" fill="${col}" fill-opacity="${isAct ? 0.95 : 0.72}" stroke="#fff" stroke-width="${isAct ? 2.2 : 1.2}"><title>${escapeHtml(e.name)} (${e.mention_count}x)</title></circle>`;
    })
    .join("");

  const quadInsight =
    active.avg_energy_impact >= 0 && active.avg_sentiment >= 0
      ? "Energizer: consistently lifts mood and energy."
      : active.avg_energy_impact < 0 && active.avg_sentiment < 0
        ? "Friction Watch: linked with lower energy and stress."
        : active.avg_sentiment >= 0
          ? "High-Effort Win: rewarding outcome requiring recovery."
          : "Neutral Watch: monitor trend over more entries.";

  const filterBar = typesPresent
    .map(
      (t) =>
        `<button type="button" class="viz-pill-btn ${state.entityTypeFilter === t ? "active" : ""}" style="--pill-color:${typeColors[t] || "var(--primary)"}" data-entity-type="${escapeHtml(t)}">${escapeHtml(t === "all" ? `All (${entities.length})` : t)}</button>`
    )
    .join("");

  const quadrantShell = `
    <div class="viz-quadrant-shell">
      <div class="viz-pill-rail">${filterBar}</div>
      <div class="viz-quadrant-layout">
        <div class="viz-quadrant-canvas">
          <svg width="100%" viewBox="0 0 ${qW} ${qH}" role="img" aria-label="Energy and Sentiment Quadrant">
            <rect x="${midX}" y="${pad}" width="${qW - pad - midX}" height="${midY - pad}" fill="#169873" fill-opacity="0.07" rx="6"/>
            <rect x="${pad}" y="${midY}" width="${midX - pad}" height="${qH - pad - midY}" fill="#D95D39" fill-opacity="0.07" rx="6"/>
            <line x1="${pad}" y1="${midY}" x2="${qW - pad}" y2="${midY}" stroke="var(--border)" stroke-width="1.2" stroke-dasharray="4 3"/>
            <line x1="${midX}" y1="${pad}" x2="${midX}" y2="${qH - pad}" stroke="var(--border)" stroke-width="1.2" stroke-dasharray="4 3"/>
            <text x="${qW - pad - 4}" y="${pad + 12}" text-anchor="end" font-size="9" font-weight="700" fill="#169873">ENERGIZERS</text>
            <text x="${pad + 4}" y="${qH - pad - 5}" text-anchor="start" font-size="9" font-weight="700" fill="#D95D39">FRICTION</text>
            <text x="${midX}" y="14" text-anchor="middle" font-size="9" fill="var(--ink-muted)">+ Energy</text>
            <text x="${midX}" y="${qH - 6}" text-anchor="middle" font-size="9" fill="var(--ink-muted)">- Energy</text>
            <text x="${qW - 6}" y="${midY - 4}" text-anchor="end" font-size="8.5" fill="var(--ink-muted)">+ Mood</text>
            <text x="6" y="${midY - 4}" text-anchor="start" font-size="8.5" fill="var(--ink-muted)">- Mood</text>
            ${bubbles}
          </svg>
        </div>
        <div class="viz-spotlight-card" style="--spot-color:${typeColors[active.entity_type] || "var(--primary)"}">
          <div class="viz-spotlight-top">
            <div class="viz-spotlight-title">${escapeHtml(active.name)}</div>
            <span class="art-chip">${escapeHtml(active.entity_type)}</span>
          </div>
          <div class="muted-label">${active.mention_count} ${active.mention_count === 1 ? "mention" : "mentions"} ; Energy ${active.avg_energy_impact >= 0 ? "+" : ""}${active.avg_energy_impact} ; Sentiment ${active.avg_sentiment >= 0 ? "+" : ""}${active.avg_sentiment}</div>
          <div class="signal-inspector-detail">${escapeHtml(quadInsight)}</div>
          <div class="btn-group">
            <button type="button" class="btn btn-secondary btn-sm" data-open-person="${escapeHtml(active.name)}">Memory Card</button>
            <button type="button" class="btn btn-soft btn-sm" data-entity-search="${escapeHtml(active.name)}">Search Notes →</button>
          </div>
        </div>
      </div>
    </div>`;

  const cardsHtml = list
    .map(
      (e, idx) => `
      <div class="entity-card interactive ${idx === state.selectedEntityIdx ? "active" : ""}" data-entity-idx="${idx}">
        <strong>${escapeHtml(e.name)}</strong>
        <div class="entity-meta">${escapeHtml(e.entity_type)} ; ${e.mention_count} mentions</div>
        <div class="entity-meta">Energy ${e.avg_energy_impact >= 0 ? "+" : ""}${e.avg_energy_impact} ; Sentiment ${e.avg_sentiment}</div>
      </div>`
    )
    .join("");

  wrap.innerHTML = quadrantShell + cardsHtml;

  wrap.onclick = (ev) => {
    const typeBtn = ev.target.closest("[data-entity-type]");
    if (typeBtn) {
      state.entityTypeFilter = typeBtn.dataset.entityType;
      state.selectedEntityIdx = 0;
      renderEntityMatrix(entities);
      return;
    }
    const idxEl = ev.target.closest("[data-entity-idx]");
    if (idxEl) {
      state.selectedEntityIdx = parseInt(idxEl.dataset.entityIdx, 10) || 0;
      renderEntityMatrix(entities);
      return;
    }
    const searchBtn = ev.target.closest("[data-entity-search]");
    if (searchBtn) {
      const q = searchBtn.dataset.entitySearch;
      openAnalyticsPanel("search");
      if ($("year-search-input")) {
        $("year-search-input").value = q;
        $("btn-year-search").click();
      }
    }
  };
}

/* Business Cockpit */
function renderValuePips(score) {
  const n = Math.max(0, Math.min(5, Number(score) || 0));
  let html = '<span class="value-pips" title="Business value ' + n + ' of 5">';
  for (let i = 1; i <= 5; i += 1) {
    html += `<span class="value-pip ${i <= n ? "filled" : ""}"></span>`;
  }
  html += "</span>";
  return html;
}

function renderMomentumRingSvg(momentum) {
  const score = Math.max(0, Math.min(100, Number(momentum && momentum.score) || 0));
  const r = 38;
  const circ = 2 * Math.PI * r;
  const dash = (score / 100) * circ;
  const strokeColor = score >= 75 ? "#169873" : score >= 50 ? "var(--accent)" : "var(--primary)";
  return `
    <svg width="96" height="96" viewBox="0 0 96 96" role="img" aria-label="Business momentum score ${score}">
      <circle cx="48" cy="48" r="${r}" fill="none" stroke="var(--border)" stroke-width="8"/>
      <circle cx="48" cy="48" r="${r}" fill="none" stroke="${strokeColor}" stroke-width="8" stroke-linecap="round"
        stroke-dasharray="${dash.toFixed(1)} ${circ.toFixed(1)}" transform="rotate(-90 48 48)"/>
      <text x="48" y="46" text-anchor="middle" font-family="var(--font-display)" font-size="22" font-weight="700" fill="var(--ink)">${score}</text>
      <text x="48" y="61" text-anchor="middle" font-size="9" font-weight="600" fill="var(--ink-muted)">MOMENTUM</text>
    </svg>`;
}

function classifyChronicleTone(signalType) {
  if (["win", "milestone", "finance_event"].includes(signalType)) return "win";
  if (["idea", "market_signal"].includes(signalType)) return "opportunity";
  if (signalType === "blocker") return "blocker";
  return "note";
}

function openDecisionReviewModal(id, title) {
  state.reviewingDecisionId = id;
  state.reviewingDecisionScore = 4;
  $("decision-modal-subtitle").textContent = title || "";
  $("decision-actual-input").value = "";
  document.querySelectorAll("#decision-score-picker .seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.dscore === "4"));
  $("decision-modal").classList.remove("hidden");
}

function renderBusinessAutomation(data) {
  const host = $("biz-automation-grid");
  if (!host || !data) return;
  const review = data.latest_weekly_review;
  const reminders = data.decision_reminders || { overdue: [], due_today: [], upcoming_7d: [], action_needed_count: 0 };
  const burnout = data.burnout_warning || { level: "low", label: "Sustainable Pace", risk_score: 0, headline: "" };

  const reviewHtml = review
    ? `
      <div class="theme-brief-meta">
        <span>${escapeHtml(review.week_start)} to ${escapeHtml(review.week_end)}</span>
        <span class="art-chip">Momentum ${Number(review.momentum_score || 0)}/100</span>
        <span class="art-chip">${escapeHtml(review.trigger_source === "neon_cron" ? "Neon Auto Cron" : "Manual Brief")}</span>
      </div>
      <div class="biz-signal-title">${escapeHtml(review.executive_headline || "Weekly Executive Review")}</div>
      <p class="theme-brief-narrative">${escapeHtml(review.week_in_review || "")}</p>
      ${(review.next_week_priorities || []).length ? `<ul class="theme-brief-list">${review.next_week_priorities.map((p) => `<li>${escapeHtml(p)}</li>`).join("")}</ul>` : ""}
      ${review.coaching_note ? `<div class="muted-label"><strong>Pace Note:</strong> ${escapeHtml(review.coaching_note)}</div>` : ""}`
    : `<p class="muted-label">Generate your encrypted 7-day Weekly Executive Review combining business traction, blockers, due decisions, and burnout readiness.</p>`;

  const urgentItems = [].concat(reminders.overdue || [], reminders.due_today || [], (reminders.upcoming_7d || []).slice(0, 2));
  const remindersHtml = urgentItems.length
    ? urgentItems
        .slice(0, 4)
        .map((d) => {
          const badge =
            d.urgency === "overdue"
              ? `${d.days_overdue}d overdue`
              : d.urgency === "due_today"
                ? "Due today"
                : `In ${d.days_until_due}d`;
          return `
            <div class="reminder-item" data-urgency="${escapeHtml(d.urgency)}">
              <div>
                <strong>${escapeHtml(d.title)}</strong>
                <div class="muted-label">${escapeHtml(badge)} ; Confidence ${d.confidence_score}/10</div>
              </div>
              <button type="button" class="btn btn-secondary btn-sm" data-review-dec="${escapeHtml(d.id)}" data-review-title="${escapeHtml(d.title)}">Score</button>
            </div>`;
        })
        .join("")
    : '<p class="muted-label">No decision reviews due in the next 7 days.</p>';

  host.innerHTML = `
    <article class="card weekly-review-card">
      <div class="card-header">
        <div>
          <h3>Weekly Executive Review</h3>
          <p class="muted-label">Automated via Neon cron or generated on demand.</p>
        </div>
        <button type="button" id="btn-generate-weekly-review" class="btn btn-primary btn-sm">${review ? "Refresh Review" : "Generate Review"}</button>
      </div>
      ${reviewHtml}
    </article>

    <article class="card reminder-guard-card">
      <div class="card-header">
        <div>
          <h3>Decision Reminders and Pace Guard</h3>
          <p class="muted-label">${reminders.action_needed_count || 0} due now ; ${reminders.upcoming_7d_count || 0} upcoming in 7 days.</p>
        </div>
        <span class="burnout-pill" style="background:${burnout.level === "high" ? "color-mix(in srgb, #D95D39 20%, var(--canvas))" : burnout.level === "elevated" ? "color-mix(in srgb, #E8A838 22%, var(--canvas))" : "color-mix(in srgb, #169873 16%, var(--canvas))"}">${escapeHtml(burnout.label)} (${Number(burnout.risk_score || 0)})</span>
      </div>
      <div class="muted-label">${escapeHtml(burnout.headline || "")}</div>
      <div class="stack-sm">${remindersHtml}</div>
    </article>`;

  const genBtn = $("btn-generate-weekly-review");
  if (genBtn) {
    genBtn.onclick = async () => {
      genBtn.disabled = true;
      genBtn.textContent = "Generating...";
      try {
        const res = await api("/api/analytics/weekly-reviews/generate", { method: "POST" });
        if (state.bizData) {
          state.bizData.latest_weekly_review = res.latest;
          state.bizData.decision_reminders = res.decision_reminders || state.bizData.decision_reminders;
          renderBusinessAutomation(state.bizData);
        }
        toast("Weekly Executive Review saved and encrypted.");
      } catch (err) {
        toast(err.message);
        genBtn.disabled = false;
        genBtn.textContent = "Generate Review";
      }
    };
  }

  host.onclick = (ev) => {
    const btn = ev.target.closest("[data-review-dec]");
    if (!btn) return;
    openDecisionReviewModal(btn.dataset.reviewDec, btn.dataset.reviewTitle);
  };
}

async function loadPrivacyVaultStatus() {
  try {
    const data = await api("/api/auth/privacy-status");
    renderPrivacyVault(data);
  } catch (err) {
    toast(err.message);
  }
}

function renderPrivacyVault(data) {
  if (!data) return;
  const cfg = data.privacy_config || {};
  if ($("priv-ai-local-only")) $("priv-ai-local-only").checked = Boolean(cfg.ai_local_only);
  if ($("priv-ai-exclude-private")) $("priv-ai-exclude-private").checked = Boolean(cfg.ai_exclude_private);
  if ($("priv-weekly-auto-review")) $("priv-weekly-auto-review").checked = cfg.weekly_auto_review !== false;
  if ($("priv-auto-extract-business")) $("priv-auto-extract-business").checked = Boolean(cfg.auto_extract_business);

  if (state.user) {
    state.user.privacy_config = cfg;
    state.user.envelope_encryption = Boolean(data.envelope_encryption);
    state.user.encryption_version = data.encryption_version || 1;
    state.user.token_version = data.token_version || 1;
    renderStudioBentoHub();
    renderFestiveSeasonSettings();
    const sabbathMode = (state.user.studio_config && state.user.studio_config.rhythm && state.user.studio_config.rhythm.sabbath_mode) || "flexible";
    document.querySelectorAll("#rhythm-sabbath-selector .seg-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.sabbathMode === sabbathMode);
    });
    if ($("rhythm-sabbath-pill")) {
      $("rhythm-sabbath-pill").textContent =
        sabbathMode === "strict" ? "Strict Daily" : sabbathMode === "sunday" ? "Sunday Sabbath" : sabbathMode === "saturday" ? "Saturday Sabbath" : "Sabbath Safe (1/wk)";
    }
    renderPinLockStatus();
  }

  if ($("vault-encryption-pill")) {
    $("vault-encryption-pill").textContent = data.envelope_encryption
      ? `Per-User Envelope DEK v${data.encryption_version}`
      : "Legacy Shared KEK v1";
  }
  if ($("vault-key-version-pill")) {
    $("vault-key-version-pill").textContent = `Key Version v${data.encryption_version || 1}`;
  }
  if ($("vault-session-pill")) {
    $("vault-session-pill").textContent = `Session Gen v${data.token_version || 1}`;
  }
  if ($("vault-ratelimit-pill") && data.rate_limit) {
    const mins = Math.max(1, Math.round((data.rate_limit.window_seconds || 300) / 60));
    $("vault-ratelimit-pill").textContent = `Login Guard: ${data.rate_limit.max_attempts || 5} tries / ${mins}m`;
  }
  if ($("btn-rotate-dek")) {
    $("btn-rotate-dek").textContent = data.envelope_encryption ? "Rotate Personal Key" : "Upgrade to Per-User Key";
  }

  const auditHost = $("privacy-audit-list");
  if (auditHost) {
    const logs = data.audit_logs || [];
    auditHost.innerHTML = logs.length
      ? logs
          .map(
            (item) => `
            <div class="audit-log-item">
              <div>
                <strong>${escapeHtml(item.action)}</strong> <span class="muted-label">(${escapeHtml(item.resource)})</span>
                <div class="muted-label">${escapeHtml(item.detail || "")}</div>
              </div>
              <span class="muted-label">${escapeHtml(new Date(item.created_at).toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }))}</span>
            </div>`
          )
          .join("")
      : '<p class="muted-label">No audit events recorded yet.</p>';
  }
}

function renderBusinessTimeline() {
  const wrap = $("biz-timeline-list");
  if (!wrap || !state.bizData) return;
  const items = (state.bizData.timeline || []).filter((item) => {
    if (state.bizTimelineFilter === "all") return true;
    return classifyChronicleTone(item.signal_type) === state.bizTimelineFilter;
  });

  if (!items.length) {
    wrap.innerHTML = '<p class="muted-label">No matching business entries in this date window. Document a Business or Both entry in Today to see your story build here.</p>';
    return;
  }

  wrap.innerHTML = items
    .map((item) => {
      const tone = classifyChronicleTone(item.signal_type);
      const datePretty = new Date(item.entry_date + "T12:00:00").toLocaleDateString(undefined, {
        weekday: "short",
        month: "short",
        day: "numeric",
      });
      const typeLabel = String(item.signal_type || "update").replace("_", " ");
      return `
        <article class="biz-chronicle-card" data-tone="${escapeHtml(tone)}">
          <div class="biz-chronicle-head">
            <div class="btn-group">
              <span class="biz-type-badge">${escapeHtml(typeLabel)}</span>
              <span class="biz-date-tag">${escapeHtml(datePretty)} ; ${escapeHtml(item.domain)}</span>
            </div>
            ${renderValuePips(item.business_value_score)}
          </div>
          <div class="formatted-body">${renderFormattedText(item.raw_text)}</div>
        </article>`;
    })
    .join("");
}

let businessReqSeq = 0;

function applyBusinessCockpitPayload(data) {
    state.bizData = data;
    if (data.start_date && data.end_date) {
      syncFilterInputs(data.start_date, data.end_date);
    }
    highlightActiveWindowButtons();

    // Executive Briefing Hero
    const momentum = data.momentum || { score: 0, label: "Awaiting Signal" };
    const briefing = data.briefing || { headline: "", story: "", focus_themes: [], key_people: [], next_focus: [] };
    const pill = $("biz-momentum-pill");
    if (pill) {
      pill.textContent = momentum.label;
      pill.dataset.tone = momentum.score >= 75 ? "strong" : momentum.score >= 50 ? "steady" : "warn";
    }
    $("biz-briefing-headline").textContent = briefing.headline || "Executive Briefing";
    $("biz-briefing-story").textContent = briefing.story || "";
    $("biz-momentum-ring").innerHTML = renderMomentumRingSvg(momentum);

    $("biz-focus-themes").innerHTML = (briefing.focus_themes || [])
      .map((t) => `<button type="button" class="biz-topic-chip" data-biz-search="${escapeHtml(t.tag)}">#${escapeHtml(t.tag)} (${t.count})</button>`)
      .join("");

    $("biz-key-people").innerHTML = (briefing.key_people || [])
      .map((p) => `<button type="button" class="biz-person-chip" data-open-person="${escapeHtml(p.name)}" title="Open Relationship Memory Card">@${escapeHtml(p.name)} ; ${p.mentions}x</button>`)
      .join("");

    const mixBox = $("biz-signal-mix");
    if (mixBox) {
      const wCnt = (data.wins || []).length;
      const oCnt = (data.ideas_and_market || []).length;
      const bCnt = (data.blockers || []).length;
      const totalMix = wCnt + oCnt + bCnt;
      if (totalMix > 0) {
        const wPct = Math.round((wCnt / totalMix) * 100);
        const oPct = Math.round((oCnt / totalMix) * 100);
        const bPct = Math.max(0, 100 - wPct - oPct);
        mixBox.classList.remove("hidden");
        mixBox.innerHTML = `
          <div class="biz-mix-head">
            <span>Business Signal Mix (click any bar or pill to filter Chronicle)</span>
            <span>${totalMix} active signals</span>
          </div>
          <div class="biz-mix-bar">
            ${wCnt ? `<button type="button" class="biz-mix-seg win" style="width:${wPct}%" data-mix-filter="win" title="Wins: ${wCnt} (${wPct}%)"></button>` : ""}
            ${oCnt ? `<button type="button" class="biz-mix-seg opportunity" style="width:${oPct}%" data-mix-filter="opportunity" title="Opportunities: ${oCnt} (${oPct}%)"></button>` : ""}
            ${bCnt ? `<button type="button" class="biz-mix-seg blocker" style="width:${bPct}%" data-mix-filter="blocker" title="Blockers: ${bCnt} (${bPct}%)"></button>` : ""}
          </div>
          <div class="biz-mix-legend">
            <button type="button" class="viz-pill-btn" style="--pill-color:#169873" data-mix-filter="win"><span class="signal-chip-dot" style="background:#169873"></span><span>Wins ${wCnt} (${wPct}%)</span></button>
            <button type="button" class="viz-pill-btn" style="--pill-color:#E8A838" data-mix-filter="opportunity"><span class="signal-chip-dot" style="background:#E8A838"></span><span>Opportunities ${oCnt} (${oPct}%)</span></button>
            <button type="button" class="viz-pill-btn" style="--pill-color:#D95D39" data-mix-filter="blocker"><span class="signal-chip-dot" style="background:#D95D39"></span><span>Blockers ${bCnt} (${bPct}%)</span></button>
          </div>`;
        mixBox.onclick = (ev) => {
          const seg = ev.target.closest("[data-mix-filter]");
          if (!seg) return;
          state.bizTimelineFilter = seg.dataset.mixFilter;
          document.querySelectorAll("#biz-timeline-filter .seg-btn").forEach((b) => {
            b.classList.toggle("active", b.dataset.bfilter === state.bizTimelineFilter);
          });
          openBusinessPanel("chronicle");
          renderBusinessTimeline();
        };
      } else {
        mixBox.classList.add("hidden");
      }
    }

    const wireBizChipSearch = (el) => {
      if (!el) return;
      el.onclick = (ev) => {
        const chip = ev.target.closest("[data-biz-search]");
        if (!chip) return;
        const q = chip.dataset.bizSearch;
        state.refStreamQuery = q;
        if ($("stream-search-input")) $("stream-search-input").value = q;
        switchView("stream");
        openThemeReader("all");
      };
    };
    wireBizChipSearch($("biz-focus-themes"));
    wireBizChipSearch($("biz-key-people"));

    const nextBox = $("biz-next-focus");
    if (briefing.next_focus && briefing.next_focus.length) {
      nextBox.classList.remove("hidden");
      nextBox.innerHTML = `
        <div class="biz-next-focus-title">Suggested Executive Focus</div>
        <ul class="biz-next-list">${briefing.next_focus.map((f) => `<li>${escapeHtml(f)}</li>`).join("")}</ul>`;
    } else {
      nextBox.classList.add("hidden");
    }

    const s = data.summary;
    const kpis = [
      ["Business Signals", s.total_business_signals],
      ["High-Value (4+)", s.high_value_signals],
      ["Outcomes Hit", s.business_outcomes_pct != null ? `${s.business_outcomes_pct}%` : "n/a"],
      ["Deep Work", `${s.deep_work_hours || 0}h`],
      ["Calibration", s.calibration_pct != null ? `${s.calibration_pct}%` : "Pending"],
    ];
    $("business-kpis").innerHTML = kpis
      .map(([l, v]) => `<div class="kpi-tile"><div class="kpi-label">${escapeHtml(l)}</div><div class="kpi-value">${escapeHtml(v)}</div></div>`)
      .join("");

    $("executive-digest").textContent = data.executive_digest;
    renderBusinessAutomation(data);
    renderBusinessBentoHub(data);
    renderBusinessTimeline();

    $("biz-ideas-list").innerHTML = data.ideas_and_market.length
      ? data.ideas_and_market
          .map(
            (sig) => `
            <article class="biz-signal-card" data-tone="opportunity">
              <div class="biz-signal-top">
                <span class="biz-type-badge">${escapeHtml(sig.signal_type.replace("_", " "))}</span>
                ${renderValuePips(sig.business_value_score)}
              </div>
              <div class="biz-signal-title">${escapeHtml(sig.title)}</div>
              <div class="biz-chronicle-head">
                <span class="muted-label">${escapeHtml(sig.entry_date)} ; Value ${sig.business_value_score}/5</span>
                <button type="button" class="btn btn-soft btn-sm" data-signal-resolve="${escapeHtml(sig.id)}">${escapeHtml(sig.status)}</button>
              </div>
            </article>`
          )
          .join("")
      : '<p class="muted-label">Log business ideas or client observations to build your opportunity radar.</p>';

    const wb = data.wins
      .map((w) => Object.assign({ _tone: "win" }, w))
      .concat(data.blockers.map((b) => Object.assign({ _tone: "blocker" }, b)));
    $("biz-wins-blockers").innerHTML = wb.length
      ? wb
          .map(
            (sig) => `
            <article class="biz-signal-card" data-tone="${escapeHtml(sig._tone)}">
              <div class="biz-signal-top">
                <span class="biz-type-badge">${escapeHtml(sig.signal_type.replace("_", " "))}</span>
                <button type="button" class="btn btn-soft btn-sm" data-signal-resolve="${escapeHtml(sig.id)}">${escapeHtml(sig.status)}</button>
              </div>
              <div class="biz-signal-title">${escapeHtml(sig.title)}</div>
              <div class="muted-label">${escapeHtml(sig.entry_date)} ; Energy ${sig.energy_impact >= 0 ? "+" : ""}${sig.energy_impact}</div>
            </article>`
          )
          .join("")
      : '<p class="muted-label">No wins or blockers logged in this date range yet.</p>';

    $("decisions-list").innerHTML = data.decisions.length
      ? data.decisions
          .map(
            (d) => `
            <article class="decision-card" data-status="${escapeHtml(d.status)}">
              <div class="biz-signal-top">
                <div class="biz-signal-title">${escapeHtml(d.title)}</div>
                ${d.status !== "reviewed"
                  ? `<button type="button" class="btn btn-secondary btn-sm" data-review-dec="${escapeHtml(d.id)}" data-review-title="${escapeHtml(d.title)}">Score Outcome</button>`
                  : `<span class="art-chip">Scored ${d.outcome_score}/5</span>`}
              </div>
              ${d.expected_outcome ? `<div class="muted-label">Expected: ${escapeHtml(d.expected_outcome)}</div>` : ""}
              ${d.actual_outcome ? `<div class="insight-box">Actual Outcome: ${escapeHtml(d.actual_outcome)}</div>` : ""}
              <div class="biz-chronicle-head">
                <span class="muted-label">Confidence ${d.confidence_score}/10 <span class="confidence-bar"><span class="confidence-fill" style="width:${d.confidence_score * 10}%"></span></span></span>
                ${d.outcome_score != null ? `<span class="muted-label">Outcome ${d.outcome_score}/5 <span class="confidence-bar"><span class="confidence-fill" style="width:${d.outcome_score * 20}%;background:#169873"></span></span></span>` : ""}
                <span class="muted-label">Review ${escapeHtml(d.review_date)} ; ${escapeHtml(d.status)}</span>
              </div>
            </article>`
          )
          .join("")
      : '<p class="muted-label">Log strategic decisions above or write "decided to..." in any journal note.</p>';
}

async function loadBusinessCockpit() {
  const path = `/api/analytics/business?${buildAnalyticsQuery()}`;
  const reqId = ++businessReqSeq;

  const fastCached = memCacheGet(path);
  if (fastCached) {
    applyBusinessCockpitPayload(fastCached);
  }

  try {
    const data = await api(path);
    if (reqId !== businessReqSeq) return;
    applyBusinessCockpitPayload(data);
  } catch (err) {
    if (reqId === businessReqSeq && !fastCached) toast(err.message);
  }
}

/* Zero-Code Design Studio */
let editingSeasonMeta = { id: null, isBuiltin: false, colorMeaning: "" };

function openSeasonEditor(seasonObj = null) {
  const card = $("season-editor-card");
  if (!card) return;
  const isEdit = Boolean(seasonObj);
  const isBuiltin = Boolean(seasonObj && seasonObj.is_builtin);
  editingSeasonMeta = {
    id: isEdit ? seasonObj.id : null,
    isBuiltin,
    colorMeaning: (seasonObj && seasonObj.color_meaning) || "",
  };

  if ($("se-editor-title")) {
    $("se-editor-title").textContent = isEdit
      ? `Edit ${seasonObj.name}`
      : "Add Custom Festive Season";
  }
  if ($("se-editor-badge")) {
    $("se-editor-badge").textContent = isBuiltin
      ? (seasonObj.is_modified ? "Built-in (Modified)" : "Built-in Season")
      : (isEdit ? "Custom Season" : "New Season");
  }
  if ($("se-name")) $("se-name").value = (seasonObj && seasonObj.name) || "";
  if ($("se-short-label")) $("se-short-label").value = (seasonObj && seasonObj.short_label) || "";
  if ($("se-notes")) $("se-notes").value = "";
  const c = (seasonObj && seasonObj.colors) || { primary: "#1E3A6D", secondary: "#2A9D8F", accent: "#E0B44C" };
  if ($("se-primary")) $("se-primary").value = c.primary || "#1E3A6D";
  if ($("se-secondary")) $("se-secondary").value = c.secondary || "#2A9D8F";
  if ($("se-accent")) $("se-accent").value = c.accent || "#E0B44C";
  if ($("se-motif")) $("se-motif").value = (seasonObj && seasonObj.motif) || "newyear-fireworks";

  const defaultStart = (seasonObj && seasonObj.start_mmdd) || (seasonObj && seasonObj.window_2027 && seasonObj.window_2027.start ? seasonObj.window_2027.start.slice(5, 10) : "");
  const defaultEnd = (seasonObj && seasonObj.end_mmdd) || (seasonObj && seasonObj.window_2027 && seasonObj.window_2027.end ? seasonObj.window_2027.end.slice(5, 10) : "");
  if ($("se-start-mmdd")) $("se-start-mmdd").value = defaultStart;
  if ($("se-end-mmdd")) $("se-end-mmdd").value = defaultEnd;
  if ($("se-description")) $("se-description").value = (seasonObj && seasonObj.description) || "";
  if ($("se-celebration-guide")) $("se-celebration-guide").value = (seasonObj && seasonObj.celebration_guide) || "";
  if ($("se-prompt")) $("se-prompt").value = (seasonObj && seasonObj.reflection_prompt) || "";

  const meaningBox = $("se-color-meaning-box");
  const meaningText = $("se-color-meaning-text");
  if (meaningBox && meaningText) {
    if (editingSeasonMeta.colorMeaning) {
      meaningText.textContent = editingSeasonMeta.colorMeaning;
      meaningBox.classList.remove("hidden");
    } else {
      meaningBox.classList.add("hidden");
    }
  }

  if ($("btn-season-reset")) {
    $("btn-season-reset").classList.toggle("hidden", !(isBuiltin && seasonObj && seasonObj.is_modified));
  }
  if ($("btn-season-delete")) {
    $("btn-season-delete").classList.toggle("hidden", !(isEdit && !isBuiltin));
  }

  card.classList.remove("hidden");
  card.scrollIntoView({ behavior: "smooth", block: "nearest" });
  autoResizeAllFields();
}

function closeSeasonEditor() {
  const card = $("season-editor-card");
  if (card) card.classList.add("hidden");
  editingSeasonMeta = { id: null, isBuiltin: false, colorMeaning: "" };
}

function renderFestiveSeasonSettings() {
  if (!state.catalog || !state.user) return;
  const studio = state.user.studio_config || {};
  const { prefs, season, autoSeasonId } = resolveActiveFestiveSeason(studio);
  const seasons = getMergedFestiveSeasons(studio);
  const disabledSet = new Set(prefs.disabled_seasons || []);

  if ($("season-master-enabled")) {
    $("season-master-enabled").checked = prefs.mode !== "off";
  }
  document.querySelectorAll("#season-mode-selector .seg-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.seasonMode === prefs.mode);
  });
  if ($("season-apply-colors")) $("season-apply-colors").checked = prefs.apply_colors;
  if ($("season-show-decorations")) $("season-show-decorations").checked = prefs.show_decorations;
  if ($("season-show-prompt")) $("season-show-prompt").checked = prefs.show_prompt;

  if ($("season-active-pill")) {
    $("season-active-pill").textContent =
      prefs.mode === "off"
        ? "Disabled (Off)"
        : prefs.mode === "manual"
          ? `Active Manual: ${(season && season.name) || "Selected"}`
          : season
            ? `Active Auto: ${season.name}`
            : "Auto (Today's Season Disabled)";
  }

  const grid = $("season-presets-grid");
  if (!grid) return;
  const fmtIso = (iso) => new Date(iso + "T12:00:00").toLocaleDateString(undefined, { month: "short", day: "numeric" });
  const fmtMmdd = (mmdd) => {
    if (!/^(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$/.test(String(mmdd || ""))) return "";
    return fmtIso(`2027-${mmdd}`);
  };
  const formatSeasonDates = (s) => {
    if (s.start_mmdd && s.end_mmdd && (s.is_modified || !s.is_builtin)) {
      const a = fmtMmdd(s.start_mmdd);
      const b = fmtMmdd(s.end_mmdd);
      if (a && b) return `Custom dates: ${a} to ${b}`;
    }
    if (s.window_2027 && s.window_2027.start && s.window_2027.end) {
      return `2027: ${fmtIso(s.window_2027.start)} to ${fmtIso(s.window_2027.end)}`;
    }
    return "Manual or anytime";
  };

  grid.innerHTML = seasons
    .map((s) => {
      const isDisabled = disabledSet.has(s.id);
      const isSelected = !isDisabled && prefs.mode !== "off" && season && season.id === s.id;
      const isToday = s.id === autoSeasonId;
      const c = s.colors || {};
      const dateText = formatSeasonDates(s);
      const badges = [];
      if (isDisabled) badges.push('<span class="art-chip">Disabled</span>');
      else if (isToday) badges.push('<span class="art-chip">Active Today</span>');
      if (!s.is_builtin) badges.push('<span class="art-chip">Custom</span>');
      else if (s.is_modified) badges.push('<span class="art-chip">Modified</span>');
      return `
        <div class="preset-card season-card ${isSelected ? "active" : ""} ${isDisabled ? "is-disabled" : ""}" data-season-card="${escapeHtml(s.id)}">
          <div class="season-card-head">
            <div class="swatch-row">
              <span class="swatch-dot" style="background:${escapeHtml(c.primary || "#1D6B4F")}"></span>
              <span class="swatch-dot" style="background:${escapeHtml(c.secondary || "#B83232")}"></span>
              <span class="swatch-dot" style="background:${escapeHtml(c.accent || "#D8A33B")}"></span>
            </div>
            <div class="season-badge-row">${badges.join("")}</div>
          </div>
          <strong>${escapeHtml(s.name)}</strong>
          <div class="muted-label">${escapeHtml(s.description || "")}</div>
          ${s.celebration_guide ? `<div class="season-celebration-box"><strong>Celebrate:</strong> ${escapeHtml(s.celebration_guide)}</div>` : ""}
          <div class="season-dates-note">${escapeHtml(dateText)}</div>
          <div class="season-card-actions">
            <button type="button" class="btn btn-ghost btn-sm" data-season-toggle-active="${escapeHtml(s.id)}">${isDisabled ? "Activate" : "Disable"}</button>
            <button type="button" class="btn btn-soft btn-sm" data-season-edit="${escapeHtml(s.id)}">Edit</button>
            <button type="button" class="btn ${isSelected ? "btn-primary" : "btn-secondary"} btn-sm" data-season-apply="${escapeHtml(s.id)}" ${isDisabled ? "disabled" : ""}>${isSelected ? "Active" : "Apply"}</button>
          </div>
        </div>`;
    })
    .join("");
}

function renderDesignStudio() {
  if (!state.catalog || !state.user) return;
  const studio = state.user.studio_config;
  const themes = state.catalog.themes.themes || [];
  const patterns = state.catalog.themes.patterns || [];
  const banners = state.catalog.themes.banners || [];
  const fonts = state.catalog.themes.fonts || [];
  const activeFontId = studio.font_id || "modern-atelier";

  renderStudioBentoHub();
  renderFestiveSeasonSettings();

  $("theme-presets-grid").innerHTML = themes
    .map(
      (t) => `
      <button type="button" class="preset-card ${studio.theme_id === t.id ? "active" : ""}" data-preset-id="${escapeHtml(t.id)}">
        <div class="swatch-row">
          <span class="swatch-dot" style="background:${escapeHtml(t.colors.primary)}"></span>
          <span class="swatch-dot" style="background:${escapeHtml(t.colors.secondary)}"></span>
          <span class="swatch-dot" style="background:${escapeHtml(t.colors.accent)}"></span>
          <span class="swatch-dot" style="background:${escapeHtml(t.colors.canvas)}"></span>
        </div>
        <strong>${escapeHtml(t.name)}</strong>
        <div class="muted-label">${escapeHtml(t.description)}</div>
      </button>`
    )
    .join("");

  if ($("font-presets-grid")) {
    $("font-presets-grid").innerHTML = fonts
      .map(
        (f) => `
        <button type="button" class="font-card ${activeFontId === f.id ? "active" : ""}" data-font-id="${escapeHtml(f.id)}">
          <span class="font-preview-sample" style="font-family:${escapeHtml(f.font_display)}">Aa ; Pause 2027</span>
          <strong style="font-family:${escapeHtml(f.font_display)};font-size:1rem;">${escapeHtml(f.name)}</strong>
          <span class="art-chip" style="align-self:flex-start;">${escapeHtml(f.stack_label || f.name)}</span>
          <span class="muted-label" style="font-family:${escapeHtml(f.font_body)}">${escapeHtml(f.description)}</span>
        </button>`
      )
      .join("");
  }

  $("c-primary").value = studio.colors.primary || "#D95D39";
  $("c-secondary").value = studio.colors.secondary || "#2E7D6B";
  $("c-accent").value = studio.colors.accent || "#E8A838";
  $("c-canvas").value = studio.colors.canvas || "#FBF7F0";
  $("studio-title").value = studio.journal_title || "Life Pause 2027";
  $("studio-subtitle").value = studio.journal_subtitle || "";

  $("pattern-grid").innerHTML = patterns
    .map(
      (p) => `
        <button type="button" class="pattern-tile ${studio.pattern === p.id ? "active" : ""}" data-pattern-pick="${escapeHtml(p.id)}">
          <div class="pattern-swatch" data-pattern="${escapeHtml(p.id)}"></div>
          <span>${escapeHtml(p.name)}</span>
        </button>`
    )
    .join("");

  $("banner-grid").innerHTML = banners
    .map((b) => {
      let style = `background-image:url('${escapeHtml(b.url)}');`;
      if (b.url === "gradient") {
        style = "background:linear-gradient(125deg, var(--primary), var(--accent), var(--secondary));";
      } else if (b.url === "gradient-sunset") {
        style = "background:linear-gradient(130deg, #B84A27, #E8A838, #6F42C1);";
      }
      return `
        <button type="button" class="banner-tile ${studio.banner === b.url ? "active" : ""}" data-banner-pick="${escapeHtml(b.url)}">
          <div class="banner-thumb" style="${style}"></div>
          <span>${escapeHtml(b.name)}</span>
        </button>`;
    })
    .join("");

  const pillars = state.user.pillars_config || [];
  if ($("pillar-count-badge")) {
    $("pillar-count-badge").textContent = `${pillars.length} life ${pillars.length === 1 ? "theme" : "themes"} ; no limit`;
  }
  if ($("btn-add-pillar")) {
    $("btn-add-pillar").disabled = false;
    $("btn-add-pillar").title = "Add custom life theme";
  }
  if ($("new-pillar-name")) {
    $("new-pillar-name").disabled = false;
    $("new-pillar-name").placeholder = "New life theme name (e.g. Faith, Creativity, Leadership)";
  }

  $("pillar-editor-grid").innerHTML = pillars
    .map(
      (p, idx) => `
      <div class="pillar-edit-card">
        <input type="color" value="${escapeHtml(p.color)}" data-pillar-color="${idx}" aria-label="Life theme color">
        <textarea rows="1" class="auto-wrap-field" data-pillar-name="${idx}" maxlength="40" aria-label="Life theme name">${escapeHtml(p.name)}</textarea>
        <button type="button" class="btn btn-soft btn-sm" data-pillar-archive="${escapeHtml(p.id)}" ${pillars.length <= 1 ? "disabled" : ""} title="Archive life theme safely">Archive</button>
      </div>`
    )
    .join("");

  const archived = Array.isArray(studio.archived_pillars) ? studio.archived_pillars : [];
  const archSec = $("archived-pillars-section");
  const archGrid = $("archived-pillars-grid");
  if (archSec && archGrid) {
    archSec.classList.toggle("hidden", !archived.length);
    if ($("archived-pillar-count")) {
      $("archived-pillar-count").textContent = `${archived.length} archived`;
    }
    archGrid.innerHTML = archived
      .map(
        (a) => `
        <div class="archived-pillar-row">
          <div class="btn-group">
            <span class="swatch-dot" style="background:${escapeHtml(a.color || "#D95D39")}"></span>
            <strong>${escapeHtml(a.name)}</strong>
            ${a.archived_at ? `<span class="muted-label">Archived ${escapeHtml(new Date(a.archived_at).toLocaleDateString())}</span>` : ""}
          </div>
          <div class="btn-group">
            <button type="button" class="btn btn-secondary btn-sm" data-pillar-restore="${escapeHtml(a.id)}">Restore</button>
            <button type="button" class="btn btn-danger btn-sm" data-pillar-perm-delete="${escapeHtml(a.id)}" data-pillar-perm-name="${escapeHtml(a.name)}">Delete Permanently</button>
          </div>
        </div>`
      )
      .join("");
  }
  refreshAutoWrapFields($("view-studio"));
}

/* Legal Terms, Privacy Policy, and Google Sign-In */
const legalUiState = {
  doc: null,
  activeTab: "terms",
  blocking: false,
  googleConfigured: false,
  googleMode: "unconfigured",
  neonAuthBaseUrl: "",
};

async function fetchLegalDocument() {
  if (legalUiState.doc) return legalUiState.doc;
  try {
    const res = await fetch("/api/auth/legal", { credentials: "same-origin" });
    if (res.ok) {
      legalUiState.doc = await res.json();
      return legalUiState.doc;
    }
  } catch (_) {}
  return null;
}

function renderLegalModalBody() {
  const doc = legalUiState.doc;
  const hiBox = $("legal-highlights-box");
  const contentBox = $("legal-policy-content");
  if (!doc || !contentBox) return;

  if ($("legal-version-badge")) {
    $("legal-version-badge").textContent = `Policy v${doc.version} ; ${doc.effective_date}`;
  }
  if ($("legal-agree-version")) {
    $("legal-agree-version").textContent = `v${doc.version}`;
  }
  if (hiBox) {
    const bullets = (doc.highlights || []).map((b) => `<li>${escapeHtml(b)}</li>`).join("");
    hiBox.innerHTML = `<strong>Key Commitments at a Glance</strong><ul>${bullets}</ul>`;
  }

  document.querySelectorAll("#legal-policy-tabs [data-legal-tab]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.legalTab === legalUiState.activeTab);
  });

  const tabObj = (doc.tabs || []).find((t) => t.id === legalUiState.activeTab) || (doc.tabs || [])[0];
  if (!tabObj) return;
  const sectionsHtml = (tabObj.sections || [])
    .map(
      (s) => `
      <div class="legal-section-item">
        <h4>${escapeHtml(s.heading)}</h4>
        <p>${escapeHtml(s.body)}</p>
      </div>`
    )
    .join("");
  contentBox.innerHTML = `<p class="muted-label"><strong>${escapeHtml(tabObj.title)}:</strong> ${escapeHtml(tabObj.summary || "")}</p>${sectionsHtml}`;
  contentBox.scrollTop = 0;
}

async function openLegalConsentModal({ blocking = false, profile = null } = {}) {
  const modal = $("legal-consent-modal");
  if (!modal) return;
  legalUiState.blocking = Boolean(blocking);
  legalUiState.activeTab = "terms";

  if ($("legal-modal-title")) {
    $("legal-modal-title").textContent = blocking && profile && profile.full_name
      ? `Welcome, ${profile.full_name}`
      : "Privacy Policy and Terms of Service";
  }
  if ($("legal-modal-subtitle")) {
    $("legal-modal-subtitle").textContent = blocking
      ? "Please read and agree to our Terms of Service, Privacy Policy, and AI Notice before entering your journal."
      : "Clear, plain-language legal and privacy commitments for Life Pause Journal.";
  }
  if ($("legal-consent-footer")) $("legal-consent-footer").classList.toggle("hidden", !blocking);
  if ($("legal-readonly-footer")) $("legal-readonly-footer").classList.toggle("hidden", blocking);
  if ($("legal-agree-checkbox")) $("legal-agree-checkbox").checked = false;
  if ($("btn-legal-accept")) $("btn-legal-accept").disabled = true;
  if ($("legal-consent-error")) $("legal-consent-error").classList.add("hidden");

  modal.classList.remove("hidden");
  await fetchLegalDocument();
  renderLegalModalBody();
}

function closeLegalConsentModal() {
  if (legalUiState.blocking) return;
  const modal = $("legal-consent-modal");
  if (modal) modal.classList.add("hidden");
}

function renderVaultLegalStatus(profile) {
  if (!profile) return;
  const ver = profile.terms_accepted_version || profile.current_terms_version || "2027.1";
  if ($("vault-legal-status-pill")) {
    $("vault-legal-status-pill").textContent = profile.terms_accepted_version
      ? `Agreed v${profile.terms_accepted_version}`
      : "Pending Agreement";
  }
  if ($("vault-legal-status-note") && profile.terms_accepted_at) {
    const dt = new Date(profile.terms_accepted_at).toLocaleDateString(undefined, {
      year: "numeric",
      month: "short",
      day: "numeric",
    });
    const providerNote = profile.auth_provider === "google"
      ? " Signed in via Google."
      : "";
    $("vault-legal-status-note").textContent = `Agreed to Policy v${ver} on ${dt}.${providerNote}`;
  }
}

async function completeNeonGoogleSignIn(neonAuthBaseUrl, sessionVerifier) {
  const base = String(neonAuthBaseUrl || "").replace(/\/+$/, "");
  if (!base) throw new Error("Neon Auth base URL is unavailable.");

  const sessionUrl = sessionVerifier
    ? `${base}/get-session?neon_auth_session_verifier=${encodeURIComponent(sessionVerifier)}`
    : `${base}/get-session`;
  const sessRes = await fetch(sessionUrl, {
    credentials: "include",
    headers: { Accept: "application/json" },
  });
  let sessionName = "";
  if (sessRes.ok) {
    try {
      const sessData = await sessRes.json();
      sessionName = String((sessData && sessData.user && sessData.user.name) || "").trim();
    } catch (_) {}
  }

  const tokRes = await fetch(`${base}/token`, {
    credentials: "include",
    headers: { Accept: "application/json" },
  });
  if (!tokRes.ok) {
    throw new Error("Could not complete Google session verification. Please try signing in again.");
  }
  const tokData = await tokRes.json();
  const jwtToken = String((tokData && tokData.token) || "").trim();
  if (!jwtToken) {
    throw new Error("Google sign-in did not return a valid verification token.");
  }

  return api("/api/auth/google/neon-exchange", {
    method: "POST",
    body: JSON.stringify({
      token: jwtToken,
      full_name: sessionName || null,
    }),
  });
}

/* Auth and Boot */
async function bootApp() {
  const urlParams = new URLSearchParams(window.location.search);
  const authErrorParam = urlParams.get("auth_error");
  const authParam = urlParams.get("auth");
  const neonVerifier = urlParams.get("neon_auth_session_verifier");
  if (authErrorParam || authParam || neonVerifier) {
    try {
      window.history.replaceState({}, document.title, window.location.pathname);
    } catch (_) {}
  }

  try {
    state.catalog = await api(`/api/studio/catalog?on_date=${encodeURIComponent(localIsoDate())}`);
    applyFestiveSeasonOverlay(null);
  } catch (_) {}

  try {
    const gStat = await api("/api/auth/google/status");
    legalUiState.googleConfigured = Boolean(gStat && gStat.configured);
    legalUiState.googleMode = (gStat && gStat.mode) || "unconfigured";
    legalUiState.neonAuthBaseUrl = (gStat && gStat.neon_auth_base_url) || "";
  } catch (_) {}

  try {
    const demo = await api("/api/auth/demo-status");
    if (demo && demo.enabled) {
      state.demoInfo = demo;
      $("demo-creds-text").textContent = `Email: ${demo.email} ; Password: ${demo.password}`;
      $("demo-access-box").classList.remove("hidden");
    }
  } catch (_) {}

  if (authErrorParam && $("auth-error")) {
    $("auth-error").textContent = authErrorParam;
    $("auth-error").classList.remove("hidden");
  }

  if (authParam === "neon_google" && legalUiState.neonAuthBaseUrl) {
    try {
      const profile = await completeNeonGoogleSignIn(legalUiState.neonAuthBaseUrl, neonVerifier);
      onAuthenticated(profile);
      return;
    } catch (err) {
      if ($("auth-error")) {
        $("auth-error").textContent = err.message || "Google sign-in failed. Please try again.";
        $("auth-error").classList.remove("hidden");
      }
    }
  }

  try {
    const profile = await api("/api/auth/me");
    onAuthenticated(profile);
  } catch (err) {
    if (window.LPJOffline) {
      window.LPJOffline.cachePut("global", "__last_profile__", null).catch(() => {});
    }
    $("auth-screen").classList.remove("hidden");
    $("app-shell").classList.add("hidden");
    if (err && /Terms of Service|Privacy Policy/i.test(String(err.message || "")) && $("auth-reauth-notice")) {
      $("auth-reauth-notice").textContent = err.message;
      $("auth-reauth-notice").classList.remove("hidden");
    }
  }
}

let realtimeRefreshTimer = null;

async function startNeonRealtimeSync() {
  if (!window.LPJRealtime || !navigator.onLine || !state.user) return;
  try {
    const sealed = await api("/api/neon/realtime/seal", {
      method: "POST",
      body: JSON.stringify({ scope: "captures" }),
    });
    if (!sealed || !sealed.enabled || !sealed.realtime_url || !sealed.sealed_query) {
      return;
    }
    let initialized = false;
    window.LPJRealtime.connect({
      realtimeUrl: sealed.realtime_url,
      sealedQuery: sealed.sealed_query,
      refreshQuery: async () => {
        if (!state.user || !navigator.onLine) return null;
        const next = await api("/api/neon/realtime/seal", {
          method: "POST",
          body: JSON.stringify({ scope: "captures" }),
        });
        return next && next.sealed_query ? next.sealed_query : null;
      },
      onChange: (snapshot) => {
        if (snapshot.status !== "live") return;
        if (!initialized) {
          initialized = true;
          return;
        }
        clearTimeout(realtimeRefreshTimer);
        realtimeRefreshTimer = setTimeout(() => {
          if (!state.user || state.editingCaptureId) return;
          if (state.activeView === "today") loadChapter();
          else if (state.activeView === "stream") {
            if (state.streamStage === "reader") loadStreamPage(true, state.selectedCaptureId);
            else loadBookshelfSummary();
          }
        }, 350);
      },
    });
  } catch (_) {
    // Graceful fallback when running offline or without Neon Realtime enabled
  }
}

async function loadAiEngineStatus() {
  const pill = $("ai-engine-pill");
  const info = $("ai-engine-info");
  if (!pill) return;
  try {
    const status = await api("/api/journal/ai-status");
    state.aiStatus = status;
    const isGemini = status.active_provider === "gemini";
    const isGateway = status.active_provider === "neon_ai_gateway";
    pill.classList.toggle("ai-active", isGemini || isGateway);
    pill.classList.remove("hidden");
    if (isGemini) {
      pill.textContent = `${status.gemini_model} ; ${status.gemini_thinking_level} thinking`;
    } else if (isGateway) {
      pill.textContent = "Neon AI Gateway ; Local Fallback Ready";
    } else {
      pill.textContent = "Smart Local NLP";
    }
    if (info) {
      info.innerHTML = `
        <strong>Active Intelligence Engine: ${escapeHtml(isGemini ? `${status.gemini_model} (Gemini Interactions API)` : isGateway ? "Neon AI Gateway with Local Fallback" : "Local NLP Engine")}</strong>
        <div>Signal extraction uses <strong>${escapeHtml(status.gemini_thinking_level)}</strong> thinking for grounded titles, sentiment, energy impact, business leverage, and Life Theme mapping; live draft suggestions use <strong>${escapeHtml(status.gemini_suggest_thinking_level)}</strong> thinking for swift typing.</div>
        ${!status.gemini_key_configured ? '<div class="muted-label">Tip: add GEMINI_API_KEY in .env.local to activate live Gemini 4 Carbon reasoning.</div>' : ""}`;
    }
    pill.onclick = () => {
      if (info) info.classList.toggle("hidden");
    };
  } catch (_) {}
}

/* Cross-Device and Cross-Login Filter Persistence */
let persistFiltersTimer = null;

function defaultViewFilters() {
  return {
    analytics_range_mode: "preset",
    analytics_days: 3,
    analytics_start_date: null,
    analytics_end_date: null,
    stream_grouping: "timeline",
    stream_domain: "all",
    stream_modality: "all",
    stream_theme_layout: "grid",
    stream_theme_sort: "count",
    stream_entry_sort: "pinned_first",
    stream_pinned_only: false,
    biz_timeline_filter: "all",
  };
}

function collectCurrentViewFilters() {
  return {
    analytics_range_mode: state.analyticsRangeMode === "custom" ? "custom" : "preset",
    analytics_days: [1, 3, 7, 30, 90, 365].includes(Number(state.analyticsDays)) ? Number(state.analyticsDays) : 3,
    analytics_start_date: state.analyticsRangeMode === "custom" ? state.analyticsStartDate : null,
    analytics_end_date: state.analyticsRangeMode === "custom" ? state.analyticsEndDate : null,
    stream_grouping: state.streamGrouping === "pillar" ? "pillar" : "timeline",
    stream_domain: ["all", "personal", "business", "both"].includes(state.refStreamDomain) ? state.refStreamDomain : "all",
    stream_modality: ["all", "text", "voice", "photo"].includes(state.refStreamModality) ? state.refStreamModality : "all",
    stream_theme_layout: ["grid", "compact", "gallery"].includes(state.streamThemeLayout) ? state.streamThemeLayout : "grid",
    stream_theme_sort: ["count", "recent", "alpha", "custom"].includes(state.streamThemeSort) ? state.streamThemeSort : "count",
    stream_entry_sort: ["pinned_first", "newest", "oldest", "highest_value"].includes(state.streamEntrySort) ? state.streamEntrySort : "pinned_first",
    stream_pinned_only: Boolean(state.streamPinnedOnly),
    biz_timeline_filter: ["all", "win", "opportunity", "blocker"].includes(state.bizTimelineFilter) ? state.bizTimelineFilter : "all",
  };
}

function applyViewFilters(rawServerFilters) {
  const base = defaultViewFilters();
  let localFallback = {};
  if (state.user && state.user.id) {
    try {
      const rawLocal = localStorage.getItem(`lpj_view_filters_${state.user.id}`);
      if (rawLocal) localFallback = JSON.parse(rawLocal) || {};
    } catch (_) {}
  }
  // Account-synced server filters take priority across devices; local storage backs up offline edits
  const merged = Object.assign(
    {},
    base,
    localFallback,
    rawServerFilters && typeof rawServerFilters === "object" ? rawServerFilters : {}
  );

  state.analyticsRangeMode = merged.analytics_range_mode === "custom" && merged.analytics_start_date && merged.analytics_end_date ? "custom" : "preset";
  state.analyticsDays = [1, 3, 7, 30, 90, 365].includes(Number(merged.analytics_days)) ? Number(merged.analytics_days) : 3;
  state.analyticsStartDate = state.analyticsRangeMode === "custom" ? clampIsoToCurrentYear(merged.analytics_start_date) : null;
  state.analyticsEndDate = state.analyticsRangeMode === "custom" ? clampIsoToCurrentYear(merged.analytics_end_date) : null;
  state.streamGrouping = merged.stream_grouping === "pillar" ? "pillar" : "timeline";
  state.refStreamDomain = ["all", "personal", "business", "both"].includes(merged.stream_domain) ? merged.stream_domain : "all";
  state.refStreamModality = ["all", "text", "voice", "photo"].includes(merged.stream_modality) ? merged.stream_modality : "all";
  state.streamThemeLayout = ["grid", "compact", "gallery"].includes(merged.stream_theme_layout) ? merged.stream_theme_layout : "grid";
  state.streamThemeSort = ["count", "recent", "alpha", "custom"].includes(merged.stream_theme_sort) ? merged.stream_theme_sort : "count";
  state.streamEntrySort = ["pinned_first", "newest", "oldest", "highest_value"].includes(merged.stream_entry_sort) ? merged.stream_entry_sort : "pinned_first";
  state.streamPinnedOnly = Boolean(merged.stream_pinned_only);
  state.bizTimelineFilter = ["all", "win", "opportunity", "blocker"].includes(merged.biz_timeline_filter) ? merged.biz_timeline_filter : "all";

  // Sync every visible filter control in the DOM
  document.querySelectorAll("#stream-group-toggle .seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.group === state.streamGrouping);
  });
  if ($("stream-domain-filter")) $("stream-domain-filter").value = state.refStreamDomain;
  if ($("stream-modality-filter")) $("stream-modality-filter").value = state.refStreamModality;
  if ($("stream-theme-sort")) $("stream-theme-sort").value = state.streamThemeSort;
  if ($("stream-entry-sort")) $("stream-entry-sort").value = state.streamEntrySort;
  if ($("btn-stream-pinned-only")) $("btn-stream-pinned-only").classList.toggle("btn-pin-active", state.streamPinnedOnly);
  document.querySelectorAll("#stream-theme-layout .seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.slayout === state.streamThemeLayout);
  });
  document.querySelectorAll("#biz-timeline-filter .seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.bfilter === state.bizTimelineFilter);
  });
  highlightActiveWindowButtons();
}

function schedulePersistViewFilters() {
  if (!state.user || !state.user.id) return;
  const vf = collectCurrentViewFilters();
  try {
    localStorage.setItem(`lpj_view_filters_${state.user.id}`, JSON.stringify(vf));
  } catch (_) {}
  state.user.studio_config = Object.assign({}, state.user.studio_config || {}, { view_filters: vf });

  if (persistFiltersTimer) clearTimeout(persistFiltersTimer);
  persistFiltersTimer = setTimeout(async () => {
    if (!state.user) return;
    try {
      await api("/api/studio/preferences", {
        method: "PATCH",
        body: JSON.stringify({ studio_config: { view_filters: vf } }),
      });
    } catch (_) {}
  }, 450);
}

function onAuthenticated(profile) {
  state.user = profile;
  state.csrfToken = profile.csrf_token || "";

  // Enforce Legal Terms and Privacy Policy consent gate BEFORE onboarding or loading workspace data
  if (profile && profile.needs_terms_acceptance) {
    $("app-shell").classList.add("hidden");
    $("auth-screen").classList.remove("hidden");
    openLegalConsentModal({ blocking: true, profile });
    return;
  }

  legalUiState.blocking = false;
  if ($("legal-consent-modal")) $("legal-consent-modal").classList.add("hidden");
  if ($("auth-reauth-notice")) $("auth-reauth-notice").classList.add("hidden");

  if (window.LPJOffline && profile && profile.id) {
    window.LPJOffline.cachePut("global", "__last_profile__", profile);
  }
  $("auth-screen").classList.add("hidden");
  $("app-shell").classList.remove("hidden");
  $("user-greeting").textContent = profile.full_name;
  renderVaultLegalStatus(profile);
  applyViewFilters(profile.studio_config && profile.studio_config.view_filters);
  applyStudioTheme(profile.studio_config);
  populatePillarSelect();
  updateHeroDate();
  updateSyncStatusPill();
  renderPinLockStatus();
  loadChapter();
  loadPersonalAnalytics();
  loadAiEngineStatus();
  loadMySwordModules();
  if (navigator.onLine) {
    syncOfflineQueue(false);
    startNeonRealtimeSync();
    // Quietly prefetch Stream and Business into SWR cache for 0ms tab switching
    setTimeout(() => {
      if (!state.user) return;
      api("/api/journal/stream/summary").catch(() => {});
      api(`/api/analytics/business?${buildAnalyticsQuery()}`).catch(() => {});
    }, 800);
  }
}

/* Event Bindings */
function bindEvents() {
  let authMode = "login";
  document.querySelectorAll(".auth-tab").forEach((tab) => {
    tab.onclick = () => {
      authMode = tab.dataset.authMode;
      document.querySelectorAll(".auth-tab").forEach((t) => t.classList.toggle("active", t === tab));
      $("register-fields").classList.toggle("hidden", authMode !== "register");
      $("auth-submit").textContent = authMode === "register" ? "Create Account" : "Sign In";
      $("auth-error").classList.add("hidden");
    };
  });

  $("auth-form").onsubmit = async (ev) => {
    ev.preventDefault();
    $("auth-error").classList.add("hidden");
    try {
      const endpoint = authMode === "register" ? "/api/auth/register" : "/api/auth/login";
      const body = authMode === "register"
        ? {
            email: $("auth-email").value.trim(),
            full_name: $("auth-name").value.trim(),
            password: $("auth-password").value,
            timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
            business_role: $("auth-role").value.trim() || "Builder and Strategist",
          }
        : {
            email: $("auth-email").value.trim(),
            password: $("auth-password").value,
          };
      const profile = await api(endpoint, { method: "POST", body: JSON.stringify(body) });
      onAuthenticated(profile);
    } catch (err) {
      $("auth-error").textContent = err.message;
      $("auth-error").classList.remove("hidden");
    }
  };

  $("btn-demo-login").onclick = async () => {
    if (!state.demoInfo) return;
    $("auth-error").classList.add("hidden");
    $("auth-email").value = state.demoInfo.email;
    $("auth-password").value = state.demoInfo.password;
    try {
      const profile = await api("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({
          email: state.demoInfo.email,
          password: state.demoInfo.password,
        }),
      });
      onAuthenticated(profile);
    } catch (err) {
      $("auth-error").textContent = err.message;
      $("auth-error").classList.remove("hidden");
    }
  };

  if ($("btn-google-login")) {
    $("btn-google-login").onclick = async () => {
      $("auth-error").classList.add("hidden");
      if (!legalUiState.googleConfigured) {
        $("auth-error").textContent = "Google Sign-In requires either Neon Auth or GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in environment settings.";
        $("auth-error").classList.remove("hidden");
        return;
      }
      if (legalUiState.googleMode === "direct") {
        window.location.href = "/api/auth/google/start";
        return;
      }
      if (legalUiState.googleMode === "neon_auth" && legalUiState.neonAuthBaseUrl) {
        const btn = $("btn-google-login");
        btn.disabled = true;
        try {
          const callbackUrl = `${window.location.origin}/?auth=neon_google`;
          const res = await fetch(`${legalUiState.neonAuthBaseUrl}/sign-in/social`, {
            method: "POST",
            credentials: "include",
            headers: { "Content-Type": "application/json", Accept: "application/json" },
            body: JSON.stringify({
              provider: "google",
              callbackURL: callbackUrl,
              disableRedirect: true,
            }),
          });
          if (!res.ok) {
            const errTxt = await res.text().catch(() => "");
            throw new Error(errTxt || "Unable to start Google sign-in right now.");
          }
          const data = await res.json();
          if (data && data.url) {
            window.location.href = data.url;
            return;
          }
          throw new Error("Google sign-in redirect URL was not returned.");
        } catch (err) {
          $("auth-error").textContent = err.message || "Google sign-in could not be started.";
          $("auth-error").classList.remove("hidden");
          btn.disabled = false;
        }
      }
    };
  }

  if ($("btn-auth-view-legal")) {
    $("btn-auth-view-legal").onclick = () => openLegalConsentModal({ blocking: false });
  }
  if ($("btn-vault-view-legal")) {
    $("btn-vault-view-legal").onclick = () => openLegalConsentModal({ blocking: false });
  }
  if ($("btn-legal-close")) {
    $("btn-legal-close").onclick = closeLegalConsentModal;
  }
  if ($("legal-consent-modal")) {
    $("legal-consent-modal").onclick = (ev) => {
      if (ev.target === $("legal-consent-modal") && !legalUiState.blocking) {
        closeLegalConsentModal();
      }
    };
  }
  if ($("legal-policy-tabs")) {
    $("legal-policy-tabs").onclick = (ev) => {
      const btn = ev.target.closest("[data-legal-tab]");
      if (!btn) return;
      legalUiState.activeTab = btn.dataset.legalTab;
      renderLegalModalBody();
    };
  }
  if ($("legal-agree-checkbox")) {
    $("legal-agree-checkbox").onchange = () => {
      if ($("btn-legal-accept")) {
        $("btn-legal-accept").disabled = !$("legal-agree-checkbox").checked;
      }
    };
  }
  if ($("btn-legal-accept")) {
    $("btn-legal-accept").onclick = async () => {
      if (!$("legal-agree-checkbox") || !$("legal-agree-checkbox").checked) return;
      const errEl = $("legal-consent-error");
      if (errEl) errEl.classList.add("hidden");
      $("btn-legal-accept").disabled = true;
      try {
        const ver = (legalUiState.doc && legalUiState.doc.version) || (state.user && state.user.current_terms_version) || "2027.1";
        const updated = await api("/api/auth/legal/accept", {
          method: "POST",
          body: JSON.stringify({ terms_version: ver, agreed: true }),
        });
        legalUiState.blocking = false;
        if ($("legal-consent-modal")) $("legal-consent-modal").classList.add("hidden");
        toast(`Thank you; Policy v${ver} accepted.`);
        onAuthenticated(updated);
      } catch (err) {
        if (errEl) {
          errEl.textContent = err.message;
          errEl.classList.remove("hidden");
        }
        $("btn-legal-accept").disabled = false;
      }
    };
  }
  if ($("btn-legal-signout")) {
    $("btn-legal-signout").onclick = async () => {
      const uid = state.user && state.user.id;
      await api("/api/auth/logout", { method: "POST" }).catch(() => {});
      if (window.LPJOffline) {
        await window.LPJOffline.clearUserOfflineData(uid);
        await window.LPJOffline.cachePut("global", "__last_profile__", null);
      }
      state.user = null;
      state.csrfToken = "";
      legalUiState.blocking = false;
      if ($("legal-consent-modal")) $("legal-consent-modal").classList.add("hidden");
      $("app-shell").classList.add("hidden");
      $("auth-screen").classList.remove("hidden");
      toast("Signed out cleanly.");
    };
  }

  $("btn-logout").onclick = async () => {
    const uid = state.user && state.user.id;
    if (window.LPJRealtime) window.LPJRealtime.disconnect();
    await api("/api/auth/logout", { method: "POST" }).catch(() => {});
    if (window.LPJOffline) {
      await window.LPJOffline.clearUserOfflineData(uid);
      await window.LPJOffline.cachePut("global", "__last_profile__", null);
    }
    state.user = null;
    state.csrfToken = "";
    updateSyncStatusPill();
    $("app-shell").classList.add("hidden");
    $("auth-screen").classList.remove("hidden");
  };

  if ($("btn-sync-status")) {
    $("btn-sync-status").onclick = () => {
      openSyncModal();
    };
  }

  if ($("btn-sync-close")) $("btn-sync-close").onclick = closeSyncModal;
  if ($("sync-modal")) {
    $("sync-modal").onclick = (ev) => {
      if (ev.target === $("sync-modal")) closeSyncModal();
    };
  }
  if ($("btn-sync-now")) {
    $("btn-sync-now").onclick = () => {
      state.syncRetryCount = 0;
      syncOfflineQueue(true);
    };
  }
  if ($("btn-sync-clear-failed")) {
    $("btn-sync-clear-failed").onclick = async () => {
      if (!window.LPJOffline || !state.user) return;
      const items = await window.LPJOffline.queueList(state.user.id);
      const failed = items.filter((it) => Boolean(it.lastError));
      for (const it of failed) {
        await window.LPJOffline.queueDelete(it.id);
      }
      state.syncLastError = "";
      await updateSyncStatusPill();
      await loadChapter();
      toast(`Cleared ${failed.length} failed ${failed.length === 1 ? "item" : "items"}.`);
    };
  }
  if ($("sync-queue-list")) {
    $("sync-queue-list").onclick = async (ev) => {
      const retryBtn = ev.target.closest("[data-sync-item]");
      if (retryBtn) {
        const id = parseInt(retryBtn.dataset.syncItem, 10);
        if (!Number.isNaN(id)) await syncOfflineQueue(true, { onlyItemId: id });
        return;
      }
      const dropBtn = ev.target.closest("[data-drop-sync-item]");
      if (dropBtn && window.LPJOffline) {
        const id = parseInt(dropBtn.dataset.dropSyncItem, 10);
        if (!Number.isNaN(id)) {
          await window.LPJOffline.queueDelete(id);
          await updateSyncStatusPill();
          await loadChapter();
          toast("Pending item discarded.");
        }
      }
    };
  }

  window.addEventListener("online", () => {
    state.syncRetryCount = 0;
    state.syncLastError = "";
    syncOfflineQueue(true);
  });
  window.addEventListener("offline", () => {
    clearSyncRetryTimer();
    updateSyncStatusPill();
    toast("Offline mode active; entries stay visible locally and sync later.");
  });
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible" && navigator.onLine && state.user && !state.isSyncing && !state.syncNeedsAuth) {
      syncOfflineQueue(false);
    }
  });

  document.querySelectorAll(".nav-pill, .dock-btn").forEach((btn) => {
    btn.onclick = () => switchView(btn.dataset.view);
  });

  $("btn-prev-day").onclick = () => shiftDate(-1);
  $("btn-next-day").onclick = () => shiftDate(1);
  $("active-date").onchange = (ev) => {
    if (ev.target.value) {
      state.activeDate = ev.target.value;
      updateHeroDate();
      loadChapter();
    }
  };

  document.querySelectorAll("#domain-selector .seg-btn").forEach((btn) => {
    btn.onclick = () => {
      state.activeDomain = btn.dataset.domain;
      document.querySelectorAll("#domain-selector .seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
    };
  });

  $("btn-save-capture").onclick = saveCapture;
  $("btn-voice").onclick = toggleVoiceCapture;
  if ($("btn-suggest-draft")) {
    $("btn-suggest-draft").onclick = async () => {
      const text = $("capture-input").value.trim();
      if (text.length < 4) {
        toast("Write a few words first, then tap Suggest.");
        return;
      }
      const btn = $("btn-suggest-draft");
      btn.disabled = true;
      const origHtml = btn.innerHTML;
      btn.textContent = "Suggesting...";
      try {
        await fetchDraftSuggestions();
      } finally {
        btn.disabled = false;
        btn.innerHTML = origHtml;
      }
    };
  }

  /* Quick Capture: Theme Selection -> Most-Used #tags and @mentions Suggestions */
  const loadThemeTagSuggestions = async (pillarId) => {
    const bar = $("capture-suggestions");
    if (!bar || !pillarId) return;
    try {
      const data = await api(`/api/journal/theme-suggestions?pillar_id=${encodeURIComponent(pillarId)}`);
      const pMeta = getPillarMeta(pillarId);
      const chips = [];
      (data.tags || []).forEach((t) => {
        const cntNote = t.count > 0 ? ` (${t.count})` : "";
        chips.push(`<button type="button" class="suggest-chip tag-chip" data-add-tag="${escapeHtml(t.tag)}">+ #${escapeHtml(t.tag)}${escapeHtml(cntNote)}</button>`);
      });
      (data.mentions || []).forEach((m) => {
        chips.push(`<button type="button" class="suggest-chip mention-chip" data-add-mention="${escapeHtml(m.name)}">+ @${escapeHtml(m.name)} (${m.count})</button>`);
      });
      if (chips.length) {
        bar.innerHTML = `<span class="suggest-label">Most used in ${escapeHtml(pMeta.short || pMeta.name)}:</span>${chips.join("")}`;
        bar.classList.remove("hidden");
      }
    } catch (_) {}
  };
  window.loadThemeTagSuggestions = loadThemeTagSuggestions;

  if ($("pillar-hint")) {
    $("pillar-hint").onchange = () => {
      const pid = $("pillar-hint").value;
      if (pid) {
        loadThemeTagSuggestions(pid);
      } else if ($("capture-suggestions") && !$("capture-input").value.trim()) {
        $("capture-suggestions").classList.add("hidden");
      }
    };
  }

  /* Quick Capture Formatting Toolbar, Text Color, Multi-Color Highlighting, Movable Bar, and Focus Mode */
  $("capture-format-bar").onclick = (ev) => {
    const tcBtn = ev.target.closest("[data-tc]");
    if (tcBtn) {
      applyTextColor($("capture-input"), tcBtn.dataset.tc);
      return;
    }
    const hlBtn = ev.target.closest("[data-hl]");
    if (hlBtn) {
      applyHighlight($("capture-input"), hlBtn.dataset.hl);
      return;
    }
    const fmtBtn = ev.target.closest("[data-fmt]");
    if (fmtBtn) {
      applyFormat($("capture-input"), fmtBtn.dataset.fmt);
    }
  };
  if ($("capture-custom-tc")) {
    $("capture-custom-tc").onchange = (ev) => {
      applyTextColor($("capture-input"), ev.target.value);
    };
  }

  if ($("btn-float-toolbar")) {
    $("btn-float-toolbar").onclick = () => {
      const bar = $("capture-format-bar");
      if (!bar) return;
      const isFloating = bar.classList.toggle("floating-pinned");
      $("btn-float-toolbar").classList.toggle("active", isFloating);
      toast(isFloating ? "Rich toolbar floating for long writing." : "Rich toolbar docked above editor.");
    };
  }

  if ($("btn-expand-composer")) {
    $("btn-expand-composer").onclick = () => {
      const card = $("composer-card");
      if (!card) return;
      const expanded = card.classList.toggle("expanded-focus");
      $("btn-expand-composer").textContent = expanded ? "Standard" : "Focus";
      if ($("capture-input")) $("capture-input").focus();
    };
  }

  /* Header 3-Dots Overflow Menu + Today FAB Sheet Modals */
  const closeHeaderMenu = () => {
    if ($("header-overflow-menu")) $("header-overflow-menu").classList.add("hidden");
    if ($("btn-header-menu")) $("btn-header-menu").setAttribute("aria-expanded", "false");
  };

  if ($("btn-header-menu")) {
    $("btn-header-menu").onclick = (ev) => {
      ev.stopPropagation();
      const menu = $("header-overflow-menu");
      if (!menu) return;
      const opening = menu.classList.contains("hidden");
      menu.classList.toggle("hidden", !opening);
      $("btn-header-menu").setAttribute("aria-expanded", opening ? "true" : "false");
    };
  }
  document.addEventListener("click", (ev) => {
    const wrap = ev.target.closest(".header-menu-wrap");
    if (!wrap) closeHeaderMenu();
  });

  const openTodayIntelModal = () => {
    closeHeaderMenu();
    if ($("today-intel-modal")) $("today-intel-modal").classList.remove("hidden");
    loadDailyCompanionBrief();
  };
  const openPulseModal = () => {
    if ($("pulse-modal")) $("pulse-modal").classList.remove("hidden");
    refreshAutoWrapFields($("pulse-modal"));
  };
  const openOutcomesModal = () => {
    if ($("outcomes-modal")) $("outcomes-modal").classList.remove("hidden");
    refreshAutoWrapFields($("outcomes-modal"));
  };

  if ($("btn-today-insights-nav")) $("btn-today-insights-nav").onclick = openTodayIntelModal;
  if ($("menu-open-insights")) $("menu-open-insights").onclick = openTodayIntelModal;
  if ($("menu-open-sync")) {
    $("menu-open-sync").onclick = () => {
      closeHeaderMenu();
      openSyncModal();
    };
  }
  if ($("fab-daily-pulse")) $("fab-daily-pulse").onclick = openPulseModal;
  if ($("fab-top-outcomes")) $("fab-top-outcomes").onclick = openOutcomesModal;

  [
    ["today-intel-modal", "btn-today-intel-close"],
    ["pulse-modal", "btn-pulse-close"],
    ["outcomes-modal", "btn-outcomes-close"],
  ].forEach(([modalId, closeId]) => {
    if ($(closeId)) $(closeId).onclick = () => $(modalId).classList.add("hidden");
    if ($(modalId)) {
      $(modalId).onclick = (ev) => {
        if (ev.target === $(modalId)) $(modalId).classList.add("hidden");
      };
    }
  });

  $("capture-input").addEventListener("keydown", handleFormattedKeydown);
  $("capture-input").addEventListener("input", () => {
    if (!$("capture-preview").classList.contains("hidden")) {
      $("capture-preview").innerHTML = renderFormattedText($("capture-input").value);
    }
  });

  $("capture-suggestions").onclick = (ev) => {
    const tag = ev.target.dataset.addTag;
    const mention = ev.target.dataset.addMention;
    const themeId = ev.target.dataset.setTheme;
    const ta = $("capture-input");

    if (tag) {
      const cur = ta.value.trimEnd();
      ta.value = cur ? `${cur} #${tag}` : `#${tag}`;
      ta.focus();
      toast(`Added #${tag}`);
    } else if (mention) {
      const re = new RegExp(`(?<!@)\\b${mention.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`, "i");
      if (re.test(ta.value)) {
        ta.value = ta.value.replace(re, `@${mention}`);
      } else {
        const cur = ta.value.trimEnd();
        ta.value = cur ? `${cur} @${mention}` : `@${mention}`;
      }
      ta.focus();
      toast(`Tagged @${mention}`);
    } else if (themeId) {
      $("pillar-hint").value = themeId;
      toast("Life Theme selected.");
    }
  };

  $("btn-toggle-preview").onclick = () => {
    const preview = $("capture-preview");
    const input = $("capture-input");
    const showPreview = preview.classList.contains("hidden");
    if (showPreview) {
      preview.innerHTML = renderFormattedText(input.value);
      preview.classList.remove("hidden");
      input.classList.add("hidden");
      $("btn-toggle-preview").classList.add("active");
      $("btn-toggle-preview").textContent = "Write";
    } else {
      preview.classList.add("hidden");
      input.classList.remove("hidden");
      $("btn-toggle-preview").classList.remove("active");
      $("btn-toggle-preview").textContent = "Preview";
      input.focus();
    }
  };

  document.querySelectorAll("#stream-group-toggle .seg-btn").forEach((btn) => {
    btn.onclick = () => {
      state.streamGrouping = btn.dataset.group;
      document.querySelectorAll("#stream-group-toggle .seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
      renderCaptures((state.chapter && state.chapter.captures) || []);
      schedulePersistViewFilters();
    };
  });

  $("capture-photo-input").onchange = async (ev) => {
    const file = ev.target.files[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    try {
      const uploaded = await api("/api/journal/media", { method: "POST", body: fd });
      state.pendingMediaUrl = uploaded.media_url;
      state.pendingModality = "photo";
      $("capture-media-preview").classList.remove("hidden");
      $("capture-media-preview").innerHTML = `<span>Photo attached: ${escapeHtml(file.name)}</span><button type="button" id="btn-clear-media" class="btn btn-ghost btn-sm">Clear</button>`;
      $("btn-clear-media").onclick = clearPendingMedia;
      toast("Photo attached.");
    } catch (err) {
      toast(err.message);
    }
    ev.target.value = "";
  };

  ["energy", "clarity", "mood", "focus", "stress", "fulfillment"].forEach((k) => {
    $(`m-${k}`).oninput = (ev) => {
      updateSliderDescriptor(k, ev.target.value);
    };
  });

  $("btn-save-pulse").onclick = () => savePulse();

  $("btn-add-outcome").onclick = () => {
    const title = $("new-outcome-title").value.trim();
    if (!title) return;
    const list = ((state.chapter && state.chapter.top_outcomes) || []).slice();
    if (list.length >= 3) {
      toast("Keep focus sharp with up to 3 outcomes per day.");
      return;
    }
    list.push({
      id: "o-" + Date.now(),
      title,
      domain: $("new-outcome-domain").value,
      done: false,
    });
    $("new-outcome-title").value = "";
    savePulse(list);
  };

  $("outcomes-list").onclick = (ev) => {
    const delIdx = ev.target.dataset.outcomeDel;
    const togIdx = ev.target.dataset.outcomeToggle;
    const list = ((state.chapter && state.chapter.top_outcomes) || []).slice();
    if (delIdx != null) {
      list.splice(parseInt(delIdx, 10), 1);
      savePulse(list);
    } else if (togIdx != null) {
      const idx = parseInt(togIdx, 10);
      list[idx].done = !list[idx].done;
      if (list[idx].done) {
        softHaptic(14);
        celebrateSpark(ev.target);
      }
      savePulse(list);
    }
  };

  const openConfirmModal = ({ title, message, confirmLabel, onConfirm }) => {
    $("confirm-modal-title").textContent = title;
    $("confirm-modal-message").textContent = message;
    $("btn-confirm-proceed").textContent = confirmLabel || "Confirm";
    state.pendingConfirmAction = onConfirm;
    $("confirm-modal").classList.remove("hidden");
  };

  const closeConfirmModal = () => {
    state.pendingConfirmAction = null;
    $("confirm-modal").classList.add("hidden");
  };

  $("btn-confirm-cancel").onclick = closeConfirmModal;
  $("confirm-modal").onclick = (ev) => {
    if (ev.target === $("confirm-modal")) closeConfirmModal();
  };
  document.addEventListener("input", (ev) => {
    if (ev.target && ev.target.tagName === "TEXTAREA") {
      autoSizeTextarea(ev.target);
    }
  });

  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape" && !$("confirm-modal").classList.contains("hidden")) {
      closeConfirmModal();
      return;
    }
    if (ev.key === "Enter" && ev.target && ev.target.classList && ev.target.classList.contains("auto-wrap-field")) {
      ev.preventDefault();
      if (ev.target.id === "new-outcome-title") $("btn-add-outcome").click();
      else if (ev.target.id === "new-pillar-name") $("btn-add-pillar").click();
      else if (ev.target.id === "dec-title" || ev.target.id === "dec-expected") $("decision-form").requestSubmit();
    }
  });

  $("btn-confirm-proceed").onclick = async () => {
    const action = state.pendingConfirmAction;
    closeConfirmModal();
    if (typeof action === "function") {
      await action();
    }
  };

  const wireCaptureListInteractions = (containerEl, rerenderFn, reloadFn) => {
    containerEl.addEventListener("change", (ev) => {
      if (ev.target && ev.target.classList && ev.target.classList.contains("edit-custom-tc")) {
        const card = ev.target.closest("[data-edit-card]");
        const ta = card && card.querySelector(".edit-capture-textarea");
        applyTextColor(ta, ev.target.value);
      }
    });

    containerEl.addEventListener("keydown", (ev) => {
      if (ev.target.classList.contains("edit-capture-textarea")) {
        handleFormattedKeydown(ev);
      }
    });

    containerEl.onclick = async (ev) => {
      const retryPendingBtn = ev.target.closest("[data-retry-pending]");
      if (retryPendingBtn) {
        await syncOfflineQueue(true);
        return;
      }

      const discardPendingBtn = ev.target.closest("[data-discard-pending]");
      if (discardPendingBtn) {
        const qId = parseInt(discardPendingBtn.dataset.discardPending, 10);
        if (!Number.isNaN(qId) && window.LPJOffline) {
          await window.LPJOffline.queueDelete(qId);
          await updateSyncStatusPill();
          toast("Pending offline entry discarded.");
          await loadChapter();
        }
        return;
      }

      if (ev.target.closest("[data-open-scripture]")) return;

      const toggleExpandBtn = ev.target.closest("[data-toggle-expand]");
      if (toggleExpandBtn) {
        const capId = toggleExpandBtn.dataset.toggleExpand;
        state.expandedCaptures[capId] = !state.expandedCaptures[capId];
        rerenderFn();
        return;
      }

      const goStatsBtn = ev.target.closest("[data-signal-go-stats]");
      if (goStatsBtn) {
        switchView("analytics");
        setHubPanel("analytics", "balance");
        return;
      }

      const goBizBtn = ev.target.closest("[data-signal-go-biz]");
      if (goBizBtn) {
        switchView("business");
        return;
      }

      const inspectBtn = ev.target.closest("[data-inspect-signal]");
      if (inspectBtn) {
        const capId = inspectBtn.dataset.inspectCapture;
        const sigId = inspectBtn.dataset.inspectSignal;
        if (state.expandedSignalByCapture[capId] === sigId) {
          delete state.expandedSignalByCapture[capId];
        } else {
          state.expandedSignalByCapture[capId] = sigId;
          state.expandedCaptures[capId] = true;
        }
        rerenderFn();
        return;
      }

      const tagBtn = ev.target.closest("[data-filter-tag]");
      if (tagBtn) {
        const tag = tagBtn.dataset.filterTag;
        state.refStreamQuery = `#${tag}`;
        if ($("stream-search-input")) $("stream-search-input").value = `#${tag}`;
        switchView("stream");
        openThemeReader("all");
        return;
      }

      const inlineStatusBtn = ev.target.closest("[data-inline-signal-status]");
      if (inlineStatusBtn) {
        const sigId = inlineStatusBtn.dataset.inlineSignalStatus;
        const current = inlineStatusBtn.textContent.trim();
        const next = current === "active" ? "in_progress" : current === "in_progress" ? "resolved" : "active";
        try {
          await api(`/api/journal/signals/${sigId}`, {
            method: "PATCH",
            body: JSON.stringify({ status: next }),
          });
          toast(`Signal marked ${next.replace("_", " ")}.`);
          await reloadFn();
        } catch (err) {
          toast(err.message);
        }
        return;
      }

      const extractBtn = ev.target.closest("[data-extract-capture]");
      if (extractBtn) {
        const capId = extractBtn.dataset.extractCapture;
        const prevTxt = extractBtn.textContent;
        extractBtn.disabled = true;
        extractBtn.textContent = "Extracting...";
        try {
          const res = await api(`/api/journal/captures/${capId}/extract`, { method: "POST", timeoutMs: 30000 });
          const updated = res && res.capture;
          if (updated) {
            if (state.chapter && Array.isArray(state.chapter.captures)) {
              state.chapter.captures = state.chapter.captures.map((c) => (c.id === capId ? updated : c));
            }
            if (Array.isArray(state.streamEntries)) {
              state.streamEntries = state.streamEntries.map((c) => (c.id === capId ? updated : c));
            }
            rerenderFn();
          }
          softHaptic(12);
          toast((res && res.reason) || "Signals refreshed.");
        } catch (err) {
          toast(err.message);
          extractBtn.disabled = false;
          extractBtn.textContent = prevTxt;
        }
        return;
      }

      const pinBtn = ev.target.closest("[data-pin-capture]");
      if (pinBtn) {
        await togglePinCapture(pinBtn.dataset.pinCapture, pinBtn);
        return;
      }

      const jumpBtn = ev.target.closest("[data-jump-date]");
      if (jumpBtn) {
        state.activeDate = jumpBtn.dataset.jumpDate;
        updateHeroDate();
        switchView("today");
        await loadChapter();
        return;
      }

      const delBtn = ev.target.closest("[data-del-capture]");
      if (delBtn) {
        const capId = delBtn.dataset.delCapture;
        openConfirmModal({
          title: "Remove Entry",
          message: "Remove this entry from your journal? Linked signals will also be removed.",
          confirmLabel: "Remove Entry",
          onConfirm: async () => {
            // 0ms optimistic removal before awaiting DELETE
            if (state.chapter && Array.isArray(state.chapter.captures)) {
              state.chapter.captures = state.chapter.captures.filter((c) => c.id !== capId);
              renderCaptures(state.chapter.captures);
            }
            if (Array.isArray(state.streamEntries)) {
              state.streamEntries = state.streamEntries.filter((c) => c.id !== capId);
              if (state.activeView === "stream" && state.streamStage === "reader") renderStreamReader();
            }
            try {
              await api(`/api/journal/captures/${capId}`, { method: "DELETE" });
              toast("Entry removed.");
              if (state.activeView === "stream") {
                if (state.streamStage === "reader") loadStreamPage(true);
                else loadBookshelfSummary();
              }
            } catch (err) {
              toast(err.message);
              await loadChapter();
            }
          },
        });
        return;
      }

      const editBtn = ev.target.closest("[data-edit-capture]");
      if (editBtn) {
        const targetId = editBtn.dataset.editCapture;
        state.editingCaptureId = targetId;
        if (containerEl.id === "stream-detail-content") {
          state.selectedCaptureId = targetId;
          state.mobileDetailOpen = true;
          // Invalidate any in-flight stream fetch so it cannot overwrite the open edit card
          streamPageReqSeq += 1;
        }
        rerenderFn();
        requestAnimationFrame(() => {
          refreshAutoWrapFields(containerEl);
          const editTa = containerEl.querySelector(".edit-capture-textarea");
          if (editTa) {
            editTa.focus({ preventScroll: true });
            const editCard = editTa.closest("[data-edit-card]") || editTa;
            editCard.scrollIntoView({ behavior: "smooth", block: "nearest" });
          }
        });
        return;
      }

      const cancelBtn = ev.target.closest("[data-cancel-edit]");
      if (cancelBtn) {
        state.editingCaptureId = null;
        rerenderFn();
        return;
      }

      const editTcBtn = ev.target.closest("[data-edit-tc]");
      if (editTcBtn) {
        const card = editTcBtn.closest("[data-edit-card]");
        const ta = card && card.querySelector(".edit-capture-textarea");
        applyTextColor(ta, editTcBtn.dataset.editTc);
        return;
      }

      const editHlBtn = ev.target.closest("[data-edit-hl]");
      if (editHlBtn) {
        const card = editHlBtn.closest("[data-edit-card]");
        const ta = card && card.querySelector(".edit-capture-textarea");
        applyHighlight(ta, editHlBtn.dataset.editHl);
        return;
      }

      const fmtBtn = ev.target.closest("[data-edit-fmt]");
      if (fmtBtn) {
        const card = fmtBtn.closest("[data-edit-card]");
        const ta = card && card.querySelector(".edit-capture-textarea");
        applyFormat(ta, fmtBtn.dataset.editFmt);
        return;
      }

      const saveBtn = ev.target.closest("[data-save-edit]");
      if (saveBtn) {
        if (saveBtn.disabled) return;
        const saveId = saveBtn.dataset.saveEdit;
        const card = ev.target.closest("[data-edit-card]");
        if (!card) return;
        const taEl = card.querySelector(".edit-capture-textarea");
        const rawText = (taEl && taEl.value.trim()) || "";
        if (!rawText) {
          toast("Entry text cannot be empty.");
          return;
        }
        const pillarHint = (card.querySelector(".edit-capture-pillar") && card.querySelector(".edit-capture-pillar").value) || "";
        const domain = (card.querySelector(".edit-capture-domain") && card.querySelector(".edit-capture-domain").value) || "personal";
        const visibility = (card.querySelector(".edit-capture-visibility") && card.querySelector(".edit-capture-visibility").value) || "private";

        const origLabel = saveBtn.textContent;
        saveBtn.disabled = true;
        saveBtn.textContent = "Saving...";
        try {
          const updated = await api(`/api/journal/captures/${saveId}`, {
            method: "PATCH",
            body: JSON.stringify({
              raw_text: rawText,
              pillar_hint: pillarHint || null,
              domain,
              visibility,
              extraction_mode: "instant",
            }),
          });
          state.editingCaptureId = null;

          // Immediately reflect updated entry in local state so it never vanishes or errors
          if (updated && updated.id) {
            if (state.chapter && Array.isArray(state.chapter.captures)) {
              state.chapter.captures = state.chapter.captures.map((c) => (c.id === saveId ? updated : c));
            }
            if (Array.isArray(state.streamEntries)) {
              state.streamEntries = state.streamEntries.map((c) => (c.id === saveId ? updated : c));
            }
            if (containerEl.id === "stream-detail-content") {
              state.selectedCaptureId = updated.id;
            }
            const newPillar = getCapturePrimaryPillar(updated);
            let movedNote = "";
            if (containerEl.id === "stream-detail-content") {
              if (state.refStreamTheme && state.refStreamTheme !== "all" && newPillar && newPillar !== state.refStreamTheme) {
                state.refStreamTheme = newPillar;
                loadLivingThemeBrief(newPillar);
                movedNote = `Moved to ${getPillarMeta(newPillar).name}.`;
              }
              if (state.refStreamDomain && state.refStreamDomain !== "all" && updated.domain && updated.domain !== state.refStreamDomain) {
                state.refStreamDomain = "all";
                if ($("stream-domain-filter")) $("stream-domain-filter").value = "all";
                schedulePersistViewFilters();
                movedNote = movedNote ? `${movedNote} Domain filter set to All.` : "Domain filter set to All so you can keep viewing this entry.";
              }
              const activeQ = (state.refStreamQuery || "").trim().toLowerCase();
              const updatedBody = String(updated.raw_text || updated.transcript || "").toLowerCase();
              if (activeQ && !updatedBody.includes(activeQ)) {
                state.refStreamQuery = "";
                if ($("stream-search-input")) $("stream-search-input").value = "";
              }
            }
            toast(movedNote ? `Entry updated. ${movedNote}` : "Entry updated.");
          } else {
            toast("Entry updated.");
          }

          if (updated && updated._offlineQueued) {
            rerenderFn();
          } else {
            await reloadFn();
          }
        } catch (err) {
          toast(err.message || "Unable to save changes.");
          saveBtn.disabled = false;
          saveBtn.textContent = origLabel;
        }
      }
    };
  };

  wireCaptureListInteractions(
    $("captures-list"),
    () => renderCaptures((state.chapter && state.chapter.captures) || []),
    async () => {
      await loadChapter();
    }
  );

  wireCaptureListInteractions(
    $("stream-detail-content"),
    () => renderStreamReader(),
    async () => {
      await loadStreamPage(true, state.selectedCaptureId);
      await loadChapter();
    }
  );

  $("stream-bookshelf-grid").onclick = (ev) => {
    const card = ev.target.closest("[data-open-book]");
    if (!card) return;
    openThemeReader(card.dataset.openBook);
  };

  $("stream-pinned-strip").onclick = (ev) => {
    const gem = ev.target.closest("[data-open-gem]");
    if (!gem) return;
    openThemeReader(gem.dataset.gemPillar || "all", { focusCaptureId: gem.dataset.openGem });
  };

  $("btn-back-bookshelf").onclick = () => {
    state.mobileDetailOpen = false;
    state.editingCaptureId = null;
    loadBookshelfSummary();
  };

  $("btn-mobile-back-list").onclick = () => {
    state.mobileDetailOpen = false;
    updateMobileReaderSplit();
  };

  $("stream-master-list").onclick = (ev) => {
    const row = ev.target.closest("[data-select-entry]");
    if (!row) return;
    state.selectedCaptureId = row.dataset.selectEntry;
    state.editingCaptureId = null;
    state.mobileDetailOpen = true;
    renderStreamReader();
  };

  $("btn-stream-load-more").onclick = () => loadStreamPage(false, state.selectedCaptureId);

  $("btn-stream-pinned-only").onclick = () => {
    state.streamPinnedOnly = !state.streamPinnedOnly;
    $("btn-stream-pinned-only").classList.toggle("btn-pin-active", state.streamPinnedOnly);
    schedulePersistViewFilters();
    if (state.streamPinnedOnly) {
      openThemeReader(state.streamStage === "reader" ? state.refStreamTheme : "all");
    } else if (state.streamStage === "reader") {
      loadStreamPage(true);
    } else {
      loadBookshelfSummary();
    }
  };

  $("stream-domain-filter").onchange = (ev) => {
    state.refStreamDomain = ev.target.value;
    schedulePersistViewFilters();
    if (state.streamStage === "reader") loadStreamPage(true);
    else loadBookshelfSummary();
  };

  if ($("stream-modality-filter")) {
    $("stream-modality-filter").onchange = (ev) => {
      state.refStreamModality = ev.target.value;
      schedulePersistViewFilters();
      if (state.streamStage === "reader") loadStreamPage(true);
      else openThemeReader(state.refStreamTheme || "all");
    };
  }

  if ($("stream-theme-layout")) {
    $("stream-theme-layout").onclick = (ev) => {
      const btn = ev.target.closest("[data-slayout]");
      if (!btn) return;
      state.streamThemeLayout = btn.dataset.slayout;
      document.querySelectorAll("#stream-theme-layout .seg-btn").forEach((b) => {
        b.classList.toggle("active", b === btn);
      });
      schedulePersistViewFilters();
      if (state.streamSummary) renderBookshelf(state.streamSummary);
    };
  }

  if ($("stream-theme-sort")) {
    $("stream-theme-sort").onchange = (ev) => {
      state.streamThemeSort = ev.target.value;
      schedulePersistViewFilters();
      if (state.streamSummary) renderBookshelf(state.streamSummary);
    };
  }

  if ($("stream-entry-sort")) {
    $("stream-entry-sort").onchange = (ev) => {
      state.streamEntrySort = ev.target.value;
      schedulePersistViewFilters();
      if (state.streamStage === "reader") loadStreamPage(true);
    };
  }

  let streamSearchTimer = null;
  $("stream-search-input").oninput = (ev) => {
    state.refStreamQuery = ev.target.value;
    if (streamSearchTimer) clearTimeout(streamSearchTimer);
    streamSearchTimer = setTimeout(() => {
      if (state.refStreamQuery.trim()) {
        openThemeReader(state.streamStage === "reader" ? state.refStreamTheme : "all");
      } else if (state.streamStage === "reader") {
        loadStreamPage(true);
      } else {
        loadBookshelfSummary();
      }
    }, 220);
  };

  const refreshActiveAnalyticsView = () => {
    if (state.activeView === "business") loadBusinessCockpit();
    else loadPersonalAnalytics();
  };

  document.querySelectorAll("#analytics-window .seg-btn, #business-window .seg-btn").forEach((btn) => {
    btn.onclick = () => {
      state.analyticsRangeMode = "preset";
      state.analyticsDays = parseInt(btn.dataset.days, 10);
      state.analyticsStartDate = null;
      state.analyticsEndDate = null;
      highlightActiveWindowButtons();
      schedulePersistViewFilters();
      refreshActiveAnalyticsView();
    };
  });

  const applyCustomDateRange = (startEl, endEl) => {
    const s = clampIsoToCurrentYear(startEl.value);
    const e = clampIsoToCurrentYear(endEl.value);
    if (!s || !e) return;
    if (s !== startEl.value || e !== endEl.value) {
      startEl.value = s;
      endEl.value = e;
      toast(`Date ranges stay within ${currentYearBounds().year}.`);
    }
    if (s > e) {
      toast("Start date must be on or before end date.");
      return;
    }
    state.analyticsRangeMode = "custom";
    state.analyticsStartDate = s;
    state.analyticsEndDate = e;
    highlightActiveWindowButtons();
    schedulePersistViewFilters();
    refreshActiveAnalyticsView();
  };

  $("analytics-start").onchange = () => applyCustomDateRange($("analytics-start"), $("analytics-end"));
  $("analytics-end").onchange = () => applyCustomDateRange($("analytics-start"), $("analytics-end"));
  $("business-start").onchange = () => applyCustomDateRange($("business-start"), $("business-end"));
  $("business-end").onchange = () => applyCustomDateRange($("business-start"), $("business-end"));

  const runSemanticAsk = async (rawQuery) => {
    const q = (rawQuery || $("year-search-input").value || "").trim();
    if (!q) return;
    $("year-search-input").value = q;
    const out = $("year-search-results");
    out.innerHTML = '<p class="muted-label">Searching your semantic archive...</p>';
    try {
      const res = await api("/api/analytics/ask", {
        method: "POST",
        body: JSON.stringify({ query: q, limit: 8 }),
      });
      const badges = [
        res.answer_source === "gemini" ? "Gemini 4 Carbon" : "Smart Local Answer",
        res.pgvector_used ? "pgvector" : (res.embedding_source || "semantic"),
        res.pii_redacted_count ? `${res.pii_redacted_count} PII masked` : null,
      ]
        .filter(Boolean)
        .map((b) => `<span class="art-chip">${escapeHtml(b)}</span>`)
        .join("");

      const takeawaysHtml = (res.takeaways || []).length
        ? `<ul class="theme-brief-list">${res.takeaways.map((t) => `<li>${escapeHtml(t)}</li>`).join("")}</ul>`
        : "";

      const answerCard = `
        <div class="ask-answer-card">
          <div class="ask-match-head">
            <strong>Synthesized Answer</strong>
            <div class="btn-group">${badges}</div>
          </div>
          <p class="theme-brief-narrative">${escapeHtml(res.answer || "")}</p>
          ${takeawaysHtml}
        </div>`;

      const matchesHtml = (res.matches || []).length
        ? res.matches
            .map((m) => {
              const pMeta = getPillarMeta(m.pillar || "mind");
              const pct = Math.round((Number(m.similarity) || 0) * 100);
              return `
                <div class="ask-match-card">
                  <div class="ask-match-head">
                    <div class="btn-group">
                      <span class="signal-chip-dot" style="background:${escapeHtml(pMeta.color)}"></span>
                      <strong>${escapeHtml(m.entry_date)} ; ${escapeHtml(pMeta.short)} ; ${escapeHtml(m.domain)}</strong>
                      <span class="art-chip">${pct}% match</span>
                    </div>
                    <button type="button" class="btn btn-soft btn-sm" data-ask-open-day="${escapeHtml(m.entry_date)}">Open Day →</button>
                  </div>
                  <div class="muted-label">${escapeHtml(m.snippet)}</div>
                </div>`;
            })
            .join("")
        : '<p class="muted-label">No matching entries found in your archive.</p>';

      out.innerHTML = answerCard + matchesHtml;
    } catch (err) {
      out.innerHTML = `<p class="muted-label">${escapeHtml(err.message)}</p>`;
    }
  };

  $("btn-year-search").onclick = () => runSemanticAsk();
  if ($("year-search-input")) {
    $("year-search-input").addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") {
        ev.preventDefault();
        runSemanticAsk();
      }
    });
  }
  if ($("ask-starter-pills")) {
    $("ask-starter-pills").onclick = (ev) => {
      const btn = ev.target.closest("[data-ask-prompt]");
      if (btn) runSemanticAsk(btn.dataset.askPrompt);
    };
  }
  if ($("year-search-results")) {
    $("year-search-results").onclick = (ev) => {
      const openBtn = ev.target.closest("[data-ask-open-day]");
      if (!openBtn) return;
      state.activeDate = openBtn.dataset.askOpenDay;
      updateHeroDate();
      switchView("today");
      loadChapter();
    };
  }

  $("btn-copy-digest").onclick = async () => {
    try {
      await navigator.clipboard.writeText($("executive-digest").textContent);
      toast("Executive digest copied.");
    } catch (_) {
      toast("Copy unavailable in this context.");
    }
  };

  $("decision-form").onsubmit = async (ev) => {
    ev.preventDefault();
    try {
      await api("/api/journal/decisions", {
        method: "POST",
        body: JSON.stringify({
          entry_date: state.activeDate,
          domain: "business",
          title: $("dec-title").value.trim(),
          expected_outcome: $("dec-expected").value.trim() || null,
          confidence_score: parseInt($("dec-confidence").value, 10) || 7,
          review_days: parseInt($("dec-days").value, 10) || 30,
        }),
      });
      $("dec-title").value = "";
      $("dec-expected").value = "";
      toast("Decision logged.");
      loadBusinessCockpit();
    } catch (err) {
      toast(err.message);
    }
  };

  $("btn-toggle-raw-digest").onclick = () => {
    const pre = $("executive-digest");
    const showing = !pre.classList.contains("hidden");
    pre.classList.toggle("hidden", showing);
    $("btn-toggle-raw-digest").textContent = showing ? "View Plain Digest" : "Hide Plain Digest";
  };

  document.querySelectorAll("#biz-timeline-filter .seg-btn").forEach((btn) => {
    btn.onclick = () => {
      state.bizTimelineFilter = btn.dataset.bfilter;
      document.querySelectorAll("#biz-timeline-filter .seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
      schedulePersistViewFilters();
      renderBusinessTimeline();
    };
  });

  const handleSignalStatusCycle = async (ev) => {
    const id = ev.target.dataset.signalResolve;
    if (!id) return;
    const current = ev.target.textContent.trim();
    const next = current === "active" ? "in_progress" : current === "in_progress" ? "resolved" : "active";
    try {
      await api(`/api/journal/signals/${id}`, { method: "PATCH", body: JSON.stringify({ status: next }) });
      loadBusinessCockpit();
    } catch (err) {
      toast(err.message);
    }
  };

  $("biz-ideas-list").onclick = handleSignalStatusCycle;
  $("biz-wins-blockers").onclick = handleSignalStatusCycle;

  const closeDecisionModal = () => {
    state.reviewingDecisionId = null;
    $("decision-modal").classList.add("hidden");
  };

  document.querySelectorAll("#decision-score-picker .seg-btn").forEach((btn) => {
    btn.onclick = () => {
      state.reviewingDecisionScore = parseInt(btn.dataset.dscore, 10);
      document.querySelectorAll("#decision-score-picker .seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
    };
  });

  $("btn-decision-cancel").onclick = closeDecisionModal;
  $("decision-modal").onclick = (ev) => {
    if (ev.target === $("decision-modal")) closeDecisionModal();
  };

  /* 30-Second Guided AI Evening Closeout */
  const syncCloseoutPulseButtons = () => {
    document.querySelectorAll("#closeout-pulse-grid [data-closeout-metric]").forEach((group) => {
      const metric = group.dataset.closeoutMetric;
      const val = state.closeoutPulse[metric];
      group.querySelectorAll("[data-cval]").forEach((b) => {
        b.classList.toggle("active", parseInt(b.dataset.cval, 10) === val);
      });
    });
  };

  document.querySelectorAll("#closeout-pulse-grid [data-closeout-metric]").forEach((group) => {
    const metric = group.dataset.closeoutMetric;
    group.querySelectorAll("[data-cval]").forEach((btn) => {
      btn.onclick = () => {
        state.closeoutPulse[metric] = parseInt(btn.dataset.cval, 10);
        syncCloseoutPulseButtons();
      };
    });
  });

  const closeCloseoutModal = () => {
    $("closeout-modal").classList.add("hidden");
  };

  if ($("btn-closeout-cancel")) $("btn-closeout-cancel").onclick = closeCloseoutModal;
  if ($("closeout-modal")) {
    $("closeout-modal").onclick = (ev) => {
      if (ev.target === $("closeout-modal")) closeCloseoutModal();
    };
  }

  if ($("btn-evening-closeout")) {
    $("btn-evening-closeout").onclick = async () => {
      if (!state.user) return;
      const modal = $("closeout-modal");
      modal.classList.remove("hidden");
      $("closeout-summary").textContent = "Synthesizing your day through the PII Redaction Proxy...";
      $("closeout-headline").value = $("pulse-headline").value.trim();
      $("closeout-lesson").value = "";
      $("closeout-tomorrow-prompt").classList.add("hidden");

      try {
        const draft = await api(`/api/journal/chapter/${state.activeDate}/closeout-draft`, { method: "POST" });
        state.closeoutDraft = draft;
        $("closeout-summary").textContent = draft.summary || "Review and confirm your evening closeout.";
        $("closeout-headline").value = draft.headline || "";
        $("closeout-lesson").value = draft.key_lesson || "";

        const redactedNote = draft.pii_redacted_count
          ? ` ; ${draft.pii_redacted_count} PII masked`
          : "";
        $("closeout-source-pill").textContent = draft.source === "gemini"
          ? `${draft.model}${redactedNote}`
          : "Smart Local Closeout";

        const sp = draft.suggested_pulse || {};
        state.closeoutPulse = {
          mood_pm: sp.mood_pm || parseInt($("m-mood").value, 10) || 4,
          focus_pm: sp.focus_pm || parseInt($("m-focus").value, 10) || 4,
          stress_pm: sp.stress_pm || parseInt($("m-stress").value, 10) || 2,
          fulfillment_pm: sp.fulfillment_pm || parseInt($("m-fulfillment").value, 10) || 4,
        };
        syncCloseoutPulseButtons();

        const outcomes = (state.chapter && state.chapter.top_outcomes) || [];
        const completedSet = new Set(draft.completed_outcome_ids || []);
        const wrap = $("closeout-outcomes-wrap");
        const list = $("closeout-outcomes-list");
        if (outcomes.length) {
          wrap.classList.remove("hidden");
          list.innerHTML = outcomes
            .map((o) => {
              const checked = completedSet.has(o.id) || Boolean(o.done);
              const aiSuggested = completedSet.has(o.id) && !o.done;
              return `
                <div class="closeout-outcome-item">
                  <label>
                    <input type="checkbox" data-closeout-outcome="${escapeHtml(o.id)}" ${checked ? "checked" : ""}>
                    <span>${escapeHtml(o.title)}</span>
                  </label>
                  ${aiSuggested ? '<span class="art-chip">Detected today</span>' : ""}
                </div>`;
            })
            .join("");
        } else {
          wrap.classList.add("hidden");
          list.innerHTML = "";
        }

        if (draft.tomorrow_prompt) {
          $("closeout-tomorrow-prompt").innerHTML = `<strong>Tomorrow's Focus Cue:</strong> ${escapeHtml(draft.tomorrow_prompt)}`;
          $("closeout-tomorrow-prompt").classList.remove("hidden");
        }
        refreshAutoWrapFields(modal);
      } catch (err) {
        $("closeout-summary").textContent = err.message;
      }
    };
  }

  if ($("btn-closeout-apply")) {
    $("btn-closeout-apply").onclick = async () => {
      const btn = $("btn-closeout-apply");
      btn.disabled = true;
      try {
        const headline = $("closeout-headline").value.trim() || null;
        const checkedIds = new Set(
          Array.from(document.querySelectorAll("#closeout-outcomes-list input[type='checkbox']:checked")).map(
            (el) => el.dataset.closeoutOutcome
          )
        );
        const updatedOutcomes = ((state.chapter && state.chapter.top_outcomes) || []).map((o) =>
          Object.assign({}, o, { done: checkedIds.has(o.id) })
        );

        $("pulse-headline").value = headline || "";
        $("m-mood").value = state.closeoutPulse.mood_pm;
        $("m-focus").value = state.closeoutPulse.focus_pm;
        $("m-stress").value = state.closeoutPulse.stress_pm;
        $("m-fulfillment").value = state.closeoutPulse.fulfillment_pm;
        ["mood", "focus", "stress", "fulfillment"].forEach((k) => {
          const el = $(`m-${k}`);
          if (el) updateSliderDescriptor(k, el.value);
        });

        await api("/api/journal/chapter", {
          method: "PUT",
          body: JSON.stringify({
            entry_date: state.activeDate,
            sleep_hours: $("m-sleep").value ? parseFloat($("m-sleep").value) : null,
            deep_work_hours: $("m-deep").value ? parseFloat($("m-deep").value) : null,
            energy_am: parseInt($("m-energy").value, 10),
            clarity_am: parseInt($("m-clarity").value, 10),
            mood_pm: state.closeoutPulse.mood_pm,
            focus_pm: state.closeoutPulse.focus_pm,
            stress_pm: state.closeoutPulse.stress_pm,
            fulfillment_pm: state.closeoutPulse.fulfillment_pm,
            headline,
            top_outcomes: updatedOutcomes,
          }),
        });

        const lesson = $("closeout-lesson").value.trim();
        if (lesson && $("closeout-save-lesson").checked) {
          await api("/api/journal/captures", {
            method: "POST",
            body: JSON.stringify({
              entry_date: state.activeDate,
              modality: "checkin",
              raw_text: `Evening Closeout Lesson: ${lesson}`,
              domain: "personal",
              visibility: "private",
              pillar_hint: "mind",
            }),
          });
        }

        closeCloseoutModal();
        triggerCelebration($("btn-evening-closeout"));
        toast("Day closed out cleanly.");
        await loadChapter();
      } catch (err) {
        toast(err.message);
      } finally {
        btn.disabled = false;
      }
    };
  }

  $("btn-decision-save").onclick = async () => {
    const id = state.reviewingDecisionId;
    const actual = $("decision-actual-input").value.trim();
    if (!id || !actual) {
      toast("Enter the actual outcome before saving.");
      return;
    }
    try {
      await api(`/api/journal/decisions/${id}/review`, {
        method: "PATCH",
        body: JSON.stringify({ actual_outcome: actual, outcome_score: state.reviewingDecisionScore }),
      });
      closeDecisionModal();
      toast("Decision outcome scored.");
      loadBusinessCockpit();
    } catch (err) {
      toast(err.message);
    }
  };

  $("decisions-list").onclick = (ev) => {
    const id = ev.target.dataset.reviewDec;
    if (!id) return;
    openDecisionReviewModal(id, ev.target.dataset.reviewTitle || "");
  };

  /* Bento Hub Navigation for Analytics, Business, and Design Studio */
  $("analytics-hub-stage").onclick = (ev) => {
    const card = ev.target.closest("[data-open-analytics]");
    if (card) setHubPanel("analytics", card.dataset.openAnalytics);
  };
  $("analytics-sub-tabs").onclick = (ev) => {
    const btn = ev.target.closest("[data-analytics-panel]");
    if (btn) setHubPanel("analytics", btn.dataset.analyticsPanel);
  };

  $("business-bento-grid").onclick = (ev) => {
    const card = ev.target.closest("[data-open-business]");
    if (card) setHubPanel("business", card.dataset.openBusiness);
  };
  $("business-sub-tabs").onclick = (ev) => {
    const btn = ev.target.closest("[data-business-panel]");
    if (btn) setHubPanel("business", btn.dataset.businessPanel);
  };

  $("studio-hub-stage").onclick = (ev) => {
    const card = ev.target.closest("[data-open-studio]");
    if (card) setHubPanel("studio", card.dataset.openStudio);
  };
  $("studio-sub-tabs").onclick = (ev) => {
    const btn = ev.target.closest("[data-studio-panel]");
    if (btn) setHubPanel("studio", btn.dataset.studioPanel);
  };

  document.querySelectorAll("[data-hub-back]").forEach((btn) => {
    btn.onclick = () => setHubPanel(btn.dataset.hubBack, null);
  });

  if ($("hero-season-badge")) {
    $("hero-season-badge").onclick = () => {
      switchView("studio");
      setHubPanel("studio", "seasons");
    };
  }

  const updateFestiveSeasonPrefs = async (patch, toastMsg) => {
    if (!state.user) return;
    const cur = getFestiveSeasonPrefs(state.user.studio_config);
    const next = Object.assign({}, cur, patch);
    state.user.studio_config = Object.assign({}, state.user.studio_config, { festive_season: next });
    applyStudioTheme(state.user.studio_config);
    renderFestiveSeasonSettings();
    renderStudioBentoHub();
    try {
      await api("/api/studio/preferences", {
        method: "PATCH",
        body: JSON.stringify({ studio_config: state.user.studio_config }),
      });
      if (toastMsg) toast(toastMsg);
    } catch (err) {
      toast(err.message);
    }
  };

  if ($("season-master-enabled")) {
    $("season-master-enabled").onchange = () => {
      const cur = getFestiveSeasonPrefs(state.user && state.user.studio_config);
      if ($("season-master-enabled").checked) {
        const nextMode = cur.last_active_mode || "auto";
        updateFestiveSeasonPrefs({ mode: nextMode }, "Festive seasons activated.");
      } else {
        const savePrev = cur.mode === "manual" ? "manual" : "auto";
        updateFestiveSeasonPrefs({ mode: "off", last_active_mode: savePrev }, "Festive seasons disabled.");
      }
    };
  }

  if ($("season-mode-selector")) {
    $("season-mode-selector").onclick = (ev) => {
      const btn = ev.target.closest("[data-season-mode]");
      if (!btn) return;
      const mode = btn.dataset.seasonMode;
      const patch = mode === "off" ? { mode } : { mode, last_active_mode: mode };
      const label = mode === "auto" ? "Auto calendar seasons enabled." : mode === "manual" ? "Manual season mode active." : "Festive seasons disabled.";
      updateFestiveSeasonPrefs(patch, label);
    };
  }

  /* Scripture Design and Recognition Settings (Design Studio -> Scripture Design) */
  const updateScriptureSettings = async (patch, toastMsg) => {
    if (!state.user) return;
    const cur = getScriptureStyle(state.user.studio_config);
    const next = Object.assign({}, cur, patch);
    state.user.studio_config = Object.assign({}, state.user.studio_config || {}, { scripture_style: next });
    applyScriptureStyle(state.user.studio_config);
    renderStudioBentoHub();
    if (state.chapter) renderCaptures(state.chapter.captures || []);
    if (state.activeView === "stream" && state.streamStage === "reader") renderStreamReader();
    try {
      await api("/api/studio/preferences", {
        method: "PATCH",
        body: JSON.stringify({ studio_config: { scripture_style: next } }),
      });
      if (toastMsg) toast(toastMsg);
    } catch (err) {
      toast(err.message);
    }
  };

  if ($("scripture-enabled")) {
    $("scripture-enabled").onchange = () =>
      updateScriptureSettings({ enabled: $("scripture-enabled").checked }, $("scripture-enabled").checked ? "Scripture coloring enabled." : "Scripture coloring disabled.");
  }
  if ($("scripture-scope-selector")) {
    $("scripture-scope-selector").onclick = (ev) => {
      const btn = ev.target.closest("[data-scripture-scope]");
      if (!btn) return;
      updateScriptureSettings({ scope: btn.dataset.scriptureScope }, "Scripture color scope updated.");
    };
  }
  if ($("scripture-match-books")) {
    $("scripture-match-books").onchange = () =>
      updateScriptureSettings({ match_books: $("scripture-match-books").checked }, "Bible book detection updated.");
  }
  if ($("scripture-match-ranges")) {
    $("scripture-match-ranges").onchange = () =>
      updateScriptureSettings({ match_verse_ranges: $("scripture-match-ranges").checked }, "Verse range detection updated.");
  }
  if ($("scripture-match-wrapper")) {
    $("scripture-match-wrapper").onchange = () =>
      updateScriptureSettings({ match_wrapper: $("scripture-match-wrapper").checked }, "Manual marker setting updated.");
  }
  let scriptureTrigTimer = null;
  if ($("scripture-custom-triggers")) {
    $("scripture-custom-triggers").oninput = () => {
      if (!state.user) return;
      const val = $("scripture-custom-triggers").value;
      const cur = getScriptureStyle(state.user.studio_config);
      state.user.studio_config = Object.assign({}, state.user.studio_config || {}, {
        scripture_style: Object.assign({}, cur, { custom_triggers: val }),
      });
      renderScriptureLiveTester();
      if (scriptureTrigTimer) clearTimeout(scriptureTrigTimer);
      scriptureTrigTimer = setTimeout(() => {
        updateScriptureSettings({ custom_triggers: val }, "Custom scripture triggers saved.");
      }, 650);
    };
  }
  if ($("scripture-bold")) {
    $("scripture-bold").onchange = () =>
      updateScriptureSettings({ bold: $("scripture-bold").checked }, "Scripture weight saved.");
  }
  if ($("scripture-italic")) {
    $("scripture-italic").onchange = () =>
      updateScriptureSettings({ italic: $("scripture-italic").checked }, "Scripture style saved.");
  }
  if ($("scripture-soft-bg")) {
    $("scripture-soft-bg").onchange = () =>
      updateScriptureSettings({ soft_bg: $("scripture-soft-bg").checked }, "Scripture backdrop preference saved.");
  }
  if ($("scripture-color")) {
    $("scripture-color").oninput = () =>
      applyScriptureStyle(Object.assign({}, state.user && state.user.studio_config, { scripture_style: Object.assign({}, getScriptureStyle(state.user && state.user.studio_config), { color: $("scripture-color").value }) }));
    $("scripture-color").onchange = () =>
      updateScriptureSettings({ color: $("scripture-color").value }, "Scripture color saved.");
  }
  document.querySelectorAll("[data-scripture-preset]").forEach((btn) => {
    btn.onclick = () => {
      const col = btn.dataset.scripturePreset;
      if ($("scripture-color")) $("scripture-color").value = col;
      updateScriptureSettings({ color: col, enabled: true }, "Scripture color updated.");
    };
  });
  if ($("scripture-default-version")) {
    $("scripture-default-version").onchange = () =>
      updateScriptureSettings({ default_version: $("scripture-default-version").value }, `Default Bible version set to ${$("scripture-default-version").value}.`);
  }
  if ($("scripture-test-input")) {
    $("scripture-test-input").oninput = renderScriptureLiveTester;
  }

  /* Tap-to-Read Multi-Version Scripture Reader Modal Events */
  document.addEventListener("click", (ev) => {
    const scrTap = ev.target.closest("[data-open-scripture]");
    if (scrTap) {
      ev.stopPropagation();
      openScriptureModal(scrTap.dataset.openScripture);
      return;
    }
    const verBtn = ev.target.closest("[data-scripture-ver]");
    if (verBtn && $("scripture-modal") && !$("scripture-modal").classList.contains("hidden")) {
      scriptureReaderState.version = verBtn.dataset.scriptureVer;
      setScriptureModalTab("verses");
      fetchAndRenderScriptureReader();
      return;
    }
    const tabBtn = ev.target.closest("[data-scripture-tab]");
    if (tabBtn && $("scripture-modal") && !$("scripture-modal").classList.contains("hidden")) {
      setScriptureModalTab(tabBtn.dataset.scriptureTab);
      return;
    }
    const dictModBtn = ev.target.closest("[data-dict-mod]");
    if (dictModBtn && $("scripture-modal") && !$("scripture-modal").classList.contains("hidden")) {
      scriptureReaderState.selectedDict = dictModBtn.dataset.dictMod;
      renderScriptureDictPills();
      if (scriptureReaderState.dictQuery) searchScriptureDictionary(scriptureReaderState.dictQuery);
      return;
    }
    const lookupDictBtn = ev.target.closest("[data-lookup-dict]");
    if (lookupDictBtn && $("scripture-modal") && !$("scripture-modal").classList.contains("hidden")) {
      const term = lookupDictBtn.dataset.lookupDict;
      setScriptureModalTab("dictionary");
      searchScriptureDictionary(term);
      return;
    }
    const copyDictBtn = ev.target.closest("[data-copy-dict]");
    if (copyDictBtn) {
      const item = scriptureReaderState.lastDictEntries[parseInt(copyDictBtn.dataset.copyDict, 10)];
      if (item && item.text) {
        navigator.clipboard.writeText(`${item.word} (${item.module_code}): ${item.text}`).then(
          () => toast("Dictionary entry copied."),
          () => toast("Unable to access clipboard.")
        );
      }
      return;
    }
    const insertDictBtn = ev.target.closest("[data-insert-dict]");
    if (insertDictBtn) {
      const item = scriptureReaderState.lastDictEntries[parseInt(insertDictBtn.dataset.insertDict, 10)];
      if (item && item.text) {
        const snippet = `**${item.word}** (${item.module_code}): ${item.text.slice(0, 320)}`;
        const targetTa = document.querySelector(".edit-capture-textarea") || $("capture-input");
        if (targetTa) {
          const cur = targetTa.value.trimEnd();
          targetTa.value = cur ? `${cur}\n${snippet}` : snippet;
          targetTa.dispatchEvent(new Event("input"));
          closeScriptureModal();
          targetTa.focus();
          toast(`Inserted ${item.word} study note.`);
        }
      }
      return;
    }
    const goStudioScr = ev.target.closest("[data-go-studio-scripture]");
    if (goStudioScr) {
      closeScriptureModal();
      switchView("studio");
      setHubPanel("studio", "scripture");
      loadMySwordModules();
      return;
    }
    const openDictMod = ev.target.closest("[data-open-dict-mod]");
    if (openDictMod) {
      scriptureReaderState.selectedDict = openDictMod.dataset.openDictMod;
      openScriptureModal(scriptureReaderState.ref || "", "dictionary");
      return;
    }
    const dlOffBtn = ev.target.closest("[data-dl-offline-mod]");
    if (dlOffBtn && state.user && window.LPJOfflineBible) {
      const mid = dlOffBtn.dataset.dlOfflineMod;
      const modMeta = (scriptureReaderState.modules || []).find((m) => m.id === mid);
      if (!modMeta) return;
      const origTxt = dlOffBtn.textContent;
      dlOffBtn.disabled = true;
      dlOffBtn.textContent = "Downloading...";
      window.LPJOfflineBible
        .downloadModule(state.user.id, modMeta)
        .then(async (res) => {
          await refreshDeviceOfflineModules();
          toast(`${modMeta.code} (${formatSizeMb(res.sizeKb)}) saved on this device for airplane-mode use.`);
        })
        .catch((err) => {
          toast(err.message || "Offline download failed.");
          dlOffBtn.disabled = false;
          dlOffBtn.textContent = origTxt;
        });
      return;
    }
    const rmOffBtn = ev.target.closest("[data-rm-offline-mod]");
    if (rmOffBtn && state.user && window.LPJOfflineBible) {
      const mid = rmOffBtn.dataset.rmOfflineMod;
      window.LPJOfflineBible
        .removeOfflineModule(state.user.id, mid)
        .then(async () => {
          await refreshDeviceOfflineModules();
          toast("Removed offline copy from this device (cloud module remains intact).");
        })
        .catch((err) => toast(err.message));
      return;
    }
    const delMySwordBtn = ev.target.closest("[data-del-mysword]");
    if (delMySwordBtn) {
      const mid = delMySwordBtn.dataset.delMysword;
      if (!window.confirm("Remove this private MySword module from your account?")) return;
      api(`/api/journal/scripture/modules/${encodeURIComponent(mid)}`, { method: "DELETE" })
        .then(async (res) => {
          if (window.LPJOfflineBible && state.user) {
            await window.LPJOfflineBible.removeOfflineModule(state.user.id, mid).catch(() => {});
          }
          applyMySwordModulesPayload(res);
          await refreshDeviceOfflineModules();
          if (window.LPJOffline && state.user) {
            window.LPJOffline.cachePut(state.user.id, "/api/journal/scripture/modules", res).catch(() => {});
          }
          toast("MySword module removed.");
        })
        .catch((err) => toast(err.message));
      return;
    }
  });
  if ($("scripture-dict-form")) {
    $("scripture-dict-form").onsubmit = (ev) => {
      ev.preventDefault();
      const val = ($("scripture-dict-input") && $("scripture-dict-input").value.trim()) || "";
      searchScriptureDictionary(val);
    };
  }
  if ($("btn-mysword-refresh")) {
    $("btn-mysword-refresh").onclick = () => loadMySwordModules(true, true);
  }
  if ($("btn-precache-journal-verses")) {
    $("btn-precache-journal-verses").onclick = async () => {
      if (!state.user || !navigator.onLine) {
        toast("Connect online once to cache your journal scriptures for offline reading.");
        return;
      }
      const btn = $("btn-precache-journal-verses");
      const orig = btn.textContent;
      btn.disabled = true;
      btn.textContent = "Caching verses...";
      try {
        const streamData = await api("/api/journal/stream?limit=100&offset=0");
        const caps = (streamData && streamData.captures) || [];
        const cfg = getScriptureStyle(state.user && state.user.studio_config);
        const ver = cfg.default_version || "BSB";
        const uniqueRefs = [];
        for (const cap of caps) {
          let runningBook = "";
          for (const line of String(cap.raw_text || "").split(/\r?\n/)) {
            const scan = annotateScriptureCitations(escapeHtml(line), runningBook, cfg, { innerOnly: true });
            runningBook = scan.lastBook;
            for (const c of scan.citations) {
              if (!/^\d{1,3}:\d{1,3}/.test(c) && !uniqueRefs.includes(c) && uniqueRefs.length < 40) {
                uniqueRefs.push(c);
              }
            }
          }
        }
        if (!uniqueRefs.length) {
          toast("No scripture references found in your journal entries yet.");
        } else {
          let cached = 0;
          for (const ref of uniqueRefs) {
            try {
              await api(`/api/journal/scripture?ref=${encodeURIComponent(ref)}&version=${encodeURIComponent(ver)}`);
              cached += 1;
            } catch (_) {}
          }
          toast(`Cached ${cached} journal scripture passage(s) in ${ver} for offline reading.`);
        }
      } catch (err) {
        toast(err.message);
      } finally {
        btn.disabled = false;
        btn.textContent = orig;
      }
    };
  }
  if ($("btn-scripture-close")) $("btn-scripture-close").onclick = closeScriptureModal;
  if ($("scripture-modal")) {
    $("scripture-modal").onclick = (ev) => {
      if (ev.target === $("scripture-modal")) closeScriptureModal();
    };
  }
  if ($("scripture-lookup-form")) {
    $("scripture-lookup-form").onsubmit = (ev) => {
      ev.preventDefault();
      const val = ($("scripture-ref-input") && $("scripture-ref-input").value.trim()) || "";
      if (!val) return;
      scriptureReaderState.ref = val;
      fetchAndRenderScriptureReader();
    };
  }
  if ($("btn-scripture-compare")) {
    $("btn-scripture-compare").onclick = () => {
      scriptureReaderState.compareOn = !scriptureReaderState.compareOn;
      fetchAndRenderScriptureReader();
    };
  }
  if ($("scripture-compare-select")) {
    $("scripture-compare-select").onchange = () => {
      scriptureReaderState.compareVersion = $("scripture-compare-select").value;
      fetchAndRenderScriptureReader();
    };
  }
  if ($("btn-scripture-copy")) {
    $("btn-scripture-copy").onclick = async () => {
      const p = scriptureReaderState.lastPrimary;
      const src = (p && p.available_inline && p.text) ? p : (p && p.fallback_passage);
      if (!src || !src.text) {
        toast("Open on Bible Gateway to copy licensed text.");
        return;
      }
      const formatted = `${src.reference} (${src.version}): ${src.text}`;
      try {
        await navigator.clipboard.writeText(formatted);
        toast("Scripture copied to clipboard.");
      } catch (_) {
        toast("Unable to access clipboard.");
      }
    };
  }
  if ($("btn-scripture-insert")) {
    $("btn-scripture-insert").onclick = () => {
      const p = scriptureReaderState.lastPrimary;
      const src = (p && p.available_inline && p.text) ? p : (p && p.fallback_passage);
      if (!src || !src.text) {
        toast("Switch to an inline version (such as BSB or KJV) to insert text.");
        return;
      }
      const snippet = `[[${src.reference} (${src.version}) "${src.text}"]]`;
      const activeEditTa = document.querySelector(".edit-capture-textarea");
      const targetTa = activeEditTa || $("capture-input");
      if (targetTa) {
        const cur = targetTa.value.trimEnd();
        targetTa.value = cur ? `${cur}\n${snippet}` : snippet;
        targetTa.dispatchEvent(new Event("input"));
        closeScriptureModal();
        targetTa.focus();
        toast(`Inserted ${src.reference} (${src.version}).`);
      }
    };
  }

  if ($("season-apply-colors")) {
    $("season-apply-colors").onchange = () =>
      updateFestiveSeasonPrefs({ apply_colors: $("season-apply-colors").checked }, "Season color preference saved.");
  }
  if ($("season-show-decorations")) {
    $("season-show-decorations").onchange = () =>
      updateFestiveSeasonPrefs({ show_decorations: $("season-show-decorations").checked }, "Season decoration preference saved.");
  }
  if ($("season-show-prompt")) {
    $("season-show-prompt").onchange = () =>
      updateFestiveSeasonPrefs({ show_prompt: $("season-show-prompt").checked }, "Seasonal prompt preference saved.");
  }

  if ($("season-presets-grid")) {
    $("season-presets-grid").onclick = (ev) => {
      const toggleBtn = ev.target.closest("[data-season-toggle-active]");
      if (toggleBtn) {
        const sid = toggleBtn.dataset.seasonToggleActive;
        const cur = getFestiveSeasonPrefs(state.user && state.user.studio_config);
        const disabled = new Set(cur.disabled_seasons || []);
        let msg = "";
        if (disabled.has(sid)) {
          disabled.delete(sid);
          msg = "Season activated.";
        } else {
          disabled.add(sid);
          msg = "Season disabled.";
        }
        updateFestiveSeasonPrefs({ disabled_seasons: Array.from(disabled) }, msg);
        return;
      }
      const editBtn = ev.target.closest("[data-season-edit]");
      if (editBtn) {
        const sid = editBtn.dataset.seasonEdit;
        const found = getMergedFestiveSeasons(state.user && state.user.studio_config).find((s) => s.id === sid);
        if (found) openSeasonEditor(found);
        return;
      }
      const applyBtn = ev.target.closest("[data-season-apply]");
      if (applyBtn) {
        const sid = applyBtn.dataset.seasonApply;
        const cur = getFestiveSeasonPrefs(state.user && state.user.studio_config);
        if ((cur.disabled_seasons || []).includes(sid)) {
          toast("Activate this season first before applying it.");
          return;
        }
        updateFestiveSeasonPrefs({ mode: "manual", last_active_mode: "manual", manual_season_id: sid }, "Seasonal look applied.");
        return;
      }
      const card = ev.target.closest("[data-season-card]");
      if (card) {
        const sid = card.dataset.seasonCard;
        const cur = getFestiveSeasonPrefs(state.user && state.user.studio_config);
        if ((cur.disabled_seasons || []).includes(sid)) {
          toast("Activate this season first before applying it.");
          return;
        }
        updateFestiveSeasonPrefs({ mode: "manual", last_active_mode: "manual", manual_season_id: sid }, "Seasonal look applied.");
      }
    };
  }

  if ($("btn-add-season")) {
    $("btn-add-season").onclick = () => openSeasonEditor(null);
  }
  if ($("btn-season-cancel")) {
    $("btn-season-cancel").onclick = closeSeasonEditor;
  }

  if ($("btn-season-guide")) {
    $("btn-season-guide").onclick = async () => {
      const nameVal = ($("se-name") && $("se-name").value.trim()) || "";
      if (!nameVal) {
        toast("Enter a festive season name first (e.g. Ascension Day or Watchnight).");
        if ($("se-name")) $("se-name").focus();
        return;
      }
      const btn = $("btn-season-guide");
      const origLabel = btn.textContent;
      btn.disabled = true;
      btn.textContent = "Guiding...";
      try {
        const notesVal = ($("se-notes") && $("se-notes").value.trim()) || "";
        const guide = await api("/api/studio/seasons/guide", {
          method: "POST",
          body: JSON.stringify({ name: nameVal, notes: notesVal }),
        });
        if ($("se-short-label") && guide.short_label) $("se-short-label").value = guide.short_label;
        if (guide.colors) {
          if ($("se-primary") && guide.colors.primary) $("se-primary").value = guide.colors.primary;
          if ($("se-secondary") && guide.colors.secondary) $("se-secondary").value = guide.colors.secondary;
          if ($("se-accent") && guide.colors.accent) $("se-accent").value = guide.colors.accent;
        }
        if ($("se-motif") && guide.motif) $("se-motif").value = guide.motif;
        if ($("se-description") && guide.description) $("se-description").value = guide.description;
        if ($("se-celebration-guide") && guide.celebration_guide) $("se-celebration-guide").value = guide.celebration_guide;
        if ($("se-prompt") && guide.reflection_prompt) $("se-prompt").value = guide.reflection_prompt;
        if ($("se-start-mmdd") && guide.suggested_start_mmdd && !$("se-start-mmdd").value.trim()) {
          $("se-start-mmdd").value = guide.suggested_start_mmdd;
        }
        if ($("se-end-mmdd") && guide.suggested_end_mmdd && !$("se-end-mmdd").value.trim()) {
          $("se-end-mmdd").value = guide.suggested_end_mmdd;
        }
        editingSeasonMeta.colorMeaning = guide.color_meaning || "";
        if ($("se-color-meaning-box") && $("se-color-meaning-text")) {
          if (editingSeasonMeta.colorMeaning) {
            $("se-color-meaning-text").textContent = editingSeasonMeta.colorMeaning;
            $("se-color-meaning-box").classList.remove("hidden");
          }
        }
        autoResizeAllFields();
        const via = String(guide.source || "").startsWith("gemini:") ? "AI guidance applied." : "Seasonal knowledge guide applied.";
        toast(via);
      } catch (err) {
        toast(err.message);
      } finally {
        btn.disabled = false;
        btn.textContent = origLabel;
      }
    };
  }

  if ($("btn-season-save")) {
    $("btn-season-save").onclick = async () => {
      if (!state.user) return;
      const nameVal = ($("se-name") && $("se-name").value.trim()) || "";
      if (!nameVal) {
        toast("Enter a season name before saving.");
        return;
      }
      const startMmdd = ($("se-start-mmdd") && $("se-start-mmdd").value.trim()) || "";
      const endMmdd = ($("se-end-mmdd") && $("se-end-mmdd").value.trim()) || "";
      const mmddRe = /^(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$/;
      if ((startMmdd && !mmddRe.test(startMmdd)) || (endMmdd && !mmddRe.test(endMmdd))) {
        toast("Use MM-DD format for optional Auto dates (for example 12-31 and 01-05).");
        return;
      }

      const primary = ($("se-primary") && $("se-primary").value) || "#1E3A6D";
      const secondary = ($("se-secondary") && $("se-secondary").value) || "#2A9D8F";
      const accent = ($("se-accent") && $("se-accent").value) || "#E0B44C";
      const record = {
        name: nameVal,
        short_label: (($("se-short-label") && $("se-short-label").value.trim()) || nameVal).slice(0, 32),
        motif: ($("se-motif") && $("se-motif").value) || "christmas-star",
        description: ($("se-description") && $("se-description").value.trim()) || "",
        color_meaning: editingSeasonMeta.colorMeaning || "",
        celebration_guide: ($("se-celebration-guide") && $("se-celebration-guide").value.trim()) || "",
        reflection_prompt: ($("se-prompt") && $("se-prompt").value.trim()) || "",
        colors: {
          primary,
          secondary,
          accent,
          tint: hexToSeasonTint(primary),
        },
        start_mmdd: startMmdd,
        end_mmdd: endMmdd,
      };

      const cur = getFestiveSeasonPrefs(state.user.studio_config);
      let targetId = editingSeasonMeta.id;

      if (editingSeasonMeta.isBuiltin && targetId) {
        const nextOverrides = Object.assign({}, cur.season_overrides);
        nextOverrides[targetId] = Object.assign({ id: targetId }, record);
        await updateFestiveSeasonPrefs(
          { season_overrides: nextOverrides, mode: "manual", manual_season_id: targetId },
          `Updated "${nameVal}".`
        );
      } else {
        const nextCustom = (cur.custom_seasons || []).slice();
        if (targetId) {
          const idx = nextCustom.findIndex((s) => s.id === targetId);
          if (idx >= 0) nextCustom[idx] = Object.assign({ id: targetId, is_builtin: false }, record);
          else nextCustom.push(Object.assign({ id: targetId, is_builtin: false }, record));
        } else {
          const slug = nameVal.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "").slice(0, 26) || "season";
          targetId = `custom_${slug}_${Date.now().toString(36).slice(-4)}`;
          nextCustom.push(Object.assign({ id: targetId, is_builtin: false }, record));
        }
        await updateFestiveSeasonPrefs(
          { custom_seasons: nextCustom, mode: "manual", manual_season_id: targetId },
          `Saved "${nameVal}" and applied it.`
        );
      }
      closeSeasonEditor();
    };
  }

  if ($("btn-season-reset")) {
    $("btn-season-reset").onclick = async () => {
      if (!state.user || !editingSeasonMeta.isBuiltin || !editingSeasonMeta.id) return;
      const cur = getFestiveSeasonPrefs(state.user.studio_config);
      const nextOverrides = Object.assign({}, cur.season_overrides);
      delete nextOverrides[editingSeasonMeta.id];
      await updateFestiveSeasonPrefs({ season_overrides: nextOverrides }, "Built-in season restored to default.");
      closeSeasonEditor();
    };
  }

  if ($("btn-season-delete")) {
    $("btn-season-delete").onclick = () => {
      if (!state.user || editingSeasonMeta.isBuiltin || !editingSeasonMeta.id) return;
      const targetId = editingSeasonMeta.id;
      const nameVal = ($("se-name") && $("se-name").value.trim()) || "this custom season";
      openConfirmModal({
        title: "Remove Custom Season",
        message: `Remove "${nameVal}" from your Festive Seasons? You can always add it again later.`,
        confirmLabel: "Remove Season",
        onConfirm: async () => {
          const cur = getFestiveSeasonPrefs(state.user.studio_config);
          const nextCustom = (cur.custom_seasons || []).filter((s) => s.id !== targetId);
          const patch = { custom_seasons: nextCustom };
          if (cur.manual_season_id === targetId) {
            patch.mode = "auto";
            patch.manual_season_id = "christmas";
          }
          await updateFestiveSeasonPrefs(patch, `Removed "${nameVal}".`);
          closeSeasonEditor();
        },
      });
    };
  }

  if ($("font-presets-grid")) {
    $("font-presets-grid").onclick = (ev) => {
      const card = ev.target.closest("[data-font-id]");
      if (!card || !state.catalog) return;
      const chosen = (state.catalog.themes.fonts || []).find((f) => f.id === card.dataset.fontId);
      if (!chosen) return;
      state.user.studio_config.font_id = chosen.id;
      state.user.studio_config.font_display = chosen.font_display;
      state.user.studio_config.font_body = chosen.font_body;
      applyStudioTheme(state.user.studio_config);
      renderDesignStudio();
      toast(`Typography preview: ${chosen.name}.`);
    };
  }

  /* Design Studio Live Interactions */
  $("theme-presets-grid").onclick = (ev) => {
    const card = ev.target.closest("[data-preset-id]");
    if (!card || !state.catalog) return;
    const preset = state.catalog.themes.themes.find((t) => t.id === card.dataset.presetId);
    if (!preset) return;
    state.user.studio_config = Object.assign({}, state.user.studio_config, {
      theme_id: preset.id,
      mode: preset.mode,
      colors: Object.assign({}, preset.colors),
      pattern: preset.pattern,
      banner: preset.banner,
    });
    applyStudioTheme(state.user.studio_config);
    renderDesignStudio();
  };

  [["c-primary", "primary"], ["c-secondary", "secondary"], ["c-accent", "accent"], ["c-canvas", "canvas"]].forEach(([id, key]) => {
    $(id).oninput = (ev) => {
      state.user.studio_config.colors[key] = ev.target.value;
      applyStudioTheme(state.user.studio_config);
    };
  });

  $("studio-title").oninput = (ev) => {
    state.user.studio_config.journal_title = ev.target.value;
    applyStudioTheme(state.user.studio_config);
  };
  $("studio-subtitle").oninput = (ev) => {
    state.user.studio_config.journal_subtitle = ev.target.value;
    applyStudioTheme(state.user.studio_config);
  };

  $("pattern-grid").onclick = (ev) => {
    const tile = ev.target.closest("[data-pattern-pick]");
    if (!tile) return;
    state.user.studio_config.pattern = tile.dataset.patternPick;
    applyStudioTheme(state.user.studio_config);
    renderDesignStudio();
  };

  $("banner-grid").onclick = (ev) => {
    const tile = ev.target.closest("[data-banner-pick]");
    if (!tile) return;
    state.user.studio_config.banner = tile.dataset.bannerPick;
    applyStudioTheme(state.user.studio_config);
    renderDesignStudio();
  };

  $("studio-banner-upload").onchange = async (ev) => {
    const file = ev.target.files[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    try {
      const res = await api("/api/studio/banner-upload", { method: "POST", body: fd });
      state.user.studio_config.banner = res.banner_url;
      applyStudioTheme(state.user.studio_config);
      renderDesignStudio();
      toast("Custom cover art applied.");
    } catch (err) {
      toast(err.message);
    }
    ev.target.value = "";
  };

  const persistPillarsNow = async (nextPillars, message) => {
    try {
      const saved = await api("/api/studio/preferences", {
        method: "PATCH",
        body: JSON.stringify({ pillars_config: nextPillars }),
      });
      state.user.pillars_config = saved.pillars_config;
      populatePillarSelect();
      renderDesignStudio();
      toast(message);
    } catch (err) {
      toast(err.message);
    }
  };

  $("pillar-editor-grid").oninput = (ev) => {
    const cIdx = ev.target.dataset.pillarColor;
    const nIdx = ev.target.dataset.pillarName;
    if (cIdx != null) state.user.pillars_config[parseInt(cIdx, 10)].color = ev.target.value;
    if (nIdx != null) {
      const idx = parseInt(nIdx, 10);
      state.user.pillars_config[idx].name = ev.target.value;
      state.user.pillars_config[idx].short = ev.target.value.trim().split(" ")[0] || ev.target.value;
    }
  };

  let pendingPermDeleteTheme = null;
  const openSecureDeleteThemeModal = (pillarId, pillarName) => {
    pendingPermDeleteTheme = { id: pillarId, name: pillarName };
    if ($("secure-del-title")) $("secure-del-title").textContent = `Delete "${pillarName}" Permanently`;
    if ($("secure-del-name-input")) $("secure-del-name-input").value = "";
    if ($("secure-del-password-input")) $("secure-del-password-input").value = "";
    if ($("secure-del-error")) $("secure-del-error").classList.add("hidden");
    if ($("secure-delete-theme-modal")) $("secure-delete-theme-modal").classList.remove("hidden");
  };
  const closeSecureDeleteThemeModal = () => {
    pendingPermDeleteTheme = null;
    if ($("secure-delete-theme-modal")) $("secure-delete-theme-modal").classList.add("hidden");
  };
  if ($("btn-secure-del-cancel")) $("btn-secure-del-cancel").onclick = closeSecureDeleteThemeModal;
  if ($("secure-delete-theme-modal")) {
    $("secure-delete-theme-modal").onclick = (ev) => {
      if (ev.target === $("secure-delete-theme-modal")) closeSecureDeleteThemeModal();
    };
  }
  if ($("btn-secure-del-confirm")) {
    $("btn-secure-del-confirm").onclick = async () => {
      if (!pendingPermDeleteTheme) return;
      const typedName = ($("secure-del-name-input") && $("secure-del-name-input").value.trim()) || "";
      const pwd = ($("secure-del-password-input") && $("secure-del-password-input").value) || "";
      if (!typedName) {
        if ($("secure-del-error")) {
          $("secure-del-error").textContent = `Type "${pendingPermDeleteTheme.name}" to confirm permanent deletion.`;
          $("secure-del-error").classList.remove("hidden");
        }
        return;
      }
      try {
        const res = await api("/api/studio/themes/permanent-delete", {
          method: "POST",
          body: JSON.stringify({
            pillar_id: pendingPermDeleteTheme.id,
            confirm_name: typedName,
            password: pwd || null,
          }),
        });
        state.user.pillars_config = res.pillars_config;
        state.user.studio_config = res.studio_config;
        populatePillarSelect();
        renderDesignStudio();
        toast(`Permanently deleted "${pendingPermDeleteTheme.name}".`);
        closeSecureDeleteThemeModal();
      } catch (err) {
        if ($("secure-del-error")) {
          $("secure-del-error").textContent = err.message;
          $("secure-del-error").classList.remove("hidden");
        }
      }
    };
  }

  $("pillar-editor-grid").onclick = (ev) => {
    const archiveBtn = ev.target.closest("[data-pillar-archive]");
    if (!archiveBtn) return;
    const pid = archiveBtn.dataset.pillarArchive;
    const list = (state.user.pillars_config || []).slice();
    if (list.length <= 1) {
      toast("Keep at least 1 active life theme.");
      return;
    }
    const target = list.find((p) => p.id === pid);
    if (!target) return;
    openConfirmModal({
      title: "Archive Life Theme",
      message: `Archive "${target.name}"? All existing journal entries stay safe; you can restore this theme anytime or delete it permanently later.`,
      confirmLabel: "Archive Theme",
      onConfirm: async () => {
        try {
          const res = await api("/api/studio/themes/archive", {
            method: "POST",
            body: JSON.stringify({ pillar_id: pid }),
          });
          state.user.pillars_config = res.pillars_config;
          state.user.studio_config = res.studio_config;
          populatePillarSelect();
          renderDesignStudio();
          toast(`Archived "${target.name}".`);
        } catch (err) {
          toast(err.message);
        }
      },
    });
  };

  if ($("archived-pillars-grid")) {
    $("archived-pillars-grid").onclick = async (ev) => {
      const restoreBtn = ev.target.closest("[data-pillar-restore]");
      if (restoreBtn) {
        const pid = restoreBtn.dataset.pillarRestore;
        try {
          const res = await api("/api/studio/themes/restore", {
            method: "POST",
            body: JSON.stringify({ pillar_id: pid }),
          });
          state.user.pillars_config = res.pillars_config;
          state.user.studio_config = res.studio_config;
          populatePillarSelect();
          renderDesignStudio();
          toast("Life theme restored.");
        } catch (err) {
          toast(err.message);
        }
        return;
      }
      const permBtn = ev.target.closest("[data-pillar-perm-delete]");
      if (permBtn) {
        openSecureDeleteThemeModal(permBtn.dataset.pillarPermDelete, permBtn.dataset.pillarPermName);
      }
    };
  }

  $("btn-add-pillar").onclick = () => {
    const list = (state.user.pillars_config || []).slice();
    const name = $("new-pillar-name").value.trim();
    if (!name) {
      toast("Enter a life theme name first.");
      return;
    }
    const color = $("new-pillar-color").value || "#7C5CFF";
    const slug = name.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "").slice(0, 28) || ("theme_" + Date.now());
    list.push({
      id: slug,
      name,
      short: name.split(" ")[0].slice(0, 16),
      color,
      icon: "spark",
      weight: 1.0,
      description: "",
    });
    $("new-pillar-name").value = "";
    persistPillarsNow(list, "Life theme added.");
  };

  $("btn-reset-pillars").onclick = () => {
    if (!state.catalog || !state.catalog.default_pillars) return;
    const defaults = JSON.parse(JSON.stringify(state.catalog.default_pillars));
    persistPillarsNow(defaults, "Default life themes restored.");
  };

  $("btn-save-studio").onclick = async () => {
    try {
      const saved = await api("/api/studio/preferences", {
        method: "PATCH",
        body: JSON.stringify({
          studio_config: state.user.studio_config,
          pillars_config: state.user.pillars_config,
        }),
      });
      state.user.studio_config = saved.studio_config;
      state.user.pillars_config = saved.pillars_config;
      populatePillarSelect();
      toast("Design Studio saved.");
    } catch (err) {
      toast(err.message);
    }
  };

  $("btn-export-theme").onclick = () => {
    const blob = new Blob(
      [JSON.stringify({ studio_config: state.user.studio_config, pillars_config: state.user.pillars_config }, null, 2)],
      { type: "application/json" }
    );
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "life-pause-studio-theme.json";
    a.click();
  };

  const savePrivacyToggles = async () => {
    try {
      const payload = {
        ai_local_only: Boolean($("priv-ai-local-only") && $("priv-ai-local-only").checked),
        ai_exclude_private: Boolean($("priv-ai-exclude-private") && $("priv-ai-exclude-private").checked),
        weekly_auto_review: Boolean($("priv-weekly-auto-review") && $("priv-weekly-auto-review").checked),
        auto_extract_business: Boolean($("priv-auto-extract-business") && $("priv-auto-extract-business").checked),
      };
      await api("/api/auth/privacy", { method: "PATCH", body: JSON.stringify(payload) });
      toast("Privacy Vault preferences saved.");
      loadPrivacyVaultStatus();
      loadAiEngineStatus();
    } catch (err) {
      toast(err.message);
    }
  };
  if ($("priv-ai-local-only")) $("priv-ai-local-only").onchange = savePrivacyToggles;
  if ($("priv-ai-exclude-private")) $("priv-ai-exclude-private").onchange = savePrivacyToggles;
  if ($("priv-weekly-auto-review")) $("priv-weekly-auto-review").onchange = savePrivacyToggles;
  if ($("priv-auto-extract-business")) $("priv-auto-extract-business").onchange = savePrivacyToggles;

  if ($("btn-rotate-dek")) {
    $("btn-rotate-dek").onclick = async () => {
      const ok = await showConfirmDialog({
        title: "Rotate Personal Encryption Key",
        message: "Generate a fresh per-user Data Encryption Key (DEK) and re-encrypt all your protected journal records?",
        proceedLabel: "Rotate Key",
      });
      if (!ok) return;
      try {
        const res = await api("/api/auth/vault/rotate-key", { method: "POST" });
        toast(`Personal key rotated to v${res.encryption_version} (${res.records_rotated} records).`);
        loadPrivacyVaultStatus();
      } catch (err) {
        toast(err.message);
      }
    };
  }

  if ($("btn-revoke-sessions")) {
    $("btn-revoke-sessions").onclick = async () => {
      const ok = await showConfirmDialog({
        title: "Sign Out All Other Devices",
        message: "Immediately invalidate every other active browser or mobile session while keeping this session signed in?",
        proceedLabel: "Revoke Other Sessions",
      });
      if (!ok) return;
      try {
        const res = await api("/api/auth/sessions/revoke-all", {
          method: "POST",
          body: JSON.stringify({ keep_current: true }),
        });
        if (res.csrf_token) {
          state.csrfToken = res.csrf_token;
        }
        toast(`All other sessions revoked (Session Gen v${res.token_version}).`);
        loadPrivacyVaultStatus();
      } catch (err) {
        toast(err.message);
      }
    };
  }

  $("btn-gdpr-export").onclick = async () => {
    try {
      const data = await api("/api/auth/export");
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `life-pause-export-${state.activeDate}.json`;
      a.click();
      toast("Portable data export downloaded.");
    } catch (err) {
      toast(err.message);
    }
  };

  if ($("gdpr-import-file")) {
    $("gdpr-import-file").onchange = async (ev) => {
      const file = ev.target.files && ev.target.files[0];
      if (!file) return;
      try {
        const text = await file.text();
        const parsed = JSON.parse(text);
        const res = await api("/api/auth/import", {
          method: "POST",
          body: JSON.stringify({ snapshot: parsed, restore_preferences: false }),
        });
        toast(
          `Snapshot restored: ${res.chapters_restored} chapters; ${res.captures_restored} entries; ${res.decisions_restored} decisions.`
        );
        loadChapter();
        loadPersonalAnalytics();
        loadPrivacyVaultStatus();
      } catch (err) {
        toast(`Import failed: ${err.message}`);
      }
      ev.target.value = "";
    };
  }

  /* 2027 Habit Rhythm (Graceful Streaks and Sabbath Mode) */
  if ($("rhythm-sabbath-selector")) {
    $("rhythm-sabbath-selector").onclick = async (ev) => {
      const btn = ev.target.closest("[data-sabbath-mode]");
      if (!btn || !state.user) return;
      const mode = btn.dataset.sabbathMode;
      const nextCfg = Object.assign({}, state.user.studio_config, {
        rhythm: { sabbath_mode: mode },
      });
      state.user.studio_config = nextCfg;
      document.querySelectorAll("#rhythm-sabbath-selector .seg-btn").forEach((b) => {
        b.classList.toggle("active", b.dataset.sabbathMode === mode);
      });
      if ($("rhythm-sabbath-pill")) {
        $("rhythm-sabbath-pill").textContent =
          mode === "strict" ? "Strict Daily" : mode === "sunday" ? "Sunday Sabbath" : mode === "saturday" ? "Saturday Sabbath" : "Sabbath Safe (1/wk)";
      }
      try {
        await api("/api/studio/preferences", {
          method: "PATCH",
          body: JSON.stringify({ studio_config: nextCfg }),
        });
        loadDailyCompanionBrief();
        loadPersonalAnalytics();
        toast("Habit rhythm mode saved.");
      } catch (err) {
        toast(err.message);
      }
    };
  }

  /* Chapters of 2027 Book Controls */
  if ($("btn-book-compile")) $("btn-book-compile").onclick = loadChaptersBook;
  if ($("book-year-select")) $("book-year-select").onchange = loadChaptersBook;
  if ($("book-period-select")) $("book-period-select").onchange = loadChaptersBook;
  if ($("btn-book-download-md")) {
    $("btn-book-download-md").onclick = async () => {
      if (!lastChaptersBookData) await loadChaptersBook();
      if (!lastChaptersBookData || !lastChaptersBookData.markdown) return;
      const blob = new Blob([lastChaptersBookData.markdown], { type: "text/markdown;charset=utf-8" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `chapters-${lastChaptersBookData.year}-${String(lastChaptersBookData.period || "year").toLowerCase()}.md`;
      a.click();
      toast("Chapters Book Markdown downloaded.");
    };
  }
  if ($("btn-book-print-pdf")) {
    $("btn-book-print-pdf").onclick = async () => {
      if (!lastChaptersBookData) await loadChaptersBook();
      window.print();
    };
  }

  /* Global Delegated Click for Any @Name Relationship Memory Card */
  document.addEventListener("click", (ev) => {
    const personBtn = ev.target.closest("[data-open-person]");
    if (personBtn) {
      ev.stopPropagation();
      openPersonDossier(personBtn.dataset.openPerson);
      return;
    }
    const jumpBtn = ev.target.closest("[data-person-jump]");
    if (jumpBtn) {
      closePersonModal();
      state.activeDate = jumpBtn.dataset.personJump;
      switchView("today");
      updateHeroDate();
      loadChapter();
    }
  });
  if ($("btn-person-close")) $("btn-person-close").onclick = closePersonModal;
  if ($("person-modal")) {
    $("person-modal").onclick = (ev) => {
      if (ev.target === $("person-modal")) closePersonModal();
    };
  }

  /* Quick Privacy Lock (PIN and Biometric Passkey) */
  if ($("btn-lock-app")) {
    $("btn-lock-app").onclick = () => {
      if ($("header-overflow-menu")) $("header-overflow-menu").classList.add("hidden");
      lockAppScreen();
    };
  }
  if ($("btn-save-pin-lock")) {
    $("btn-save-pin-lock").onclick = async () => {
      const pin = ($("pin-lock-input") && $("pin-lock-input").value.trim()) || "";
      if (!/^\d{4,6}$/.test(pin)) {
        toast("Enter a 4 to 6 digit numeric PIN.");
        return;
      }
      const existing = getPinLockConfig() || {};
      const salt = b64UrlEncode(crypto.getRandomValues(new Uint8Array(12)));
      const pinHash = await hashPinWithSalt(pin, salt);
      savePinLockConfig(
        Object.assign({}, existing, {
          salt,
          pinHash,
          autoLock: Boolean($("pin-autolock-toggle") && $("pin-autolock-toggle").checked),
        })
      );
      if ($("pin-lock-input")) $("pin-lock-input").value = "";
      renderPinLockStatus();
      toast("Quick Privacy PIN Lock enabled.");
    };
  }
  if ($("btn-enable-passkey-lock")) {
    $("btn-enable-passkey-lock").onclick = registerBiometricPasskey;
  }
  if ($("btn-clear-pin-lock")) {
    $("btn-clear-pin-lock").onclick = () => {
      savePinLockConfig(null);
      unlockAppScreen();
      renderPinLockStatus();
      toast("Quick Privacy Lock disabled.");
    };
  }
  if ($("pin-autolock-toggle")) {
    $("pin-autolock-toggle").onchange = () => {
      const cfg = getPinLockConfig();
      if (!cfg || !cfg.pinHash) {
        $("pin-autolock-toggle").checked = false;
        toast("Set a PIN lock first to enable Auto-Lock.");
        return;
      }
      cfg.autoLock = $("pin-autolock-toggle").checked;
      savePinLockConfig(cfg);
      toast(cfg.autoLock ? "Auto-Lock enabled." : "Auto-Lock disabled.");
    };
  }
  if ($("privacy-unlock-form")) {
    $("privacy-unlock-form").onsubmit = async (ev) => {
      ev.preventDefault();
      const cfg = getPinLockConfig();
      if (!cfg || !cfg.pinHash) {
        unlockAppScreen();
        return;
      }
      const entered = ($("privacy-unlock-pin") && $("privacy-unlock-pin").value.trim()) || "";
      const hashed = await hashPinWithSalt(entered, cfg.salt);
      if (hashed === cfg.pinHash) {
        unlockAppScreen();
      } else if ($("privacy-unlock-error")) {
        $("privacy-unlock-error").textContent = "Incorrect PIN; please try again.";
        $("privacy-unlock-error").classList.remove("hidden");
      }
    };
  }
  if ($("btn-unlock-biometric")) {
    $("btn-unlock-biometric").onclick = unlockWithBiometricPasskey;
  }
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden" && state.user) {
      const cfg = getPinLockConfig();
      if (cfg && cfg.pinHash && cfg.autoLock) {
        lockAppScreen();
      }
    }
  });

  $("btn-gdpr-erase").onclick = async () => {
    const ok = window.confirm("Permanently erase your account and all encrypted journal records?");
    if (!ok) return;
    try {
      const uid = state.user && state.user.id;
      if (window.LPJRealtime) window.LPJRealtime.disconnect();
      await api("/api/auth/account", { method: "DELETE" });
      if (window.LPJOffline) {
        await window.LPJOffline.clearUserOfflineData(uid);
        await window.LPJOffline.cachePut("global", "__last_profile__", null);
      }
      toast("Account permanently erased.");
      state.user = null;
      $("app-shell").classList.add("hidden");
      $("auth-screen").classList.remove("hidden");
    } catch (err) {
      toast(err.message);
    }
  };
}

if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  });
}

document.addEventListener("DOMContentLoaded", () => {
  bindEvents();
  bootApp();
});
