/* Life Pause Journal PWA Client: swift, zero-bloat, customizable UI engine. */

const state = {
  user: null,
  csrfToken: "",
  catalog: null,
  demoInfo: null,
  activeView: "today",
  activeDate: new Date().toISOString().slice(0, 10),
  activeDomain: "personal",
  analyticsDays: 30,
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

function toast(message) {
  const root = $("toast-root");
  const el = document.createElement("div");
  el.className = "toast";
  el.textContent = message;
  root.appendChild(el);
  setTimeout(() => el.remove(), 3000);
}

async function api(path, options = {}) {
  const headers = Object.assign({}, options.headers || {});
  if (state.csrfToken && options.method && options.method !== "GET") {
    headers["X-CSRF-Token"] = state.csrfToken;
  }
  if (options.body && !(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  const res = await fetch(path, Object.assign({ credentials: "same-origin" }, options, { headers }));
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
    if (studioConfig.banner === "gradient") {
      bannerEl.classList.add("gradient-mode");
      bannerEl.style.backgroundImage = "";
    } else {
      bannerEl.classList.remove("gradient-mode");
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
  select.innerHTML = '<option value="">Auto Pillar</option>' +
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
function switchView(viewName) {
  state.activeView = viewName;
  document.querySelectorAll(".view-section").forEach((sec) => {
    sec.classList.toggle("hidden", sec.id !== `view-${viewName}`);
  });
  document.querySelectorAll(".nav-pill, .dock-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === viewName);
  });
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
    ["m-energy", "v-energy", chapter.energy_am || 3],
    ["m-clarity", "v-clarity", chapter.clarity_am || 3],
    ["m-mood", "v-mood", chapter.mood_pm || 3],
    ["m-focus", "v-focus", chapter.focus_pm || 3],
    ["m-stress", "v-stress", chapter.stress_pm || 2],
    ["m-fulfillment", "v-fulfillment", chapter.fulfillment_pm || 3],
  ];
  sliderMap.forEach(([inputId, valId, val]) => {
    $(inputId).value = val;
    $(valId).textContent = val;
  });

  if (chapter.headline) {
    $("hero-tagline").textContent = chapter.headline;
  } else {
    $("hero-tagline").textContent = "Capture life as it unfolds; turn daily moments into clear insight.";
  }

  renderOutcomes(chapter.top_outcomes || []);
  renderCaptures(chapter.captures || []);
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

function renderCaptures(captures) {
  $("stream-count").textContent = `${captures.length} ${captures.length === 1 ? "entry" : "entries"}`;
  const list = $("captures-list");
  if (!captures.length) {
    list.innerHTML = `
      <div class="card">
        <p class="muted-label">No entries logged for this day yet. Write a quick note or record a voice pause above.</p>
      </div>`;
    return;
  }

  list.innerHTML = captures
    .map((cap) => {
      const timeStr = new Date(cap.captured_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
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
      <article class="capture-item" data-domain="${escapeHtml(cap.domain)}">
        <div class="capture-head">
          <span>${escapeHtml(timeStr)} ; ${escapeHtml(cap.modality)} ; ${escapeHtml(cap.domain)} ; ${escapeHtml(cap.visibility)}</span>
          <button type="button" class="btn btn-ghost btn-sm" data-del-capture="${escapeHtml(cap.id)}">Remove</button>
        </div>
        <div class="capture-body">${escapeHtml(cap.raw_text || cap.transcript || "")}</div>
        ${mediaHtml}
        <div class="chip-row">${chips}</div>
      </article>`;
    })
    .join("");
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
    clearPendingMedia();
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
async function loadPersonalAnalytics() {
  try {
    const data = await api(`/api/analytics/personal?days=${state.analyticsDays}`);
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
    <svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" role="img" aria-label="7 Pillar Life Balance">
      ${rings.join("")}
      ${axes.join("")}
      <polygon points="${dataPts}" fill="var(--primary)" fill-opacity="0.22" stroke="var(--primary)" stroke-width="2.5"/>
      ${dots.join("")}
    </svg>`;
}

function renderDriftAlerts(alerts) {
  $("drift-alerts").innerHTML = alerts.length
    ? alerts.map((a) => `<div class="alert-box">${escapeHtml(a)}</div>`).join("")
    : '<div class="insight-box">All active life pillars are balanced within this window.</div>';
}

function renderTrendsSvg(trends) {
  if (!trends.length) {
    $("trends-chart").innerHTML = '<p class="muted-label">Save Daily Pulse sliders to plot your rhythm.</p>';
    return;
  }
  const slice = trends.slice(-14);
  const width = 420;
  const height = 160;
  const pad = 20;
  const barW = Math.max(10, Math.floor((width - pad * 2) / slice.length) - 6);

  const bars = slice
    .map((row, idx) => {
      const x = pad + idx * (barW + 6);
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
async function loadBusinessCockpit() {
  try {
    const data = await api(`/api/analytics/business?days=${state.analyticsDays}`);
    const s = data.summary;
    const kpis = [
      ["Business Signals", s.total_business_signals],
      ["High-Value (4+)", s.high_value_signals],
      ["Open Decisions", s.open_decisions],
      ["Due Reviews", s.due_reviews],
      ["Calibration", s.calibration_pct != null ? `${s.calibration_pct}%` : "Pending"],
    ];
    $("business-kpis").innerHTML = kpis
      .map(([l, v]) => `<div class="kpi-tile"><div class="kpi-label">${escapeHtml(l)}</div><div class="kpi-value">${escapeHtml(v)}</div></div>`)
      .join("");

    $("executive-digest").textContent = data.executive_digest;

    $("biz-ideas-list").innerHTML = data.ideas_and_market.length
      ? data.ideas_and_market
          .map(
            (sig) => `
            <div class="signal-row">
              <div>
                <strong>${escapeHtml(sig.title)}</strong>
                <div class="muted-label">${escapeHtml(sig.entry_date)} ; Value ${sig.business_value_score}/5 ; ${escapeHtml(sig.signal_type)}</div>
              </div>
              <button type="button" class="btn btn-soft btn-sm" data-signal-resolve="${escapeHtml(sig.id)}">${escapeHtml(sig.status)}</button>
            </div>`
          )
          .join("")
      : '<p class="muted-label">Log business ideas or client observations to build your opportunity pipeline.</p>';

    const wb = data.wins.concat(data.blockers);
    $("biz-wins-blockers").innerHTML = wb.length
      ? wb
          .map(
            (sig) => `
            <div class="signal-row">
              <div>
                <strong>${escapeHtml(sig.title)}</strong>
                <div class="muted-label">${escapeHtml(sig.entry_date)} ; ${escapeHtml(sig.signal_type)}</div>
              </div>
              <span class="signal-chip">${escapeHtml(sig.status)}</span>
            </div>`
          )
          .join("")
      : '<p class="muted-label">No wins or blockers logged yet.</p>';

    $("decisions-list").innerHTML = data.decisions.length
      ? data.decisions
          .map(
            (d) => `
            <div class="signal-row">
              <div>
                <strong>${escapeHtml(d.title)}</strong>
                <div class="muted-label">Confidence ${d.confidence_score}/10 ; Review ${escapeHtml(d.review_date)} ; Status: ${escapeHtml(d.status)}</div>
                ${d.actual_outcome ? `<div class="muted-label">Outcome (${d.outcome_score}/5): ${escapeHtml(d.actual_outcome)}</div>` : ""}
              </div>
              ${d.status !== "reviewed" ? `<button type="button" class="btn btn-secondary btn-sm" data-review-dec="${escapeHtml(d.id)}">Score</button>` : '<span class="signal-chip">Reviewed</span>'}
            </div>`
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
      (p) => `<button type="button" class="pattern-tile ${studio.pattern === p.id ? "active" : ""}" data-pattern-pick="${escapeHtml(p.id)}">${escapeHtml(p.name)}</button>`
    )
    .join("");

  $("banner-grid").innerHTML = banners
    .map((b) => {
      const style = b.url === "gradient"
        ? "background:linear-gradient(125deg, var(--primary), var(--accent), var(--secondary));"
        : `background-image:url('${escapeHtml(b.url)}');`;
      return `
        <button type="button" class="banner-tile ${studio.banner === b.url ? "active" : ""}" data-banner-pick="${escapeHtml(b.url)}">
          <div class="banner-thumb" style="${style}"></div>
          <span>${escapeHtml(b.name)}</span>
        </button>`;
    })
    .join("");

  const pillars = state.user.pillars_config || [];
  $("pillar-editor-grid").innerHTML = pillars
    .map(
      (p, idx) => `
      <div class="pillar-edit-card">
        <input type="color" value="${escapeHtml(p.color)}" data-pillar-color="${idx}">
        <input type="text" value="${escapeHtml(p.name)}" data-pillar-name="${idx}" maxlength="40">
      </div>`
    )
    .join("");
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
    };
  });

  $("btn-save-capture").onclick = saveCapture;
  $("btn-voice").onclick = toggleVoiceCapture;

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
      $(`v-${k}`).textContent = ev.target.value;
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
      savePulse(list);
    }
  };

  $("captures-list").onclick = async (ev) => {
    const id = ev.target.dataset.delCapture;
    if (!id) return;
    try {
      await api(`/api/journal/captures/${id}`, { method: "DELETE" });
      toast("Entry removed.");
      loadChapter();
    } catch (err) {
      toast(err.message);
    }
  };

  document.querySelectorAll("#analytics-window .seg-btn").forEach((btn) => {
    btn.onclick = () => {
      state.analyticsDays = parseInt(btn.dataset.days, 10);
      document.querySelectorAll("#analytics-window .seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
      loadPersonalAnalytics();
    };
  });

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

  $("biz-ideas-list").onclick = async (ev) => {
    const id = ev.target.dataset.signalResolve;
    if (!id) return;
    const next = ev.target.textContent === "resolved" ? "active" : "resolved";
    try {
      await api(`/api/journal/signals/${id}`, { method: "PATCH", body: JSON.stringify({ status: next }) });
      loadBusinessCockpit();
    } catch (err) {
      toast(err.message);
    }
  };

  $("decisions-list").onclick = async (ev) => {
    const id = ev.target.dataset.reviewDec;
    if (!id) return;
    const actual = window.prompt("Record the actual outcome:");
    if (!actual) return;
    const score = parseInt(window.prompt("Rate outcome from 1 to 5:", "4") || "4", 10);
    try {
      await api(`/api/journal/decisions/${id}/review`, {
        method: "PATCH",
        body: JSON.stringify({ actual_outcome: actual, outcome_score: Math.max(1, Math.min(5, score)) }),
      });
      toast("Decision reviewed.");
      loadBusinessCockpit();
    } catch (err) {
      toast(err.message);
    }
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

  $("pillar-editor-grid").oninput = (ev) => {
    const cIdx = ev.target.dataset.pillarColor;
    const nIdx = ev.target.dataset.pillarName;
    if (cIdx != null) state.user.pillars_config[parseInt(cIdx, 10)].color = ev.target.value;
    if (nIdx != null) {
      const idx = parseInt(nIdx, 10);
      state.user.pillars_config[idx].name = ev.target.value;
      state.user.pillars_config[idx].short = ev.target.value.split(" ")[0] || ev.target.value;
    }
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
