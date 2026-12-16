/* DeskGet popup windows: "New download" (before a browser link starts) and the progress window.
   Opened by the desktop shell as small native windows: popup.html#offer=<id> or #progress=<id>. */
"use strict";

const params = new URLSearchParams(location.search);
const TOKEN = params.get("t") || sessionStorage.getItem("ddm-token") || "";
sessionStorage.setItem("ddm-token", TOKEN);

const $ = (sel, root = document) => root.querySelector(sel);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const icon = (id, cls = "ic") => `<svg class="${cls}"><use href="#${id}"/></svg>`;
const native = () => window.pywebview && window.pywebview.api;
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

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
  if (s == null || s < 0 || !isFinite(s)) return "";
  s = Math.round(s);
  if (s < 60) return `${s} s left`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m} min ${String(s % 60).padStart(2, "0")} s left`;
  const h = Math.floor(m / 60);
  return `${h} h ${String(m % 60).padStart(2, "0")} min left`;
}
function took(s) {
  s = Math.max(0, Math.round(s));
  if (s < 60) return `${s} s`;
  const m = Math.floor(s / 60);
  return m < 60 ? `${m} min ${s % 60} s` : `${Math.floor(m / 60)} h ${m % 60} min`;
}
const host = (url) => { try { return new URL(url).hostname.replace(/^www\./, ""); } catch { return ""; } };
function urlName(url) {
  try { return decodeURIComponent(new URL(url).pathname.split("/").filter(Boolean).pop() || ""); } catch { return ""; }
}
const sep = () => (S.env && String(S.env.platform).startsWith("win") ? "\\" : "/");

const S = { settings: {}, cats: [], queues: [], env: {}, seq: 0, ev: 0 };

function closeWin() {
  if (native()) native().close();
  else { window.close(); document.body.classList.add("is-closed"); }
}
function resizeWin(w, h) { if (native() && native().resize) native().resize(w, h); }
function applyTheme() {
  const t = S.settings.theme || "system";
  const want = t === "system" ? (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light") : t;
  document.documentElement.dataset.theme = want;
}

async function boot() {
  // The icon set lives once, in the main window's page.
  try {
    const html = await (await fetch("index.html")).text();
    const m = html.match(/<svg width="0"[\s\S]*?<\/svg>/);
    if (m) $("#sprite").innerHTML = m[0];
  } catch { /* icons stay blank */ }
  const st = await api("/api/state");
  S.settings = st.settings; S.cats = st.categories; S.queues = st.queues; S.env = st.env;
  S.seq = st.seq; S.ev = st.event_seq; S.stats = st.stats || {};
  applyTheme();
  const [kind, id] = location.hash.slice(1).split("=");
  if (kind === "offer") { startOffer(st, id); connect(); }   // events: hear when ffmpeg is ready
  else startProgress(st, id);
}

// ------------------------------------------------------------------ new download
const OF = { offer: null, data: null, folderEdited: false };

function folderFor(cat) {
  const over = (S.settings.category_folders || {})[cat];
  if (over) return over;
  const base = S.settings.default_folder || "";
  return S.settings.folder_per_category !== false ? `${base}${base.endsWith(sep()) ? "" : sep()}${cat}` : base;
}

function startOffer(st, id) {
  const form = $("#offer");
  form.hidden = false;
  document.title = "New download";
  const offer = (st.offers || []).find((o) => o.id === id);
  if (!offer) {
    $("#of-note").hidden = false;
    $("#of-note").textContent = "This link was already answered in another window.";
    form.querySelectorAll("button, input, select").forEach((el) => { if (el.id !== "of-cancel") el.disabled = true; });
    $("#of-cancel").textContent = "Close";
    $("#of-cancel").addEventListener("click", closeWin);
    return;
  }
  OF.offer = offer;
  const guess = (offer.filename || "").split(/[\\/]/).pop() || urlName(offer.url) || host(offer.url);
  $("#of-name").value = guess;
  $("#of-url").value = offer.url;
  $("#of-cat").innerHTML = S.cats.map((c) => `<option>${esc(c)}</option>`).join("");
  $("#of-queue").innerHTML = S.queues.map((q) => `<option value="${q.id}">${esc(q.name)}</option>`).join("");
  setCategory(offer.kind === "video" ? "Video" : "Other", true);
  paintFree();
  if (native() && native().pick_folder) $("#of-browse").hidden = false;
  $("#of-start").focus({ focusVisible: false });

  $("#of-cat").addEventListener("change", () => setCategory($("#of-cat").value));
  $("#of-folder").addEventListener("input", () => { OF.folderEdited = true; });
  $("#of-browse").addEventListener("click", async () => {
    const f = await native().pick_folder($("#of-folder").value);
    if (f) { $("#of-folder").value = f; OF.folderEdited = true; }
  });
  $("#of-copy").addEventListener("click", () => {
    navigator.clipboard?.writeText(offer.url).then(() => flash($("#of-copy"))).catch(() => {});
  });
  $("#of-cancel").addEventListener("click", cancelOffer);
  $("#of-later").addEventListener("click", () => submitOffer("later"));
  form.addEventListener("submit", (e) => { e.preventDefault(); submitOffer("now"); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") cancelOffer(); });

  api("/api/probe", { url: offer.url, headers: offer.headers || null, cookies: offer.cookies || null })
    .then(showProbe)
    .catch((e) => { setTags([`<span class="tag tag--warn">${icon("i-alert")}${esc(e.message)}</span>`]); });
}

function setCategory(cat, initial = false) {
  if (!S.cats.includes(cat)) cat = "Other";
  $("#of-cat").value = cat;
  $("#of-cat-name").textContent = cat === "Other" ? "other files" : cat.toLowerCase();
  $("#of-kind").innerHTML = icon("k-" + cat);
  if (!OF.folderEdited || initial) {
    const f = OF.data && OF.data.folder && OF.data.category === cat ? OF.data.folder : folderFor(cat);
    $("#of-folder").value = f;
    requestAnimationFrame(() => { $("#of-folder").scrollLeft = 1e6; });
  }
}

function setTags(list) { $("#of-tags").innerHTML = list.join(""); }

function showProbe(d) {
  OF.data = d;
  const name = $("#of-name");
  if (document.activeElement !== name && d.kind !== "video") {
    const fromBrowser = (OF.offer.filename || "").split(/[\\/]/).pop();
    if (!d.filename_locked && fromBrowser) d.filename = fromBrowser;
    name.value = d.filename || name.value;
  }
  if (d.kind === "video" && d.title) name.value = d.title;
  if (d.kind === "video") showQualities(d);
  setCategory(d.kind === "video" ? "Video" : d.category || "Other", true);
  const tags = [`<span class="tag num">${d.size >= 0 ? size(d.size) : "Size unknown"}</span>`];
  if (d.kind !== "video") tags.push(d.resumable ? `<span class="tag tag--good">${icon("i-check")}Can resume</span>` : d.size >= 0 ? `<span class="tag tag--warn">Can't resume</span>` : "");
  const from = host(OF.offer.referer || OF.offer.url);
  if (from) tags.push(`<span class="tag">${esc(from)}</span>`);
  if (d.duplicate) tags.push(`<span class="tag tag--warn">${icon("i-alert")}Already in your list</span>`);
  if (d.needs_auth) tags.push(`<span class="tag tag--warn">${icon("i-key")}Needs a password</span>`);
  setTags(tags);
  paintFree();
}

