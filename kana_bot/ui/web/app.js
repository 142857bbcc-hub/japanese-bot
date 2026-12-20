// Kana Bot control panel. Everything mode-specific (options, stats, steps)
// comes from the server, so new modes need no changes here.
"use strict";

const $ = (id) => document.getElementById(id);

const STATE_TEXT = {
  offline: "Offline",
  launching: "Opening browser",
  logging_in: "Signing in",
  ready: "Ready",
  waiting: "Waiting",
  running: "Running",
  stopping: "Stopping",
  error: "Error",
};
const BUSY = new Set(["launching", "logging_in", "waiting", "running", "stopping"]);
const RING_LEN = 2 * Math.PI * 52;

const app = {
  modes: [],
  modeId: null,
  runningModeId: null,
  state: "offline",
  detail: "",
  values: {},
  progress: null,
  progressLabel: "",
  finished: false,
  quitting: false,
  lostConnection: false,
};

// ---------- helpers ----------
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") node.className = v;
    else if (k === "dataset") Object.assign(node.dataset, v);
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (v !== undefined && v !== null && v !== false) node.setAttribute(k, v === true ? "" : v);
  }
  for (const child of children.flat()) {
    if (child == null) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

function fmt(value, format) {
  if (value === undefined || value === null || value === "") return "—";
  if (format === "percent") return `${value}%`;
  if (format === "duration") {
    const s = Math.max(0, Math.round(value));
    return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  }
  return typeof value === "number" ? value.toLocaleString() : String(value);
}

const mode = () => app.modes.find((m) => m.id === app.modeId) || app.modes[0];
const isBusy = () => BUSY.has(app.state);

function loadOptions(m) {
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem(`kanabot.options.${m.id}`) || "{}"); } catch {}
  const values = {};
  for (const opt of m.options) values[opt.key] = opt.key in saved ? saved[opt.key] : opt.default;
  return values;
}

function saveOptions(m, values) {
  try { localStorage.setItem(`kanabot.options.${m.id}`, JSON.stringify(values)); } catch {}
}

async function post(path, body = {}) {
  try {
    const res = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) toast(data.error || `Request failed (${res.status})`, "error");
    return res.ok;
  } catch {
    toast("Can't reach Kana Bot.", "error");
    return false;
  }
}

let toastTimer;
function toast(message, level = "success") {
  const t = $("toast");
  t.textContent = message;
  t.dataset.level = level;
  t.hidden = false;
  t.style.animation = "none";
  void t.offsetWidth;
  t.style.animation = "";
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (t.hidden = true), 5200);
}

// ---------- rendering ----------
function renderModes() {
  const list = $("mode-list");
  list.replaceChildren(
    ...app.modes.map((m) =>
      el(
        "button",
        {
          class: "mode-card",
          type: "button",
          "aria-current": m.id === app.modeId ? "true" : "false",
          disabled: isBusy() && m.id !== app.modeId,
          onclick: () => selectMode(m.id),
        },
        el("div", { class: "mode-glyph", "aria-hidden": "true" }, m.glyph),
        el("div", { class: "mode-text" },
          el("div", { class: "mode-name" }, m.name),
          el("div", { class: "mode-tagline" }, m.tagline))
      )
    )
  );
}

function selectMode(id) {
  if (isBusy() || id === app.modeId) return;
  app.modeId = id;
  app.values = {};
  app.progress = null;
  app.finished = false;
  try { localStorage.setItem("kanabot.mode", id); } catch {}
  renderAll();
}

function renderModeInfo() {
  const m = mode();
  $("mode-glyph").textContent = m.glyph;
  $("mode-title").textContent = m.name;
  $("mode-tagline").textContent = m.tagline;
  $("mode-description").textContent = m.description;
  document.title = `${m.name} · Kana Bot`;
}

function renderOptions() {
  const m = mode();
  const values = loadOptions(m);
  const form = $("options");
  const disabled = isBusy();

  const update = (key, value) => {
    values[key] = value;
    saveOptions(m, values);
  };

  form.replaceChildren(
    ...m.options.map((opt) => {
      const builder = OPTION_RENDERERS[opt.kind];
      return builder ? builder(opt, values[opt.key], (v) => update(opt.key, v), disabled) : null;
    })
  );
}

