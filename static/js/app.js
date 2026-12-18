/* Life Pause Journal PWA Client: swift, zero-bloat, customizable UI engine. */

const state = {
  user: null,
  csrfToken: "",
  catalog: null,
  demoInfo: null,
  activeView: "today",
  activeDate: new Date().toISOString().slice(0, 10),
  activeDomain: "personal",
  streamGrouping: "pillar",
  refStreamGrouping: "pillar",
  refStreamTheme: "all",
  refStreamDomain: "all",
  refStreamQuery: "",
  refStreamData: null,
  suggestTimer: null,
  editingCaptureId: null,
  pendingConfirmAction: null,
  reviewingDecisionId: null,
  reviewingDecisionScore: 4,
  bizData: null,
  bizTimelineFilter: "all",
  analyticsDays: 30,
  analyticsRangeMode: "preset",
  analyticsStartDate: null,
  analyticsEndDate: null,
  chapter: null,
  pendingMediaUrl: null,
  pendingModality: "text",
  pendingAudioDuration: null,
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

function formatInlineMarkdown(escapedLine) {
  return escapedLine
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/\*([^*]+)\*/g, "<em>$1</em>")
    .replace(/(^|\s)(#[A-Za-z][A-Za-z0-9_-]{1,30})/g, '$1<span class="fmt-tag">$2</span>')
    .replace(/(^|\s)(@[A-Z][A-Za-z0-9_-]{1,30})/g, '$1<span class="fmt-mention">$2</span>');
}

function renderFormattedText(raw) {
  const lines = String(raw || "").split(/\r?\n/);
  const html = [];
  let inOl = false;
  let inUl = false;

  const closeLists = () => {
    if (inOl) { html.push("</ol>"); inOl = false; }
    if (inUl) { html.push("</ul>"); inUl = false; }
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
      html.push(`<li>${formatInlineMarkdown(escapeHtml(numMatch[2]))}</li>`);
    } else if (checkMatch) {
      if (inOl) { html.push("</ol>"); inOl = false; }
      if (!inUl) { html.push("<ul>"); inUl = true; }
      const checked = checkMatch[1].toLowerCase() === "x";
      html.push(`<li class="fmt-check-item"><span class="fmt-check-box">${checked ? "✓" : ""}</span><span>${formatInlineMarkdown(escapeHtml(checkMatch[2]))}</span></li>`);
    } else if (bulletMatch) {
      if (inOl) { html.push("</ol>"); inOl = false; }
      if (!inUl) { html.push("<ul>"); inUl = true; }
      html.push(`<li>${formatInlineMarkdown(escapeHtml(bulletMatch[1]))}</li>`);
    } else if (headingMatch) {
      closeLists();
      html.push(`<h4>${formatInlineMarkdown(escapeHtml(headingMatch[1]))}</h4>`);
    } else if (quoteMatch) {
      closeLists();
      html.push(`<blockquote>${formatInlineMarkdown(escapeHtml(quoteMatch[1]))}</blockquote>`);
    } else {
      closeLists();
      html.push(`<p>${formatInlineMarkdown(escapeHtml(trimmed))}</p>`);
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
  el.style.height = `${el.scrollHeight}px`;
}

function refreshAutoWrapFields(root = document) {
  root.querySelectorAll("textarea.auto-wrap-field, #capture-input, .edit-capture-textarea").forEach(autoSizeTextarea);
}

async function api(path, options = {}) {
  const headers = Object.assign({}, options.headers || {});
  if (state.csrfToken && options.method && options.method !== "GET") {
    headers["X-CSRF-Token"] = state.csrfToken;
  }
  if (options.body && !(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  const res = await fetch(
    path,
    Object.assign({ credentials: "same-origin", cache: "no-store" }, options, { headers })
  );
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || "Request failed.");
  }
  return data;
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
  if (studioConfig.font_display) root.style.setProperty("--font-display", studioConfig.font_display);
  if (studioConfig.font_body) root.style.setProperty("--font-body", studioConfig.font_body);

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
  state.activeDate = d.toISOString().slice(0, 10);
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
  if (viewName === "stream") loadJournalStream();
  if (viewName === "analytics") loadPersonalAnalytics();
  if (viewName === "business") loadBusinessCockpit();
  if (viewName === "studio") renderDesignStudio();
}

/* Daily Chapter and Stream */
async function loadChapter() {
  try {
    const chapter = await api(`/api/journal/chapter/${state.activeDate}`);
    state.chapter = chapter;
    renderChapter(chapter);
  } catch (err) {
    toast(err.message);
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

function renderSingleCaptureCard(cap, options = {}) {
  const showDate = Boolean(options.showDate);
  const timeStr = new Date(cap.captured_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  const datePretty = showDate
    ? new Date(cap.entry_date + "T12:00:00").toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric", year: "numeric" })
    : "";
  const primaryPillarId = getCapturePrimaryPillar(cap);
  const primaryPillar = getPillarMeta(primaryPillarId);
  const cardColor = primaryPillar.color || "#D95D39";

  if (state.editingCaptureId === cap.id) {
    const pillars = (state.user && state.user.pillars_config) || [];
    const pillarOpts = pillars
      .map((p) => `<option value="${escapeHtml(p.id)}" ${p.id === primaryPillarId ? "selected" : ""}>${escapeHtml(p.name)}</option>`)
      .join("");
    const rawVal = cap.raw_text || cap.transcript || "";
    return `
      <article class="capture-item" style="--card-pillar:${escapeHtml(cardColor)}" data-edit-card="${escapeHtml(cap.id)}">
        <div class="capture-edit-box">
          <div class="format-toolbar" data-edit-toolbar="${escapeHtml(cap.id)}">
            <button type="button" class="fmt-btn" data-edit-fmt="bold"><strong>B</strong></button>
            <button type="button" class="fmt-btn" data-edit-fmt="italic"><em>I</em></button>
            <button type="button" class="fmt-btn" data-edit-fmt="heading">H</button>
            <button type="button" class="fmt-btn" data-edit-fmt="number">1. List</button>
            <button type="button" class="fmt-btn" data-edit-fmt="bullet">• List</button>
            <button type="button" class="fmt-btn" data-edit-fmt="check">☑ Task</button>
            <button type="button" class="fmt-btn" data-edit-fmt="quote">” Quote</button>
          </div>
          <textarea class="edit-capture-textarea" rows="4">${escapeHtml(rawVal)}</textarea>
          <div class="capture-edit-controls">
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

  const chips = (cap.signals || [])
    .map((s) => {
      const p = getPillarMeta(s.pillar);
      return `<span class="signal-chip" style="border-color:${escapeHtml(p.color)}">${escapeHtml(p.short)}: ${escapeHtml(s.signal_type)}</span>`;
    })
    .join("");

  let mediaHtml = "";
  if (cap.media_url) {
    if (cap.modality === "voice") {
      mediaHtml = `<audio controls src="${escapeHtml(cap.media_url)}"></audio>`;
    } else {
      mediaHtml = `<img class="capture-photo" src="${escapeHtml(cap.media_url)}" alt="Journal memory">`;
    }
  }

  return `
    <article class="capture-item" style="--card-pillar:${escapeHtml(cardColor)}" data-domain="${escapeHtml(cap.domain)}">
      <div class="capture-head">
        <div class="btn-group">
          <span class="capture-pillar-pill">${escapeHtml(primaryPillar.name)}</span>
          ${showDate ? `<span class="stream-date-pill">${escapeHtml(datePretty)}</span>` : ""}
          <span>${escapeHtml(timeStr)} ; ${escapeHtml(cap.modality)} ; ${escapeHtml(cap.domain)}</span>
        </div>
        <div class="capture-actions">
          ${showDate ? `<button type="button" class="btn btn-ghost btn-sm" data-jump-date="${escapeHtml(cap.entry_date)}">Open Day</button>` : ""}
          <button type="button" class="btn btn-soft btn-sm" data-edit-capture="${escapeHtml(cap.id)}">Edit</button>
          <button type="button" class="btn btn-ghost btn-sm" data-del-capture="${escapeHtml(cap.id)}">Remove</button>
        </div>
      </div>
      <div class="capture-body formatted-body">${renderFormattedText(cap.raw_text || cap.transcript || "")}</div>
      ${mediaHtml}
      <div class="chip-row">${chips}</div>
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
function scheduleDraftSuggestions() {
  if (state.suggestTimer) clearTimeout(state.suggestTimer);
  const text = ($("capture-input") && $("capture-input").value) || "";
  if (text.trim().length < 6) {
    if ($("capture-suggestions")) {
      $("capture-suggestions").classList.add("hidden");
      $("capture-suggestions").innerHTML = "";
    }
    return;
  }
  state.suggestTimer = setTimeout(fetchDraftSuggestions, 280);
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
  try {
    const res = await api("/api/journal/suggest", {
      method: "POST",
      body: JSON.stringify({ raw_text: rawText, domain: state.activeDomain }),
    });
    renderDraftSuggestions(res);
  } catch (_) {}
}

function renderDraftSuggestions(data) {
  const box = $("capture-suggestions");
  if (!box || !data) return;
  const tags = data.tags || [];
  const mentions = data.mentions || [];
  const suggestedPillar = data.suggested_pillar;
  const currentHint = $("pillar-hint") ? $("pillar-hint").value : "";

  const parts = [];
  tags.forEach((t) => {
    parts.push(`<button type="button" class="suggest-chip" data-add-tag="${escapeHtml(t)}">+ #${escapeHtml(t)}</button>`);
  });
  mentions.forEach((m) => {
    parts.push(`<button type="button" class="suggest-chip mention" data-add-mention="${escapeHtml(m)}">+ @${escapeHtml(m)}</button>`);
  });
  if (suggestedPillar && !currentHint) {
    const pMeta = getPillarMeta(suggestedPillar);
    parts.push(`<button type="button" class="suggest-chip theme-hint" data-set-theme="${escapeHtml(suggestedPillar)}">Theme: ${escapeHtml(pMeta.name)}</button>`);
  }

  if (!parts.length) {
    box.classList.add("hidden");
    box.innerHTML = "";
    return;
  }
  box.innerHTML = `<span class="suggest-label">Smart Suggestions</span>${parts.join("")}`;
  box.classList.remove("hidden");
}

/* Full Reference Journal Stream */
async function loadJournalStream() {
  try {
    const params = [];
    if (state.refStreamTheme && state.refStreamTheme !== "all") {
      params.push(`pillar=${encodeURIComponent(state.refStreamTheme)}`);
    }
    if (state.refStreamDomain && state.refStreamDomain !== "all") {
      params.push(`domain=${encodeURIComponent(state.refStreamDomain)}`);
    }
    if (state.refStreamQuery.trim()) {
      params.push(`q=${encodeURIComponent(state.refStreamQuery.trim())}`);
    }
    const qs = params.length ? `?${params.join("&")}` : "";
    const data = await api(`/api/journal/stream${qs}`);
    state.refStreamData = data;
    renderJournalStream(data);
  } catch (err) {
    toast(err.message);
  }
}

function renderJournalStream(data) {
  if (!data) return;
  const summaryEl = $("stream-ref-summary");
  if (summaryEl) {
    summaryEl.textContent = `Showing ${data.total} of ${data.all_count} documented entries across your Life Themes.`;
  }

  const tabsEl = $("stream-theme-tabs");
  const counts = data.theme_counts || {};
  const pillars = (state.user && state.user.pillars_config) || [];
  const allBtn = `
    <button type="button" class="stream-theme-pill ${state.refStreamTheme === "all" ? "active" : ""}" style="--pill-color:var(--primary)" data-ref-theme="all">
      <span class="stream-theme-dot"></span>All Life Themes (${data.all_count})
    </button>`;
  const themeBtns = pillars
    .map((p) => {
      const cnt = counts[p.id] || 0;
      return `
        <button type="button" class="stream-theme-pill ${state.refStreamTheme === p.id ? "active" : ""}" style="--pill-color:${escapeHtml(p.color)}" data-ref-theme="${escapeHtml(p.id)}">
          <span class="stream-theme-dot"></span>${escapeHtml(p.name)} (${cnt})
        </button>`;
    })
    .join("");
  tabsEl.innerHTML = allBtn + themeBtns;

  renderGroupedCapturesInto($("journal-stream-list"), data.captures || [], state.refStreamGrouping, {
    showDate: true,
    emptyMessage: "No documented entries match this Life Theme filter yet.",
  });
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
  const text = $("capture-input").value.trim();
  if (!text) {
    toast("Write a note or record a voice thought first.");
    return;
  }
  const payload = {
    entry_date: state.activeDate,
    modality: state.pendingModality,
    raw_text: text,
    transcript: state.pendingModality === "voice" ? text : null,
    media_url: state.pendingMediaUrl,
    audio_duration_sec: state.pendingAudioDuration,
    domain: state.activeDomain,
    visibility: $("visibility-select").value,
    pillar_hint: $("pillar-hint").value || null,
  };
  try {
    await api("/api/journal/captures", { method: "POST", body: JSON.stringify(payload) });
    $("capture-input").value = "";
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
    celebrateSpark($("btn-save-capture"));
    toast("Entry saved and analyzed.");
    await loadChapter();
  } catch (err) {
    toast(err.message);
  }
}

function clearPendingMedia() {
  state.pendingMediaUrl = null;
  state.pendingModality = "text";
  state.pendingAudioDuration = null;
  $("capture-media-preview").classList.add("hidden");
  $("capture-media-preview").innerHTML = "";
}

/* Voice Recording and Live Dictation */
async function toggleVoiceCapture() {
  const btn = $("btn-voice");
  if (state.recorder && state.recorder.state === "recording") {
    state.recorder.stop();
    if (state.speechRec) {
      try { state.speechRec.stop(); } catch (_) {}
    }
    btn.classList.remove("btn-recording");
    btn.textContent = "Voice";
    return;
  }

  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    toast("Microphone capture is unavailable in this browser.");
    return;
  }

  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const chunks = [];
    state.recordingStart = Date.now();
    state.recorder = new MediaRecorder(stream);
    state.recorder.ondataavailable = (ev) => {
      if (ev.data.size > 0) chunks.push(ev.data);
    };
    state.recorder.onstop = async () => {
      stream.getTracks().forEach((t) => t.stop());
      const duration = Math.max(1, Math.round((Date.now() - state.recordingStart) / 1000));
      const blob = new Blob(chunks, { type: "audio/webm" });
      const fd = new FormData();
      fd.append("file", blob, "voice_pause.webm");
      try {
        const uploaded = await api("/api/journal/media", { method: "POST", body: fd });
        state.pendingMediaUrl = uploaded.media_url;
        state.pendingModality = "voice";
        state.pendingAudioDuration = duration;
        $("capture-media-preview").classList.remove("hidden");
        $("capture-media-preview").innerHTML = `<span>Voice memo attached (${duration}s)</span><button type="button" id="btn-clear-media" class="btn btn-ghost btn-sm">Clear</button>`;
        $("btn-clear-media").onclick = clearPendingMedia;
        if (!$("capture-input").value.trim()) {
          $("capture-input").value = `Voice pause recorded (${duration}s). Add summary or tags.`;
        }
        toast("Voice memo attached.");
      } catch (err) {
        toast(err.message);
      }
    };

    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (SpeechRec) {
      state.speechRec = new SpeechRec();
      state.speechRec.continuous = true;
      state.speechRec.interimResults = false;
      state.speechRec.onresult = (event) => {
        const latest = event.results[event.results.length - 1][0].transcript;
        const box = $("capture-input");
        box.value = (box.value ? box.value + " " : "") + latest.trim();
      };
      try { state.speechRec.start(); } catch (_) {}
    }

    state.recorder.start();
    btn.classList.add("btn-recording");
    btn.textContent = "Stop";
  } catch (_) {
    toast("Microphone permission denied.");
  }
}

/* Personal Analytics Rendering */
function buildAnalyticsQuery() {
  if (state.analyticsRangeMode === "custom" && state.analyticsStartDate && state.analyticsEndDate) {
    return `start_date=${encodeURIComponent(state.analyticsStartDate)}&end_date=${encodeURIComponent(state.analyticsEndDate)}`;
  }
  return `days=${state.analyticsDays}`;
}

function syncFilterInputs(startDate, endDate) {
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

async function loadPersonalAnalytics() {
  try {
    const data = await api(`/api/analytics/personal?${buildAnalyticsQuery()}`);
    if (data.start_date && data.end_date) {
      syncFilterInputs(data.start_date, data.end_date);
    }
    highlightActiveWindowButtons();
    $("hero-streak-badge").textContent = `${data.kpis.current_streak}-day streak`;
    renderAnalyticsKpis(data.kpis);
    renderRadarSvg(data.pillar_radar);
    renderDriftAlerts(data.drift_alerts);
    renderTrendsSvg(data.trends);
    renderCorrelations(data.correlations);
    renderEntityMatrix(data.entity_matrix);
  } catch (err) {
    toast(err.message);
  }
}

function renderAnalyticsKpis(k) {
  const tiles = [
    ["Days Logged", k.days_logged],
    ["Current Streak", `${k.current_streak}d`],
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
  if (!pillars || pillars.length < 3 || pillars.length > 10) {
    $("radar-chart").innerHTML =
      '<div style="width:100%;display:flex;flex-direction:column;gap:8px;">' +
      ((pillars || [])
        .map(
          (p) => `
          <div style="width:100%;">
            <div style="display:flex;justify-content:space-between;font-size:0.84rem;font-weight:600;margin-bottom:4px;">
              <span>${escapeHtml(p.name)}</span>
              <span>${p.score || 0}% (${p.count || 0})</span>
            </div>
            <div style="height:10px;border-radius:999px;background:var(--surface-alt);overflow:hidden;">
              <div style="height:100%;width:${Math.max(8, p.score || 0)}%;background:${escapeHtml(p.color)};border-radius:999px;"></div>
            </div>
          </div>`
        )
        .join("") || '<p class="muted-label">Add life themes in Design Studio to view balance.</p>') +
      "</div>";
    return;
  }
  const size = 270;
  const cx = size / 2;
  const cy = size / 2;
  const radius = 92;
  const n = pillars.length || 7;

  const rings = [0.25, 0.5, 0.75, 1.0].map((r) => {
    const pts = pillars
      .map((_, i) => {
        const angle = (Math.PI * 2 * i) / n - Math.PI / 2;
        return `${cx + Math.cos(angle) * radius * r},${cy + Math.sin(angle) * radius * r}`;
      })
      .join(" ");
    return `<polygon points="${pts}" fill="none" stroke="var(--border)" stroke-width="1"/>`;
  });

  const axes = pillars.map((p, i) => {
    const angle = (Math.PI * 2 * i) / n - Math.PI / 2;
    const x2 = cx + Math.cos(angle) * radius;
    const y2 = cy + Math.sin(angle) * radius;
    const lx = cx + Math.cos(angle) * (radius + 24);
    const ly = cy + Math.sin(angle) * (radius + 24);
    return `
      <line x1="${cx}" y1="${cy}" x2="${x2}" y2="${y2}" stroke="var(--border)" stroke-width="1"/>
      <text x="${lx}" y="${ly}" text-anchor="middle" dominant-baseline="middle" font-size="11" font-weight="600" fill="var(--ink)">${escapeHtml(p.short)}</text>`;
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
    return `<circle cx="${x}" cy="${y}" r="5" fill="${escapeHtml(p.color)}" stroke="#fff" stroke-width="1.5"/>`;
  });

  $("radar-chart").innerHTML = `
    <svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" role="img" aria-label="Life Themes Balance">
      ${rings.join("")}
      ${axes.join("")}
      <polygon points="${dataPts}" fill="var(--primary)" fill-opacity="0.22" stroke="var(--primary)" stroke-width="2.5"/>
      ${dots.join("")}
    </svg>`;
}

function renderDriftAlerts(alerts) {
  $("drift-alerts").innerHTML = alerts.length
    ? alerts.map((a) => `<div class="alert-box">${escapeHtml(a)}</div>`).join("")
    : '<div class="insight-box">All active life themes are balanced within this window.</div>';
}

function renderTrendsSvg(trends) {
  if (!trends.length) {
    $("trends-chart").innerHTML = '<p class="muted-label">No Daily Pulse entries logged in this date range.</p>';
    return;
  }
  const slice = trends.slice(-21);
  const width = 420;
  const height = 160;
  const pad = 20;
  const slotW = Math.floor((width - pad * 2) / Math.max(slice.length, 1));
  const barW = Math.max(10, Math.min(34, slotW - 6));

  const bars = slice
    .map((row, idx) => {
      const x = pad + idx * slotW + Math.floor((slotW - barW) / 2);
      const energyH = ((row.energy_am || 0) / 5) * (height - 46);
      const focusH = ((row.focus_pm || 0) / 5) * (height - 46);
      const label = row.date.slice(5);
      return `
        <rect x="${x}" y="${height - 24 - energyH}" width="${Math.floor(barW / 2)}" height="${energyH}" rx="3" fill="var(--primary)"/>
        <rect x="${x + Math.floor(barW / 2) + 1}" y="${height - 24 - focusH}" width="${Math.floor(barW / 2)}" height="${focusH}" rx="3" fill="var(--secondary)"/>
        <text x="${x + barW / 2}" y="${height - 8}" text-anchor="middle" font-size="9" fill="var(--ink-muted)">${escapeHtml(label)}</text>`;
    })
    .join("");

  $("trends-chart").innerHTML = `
    <svg width="100%" viewBox="0 0 ${width} ${height}" role="img" aria-label="Energy and Focus Trend">
      ${bars}
    </svg>`;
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
  if (!entities.length) {
    wrap.innerHTML = '<p class="muted-label">Use @Name or #topic in your notes to populate your Life Graph.</p>';
    return;
  }
  wrap.innerHTML = entities
    .map(
      (e) => `
      <div class="entity-card">
        <strong>${escapeHtml(e.name)}</strong>
        <div class="entity-meta">${escapeHtml(e.entity_type)} ; ${e.mention_count} mentions</div>
        <div class="entity-meta">Energy ${e.avg_energy_impact >= 0 ? "+" : ""}${e.avg_energy_impact} ; Sentiment ${e.avg_sentiment}</div>
      </div>`
    )
    .join("");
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

async function loadBusinessCockpit() {
  try {
    const data = await api(`/api/analytics/business?${buildAnalyticsQuery()}`);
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
      .map((t) => `<span class="biz-topic-chip">#${escapeHtml(t.tag)} (${t.count})</span>`)
      .join("");

    $("biz-key-people").innerHTML = (briefing.key_people || [])
      .map((p) => `<span class="biz-person-chip">@${escapeHtml(p.name)} ; ${p.mentions}x</span>`)
      .join("");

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
                <span class="muted-label">Review ${escapeHtml(d.review_date)} ; ${escapeHtml(d.status)}</span>
              </div>
            </article>`
          )
          .join("")
      : '<p class="muted-label">Log strategic decisions above or write "decided to..." in any journal note.</p>';
  } catch (err) {
    toast(err.message);
  }
}

/* Zero-Code Design Studio */
function renderDesignStudio() {
  if (!state.catalog || !state.user) return;
  const studio = state.user.studio_config;
  const themes = state.catalog.themes.themes || [];
  const patterns = state.catalog.themes.patterns || [];
  const banners = state.catalog.themes.banners || [];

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
        <button type="button" class="btn btn-ghost btn-sm" data-pillar-remove="${idx}" ${pillars.length <= 1 ? "disabled" : ""} title="Remove life theme">Remove</button>
      </div>`
    )
    .join("");
  refreshAutoWrapFields($("view-studio"));
}

/* Auth and Boot */
async function bootApp() {
  try {
    state.catalog = await api("/api/studio/catalog");
  } catch (_) {}

  try {
    const demo = await api("/api/auth/demo-status");
    if (demo && demo.enabled) {
      state.demoInfo = demo;
      $("demo-creds-text").textContent = `Email: ${demo.email} ; Password: ${demo.password}`;
      $("demo-access-box").classList.remove("hidden");
    }
  } catch (_) {}

  try {
    const profile = await api("/api/auth/me");
    onAuthenticated(profile);
  } catch (_) {
    $("auth-screen").classList.remove("hidden");
    $("app-shell").classList.add("hidden");
  }
}

function onAuthenticated(profile) {
  state.user = profile;
  state.csrfToken = profile.csrf_token || "";
  $("auth-screen").classList.add("hidden");
  $("app-shell").classList.remove("hidden");
  $("user-greeting").textContent = profile.full_name;
  applyStudioTheme(profile.studio_config);
  populatePillarSelect();
  updateHeroDate();
  loadChapter();
  loadPersonalAnalytics();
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

  $("btn-logout").onclick = async () => {
    await api("/api/auth/logout", { method: "POST" }).catch(() => {});
    state.user = null;
    state.csrfToken = "";
    $("app-shell").classList.add("hidden");
    $("auth-screen").classList.remove("hidden");
  };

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
      scheduleDraftSuggestions();
    };
  });

  $("btn-save-capture").onclick = saveCapture;
  $("btn-voice").onclick = toggleVoiceCapture;

  /* Quick Capture Formatting Toolbar and Preview */
  $("capture-format-bar").onclick = (ev) => {
    const fmtBtn = ev.target.closest("[data-fmt]");
    if (fmtBtn) {
      applyFormat($("capture-input"), fmtBtn.dataset.fmt);
    }
  };

  $("capture-input").addEventListener("keydown", handleFormattedKeydown);
  $("capture-input").addEventListener("input", () => {
    if (!$("capture-preview").classList.contains("hidden")) {
      $("capture-preview").innerHTML = renderFormattedText($("capture-input").value);
    }
    scheduleDraftSuggestions();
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
      scheduleDraftSuggestions();
    } else if (mention) {
      const re = new RegExp(`(?<!@)\\b${mention.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`, "i");
      if (re.test(ta.value)) {
        ta.value = ta.value.replace(re, `@${mention}`);
      } else {
        const cur = ta.value.trimEnd();
        ta.value = cur ? `${cur} @${mention}` : `@${mention}`;
      }
      ta.focus();
      scheduleDraftSuggestions();
    } else if (themeId) {
      $("pillar-hint").value = themeId;
      toast("Life Theme selected.");
      scheduleDraftSuggestions();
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
    containerEl.addEventListener("keydown", (ev) => {
      if (ev.target.classList.contains("edit-capture-textarea")) {
        handleFormattedKeydown(ev);
      }
    });

    containerEl.onclick = async (ev) => {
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
            try {
              await api(`/api/journal/captures/${capId}`, { method: "DELETE" });
              toast("Entry removed.");
              await loadChapter();
              if (state.activeView === "stream") await loadJournalStream();
            } catch (err) {
              toast(err.message);
            }
          },
        });
        return;
      }

      const editBtn = ev.target.closest("[data-edit-capture]");
      if (editBtn) {
        state.editingCaptureId = editBtn.dataset.editCapture;
        rerenderFn();
        refreshAutoWrapFields(containerEl);
        return;
      }

      const cancelBtn = ev.target.closest("[data-cancel-edit]");
      if (cancelBtn) {
        state.editingCaptureId = null;
        rerenderFn();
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
        const saveId = saveBtn.dataset.saveEdit;
        const card = ev.target.closest("[data-edit-card]");
        if (!card) return;
        const rawText = card.querySelector(".edit-capture-textarea").value.trim();
        if (!rawText) {
          toast("Entry text cannot be empty.");
          return;
        }
        const pillarHint = card.querySelector(".edit-capture-pillar").value;
        const domain = card.querySelector(".edit-capture-domain").value;
        const visibility = card.querySelector(".edit-capture-visibility").value;
        try {
          await api(`/api/journal/captures/${saveId}`, {
            method: "PATCH",
            body: JSON.stringify({
              raw_text: rawText,
              pillar_hint: pillarHint || null,
              domain,
              visibility,
            }),
          });
          state.editingCaptureId = null;
          toast("Entry updated.");
          await reloadFn();
        } catch (err) {
          toast(err.message);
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
    $("journal-stream-list"),
    () => renderJournalStream(state.refStreamData),
    async () => {
      await loadJournalStream();
      await loadChapter();
    }
  );

  $("stream-theme-tabs").onclick = (ev) => {
    const pill = ev.target.closest("[data-ref-theme]");
    if (!pill) return;
    state.refStreamTheme = pill.dataset.refTheme;
    loadJournalStream();
  };

  $("stream-domain-filter").onchange = (ev) => {
    state.refStreamDomain = ev.target.value;
    loadJournalStream();
  };

  let streamSearchTimer = null;
  $("stream-search-input").oninput = (ev) => {
    state.refStreamQuery = ev.target.value;
    if (streamSearchTimer) clearTimeout(streamSearchTimer);
    streamSearchTimer = setTimeout(loadJournalStream, 220);
  };

  document.querySelectorAll("#ref-stream-group-toggle .seg-btn").forEach((btn) => {
    btn.onclick = () => {
      state.refStreamGrouping = btn.dataset.rgroup;
      document.querySelectorAll("#ref-stream-group-toggle .seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
      renderJournalStream(state.refStreamData);
    };
  });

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
      refreshActiveAnalyticsView();
    };
  });

  const applyCustomDateRange = (startEl, endEl) => {
    const s = startEl.value;
    const e = endEl.value;
    if (!s || !e) return;
    if (s > e) {
      toast("Start date must be on or before end date.");
      return;
    }
    state.analyticsRangeMode = "custom";
    state.analyticsStartDate = s;
    state.analyticsEndDate = e;
    highlightActiveWindowButtons();
    refreshActiveAnalyticsView();
  };

  $("analytics-start").onchange = () => applyCustomDateRange($("analytics-start"), $("analytics-end"));
  $("analytics-end").onchange = () => applyCustomDateRange($("analytics-start"), $("analytics-end"));
  $("business-start").onchange = () => applyCustomDateRange($("business-start"), $("business-end"));
  $("business-end").onchange = () => applyCustomDateRange($("business-start"), $("business-end"));

  $("btn-year-search").onclick = async () => {
    const q = $("year-search-input").value.trim();
    if (!q) return;
    try {
      const res = await api(`/api/analytics/search?q=${encodeURIComponent(q)}`);
      $("year-search-results").innerHTML = res.matches.length
        ? res.matches
            .map(
              (m) => `
              <div class="insight-box">
                <strong>${escapeHtml(m.entry_date)} ; ${escapeHtml(m.type)} ; ${escapeHtml(m.domain)}</strong>
                <div>${escapeHtml(m.snippet)}</div>
              </div>`
            )
            .join("")
        : '<p class="muted-label">No matching records found.</p>';
    } catch (err) {
      toast(err.message);
    }
  };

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
    state.reviewingDecisionId = id;
    state.reviewingDecisionScore = 4;
    $("decision-modal-subtitle").textContent = ev.target.dataset.reviewTitle || "";
    $("decision-actual-input").value = "";
    document.querySelectorAll("#decision-score-picker .seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.dscore === "4"));
    $("decision-modal").classList.remove("hidden");
  };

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
      font_display: preset.font_display,
      font_body: preset.font_body,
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

  $("pillar-editor-grid").onclick = (ev) => {
    const removeBtn = ev.target.closest("[data-pillar-remove]");
    if (!removeBtn) return;
    const idx = parseInt(removeBtn.dataset.pillarRemove, 10);
    const list = (state.user.pillars_config || []).slice();
    if (list.length <= 1) {
      toast("Keep at least 1 active life theme.");
      return;
    }
    const target = list[idx];
    if (!target) return;
    openConfirmModal({
      title: "Remove Life Theme",
      message: `Remove "${target.name}" from your Life Themes? Existing journal entries remain safe and can be reassigned anytime.`,
      confirmLabel: "Remove Life Theme",
      onConfirm: async () => {
        const nextList = (state.user.pillars_config || []).slice();
        nextList.splice(idx, 1);
        await persistPillarsNow(nextList, `Removed "${target.name}".`);
      },
    });
  };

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

  $("btn-gdpr-erase").onclick = async () => {
    const ok = window.confirm("Permanently erase your account and all encrypted journal records?");
    if (!ok) return;
    try {
      await api("/api/auth/account", { method: "DELETE" });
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