/* Video: pick the quality here. One that needs ffmpeg says so and offers to download it; never unasked. */
function showQualities(d) {
  const opts = (d.options || []).filter((o) => o.quality);
  if (!opts.length) return;
  const sel = $("#of-quality");
  sel.innerHTML = opts.map((o) => `<option value="${esc(o.quality)}">${esc(o.label)}${o.size > 0 ? " · ~" + size(o.size) : ""}${o.needs_ffmpeg && !S.env.ffmpeg ? " · needs ffmpeg" : ""}</option>`).join("");
  const def = sel.dataset.picked || (OF.offer && OF.offer.quality) || S.settings.video_quality || "best";
  const pick = opts.find((o) => o.quality === def)
    || opts.find((o) => o.height && o.height <= 1080) || opts[0];
  sel.value = pick.quality;
  $("#of-q-wrap").hidden = false;
  $("#of-cat-wrap").hidden = true;          // a video is always saved as Video (or Music)
  sel.onchange = () => { sel.dataset.picked = sel.value; paintQualityNote(); paintFree(); };
  paintQualityNote();
}

function chosenQuality() {
  const d = OF.data || {};
  return (d.options || []).find((o) => o.quality === $("#of-quality").value);
}

function paintQualityNote() {
  const o = chosenQuality();
  const note = $("#of-note");
  if (!o || !o.needs_ffmpeg || S.env.ffmpeg) { note.hidden = true; return; }
  note.hidden = false;
  if (S.ffmpeg === "downloading") {
    note.textContent = `Downloading ffmpeg. You can press Start now: ${o.label} begins once it's ready.`;
    return;
  }
  const failed = S.ffmpeg === "error" ? `ffmpeg didn't download (${esc(S.fferr || "no connection")}). ` : "";
  note.innerHTML = `${failed}${esc(o.label)} needs ffmpeg to join picture and sound. It's a one-time download. ` +
    `<button type="button" class="btn btn--small" id="of-getff">Download ffmpeg</button>`;
  $("#of-getff").onclick = () => {
    S.ffmpeg = "downloading"; paintQualityNote();
    api("/api/tool", { name: "ffmpeg" }).catch((e) => { S.ffmpeg = "error"; S.fferr = e.message; paintQualityNote(); });
  };
}