const OPTION_RENDERERS = {
  slider(opt, value, onChange, disabled) {
    const id = `opt-${opt.key}`;
    const badge = el("span", { class: "opt-value" });
    const input = el("input", {
      id, type: "range", min: opt.min, max: opt.max, step: opt.step, value, disabled,
    });
    const marks = Object.keys(opt.marks || {});
    const ticks = marks.length
      ? el("div", { class: "ticks" },
          marks.map((k) =>
            el("button", {
              type: "button", disabled, "aria-label": `${opt.label} ${k}`,
              onclick: () => { input.value = k; sync(); },
            }, k)))
      : null;

    function sync() {
      const v = Number(input.value);
      const pct = ((v - opt.min) / (opt.max - opt.min || 1)) * 100;
      input.style.setProperty("--pct", `${pct}%`);
      const mark = opt.marks && opt.marks[String(v)];
      badge.textContent = mark ? `${v} · ${mark}` : `${v}${opt.unit || ""}`;
      if (ticks) for (const b of ticks.children) b.classList.toggle("on", b.textContent === String(v));
      onChange(v);
    }
    input.addEventListener("input", sync);
    sync();

    return el("fieldset", {},
      el("div", { class: "opt-head" }, el("label", { class: "opt-label", for: id }, opt.label), badge),
      input, ticks,
      opt.help ? el("p", { class: "opt-help" }, opt.help) : null);
  },

  choice(opt, value, onChange, disabled) {
    return el("fieldset", {},
      el("div", { class: "opt-head" }, el("legend", { class: "opt-label" }, opt.label)),
      el("div", { class: "segmented" },
        opt.choices.map((c) =>
          el("label", {},
            el("input", {
              type: "radio", name: `opt-${opt.key}`, value: c.value, checked: c.value === value, disabled,
              onchange: () => onChange(c.value),
            }),
            el("span", {}, c.label)))),
      opt.help ? el("p", { class: "opt-help" }, opt.help) : null);
  },

  toggle(opt, value, onChange, disabled) {
    return el("fieldset", {},
      el("label", { class: "toggle" },
        el("span", { class: "opt-label" }, opt.label),
        el("input", { type: "checkbox", checked: !!value, disabled, onchange: (e) => onChange(e.target.checked) }),
        el("span", { class: "switch", "aria-hidden": "true" })),
      opt.help ? el("p", { class: "opt-help" }, opt.help) : null);
  },
};

function renderStepper() {
  const m = mode();
  const steps = ["Sign in", ...m.steps];
  let active = -1;
  let done = 0;
  if (app.state === "launching" || app.state === "logging_in") active = 0;
  else if (app.state === "waiting") { active = 1; done = 1; }
  else if (app.state === "running" || app.state === "stopping") { active = steps.length - 1; done = active; }
  else if (app.state === "ready") done = app.finished ? steps.length : 1;

  $("stepper").replaceChildren(
    ...steps.map((s, i) =>
      el("li", { class: i === active ? "active" : i < done ? "done" : "" }, el("span", {}, s)))
  );
}

function renderStats(bumpKeys = []) {
  const m = mode();
  $("stats").replaceChildren(
    ...m.stats.map((s) =>
      el("div", { class: `stat${s.accent ? " accent" : ""}${bumpKeys.includes(s.key) ? " bump" : ""}` },
        el("div", { class: "stat-label" }, s.label),
        el("div", { class: "stat-value" }, fmt(app.values[s.key], s.format))))
  );

  const p = app.progress == null ? 0 : Math.min(1, Math.max(0, app.progress));
  $("ring-fill").style.strokeDashoffset = String(RING_LEN * (1 - p));
  $("ring-value").textContent = app.progress == null ? "—" : `${Math.round(p * 100)}%`;
  $("ring-label").textContent = app.progressLabel || "progress";
}

function renderStatus() {
  const pill = $("status-pill");
  pill.dataset.state = app.state;
  $("status-label").textContent = STATE_TEXT[app.state] || app.state;
  $("status-detail").textContent = app.detail || "";

  const chip = $("live-chip");
  chip.textContent = app.state === "running" ? "live" : app.finished && app.state === "ready" ? "finished" : isBusy() ? STATE_TEXT[app.state] : "idle";
  chip.style.setProperty("--c", app.state === "running" ? "var(--accent)" : app.finished ? "var(--ok)" : isBusy() ? "var(--info)" : "var(--faint)");

  const m = mode();
  const primary = $("primary-btn");
  const busy = isBusy();
  primary.classList.toggle("is-stop", busy);
  primary.disabled = app.state === "stopping" || app.lostConnection;
  $("primary-icon").textContent = busy ? "■" : "▶";
  $("primary-label").textContent =
    app.state === "stopping" ? "Stopping…" : busy ? "Stop" : `Start ${m.name}`;

  const connect = $("connect-btn");
  connect.hidden = !(app.state === "offline" || app.state === "error");
  connect.disabled = app.lostConnection;

  const hints = {
    offline: "Start opens a browser window — sign in with Google there first.",
    error: "Something went wrong. Check the activity log, then try again.",
    launching: "Opening the browser…",
    logging_in: "Sign in with Google in the browser window.",
    ready: "Signed in. Adjust the options, then start.",
    waiting: app.detail,
    running: "Keep the browser window open. You can stop at any time.",
    stopping: "Finishing the current step…",
  };
  $("action-hint").textContent = hints[app.state] || "";
}

