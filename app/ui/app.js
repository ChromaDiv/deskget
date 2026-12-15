/* DeskGet interface. Talks to the local core over /api; live state arrives as server-sent events. */
"use strict";

// ------------------------------------------------------------------ plumbing
const params = new URLSearchParams(location.search);
const TOKEN = params.get("t") || sessionStorage.getItem("ddm-token") || "";
sessionStorage.setItem("ddm-token", TOKEN);
if (params.get("t")) history.replaceState(null, "", location.pathname + location.hash);

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const icon = (id, cls = "ic") => `<svg class="${cls}"><use href="#${id}"/></svg>`;
const native = () => window.pywebview && window.pywebview.api;
// Shortcut labels: ⌘ on a Mac, Ctrl elsewhere (the keys themselves accept either).
const MOD = /Mac/.test(navigator.platform) ? "⌘" : "Ctrl";

async function api(path, body) {
  const res = await fetch(path, {
    method: body === undefined ? "GET" : "POST",
    headers: { "X-DDM-Token": TOKEN, "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  let data = {};
  try { data = await res.json(); } catch { /* empty */ }
  if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
  return data;
}

// ------------------------------------------------------------------ formatting
const UNITS = ["B", "KB", "MB", "GB", "TB"];
function size(n, digits) {
  if (n == null || n < 0) return "—";
  let v = n, u = 0;
  while (v >= 1024 && u < UNITS.length - 1) { v /= 1024; u++; }
  if (u === 0) return `${Math.round(v)} B`;
  const d = digits ?? (v >= 100 ? 0 : v >= 10 ? 1 : 2);
  return `${v.toFixed(d)} ${UNITS[u]}`;
}
const speed = (b) => (b > 0 ? `${size(b)}/s` : "—");   // 2.11 MB/s, 21.4 MB/s, 214 MB/s
function eta(s) {
  if (s == null || s < 0 || !isFinite(s)) return "—";
  s = Math.round(s);
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60), sec = s % 60;
  if (m < 60) return `${m}m ${String(sec).padStart(2, "0")}s`;
  const h = Math.floor(m / 60);
  if (h < 48) return `${h}h ${String(m % 60).padStart(2, "0")}m`;
  return `${Math.floor(h / 24)}d ${h % 24}h`;
}
function ago(ts) {
  if (!ts) return "—";
  const d = (Date.now() / 1000 - ts);
  if (d < 45) return "just now";
  if (d < 3600) return `${Math.round(d / 60)}m ago`;
  if (d < 86400) return `${Math.round(d / 3600)}h ago`;
  const date = new Date(ts * 1000);
  if (d < 172800) return "Yesterday";
  return date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}
const fullDate = (ts) => (ts ? new Date(ts * 1000).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "—");
function urlName(url) {
  try { const seg = decodeURIComponent(new URL(url).pathname.split("/").filter(Boolean).pop() || ""); return seg; } catch { return ""; }
}
const nameOf = (it) => it.filename || urlName(it.url) || host(it.url) || "Checking the link…";
const host = (url) => { try { return new URL(url).hostname.replace(/^www\./, ""); } catch { return ""; } };
// The percentage never goes back while a download runs: a size that grows mid-way (a video's
// sound after its picture, an estimate made exact) holds the number until the bytes catch up.
const highWater = new Map();
const pct = (it) => {
  const raw = it.size > 0 ? Math.min(100, (it.downloaded / it.size) * 100) : it.status === "Completed" ? 100 : 0;
  if (!(it.downloaded > 0)) { highWater.delete(it.id); return raw; }      // started again from nothing
  const p = Math.max(raw, highWater.get(it.id) || 0);
  highWater.set(it.id, p);
  return p;
};
const pctText = (it) => { const p = pct(it); return p >= 99.95 && it.status !== "Completed" ? "99.9%" : `${p < 10 && p > 0 ? p.toFixed(1) : Math.floor(p)}%`; };
function shortFolder(path) {
  const parts = String(path || "").split(/[\\/]/).filter(Boolean);
  return parts.slice(-2).join(" › ") || path;
}

// ------------------------------------------------------------------ state
const S = {
  items: new Map(), queues: [], stats: {}, settings: {}, env: {}, cats: [],
  filter: "all", search: "", sort: { key: "smart", asc: false },
  sel: new Set(), anchor: null, seq: 0, ev: 0,
  seen: new Set(JSON.parse(localStorage.getItem("ddm-seen") || "[]")),
  stall: new Map(), offers: [], offerIds: new Set(), started: Date.now() / 1000, autoPick: true,
};
const isSimple = () => document.documentElement.dataset.view !== "full";
const rows = new Map();     // id -> row element
let dirtyAll = true;
const dirtyIds = new Set();
let frame = 0;

function saveSeen() {
  const arr = Array.from(S.seen).slice(-3000);
  localStorage.setItem("ddm-seen", JSON.stringify(arr));
}
function markSeen(id) {
  const it = S.items.get(id);
  if (it && it.status === "Completed" && !S.seen.has(id)) { S.seen.add(id); saveSeen(); dirtyIds.add(id); }
}
const isNew = (it) => it.status === "Completed" && !S.seen.has(it.id) && it.completed_at > S.started - 86400;

function schedule(all = false) {
  if (all) dirtyAll = true;
  if (!frame) frame = requestAnimationFrame(render);
}

// ------------------------------------------------------------------ boot
async function boot() {
  if (MOD !== "Ctrl") {  // the page's own labels (search box, button tips) are written for Windows
    for (const k of $$("kbd")) k.textContent = k.textContent.replace("Ctrl", MOD);
    for (const el of $$("[title*='Ctrl+']")) el.title = el.title.replace("Ctrl+", MOD);
  }
  let state;
  try { state = await api("/api/state"); } catch (e) {
    document.body.innerHTML = `<div class="empty"><div class="empty__card"><h3>DeskGet could not start its window</h3><p>${esc(e.message)}. Close it and open it again.</p></div></div>`;
    return;
  }
  for (const it of state.items) {
    S.items.set(it.id, it);
    // Already stalled when the window opened: no need to wait out the grace period again.
    if (it.status === "Downloading") S.stall.set(it.id, it.speed > 0 ? Date.now() : Date.now() - 5000);
  }
  S.queues = state.queues; S.stats = state.stats; S.settings = state.settings; S.env = state.env; S.cats = state.categories;
  S.seq = state.seq; S.ev = state.event_seq;
  // Finished before this window opened: not news.
  for (const it of state.items) if (it.status === "Completed") S.seen.add(it.id);
  saveSeen();
  $("#version").textContent = `v${state.version}`;
  applyTheme();
  markView();
  buildRail();
  wire();
  schedule(true);
  connect();
  S.popups = !!state.popups;
  // With popup windows on, the core shows each browser link in its own New download window.
  if (!(S.popups && S.settings.show_new_window !== false)) for (const offer of state.offers || []) queueOffer(offer);
  const deep = /sel=([\w-]+)/.exec(location.hash);       // #sel=<id>: open on one download
  if (deep && S.items.has(deep[1])) select(deep[1], true, true);
  const view = /view=(simple|full)/.exec(location.hash);     // #view=simple|full
  if (view) setView(view[1]);
  const open = /open=([\w:]+)/.exec(location.hash);        // #open=add|grab|batch|queue|settings:<pane>
  if (open) {
    const [what, arg] = open[1].split(":");
    if (what === "add") { const u = /url=([^&]+)/.exec(location.hash); openAdd({ urls: u ? [decodeURIComponent(u[1])] : [] }); }
    else if (what === "grab") { const u = /url=([^&]+)/.exec(location.hash); openGrab(u ? decodeURIComponent(u[1]) : ""); }
    else if (what === "batch") openBatch();
    else if (what === "queue") openQueue(S.queues[0]);
    else if (what === "settings") openSettings(arg);
  }
  if (!S.settings.onboarded) setTimeout(() => api("/api/settings", { onboarded: true }).catch(() => {}), 4000);
}

function connect() {
  const es = new EventSource(`/api/events?t=${encodeURIComponent(TOKEN)}&seq=${S.seq}&ev=${S.ev}`);
  es.onmessage = (msg) => {
    const ch = JSON.parse(msg.data);
    S.seq = ch.seq; S.ev = ch.event_seq;
    const now = Date.now();
    for (const it of ch.items) {
      const prev = S.items.get(it.id);
      if (!prev || prev.status !== it.status || prev.queue !== it.queue || prev.order !== it.order) dirtyAll = true;
      if (it.speed > 0 || it.status !== "Downloading") S.stall.set(it.id, now);
      else if (!S.stall.has(it.id)) S.stall.set(it.id, now);
      S.items.set(it.id, it);
      dirtyIds.add(it.id);
    }
    for (const id of ch.removed) { S.items.delete(id); S.sel.delete(id); dirtyAll = true; }
    S.stats = ch.stats;
    const qsig = JSON.stringify(ch.queues);
    if (qsig !== S._qsig) { S._qsig = qsig; S.queues = ch.queues; buildRail(); }
    for (const e of ch.events) onEvent(e);
    schedule();
  };
  es.onerror = () => { es.close(); setTimeout(connect, 1500); };
}

// ------------------------------------------------------------------ events from the core
function onEvent(e) {
  switch (e.type) {
    case "completed": {
      const it = S.items.get(e.id);
      if (S.settings.sound) chime();
      if (S.settings.notify) toast({
        kind: "good", icon: "i-done", title: e.filename, text: `Finished · ${size(e.size)}`,
        actions: [["Open", () => api("/api/open", { id: e.id, what: "file" }).catch(fail)],
                  ["Show in folder", () => api("/api/open", { id: e.id, what: "folder" }).catch(fail)]],
        ttl: 9000,
      });
      if (it) dirtyIds.add(it.id);
      break;
    }
    case "failed":
      toast({ kind: "bad", icon: "i-alert", title: e.filename, text: e.error,
              actions: [["Show", () => select(e.id, true)]], ttl: 12000 });
      break;
    case "clipboard":
      toast({ kind: "good", icon: "i-link", title: "Download the link you copied?", text: e.url,
              actions: [["Download", () => openAdd({ urls: [e.url] })]], ttl: 10000 });
      break;
    case "offer": queueOffer(e.offer); break;
    case "grab": if (!$("#dlg-grab").open) openGrab(e.url); break;
    case "settings": S.settings = e.settings; applyTheme(); renderLimiter(); if ($("#dlg-settings").open) renderSettings(); break;
    case "tool": S.env = e.env; if ($("#dlg-settings").open) renderSettings();
      if (e.tool.state === "done") toast({ kind: "good", icon: "i-done", title: { ffmpeg: "ffmpeg is ready", deno: "YouTube support is ready" }[e.name] || "Video support updated", text: e.tool.note || (e.name === "deno" ? "YouTube videos can now be saved" : "HD video can now be saved"), ttl: 7000 });
      if (e.tool.state === "error") toast({ kind: "bad", icon: "i-alert", title: "The download did not finish", text: e.tool.error, ttl: 9000 });
      break;
    case "all_done": {
      const words = { quit: "DeskGet quits in a few seconds", sleep: "The computer sleeps in 30 seconds", shutdown: "The computer shuts down in 60 seconds" };
      toast({ kind: "warn", icon: "i-power", title: "All downloads finished", text: words[e.action] || "",
              actions: e.action === "quit" ? [] : [["Cancel", () => api("/api/cancel-power", {}).catch(fail)]], ttl: 60000 });
      $("#after-all").value = "nothing"; renderAfter();
      break;
    }
    case "after_all": $("#after-all").value = e.action; renderAfter(); break;
  }
}

function queueOffer(offer) {
  if (!offer || S.offerIds.has(offer.id)) return;
  S.offerIds.add(offer.id);
  S.offers.push(offer);
  nextOffer();
}
function nextOffer() {
  if (!S.offers.length || $("#dlg-add").open) return;
  const offer = S.offers.shift();
  openAdd({ urls: [offer.url], offer });
}

// ------------------------------------------------------------------ the list
const RANK = { Downloading: 0, Verifying: 0, Queued: 1, Paused: 2, Error: 3, Cancelled: 4, Completed: 5 };
function visible() {
  const q = S.search.trim().toLowerCase();
  const f = S.filter;
  let list = Array.from(S.items.values()).filter((it) => {
    if (f === "active" && !(it.status === "Downloading" || it.status === "Verifying")) return false;
    if (f === "unfinished" && it.status === "Completed") return false;
    if (f === "completed" && it.status !== "Completed") return false;
    if (f === "failed" && !(it.status === "Error" || it.status === "Cancelled")) return false;
    if (f.startsWith("cat:") && it.category !== f.slice(4)) return false;
    if (f.startsWith("queue:") && it.queue !== f.slice(6)) return false;
    if (q && !(it.filename.toLowerCase().includes(q) || it.url.toLowerCase().includes(q))) return false;
    return true;
  });
  const { key, asc } = S.sort;
  const dir = asc ? 1 : -1;
  const cmp = {
    smart: (a, b) => (RANK[a.status] - RANK[b.status])
      || (a.status === "Queued" && b.status === "Queued" ? a.order - b.order : 0)
      || (a.status === "Completed" ? b.completed_at - a.completed_at : b.created_at - a.created_at),
    name: (a, b) => dir * a.filename.localeCompare(b.filename, undefined, { numeric: true }),
    size: (a, b) => dir * (a.size - b.size),
    progress: (a, b) => dir * (pct(a) - pct(b)),
    speed: (a, b) => dir * (a.speed - b.speed),
    eta: (a, b) => dir * ((a.eta < 0 ? 1e12 : a.eta) - (b.eta < 0 ? 1e12 : b.eta)),
    added: (a, b) => dir * (a.created_at - b.created_at),
  }[key];
  if (f.startsWith("queue:") && key === "smart") list.sort((a, b) => a.order - b.order);
  else list.sort(cmp);
  return list;
}

const ROW_HTML = `
  <div class="row__name"><span class="kind"><svg class="ic"><use/></svg></span><span class="row__text"><span class="row__file"></span><span class="row__sub"></span><span class="pbar"><i></i></span></span></div>
  <div class="cellstrip"><div class="strip"></div><div class="cellstrip__meta"><span class="pct"></span><span class="got"></span></div></div>
  <div class="cell cell--size"></div><div class="cell cell--speed"></div><div class="cell cell--eta"></div><div class="cell cell--added"></div>
  <div class="row__act"><button data-act="progress" title="Show progress window">${icon("i-gauge")}</button><button data-act="toggle"><svg class="ic"><use/></svg></button><button data-act="folder" title="Show in folder">${icon("i-folder")}</button><button data-act="more" title="More">${icon("i-more")}</button></div>`;

function makeRow(id) {
  const el = document.createElement("div");
  el.className = "row";
  el.dataset.id = id;
  el.setAttribute("role", "row");
  el.tabIndex = -1;
  el.innerHTML = ROW_HTML;
  el._ = {
    kindUse: $(".kind use", el), kind: $(".kind", el), file: $(".row__file", el), sub: $(".row__sub", el),
    strip: $(".strip", el), pbar: $(".pbar", el), pfill: $(".pbar > i", el), pct: $(".pct", el), got: $(".got", el), size: $(".cell--size", el),
    speed: $(".cell--speed", el), eta: $(".cell--eta", el), added: $(".cell--added", el),
    toggle: $('[data-act="toggle"]', el), toggleUse: $('[data-act="toggle"] use', el), sig: {},
  };
  return el;
}

function setText(el, key, value, sig) {
  if (sig[key] !== value) { sig[key] = value; el.textContent = value; }
}

function stateClass(it) {
  if (it.status === "Downloading" || it.status === "Verifying") {
    const stalled = it.status === "Downloading" && it.downloaded > 0 && (Date.now() - (S.stall.get(it.id) || Date.now()) > 4000 || (!it.speed && it.kind !== "video" && it.active_connections === 0));
    return stalled ? "is-active is-retry" : "is-active";
  }
  return { Paused: "is-paused", Queued: "is-paused", Error: "is-error", Cancelled: "is-error", Completed: "is-done" }[it.status] || "";
}

function queueName(id) { return (S.queues.find((q) => q.id === id) || {}).name || "a queue"; }

function subline(it) {
  const h = host(it.page_url || it.url);
  switch (it.status) {
    case "Downloading": {
      const stalled = it.downloaded > 0 && (Date.now() - (S.stall.get(it.id) || Date.now()) > 4000 || (!it.speed && it.kind !== "video" && it.active_connections === 0));
      if (stalled) return ["Reconnecting", "no data from the server"];
      if (it.kind === "video") return ["Downloading video", h];
      const c = it.active_connections || 0;
      return ["Downloading", `${c} connection${c === 1 ? "" : "s"} · ${h}`];
    }
    case "Verifying": return ["Checking the file", ""];
    case "Queued": return it.queue ? [`Waiting`, `in ${queueName(it.queue)} · ${h}`] : ["Starting", h];
    case "Paused": return ["Paused", it.size > 0 ? (it.resumable ? `${pctText(it)} done` : "restarts from the beginning") : h];
    case "Error": return ["Stopped", it.error || "Unknown error"];
    case "Cancelled": return ["Cancelled", h];
    case "Completed": return [`Finished ${ago(it.completed_at)}`, shortFolder(it.folder)];
  }
  return [it.status, h];
}

/* Segmented bar: one band per byte range, filled to its position. */
function bandsFor(it, max = 28) {
  const segs = it.segments || [];
  if (!segs.length || it.size <= 0) {
    return [{ w: 1, f: it.status === "Completed" ? 1 : pct(it) / 100, live: it.status === "Downloading" }];
  }
  let bands = segs.slice().sort((a, b) => a[0] - b[0]).map(([s, e, p]) => {
    const total = Math.max(1, e - s + 1);
    const done = Math.max(0, Math.min(p, e + 1) - s);
    return { w: total, d: done, live: it.status === "Downloading" && p <= e };
  });
  while (bands.length > max) {               // merge neighbours, keeping every byte counted
    const next = [];
    for (let i = 0; i < bands.length; i += 2) {
      const a = bands[i], b = bands[i + 1];
      next.push(b ? { w: a.w + b.w, d: a.d + b.d, live: a.live || b.live } : a);
    }
    bands = next;
  }
  return bands.map((b) => ({ w: b.w, f: b.d / b.w, live: b.live && b.f !== 1 }));
}

function drawStrip(strip, it, max) {
  const unknown = it.status === "Downloading" && it.size <= 0;
  strip.classList.toggle("strip--flow", unknown);
  const bands = unknown ? [{ w: 1, f: 0, live: true }] : bandsFor(it, max);
  if (strip.children.length !== bands.length) {
    strip.innerHTML = bands.map(() => `<span class="band"><i></i></span>`).join("");
  }
  const total = bands.reduce((s, b) => s + b.w, 0) || 1;
  bands.forEach((b, i) => {
    const el = strip.children[i];
    const grow = (b.w / total).toFixed(5);
    if (el._g !== grow) { el._g = grow; el.style.flex = `${grow} 1 0`; }
    const w = `${(b.f * 100).toFixed(2)}%`;
    if (el._w !== w) { el._w = w; el.firstChild.style.width = w; }
    el.classList.toggle("is-live", !!b.live);
  });
}

function updateRow(el, it) {
  const r = el._, sig = r.sig;
  const cls = `row ${stateClass(it)}${S.sel.has(it.id) ? " is-sel" : ""}`;
  if (el.className !== cls) el.className = cls;
  el.setAttribute("aria-selected", S.sel.has(it.id) ? "true" : "false");
  const kind = `#k-${S.cats.includes(it.category) ? it.category : "Other"}`;
  if (sig.kind !== kind) { sig.kind = kind; r.kindUse.setAttribute("href", kind); }
  r.kind.classList.toggle("is-new", isNew(it));
  setText(r.file, "file", nameOf(it), sig);
  r.file.title = nameOf(it);
  const [st, rest] = subline(it);
  const subKey = `${st}|${rest}`;
  if (sig.sub !== subKey) { sig.sub = subKey; r.sub.innerHTML = `<span class="st">${esc(st)}</span>${rest ? ` · ${esc(rest)}` : ""}`; r.sub.title = `${st} · ${rest}`; }
  if (isSimple()) {
    const flow = it.status === "Downloading" && it.size <= 0;
    r.pbar.classList.toggle("is-flow", flow);
    r.pbar.classList.toggle("is-empty", it.downloaded <= 0 && it.status !== "Downloading");
    const w = it.status === "Completed" ? "100%" : `${pct(it).toFixed(1)}%`;
    if (sig.pw !== w) { sig.pw = w; r.pfill.style.width = w; }
  } else drawStrip(r.strip, it);
  setText(r.pct, "pct", it.status === "Completed" ? "100%" : it.size > 0 ? pctText(it) : it.downloaded ? "" : "", sig);
  setText(r.got, "got", it.status === "Completed" ? "" : it.downloaded > 0 ? size(it.downloaded) : "", sig);
  setText(r.size, "size", size(it.size), sig);
  setText(r.speed, "speed", it.status === "Downloading" ? speed(it.speed) : "", sig);
  setText(r.eta, "eta", it.status === "Downloading" ? eta(it.eta) : "", sig);
  setText(r.added, "added", ago(it.created_at), sig);
  const running = it.status === "Downloading" || it.status === "Verifying" || it.status === "Queued";
  const tog = it.status === "Completed" ? "#i-folder" : running ? "#i-pause" : "#i-play";
  if (sig.tog !== tog) {
    sig.tog = tog; r.toggleUse.setAttribute("href", tog === "#i-folder" ? "#i-refresh" : tog);
    r.toggle.title = it.status === "Completed" ? "Download again" : running ? "Pause" : "Resume";
  }
}

function render() {
  frame = 0;
  const body = $("#rows");
  if (dirtyAll) {
    dirtyAll = false;
    const list = visible();
    const ids = list.map((it) => it.id);
    const keep = new Set(ids);
    for (const [id, el] of rows) if (!keep.has(id)) { el.remove(); rows.delete(id); }
    // FLIP: remember where existing rows were, reorder, then glide them into place.
    const first = new Map();
    const animate = ids.length < 400 && !matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (animate) for (const id of ids) { const el = rows.get(id); if (el && el.isConnected) first.set(id, el.offsetTop); }
    let prev = null;
    for (const id of ids) {
      let el = rows.get(id);
      if (!el) { el = makeRow(id); rows.set(id, el); updateRow(el, S.items.get(id)); }
      const want = prev ? prev.nextSibling : body.firstChild;
      if (want !== el) body.insertBefore(el, want);
      prev = el;
    }
    if (animate && first.size) {
      for (const [id, top] of first) {
        const el = rows.get(id);
        const dy = top - el.offsetTop;
        if (dy) el.animate([{ transform: `translateY(${dy}px)` }, { transform: "none" }], { duration: 167, easing: "cubic-bezier(0,0,0,1)" });
      }
    }
    for (const id of ids) updateRow(rows.get(id), S.items.get(id));
    dirtyIds.clear();
    renderEmpty(list.length);
  } else {
    for (const id of dirtyIds) { const el = rows.get(id); const it = S.items.get(id); if (el && it) updateRow(el, it); }
    dirtyIds.clear();
  }
  // Stalled rows turn amber without a server change: refresh the active ones each frame batch.
  for (const [id, el] of rows) { const it = S.items.get(id); if (it && it.status === "Downloading") updateRow(el, it); }
  renderCounts();
  renderLabel();
  renderFoot();
  const anySel = Array.from(S.sel).some((id) => S.items.has(id));
  if ($("#btn-delete").disabled === anySel) $("#btn-delete").disabled = !anySel;
}

function renderEmpty(n) {
  const empty = $("#empty");
  if (n) { empty.hidden = true; return; }
  empty.hidden = false;
  if (S.items.size && (S.search || S.filter !== "all")) {
    const what = S.search ? `Nothing matches “${esc(S.search)}”` : {
      active: "Nothing is downloading", unfinished: "Everything has finished",
      completed: "Nothing has finished yet", failed: "Nothing has stopped" }[S.filter] || "Nothing here";
    empty.className = "empty empty--quiet";
    empty.innerHTML = `<div class="empty__card"><h3>${what}</h3><p>${S.search ? "Search looks at file names and links." : "Pick another list, or add a link."}</p></div>`;
    return;
  }
  empty.className = "empty";
  empty.innerHTML = `<div class="empty__card">
      <span class="empty__icon">${icon("i-down")}</span>
      <h3>No downloads yet</h3>
      <p>Press ${MOD}+V to paste a link, or drag one here from your browser.</p>
      <div class="empty__acts">
        <button class="btn btn--primary" data-go="add">${icon("i-plus")}Add link</button>
        <button class="btn" data-go="grab">${icon("i-grab")}Grab files from a page</button>
      </div>
    </div>`;
}

// ------------------------------------------------------------------ rail
function buildRail() {
  const cats = $("#rail-cats");
  cats.innerHTML = S.cats.map((c) => `<button class="rail__item" data-filter="cat:${c}">${icon("k-" + c)}<span>${c}</span><b data-count="cat:${c}"></b></button>`).join("");
  const qbox = $("#rail-queues");
  qbox.innerHTML = S.queues.map((q) => {
    const dot = q.running ? "is-running" : q.schedule_enabled ? "is-scheduled" : "";
    const sched = q.schedule_enabled ? ` · starts ${q.start_time}` : "";
    return `<div class="qrow" data-q="${q.id}">
      <button class="rail__item" data-filter="queue:${q.id}" title="${esc(q.name)}${q.running ? ": running" : ""}${sched}"><span class="qdot ${dot}"></span>${icon("i-queue", "ic qicon")}<span>${esc(q.name)}</span><b>${q.count || ""}</b></button>
      <button class="qrow__go ${q.running ? "is-running" : ""}" data-qgo="${q.id}" title="${q.running ? "Stop this queue" : "Start this queue"}">${icon(q.running ? "i-pause" : "i-play")}</button>
    </div>`;
  }).join("");
  $$(".rail__item").forEach((b) => { if (!b.title) b.title = b.querySelector("span:not(.qdot)")?.textContent || ""; });
  markFilter();
  renderCounts();
}
function markFilter() {
  $$(".rail__item[data-filter]").forEach((b) => b.classList.toggle("is-on", b.dataset.filter === S.filter));
}
function renderCounts() {
  const c = S.stats.counts || {};
  const cats = S.stats.categories || {};
  $$("[data-count]").forEach((b) => {
    const k = b.dataset.count;
    const n = k.startsWith("cat:") ? cats[k.slice(4)] : c[k];
    const txt = n ? String(n) : "";
    if (b.textContent !== txt) b.textContent = txt;
    b.parentElement.classList.toggle("is-empty", !n && k.startsWith("cat:"));
  });
}

// ------------------------------------------------------------------ the label: the selected download
let labelSig = "";
function renderLabel() {
  const box = $("#label");
  if (isSimple()) { $("#app").classList.remove("has-sel"); if (labelSig) { labelSig = ""; box.innerHTML = ""; } return; }
  let ids = Array.from(S.sel).filter((id) => S.items.has(id));
  if (!ids.length && S.autoPick) { const pick = autoPick(); if (pick) { S.sel = new Set([pick]); S.anchor = pick; ids = [pick]; markRows(); } }
  $("#app").classList.toggle("has-sel", ids.length > 0);
  if (ids.length === 0) { renderOverview(box); return; }
  if (ids.length > 1) { renderMulti(box, ids); return; }
  const it = S.items.get(ids[0]);
  const shape = `${it.id}|${it.status}|${it.error}|${it.checksum}|${it.queue}|${(it.segments || []).length}|${S.queues.length}|${it.filename}|${it.kind}`;
  if (labelSig !== shape) { labelSig = shape; box.innerHTML = labelHTML(it); wireLabel(box, it); }
  updateLabel(box, it);
}

/* With nothing chosen, show the download that matters most: what is moving, else what just
   arrived, else what stopped. Off once the user clears the selection on purpose. */
function autoPick() {
  const all = Array.from(S.items.values());
  const live = all.filter((i) => i.status === "Downloading").sort((a, b) => b.speed - a.speed)[0];
  if (live) return live.id;
  const fresh = all.filter(isNew).sort((a, b) => b.completed_at - a.completed_at)[0];
  if (fresh) return fresh.id;
  const bad = all.filter((i) => i.status === "Error").sort((a, b) => b.created_at - a.created_at)[0];
  return bad ? bad.id : null;
}
function markRows() { for (const [id, el] of rows) el.classList.toggle("is-sel", S.sel.has(id)); }

function renderOverview(box) {
  const c = S.stats.counts || {};
  const sig = `none|${c.all}|${c.completed}|${c.active}|${c.unfinished}`;
  if (labelSig === sig) return;
  labelSig = sig;
  box.innerHTML = `<div class="label__none">
      <h3>No download selected</h3>
      <p>Select one to see its details.</p>
      <div class="shortcuts">
        <div><span>Add a link</span><kbd>${MOD} N</kbd></div>
        <div><span>Paste a copied link</span><kbd>${MOD} V</kbd></div>
        <div><span>Pause or resume</span><kbd>Space</kbd></div>
        <div><span>Open the finished file</span><kbd>Enter</kbd></div>
        <div><span>Remove</span><kbd>Del</kbd></div>
      </div>
    </div>`;
}

function renderMulti(box, ids) {
  const sig = `multi|${ids.join(",")}`;
  const items = ids.map((id) => S.items.get(id));
  const bytes = items.reduce((s, i) => s + Math.max(0, i.size), 0);
  if (labelSig !== sig) {
    labelSig = sig;
    box.innerHTML = `<div class="label__none">
      <h3>${ids.length} downloads selected</h3>
      <p>${size(bytes)} in all.</p>
      <div class="actions" style="margin-top:16px">
        <button class="btn" data-bulk="resume">${icon("i-play")}Resume</button>
        <button class="btn" data-bulk="pause">${icon("i-pause")}Pause</button>
        <button class="btn btn--wide" data-bulk="later">${icon("i-queue")}Move to ${esc(queueName("main"))}</button>
        <button class="btn btn--wide btn--danger-quiet" data-bulk="delete">${icon("i-trash")}Remove…</button>
      </div></div>`;
    $$("[data-bulk]", box).forEach((b) => b.addEventListener("click", () => {
      const a = b.dataset.bulk;
      if (a === "delete") askDelete(ids);
      else if (a === "later") act(ids, "queue", "main");
      else act(ids, a);
    }));
  }
}

function labelHTML(it) {
  const done = it.status === "Completed";
  const running = it.status === "Downloading" || it.status === "Verifying" || it.status === "Queued";
  const primary = done
    ? `<button class="btn btn--primary" data-a="open">${icon("i-down")}Open file</button>`
    : running ? `<button class="btn" data-a="pause">${icon("i-pause")}Pause</button>`
    : `<button class="btn btn--primary" data-a="resume">${icon("i-play")}${it.status === "Error" ? "Try again" : "Resume"}</button>`;
  const queues = [`<option value="">None</option>`].concat(S.queues.map((q) => `<option value="${q.id}">${esc(q.name)}</option>`)).join("");
  return `<div class="label__inner">
    <button class="btn btn--icon label__close" data-a="close" aria-label="Close details">${icon("i-x")}</button>
    <section class="sum" aria-label="Selected download">
      <h3 class="sum__name">${esc(nameOf(it))}</h3>
      <div class="sum__host">${esc(host(it.page_url || it.url))} · ${esc(it.kind === "video" ? "Video" : it.category)}</div>
      <div class="sum__figs" data-f="figs">
        <div class="sum__fig"><span data-f="l1"></span><b data-f="v1"></b></div>
        <div class="sum__fig"><span data-f="l2"></span><b data-f="v2"></b></div>
        <div class="sum__fig"><span data-f="l3"></span><b data-f="v3"></b></div>
      </div>
      <div class="strip" data-f="strip"></div>
      <div class="sum__legend"><span data-f="leg1"></span><span data-f="leg2"></span></div>
      ${it.error ? `<div class="infobar">${icon("i-alert")}<span>${esc(it.error)}</span></div>` : ""}
    </section>
    <div class="actions">
      ${primary}
      <button class="btn" data-a="folder">${icon("i-folder")}Show in folder</button>
      ${!done && it.kind !== "video" ? `<button class="btn" data-a="refresh">${icon("i-link")}Refresh link</button>` : `<button class="btn" data-a="redownload">${icon("i-refresh")}Download again</button>`}
      <button class="btn" data-a="copy">${icon("i-copy")}Copy link</button>
    </div>
    ${it.kind !== "video" && (it.segments || []).length > 1 ? `<section class="sect"><h4 class="sect__title"><span>Connections</span><span data-f="conncount"></span></h4><div class="conns" data-f="conns"></div></section>` : ""}
    ${!done && it.kind !== "video" ? `<section class="sect tune">
      <label class="field"><span class="field__label">Connections <output data-f="connout">${it.connections}</output></span><input type="range" min="1" max="32" value="${it.connections}" data-f="conn"></label>
      <label class="field"><span class="field__label">Speed limit for this file</span><span class="unit"><input type="number" min="0" step="100" placeholder="No limit" value="${it.speed_limit ? Math.round(it.speed_limit / 1024) : ""}" data-f="limit"><i>KB/s</i></span></label>
    </section>` : ""}
    <section class="sect"><h4 class="sect__title">Details</h4>
      <dl class="facts">
        <dt>Link</dt><dd><button class="link-btn" data-a="copy" title="${esc(it.url)}">${esc(it.url)}</button></dd>
        <dt>Saved to</dt><dd><button class="link-btn" data-a="folder" title="${esc(it.folder)}">${esc(it.folder)}</button></dd>
        <dt>Size</dt><dd data-f="bytes"></dd>
        <dt>Can resume</dt><dd>${it.resumable ? "Yes" : it.size > 0 || done ? "No" : "Not known yet"}</dd>
        <dt>Queue</dt><dd><select data-f="queue">${queues}</select></dd>
        <dt>Added</dt><dd>${fullDate(it.created_at)}</dd>
        ${done ? `<dt>Finished</dt><dd>${fullDate(it.completed_at)}</dd>` : ""}
        ${it.checksum ? (() => { const bad = it.status === "Error" && /checksum/i.test(it.error || ""); return `<dt>Checksum</dt><dd class="${bad ? "is-bad" : done ? "is-good" : ""}">${bad ? "Doesn't match" : done ? "Matches" : "Checked when done"}</dd><dt></dt><dd class="wrap">${esc(it.checksum)}</dd>`; })() : ""}
        ${it.has_auth ? `<dt>Login</dt><dd>Saved for this download</dd>` : ""}
      </dl>
    </section>
    <button class="btn btn--danger-quiet" data-a="delete">${icon("i-trash")}Remove from list…</button>
  </div>`;
}

function updateLabel(box, it) {
  const f = (k) => box.querySelector(`[data-f="${k}"]`);
  const done = it.status === "Completed";
  const sum = $(".sum", box);
  sum.classList.toggle("is-error", it.status === "Error");
  sum.classList.toggle("is-paused", it.status === "Paused" || it.status === "Queued");
  const retrying = stateClass(it).includes("is-retry");
  sum.classList.toggle("is-live", it.status === "Downloading" || it.status === "Verifying");
  sum.classList.toggle("is-retry", retrying);
  box.querySelector(".conns")?.classList.toggle("is-retry", retrying);
  const figs = done ? [["Size", size(it.size)], ["Took", it.started_at ? eta((it.completed_at || 0) - (it.started_at || it.created_at)) : "—"], ["Finished", ago(it.completed_at)]]
    : it.status === "Downloading" ? [["Received", size(it.downloaded)], ["Speed", speed(it.speed)], ["Time left", eta(it.eta)]]
    : [["Received", size(it.downloaded)], ["Size", size(it.size)], ["Done", it.size > 0 ? pctText(it) : "—"]];
  figs.forEach(([l, v], i) => { setIf(f(`l${i + 1}`), l); setIf(f(`v${i + 1}`), v); });
  const blank = !done && it.downloaded <= 0 && it.size <= 0 && it.status !== "Downloading";
  f("figs").hidden = blank;
  drawStrip(f("strip"), it, 64);
  const segs = (it.segments || []).length;
  setIf(f("leg1"), it.size > 0 ? `${pctText(it)} of ${size(it.size)}` : it.downloaded ? `${size(it.downloaded)} received · size unknown` : "Nothing received yet · size unknown");
  setIf(f("leg2"), it.kind === "video" ? "Video and audio" : segs > 1 ? `${segs} parts` : "");
  setIf(f("bytes"), it.size >= 0 ? `${it.size.toLocaleString()} bytes` : "Not known yet");
  const conns = f("conns");
  if (conns) {
    const list = (it.segments || []).slice().sort((a, b) => a[0] - b[0]).slice(0, 48);
    if (conns.children.length !== list.length) conns.innerHTML = list.map((_, i) => `<div class="conn"><span>${String(i + 1).padStart(2, "0")}</span><span class="conn__bar"><i></i></span><b></b></div>`).join("");
    let live = 0;
    list.forEach(([s, e, p], i) => {
      const el = conns.children[i];
      const span = Math.max(1, e - s + 1), got = Math.max(0, Math.min(p, e + 1) - s);
      const fr = Math.min(1, got / span);
      el.querySelector("i").style.width = `${(fr * 100).toFixed(1)}%`;
      const isLive = it.status === "Downloading" && p <= e;
      if (isLive) live++;
      el.classList.toggle("is-live", isLive);
      const txt = fr >= 1 ? `${size(span)} · done` : `${size(got)} / ${size(span)}${isLive ? "" : " · waiting"}`;
      const b = el.querySelector("b");
      if (b.textContent !== txt) b.textContent = txt;
      el.title = `Bytes ${s.toLocaleString()} to ${e.toLocaleString()}`;
    });
    setIf(f("conncount"), retrying ? `${it.active_connections || live} open, waiting for data` : it.status === "Downloading" ? `${it.active_connections || live} active` : `${list.length} parts`);
  }
  const q = f("queue");
  if (q && document.activeElement !== q) q.value = it.queue || "";
}
function setIf(el, text) { if (el && el.textContent !== text) el.textContent = text; }

function wireLabel(box, it) {
  const id = it.id;
  $$("[data-a]", box).forEach((b) => b.addEventListener("click", () => itemAction(id, b.dataset.a)));
  const conn = box.querySelector('[data-f="conn"]');
  if (conn) {
    const paint = () => { conn.style.setProperty("--p", `${((conn.value - 1) / 31) * 100}%`); box.querySelector('[data-f="connout"]').textContent = conn.value; };
    paint();
    conn.addEventListener("input", paint);
    conn.addEventListener("change", () => act([id], "connections", Number(conn.value)));
  }
  const lim = box.querySelector('[data-f="limit"]');
  if (lim) lim.addEventListener("change", () => act([id], "speed_limit", Math.max(0, Number(lim.value || 0)) * 1024));
  const q = box.querySelector('[data-f="queue"]');
  if (q) q.addEventListener("change", () => act([id], "queue", q.value));
}

// ------------------------------------------------------------------ actions
const fail = (e) => toast({ kind: "bad", icon: "i-alert", title: "That didn't work", text: e.message || String(e), ttl: 7000 });
async function act(ids, action, arg) {
  try { await api("/api/action", { ids, action, arg }); } catch (e) { fail(e); }
}
function itemAction(id, a) {
  const it = S.items.get(id);
  if (!it) return;
  switch (a) {
    case "open": api("/api/open", { id, what: "file" }).then((r) => { if (!r.ok) toast({ kind: "warn", icon: "i-alert", title: "The file is not there any more", text: "It was moved or deleted after it finished.", ttl: 6000 }); }).catch(fail); break;
    case "folder": api("/api/open", { id, what: "folder" }).catch(fail); break;
    case "pause": act([id], "pause"); break;
    case "resume": act([id], "resume"); break;
    case "redownload": act([id], "redownload"); break;
    case "refresh": askRefresh(it); break;
    case "copy": copyText(it.url).then(() => toast({ kind: "good", icon: "i-copy", title: "Link copied", text: it.url, ttl: 3000 })); break;
    case "delete": askDelete([id]); break;
    case "close": S.sel.clear(); S.autoPick = false; labelSig = ""; schedule(true); break;
    case "toggle":
      if (it.status === "Completed") act([id], "redownload");
      else if (["Downloading", "Verifying", "Queued"].includes(it.status)) act([id], "pause");
      else act([id], "resume");
      break;
  }
}
async function copyText(text) {
  try { await navigator.clipboard.writeText(text); } catch {
    const t = document.createElement("textarea"); t.value = text; document.body.appendChild(t); t.select(); document.execCommand("copy"); t.remove();
  }
}

function askDelete(ids) {
  const items = ids.map((id) => S.items.get(id)).filter(Boolean);
  if (!items.length) return;
  const dlg = $("#dlg-delete");
  const done = items.filter((i) => i.status === "Completed").length;
  $("#del-title").textContent = items.length === 1 ? `Remove ${nameOf(items[0])}?` : `Remove ${items.length} downloads?`;
  $("#del-text").textContent = done === items.length
    ? "The finished file stays on your computer unless you delete it too."
    : done === 0 ? "The unfinished bytes are deleted. This can't be undone."
    : "Unfinished bytes are deleted; finished files stay unless you delete them too.";
  $("#del-file").hidden = done === 0;
  dlg.returnValue = "";
  dlg.showModal();
  dlg.onclose = () => {
    const v = dlg.returnValue;
    if (v === "list") act(ids, "delete");
    else if (v === "file") act(ids, "delete_file");
    if (v === "list" || v === "file") { ids.forEach((id) => S.sel.delete(id)); schedule(true); }
  };
}

function askRefresh(it) {
  const dlg = $("#dlg-refresh");
  $("#refresh-url").value = "";
  dlg.returnValue = "";
  dlg.showModal();
  dlg.onclose = async () => {
    const url = $("#refresh-url").value.trim();
    if (dlg.returnValue !== "ok" || !url) return;
    try { await api("/api/item", { id: it.id, url }); toast({ kind: "good", icon: "i-link", title: "Link updated", text: "", ttl: 5000 }); }
    catch (e) { fail(e); }
  };
}

// ------------------------------------------------------------------ selection
function select(id, only = true, scroll = false) {
  if (only) S.sel.clear();
  if (id) { S.sel.add(id); S.anchor = id; markSeen(id); }
  if (scroll && id) {
    if (!visible().some((i) => i.id === id)) { S.filter = "all"; S.search = ""; $("#search").value = ""; markFilter(); dirtyAll = true; }
    requestAnimationFrame(() => rows.get(id)?.scrollIntoView({ block: "nearest" }));
  }
  labelSig = "";
  schedule(true);
}
function rangeSelect(id) {
  const list = visible().map((i) => i.id);
  const a = list.indexOf(S.anchor), b = list.indexOf(id);
  if (a < 0 || b < 0) return select(id);
  S.sel.clear();
  list.slice(Math.min(a, b), Math.max(a, b) + 1).forEach((x) => S.sel.add(x));
  labelSig = "";
  schedule(true);
}
function moveSel(delta, extend) {
  const list = visible().map((i) => i.id);
  if (!list.length) return;
  const cur = S.anchor && list.includes(S.anchor) ? list.indexOf(S.anchor) : -1;
  const next = list[Math.max(0, Math.min(list.length - 1, cur + delta))];
  if (extend) { S.sel.add(next); S.anchor = next; labelSig = ""; schedule(true); }
  else select(next);
  rows.get(next)?.scrollIntoView({ block: "nearest" });
}

// ------------------------------------------------------------------ menus
function openMenu(items, x, y) {
  const m = $("#menu");
  m.innerHTML = items.map((it, i) => it === "-" ? "<hr>" : it.label ? `<div class="menu__label">${esc(it.label)}</div>`
    : `<button data-i="${i}" class="${it.danger ? "is-danger" : ""}" ${it.disabled ? "disabled" : ""} role="menuitem">${it.icon ? icon(it.icon) : ""}<span>${esc(it.text)}</span>${it.kbd ? `<kbd>${it.kbd}</kbd>` : ""}</button>`).join("");
  m.hidden = false;
  const r = m.getBoundingClientRect();
  m.style.left = `${Math.min(x, innerWidth - r.width - 8)}px`;
  m.style.top = `${Math.min(y, innerHeight - r.height - 8)}px`;
  $$("button", m).forEach((b) => b.addEventListener("click", () => { closeMenu(); items[Number(b.dataset.i)].run(); }));
  m.querySelector("button:not(:disabled)")?.focus();
}
function closeMenu() { $("#menu").hidden = true; }

function rowMenu(id, x, y) {
  if (!S.sel.has(id)) select(id);
  const ids = Array.from(S.sel);
  const it = S.items.get(id);
  const many = ids.length > 1;
  const running = ["Downloading", "Verifying", "Queued"].includes(it.status);
  const items = [];
  if (!many && it.status === "Completed") items.push({ icon: "i-down", text: "Open file", kbd: "Enter", run: () => itemAction(id, "open") });
  if (!many && it.status !== "Completed") items.push({ icon: "i-gauge", text: "Show progress", run: () => openProgress(id) });
  if (!many) items.push({ icon: "i-folder", text: "Show in folder", run: () => itemAction(id, "folder") });
  if (!many) items.push("-");
  if (many || it.status !== "Completed") {
    items.push(running && !many ? { icon: "i-pause", text: "Pause", kbd: "Space", run: () => act(ids, "pause") }
      : { icon: "i-play", text: many ? "Resume" : it.status === "Error" ? "Try again" : "Resume", kbd: "Space", run: () => act(ids, "resume") });
    if (many) items.push({ icon: "i-pause", text: "Pause", run: () => act(ids, "pause") });
  }
  if (!many && it.status !== "Completed" && it.kind !== "video") items.push({ icon: "i-link", text: "Refresh link…", run: () => askRefresh(it) });
  items.push({ icon: "i-refresh", text: "Download again", run: () => act(ids, "redownload") });
  if (!many) items.push({ icon: "i-copy", text: "Copy link", run: () => itemAction(id, "copy") });
  items.push("-", { label: "Queue" });
  items.push({ icon: "i-play", text: "Start now", run: () => act(ids, "queue", "") });
  for (const q of S.queues) items.push({ icon: "i-queue", text: `Move to ${q.name}`, disabled: !many && it.queue === q.id, run: () => act(ids, "queue", q.id) });
  if (!many && it.queue) {
    items.push({ icon: "i-chevd", text: "Move up in queue", run: () => act(ids, "up") });
    items.push({ icon: "i-chevd", text: "Move down in queue", run: () => act(ids, "down") });
  }
  items.push("-", { icon: "i-trash", text: many ? `Remove ${ids.length} downloads…` : "Remove…", kbd: "Del", danger: true, run: () => askDelete(ids) });
  openMenu(items, x, y);
}

function mainMenu() {
  const b = $("#btn-menu").getBoundingClientRect();
  openMenu([
    { icon: "i-grab", text: "Grab files from a page…", run: () => openGrab() },
    { icon: "i-batch", text: "Batch links…", run: () => openBatch() },
    "-",
    { icon: "i-import", text: "Import a list of links…", run: () => openBatch(true) },
    { icon: "i-export", text: "Export links…", run: () => exportLinks() },
    "-",
    { icon: "i-done", text: "Clear finished from list", run: () => api("/api/clear", { which: "completed" }).then((r) => toast({ kind: "good", icon: "i-done", title: `Cleared ${r.removed} finished`, text: "The files stay where they are.", ttl: 4000 })).catch(fail) },
    { icon: "i-stop", text: "Clear stopped from list", run: () => api("/api/clear", { which: "failed" }).catch(fail) },
    "-",
    { icon: "i-folder", text: "Open downloads folder", run: () => api("/api/open-folder", {}).catch(fail) },
    { icon: "i-gear", text: "Settings", kbd: `${MOD} ,`, run: () => openSettings() },
    "-",
    { icon: "i-power", text: "Quit DeskGet", run: () => api("/api/quit", {}).catch(() => {}) },
  ], b.right - 240, b.bottom + 6);
}

async function exportLinks() {
  try {
    const { text } = await api("/api/export?which=all");
    if (!text) { toast({ kind: "warn", icon: "i-export", title: "No links to export", text: "Add a download first.", ttl: 4000 }); return; }
    if (native()) { const ok = await native().save_file("deskget-links.txt", text); if (ok) toast({ kind: "good", icon: "i-export", title: "Links saved", text: `${text.split("\n").length} links`, ttl: 4000 }); return; }
    await copyText(text);
    toast({ kind: "good", icon: "i-copy", title: "Links copied", text: `${text.split("\n").length} links are on the clipboard`, ttl: 4000 });
  } catch (e) { fail(e); }
}

// ------------------------------------------------------------------ add a download
const add = { data: null, probeSeq: 0, offer: null, timer: 0 };

async function openAdd(opts = {}) {
  const dlg = $("#dlg-add");
  if (dlg.open) return;
  add.data = null; add.offer = opts.offer || null;
  const ta = $("#add-url");
  let urls = opts.urls || [];
  if (!urls.length) {
    try { const r = await api("/api/clipboard"); if (r.url) urls = [r.url]; } catch { /* no clipboard */ }
  }
  ta.value = urls.join("\n");
  fitTextarea(ta);
  $("#probe").innerHTML = "";
  $("#add-more").open = false;
  for (const k of ["add-limit", "add-checksum", "add-user", "add-pass"]) $("#" + k).value = "";
  const conn = $("#add-conn");
  conn.value = S.settings.max_connections || 16; paintRange(conn, "#add-conn-out");
  $("#add-queue").innerHTML = S.queues.map((q) => `<option value="${q.id}">${esc(q.name)}</option>`).join("");
  const src = $("#add-source");
  if (add.offer) {
    src.hidden = false;
    const from = add.offer.referer ? host(add.offer.referer) : "";
    src.innerHTML = `${icon("i-link")}From your browser${from ? ` · ${esc(from)}` : ""}`;
  } else src.hidden = true;
  dlg.showModal();
  if (ta.value) { probeNow(); $("#add-start").focus({ focusVisible: false }); } else ta.focus();
  dlg.onclose = () => {
    if (add.offer) api("/api/offer-done", { id: add.offer.id }).catch(() => {});
    add.offer = null;
    setTimeout(nextOffer, 250);
  };
}

/* The progress window: a native popup in the desktop app, a small browser window otherwise. */
function openProgress(id, win) {
  if (S.popups) { api("/api/popup", { kind: "progress", id }).catch(fail); return; }
  const url = `popup.html?t=${encodeURIComponent(TOKEN)}#progress=${id}`;
  if (win && !win.closed) { win.location.href = url; win.name = `dg-${id}`; return; }
  window.open(url, `dg-${id}`, "popup,width=560,height=404");
}

function fitTextarea(ta) { ta.style.height = "auto"; ta.style.height = `${Math.min(160, Math.max(40, ta.scrollHeight + 2))}px`; }
function paintRange(input, outSel) {
  const min = Number(input.min || 0), max = Number(input.max || 100);
  input.style.setProperty("--p", `${((input.value - min) / (max - min)) * 100}%`);
  if (outSel) $(outSel).textContent = input.value;
}
const urlsIn = (text) => String(text || "").split(/\s+/).map((s) => s.trim()).filter((s) => /^https?:\/\/\S+$/i.test(s));

function probeNow() {
  clearTimeout(add.timer);
  const urls = urlsIn($("#add-url").value);
  const box = $("#probe");
  if (!urls.length) { box.innerHTML = $("#add-url").value.trim() ? `<div class="probe__error">${icon("i-alert")}<span>That doesn't look like a link. It should start with http:// or https://.</span></div>` : ""; add.data = null; return; }
  if (urls.length > 1) {
    add.data = { many: urls };
    box.innerHTML = `<div class="probe__list">${urls.slice(0, 200).map((u) => `<div>${esc(u)}</div>`).join("")}</div><p class="hint">${urls.length} links</p>`;
    return;
  }
  const seq = ++add.probeSeq;
  box.innerHTML = `<div class="probe__loading"><div class="strip strip--flow"><span class="band"><i></i></span></div>Checking the link…</div>`;
  api("/api/probe", { url: urls[0], username: $("#add-user").value, password: $("#add-pass").value,
                      cookies: add.offer && add.offer.url === urls[0] ? add.offer.cookies : null })
    .then((d) => { if (seq === add.probeSeq) showProbe(d); })
    .catch((e) => { if (seq === add.probeSeq) { add.data = { url: urls[0], failed: true }; box.innerHTML = `<div class="probe__error">${icon("i-alert")}<span>${esc(e.message)}. You can still add it.</span></div>`; } });
}

function showProbe(d) {
  add.data = d;
  const box = $("#probe");
  if (add.offer && add.offer.filename && d.kind === "file" && !d.filename_locked) d.filename = add.offer.filename.split(/[\\/]/).pop() || d.filename;
  if (d.kind === "video") {
    const def = (add.offer && add.offer.quality) || S.settings.video_quality || "best";
    const opts = d.options || [];
    const chosen = opts.find((o) => o.quality === def) || opts[0] || { quality: "best" };
    box.innerHTML = `<div class="video">
      ${d.thumbnail ? `<img class="video__thumb" src="${esc(d.thumbnail)}" alt="">` : `<div class="video__thumb"></div>`}
      <div><div class="video__title">${esc(d.title)}</div><div class="video__by">${esc([d.uploader, d.site, d.duration ? eta(d.duration).replace(/s$/, "s") : ""].filter(Boolean).join(" · "))}</div>
        <div class="probe__folder"><input type="text" id="probe-folder" value="${esc(d.folder)}" spellcheck="false" aria-label="Save to">${native() ? `<button class="btn btn--quiet btn--small" type="button" id="probe-browse">${icon("i-folder")}Browse</button>` : ""}</div></div>
      <div class="qualities" role="radiogroup" aria-label="Quality">${opts.map((o) => `<label><input type="radio" name="vq" value="${o.quality}" ${o.quality === chosen.quality ? "checked" : ""}><span class="${o.needs_ffmpeg ? "is-locked" : ""}" title="${o.needs_ffmpeg ? "Needs ffmpeg: get it in Settings, Video" : ""}">${esc(o.label)}<small>${o.size > 0 ? "~" + size(o.size) : o.needs_ffmpeg ? "needs ffmpeg" : ""}</small></span></label>`).join("")}</div>
      ${!d.ffmpeg ? `<p class="hint" style="grid-column:1/-1">Above 720p most sites send video and sound separately. <button type="button" class="linkish" id="get-ff">Get ffmpeg</button> to join them.</p>` : ""}
    </div>`;
    $("#get-ff")?.addEventListener("click", () => { api("/api/tool", { name: "ffmpeg" }).then(() => toast({ kind: "good", icon: "i-down", title: "Getting ffmpeg", text: "About 90 MB. Progress is in Settings, Video.", ttl: 5000 })).catch(fail); });
  } else {
    const resumable = d.resumable ? `<span class="tag tag--good">${icon("i-check")}Can resume</span>` : d.size >= 0 ? `<span class="tag tag--warn">Can't resume</span>` : "";
    const dup = d.duplicate ? `<span class="tag tag--warn">${icon("i-alert")}Already in your list (${esc(d.duplicate.status.toLowerCase())})</span>` : "";
    const page = d.is_page ? `<span class="tag tag--warn">This is a web page. <button type="button" class="linkish" id="probe-grab">Grab its files instead</button></span>` : "";
    box.innerHTML = `<div class="probe__card">
      <span class="kind">${icon("k-" + (S.cats.includes(d.category) ? d.category : "Other"))}</span>
      <div style="min-width:0">
        <input class="probe__name" type="text" id="probe-name" value="${esc(d.filename)}" spellcheck="false" aria-label="File name">
        <div class="probe__meta"><span class="tag num">${d.size >= 0 ? size(d.size) : "Size unknown"}</span>${resumable}<span class="tag">${esc(d.category)}</span>${dup}${page}${d.needs_auth ? `<span class="tag tag--warn">${icon("i-key")}Needs a user name and password</span>` : ""}</div>
        <div class="probe__folder"><input type="text" id="probe-folder" value="${esc(d.folder)}" spellcheck="false" aria-label="Save to">${native() ? `<button class="btn btn--quiet btn--small" type="button" id="probe-browse">${icon("i-folder")}Browse</button>` : ""}</div>
      </div></div>`;
    $("#probe-grab")?.addEventListener("click", () => { $("#dlg-add").close(); openGrab(d.url); });
    if (d.needs_auth) { $("#add-more").open = true; $("#add-user").focus(); }
  }
  const pf = $("#probe-folder");
  if (pf) requestAnimationFrame(() => { pf.scrollLeft = pf.scrollWidth; });
  $("#probe-browse")?.addEventListener("click", async () => {
    const f = await native().pick_folder($("#probe-folder").value);
    if (f) $("#probe-folder").value = f;
  });
}

async function submitAdd(start) {
  const urls = urlsIn($("#add-url").value);
  if (!urls.length) { $("#add-url").focus(); probeNow(); return; }
  const d = add.data || {};
  const body = {
    urls, start, connections: Number($("#add-conn").value),
    speed_limit: Number($("#add-limit").value || 0) * 1024, checksum: $("#add-checksum").value.trim(),
    username: $("#add-user").value, password: $("#add-pass").value,
    queue: start === "later" ? $("#add-queue").value : "",
  };
  if (urls.length === 1) {
    body.filename = $("#probe-name")?.value.trim() || "";
    body.folder = $("#probe-folder")?.value.trim() || "";
    if (d.kind === "video") { body.kind = "video"; body.quality = ($('input[name="vq"]:checked') || {}).value || "best"; if (body.quality === "audio") body.filename = ""; }
  }
  if (add.offer) { body.referer = add.offer.referer; body.cookies = add.offer.cookies; body.headers = add.offer.headers; if (add.offer.kind === "video" && !body.kind) body.kind = "video"; }
  const btn = start === "later" ? $("#add-later") : $("#add-start");
  btn.disabled = true;
  // Outside the desktop app the progress window is a browser popup: open it now, while the click
  // still counts as the user's, and point it at the download once the core has its id.
  const pre = start === "now" && urls.length === 1 && !S.popups && S.settings.show_progress_window !== false
    ? window.open("about:blank", "", "popup,width=560,height=404") : null;
  try {
    const r = await api("/api/add", body);
    $("#dlg-add").close();
    if (r.ids && r.ids.length === 1) {
      select(r.ids[0], true, true);
      if (start === "now" && S.settings.show_progress_window !== false) openProgress(r.ids[0], pre);
    }
    else if (pre) pre.close();
    if (start === "later") toast({ kind: "good", icon: "i-queue", title: urls.length > 1 ? `${urls.length} downloads queued` : "Added to the queue", text: queueName(body.queue), ttl: 4000 });
  } catch (e) { if (pre) pre.close(); fail(e); }
  finally { btn.disabled = false; }
}

// ------------------------------------------------------------------ grabber
const grab = { files: [], picked: new Set(), types: new Set(), page: "" };
function openGrab(url = "") {
  const dlg = $("#dlg-grab");
  $("#grab-url").value = url;
  $("#grab-list").innerHTML = ""; $("#grab-chips").innerHTML = ""; $("#grab-sum").textContent = "";
  $("#grab-add").disabled = true; $("#grab-later").disabled = true;
  dlg.showModal();
  if (url) runGrab(); else $("#grab-url").focus();
}
async function runGrab() {
  const url = $("#grab-url").value.trim();
  if (!url) return;
  const list = $("#grab-list");
  list.innerHTML = `<div class="searching"><div class="strip strip--flow"><span class="band"><i></i></span></div>Looking for files…</div>`;
  $("#grab-go").disabled = true;
  try {
    const r = await api("/api/grab", { url, depth: Number($("#grab-depth").value) });
    grab.page = url;
    grab.files = r.files;
    const counts = {};
    r.files.forEach((f) => { counts[f.category] = (counts[f.category] || 0) + 1; });
    const common = Object.keys(counts).filter((c) => c !== "Images" && c !== "Other");
    grab.types = new Set(common.length ? common : Object.keys(counts));
    grab.picked = new Set(r.files.filter((f) => grab.types.has(f.category)).map((f) => f.url));
    $("#grab-chips").innerHTML = Object.entries(counts).sort((a, b) => b[1] - a[1]).map(([c, n]) => `<button type="button" class="chip ${grab.types.has(c) ? "is-on" : ""}" data-cat="${c}">${icon("k-" + (S.cats.includes(c) ? c : "Other"))}${c}<b>${n}</b></button>`).join("");
    $$("#grab-chips .chip").forEach((b) => b.addEventListener("click", () => {
      const c = b.dataset.cat;
      const on = !grab.types.has(c);
      on ? grab.types.add(c) : grab.types.delete(c);
      b.classList.toggle("is-on", on);
      grab.files.filter((f) => f.category === c).forEach((f) => on ? grab.picked.add(f.url) : grab.picked.delete(f.url));
      drawGrab();
    }));
    if (!r.files.length) list.innerHTML = `<div class="searching">No files found on ${r.pages > 1 ? `those ${r.pages} pages` : "that page"}.</div>`;
    else drawGrab();
  } catch (e) {
    list.innerHTML = `<div class="probe__error" style="margin:12px">${icon("i-alert")}<span>${esc(e.message)}</span></div>`;
  } finally { $("#grab-go").disabled = false; }
}
function drawGrab() {
  const shown = grab.files.filter((f) => grab.types.has(f.category));
  const all = shown.length && shown.every((f) => grab.picked.has(f.url));
  $("#grab-list").innerHTML = `<label class="g-row g-head"><input type="checkbox" id="grab-all" ${all ? "checked" : ""}><span></span><span>${shown.length} files</span><span class="cell">Size</span></label>` +
    shown.map((f) => `<label class="g-row"><input type="checkbox" data-u="${esc(f.url)}" ${grab.picked.has(f.url) ? "checked" : ""}>${icon("k-" + (S.cats.includes(f.category) ? f.category : "Other"))}<span title="${esc(f.url)}">${esc(f.name)}<small>${esc(f.text && f.text !== f.name ? f.text : host(f.url))}</small></span><span class="cell">${size(f.size)}</span></label>`).join("");
  $("#grab-all").addEventListener("change", (e) => { shown.forEach((f) => e.target.checked ? grab.picked.add(f.url) : grab.picked.delete(f.url)); drawGrab(); });
  $$("#grab-list input[data-u]").forEach((cb) => cb.addEventListener("change", () => { cb.checked ? grab.picked.add(cb.dataset.u) : grab.picked.delete(cb.dataset.u); sumGrab(); }));
  sumGrab();
}
function sumGrab() {
  const picked = grab.files.filter((f) => grab.picked.has(f.url) && grab.types.has(f.category));
  const known = picked.reduce((s, f) => s + Math.max(0, f.size), 0);
  $("#grab-sum").textContent = picked.length ? `${picked.length} selected · ${size(known)}${picked.some((f) => f.size < 0) ? " and more" : ""}` : "Nothing selected";
  $("#grab-add").disabled = !picked.length; $("#grab-later").disabled = !picked.length;
}
async function addGrab(start) {
  const urls = grab.files.filter((f) => grab.picked.has(f.url) && grab.types.has(f.category)).map((f) => f.url);
  try {
    await api("/api/add", { urls, start, referer: grab.page, queue: start === "later" ? "main" : "" });
    $("#dlg-grab").close();
    toast({ kind: "good", icon: "i-down", title: `${urls.length} downloads added`, text: start === "later" ? `waiting in ${queueName("main")}` : "starting now", ttl: 4000 });
  } catch (e) { fail(e); }
}

// ------------------------------------------------------------------ batch
const batch = { urls: [], timer: 0 };
function openBatch(importing = false) {
  const dlg = $("#dlg-batch");
  $("#batch-pattern").value = ""; $("#batch-preview").innerHTML = ""; $("#batch-sum").textContent = "";
  $("#batch-add").disabled = true; $("#batch-later").disabled = true;
  $("#dlg-batch h2").textContent = importing ? "Import a list of links" : "Batch links";
  dlg.showModal();
  $("#batch-pattern").focus();
}
function previewBatch() {
  clearTimeout(batch.timer);
  batch.timer = setTimeout(async () => {
    const pattern = $("#batch-pattern").value;
    if (!pattern.trim()) { batch.urls = []; $("#batch-preview").innerHTML = ""; $("#batch-sum").textContent = ""; $("#batch-add").disabled = $("#batch-later").disabled = true; return; }
    try {
      const r = await api("/api/expand", { pattern });
      batch.urls = r.urls.filter((u) => /^https?:\/\//i.test(u));
      $("#batch-preview").innerHTML = batch.urls.slice(0, 150).map((u) => `<div class="b-row">${esc(u)}</div>`).join("") + (batch.urls.length > 150 ? `<div class="b-more">and ${batch.urls.length - 150} more</div>` : "");
      $("#batch-sum").textContent = `${batch.urls.length} link${batch.urls.length === 1 ? "" : "s"}`;
      $("#batch-add").disabled = $("#batch-later").disabled = !batch.urls.length;
    } catch (e) { $("#batch-sum").textContent = e.message; }
  }, 250);
}
async function addBatch(start) {
  try {
    await api("/api/add", { urls: batch.urls, start, queue: start === "later" ? "main" : "" });
    $("#dlg-batch").close();
    toast({ kind: "good", icon: "i-down", title: `${batch.urls.length} downloads added`, text: start === "later" ? `waiting in ${queueName("main")}` : "starting now", ttl: 4000 });
  } catch (e) { fail(e); }
}

// ------------------------------------------------------------------ queues
let editingQueue = null;
function openQueue(q) {
  editingQueue = q ? q.id : null;
  const dlg = $("#dlg-queue");
  const d = q || { name: "", max_concurrent: 2, schedule_enabled: false, start_time: "02:00", stop_time: "", days: ["mon", "tue", "wed", "thu", "fri", "sat", "sun"], when_done: "nothing" };
  $("#q-title").textContent = q ? q.name : "New queue";
  $("#q-name").value = d.name || "";
  $("#q-max").value = d.max_concurrent; paintRange($("#q-max"), "#q-max-out");
  $("#q-sched").checked = d.schedule_enabled;
  $("#q-sched-box").disabled = !d.schedule_enabled;
  $("#q-start").value = d.start_time || "02:00";
  $("#q-stop").value = d.stop_time || "";
  $("#q-done").value = d.when_done || "nothing";
  const names = { mon: "Mon", tue: "Tue", wed: "Wed", thu: "Thu", fri: "Fri", sat: "Sat", sun: "Sun" };
  $("#q-days").innerHTML = Object.entries(names).map(([k, v]) => `<label><input type="checkbox" value="${k}" ${d.days.includes(k) ? "checked" : ""}><span>${v}</span></label>`).join("");
  $("#q-delete").hidden = !q || q.id === "main";
  dlg.returnValue = "";
  dlg.showModal();
  $("#q-name").focus();
}
async function saveQueue() {
  const queue = {
    id: editingQueue || "", name: $("#q-name").value.trim() || "Queue", max_concurrent: Number($("#q-max").value),
    schedule_enabled: $("#q-sched").checked, start_time: $("#q-start").value || "02:00", stop_time: $("#q-stop").value || "",
    days: $$("#q-days input:checked").map((c) => c.value), when_done: $("#q-done").value,
  };
  try { await api("/api/queue", { action: "save", queue }); } catch (e) { fail(e); }
}

// ------------------------------------------------------------------ settings
const PANES = {
  general: () => `
    <div class="pane"><h3>General</h3>
      <div class="field-row"><span class="field__label">Appearance</span>
        <div class="seg" data-seg="theme">${[["system", "Match system"], ["dark", "Dark"], ["light", "Light"]].map(([v, l]) => `<button type="button" data-v="${v}" class="${S.settings.theme === v ? "is-on" : ""}">${l}</button>`).join("")}</div></div>
      ${tog("start_with_system", "Start with your computer", "DeskGet starts in the tray.")}
      ${tog("minimize_to_tray", "Keep running when the window closes", "Downloads continue in the tray. Quit from the tray icon.")}
      ${tog("resume_on_start", "Resume unfinished downloads when DeskGet starts", "")}
      ${tog("clipboard_monitoring", "Offer copied links", "When you copy a link to a file or video, DeskGet asks whether to download it.")}
      ${tog("show_new_window", "Ask before a browser download starts", "A small window lets you rename the file, pick the folder, start now or save it for later.")}
      ${tog("show_progress_window", "Show a progress window for each download", "")}
      ${tog("show_complete_dialog", "Show a window when a download finishes", "With buttons to open the file or its folder.")}
      ${tog("notify", "Notify me when a download finishes", "")}
      ${tog("sound", "Play a sound when a download finishes", "")}
    </div>`,
  saving: () => `
    <div class="pane"><h3>Saving files</h3>
      <div class="field-row"><span class="field__label">Downloads folder</span>
        <div class="with-btn"><input type="text" data-set="default_folder" value="${esc(S.settings.default_folder)}" spellcheck="false">${native() ? `<button type="button" class="btn btn--quiet" data-browse="default_folder">${icon("i-folder")}Browse</button>` : ""}<button type="button" class="btn btn--quiet" data-openfolder>Open</button></div></div>
      ${tog("folder_per_category", "Sort into a folder per category", "Video, Music, Documents, Programs, Compressed, Images and Other.")}
      <div class="field-row"><span class="field__label">When a file with the same name exists</span>
        <div class="seg" data-seg="on_exists">${[["rename", "Keep both"], ["overwrite", "Replace it"]].map(([v, l]) => `<button type="button" data-v="${v}" class="${S.settings.on_exists === v ? "is-on" : ""}">${l}</button>`).join("")}</div></div>
      <div class="field-row"><span class="field__label">A different folder for a category <i>(optional)</i></span>
        <div class="grid2" style="border:0;padding:4px 0 0">${S.cats.map((c) => `<label class="field"><span class="field__label">${c}</span><input type="text" data-catfolder="${c}" value="${esc((S.settings.category_folders || {})[c] || "")}" placeholder="Default" spellcheck="false"></label>`).join("")}</div></div>
    </div>`,
  connection: () => `
    <div class="pane"><h3>Connection</h3><p>More connections are faster on most servers. DeskGet uses fewer when a server asks it to.</p>
      <div class="grid2">
        <label class="field"><span class="field__label">Connections per download <output>${S.settings.max_connections}</output></span><input type="range" min="1" max="32" data-set="max_connections" data-num value="${S.settings.max_connections}"></label>
        <label class="field"><span class="field__label">Downloads at once <output>${S.settings.max_concurrent}</output></span><input type="range" min="1" max="12" data-set="max_concurrent" data-num value="${S.settings.max_concurrent}"></label>
      </div>
      <div class="grid2">
        <label class="field"><span class="field__label">Speed limit, when the limiter is on</span><span class="unit"><input type="number" min="64" step="64" data-set="global_speed_limit" data-kb value="${Math.round(S.settings.global_speed_limit / 1024)}"><i>KB/s</i></span></label>
        <label class="field"><span class="field__label">Retries before a download stops</span><input type="number" min="1" max="200" data-set="max_retries" data-num value="${S.settings.max_retries}"></label>
      </div>
      <div class="field-row"><label class="field"><span class="field__label">Proxy <i>(optional)</i></span><input type="text" data-set="proxy" value="${esc(S.settings.proxy)}" placeholder="http://host:port or socks5://host:port" spellcheck="false"></label></div>
      <div class="field-row"><label class="field"><span class="field__label">Browser identity <i>(optional)</i></span><input type="text" data-set="user_agent" value="${esc(S.settings.user_agent)}" placeholder="Leave empty to look like Chrome" spellcheck="false"></label></div>
    </div>`,
  browser: () => `
    <div class="pane"><h3>Browser</h3><p>The extension for Chrome, Edge and Brave sends your downloads to DeskGet and finds videos on the page.</p>
      <div class="status-line">${icon(S.env.host_installed ? "i-done" : "i-alert")}<div class="grow"><b>${S.env.host_installed ? "Ready for the browser" : "Set up the next time DeskGet starts"}</b><small>No admin rights needed.</small></div></div>
      <ol class="steps">
        <li>In Chrome or Edge, open <code>chrome://extensions</code> (Edge: <code>edge://extensions</code>) and turn on Developer mode.</li>
        <li>Choose Load unpacked and pick the folder this button opens: <button type="button" class="btn btn--quiet btn--small" data-extfolder>${icon("i-folder")}Show the extension folder</button></li>
        <li>Pin DeskGet in the toolbar. DeskGet asks before it takes each download.</li>
      </ol>
      <div class="field-row" style="margin-top:12px"><label class="field"><span class="field__label">File types the browser hands over</span><textarea rows="3" data-set="browser_types" spellcheck="false">${esc(S.settings.browser_types)}</textarea></label></div>
      <div class="grid2">
        <label class="field"><span class="field__label">Leave files smaller than this to the browser</span><span class="unit"><input type="number" min="0" step="100" data-set="browser_min_size_kb" data-num value="${S.settings.browser_min_size_kb || 0}"><i>KB</i></span></label>
        <label class="field"><span class="field__label">Sites the browser keeps for itself <i>(one per line)</i></span><textarea rows="2" data-set="skip_sites" spellcheck="false" placeholder="mail.google.com">${esc(S.settings.skip_sites)}</textarea></label>
      </div>
    </div>`,
  video: () => {
    const t = (S.stats.tools || {});
    const tool = (name) => t[name] && t[name].state === "downloading" ? `<div class="strip"><span class="band" style="flex:1"><i style="width:${(t[name].progress * 100).toFixed(0)}%;background:var(--bar)"></i></span></div>` : "";
    return `
    <div class="pane"><h3>Video</h3><p>Save video and audio from YouTube and over a thousand other sites. Uses yt-dlp.</p>
      <div class="status-line">${icon(S.env.video ? "i-done" : "i-alert")}<div class="grow"><b>${S.env.video ? `Video support ${esc(S.env.ytdlp)}` : "Video support is missing from this build"}</b><small>Update if a video stops working.</small></div>${tool("ytdlp")}<button type="button" class="btn btn--quiet btn--small" data-tool="ytdlp">${icon("i-refresh")}Update</button></div>
      <div class="status-line">${icon(S.env.jsrt ? "i-done" : "i-alert")}<div class="grow"><b>${S.env.jsrt ? "YouTube support is ready" : "YouTube support is not set up"}</b><small>${S.env.jsrt ? `Uses ${S.env.jsrt === "deno" ? "Deno" : S.env.jsrt === "node" ? "Node.js" : "Bun"} to read YouTube's video links.` : "YouTube needs a small helper, Deno (about 40 MB). DeskGet gets it the first time you save a YouTube video, or now."}</small></div>${tool("deno")}${!S.env.jsrt ? `<button type="button" class="btn btn--quiet btn--small" data-tool="deno">${icon("i-down")}Get YouTube support</button>` : ""}</div>
      <div class="status-line">${icon(S.env.ffmpeg ? "i-done" : "i-alert")}<div class="grow"><b>${S.env.ffmpeg ? "ffmpeg is ready" : "ffmpeg is not installed"}</b><small>${S.env.ffmpeg ? "HD and 4K video is joined with its sound." : S.env.platform === "win32" ? "Needed for most HD video: YouTube sends picture and sound apart above 360p. About 90 MB." : "Needed for most HD video. Install it with Homebrew: brew install ffmpeg"}</small></div>${tool("ffmpeg")}${!S.env.ffmpeg && S.env.platform === "win32" ? `<button type="button" class="btn btn--quiet btn--small" data-tool="ffmpeg">${icon("i-down")}Get ffmpeg</button>` : ""}</div>
      <div class="field-row"><span class="field__label">Quality to pick first</span>
        <div class="seg" data-seg="video_quality">${[["best", "Best"], ["2160", "4K"], ["1080", "1080p"], ["720", "720p"], ["480", "480p"], ["audio", "Audio"]].map(([v, l]) => `<button type="button" data-v="${v}" class="${S.settings.video_quality === v ? "is-on" : ""}">${l}</button>`).join("")}</div></div>
    </div>`;
  },
  about: () => `
    <div class="pane">
      <div class="about"><img class="about__dark" src="icon-128.png" alt=""><img class="about__light" src="icon-128-light.png" alt=""><div><h3>DeskGet</h3><p>Version ${esc(S.env.version)} · free and open source</p></div></div>
      <p>Downloads files over many connections at once and resumes them after a dropped connection or a restart.</p>
      <p style="margin-top:12px">Part of the MyMacLab apps. <button type="button" class="linkish" data-url="https://mymaclab.com/deskget/">mymaclab.com</button> · <button type="button" class="linkish" data-url="https://github.com/ChromaDiv/deskget">Source on GitHub</button> · <button type="button" class="linkish" data-url="https://github.com/ChromaDiv/deskget/issues">Report a problem</button></p>
      <p style="margin-top:12px" class="hint">Settings and the download list live in <code>${esc(S.env.home)}</code>.</p>
    </div>`,
};
function tog(key, title, text) {
  return `<label class="toggle"><span><b>${title}</b>${text ? `<small>${text}</small>` : ""}</span><input type="checkbox" data-set="${key}" ${S.settings[key] ? "checked" : ""}></label>`;
}
let pane = "general";
function openSettings(which) {
  if (which) pane = which;
  renderSettings();
  $("#dlg-settings").showModal();
  $("#settings-nav .is-on")?.focus({ focusVisible: false });
}
function renderSettings() {
  $$("#settings-nav [data-pane]").forEach((b) => b.classList.toggle("is-on", b.dataset.pane === pane));
  const box = $("#settings-panes");
  const scroll = box.scrollTop;
  box.innerHTML = PANES[pane]();
  box.scrollTop = scroll;
  $$("[data-set]", box).forEach((el) => {
    if (el.type === "range") { paintRange(el); el.addEventListener("input", () => { paintRange(el); el.closest(".field").querySelector("output").textContent = el.value; }); }
    el.addEventListener("change", () => {
      let v = el.type === "checkbox" ? el.checked : el.value;
      if (el.dataset.num !== undefined) v = Number(v);
      if (el.dataset.kb !== undefined) v = Math.max(64, Number(v || 0)) * 1024;
      saveSetting({ [el.dataset.set]: v });
    });
  });
  $$("[data-seg]", box).forEach((seg) => $$("button", seg).forEach((b) => b.addEventListener("click", () => {
    $$("button", seg).forEach((x) => x.classList.toggle("is-on", x === b));
    saveSetting({ [seg.dataset.seg]: b.dataset.v });
  })));
  $$("[data-catfolder]", box).forEach((el) => el.addEventListener("change", () => {
    const map = Object.assign({}, S.settings.category_folders || {});
    $$("[data-catfolder]", box).forEach((x) => { if (x.value.trim()) map[x.dataset.catfolder] = x.value.trim(); else delete map[x.dataset.catfolder]; });
    saveSetting({ category_folders: map });
  }));
  $$("[data-browse]", box).forEach((b) => b.addEventListener("click", async () => {
    const input = box.querySelector(`[data-set="${b.dataset.browse}"]`);
    const f = await native().pick_folder(input.value);
    if (f) { input.value = f; saveSetting({ [b.dataset.browse]: f }); }
  }));
  $("[data-openfolder]", box)?.addEventListener("click", () => api("/api/open-folder", {}).catch(fail));
  $("[data-extfolder]", box)?.addEventListener("click", () => api("/api/open-folder", { which: "extension" })
    .then((r) => { copyText(r.path); toast({ kind: "good", icon: "i-folder", title: "Extension folder opened", text: "Its path is copied, ready for Load unpacked.", ttl: 6000 }); }).catch(fail));
  $$("[data-tool]", box).forEach((b) => b.addEventListener("click", () => {
    b.disabled = true;
    api("/api/tool", { name: b.dataset.tool }).then(() => setTimeout(renderSettings, 400)).catch((e) => { b.disabled = false; fail(e); });
  }));
  $$("[data-url]", box).forEach((b) => b.addEventListener("click", () => api("/api/open-url", { url: b.dataset.url }).catch(fail)));
}
async function saveSetting(values) {
  try { const r = await api("/api/settings", values); S.settings = r.settings; applyTheme(); renderLimiter(); }
  catch (e) { fail(e); }
}

// ------------------------------------------------------------------ theme, limiter, footer
const darkQuery = matchMedia("(prefers-color-scheme: dark)");
function applyTheme() {
  const t = S.settings.theme || "system";
  const want = t === "system" ? (darkQuery.matches ? "dark" : "light") : t;
  const root = document.documentElement;
  if (root.dataset.theme !== want) {
    // Switch in one frame: no control fades from the old theme's colours.
    root.classList.add("is-theming");
    root.dataset.theme = want;
    requestAnimationFrame(() => requestAnimationFrame(() => root.classList.remove("is-theming")));
  }
  try { localStorage.setItem("deskget-theme", want); } catch (_) {}
  renderLimiter();
}
darkQuery.addEventListener("change", applyTheme);

function setView(v) {
  v = v === "full" ? "full" : "simple";
  document.documentElement.dataset.view = v;
  try { localStorage.setItem("deskget-view", v); } catch (_) {}
  markView();
  for (const el of rows.values()) el._.sig = {};
  labelSig = ""; graphSig = ""; lastFoot = "";
  schedule(true);
}
function markView() {
  const v = isSimple() ? "simple" : "full";
  $$("#view-switch [data-view]").forEach((b) => { const on = b.dataset.view === v; b.classList.toggle("is-on", on); b.setAttribute("aria-checked", on ? "true" : "false"); });
}
function renderLimiter() {
  const b = $("#btn-limiter");
  b.setAttribute("aria-checked", S.settings.speed_limiter_on ? "true" : "false");
  $("#limiter-value").textContent = speed(S.settings.global_speed_limit).replace("—", "off");
  b.title = S.settings.speed_limiter_on ? `Limited to ${speed(S.settings.global_speed_limit)} in total` : `Limit all downloads to ${speed(S.settings.global_speed_limit)}. Change it in Settings.`;
}
function renderAfter() { $(".foot__after").classList.toggle("is-set", $("#after-all").value !== "nothing"); }

let lastFoot = "";
function renderFoot() {
  const st = S.stats;
  const active = (st.counts || {}).active || 0;
  const t = `${speed(st.speed || 0)}|${active}|${st.disk_free}`;
  drawGraph(st.history || []);
  if (t === lastFoot) return;
  lastFoot = t;
  $("#total-speed").textContent = st.speed > 0 ? speed(st.speed) : "0 B/s";
  $("#total-active").textContent = active ? `${active} downloading${S.settings.speed_limiter_on ? " · limited" : ""}` : "Idle";
  const disk = $("#disk");
  if (st.disk_free >= 0) disk.innerHTML = `<span>${size(st.disk_free)} free</span>`;
  if ($("#after-all").value !== st.after_all && document.activeElement !== $("#after-all")) { $("#after-all").value = st.after_all || "nothing"; renderAfter(); }
}
let graphSig = "";
function drawGraph(h) {
  if (isSimple()) { graphSig = ""; return; }
  $("#graph").style.visibility = h.some((v) => v > 0) && (S.stats.speed || 0) > 0 ? "visible" : "hidden";
  const sig = h.join(",") + document.documentElement.dataset.theme;
  if (sig === graphSig) return;
  graphSig = sig;
  const c = $("#graph"), dpr = devicePixelRatio || 1;
  const W = Math.max(120, Math.round(c.getBoundingClientRect().width)), H = 24;
  if (c.width !== W * dpr) { c.width = W * dpr; c.height = H * dpr; }
  const g = c.getContext("2d");
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, W, H);
  const max = Math.max(1024 * 64, ...h) * 1.3;
  const css = getComputedStyle(document.documentElement);
  const live = css.getPropertyValue("--bar").trim() || "#c8f26b";
  const line = css.getPropertyValue("--stroke-2").trim();
  g.strokeStyle = line; g.lineWidth = 1;
  g.beginPath(); g.moveTo(0, H - .5); g.lineTo(W, H - .5); g.stroke();
  if (!h.some((v) => v > 0)) return;
  const step = W / (h.length - 1);
  g.beginPath();
  h.forEach((v, i) => { const x = i * step, y = H - 2 - (v / max) * (H - 5); i ? g.lineTo(x, y) : g.moveTo(x, y); });
  g.lineTo(W, H); g.lineTo(0, H); g.closePath();
  g.fillStyle = live + "1f"; g.fill();
  g.beginPath();
  h.forEach((v, i) => { const x = i * step, y = H - 2 - (v / max) * (H - 5); i ? g.lineTo(x, y) : g.moveTo(x, y); });
  g.strokeStyle = live; g.lineWidth = 1.5; g.stroke();
}

// ------------------------------------------------------------------ toasts and sound
function toast({ kind = "good", icon: ic = "i-done", title, text = "", actions = [], ttl = 5000 }) {
  const box = $("#toasts");
  while (box.children.length >= 4) box.firstChild.remove();
  const el = document.createElement("div");
  el.className = `toast toast--${kind}`;
  el.innerHTML = `<span class="toast__icon">${icon(ic)}</span><div class="toast__text"><b>${esc(title)}</b>${text ? `<span title="${esc(text)}">${esc(text)}</span>` : ""}</div><div class="toast__acts">${actions.map((a, i) => `<button class="btn btn--small ${i === 0 ? "btn--primary" : "btn--quiet"}" data-i="${i}">${esc(a[0])}</button>`).join("")}<button class="btn btn--icon btn--small" data-x aria-label="Dismiss">${icon("i-x")}</button></div>`;
  const close = () => { el.classList.add("is-out"); setTimeout(() => el.remove(), 90); };
  $$("[data-i]", el).forEach((b) => b.addEventListener("click", () => { actions[Number(b.dataset.i)][1](); close(); }));
  $("[data-x]", el).addEventListener("click", close);
  let timer = setTimeout(close, ttl);
  el.addEventListener("mouseenter", () => clearTimeout(timer));
  el.addEventListener("mouseleave", () => { timer = setTimeout(close, 2500); });
  box.appendChild(el);
}
let audio;
function chime() {
  try {
    audio = audio || new AudioContext();
    const t = audio.currentTime;
    [660, 990].forEach((f, i) => {
      const o = audio.createOscillator(), g = audio.createGain();
      o.type = "sine"; o.frequency.value = f;
      g.gain.setValueAtTime(0, t + i * .09); g.gain.linearRampToValueAtTime(.08, t + i * .09 + .015); g.gain.exponentialRampToValueAtTime(.0001, t + i * .09 + .35);
      o.connect(g).connect(audio.destination); o.start(t + i * .09); o.stop(t + i * .09 + .4);
    });
  } catch { /* no audio */ }
}

// ------------------------------------------------------------------ wiring
function wire() {
  $("#btn-add").addEventListener("click", () => openAdd());
  $("#btn-menu").addEventListener("click", (e) => { e.stopPropagation(); $("#menu").hidden ? mainMenu() : closeMenu(); });
  $("#btn-pause-all").addEventListener("click", () => api("/api/pause-all", {}).catch(fail));
  $("#btn-resume-all").addEventListener("click", () => api("/api/resume-all", {}).catch(fail));
  $("#btn-limiter").addEventListener("click", () => saveSetting({ speed_limiter_on: !S.settings.speed_limiter_on }));
  $("#after-all").addEventListener("change", (e) => { renderAfter(); api("/api/after-all", { action: e.target.value }).catch(fail); });
  $("#btn-new-queue").addEventListener("click", () => openQueue(null));
  $("#btn-settings").addEventListener("click", () => openSettings());
  $("#btn-delete").addEventListener("click", () => { const ids = Array.from(S.sel).filter((id) => S.items.has(id)); if (ids.length) askDelete(ids); });
  $("#search-clear").addEventListener("click", () => { $("#search").value = ""; $("#search-clear").hidden = true; S.search = ""; schedule(true); $("#search").focus(); });
  $("#view-switch").addEventListener("click", (e) => { const b = e.target.closest("[data-view]"); if (b) setView(b.dataset.view); });
  let searchTimer;
  $("#search").addEventListener("input", (e) => { $("#search-clear").hidden = !e.target.value; clearTimeout(searchTimer); searchTimer = setTimeout(() => { S.search = e.target.value; schedule(true); }, 80); });

  $(".rail").addEventListener("click", (e) => {
    const go = e.target.closest("[data-qgo]");
    if (go) {
      const q = S.queues.find((x) => x.id === go.dataset.qgo);
      api("/api/queue", { action: q.running ? "stop" : "start", id: q.id }).catch(fail);
      return;
    }
    const b = e.target.closest("[data-filter]");
    if (!b) return;
    S.filter = b.dataset.filter; markFilter(); schedule(true);
  });
  $(".rail").addEventListener("dblclick", (e) => { const r = e.target.closest(".qrow"); if (r) openQueue(S.queues.find((q) => q.id === r.dataset.q)); });
  $(".rail").addEventListener("contextmenu", (e) => {
    const r = e.target.closest(".qrow");
    if (!r) return;
    e.preventDefault();
    const q = S.queues.find((x) => x.id === r.dataset.q);
    openMenu([
      { icon: q.running ? "i-pause" : "i-play", text: q.running ? "Stop queue" : "Start queue", run: () => api("/api/queue", { action: q.running ? "stop" : "start", id: q.id }).catch(fail) },
      { icon: "i-cal", text: "Edit queue and schedule…", run: () => openQueue(q) },
      ...(q.id !== "main" ? ["-", { icon: "i-trash", text: "Delete queue", danger: true, run: () => api("/api/queue", { action: "delete", id: q.id }).catch(fail) }] : []),
    ], e.clientX, e.clientY);
  });

  $$(".list__head [data-sort]").forEach((b) => b.addEventListener("click", () => {
    const k = b.dataset.sort;
    if (S.sort.key === k) { if (!S.sort.asc) S.sort.asc = true; else S.sort = { key: "smart", asc: false }; }
    else S.sort = { key: k, asc: k === "name" };
    $$(".list__head [data-sort]").forEach((x) => { x.classList.toggle("is-sorted", x.dataset.sort === S.sort.key); x.classList.toggle("is-asc", x.dataset.sort === S.sort.key && S.sort.asc); });
    schedule(true);
  }));

  const body = $("#rows");
  body.addEventListener("click", (e) => {
    const row = e.target.closest(".row");
    if (!row) return;
    const btn = e.target.closest("[data-act]");
    if (btn) {
      e.stopPropagation();
      const a = btn.dataset.act;
      if (a === "more") { const r = btn.getBoundingClientRect(); rowMenu(row.dataset.id, r.left - 180, r.bottom + 4); }
      else if (a === "progress") openProgress(row.dataset.id);
      else itemAction(row.dataset.id, a);
      return;
    }
    if (e.shiftKey) rangeSelect(row.dataset.id);
    else if (e.ctrlKey || e.metaKey) { S.sel.has(row.dataset.id) ? S.sel.delete(row.dataset.id) : (S.sel.add(row.dataset.id), markSeen(row.dataset.id)); S.anchor = row.dataset.id; labelSig = ""; schedule(true); }
    else select(row.dataset.id);
  });
  body.addEventListener("dblclick", (e) => {
    const row = e.target.closest(".row");
    if (!row || e.target.closest("[data-act]")) return;
    const it = S.items.get(row.dataset.id);
    if (it.status === "Completed") itemAction(it.id, "open");
    else openProgress(it.id);              // as in classic download managers: its progress window
  });
  body.addEventListener("contextmenu", (e) => { const row = e.target.closest(".row"); if (!row) return; e.preventDefault(); rowMenu(row.dataset.id, e.clientX, e.clientY); });
  $("#list").addEventListener("click", (e) => { if (e.target.closest("[data-go='add']")) openAdd(); else if (e.target.closest("[data-go='grab']")) openGrab(); else if (e.target === body) { S.sel.clear(); S.autoPick = false; labelSig = ""; schedule(true); } });

  document.addEventListener("click", (e) => { if (!e.target.closest("#menu")) closeMenu(); });
  document.addEventListener("contextmenu", (e) => { if (!e.target.closest("input, textarea")) e.preventDefault(); });
  window.addEventListener("blur", closeMenu);

  // add dialog
  const ta = $("#add-url");
  ta.addEventListener("input", () => { fitTextarea(ta); clearTimeout(add.timer); add.timer = setTimeout(probeNow, 450); });
  ta.addEventListener("paste", () => setTimeout(() => { fitTextarea(ta); probeNow(); }, 0));
  ta.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !ta.value.includes("\n")) { e.preventDefault(); submitAdd("now"); } });
  $("#add-conn").addEventListener("input", (e) => paintRange(e.target, "#add-conn-out"));
  $("#add-form").addEventListener("submit", (e) => { e.preventDefault(); if (e.submitter && e.submitter.value === "cancel") { $("#dlg-add").close(); return; } submitAdd("now"); });
  $("#add-later").addEventListener("click", () => submitAdd("later"));
  $("#add-user").addEventListener("change", () => { if (add.data && add.data.needs_auth) probeNow(); });
  $("#add-pass").addEventListener("change", () => { if (add.data && add.data.needs_auth) probeNow(); });

  // grabber and batch
  $("#grab-go").addEventListener("click", runGrab);
  $("#grab-url").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); runGrab(); } });
  $("#grab-add").addEventListener("click", () => addGrab("now"));
  $("#grab-later").addEventListener("click", () => addGrab("later"));
  $("#batch-pattern").addEventListener("input", previewBatch);
  $("#batch-add").addEventListener("click", () => addBatch("now"));
  $("#batch-later").addEventListener("click", () => addBatch("later"));

  // queue dialog
  $("#q-max").addEventListener("input", (e) => paintRange(e.target, "#q-max-out"));
  $("#q-sched").addEventListener("change", (e) => { $("#q-sched-box").disabled = !e.target.checked; });
  $("#dlg-queue").addEventListener("close", () => { if ($("#dlg-queue").returnValue === "save") saveQueue(); });
  $("#q-delete").addEventListener("click", () => { api("/api/queue", { action: "delete", id: editingQueue }).catch(fail); $("#dlg-queue").close(); });

  // settings
  $("#settings-nav").addEventListener("click", (e) => { const b = e.target.closest("[data-pane]"); if (b) { pane = b.dataset.pane; $("#settings-panes").scrollTop = 0; renderSettings(); } });
  $("#settings-close").addEventListener("click", () => $("#dlg-settings").close());

  // keyboard
  document.addEventListener("keydown", (e) => {
    const typing = e.target.closest("input, textarea, select, [contenteditable]");
    const anyDialog = $$("dialog").some((d) => d.open);
    const mod = e.ctrlKey || e.metaKey;
    if (e.key === "Escape") { closeMenu(); if (!anyDialog && !typing && S.sel.size) { S.sel.clear(); S.autoPick = false; labelSig = ""; schedule(true); } return; }
    if (mod && e.key.toLowerCase() === "n") { e.preventDefault(); if (!anyDialog) openAdd(); return; }
    if (mod && e.key === ",") { e.preventDefault(); if (!anyDialog) openSettings(); return; }
    if (mod && e.key.toLowerCase() === "f") { e.preventDefault(); if (!anyDialog) $("#search").focus(); return; }
    if (typing || anyDialog) return;
    const ids = Array.from(S.sel);
    if (mod && e.key.toLowerCase() === "a") { e.preventDefault(); visible().forEach((i) => S.sel.add(i.id)); labelSig = ""; schedule(true); return; }
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); moveSel(e.key === "ArrowDown" ? 1 : -1, e.shiftKey); return; }
    if (!ids.length) return;
    if (e.key === "Delete" || (e.key === "Backspace" && mod)) { e.preventDefault(); askDelete(ids); }
    else if (e.key === " ") {
      e.preventDefault();
      const anyRunning = ids.some((id) => ["Downloading", "Verifying", "Queued"].includes(S.items.get(id)?.status));
      act(ids, anyRunning ? "pause" : "resume");
    } else if (e.key === "Enter" && ids.length === 1) {
      const it = S.items.get(ids[0]);
      itemAction(it.id, it.status === "Completed" ? "open" : "folder");
    }
  });
  document.addEventListener("paste", (e) => {
    if (e.target.closest("input, textarea") || $$("dialog").some((d) => d.open)) return;
    const urls = urlsIn(e.clipboardData.getData("text"));
    if (urls.length) { e.preventDefault(); openAdd({ urls }); }
  });

  // drag and drop
  let depth = 0;
  const hasLink = (e) => Array.from(e.dataTransfer?.types || []).some((t) => t === "text/uri-list" || t === "text/plain" || t === "Files");
  window.addEventListener("dragenter", (e) => { if (!hasLink(e)) return; e.preventDefault(); depth++; $("#drop").hidden = false; });
  window.addEventListener("dragover", (e) => { if (hasLink(e)) e.preventDefault(); });
  window.addEventListener("dragleave", () => { depth = Math.max(0, depth - 1); if (!depth) $("#drop").hidden = true; });
  window.addEventListener("drop", async (e) => {
    e.preventDefault(); depth = 0; $("#drop").hidden = true;
    let text = e.dataTransfer.getData("text/uri-list") || e.dataTransfer.getData("text/plain") || "";
    for (const f of Array.from(e.dataTransfer.files || [])) if (/\.(txt|csv|list)$/i.test(f.name) && f.size < 2e6) text += "\n" + await f.text();
    const urls = urlsIn(text);
    if (urls.length) openAdd({ urls });
    else toast({ kind: "warn", icon: "i-link", title: "No links in what you dropped", text: "Drop a link from the browser, or a text file with one link per line.", ttl: 5000 });
  });

  setInterval(() => schedule(), 1000);   // relative times and stall detection
}

boot();