function paintFree() {
  const free = (S.stats || {}).disk_free;
  const el = $("#of-free");
  if (!(free >= 0)) { el.textContent = ""; return; }
  const q = OF.data && OF.data.kind === "video" ? chosenQuality() : null;
  const need = q ? (q.size > 0 ? q.size : 0) : OF.data && OF.data.size > 0 ? OF.data.size : 0;
  el.textContent = need > free ? `Not enough space: ${size(free)} free` : `${size(free)} free`;
  el.classList.toggle("is-low", need > free);
}

function flash(btn) {
  btn.classList.add("is-flash");
  setTimeout(() => btn.classList.remove("is-flash"), 700);
}

function cancelOffer() {
  if (OF.offer) api("/api/offer-done", { id: OF.offer.id }).catch(() => {});
  closeWin();
}

async function submitOffer(start) {
  const o = OF.offer, d = OF.data || {};
  const cat = $("#of-cat").value;
  const folder = $("#of-folder").value.trim();
  const body = {
    urls: [o.url], start, filename: d.kind === "video" ? "" : $("#of-name").value.trim(),
    folder, category: cat, referer: o.referer, cookies: o.cookies, headers: o.headers,
    queue: start === "later" ? $("#of-queue").value : "",
  };
  if (d.kind === "video" || o.kind === "video") {
    const q = chosenQuality();
    body.kind = "video";
    body.quality = q ? q.quality : S.settings.video_quality || "best";
    if (q && q.needs_ffmpeg && S.ffmpeg === "downloading") body.get_ffmpeg = true;   // it waits for the ffmpeg you asked for
  }
  const btn = start === "later" ? $("#of-later") : $("#of-start");
  btn.disabled = true;
  try {
    if ($("#of-remember").checked && folder) {
      const map = Object.assign({}, S.settings.category_folders || {}, { [cat]: folder });
      await api("/api/settings", { category_folders: map });
    }
    const r = await api("/api/add", body);
    api("/api/offer-done", { id: o.id }).catch(() => {});
    OF.offer = null;
    if (start === "now" && S.settings.show_progress_window !== false && r.ids && r.ids[0]) {
      // The same window turns into the progress window, as in classic download managers.
      $("#offer").hidden = true;
      history.replaceState(null, "", `${location.pathname}${location.search}#progress=${r.ids[0]}`);
      resizeWin(560, 404);
      const st = await api("/api/state");
      S.seq = st.seq; S.ev = st.event_seq;
      startProgress(st, r.ids[0]);
    } else closeWin();
  } catch (e) {
    btn.disabled = false;
    $("#of-note").hidden = false;
    $("#of-note").textContent = e.message;
  }
}