function renderAll() {
  renderModes();
  renderModeInfo();
  renderOptions();
  renderStepper();
  renderStats();
  renderStatus();
}

// ---------- log ----------
const MARKS = { info: "•", success: "✓", warn: "!", error: "✕" };

function addLog(event) {
  const log = $("log");
  log.querySelector(".empty")?.remove();
  const d = new Date((event.ts || Date.now() / 1000) * 1000);
  const time = d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
  const nearBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 40;
  log.append(
    el("li", { dataset: { level: event.level } },
      el("time", {}, time),
      el("span", { class: "mark" }, MARKS[event.level] || "•"),
      el("span", { class: "msg" }, event.message))
  );
  while (log.children.length > 400) log.firstChild.remove();
  if (nearBottom) log.scrollTop = log.scrollHeight;
}

function emptyLog() {
  $("log").replaceChildren(el("li", { class: "empty" }, "Nothing yet. Press start to begin."));
}

// ---------- events ----------
function applyState(event) {
  const prev = app.state;
  app.state = event.state;
  app.detail = event.detail || "";
  if (event.mode) app.runningModeId = event.mode;
  if (prev !== "launching" && event.state === "launching") { app.finished = false; app.values = {}; app.progress = null; }
  if (BUSY.has(prev) !== BUSY.has(app.state)) {
    if (isBusy() && app.runningModeId && app.runningModeId !== app.modeId) app.modeId = app.runningModeId;
    renderAll();
  } else {
    renderStepper();
    renderStatus();
  }
}

function handle(event) {
  switch (event.type) {
    case "state":
      applyState(event);
      break;
    case "log":
      addLog(event);
      break;
    case "stats": {
      const changed = Object.keys(event.values).filter((k) => app.values[k] !== event.values[k]);
      app.values = { ...app.values, ...event.values };
      app.progress = event.progress;
      app.progressLabel = event.progress_label;
      renderStats(changed.filter((k) => k !== "remaining"));
      break;
    }
    case "summary": {
      app.finished = true;
      const m = app.modes.find((x) => x.id === event.mode) || mode();
      const parts = m.stats
        .filter((s) => s.key in event.values)
        .map((s) => `${s.label} ${fmt(event.values[s.key], s.format)}`);
      toast(`Run complete — ${parts.join(" · ")}`);
      renderStepper();
      renderStatus();
      break;
    }
  }
}

async function bootstrap() {
  const res = await fetch("/api/bootstrap");
  const data = await res.json();
  app.modes = data.modes;
  $("version").textContent = `v${data.version}`;

  let saved = null;
  try { saved = localStorage.getItem("kanabot.mode"); } catch {}
  app.modeId = (data.modes.find((m) => m.id === saved) || data.modes[0]).id;

  if (data.state) {
    app.state = data.state.state;
    app.detail = data.state.detail || "";
    app.runningModeId = data.running_mode || null;
    if (isBusy() && app.runningModeId) app.modeId = app.runningModeId;
  }
  if (data.stats) {
    app.values = data.stats.values;
    app.progress = data.stats.progress;
    app.progressLabel = data.stats.progress_label;
  }
  app.finished = !!data.summary && app.state === "ready";

  emptyLog();
  data.logs.forEach(addLog);
  renderAll();
}

function connectEvents() {
  const source = new EventSource("/api/events");
  source.onopen = () => {
    if (app.lostConnection) {
      app.lostConnection = false;
      $("conn-banner").hidden = true;
      bootstrap();
    }
  };
  source.onmessage = (e) => handle(JSON.parse(e.data));
  source.onerror = () => {
    if (app.quitting) { source.close(); return; }
    app.lostConnection = true;
    $("conn-banner").hidden = false;
    renderStatus();
  };
}

// ---------- actions ----------
$("primary-btn").addEventListener("click", () => {
  if (isBusy()) return post("/api/stop");
  const m = mode();
  post("/api/start", { mode: m.id, options: loadOptions(m) });
});
$("connect-btn").addEventListener("click", () => post("/api/connect"));
$("clear-log").addEventListener("click", emptyLog);
$("quit-btn").addEventListener("click", async () => {
  if (isBusy() && !confirm("A session is running. Quit Kana Bot anyway?")) return;
  app.quitting = true;
  await post("/api/quit");
  $("closed-overlay").hidden = false;
});

bootstrap()
  .then(connectEvents)
  .catch(() => {
    app.lostConnection = true;
    $("conn-banner").hidden = false;
    connectEvents();
  });
