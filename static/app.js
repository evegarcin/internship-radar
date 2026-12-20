/* Radar — frontend. Vanilla JS, no build step. */
(() => {
  "use strict";

  // ---------------------------------------------------------------------------
  // Constants + tiny helpers
  // ---------------------------------------------------------------------------
  const CATEGORIES = [
    "Data & Analytics",
    "AI & Machine Learning",
    "Actuarial & Insurance",
    "Quant & Finance",
    "Business & Strategy",
    "Product & Tech",
    "Other",
  ];
  const CAT_META = {
    "Data & Analytics": { cls: "cat-data", dot: "#e0527d", bg: "#fbedf2", fg: "#b03560",
      desc: "Data analysts, BI, statistics and reporting roles where R, SQL and rigorous thinking do the heavy lifting." },
    "AI & Machine Learning": { cls: "cat-ai", dot: "#cf5f86", bg: "#fbeef3", fg: "#a13b61",
      desc: "Data science and ML teams where your TensorFlow project and statistical foundation stand out." },
    "Actuarial & Insurance": { cls: "cat-actuarial", dot: "#c24472", bg: "#fae9ef", fg: "#9a2e58",
      desc: "Actuarial, insurance and risk roles — strong fits even before your first exam." },
    "Quant & Finance": { cls: "cat-quant", dot: "#ae6a82", bg: "#f9edf2", fg: "#8a4260",
      desc: "Markets, investment, quant and financial analytics roles that reward a statistics mind." },
    "Business & Strategy": { cls: "cat-business", dot: "#8a7f85", bg: "#f4f1f2", fg: "#62595e",
      desc: "Strategy, consulting, business analyst and operations roles with a quantitative edge." },
    "Product & Tech": { cls: "cat-tech", dot: "#cc8aa1", bg: "#f9f0f4", fg: "#955e72",
      desc: "Product, technical analyst and software-adjacent roles where your data skills are central." },
    "Other": { cls: "cat-other", dot: "#a69ea2", bg: "#f4f1f2", fg: "#777176", desc: "Other matches." },
  };
  const SIDE_CATS = CATEGORIES.filter((c) => c !== "Other");
  const USE_BRAND_LOGOS = false; // neutral graphite + muted rose tiles for the calm iOS look
  const LOGO_PALETTE = [
    ["#3a3337", "#ffffff"], ["#e0527d", "#ffffff"], ["#9a8d92", "#ffffff"],
    ["#7b6b73", "#ffffff"], ["#ca6f8b", "#ffffff"], ["#4d464a", "#ffffff"],
    ["#e0a3b6", "#262326"], ["#b65a77", "#ffffff"], ["#7a6a72", "#ffffff"],
    ["#cf8fa3", "#262326"], ["#8c7f85", "#ffffff"], ["#51484d", "#ffffff"],
  ];
  const LOGO_OVERRIDES = {
    "Royal Bank of Canada": { t: "RBC", bg: "#007aff", fg: "#ffffff" },
    "RBC": { t: "RBC", bg: "#007aff", fg: "#ffffff" },
    "Bank of Montreal": { t: "BMO", bg: "#0057b8", fg: "#ffffff" },
    "BMO": { t: "BMO", bg: "#0057b8", fg: "#ffffff" },
    "Scotiabank": { t: "S", bg: "#d70036", fg: "#ffffff" },
    "TD": { t: "TD", bg: "#248a3d", fg: "#ffffff" },
    "CN": { t: "CN", bg: "#c8102e", fg: "#ffffff" },
    "KPMG": { t: "KPMG", bg: "#00338d", fg: "#ffffff" },
    "PwC": { t: "PwC", bg: "#1c1c1e", fg: "#ffffff" },
    "CGI": { t: "CGI", bg: "#c8102e", fg: "#ffffff" },
    "Deloitte": { t: "D.", bg: "#5a8f00", fg: "#ffffff" },
    "Mackenzie Investments": { t: "MI", bg: "#0057b8", fg: "#ffffff" },
    "Capital One": { t: "C1", bg: "#b5121b", fg: "#ffffff" },
    "Amazon": { t: "A", bg: "#232f3e", fg: "#ffffff" },
    "NVIDIA": { t: "NV", bg: "#4f7a00", fg: "#ffffff" },
    "Microsoft": { t: "MS", bg: "#f2f2f7", fg: "#1c1c1e" },
    "IBM": { t: "IBM", bg: "#0057b8", fg: "#ffffff" },
    "Huawei Canada": { t: "H", bg: "#c8102e", fg: "#ffffff" },
    "Qualcomm": { t: "Q", bg: "#0066d6", fg: "#ffffff" },
    "Celestica": { t: "CE", bg: "#0f4c81", fg: "#ffffff" },
    "Manulife": { t: "M", bg: "#1f7a8c", fg: "#ffffff" },
    "Sun Life": { t: "SL", bg: "#0057b8", fg: "#ffffff" },
    "Canada Life": { t: "CL", bg: "#004b8d", fg: "#ffffff" },
    "IGM Financial": { t: "IGM", bg: "#007aff", fg: "#ffffff" },
    "Asana": { t: "A", bg: "#ff375f", fg: "#ffffff" },
    "Stripe": { t: "S", bg: "#0066d6", fg: "#ffffff" },
    "SOTI": { t: "SOTI", bg: "#3a3a3c", fg: "#ffffff" },
    "CPP Investments": { t: "CPP", bg: "#1f7a8c", fg: "#ffffff" },
    "CDPQ": { t: "CDPQ", bg: "#0f4c81", fg: "#ffffff" },
    "Mirego": { t: "MI", bg: "#2c2c2e", fg: "#ffffff" },
    "Fidelity": { t: "F", bg: "#1f7a8c", fg: "#ffffff" },
    "Trans Mountain": { t: "TM", bg: "#1f7a8c", fg: "#ffffff" },
    "Bruce Power": { t: "BP", bg: "#007aff", fg: "#ffffff" },
    "Klick Health": { t: "K", bg: "#1c1c1e", fg: "#ffffff" },
    "Sanctuary AI": { t: "SA", bg: "#2c2c2e", fg: "#ffffff" },
    "TELUS Digital": { t: "TD", bg: "#007aff", fg: "#ffffff" },
    "Kepler Communications": { t: "K", bg: "#1c1c1e", fg: "#ffffff" },
    "Activision": { t: "A", bg: "#2c2c2e", fg: "#ffffff" },
    "Demonware": { t: "D", bg: "#334155", fg: "#ffffff" },
    "Tower Research Capital": { t: "TR", bg: "#1c1c1e", fg: "#ffffff" },
    "BNP Paribas": { t: "BNP", bg: "#007aff", fg: "#ffffff" },
  };
  const SIDE_ORDER = ["coawp", "dreamwork", "simplify", "linkedin", "aplyr"];

  const state = {
    jobs: [],
    summary: null,
    profile: null,
    candidate: null,
    candidates: [],
    candidateId: (() => { try { return localStorage.getItem("radar.candidateId") || null; } catch (_) { return null; } })(),
    sync: null,
    loaded: false,
    feedVersion: null,
    lastFinishedAt: null,
    firstLoadDone: false,
    pollTimer: null,
    polling: false,
    manualSync: false,
    view: { nav: "discover", category: "", strongOnly: false, query: "", location: "all", sort: "best" },
    detail: { id: null, job: null, fetching: false, error: "", seq: 0, returnFocus: null },
    modalsOpen: new Set(),
    profileData: null,
    profileCandidates: [],
    emptyAction: "reset",
    activityLoaded: false,
    uploadFile: null,
    uploadBusy: false,
  };

  function saveStoredCandidate(id) {
    try { if (id) localStorage.setItem("radar.candidateId", id); else localStorage.removeItem("radar.candidateId"); } catch (_) {}
  }
  function clearStoredCandidate() {
    state.candidateId = null;
    saveStoredCandidate(null);
  }
  function apiUrl(path) {
    if (!state.candidateId) return path;
    return path + (path.includes("?") ? "&" : "?") + "candidate_id=" + encodeURIComponent(state.candidateId);
  }
  function isCandidateBusy(cand) {
    return !!cand && (cand.scoring_status === "pending" || cand.scoring_status === "scoring");
  }
  function firstNameOf(name) {
    const s = String(name || "").trim();
    return s ? s.split(/\s+/)[0] : "there";
  }

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const esc = (v) => String(v == null ? "" : v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const icon = (name, cls = "") => `<svg class="${cls}" aria-hidden="true"><use href="#i-${name}"/></svg>`;
  const pad2 = (n) => String(n).padStart(2, "0");
  const catMeta = (cat) => CAT_META[cat] || CAT_META["Other"];

  function band(score) {
    if (score == null) return { key: "weak", label: "Unscored" };
    if (score >= 85) return { key: "exceptional", label: "Exceptional" };
    if (score >= 75) return { key: "strong", label: "Strong" };
    if (score >= 62) return { key: "good", label: "Good" };
    if (score >= 48) return { key: "stretch", label: "Stretch" };
    return { key: "weak", label: "Weak" };
  }

  function logoFor(company) {
    const c = String(company || "").trim();
    if (USE_BRAND_LOGOS && LOGO_OVERRIDES[c]) return LOGO_OVERRIDES[c];
    let h = 0;
    for (let i = 0; i < c.length; i++) h = (h * 31 + c.charCodeAt(i)) >>> 0;
    const pal = LOGO_PALETTE[h % LOGO_PALETTE.length];
    const cleaned = c.replace(/\b(inc\.?|ltd\.?|corp\.?|corporation|company|co\.?|group|canada|limited|llc)\b/gi, " ").replace(/[^A-Za-z0-9À-ÿ ]/g, " ").trim();
    const words = cleaned.split(/\s+/).filter(Boolean);
    let t;
    if (!words.length) t = "•";
    else if (words.length === 1) {
      const w = words[0];
      t = (w.length <= 4 && w === w.toUpperCase() ? w : w.slice(0, 2)).toUpperCase();
    } else {
      t = (words[0][0] + words[1][0]).toUpperCase();
    }
    return { t, bg: pal[0], fg: pal[1] };
  }

  function logoTile(company, extra = "") {
    const l = logoFor(company);
    const small = l.t.length >= 4 ? "font-size:10.5px" : l.t.length === 3 ? "font-size:12px" : "";
    return `<div class="logo-tile ${extra}" style="background:${l.bg};color:${l.fg};${small}" aria-hidden="true">${esc(l.t)}</div>`;
  }

  function postedLabel(age, postedAt) {
    if (age == null) return "Recently added";
    if (age <= 0) return "Posted today";
    if (age === 1) return "Posted yesterday";
    if (age <= 30) return `Posted ${age}d ago`;
    if (postedAt) {
      const d = new Date(postedAt + "T12:00:00");
      if (!isNaN(d)) return `Posted ${d.toLocaleDateString("en-CA", { month: "short", day: "numeric" })}`;
    }
    return `Posted ${age}d ago`;
  }

  function timeAgo(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    if (isNaN(d)) return "—";
    const s = Math.max(0, (Date.now() - d.getTime()) / 1000);
    if (s < 45) return "just now";
    if (s < 3600) return `${Math.round(s / 60)}m ago`;
    if (s < 86400) return `${Math.round(s / 3600)}h ago`;
    if (s < 86400 * 7) return `${Math.round(s / 86400)}d ago`;
    return d.toLocaleDateString("en-CA", { month: "short", day: "numeric" });
  }

  function formatLongDate(value) {
    if (!value) return "—";
    let d = null;
    if (/^\d{4}-\d{2}-\d{2}/.test(value)) d = new Date(value.slice(0, 10) + "T12:00:00");
    else d = new Date(value);
    if (isNaN(d)) return String(value);
    return d.toLocaleDateString("en-CA", { month: "long", day: "numeric", year: "numeric" });
  }

  function lengthLabel(lengths) {
    const a = (lengths || []).filter((n) => n != null && n !== "");
    if (!a.length) return "";
    if (a.length === 1) return `${a[0]} month${Number(a[0]) === 1 ? "" : "s"}`;
    return `${a.join(" / ")} months`;
  }

  function toast(message, kind = "info") {
    const root = $("#toastRoot");
    const el = document.createElement("div");
    el.className = `toast ${kind}`;
    const ico = kind === "success" ? "check-circle" : kind === "warn" ? "alert" : "sparkles";
    el.innerHTML = `${icon(ico)}<span>${esc(message)}</span>`;
    root.appendChild(el);
    setTimeout(() => {
      el.classList.add("out");
      setTimeout(() => el.remove(), 280);
    }, 3600);
  }

  function truncate(s, n) {
    s = String(s || "");
    return s.length > n ? s.slice(0, n - 1).trimEnd() + "…" : s;
  }

  // ---------------------------------------------------------------------------
  // Filtering / sorting
  // ---------------------------------------------------------------------------
  function searchable(job) {
    return [
      job.company, job.title, job.location, job.work_mode, job.category,
      job.reason, ...(job.strengths || []), ...(job.gaps || []),
      ...(job.locations || []), ...(job.terms || []),
    ].join(" ").toLowerCase();
  }

  function matchesLocation(job, filter) {
    if (filter === "all") return true;
    const text = `${job.primary_location || ""} ${(job.locations || []).join(" ")} ${job.work_mode || ""}`.toLowerCase();
    if (filter === "outside") return job.country !== "CA";
    if (filter === "Remote") return job.work_mode === "Remote" || /\bremote\b/.test(text);
    const map = {
      "Nova Scotia": ["ns", "nova scotia", "halifax", "dartmouth", "bedford", "truro", "wolfville", "sydney"],
      "Ontario": ["on", "ontario", "toronto", "ottawa", "mississauga", "waterloo", "kitchener", "markham", "hamilton", "london", "brampton", "oakville", "vaughan", "richmond hill", "north york", "windsor", "oshawa", "barrie", "guelph", "kingston", "sudbury", "thunder bay", "kanata"],
      "Quebec": ["qc", "quebec", "québec", "montreal", "montréal", "laval", "gatineau", "sherbrooke", "brossard", "longueuil", "saint-laurent", "pointe-claire"],
      "British Columbia": ["bc", "british columbia", "vancouver", "victoria", "burnaby", "surrey", "richmond", "kelowna", "abbotsford", "kamloops"],
      "Alberta": ["ab", "alberta", "calgary", "edmonton", "red deer", "lethbridge", "fort mcmurray", "airdrie"],
    };
    const needles = map[filter] || [];
    const locTokens = (job.location || "").toLowerCase().split(/[,\s]+/);
    return job.province === (filter === "Nova Scotia" ? "NS" : filter === "Ontario" ? "ON" : filter === "Quebec" ? "QC" : filter === "British Columbia" ? "BC" : "AB") ||
      needles.some((n) => n.length <= 2 ? locTokens.includes(n) : text.includes(n));
  }

  function filteredJobs() {
    const v = state.view;
    const qTokens = v.query.trim().toLowerCase().split(/\s+/).filter(Boolean);
    let list = state.jobs.filter((j) => {
      if (v.nav === "saved" && !j.saved) return false;
      if (v.nav === "applied" && !j.applied) return false;
      if (v.nav === "visa" && !(j.country !== "CA" && j.sponsorship === "confirmed")) return false;
      if (v.category && j.category !== v.category) return false;
      if (v.strongOnly && (j.match_score || 0) < 75) return false;
      if (!matchesLocation(j, v.location)) return false;
      if (qTokens.length) {
        const hay = searchable(j);
        if (!qTokens.every((t) => hay.includes(t))) return false;
      }
      return true;
    });
    const sort = v.sort;
    list = list.slice().sort((a, b) => {
      if (sort === "match") {
        return (b.match_score - a.match_score) || (b.rank_score - a.rank_score) || ((a.age_days ?? 999) - (b.age_days ?? 999));
      }
      if (sort === "newest") {
        return ((a.age_days ?? 9999) - (b.age_days ?? 9999)) || (b.match_score - a.match_score) || (b.rank_score - a.rank_score);
      }
      return (b.rank_score - a.rank_score) || (b.match_score - a.match_score) || ((a.age_days ?? 999) - (b.age_days ?? 999)) || a.company.localeCompare(b.company);
    });
    return list;
  }

  function hasNonDefaultFilters() {
    const v = state.view;
    return v.nav !== "discover" || !!v.category || v.strongOnly || !!v.query.trim() || v.location !== "all" || v.sort !== "best";
  }

  function sourceLabel(source) {
    return {
      coawp: "Canadian Internships 2027",
      dreamwork: "Open Tech Internships 2027",
      simplify: "Simplify / Pitt CSC",
      linkedin: "LinkedIn Jobs",
      aplyr: "Aplyr Summer 2027",
    }[source] || source || "Tracker";
  }

  // ---------------------------------------------------------------------------
  // Initial load + polling
  // ---------------------------------------------------------------------------
  async function init() {
    bindEvents();
    setHeroGreeting();
    renderSkeletons();
    await loadFeed({ initial: true });
    schedulePoll(900);
  }

  async function loadFeed({ initial = false, fromPoll = false, candidateSwitch = false, becameReady = false } = {}) {
    try {
      let res = await fetch(apiUrl("/api/feed"), { cache: "no-store" });
      if (res.status === 404 && state.candidateId) {
        // Stored candidate no longer exists (removed / different DB) — fall back to default.
        clearStoredCandidate();
        res = await fetch("/api/feed", { cache: "no-store" });
      }
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      const prevFinished = state.lastFinishedAt;
      state.jobs = data.jobs || [];
      state.summary = data.summary || null;
      state.feed = data;
      state.loaded = true;
      state.candidate = data.candidate || data.profile || null;
      if (state.candidate && state.candidate.id) {
        state.candidateId = state.candidate.id;
        saveStoredCandidate(state.candidate.id);
      }
      state.candidates = data.candidates || state.candidates || [];
      state.feedVersion = data.sync ? data.sync.version : null;
      const newFinished = data.sync && data.sync.last_sync ? data.sync.last_sync.finished_at : null;
      state.lastFinishedAt = newFinished || null;
      applySyncUI(data.sync);
      renderAll();
      if (becameReady) {
        toast("Your personalized feed is ready", "success");
      } else if (fromPoll && !candidateSwitch && prevFinished && newFinished && prevFinished !== newFinished) {
        const last = data.sync.last_sync || {};
        if (last.added > 0) toast(`${last.added} new role${last.added === 1 ? "" : "s"} added to your radar`, "success");
        else if ((last.errors || []).length) toast("Sync finished with a few source hiccups — your feed is up to date", "warn");
        else toast("You're up to date — no new matches right now", "info");
      }
      // Deep link (#job/<id>) after first load / candidate switch.
      if (!state.detail.id) {
        const m = location.hash.match(/^#job\/([a-f0-9]+)/);
        if (m) openDetail(m[1], { pushHash: false });
      }
    } catch (err) {
      state.loaded = true;
      if (!state.jobs.length) renderAll();
      if (!fromPoll) toast("Couldn't reach the local Radar server. Is python app.py still running?", "warn");
    }
  }

  function schedulePoll(ms) {
    clearTimeout(state.pollTimer);
    state.pollTimer = setTimeout(pollStatus, ms);
  }

  async function pollStatus() {
    if (state.polling) return;
    state.polling = true;
    let next = 15000;
    const polledId = state.candidateId;
    let fellBack = false;
    try {
      let res = await fetch(apiUrl("/api/status"), { cache: "no-store" });
      if (res.status === 404 && polledId) {
        clearStoredCandidate();
        fellBack = true;
        res = await fetch("/api/status", { cache: "no-store" });
      }
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      // Ignore stale responses if the user switched candidates mid-request.
      if (!fellBack && state.candidateId !== polledId) { next = 400; return; }
      const running = data.status && data.status.state === "running";
      const candBusy = isCandidateBusy(data.candidate);
      const prevBusy = isCandidateBusy(state.candidate);
      // While processing, keep the local candidate progress fresh for the processing screen.
      if (candBusy && data.candidate && state.candidate && data.candidate.id === state.candidate.id) {
        state.candidate = data.candidate;
      }
      applySyncUI(data);
      if (data.version !== state.feedVersion && !running && !candBusy) {
        await loadFeed({ fromPoll: true, becameReady: prevBusy && data.candidate && data.candidate.scoring_status === "ready" });
      } else if (!state.loaded) {
        await loadFeed({ fromPoll: true });
      }
      // Keep a running sync's / candidate-scoring progress fresh on the page too.
      if (running || candBusy) updateWarmupEmptyState();
      if (running || candBusy || state.manualSync) next = 1300;
      else if (data.status && data.status.state === "error") next = 8000;
    } catch (err) {
      next = 8000;
    } finally {
      state.polling = false;
      schedulePoll(next);
    }
  }

  function applySyncUI(sync) {
    if (!sync) return;
    const status = sync.status || {};
    const last = sync.last_sync || {};
    const sources = sync.sources || {};
    const cand = sync.candidate || state.candidate || null;
    const running = status.state === "running";
    const stateErr = status.state === "error";
    const candBusy = isCandidateBusy(cand);
    if (!running && !candBusy && state.manualSync) state.manualSync = false;

    // Sidebar live card
    const pulse = $("#livePulse");
    const title = $("#liveTitle");
    const sub = $("#liveSub");
    const iconEl = $("#liveRefreshIcon");
    pulse.classList.toggle("busy", running || candBusy);
    pulse.classList.toggle("bad", stateErr || (!running && cand && cand.scoring_status === "failed"));
    iconEl.classList.toggle("spinning", running || candBusy);
    const okSources = SIDE_ORDER.filter((k) => sources[k] && sources[k].ok).length;
    if (running) {
      const phase = status.phase || "fetching";
      title.textContent = phase === "scoring" ? "Scoring new roles" : phase === "hydrating" ? "Fetching postings" : phase === "validating" ? "Verifying postings" : phase === "visa" ? "Running visa checks" : "Checking live sources";
      sub.textContent = status.message || "Syncing…";
    } else if (candBusy) {
      const scored = cand.scoring_scored || 0;
      const total = cand.scoring_total || 0;
      title.textContent = "Building your matches";
      sub.textContent = total ? `${scored} of ${total} roles scored…` : (cand.scoring_message || "Reading your resume…");
    } else if (stateErr) {
      title.textContent = "Sync needs attention";
      sub.textContent = status.message || "Click to see sync log";
    } else {
      title.textContent = "Live monitoring";
      sub.textContent = last.finished_at ? `${okSources} sources · synced ${timeAgo(last.finished_at)}` : "Waiting for first sync";
    }

    // Top sync bar (shows global sync or personal candidate scoring progress)
    const bar = $("#syncBar");
    bar.hidden = !(running || candBusy);
    if (running) $("#syncBarText").textContent = status.message || "Syncing live sources…";
    else if (candBusy) $("#syncBarText").textContent = cand.scoring_message || `Matching your resume to live roles… ${cand.scoring_scored || 0}/${cand.scoring_total || 0}`;

    // Refresh button: disabled while a global sync or candidate scoring is running.
    const btn = $("#heroRefreshBtn");
    if (btn) {
      const busy = running || candBusy;
      btn.disabled = busy;
      const span = btn.querySelector("span");
      const svg = btn.querySelector("svg");
      if (span) span.textContent = running ? "Refreshing…" : candBusy ? "Scoring…" : "Refresh feed";
      if (svg) svg.classList.toggle("spinning", busy);
    }
    state.sync = sync;

    // Eyebrow date + synced suffix
    const eb = $("#heroEyebrow");
    if (eb) {
      const d = new Date();
      const date = d.toLocaleDateString("en-CA", { weekday: "long", month: "long", day: "numeric" });
      eb.textContent = running ? `${date} · Syncing now` : candBusy ? `${date} · Building your matches` : last.finished_at ? `${date} · Updated ${timeAgo(last.finished_at)}` : date;
    }

    // Empty/processing state updates
    if (!state.loaded || !state.jobs.length) {
      updateWarmupEmptyState();
    }
  }

  async function triggerSync() {
    if (state.manualSync) return;
    state.manualSync = true;
    try {
      const res = await fetch("/api/sync", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
      let data = {};
      try { data = await res.json(); } catch (_) {}
      if (res.status === 202 && data.accepted) {
        toast("Checking live trackers for new roles…", "info");
        applySyncUI({
          ...(state.sync || {}),
          status: { state: "running", phase: "fetching", message: "Checking live internship trackers…" },
        });
      } else {
        // Already running — attach to its progress.
        state.manualSync = true;
        if (state.sync) applySyncUI({ ...state.sync, status: { ...(state.sync.status || {}), state: "running", message: "Sync already in progress…" } });
      }
      schedulePoll(500);
    } catch (err) {
      state.manualSync = false;
      toast("Couldn't start a refresh. Check that the local server is running.", "warn");
    }
  }

  function setHeroGreeting() {
    const h = new Date().getHours();
    const greet = h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
    const name = state.candidate ? firstNameOf(state.candidate.name) : "Demo";
    $("#heroTitle").innerHTML = `${greet}, ${esc(name)}. <em>Let's find your summer.</em>`;
  }

  // ---------------------------------------------------------------------------
  // Rendering: feed
  // ---------------------------------------------------------------------------
  function renderSkeletons() {
    const sk = Array.from({ length: 4 }, () => `
      <div class="skeleton-card" aria-hidden="true">
        <div class="sk sk-logo"></div>
        <div class="sk-body">
          <div class="sk sk-line w30"></div>
          <div class="sk sk-line h20 w60"></div>
          <div class="sk sk-line w45"></div>
          <div class="sk sk-line big"></div>
          <div class="sk sk-line w80"></div>
        </div>
        <div class="sk sk-ring"></div>
      </div>`).join("");
    $("#jobList").innerHTML = sk;
  }

  function renderAll() {
    renderCandidateUI();
    renderSidebar();
    renderHeroBits();
    renderStats();
    renderControlsState();
    renderPills();
    renderFeedContent();
  }

  function renderCandidateUI() {
    const c = state.candidate || {};
    const name = c.name || "Candidate";
    const initials = c.initials || (firstNameOf(name).slice(0, 2) || "?").toUpperCase();
    const avatar = $("#profileAvatar"); if (avatar) avatar.textContent = initials;
    const mobileAvatar = $("#mobileProfileBtn"); if (mobileAvatar) mobileAvatar.textContent = initials;
    const nameEl = $("#profileName"); if (nameEl) nameEl.textContent = name;
    const headEl = $("#profileHeadline"); if (headEl) headEl.textContent = c.headline || "Personalized matches";
    const profileBtn = $("#openProfile");
    if (profileBtn) profileBtn.setAttribute("aria-label", `View ${name}'s resume profile and switch candidates`);
    setHeroGreeting();
  }

  function counts() {
    const jobs = state.jobs;
    const byCat = {};
    for (const c of CATEGORIES) byCat[c] = 0;
    for (const j of jobs) byCat[j.category] = (byCat[j.category] || 0) + 1;
    return {
      total: jobs.length,
      strong: jobs.filter((j) => j.match_score >= 75).length,
      saved: jobs.filter((j) => j.saved).length,
      applied: jobs.filter((j) => j.applied).length,
      visa: jobs.filter((j) => j.country !== "CA" && j.sponsorship === "confirmed").length,
      byCat,
    };
  }

  function renderSidebar() {
    const c = counts();
    const v = state.view;
    $("#navDiscoverCount").textContent = c.total;
    $("#navSavedCount").textContent = c.saved;
    $("#navAppliedCount").textContent = c.applied;
    $("#navVisaCount").textContent = c.visa;
    $$(".side-nav .nav-item[data-nav]").forEach((el) => {
      const nav = el.dataset.nav;
      const active = nav === v.nav;
      el.classList.toggle("active", active);
    });
    // Saved / Applied icons swap to filled when active.
    $("#navSaved .nav-ico").innerHTML = icon(v.nav === "saved" ? "bookmark-filled" : "bookmark");
    const html = SIDE_CATS.map((cat) => {
      const m = catMeta(cat);
      const active = v.nav === "discover" && v.category === cat;
      return `<button class="nav-item ${active ? "active" : ""}" data-side-cat="${esc(cat)}" aria-pressed="${active}">
        <span class="side-cat-dot" style="background:${m.dot}"></span>
        <span class="nav-label">${esc(cat)}</span>
        <span class="nav-count">${c.byCat[cat] || 0}</span>
      </button>`;
    }).join("");
    $("#sideCategories").innerHTML = html;
  }

  function renderHeroBits() {
    const jobCount = state.jobs.length;
    $("#radarTopScore").textContent = jobCount ? state.jobs.reduce((m, j) => Math.max(m, j.match_score || 0), 0) : "—";
    const okSources = state.sync && state.sync.sources ? SIDE_ORDER.filter((k) => state.sync.sources[k] && state.sync.sources[k].ok).length : 0;
    $("#chipScored").textContent = jobCount ? `${jobCount} roles scored · ${okSources || 4} sources` : "Scoring roles…";
  }

  function summaryCounts() {
    const jobs = state.jobs;
    const top = jobs.reduce((m, j) => Math.max(m, j.match_score || 0), 0);
    const strong = jobs.filter((j) => j.match_score >= 75).length;
    const newWeek = jobs.filter((j) => j.age_days != null && j.age_days <= 7).length;
    const topJob = jobs.reduce((best, j) => (!best || j.match_score > best.match_score ? j : best), null);
    return { top, strong, newWeek, live: jobs.length, topJob };
  }

  function renderStats() {
    const s = summaryCounts();
    $("#statTop").textContent = s.live ? s.top : "—";
    $("#statTopNote").textContent = s.topJob ? `${s.topJob.company} · ${s.topJob.category}` : "Checking your best fit…";
    $("#statStrong").textContent = s.strong;
    $("#statNew").textContent = s.newWeek;
    $("#statLive").textContent = s.live;
    const okSources = state.sync && state.sync.sources ? SIDE_ORDER.filter((k) => state.sync.sources[k] && state.sync.sources[k].ok).length : 0;
    $("#statLiveNote").textContent = okSources ? `Eligible matches across ${okSources} live sources` : "Eligible matches in your feed";
  }

  function renderControlsState() {
    const v = state.view;
    const search = $("#searchInput");
    if (document.activeElement !== search && search.value !== v.query) search.value = v.query;
    $("#locationSelect").value = v.location;
    $("#sortSelect").value = v.sort;
  }

  function pillDefs() {
    const c = counts();
    const v = state.view;
    const defs = [];
    defs.push({ key: "all", label: "All roles", count: c.total, active: v.nav === "discover" && !v.category && !v.strongOnly });
    defs.push({ key: "strong", label: "Strong 75+", count: c.strong, active: v.strongOnly, star: true });
    for (const cat of SIDE_CATS) {
      defs.push({ key: `cat:${cat}`, label: cat, count: c.byCat[cat] || 0, active: v.category === cat, dot: catMeta(cat).dot });
    }
    defs.push({ key: "visa", label: "Outside Canada", count: c.visa, active: v.nav === "visa", globe: true });
    return defs;
  }

  function renderPills() {
    const html = pillDefs().map((p) => {
      const ico = p.star ? icon("sparkles", "pill-star") : p.globe ? icon("globe") : p.dot ? `<span class="cat-dot" style="background:${p.dot}"></span>` : "";
      return `<button class="pill ${p.active ? "active" : ""}" data-pill="${esc(p.key)}" aria-pressed="${p.active}">
        ${ico}<span>${esc(p.label)}</span><span class="pill-count">${p.count}</span>
      </button>`;
    }).join("");
    $("#pillRow").innerHTML = html;
  }

  function feedHeading(list) {
    const v = state.view;
    const c = counts();
    let title = "Top matches for you";
    let sub = "Ranked by match score (82%) and how recently the role was posted (18%).";
    if (v.nav === "saved") {
      title = "Saved roles";
      sub = "Roles you bookmarked — your shortlist for when you're ready to apply.";
    } else if (v.nav === "applied") {
      title = "Your applications";
      sub = "Roles you've marked as applied to. Keep the streak going.";
    } else if (v.nav === "visa") {
      title = "Outside Canada · visa sponsored";
      sub = "Only roles whose own posting explicitly offers visa sponsorship — never citizenship-only roles or H-1B-history guesses.";
    } else if (v.category) {
      title = v.category;
      sub = catMeta(v.category).desc;
    } else if (v.strongOnly) {
      title = "Strong matches";
      sub = "Roles scoring 75 or higher — the ones most worth your time right now.";
    }
    if (v.query.trim() && v.nav !== "saved" && v.nav !== "applied" && v.nav !== "visa" && !v.category && !v.strongOnly) {
      title = `Results for “${truncate(v.query.trim(), 42)}”`;
      sub = "Searching titles, companies, locations, fit notes and skills.";
    } else if (v.query.trim()) {
      sub += ` Filtered by “${truncate(v.query.trim(), 28)}”.`;
    }
    const locLabel = { "all": "", "Nova Scotia": "Nova Scotia", "Ontario": "Ontario", "Quebec": "Quebec", "British Columbia": "British Columbia", "Alberta": "Alberta", "Remote": "Remote", "outside": "Outside Canada" }[v.location] || "";
    if (v.location !== "all" && v.nav !== "visa") sub += ` · ${locLabel}`;
    if (v.sort === "match") sub = "Sorted by pure match score, best first.";
    if (v.sort === "newest") sub = "Sorted by most recently posted first.";
    return { title, sub };
  }

  function renderActiveFilters() {
    const v = state.view;
    const chips = [];
    if (v.query.trim()) chips.push({ k: "query", label: `Search: ${truncate(v.query.trim(), 28)}` });
    if (v.location !== "all") {
      const lbl = { "all": "", "Nova Scotia": "Nova Scotia", "Ontario": "Ontario", "Quebec": "Quebec", "British Columbia": "British Columbia", "Alberta": "Alberta", "Remote": "Remote", "outside": "Outside Canada" }[v.location] || v.location;
      chips.push({ k: "location", label: lbl });
    }
    if (v.category) chips.push({ k: "category", label: v.category });
    if (v.strongOnly) chips.push({ k: "strong", label: "Strong 75+" });
    if (v.nav === "saved") chips.push({ k: "nav", label: "Saved only" });
    if (v.nav === "applied") chips.push({ k: "nav", label: "Applied only" });
    if (v.nav === "visa") chips.push({ k: "nav", label: "Outside Canada" });
    if (v.sort !== "best") chips.push({ k: "sort", label: v.sort === "match" ? "Sort: match score" : "Sort: newest" });
    const box = $("#activeFilters");
    if (!chips.length) {
      box.hidden = true;
      box.innerHTML = "";
      return;
    }
    box.hidden = false;
    box.innerHTML = chips.map((c) => `<span class="filter-chip">${esc(c.label)}<button type="button" data-clear-filter="${esc(c.k)}" aria-label="Remove ${esc(c.label)} filter">${icon("x")}</button></span>`).join("") +
      `<button type="button" class="filter-chip clear-all" data-clear-filter="all">Clear all</button>`;
  }

  function jobCard(job, idx) {
    const cm = catMeta(job.category);
    const b = band(job.match_score);
    const loc = job.location || "Canada";
    const lengths = lengthLabel(job.lengths);
    const newBadge = (job.age_days != null && job.age_days <= 2) ? `<span class="badge badge-new">New</span>` : "";
    const appliedBadge = job.applied ? `<span class="badge badge-applied">Applied</span>` : "";
    const termText = job.summer_term === "Flexible/Unclear" ? "Summer '27 · term flexible" : (job.summer_term || "Summer 2027");
    const salaryText = job.salary || "Pay not disclosed";
    const paySourceTip = job.salary ? (job.salary_source === "listing" ? "Pay as listed on the job board" : "Pay stated in the posting") : "No pay figure was stated in the listing or posting";
    const meta = [];
    meta.push(`<span class="meta-item" title="${esc((job.locations || []).join(" · ") || loc)}">${icon("map-pin")}<span>${esc(loc)}</span></span>`);
    meta.push(`<span class="meta-item pay ${job.salary ? "has-pay" : "no-pay"}" title="${esc(paySourceTip)}">${icon("dollar")}<span>${esc(salaryText)}</span></span>`);
    if (job.work_mode) meta.push(`<span class="meta-item">${icon("briefcase")}<span>${esc(job.work_mode)}</span></span>`);
    if (lengths) meta.push(`<span class="meta-item">${icon("clock")}<span>${esc(lengths)}</span></span>`);
    meta.push(`<span class="meta-item term">${icon("calendar")}<span>${esc(termText)}</span></span>`);
    const tags = [];
    tags.push(`<span class="tag ${cm.cls}" style="background:${cm.bg};color:${cm.fg}"><span class="dot"></span>${esc(job.category)}</span>`);
    if (job.country !== "CA") tags.push(`<span class="tag visa">${icon("shield-check")}Visa sponsorship confirmed</span>`);
    if (job.validation_status === "open") tags.push(`<span class="tag verified" title="${esc(job.validation_note || "Live posting responded")}">${icon("shield-check")}Verified open${job.validated_at ? ` · ${esc(timeAgo(job.validated_at))}` : ""}</span>`);
    else if (job.validation_status === "unknown" || job.validation_status === "unchecked") tags.push(`<span class="tag soft tag-unverified" title="Radar couldn't automatically confirm this posting is still open — use the link to check on the employer site.">${icon("alert")}Check posting</span>`);
    const reason = (job.reason || "").trim();
    return `<article class="job-card ${job.applied ? "is-applied" : ""}" data-id="${esc(job.id)}" style="--i:${Math.min(idx, 10)}">
      <div class="job-rank">${pad2(job.rank || idx + 1)}</div>
      ${logoTile(job.company)}
      <div class="job-body">
        <div class="job-head">
          <div class="job-head-left">
            <div class="company-line">
              <span class="company-name">${esc(job.company)}</span>
              <span class="dot-sep">·</span>
              <span class="posted-line">${esc(postedLabel(job.age_days, job.posted_at))}</span>
              ${newBadge}${appliedBadge}
            </div>
            <button class="job-title-btn" type="button" data-action="open" data-id="${esc(job.id)}">${esc(job.title)}</button>
            <div class="meta-line">${meta.join("")}</div>
          </div>
          <div class="score-col" title="Match score: ${job.match_score} out of 100">
            <div class="score-ring band-${b.key}" style="--p:${job.match_score}"><span>${job.match_score}</span></div>
            <span class="score-band">${esc(b.label)}</span>
          </div>
        </div>
        ${reason ? `<div class="reason-row">${icon("sparkles")}<div class="reason-text"><span class="reason-label">Why it fits</span>${esc(reason)}</div></div>` : ""}
        <div class="job-footer">
          <div class="job-tags">${tags.join("")}</div>
          <div class="job-actions">
            <button class="icon-btn save-btn ${job.saved ? "saved" : ""}" type="button" data-action="save" data-id="${esc(job.id)}" aria-label="${job.saved ? "Remove from saved" : "Save role"}" aria-pressed="${!!job.saved}">${icon(job.saved ? "bookmark-filled" : "bookmark")}</button>
            <span class="view-link" aria-hidden="true"><span>View role</span>${icon("arrow-up-right")}</span>
          </div>
        </div>
      </div>
    </article>`;
  }

  function renderFeedContent() {
    const v = state.view;
    const list = filteredJobs();
    const { title, sub } = feedHeading(list);
    $("#feedTitle").textContent = title;
    $("#feedSub").textContent = sub;
    const baseCount = counts().total;
    $("#resultCount").textContent = list.length === baseCount ? `${list.length} role${list.length === 1 ? "" : "s"}` : `Showing ${list.length} of ${baseCount}`;

    renderActiveFilters();

    const listEl = $("#jobList");
    const emptyEl = $("#emptyState");
    if (!state.loaded) {
      renderSkeletons();
      emptyEl.hidden = true;
      return;
    }
    if (!list.length) {
      listEl.innerHTML = "";
      emptyEl.hidden = false;
      renderEmptyState();
      return;
    }
    emptyEl.hidden = true;
    listEl.innerHTML = list.map((j, i) => jobCard(j, i)).join("");
  }

  function setEmptyProgress(show, pct = 0, label = "") {
    const wrap = $("#emptyProgress");
    if (!wrap) return;
    wrap.hidden = !show;
    if (show) {
      const fill = $("#emptyProgressFill");
      if (fill) fill.style.width = `${Math.max(4, Math.min(100, pct))}%`;
      const lab = $("#emptyProgressLabel");
      if (lab) lab.textContent = label;
    }
  }

  function renderEmptyState() {
    const v = state.view;
    const c = counts();
    const cand = state.candidate || {};
    const title = $("#emptyTitle");
    const text = $("#emptyText");
    const btn = $("#emptyReset");
    const art = $(".empty-art");
    setEmptyProgress(false);
    if (!state.jobs.length) {
      const running = state.sync && state.sync.status && state.sync.status.state === "running";
      if (isCandidateBusy(cand)) {
        // A newly uploaded (or still-processing) candidate: show real scoring progress.
        art.innerHTML = icon("sparkles");
        title.textContent = `Building ${firstNameOf(cand.name)}'s matches…`;
        text.textContent = "Resume read. The LLM is scoring every live role against this profile now — this usually takes about a minute. The page updates itself automatically.";
        btn.hidden = true;
        btn.textContent = "";
        state.emptyAction = "none";
        const scored = cand.scoring_scored || 0;
        const total = cand.scoring_total || 0;
        const pct = total > 0 ? Math.round((scored / total) * 100) : 6;
        setEmptyProgress(true, pct, total > 0 ? `${scored} of ${total} roles scored` : (cand.scoring_message || "Reading the resume…"));
        return;
      }
      if (cand.scoring_status === "failed") {
        art.innerHTML = icon("alert");
        title.textContent = "We couldn't finish your matches";
        text.textContent = cand.scoring_message || "The matching model ran into a problem before finishing this feed.";
        btn.hidden = false;
        btn.textContent = "Retry scoring";
        state.emptyAction = "retry-scoring";
        return;
      }
      art.innerHTML = icon("radar");
      title.textContent = running ? "Radar is warming up…" : "No roles loaded yet";
      const msg = running && state.sync.status.message ? state.sync.status.message : "The first sync scores roles and fetches postings, which takes about a minute. This page updates itself automatically.";
      text.textContent = state.sync && state.sync.last_sync && state.sync.last_sync.errors && state.sync.last_sync.errors.length && !running
        ? `${state.sync.last_sync.errors[0].error || "The first sync hit a snag."} Try refreshing in a moment.`
        : msg;
      btn.hidden = running;
      btn.textContent = "Refresh now";
      state.emptyAction = "sync";
      return;
    }
    if (v.nav === "visa" && c.visa === 0) {
      art.innerHTML = icon("globe");
      title.textContent = "No confirmed visa-sponsored roles yet";
      text.textContent = "Radar checks out-of-Canada roles, but keeps only those whose posting explicitly offers visa sponsorship and has no citizenship requirement. We never include roles just because the company has sponsored H-1B visas before, or roles that need U.S. citizenship — so this lane stays empty until a genuinely sponsored role shows up.";
      btn.hidden = false;
      btn.textContent = "Browse Canada roles";
      state.emptyAction = "discover";
      return;
    }
    if (v.nav === "saved") {
      art.innerHTML = icon("bookmark");
      title.textContent = "Nothing saved yet";
      text.textContent = "Tap the bookmark on any role to keep it here. Saved roles stay in your shortlist even as the feed refreshes.";
      btn.hidden = false;
      btn.textContent = "Browse matches";
      state.emptyAction = "discover-saved";
      return;
    }
    if (v.nav === "applied") {
      art.innerHTML = icon("check-circle");
      title.textContent = "No applications marked yet";
      text.textContent = "When you apply to a role, mark it as applied from the card or role page and it will be tracked here.";
      btn.hidden = false;
      btn.textContent = "Browse matches";
      state.emptyAction = "discover-applied";
      return;
    }
    art.innerHTML = icon("search");
    title.textContent = "No roles match these filters";
    const q = v.query.trim();
    text.textContent = q ? `Nothing in your current ${c.total} eligible roles matched “${q}” with these filters. Try a shorter search, or clear a filter to widen the net.` : "Try clearing a filter to widen the net — or check back soon, Radar rescans the trackers every 10 minutes.";
    btn.hidden = false;
    btn.textContent = "Reset filters";
    state.emptyAction = "reset";
  }

  function updateWarmupEmptyState() {
    if (!state.jobs.length) {
      const emptyEl = $("#emptyState");
      if (emptyEl.hidden) {
        $("#jobList").innerHTML = "";
        emptyEl.hidden = false;
      }
      renderEmptyState();
      const s = state.sync || {};
      const cand = state.candidate || {};
      $("#statLiveNote").textContent = s.status && s.status.state === "running"
        ? (s.status.message || "Syncing live sources…")
        : isCandidateBusy(cand)
          ? `Scoring your matches… ${cand.scoring_scored || 0}/${cand.scoring_total || 0}`
          : "Eligible matches in your feed";
    }
  }

  // ---------------------------------------------------------------------------
  // State toggles (save / applied)
  // ---------------------------------------------------------------------------
  function setJobLocal(id, patch) {
    for (const j of state.jobs) {
      if (j.id === id) Object.assign(j, patch);
    }
  }

  async function toggleSave(id) {
    const job = state.jobs.find((j) => j.id === id);
    const target = job ? !job.saved : true;
    setJobLocal(id, { saved: target });
    if (state.detail.id === id && state.detail.job) state.detail.job.saved = target;
    renderFeedContent();
    renderSidebar();
    if (state.detail.id === id && state.detail.job) updateDetailStateButtons();
    try {
      const res = await fetch(`/api/jobs/${encodeURIComponent(id)}/state`, {
        method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ saved: target, candidate_id: state.candidateId }),
      });
      if (!res.ok) throw new Error("bad status");
      toast(target ? "Saved to your shortlist" : "Removed from saved", target ? "success" : "info");
    } catch (err) {
      setJobLocal(id, { saved: !target });
      if (state.detail.id === id && state.detail.job) state.detail.job.saved = !target;
      renderFeedContent();
      renderSidebar();
      if (state.detail.id === id && state.detail.job) updateDetailStateButtons();
      toast("Couldn't update saved state — try again.", "warn");
    }
  }

  async function toggleApplied(id) {
    const job = state.jobs.find((j) => j.id === id);
    const target = job ? !job.applied : true;
    setJobLocal(id, { applied: target });
    if (state.detail.id === id && state.detail.job) state.detail.job.applied = target;
    renderFeedContent();
    renderSidebar();
    if (state.detail.id === id && state.detail.job) updateDetailStateButtons();
    try {
      const res = await fetch(`/api/jobs/${encodeURIComponent(id)}/state`, {
        method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ applied: target, candidate_id: state.candidateId }),
      });
      if (!res.ok) throw new Error("bad status");
      toast(target ? "Marked as applied — good luck!" : "Moved back out of applied", target ? "success" : "info");
    } catch (err) {
      setJobLocal(id, { applied: !target });
      if (state.detail.id === id && state.detail.job) state.detail.job.applied = !target;
      renderFeedContent();
      renderSidebar();
      if (state.detail.id === id && state.detail.job) updateDetailStateButtons();
      toast("Couldn't update applied state — try again.", "warn");
    }
  }

  // ---------------------------------------------------------------------------
  // Detail slide-over
  // ---------------------------------------------------------------------------
  function syncBodyLock() {
    const anyDetail = state.detail.id != null;
    document.body.classList.toggle("no-scroll", anyDetail || state.modalsOpen.size > 0);
  }

  function openDetail(id, { pushHash = true } = {}) {
    const existing = state.jobs.find((j) => j.id === id) || null;
    state.detail.returnFocus = document.activeElement;
    state.detail.id = id;
    state.detail.job = existing ? { ...existing } : null;
    state.detail.fetching = true;
    state.detail.error = "";
    const seq = ++state.detail.seq;
    const overlay = $("#detailOverlay");
    overlay.hidden = false;
    syncBodyLock();
    if (pushHash && location.hash !== `#job/${id}`) {
      try { history.pushState({ job: id }, "", `#job/${id}`); } catch (_) { location.hash = `job/${id}`; }
    }
    $("#detailScroll").scrollTop = 0;
    renderDetail();
    setTimeout(() => $("#detailClose").focus({ preventScroll: true }), 30);
    fetch(apiUrl(`/api/jobs/${encodeURIComponent(id)}`), { cache: "no-store" })
      .then(async (res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then((data) => {
        if (seq !== state.detail.seq) return;
        const job = data.job;
        state.detail.job = { ...(state.detail.job || {}), ...job };
        state.detail.job.saved = job.state ? !!job.state.saved : !!job.saved;
        state.detail.job.applied = job.state ? !!job.state.applied : !!job.applied;
        state.detail.fetching = false;
        setJobLocal(id, {
          saved: state.detail.job.saved, applied: state.detail.job.applied,
          description_status: job.description_status, has_posting: job.has_posting,
          location: job.location || (state.detail.job.location || ""),
        });
        renderDetail();
        renderFeedContent();
        renderSidebar();
      })
      .catch((err) => {
        if (seq !== state.detail.seq) return;
        state.detail.fetching = false;
        state.detail.error = "We couldn't load the full posting details. You can still open the original posting using the Apply button.";
        renderDetail();
      });
  }

  function closeDetailNow() {
    $("#detailOverlay").hidden = true;
    state.detail.id = null;
    state.detail.job = null;
    state.detail.fetching = false;
    state.detail.error = "";
    state.detail.seq++;
    syncBodyLock();
    if (state.detail.returnFocus && typeof state.detail.returnFocus.focus === "function") {
      try { state.detail.returnFocus.focus({ preventScroll: true }); } catch (_) {}
    }
  }

  function closeDetail() {
    if (!state.detail.id) return;
    if (location.hash.startsWith("#job/")) {
      if (history.state && history.state.job) history.back();
      else {
        try { history.replaceState(null, "", location.pathname + location.search); } catch (_) {}
        closeDetailNow();
      }
    } else closeDetailNow();
  }

  function modelLabel(model) {
    if (!model) return "LLM match";
    if (model === "heuristic-fallback") return "backup keyword model";
    const base = String(model).split("/").pop();
    return `AI match · ${base}`;
  }

  function inlineFormat(s) {
    return esc(s).replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  }

  function formatPosting(text) {
    const rawLines = String(text || "").replace(/\r/g, "").split("\n");
    const lines = rawLines.map((l) => l.replace(/[ \t]+/g, " ").trim());
    const isBullet = (l) => /^(?:[•●▪◦·]|[-–—*])\s+/.test(l);
    const stripBullet = (l) => l.replace(/^(?:[•●▪◦·]|[-–—*])\s+/, "");
    let html = "";
    let para = [];
    let list = [];
    const flushPara = () => {
      if (!para.length) return;
      html += `<p>${inlineFormat(para.join(" "))}</p>`;
      para = [];
    };
    const flushList = () => {
      if (!list.length) return;
      html += `<ul>${list.map((li) => `<li>${inlineFormat(li)}</li>`).join("")}</ul>`;
      list = [];
    };
    const startsHeading = /^(what|who|about|how|why|your|you will|responsibilities|qualifications|requirements|benefits|key|preferred|nice to have|must have|the opportunity|job description|role|position|description|skills|education|additional|company|job area|overview|duties|experience|what you|what we|we are|we offer|who we|our team|the role|primary|essential|minimum|total rewards|compensation|location|schedule|working|hiring|basic qualifications|please note|note|important|join us|ready to|interested|are you|do you|does this)\b/i;
    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      if (!line) { flushPara(); flushList(); continue; }
      if (isBullet(line)) { flushPara(); list.push(stripBullet(line)); continue; }
      let next = "";
      for (let k = i + 1; k < lines.length; k++) { if (lines[k]) { next = lines[k]; break; } }
      const nextIsBullet = next ? isBullet(next) : false;
      const words = line.split(/\s+/).length;
      const isQuestionHeading = /\?$/.test(line) && line.length <= 76 && words <= 11 && /^(what|who|how|why|about|your|you|ready|interested|looking|want|are you|do you|does this|is this|can you|would you)\b/i.test(line);
      const headingLike = line.length <= 90 && words <= 13 && !isBullet(line) && (
        (line.endsWith(":") && !/\b(?:note|example|e\.g\.|please note|include|including)$/i.test(line)) ||
        (nextIsBullet && !/[.!]$/.test(line)) ||
        (startsHeading.test(line) && !/[.!]$/.test(line)) ||
        isQuestionHeading
      );
      if (headingLike) {
        flushPara(); flushList();
        html += `<h4>${inlineFormat(line.replace(/:$/, ""))}</h4>`;
        continue;
      }
      if (list.length) flushList();
      para.push(line);
    }
    flushPara(); flushList();
    return html || "<p>The posting text is empty. Open the original posting to read it.</p>";
  }

  function postingSkeleton() {
    return `<div class="posting-card" aria-hidden="true">
      <div class="posting-head"><h3>The posting</h3><span class="posting-source"><span class="live-dot"></span>Loading</span></div>
      <div class="sk sk-line w45" style="height:20px;margin-bottom:16px"></div>
      <div class="sk sk-line w80" style="margin-bottom:10px"></div>
      <div class="sk sk-line" style="margin-bottom:10px"></div>
      <div class="sk sk-line w60" style="margin-bottom:22px"></div>
      <div class="sk sk-line w30" style="height:17px;margin-bottom:12px"></div>
      <div class="sk sk-line w80" style="margin-bottom:9px"></div>
      <div class="sk sk-line" style="margin-bottom:9px"></div>
      <div class="sk sk-line w60" style="margin-bottom:22px"></div>
      <div class="sk sk-line w45" style="height:17px;margin-bottom:12px"></div>
      <div class="sk sk-line w80" style="margin-bottom:9px"></div>
      <div class="sk sk-line" style="margin-bottom:9px"></div>
      <div class="sk sk-line w60"></div>
    </div>`;
  }

  function renderDetail() {
    const d = state.detail;
    if (!d.id) return;
    const job = d.job;
    const loadingEl = $("#detailLoading");
    const contentEl = $("#detailContent");
    const scroll = $("#detailScroll");
    const prevScroll = scroll.scrollTop;
    if (!job) {
      loadingEl.hidden = false;
      contentEl.hidden = true;
      contentEl.innerHTML = "";
      $("#detailTopLabel").textContent = "Role details";
      return;
    }
    loadingEl.hidden = true;
    contentEl.hidden = false;
    const cm = catMeta(job.category);
    const b = band(job.match_score);
    const isOutside = job.country !== "CA";
    const hasText = !!(job.description_text && job.description_text.trim());
    const fetching = d.fetching || (job.description_status === "pending" && !hasText && !d.error);
    const displayLocations = (job.locations && job.locations.length ? job.locations : [job.location || "Canada"]);
    const metaChips = [];
    metaChips.push(`<span class="meta-chip" title="${esc(displayLocations.join(" · "))}">${icon("map-pin")}<span>${esc(job.location || "Canada")}${displayLocations.length > 1 ? ` +${displayLocations.length - 1}` : ""}</span></span>`);
    if (job.work_mode) metaChips.push(`<span class="meta-chip">${icon("briefcase")}<span>${esc(job.work_mode)}</span></span>`);
    if (lengthLabel(job.lengths)) metaChips.push(`<span class="meta-chip">${icon("clock")}<span>${esc(lengthLabel(job.lengths))}</span></span>`);
    metaChips.push(`<span class="meta-chip">${icon("calendar")}<span>${esc(job.summer_term === "Flexible/Unclear" ? "Summer '27 · term flexible" : (job.summer_term || "Summer 2027"))}</span></span>`);
    metaChips.push(`<span class="meta-chip pay-chip ${job.salary ? "has-pay" : "no-pay"}">${icon("dollar")}<span>${esc(job.salary || "Pay not disclosed")}</span></span>`);

    const dm = job.description_meta || {};
    const scoreNum = job.match_score == null ? 0 : job.match_score;
    const valStatus = job.validation_status || "unchecked";
    const valLabel = valStatus === "open"
      ? `Verified open${job.validated_at ? ` · checked ${timeAgo(job.validated_at)}` : ""}`
      : valStatus === "closed" ? "Posting appears closed" : "Status not auto-verified";
    const closedBanner = (valStatus === "closed" || job.closed) ? `<div class="closed-banner">${icon("alert")}<span><strong>This posting looks closed.</strong> Radar will drop it from your feed on the next refresh. Check the employer site for other openings, or apply anyway if the link is still live.</span></div>` : "";
    const sourceBadge = fetching
      ? `<span class="posting-source"><span class="live-dot"></span>Loading from employer</span>`
      : hasText
        ? `<span class="posting-source"><span class="live-dot"></span>Live posting${dm.ats ? ` · ${esc(dm.ats)}` : ""}</span>`
        : `<span class="posting-source">On employer site</span>`;

    let postingInner = "";
    if (fetching) {
      postingInner = postingSkeleton();
    } else if (hasText) {
      postingInner = `<div class="posting-card">
        <div class="posting-head"><h3>The posting</h3>${sourceBadge}</div>
        <div class="posting-body">${formatPosting(job.description_text)}</div>
        <div class="posting-footnote">${icon("info")}<span>Pulled from ${esc(job.company)}'s posting${job.description_fetched_at ? ` on ${esc(formatLongDate(job.description_fetched_at))}` : ""}. Formatting is cleaned up for readability — the original page is the source of truth.</span></div>
      </div>`;
    } else {
      const rows = [
        ["Company", job.company],
        ["Role", job.title],
        ["Location", displayLocations.join("; ")],
        ["Term", job.summer_term === "Flexible/Unclear" ? "Summer 2027 (term not stated)" : (job.summer_term || "Summer 2027")],
        lengthLabel(job.lengths) ? ["Length", lengthLabel(job.lengths)] : null,
        job.work_mode ? ["Work mode", job.work_mode] : null,
        ["Pay", job.salary || "Not stated in listing or posting"],
        ["Posting status", valLabel],
        ["Source", job.source_label || sourceLabel(job.source)],
      ].filter(Boolean);
      postingInner = `<div class="posting-card">
        <div class="posting-head"><h3>The posting</h3>${sourceBadge}</div>
        <div class="posting-fallback">
          <h4>${d.error ? "We couldn't load the full posting text right now" : "Read the full posting on the employer's site"}</h4>
          <p>${d.error ? esc(d.error) : `${esc(job.company)}'s site doesn't expose this posting in a format Radar can read automatically. Everything Radar knows about the role is summarised here — open the original posting for the full description and application questions.`}</p>
          <div class="snapshot-list">
            ${rows.map(([k, v]) => `<div class="snapshot-row"><span>${esc(k)}</span><span>${esc(v)}</span></div>`).join("")}
          </div>
        </div>
        <div class="posting-footnote">${icon("external")}<span>Use <strong>Apply on employer site</strong> to read the full posting and apply. The link opens in a new tab.</span></div>
      </div>`;
    }

    const strengths = (job.strengths && job.strengths.length ? job.strengths : ["Quantitative coursework and projects", "R, Python, SQL and Excel skills"]);
    const gaps = (job.gaps && job.gaps.length ? job.gaps : ["Check the full posting for any must-have requirements"]);

    const eligibility = isOutside
      ? `<div class="eligibility-box outside">${icon("shield-check")}<div><strong>Visa sponsorship confirmed</strong>This role is outside Canada. Radar only includes it because the posting itself explicitly offers sponsorship.${job.visa_evidence ? `<blockquote>“${esc(job.visa_evidence)}”</blockquote>` : ""}</div></div>`
      : `<div class="eligibility-box">${icon("shield-check")}<div><strong>No visa sponsorship needed</strong>Based in Canada, so this role is eligible without sponsorship. Check the posting for co-op or enrolment requirements before applying.</div></div>`;

    const facts = [];
    if (job.posted_at) facts.push(["Posted", `${esc(formatLongDate(job.posted_at))}${job.age_days != null ? ` · ${job.age_days === 0 ? "today" : job.age_days === 1 ? "1 day ago" : job.age_days + " days ago"}` : ""}`]);
    facts.push(["Pay", job.salary
      ? `${esc(job.salary)} <span class="fact-sub">${job.salary_source === "listing" ? "(listing)" : "(posting)"}</span>`
      : `<span class="fact-sub">Not disclosed in listing or posting</span>`]);
    facts.push(["Posting status", valStatus === "open"
      ? `<span class="fact-open">${icon("shield-check")}${esc(valLabel)}</span>`
      : valStatus === "closed" ? `<span class="fact-closed">${esc(valLabel)}</span>` : `<span class="fact-sub">${esc(valLabel)}</span>`]);
    if (job.duplicate_count > 0) facts.push(["Also listed", `On ${job.duplicate_count} other tracker${job.duplicate_count === 1 ? "" : "s"}`]);
    if (dm.ats) facts.push(["Posting via", esc(dm.ats)]);
    if (dm.deadline) facts.push(["Application deadline", esc(formatLongDate(dm.deadline) === "—" ? dm.deadline : formatLongDate(dm.deadline))]);
    facts.push(["Tracked by", esc(job.source_label || sourceLabel(job.source))]);
    if (job.description_fetched_at) facts.push(["Posting fetched", esc(timeAgo(job.description_fetched_at))]);
    const applyUrl = job.url || "#";
    const applySub = fetching ? "Opening the employer's application page in a new tab." : `Opens ${truncate(job.company, 34)}'s application in a new tab.`;
    const topLabel = job.rank ? `Role details · #${job.rank} overall` : "Role details";

    contentEl.innerHTML = `
      <div class="detail-head">
        ${logoTile(job.company, "lg")}
        <div class="detail-head-main">
          <div class="detail-company-line">
            <strong>${esc(job.company)}</strong>
            <span class="dot-sep">·</span>
            <span>${esc(postedLabel(job.age_days, job.posted_at))}</span>
            ${(job.age_days != null && job.age_days <= 2) ? `<span class="badge badge-new">New</span>` : ""}
            ${job.applied ? `<span class="badge badge-applied">Applied</span>` : ""}
          </div>
          <h1 class="detail-title" id="detailTitle">${esc(job.title)}</h1>
          <div class="detail-meta">${metaChips.join("")}</div>
          <div class="detail-tag-row">
            <span class="tag ${cm.cls}" style="background:${cm.bg};color:${cm.fg}"><span class="dot"></span>${esc(job.category)}</span>
            ${isOutside ? `<span class="tag visa">${icon("shield-check")}Outside Canada · visa sponsored</span>` : `<span class="tag soft">${icon("map-pin")}Canada · no sponsorship needed</span>`}
            ${valStatus === "open" ? `<span class="tag verified">${icon("shield-check")}${esc(valLabel)}</span>` : valStatus === "closed" ? `<span class="tag tag-closed">${icon("alert")}${esc(valLabel)}</span>` : `<span class="tag soft tag-unverified">${icon("alert")}${esc(valLabel)}</span>`}
            ${dm.deadline ? `<span class="tag soft">${icon("clock")}Apply by ${esc(formatLongDate(dm.deadline))}</span>` : ""}
          </div>
        </div>
      </div>
      <div class="detail-grid">
        <div class="detail-main-col">
          ${closedBanner}
          ${postingInner}
          <div class="posting-cta">
            <div><h3>Ready to apply?</h3><p>You'll finish the application on ${esc(job.company)}'s site — Radar never applies on your behalf.</p></div>
            <a class="btn btn-lime" href="${esc(applyUrl)}" target="_blank" rel="noopener noreferrer">Apply on employer site ${icon("arrow-up-right")}</a>
          </div>
        </div>
        <aside class="aside-sticky">
          <div class="fit-card">
            <div class="fit-head">
              <div class="score-ring lg band-${b.key}" style="--p:${scoreNum}"><span>${scoreNum}</span></div>
              <div class="fit-head-text">
                <div class="fit-band">${esc(b.label)} match</div>
                <div class="fit-rank">${job.rank ? `Ranked #${job.rank} overall` : "Summer 2027 match"} · ${scoreNum}/100</div>
              </div>
            </div>
            <p class="fit-reason">${esc(job.reason || "Radar scored this role against your resume profile.")}</p>
            <a class="apply-btn" href="${esc(applyUrl)}" target="_blank" rel="noopener noreferrer">Apply on employer site ${icon("arrow-up-right")}</a>
            <div class="apply-sub">${esc(applySub)}</div>
            <div class="detail-actions">
              <button class="state-btn save-detail ${job.saved ? "active saved" : ""}" type="button" data-action="detail-save" data-id="${esc(job.id)}" aria-pressed="${!!job.saved}">${icon(job.saved ? "bookmark-filled" : "bookmark")}<span class="save-text">${job.saved ? "Saved" : "Save role"}</span></button>
              <button class="state-btn applied-detail ${job.applied ? "active applied" : ""}" type="button" data-action="detail-applied" data-id="${esc(job.id)}" aria-pressed="${!!job.applied}">${icon(job.applied ? "check-circle" : "check-circle")}<span class="applied-text">${job.applied ? "Applied ✓" : "Mark applied"}</span></button>
            </div>
            <div class="fit-divider"></div>
            <div class="fit-label">${icon("sparkles")}Why you fit</div>
            <ul class="fit-list strengths-list">${strengths.map((s) => `<li>${icon("check")}<span>${esc(s)}</span></li>`).join("")}</ul>
            <div class="gap-block">
              <div class="fit-label">${icon("alert")}Gaps to address</div>
              <ul class="fit-list gap-list">${gaps.map((s) => `<li>${icon("alert")}<span>${esc(s)}</span></li>`).join("")}</ul>
            </div>
            ${eligibility}
            <div class="detail-facts">
              ${facts.map(([k, v]) => `<div class="fact-row"><span class="fact-label">${esc(k)}</span><span class="fact-val">${v}</span></div>`).join("")}
              <div class="fact-row"><span class="fact-label">Original posting</span><span class="fact-val"><a href="${esc(applyUrl)}" target="_blank" rel="noopener noreferrer" title="${esc(domainLabel(applyUrl))}">Open original ↗</a></span></div>
            </div>
            <div class="fit-footnote">${icon("info")}<span>${esc(modelLabel(job.llm_model))}. Scores are guidance, not a guarantee — always read the posting.</span></div>
          </div>
        </aside>
      </div>`;
    $("#detailTopLabel").textContent = topLabel;
    if (scroll && prevScroll > 0) {
      // Keep the reader's place when details finish loading; new opens already start at top.
      requestAnimationFrame(() => { scroll.scrollTop = prevScroll; });
    }
  }

  function domainLabel(url) {
    try { return new URL(url).hostname.replace(/^www\./, ""); } catch (_) { return "employer site"; }
  }

  function updateDetailStateButtons() {
    const job = state.detail.job;
    if (!job) return;
    const save = $(".save-detail");
    const applied = $(".applied-detail");
    if (save) {
      save.classList.toggle("active", !!job.saved);
      save.classList.toggle("saved", !!job.saved);
      save.setAttribute("aria-pressed", String(!!job.saved));
      save.innerHTML = `${icon(job.saved ? "bookmark-filled" : "bookmark")}<span class="save-text">${job.saved ? "Saved" : "Save role"}</span>`;
    }
    if (applied) {
      applied.classList.toggle("active", !!job.applied);
      applied.classList.toggle("applied", !!job.applied);
      applied.setAttribute("aria-pressed", String(!!job.applied));
      applied.innerHTML = `${icon("check-circle")}<span class="applied-text">${job.applied ? "Applied ✓" : "Mark applied"}</span>`;
    }
  }

  // ---------------------------------------------------------------------------
  // Modals
  // ---------------------------------------------------------------------------
  async function openModal(id) {
    const modal = document.getElementById(id);
    if (!modal) return;
    if (state.modalsOpen.has(id)) return;
    if (id === "uploadModal") {
      for (const other of ["profileModal", "sourcesModal", "howModal"]) {
        if (state.modalsOpen.has(other)) closeModal(other);
      }
      resetUploadModal();
    }
    state.modalsOpen.add(id);
    modal.hidden = false;
    syncBodyLock();
    setTimeout(() => {
      if (id === "uploadModal") {
        const dz = $("#resumeDrop");
        if (dz) dz.focus({ preventScroll: true });
      } else {
        const close = modal.querySelector("button[data-close-modal]");
        if (close) close.focus({ preventScroll: true });
      }
    }, 30);
    if (id === "profileModal") await loadProfile();
    if (id === "sourcesModal") await loadSources();
  }

  function closeModal(id) {
    const modal = document.getElementById(id);
    if (!modal) return;
    modal.hidden = true;
    state.modalsOpen.delete(id);
    syncBodyLock();
    const trigger = id === "profileModal" ? $("#openProfile") : id === "sourcesModal" ? $("#openSources") : null;
    if (trigger) { try { trigger.focus({ preventScroll: true }); } catch (_) {} }
  }

  function resetViewState() {
    state.view.nav = "discover"; state.view.category = ""; state.view.strongOnly = false;
    state.view.query = ""; state.view.location = "all"; state.view.sort = "best";
  }

  async function loadProfile() {
    try {
      const sel = state.candidateId || state.candidate?.id || "";
      const q = sel ? `?candidate_id=${encodeURIComponent(sel)}` : "";
      const [profRes, candRes] = await Promise.all([
        fetch(`/api/profile${q}`, { cache: "no-store" }),
        fetch("/api/candidates", { cache: "no-store" }),
      ]);
      if (!profRes.ok) throw new Error("bad status");
      const data = await profRes.json();
      state.profileData = data.profile;
      state.profilePrefs = data.preferences || {};
      state.profileCandidate = data.candidate || state.candidate;
      state.profileCandidates = (candRes.ok ? (await candRes.json()).candidates : null) || data.candidates || state.candidates || [];
      renderProfile();
    } catch (err) {
      $("#profileBody").innerHTML = `<div class="posting-fallback"><h4>Couldn't load this resume profile</h4><p>Make sure the local server is running, then close and reopen this panel.</p></div>`;
    }
  }

  function renderProfile() {
    const p = state.profileData || {};
    const cand = state.profileCandidate || state.candidate || {};
    const prefs = state.profilePrefs || p.preferences || {};
    const candidates = state.profileCandidates || [];
    const activeId = cand.id || state.candidateId;
    const name = p.name || cand.name || "Candidate";
    const initials = p.initials || cand.initials || "?";
    const edu = p.education || {};
    const skills = (p.skills && !Array.isArray(p.skills) && typeof p.skills === "object") ? p.skills : { other: Array.isArray(p.skills) ? p.skills : [] };
    const target = prefs.target_term || p.target_term || cand.target_term || "Summer 2027";

    const chips = candidates.map((c) => {
      const active = c.id === activeId;
      return `<span class="candidate-chip-wrap">
        <button class="candidate-chip ${active ? "active" : ""}" type="button" data-switch-candidate="${esc(c.id)}" title="Switch to ${esc(c.name)}" aria-pressed="${active}">
          <span class="chip-avatar">${esc(c.initials || "?")}</span>
          <span class="chip-name">${esc(c.name)}</span>${active ? `<span class="chip-self">Viewing</span>` : ""}
        </button>
        ${!c.is_default ? `<button class="chip-remove-btn" type="button" data-remove-candidate="${esc(c.id)}" aria-label="Remove ${esc(c.name)} and delete their resume" title="Remove candidate and delete resume">${icon("trash")}</button>` : ""}
      </span>`;
    }).join("");
    const switcher = `<div class="candidate-switcher">
      <div class="candidate-switcher-head">
        <span class="modal-kicker">${candidates.length || 1} ${(candidates.length || 1) === 1 ? "candidate" : "candidates"} on this Mac</span>
        <button class="btn-mini" type="button" data-action="open-upload">${icon("plus")} Add resume</button>
      </div>
      <div class="candidate-chips">${chips}</div>
    </div>`;

    const contacts = [];
    if (p.email) contacts.push(`<a href="mailto:${esc(p.email)}">${icon("mail")}${esc(p.email)}</a>`);
    if (p.phone) contacts.push(`<span>${icon("phone")}${esc(p.phone)}</span>`);
    if (p.github) contacts.push(`<span>${icon("code")}${esc(p.github)}</span>`);
    const roleLine = [p.headline || cand.headline || "", p.location || cand.location || ""].filter(Boolean).join(" · ");

    // Education
    let eduHtml = "";
    const eduTitle = [edu.school, edu.degree].filter(Boolean).join(" — ");
    const gpaVal = edu.major_gpa || edu.cumulative_gpa || "";
    const gpaLabel = edu.major_gpa ? "Major GPA" : "GPA";
    if (eduTitle || edu.location || edu.expected_graduation || edu.year || gpaVal) {
      const metaBits = [edu.location, edu.expected_graduation ? `Expected graduation ${edu.expected_graduation}` : "", edu.year || ""].filter(Boolean).join(" · ");
      eduHtml = `<div class="profile-section">
        <h3>Education <span>the foundation</span></h3>
        <div class="edu-card">
          <div>
            ${eduTitle ? `<h4>${esc(eduTitle)}</h4>` : ""}
            ${metaBits ? `<p>${esc(metaBits)}</p>` : ""}
            ${(edu.coursework || []).length ? `<p>Relevant coursework: ${esc((edu.coursework || []).join(", "))}</p>` : ""}
            ${(edu.awards || []).length ? `<p>${esc((edu.awards || []).join(" · "))}</p>` : ""}
            ${edu.cumulative_gpa && edu.major_gpa ? `<p>Cumulative GPA: ${esc(edu.cumulative_gpa)}</p>` : ""}
          </div>
          ${gpaVal ? `<div class="gpa-badge"><strong>${esc(gpaVal)}</strong><span>${esc(gpaLabel)}</span></div>` : ""}
        </div>
      </div>`;
    }

    // Skills — labels adapt to whatever categories exist on this resume.
    const SKILL_LABELS = {
      programming: "Programming & technical", statistics: "Quantitative & analytical",
      data: "Data & visualization", software: "Software & tools", languages: "Languages",
      other: "Other skills", certifications: "Certifications", tools: "Tools",
    };
    const skillBlocks = Object.entries(skills).map(([key, arr]) => {
      const list = Array.isArray(arr) ? arr.filter(Boolean) : [];
      if (!list.length) return "";
      const label = SKILL_LABELS[key] || key.replace(/[_-]+/g, " ").replace(/\b\w/g, (m) => m.toUpperCase());
      return `<div class="skill-group-label">${esc(label)}</div><div class="skill-pills">${list.map((x) => `<span class="skill-pill">${esc(x)}</span>`).join("")}</div>`;
    }).filter(Boolean).join("");
    const skillsHtml = skillBlocks ? `<div class="profile-section"><h3>Skills <span>what Radar matches on</span></h3>${skillBlocks}</div>` : "";

    // Fit notes
    const fitNotes = p.fit_notes || p.summary || "";
    const fitHtml = fitNotes ? `<div class="profile-section"><h3>How Radar reads you <span>matcher notes</span></h3><div class="profile-item"><p style="margin:0;font-size:12.5px;line-height:1.62;color:var(--text-2)">${esc(fitNotes)}</p></div></div>` : "";

    const bulletsHtml = (arr) => (arr && arr.length) ? `<ul>${arr.map((b) => `<li>${esc(b)}</li>`).join("")}</ul>` : "";
    const projects = (p.projects || []).filter((x) => x && (x.name || (x.bullets && x.bullets.length))).map((pr) =>
      `<div class="profile-item"><h4>${esc(pr.name || "Project")}</h4>${bulletsHtml(pr.bullets)}</div>`).join("");
    const experience = (p.experience || []).filter((x) => x && (x.title || x.company)).map((ex) => {
      const head = [ex.title, ex.company].filter(Boolean).join(" · ");
      const meta = [ex.location, ex.dates].filter(Boolean).join(" · ");
      return `<div class="profile-item"><h4>${esc(head)}</h4>${meta ? `<span class="item-meta">${esc(meta)}</span>` : ""}${bulletsHtml(ex.bullets)}</div>`;
    }).join("");
    const leadership = (p.leadership || []).filter((x) => x && (x.role || x.org)).map((ld) => {
      const head = [ld.role, ld.org].filter(Boolean).join(" · ");
      return `<div class="profile-item"><h4>${esc(head)}</h4>${ld.dates ? `<span class="item-meta">${esc(ld.dates)}</span>` : ""}${bulletsHtml(ld.bullets)}</div>`;
    }).join("");

    const resumeName = cand.resume_filename || "resume";
    const resumeUrl = `/api/candidates/${encodeURIComponent(activeId)}/resume`;
    const hasResume = !!cand.resume_filename;
    const prefsBits = [];
    if (prefs.role_interests) prefsBits.push(`Looking for: ${prefs.role_interests}`);
    if (prefs.preferred_locations) prefsBits.push(`Prefers: ${prefs.preferred_locations}`);
    if (prefs.notes) prefsBits.push(prefs.notes);
    const prefsHtml = prefsBits.length ? `<div class="profile-subhead">${icon("sparkles")}<span><strong>Stated preferences:</strong> ${esc(prefsBits.join(" · "))}</span></div>` : "";

    $("#profileBody").innerHTML = `
      ${switcher}
      <div class="profile-hero">
        <div class="profile-avatar">${esc(initials)}</div>
        <div class="profile-hero-main">
          <h3>${esc(name)}</h3>
          ${roleLine ? `<p class="profile-role">${esc(roleLine)}</p>` : ""}
          ${contacts.length ? `<div class="profile-contact">${contacts.join("")}</div>` : ""}
        </div>
        <span class="profile-target">${icon("target")}${esc(target)}</span>
      </div>
      ${prefsHtml}
      ${p.summary ? `<div class="profile-subhead" style="margin-top:12px">${icon("file-text")}<span>${esc(p.summary)}</span></div>` : ""}
      ${eduHtml}
      ${skillsHtml}
      ${projects ? `<div class="profile-section"><h3>Projects <span>selected work</span></h3><div class="profile-grid">${projects}</div></div>` : ""}
      ${experience ? `<div class="profile-section"><h3>Experience <span>what they've done</span></h3><div class="profile-grid">${experience}</div></div>` : ""}
      ${leadership ? `<div class="profile-section"><h3>Leadership & activities</h3><div class="profile-grid">${leadership}</div></div>` : ""}
      ${fitHtml}
      ${hasResume ? `<div class="resume-row">
        <div><strong>Resume file</strong><span>${esc(resumeName)} — stored on this Mac and used to build this profile.</span></div>
        <a class="btn btn-outline" href="${resumeUrl}" target="_blank" rel="noopener">${icon("file-text")}Open resume</a>
      </div>` : ""}
      <div class="profile-note">${icon("shield-check")}<span>Resumes, extracted profiles and match scores stay on this Mac. For each match, only the compact profile summary is sent to the LLM along with role metadata. Outside-Canada visa checks send posting text, never the resume file.</span></div>`;
  }

  async function switchCandidate(id, { keepModal = false } = {}) {
    if (!id) return;
    const all = (state.profileCandidates && state.profileCandidates.length ? state.profileCandidates : state.candidates) || [];
    const chosen = all.find((c) => c.id === id) || (state.candidate && state.candidate.id === id ? state.candidate : null);
    if (state.candidateId === id && state.loaded && chosen && !isCandidateBusy(chosen)) return;
    state.candidateId = id;
    saveStoredCandidate(id);
    if (chosen) state.candidate = chosen;
    state.loaded = false;
    state.jobs = [];
    state.summary = null;
    state.feed = null;
    state.feedVersion = null;
    state.lastFinishedAt = null;
    state.profileData = null;
    if (state.detail.id) closeDetailNow();
    clearJobHash();
    resetViewState();
    closeSidebar();
    renderSkeletons();
    renderAll();
    window.scrollTo({ top: 0, behavior: "auto" });
    await loadFeed({ candidateSwitch: true });
    schedulePoll(250);
    if (keepModal && state.modalsOpen.has("profileModal")) await loadProfile();
  }

  async function removeCandidate(id) {
    const all = (state.profileCandidates && state.profileCandidates.length ? state.profileCandidates : state.candidates) || [];
    const c = all.find((x) => x.id === id);
    if (!c) return;
    if (!window.confirm(`Remove ${c.name} and delete their uploaded resume and match scores from this Mac?`)) return;
    try {
      const res = await fetch(`/api/candidates/${encodeURIComponent(id)}`, { method: "DELETE" });
      let data = {};
      try { data = await res.json(); } catch (_) {}
      if (!res.ok) throw new Error(data.message || `Couldn't remove candidate (HTTP ${res.status})`);
      toast(`${c.name} was removed from Radar`, "info");
      state.profileCandidates = data.candidates || [];
      state.candidates = data.candidates || [];
      state.profileData = null;
      if (id === state.candidateId) {
        await switchCandidate(data.fallback_id || "default", { keepModal: state.modalsOpen.has("profileModal") });
      } else if (state.modalsOpen.has("profileModal")) {
        await loadProfile();
      }
    } catch (err) {
      toast(err.message || "Couldn't remove candidate — try again.", "warn");
    }
  }

  async function openUploadModal() {
    closeSidebar();
    await openModal("uploadModal");
  }

  // ---------------------------------------------------------------------------
  // Resume upload modal
  // ---------------------------------------------------------------------------
  function showUploadError(msg) {
    const el = $("#uploadError");
    if (!el) return;
    el.hidden = !msg;
    el.textContent = msg || "";
  }

  function formatBytes(n) {
    if (n == null) return "";
    if (n < 1024) return `${n} B`;
    if (n < 1024 * 1024) return `${(n / 1024).toFixed(n < 10240 ? 1 : 0)} KB`;
    return `${(n / (1024 * 1024)).toFixed(2)} MB`;
  }

  function resetUploadModal() {
    state.uploadFile = null;
    state.uploadBusy = false;
    const form = $("#uploadForm");
    if (form) form.reset();
    const pill = $("#filePill"); if (pill) pill.hidden = true;
    const drop = $("#resumeDrop");
    if (drop) { drop.classList.remove("has-file", "dragover"); drop.style.borderColor = ""; }
    const input = $("#resumeInput"); if (input) input.value = "";
    showUploadError("");
    setUploadBusy(false);
  }

  function setUploadBusy(busy) {
    state.uploadBusy = busy;
    const btn = $("#uploadSubmit");
    if (!btn) return;
    btn.disabled = busy;
    btn.innerHTML = busy
      ? `<svg class="spin-ico" aria-hidden="true"><use href="#i-refresh"/></svg><span>Reading your resume…</span>`
      : `${icon("sparkles")}<span>Build my matches</span>`;
  }

  function acceptUploadFile(file) {
    showUploadError("");
    if (!file) return;
    const ext = (file.name.split(".").pop() || "").toLowerCase();
    const okExt = ["pdf", "docx", "txt", "md"].includes(ext);
    if (!okExt) { showUploadError("Please upload a PDF, DOCX, TXT or MD resume."); return; }
    if (file.size === 0) { showUploadError("That file is empty. Pick a resume file to upload."); return; }
    if (file.size > 8 * 1024 * 1024) { showUploadError("That resume is over 8 MB. Please upload a smaller file."); return; }
    state.uploadFile = file;
    const nameEl = $("#fileName"); if (nameEl) nameEl.textContent = file.name;
    const sizeEl = $("#fileSize"); if (sizeEl) sizeEl.textContent = formatBytes(file.size);
    const pill = $("#filePill"); if (pill) pill.hidden = false;
    const drop = $("#resumeDrop"); if (drop) drop.classList.add("has-file");
  }

  async function submitUpload(e) {
    e.preventDefault();
    if (state.uploadBusy) return;
    showUploadError("");
    if (!state.uploadFile) {
      showUploadError("Choose a resume file first — PDF, DOCX, TXT or MD.");
      return;
    }
    const fd = new FormData();
    fd.append("resume", state.uploadFile, state.uploadFile.name);
    fd.append("name", ($("#candidateName")?.value || "").trim());
    fd.append("role_interests", ($("#roleInterests")?.value || "").trim());
    fd.append("preferred_locations", ($("#preferredLocations")?.value || "").trim());
    fd.append("notes", ($("#candidateNotes")?.value || "").trim());
    setUploadBusy(true);
    try {
      const res = await fetch("/api/candidates/upload", { method: "POST", body: fd });
      let data = {};
      try { data = await res.json(); } catch (_) {}
      if (!res.ok) throw new Error(data.message || `Upload failed (HTTP ${res.status})`);
      const cand = data.candidate;
      const wasExisting = !!data.existing;
      state.candidates = data.candidates || state.candidates || [];
      state.profileCandidates = data.candidates || [];
      state.profileData = null;
      state.candidateId = cand.id;
      saveStoredCandidate(cand.id);
      state.candidate = cand;
      state.loaded = false;
      state.jobs = [];
      state.summary = null;
      state.feed = null;
      state.feedVersion = null;
      state.lastFinishedAt = null;
      if (state.detail.id) closeDetailNow();
      clearJobHash();
      closeModal("uploadModal");
      resetViewState();
      renderSkeletons();
      renderAll();
      window.scrollTo({ top: 0, behavior: "auto" });
      await loadFeed({ candidateSwitch: true });
      schedulePoll(250);
      if (wasExisting) toast(`You're already in Radar — switched to ${cand.name}`, "info");
      else if (isCandidateBusy(cand)) toast("Resume read — building your matches now", "success");
      else toast(`Welcome, ${firstNameOf(cand.name)} — your matches are ready`, "success");
    } catch (err) {
      showUploadError(err.message || "Upload failed. Please check the file and try again.");
      setUploadBusy(false);
    }
  }

  async function loadSources() {
    try {
      const [actRes, stRes] = await Promise.all([
        fetch("/api/activity", { cache: "no-store" }),
        fetch(apiUrl("/api/status"), { cache: "no-store" }),
      ]);
      if (!actRes.ok || !stRes.ok) throw new Error("bad status");
      const act = await actRes.json();
      const st = await stRes.json();
      renderSources(act, st);
    } catch (err) {
      $("#sourcesBody").innerHTML = `<div class="posting-fallback"><h4>Couldn't load the sync log</h4><p>Make sure the local server is running, then close and reopen this panel.</p></div>`;
    }
  }

  function renderSources(act, st) {
    const sync = st.sync || (state.sync || {});
    const sources = sync.sources || {};
    const last = sync.last_sync || {};
    const usage = sync.usage || {};
    const status = sync.status || {};
    const running = status.state === "running";
    const rows = SIDE_ORDER.map((key) => {
      const s = sources[key] || {};
      const ok = !!s.ok;
      const isAplyr = key === "aplyr";
      let sub = s.repo || key;
      if (isAplyr) {
        sub = s.checked_new != null ? `${s.repo || key} · checked ${s.checked_new} new this sync` : (s.repo || key);
      } else if (s.ok) {
        sub = `${s.repo || key} · refreshed ${timeAgo(s.fetched_at)}`;
      } else if (s.error) {
        sub = s.error;
      } else {
        sub = "Waiting for first fetch";
      }
      const stats = isAplyr
        ? `<strong>${s.confirmed_total != null ? s.confirmed_total : counts().visa} live</strong><span>${s.checked_new != null ? s.checked_new : 0} checked now</span>`
        : ok
          ? `<strong>${s.raw_count ?? "—"} raw</strong><span>${s.relevant_count ?? "—"} relevant · ${s.new_count ?? 0} new</span>`
          : `<strong>offline</strong><span>using cache</span>`;
      return `<div class="source-row">
        <span class="status-dot ${ok ? "" : "bad"}"></span>
        <div class="source-main"><strong>${esc(s.label || sourceLabel(key))}</strong><span>${esc(sub)}</span></div>
        <div class="source-stats">${stats}</div>
      </div>`;
    }).join("");
    const visaMessage = sources.aplyr && sources.aplyr.message
      ? `<div class="source-message">${icon("shield-check")}<span>${esc(sources.aplyr.message)}</span></div>`
      : `<div class="source-message">${icon("shield-check")}<span>Outside-Canada roles are only included when the posting explicitly offers visa sponsorship and has no citizenship requirement. A company's past H-1B history is never treated as proof.</span></div>`;
    const runs = (act.runs || []).map((r) => {
      const stt = r.status || "unknown";
      const label = stt === "success" ? "Complete" : stt === "partial" ? "Partial" : stt === "running" ? "Running" : stt === "failed" ? "Failed" : stt;
      const dvals = r.details || {};
      const detail = r.status === "running" ? "Sync in progress…" : `+${r.added || 0} new · ${r.scored || 0} scored · ${r.hydrated || 0} postings · ${dvals.validated ?? 0} checked${dvals.closed ? ` · ${dvals.closed} closed` : ""}`;
      return `<div class="run-row"><span class="run-state ${esc(stt)}">${esc(label)}</span><span class="run-detail">${esc(detail)}</span><span class="run-time">${esc(timeAgo(r.finished_at || r.started_at))}</span></div>`;
    }).join("") || `<div class="run-row"><span class="run-state">—</span><span class="run-detail">No syncs yet</span><span class="run-time"></span></div>`;
    const nextMinutes = sync.interval_minutes || 10;
    const modelShort = (sync.model || "LLM").split("/").pop();
    const totalTokens = (Number(usage.prompt_tokens || 0) + Number(usage.completion_tokens || 0));
    const cost = Number(usage.cost || 0);
    const lastErrors = (last.errors || []).length;
    $("#sourcesBody").innerHTML = `
      <div class="source-list">${rows}</div>
      ${visaMessage}
      <div class="sync-summary-grid">
        <div class="sync-metric"><span>Last sync</span><strong>${last.finished_at ? esc(timeAgo(last.finished_at)) : "Not yet"}</strong><small>${last.finished_at ? esc(new Date(last.finished_at).toLocaleString("en-CA", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })) : "Waiting for first run"}</small></div>
        <div class="sync-metric"><span>Auto refresh</span><strong>Every ${nextMinutes} min</strong><small>${running ? "Running now" : "While the app is open"}</small></div>
        <div class="sync-metric"><span>Match model</span><strong>${esc(modelShort)}</strong><small>via OpenRouter · JSON mode</small></div>
        <div class="sync-metric"><span>Scored roles</span><strong>${last.scored ?? st.counts?.scored ?? "—"} this sync</strong><small>${st.summary?.matches ?? state.jobs.length} eligible in feed</small></div>
        <div class="sync-metric"><span>LLM spend (tracked)</span><strong>$${cost.toFixed(4)}</strong><small>${Math.round(totalTokens).toLocaleString()} tokens to date</small></div>
        <div class="sync-metric"><span>Last run</span><strong>${esc((last.status || "—").toUpperCase())}${lastErrors ? ` · ${lastErrors} issue${lastErrors === 1 ? "" : "s"}` : ""}</strong><small>${last.hydrated || 0} postings · ${(last.details && last.details.validated) ?? last.validated ?? 0} checked · ${(last.details && last.details.closed) ?? last.closed ?? 0} closed</small></div>
      </div>
      <div class="sub-head"><h3>Recent syncs</h3><button class="btn btn-outline" type="button" id="sourcesRefreshBtn" ${running ? "disabled" : ""}>${icon("refresh")}${running ? "Syncing…" : "Refresh now"}</button></div>
      <div class="run-list">${runs}</div>
      <div class="usage-note"><span><strong>How updates work:</strong> every ${nextMinutes} minutes Radar re-reads the trackers, scores only new roles with the LLM, and fetches full postings for the top matches. Click any role to load its posting live.</span></div>`;
    const btn = $("#sourcesRefreshBtn");
    if (btn) btn.addEventListener("click", async () => { closeModal("sourcesModal"); await triggerSync(); });
  }

  async function retryScoring() {
    const cid = state.candidateId;
    if (!cid) return;
    try {
      const res = await fetch(`/api/candidates/${encodeURIComponent(cid)}/retry`, { method: "POST" });
      let data = {};
      try { data = await res.json(); } catch (_) {}
      if (!res.ok) throw new Error(data.message || `Retry failed (HTTP ${res.status})`);
      toast("Retrying — scoring your matches now", "info");
      const old = state.candidate || {};
      state.candidate = { ...old, ...(data.candidate || {}), scoring_status: "pending", scoring_message: "Queued to retry scoring…" };
      if (state.sync) state.sync.candidate = state.candidate;
      applySyncUI({ ...(state.sync || {}), candidate: state.candidate });
      renderAll();
      schedulePoll(300);
    } catch (err) {
      toast(err.message || "Couldn't retry scoring — try again.", "warn");
    }
  }

  function clearJobHash() {
    if (location.hash && location.hash.startsWith("#job/")) {
      try { history.replaceState(null, "", location.pathname + location.search); } catch (_) {}
    }
  }

  // ---------------------------------------------------------------------------
  // Event wiring
  // ---------------------------------------------------------------------------
  function closeSidebar() {
    $("#sidebar").classList.remove("open");
    $("#sidebarScrim").classList.remove("show");
    $("#sidebarScrim").hidden = true;
  }

  function scrollToFeedTop() {
    const el = $(".controls-row");
    const y = el.getBoundingClientRect().top + window.scrollY - 16;
    window.scrollTo({ top: Math.max(0, y), behavior: "smooth" });
  }

  function resetAllFilters() {
    const v = state.view;
    v.nav = "discover"; v.category = ""; v.strongOnly = false; v.query = ""; v.location = "all"; v.sort = "best";
    renderAll();
  }

  function clearRoleFilters() {
    const v = state.view;
    v.nav = "discover"; v.category = ""; v.strongOnly = false;
    renderAll();
  }

  function clearOneFilter(kind) {
    const v = state.view;
    if (kind === "query") v.query = "";
    else if (kind === "location") v.location = "all";
    else if (kind === "category") v.category = "";
    else if (kind === "strong") v.strongOnly = false;
    else if (kind === "sort") v.sort = "best";
    else if (kind === "nav") v.nav = "discover";
    else if (kind === "all") { resetAllFilters(); return; }
    renderControlsState();
    renderSidebar();
    renderPills();
    renderFeedContent();
  }

  function bindEvents() {
    // Sidebar nav
    $$(".side-nav [data-nav]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const nav = btn.dataset.nav;
        state.view.nav = nav;
        state.view.category = "";
        state.view.strongOnly = false;
        closeSidebar();
        scrollToFeedTop();
        renderAll();
      });
    });
    $("#sideCategories").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-side-cat]");
      if (!btn) return;
      const cat = btn.dataset.sideCat;
      state.view.nav = "discover";
      state.view.strongOnly = false;
      state.view.category = state.view.category === cat ? "" : cat;
      closeSidebar();
      scrollToFeedTop();
      renderAll();
    });

    // Brand home resets view smoothly.
    const goHome = (e) => { e.preventDefault(); closeSidebar(); resetAllFilters(); window.scrollTo({ top: 0, behavior: "smooth" }); };
    $("#brandHome").addEventListener("click", goHome);
    $(".brand-mobile").addEventListener("click", goHome);

    // Sidebar live status opens sources modal
    $("#openSources").addEventListener("click", () => { closeSidebar(); openModal("sourcesModal"); });
    $("#footerSources").addEventListener("click", () => openModal("sourcesModal"));
    $("#openProfile").addEventListener("click", () => { closeSidebar(); openModal("profileModal"); });
    $("#mobileProfileBtn").addEventListener("click", () => openModal("profileModal"));
    $("#footerHow").addEventListener("click", () => openModal("howModal"));
    $("#heroHowBtn").addEventListener("click", () => openModal("howModal"));

    // Upload resume entry points
    $("#heroUploadBtn").addEventListener("click", openUploadModal);
    $("#addResumeBtn").addEventListener("click", openUploadModal);

    // Profile modal: candidate switching, removal, add-resume
    $("#profileBody").addEventListener("click", async (e) => {
      const addBtn = e.target.closest('[data-action="open-upload"]');
      if (addBtn) { e.preventDefault(); await openUploadModal(); return; }
      const rmBtn = e.target.closest("[data-remove-candidate]");
      if (rmBtn) { e.preventDefault(); e.stopPropagation(); await removeCandidate(rmBtn.dataset.removeCandidate); return; }
      const swBtn = e.target.closest("[data-switch-candidate]");
      if (swBtn) { e.preventDefault(); await switchCandidate(swBtn.dataset.switchCandidate, { keepModal: true }); return; }
    });

    // Upload modal interactions
    const dropzone = $("#resumeDrop");
    const fileInput = $("#resumeInput");
    dropzone.addEventListener("click", (e) => {
      // Must ignore clicks originating from the hidden input itself, or input.click() would recurse.
      if (e.target.closest("#removeFile") || e.target === fileInput || e.target.closest("#resumeInput")) return;
      e.preventDefault();
      fileInput.click();
    });
    dropzone.addEventListener("keydown", (e) => {
      if (e.target.closest("#removeFile")) return;
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); fileInput.click(); }
    });
    fileInput.addEventListener("change", (e) => {
      const f = e.target.files && e.target.files[0];
      if (f) acceptUploadFile(f);
      e.target.value = "";
    });
    ["dragenter", "dragover"].forEach((evt) => dropzone.addEventListener(evt, (e) => {
      e.preventDefault(); e.stopPropagation(); dropzone.classList.add("dragover");
    }));
    ["dragleave", "dragend"].forEach((evt) => dropzone.addEventListener(evt, (e) => {
      e.preventDefault(); e.stopPropagation(); dropzone.classList.remove("dragover");
    }));
    dropzone.addEventListener("drop", (e) => {
      e.preventDefault(); e.stopPropagation(); dropzone.classList.remove("dragover");
      const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
      if (f) acceptUploadFile(f);
    });
    $("#removeFile").addEventListener("click", (e) => {
      e.preventDefault(); e.stopPropagation();
      state.uploadFile = null;
      fileInput.value = "";
      $("#filePill").hidden = true;
      dropzone.classList.remove("has-file");
      showUploadError("");
    });
    $("#uploadForm").addEventListener("submit", submitUpload);

    // Mobile menu
    $("#mobileMenuBtn").addEventListener("click", () => {
      $("#sidebar").classList.add("open");
      $("#sidebarScrim").hidden = false;
      requestAnimationFrame(() => $("#sidebarScrim").classList.add("show"));
    });
    $("#sidebarScrim").addEventListener("click", closeSidebar);

    // Refresh buttons
    $("#heroRefreshBtn").addEventListener("click", triggerSync);

    // Search + selects
    let searchTimer = null;
    $("#searchInput").addEventListener("input", (e) => {
      clearTimeout(searchTimer);
      const val = e.target.value;
      searchTimer = setTimeout(() => {
        state.view.query = val;
        renderPills();
        renderFeedContent();
      }, 70);
    });
    $("#locationSelect").addEventListener("change", (e) => {
      state.view.location = e.target.value;
      renderPills();
      renderFeedContent();
    });
    $("#sortSelect").addEventListener("change", (e) => {
      state.view.sort = e.target.value;
      renderPills();
      renderFeedContent();
    });

    // Pills
    $("#pillRow").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-pill]");
      if (!btn) return;
      const key = btn.dataset.pill;
      const v = state.view;
      if (key === "all") {
        v.nav = "discover"; v.category = ""; v.strongOnly = false;
      } else if (key === "strong") {
        v.strongOnly = !v.strongOnly;
      } else if (key === "visa") {
        v.nav = v.nav === "visa" ? "discover" : "visa";
        v.category = ""; v.strongOnly = false;
      } else if (key.startsWith("cat:")) {
        const cat = key.slice(4);
        v.category = v.category === cat ? "" : cat;
        v.nav = "discover"; v.strongOnly = false;
      }
      renderSidebar();
      renderPills();
      renderFeedContent();
    });

    // Active filter chips
    $("#activeFilters").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-clear-filter]");
      if (!btn) return;
      clearOneFilter(btn.dataset.clearFilter);
    });

    // Job list interactions
    $("#jobList").addEventListener("click", (e) => {
      const saveBtn = e.target.closest('[data-action="save"]');
      if (saveBtn) {
        e.preventDefault(); e.stopPropagation();
        toggleSave(saveBtn.dataset.id);
        return;
      }
      const card = e.target.closest(".job-card");
      if (card) openDetail(card.dataset.id);
    });
    $("#jobList").addEventListener("keydown", (e) => {
      if (e.key !== "Enter" && e.key !== " ") return;
      const saveBtn = e.target.closest('[data-action="save"]');
      if (saveBtn) return; // native button handles it
      const card = e.target.closest(".job-card");
      if (card && e.target.closest('[data-action="open"]')) {
        e.preventDefault();
        openDetail(card.dataset.id);
      }
    });

    // Empty state button
    $("#emptyReset").addEventListener("click", async () => {
      const action = state.emptyAction;
      if (action === "none") return;
      if (action === "sync") { await triggerSync(); return; }
      if (action === "retry-scoring") { await retryScoring(); return; }
      if (action === "discover" || action === "discover-saved" || action === "discover-applied") {
        state.view.nav = "discover"; state.view.category = ""; state.view.strongOnly = false;
        renderAll();
        scrollToFeedTop();
        return;
      }
      resetAllFilters();
    });

    // Detail overlay controls
    $("#detailBack").addEventListener("click", closeDetail);
    $("#detailClose").addEventListener("click", closeDetail);
    $("[data-close-detail]").addEventListener("click", closeDetail);
    $("#detailContent").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-action]");
      if (!btn) return;
      if (btn.dataset.action === "detail-save") toggleSave(btn.dataset.id);
      else if (btn.dataset.action === "detail-applied") toggleApplied(btn.dataset.id);
    });

    // Modal close buttons/backdrops
    $$("[data-close-modal]").forEach((el) => {
      el.addEventListener("click", () => closeModal(el.dataset.closeModal));
    });

    // Popstate for deep links
    window.addEventListener("popstate", () => {
      const m = location.hash.match(/^#job\/([a-f0-9]+)/);
      if (m) openDetail(m[1], { pushHash: false });
      else closeDetailNow();
    });

    // Keyboard shortcuts
    document.addEventListener("keydown", (e) => {
      const target = e.target;
      const typing = target && (target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.tagName === "SELECT" || target.isContentEditable);
      if (e.key === "Escape") {
        if (state.modalsOpen.size) {
          const id = Array.from(state.modalsOpen).pop();
          closeModal(id);
          e.preventDefault();
          return;
        }
        if (state.detail.id) { closeDetail(); e.preventDefault(); return; }
        if (typing && target.id === "searchInput" && target.value) {
          target.value = ""; state.view.query = ""; renderPills(); renderFeedContent();
        }
        if ($("#sidebar").classList.contains("open")) closeSidebar();
        return;
      }
      if ((e.key === "k" && (e.metaKey || e.ctrlKey)) || (e.key === "/" && !typing)) {
        if (state.detail.id || state.modalsOpen.size) return;
        e.preventDefault();
        $("#searchInput").focus();
        $("#searchInput").select();
      }
      // Simple focus trap for dialogs.
      if (e.key === "Tab" && (state.detail.id || state.modalsOpen.size)) {
        const root = state.detail.id && !state.modalsOpen.size ? $(".detail-panel") : state.modalsOpen.size ? document.getElementById(Array.from(state.modalsOpen).pop()) : null;
        if (!root) return;
        const focusables = $$('a[href], button:not([disabled]), input, select, textarea, [tabindex]:not([tabindex="-1"])', root).filter((el) => el.offsetParent !== null || el === document.activeElement);
        if (!focusables.length) return;
        const first = focusables[0], last = focusables[focusables.length - 1];
        if (e.shiftKey && (document.activeElement === first || !root.contains(document.activeElement))) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && (document.activeElement === last || !root.contains(document.activeElement))) { e.preventDefault(); first.focus(); }
      }
    });
  }

  // Expose a couple of helpers for easy console debugging (no globals used by app logic).
  window.__radar = { state, reload: () => loadFeed({ fromPoll: true }), triggerSync };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