// ------------------------------------------------------------------ progress
const PG = {
  id: "", it: null, at: 0, shown: 0, rate: 0, stallAt: 0, samples: [], lastSample: 0,
  details: false, done: false, dur: "", title: "", titleAt: 0,
};

function startProgress(st, id) {
  PG.id = id;
  $("#prog").hidden = false;
  const it = (st.items || []).find((x) => x.id === id);
  if (!it) { $("#pg-name").textContent = "That download is not in the list any more"; $("#pg-run").hidden = true; return; }
  take(it);
  PG.shown = it.downloaded; PG.rate = it.speed;
  $("#pg-pause").addEventListener("click", () => {
    const s = PG.it.status;
    const a = s === "Downloading" || s === "Queued" || s === "Verifying" ? "pause" : "resume";
    api("/api/action", { ids: [PG.id], action: a }).catch(showErr);
  });
  $("#pg-cancel").addEventListener("click", () => {
    const s = PG.it.status;
    const p = s === "Downloading" || s === "Queued" ? api("/api/action", { ids: [PG.id], action: "pause" }) : Promise.resolve();
    p.catch(() => {}).finally(closeWin);
  });
  $("#pg-details").addEventListener("click", () => {
    PG.details = !PG.details;
    $("#pg-details").setAttribute("aria-expanded", String(PG.details));
    $("#pg-conns").hidden = !PG.details;
    resizeWin(560, PG.details ? 404 + Math.min(312, 24 * Math.max(4, (PG.it.segments || []).length)) : 404);
    paint();
  });
  $("#pg-open").addEventListener("click", () => api("/api/open", { id: PG.id, what: "file" }).then(closeWin).catch(showErr));
  $("#pg-folder").addEventListener("click", () => api("/api/open", { id: PG.id, what: "folder" }).then(closeWin).catch(showErr));
  $("#pg-close").addEventListener("click", closeWin);
  $("#pg-again").addEventListener("change", (e) => api("/api/settings", { show_complete_dialog: !e.target.checked }).catch(() => {}));
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && PG.done) closeWin(); });
  connect();
  requestAnimationFrame(frame);
}

function showErr(e) { const el = $("#pg-error"); el.hidden = false; el.textContent = e.message || String(e); }

function take(it) {
  const prev = PG.it;
  PG.it = it; PG.at = performance.now();
  // Waiting for the first byte (a video getting ready) is not a stall.
  const firstBytes = !(prev && prev.downloaded > 0);
  if (it.speed > 0 || it.status !== "Downloading" || firstBytes) PG.stallAt = Date.now();
  else if (!PG.stallAt) PG.stallAt = Date.now();
  // Repaint when what the window shows changes, not only the status: a video stays
  // "Downloading" while it goes from getting ready to receiving, and its size becomes known.
  // Compared with what was last painted, so the screen never stays on an old state.
  const look = `${stateOf(it).join("|")}|${it.size > 0}`;   // the same key paint() records
  if (!prev || PG.look !== look) paint();
  else paintFacts();
}

function connect() {
  const es = new EventSource(`/api/events?t=${encodeURIComponent(TOKEN)}&seq=${S.seq}&ev=${S.ev}`);
  es.onmessage = (msg) => {
    const ch = JSON.parse(msg.data);
    S.seq = ch.seq; S.ev = ch.event_seq;
    for (const it of ch.items) if (it.id === PG.id) take(it);
    if (ch.removed.includes(PG.id)) closeWin();
    for (const e of ch.events) {
      if (e.type === "settings") { S.settings = e.settings; applyTheme(); }
      if (e.type === "tool" && e.name === "ffmpeg" && OF.data) {
        S.env = e.env; S.ffmpeg = e.tool.state; S.fferr = e.tool.error;
        if (OF.data.kind === "video") showQualities(OF.data);   // drop "needs ffmpeg" once it's here
      }
    }
  };
  es.onerror = () => { es.close(); setTimeout(connect, 1500); };
}

function stalled(it) {
  return it.status === "Downloading" && it.downloaded > 0 &&
    (Date.now() - PG.stallAt > 4000 || (!it.speed && it.kind !== "video" && it.active_connections === 0));
}

function stateOf(it) {
  // yt-dlp first reads the video's page (and may fetch its helpers): nothing is coming in yet.
  if (it.status === "Downloading" && it.kind === "video" && !(it.downloaded > 0)) return ["is-prep", "Getting the video ready"];
  if (it.status === "Downloading") return stalled(it) ? ["is-retry", "Reconnecting"] : ["is-live", it.kind === "video" ? "Downloading video" : "Downloading"];
  return {
    Verifying: ["is-live", "Checking the file"], Queued: ["is-paused", it.queue ? "Waiting in a queue" : "Starting"],
    Paused: ["is-paused", "Paused"], Error: ["is-error", "Stopped"], Cancelled: ["is-error", "Cancelled"],
    Completed: ["is-done", "Complete"],
  }[it.status] || ["", it.status];
}

/* Everything that changes with the status: classes, buttons, the finished view. */
function paint() {
  const it = PG.it;
  const [cls, label] = stateOf(it);
  PG.look = `${cls}|${label}|${it.size > 0}`;
  const root = $("#prog");
  root.className = `pop pop--prog ${cls} ${it.size > 0 ? "" : "is-indet"} ${PG.details ? "has-details" : ""}`;
  $("#pg-state").textContent = label;
  $("#pg-name").textContent = it.filename || urlName(it.url) || host(it.url);
  $("#pg-name").title = it.path || "";
  $("#pg-host").textContent = host(it.page_url || it.url);
  const cat = S.cats.includes(it.category) ? it.category : "Other";
  const kind = $("#pg-kind");
  if (!kind.querySelector("svg")) kind.insertAdjacentHTML("afterbegin", icon("k-" + cat));
  const paused = it.status === "Paused" || it.status === "Error" || it.status === "Cancelled";
  $("#pg-pause").innerHTML = paused ? `${icon("i-play")}<span>${it.status === "Paused" ? "Resume" : "Try again"}</span>` : `${icon("i-pause")}<span>Pause</span>`;
  $("#pg-pause").disabled = it.status === "Verifying";
  $("#pg-error").hidden = it.status !== "Error";
  if (it.status === "Error") $("#pg-error").textContent = it.error || "The download stopped.";
  const done = it.status === "Completed";
  if (done && !PG.done) finish(it);
  paintFacts();
}

function finish(it) {
  PG.done = true;
  if (S.settings.show_complete_dialog === false) { setTimeout(closeWin, 600); }
  PG.shown = it.size > 0 ? it.size : it.downloaded;
  $("#pg-done").hidden = false;
  $("#pg-done-sub").textContent = `${size(it.size > 0 ? it.size : it.downloaded)}${it.started_at && it.completed_at ? ` in ${took(it.completed_at - it.started_at)}` : ""}`;
  const f = it.folder || "";
  $("#pg-done-path").textContent = f.length > 56 ? `…${f.slice(-55)}` : f;
  $("#pg-done-path").title = it.path || "";
  $("#pg-run").hidden = true;
  $("#pg-fin").hidden = false;
  $("#pg-again-wrap").hidden = false;
  $("#pg-details").hidden = true;
  $("#pg-conns").hidden = true;
  setTitle("Download complete");
  if (PG.details) resizeWin(560, 404);
  $("#pg-open").focus({ focusVisible: false });
}

function setTitle(t) {
  if (t === PG.title) return;
  PG.title = t;
  document.title = t;
  if (native() && native().set_title) native().set_title(t);
}

/* Slow-changing numbers: facts, the part map and the connection list. */
function paintFacts() {
  const it = PG.it;
  const set = (id, v) => { const el = $(id); if (el.textContent !== v) el.textContent = v; };
  set("#pg-got", size(it.downloaded));
  set("#pg-size", it.size >= 0 ? size(it.size) : "Not known yet");
  const segs = (it.segments || []).length;
  set("#pg-conn", it.status === "Downloading" ? `${it.active_connections || 0} of ${it.connections}` : segs ? `${segs} parts` : "—");
  set("#pg-resume", it.resumable ? "Yes" : it.size >= 0 ? "No" : "—");
  drawMap(it);
  if (PG.details) drawConns(it);
}

function bands(it, max) {
  const segs = (it.segments || []).slice().sort((a, b) => a[0] - b[0]);
  if (!segs.length || it.size <= 0) return [];
  let list = segs.map(([s, e, p]) => ({ w: Math.max(1, e - s + 1), d: Math.max(0, Math.min(p, e + 1) - s), live: it.status === "Downloading" && p <= e }));
  while (list.length > max) {
    const next = [];
    for (let i = 0; i < list.length; i += 2) {
      const a = list[i], b = list[i + 1];
      next.push(b ? { w: a.w + b.w, d: a.d + b.d, live: a.live || b.live } : a);
    }
    list = next;
  }
  return list;
}

function drawMap(it) {
  const map = $("#pg-map");
  const list = bands(it, 48);
  map.hidden = list.length < 2;
  if (map.hidden) return;
  if (map.children.length !== list.length) map.innerHTML = list.map(() => `<span class="band"><i></i></span>`).join("");
  list.forEach((b, i) => {
    const el = map.children[i];
    el.style.flex = `${b.w} 1 0`;
    el.firstChild.style.width = `${((b.d / b.w) * 100).toFixed(1)}%`;
    el.classList.toggle("is-live", b.live && b.d < b.w);
  });
}

function drawConns(it) {
  const box = $("#pg-conns");
  const list = (it.segments || []).slice().sort((a, b) => a[0] - b[0]).slice(0, 32);
  if (box.children.length !== list.length) box.innerHTML = list.map((_, i) => `<div class="conn"><span>${String(i + 1).padStart(2, "0")}</span><span class="conn__bar"><i></i></span><b></b></div>`).join("");
  list.forEach(([s, e, p], i) => {
    const el = box.children[i];
    const span = Math.max(1, e - s + 1), got = Math.max(0, Math.min(p, e + 1) - s);
    el.querySelector("i").style.width = `${((got / span) * 100).toFixed(1)}%`;
    const live = it.status === "Downloading" && p <= e;
    el.classList.toggle("is-live", live);
    const txt = got >= span ? `${size(span)} · done` : `${size(got)} of ${size(span)}`;
    const b = el.querySelector("b");
    if (b.textContent !== txt) b.textContent = txt;
  });
}

/* Every frame: the bar and the numbers glide between the core's updates (four a second),
   carried forward at the current speed so the bar never sits still while bytes arrive. */
let lastFrame = 0;
function frame(now) {
  const it = PG.it;
  const dt = Math.min(0.1, (now - (lastFrame || now)) / 1000);
  lastFrame = now;
  if (it) {
    const live = it.status === "Downloading" && !stalled(it);
    const ahead = live ? Math.min(it.speed * Math.min(1, (now - PG.at) / 1000), it.speed * 0.6) : 0;
    let target = it.downloaded + ahead;
    if (it.size > 0) target = Math.min(target, it.size);
    if (it.status === "Completed") target = it.size > 0 ? it.size : it.downloaded;
    PG.shown += (target - PG.shown) * (reduced ? 1 : Math.min(1, dt * 9));
    if (PG.shown > target && it.status !== "Completed") PG.shown = Math.max(it.downloaded, PG.shown);
    PG.rate += ((live ? it.speed : 0) - PG.rate) * Math.min(1, dt * 4);

    let p = it.size > 0 ? Math.min(100, (PG.shown / it.size) * 100) : it.status === "Completed" ? 100 : 0;
    // Never backwards while it runs: if the size grows (a video's sound after its picture) or the
    // glide got ahead of the bytes, the bar waits for the real figure to catch up.
    if (!(it.downloaded > 0)) PG.maxP = 0;
    else { p = Math.max(p, PG.maxP || 0); PG.maxP = p; }
    const fill = $(".bar__fill");
    const streaks = $(".bar__streaks");
    fill.style.width = `${p.toFixed(3)}%`;
    $(".bar__head").style.opacity = live && p < 99.9 ? "1" : "0";
    const whole = p >= 99.95 && it.status !== "Completed" ? "99.9" : p < 10 ? p.toFixed(1) : String(Math.floor(p));
    const pctEl = $("#pg-pct");
    const prep = it.kind === "video" && it.status === "Downloading" && !(it.downloaded > 0);
    const pctHTML = prep ? "" : it.size > 0 || it.status === "Completed" ? `${whole}<small>%</small>` : `${size(PG.shown)}`;
    if (pctEl.innerHTML !== pctHTML) pctEl.innerHTML = pctHTML;

    const sp = $("#pg-speed");
    const spTxt = live && PG.rate > 1 ? speed(PG.rate) : it.status === "Completed" || prep ? "" : "—";
    if (sp.textContent !== spTxt) sp.textContent = spTxt;
    const left = live && it.size > 0 && PG.rate > 1 ? eta((it.size - PG.shown) / PG.rate) : "";
    const etaEl = $("#pg-eta");
    if (etaEl.textContent !== left) etaEl.textContent = left;

    // The streaks run faster as the speed climbs: one stripe every 0.55 s at 100 KB/s, every
    // 0.14 s past 30 MB/s. Moved here, frame by frame, so a change of speed never makes them jump
    // (changing a CSS animation's duration mid-run restarts it from another point).
    if (live && !reduced) {
      const per = Math.max(0.14, Math.min(0.55, 0.55 - Math.log10(Math.max(1, PG.rate / 102400)) * 0.17));
      PG.phase = ((PG.phase || 0) + (20 / per) * dt) % 20;
      streaks.style.backgroundPositionX = `${PG.phase.toFixed(2)}px`;
    }

    if (now - PG.lastSample > 500) {
      PG.lastSample = now;
      PG.samples.push(live ? it.speed : 0);
      if (PG.samples.length > 90) PG.samples.shift();
      drawSpark();
      if (it.status !== "Completed") setTitle(it.size > 0 ? `${Math.floor(p)}% ${it.filename || "DeskGet"}` : it.filename || "DeskGet");
    }
  }
  requestAnimationFrame(frame);
}

function drawSpark() {
  const c = $("#pg-spark");
  const any = PG.samples.some((v) => v > 0);
  c.classList.toggle("is-empty", !any || PG.done);
  if (!any || PG.done) return;
  const dpr = window.devicePixelRatio || 1;
  const w = c.clientWidth, h = c.clientHeight;
  if (c.width !== w * dpr) { c.width = w * dpr; c.height = h * dpr; }
  const g = c.getContext("2d");
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, w, h);
  const max = Math.max(...PG.samples) * 1.25 || 1;
  const n = Math.max(24, PG.samples.length), step = w / (n - 1);
  const off = n - PG.samples.length;
  const pts = PG.samples.map((v, i) => [(off + i) * step, h - 2 - (v / max) * (h - 6)]);
  const col = getComputedStyle(document.documentElement).getPropertyValue("--bar").trim() || "#c8f26b";
  g.beginPath();
  pts.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y)));
  g.lineWidth = 1.5; g.strokeStyle = col; g.lineJoin = "round"; g.stroke();
  g.lineTo(pts[pts.length - 1][0], h); g.lineTo(pts[0][0], h); g.closePath();
  const grad = g.createLinearGradient(0, 0, 0, h);
  grad.addColorStop(0, col + "40"); grad.addColorStop(1, col + "00");
  g.fillStyle = grad; g.fill();
}

boot().catch((e) => { document.body.textContent = e.message; });
