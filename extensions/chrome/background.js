// DeskGet — background service worker (Manifest V3).
//
// Hands the browser's downloads to the DeskGet app through its browser helper (native
// messaging host "com.desk.dm"). The browser's own download is paused, not cancelled, until
// DeskGet confirms it has the link; if DeskGet cannot take it, the browser carries on.
//
// Also: finds videos as they play (badge + popup list + a button on the video; a video is sent
// only when you press one of those, never by itself), right-click
// "Download with DeskGet", and passes the site's cookies so downloads behind a login work.
"use strict";

const HOST = "com.desk.dm";
const STREAM_RE = /\.(m3u8|mpd)(\?|#|$)/i;
const DEFAULT_TYPES = "3gp 7z aac ace aif apk arj asf avi bin bz2 dmg exe flac gz gzip iso lzh m4a m4v mkv mov mp3 mp4 mpeg mpg msi msu ogg ogv pdf pkg rar rm rmvb sea sit tar tgz tif tiff wav webm wma wmv xz z zip";

const state = {
  enabled: true,           // hand downloads to DeskGet
  lastError: "",
  config: { types: new Set(DEFAULT_TYPES.split(" ")), minBytes: 0, skip: [] },
  configAt: 0,
};
const videosByTab = new Map();   // tabId -> Map(key -> video)
const prefetched = new Map();    // video page url -> when its qualities were asked for ahead

chrome.storage.local.get({ deskgetEnabled: true }, (r) => { state.enabled = r.deskgetEnabled !== false; });
chrome.storage.local.remove("deskgetAutoVideos");   // the old "send videos as they play" switch

// ---------------------------------------------------------------- helper (native host)
async function host(message) {
  try {
    const reply = await chrome.runtime.sendNativeMessage(HOST, message);
    if (reply && reply.status === "ok") { state.lastError = ""; return { ok: true, reply }; }
    state.lastError = (reply && reply.message) || "DeskGet did not answer";
    return { ok: false, error: state.lastError };
  } catch (err) {
    const msg = String((err && err.message) || err);
    state.lastError = /not found|Specified native messaging host/i.test(msg)
      ? "The DeskGet browser helper is not installed. Open DeskGet once; it installs the helper itself."
      : msg;
    return { ok: false, error: state.lastError };
  }
}

async function refreshConfig(force) {
  if (!force && Date.now() - state.configAt < 5 * 60 * 1000) return;
  state.configAt = Date.now();
  const res = await host({ type: "config" });
  if (!res.ok || !res.reply.config) return;
  const c = res.reply.config;
  const types = String(c.browser_types || DEFAULT_TYPES).toLowerCase().split(/[\s,;]+/).filter(Boolean);
  state.config = {
    types: new Set(types.map((t) => t.replace(/^\./, ""))),
    minBytes: Math.max(0, Number(c.browser_min_size_kb || 0)) * 1024,
    skip: String(c.skip_sites || "").toLowerCase().split(/[\s,;]+/).filter(Boolean),
  };
}

async function cookiesFor(url) {
  try {
    const list = await chrome.cookies.getAll({ url });
    const out = {};
    for (const c of list.slice(0, 80)) out[c.name] = c.value;
    return out;
  } catch (e) { return {}; }
}

async function send(payload) {
  if (payload.url && /^https?:/i.test(payload.url) && !payload.cookies) payload.cookies = await cookiesFor(payload.url);
  payload.userAgent = payload.userAgent || navigator.userAgent;
  const res = await host(payload);
  return res.ok ? { ok: true } : { ok: false, error: res.error };
}

function notify(title, message) {
  try { chrome.notifications.create({ type: "basic", iconUrl: "icons/icon48.png", title, message }); } catch (e) { /* off */ }
}

// ---------------------------------------------------------------- 1. browser downloads
function extOf(name) {
  const base = String(name || "").split(/[\\/]/).pop().split("?")[0].split("#")[0].toLowerCase();
  const m = /\.([a-z0-9]{1,8})$/.exec(base);
  if (!m) return "";
  // .tar.gz and friends: the last part decides.
  return m[1];
}
function hostOf(url) { try { return new URL(url).hostname.toLowerCase(); } catch (e) { return ""; } }
function skipped(url, referrer) {
  const hosts = [hostOf(url), hostOf(referrer)];
  return state.config.skip.some((s) => hosts.some((h) => h && (h === s || h.endsWith("." + s))));
}

function wanted(item) {
  if (!state.enabled) return false;
  const url = item.finalUrl || item.url || "";
  if (!/^https?:\/\//i.test(url)) return false;            // blob:, data:, file: stay in the browser
  if (skipped(url, item.referrer || "")) return false;
  const ext = extOf(item.filename) || extOf(url);
  if (!ext || !state.config.types.has(ext)) return false;
  if (state.config.minBytes && item.fileSize > 0 && item.fileSize < state.config.minBytes) return false;
  return true;
}

chrome.downloads.onCreated.addListener(async (item) => {
  if (!item || item.state !== "in_progress") return;
  await refreshConfig(false);
  if (!wanted(item)) return;
  try { await chrome.downloads.pause(item.id); } catch (e) { /* may be done already */ }
  const url = item.finalUrl || item.url;
  const res = await send({
    url, filename: (item.filename || "").split(/[\\/]/).pop(), filesize: item.fileSize > 0 ? item.fileSize : null,
    referrer: item.referrer || "", source: "browser",
  });
  if (res.ok) {
    try { await chrome.downloads.cancel(item.id); } catch (e) { /* gone */ }
    try { await chrome.downloads.erase({ id: item.id }); } catch (e) { /* gone */ }
  } else {
    try { await chrome.downloads.resume(item.id); } catch (e) { /* gone */ }
    notify("The browser kept this download", `DeskGet could not take it: ${res.error}`);
  }
});

// ---------------------------------------------------------------- 2. videos
function setBadge(tabId) {
  try {
    const n = (videosByTab.get(tabId) || new Map()).size;
    chrome.action.setBadgeText({ tabId, text: n ? String(n) : "" });
    if (n) { chrome.action.setBadgeBackgroundColor({ tabId, color: "#dafa9c" }); chrome.action.setBadgeTextColor?.({ tabId, color: "#10180a" }); }
  } catch (e) { /* tab gone */ }
}
function storeVideo(tabId, video) {
  if (tabId == null || !video || !video.url) return null;
  if (!videosByTab.has(tabId)) videosByTab.set(tabId, new Map());
  const key = (video.kind || "video") + "|" + video.url;
  videosByTab.get(tabId).set(key, Object.assign({}, video, { lastSeen: Date.now() }));
  setBadge(tabId);
  return key;
}
function sendVideo(video, source, quality) {
  return send({
    quality: quality || "",
    url: video.url,
    filename: video.title ? video.title.replace(/[\\/:*?"<>|]/g, "_").slice(0, 180) : "",
    title: video.title || "", page_url: video.page_url || "", direct_url: video.direct_url || "",
    kind: video.kind || "video", needs_yt_dlp: !!video.needs_yt_dlp, is_stream: !!video.is_stream,
    duration: video.duration == null ? null : video.duration,
    referrer: video.page_url || "", source: source || "video",
  });
}
// A video found on the page is only listed (badge, popup, the button on the video).
function detected(tabId, video) { storeVideo(tabId, video); }

try {
  chrome.webRequest.onBeforeRequest.addListener((d) => {
    if (!d || d.tabId < 0 || !/\.(mp4|webm|mov|m3u8|mpd)(\?|#|$)/i.test(d.url)) return;
    const stream = STREAM_RE.test(d.url);
    detected(d.tabId, {
      kind: "video", url: d.url, page_url: d.initiator || "", direct_url: d.url,
      title: decodeURIComponent(d.url.split("/").pop().split("?")[0] || "video"),
      duration: null, is_stream: stream, needs_yt_dlp: stream, is_playing: true,
    });
  }, { urls: ["*://*/*.mp4*", "*://*/*.webm*", "*://*/*.mov*", "*://*/*.m3u8*", "*://*/*.mpd*"] });
} catch (e) { /* webRequest unavailable: the content script still finds videos */ }

// ---------------------------------------------------------------- 3. messages
chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  if (!msg) return false;
  const tabId = sender && sender.tab ? sender.tab.id : msg.tabId;
  switch (msg.type) {
    case "DDM_LINK":
      send({ url: msg.url, filename: msg.filename || "", referrer: msg.referrer || "", source: msg.source || "popup" }).then(reply);
      return true;
    case "DDM_VIDEO_DETECTED":
      if (msg.video) detected(tabId, msg.video);
      reply({ ok: true });
      return false;
    case "DDM_VIDEO":
      if (!msg.video) { reply({ ok: false, error: "no video" }); return false; }
      storeVideo(tabId, msg.video);
      sendVideo(msg.video, msg.source || "video-button", msg.quality).then((res) => {
        if (!res.ok) notify("Video not sent to DeskGet", res.error);
        reply(res);
      });
      return true;
    case "DDM_PROBE": {
      // The qualities of a video, for the menu on its Download button. DeskGet's yt-dlp reads them,
      // with the site's cookies so signed-in and age-checked videos list too.
      const v = msg.video;
      if (!v || !v.url) { reply({ ok: false, error: "no video" }); return false; }
      cookiesFor(v.url).then((cookies) => host({ type: "probe", url: v.url, cookies })).then((res) => {
        reply(res.ok ? { ok: true, probe: res.reply.probe } : { ok: false, error: res.error });
      });
      return true;
    }
    case "DDM_PREFETCH": {
      // A video started playing: have DeskGet read its qualities now, so the menu on the
      // Download button opens with them at once. Once per video every 5 minutes; never starts DeskGet.
      const v = msg.video;
      if (!v || !v.url || (prefetched.get(v.url) || 0) > Date.now() - 5 * 60 * 1000) { reply({ ok: false }); return false; }
      prefetched.set(v.url, Date.now());
      if (prefetched.size > 50) prefetched.delete(prefetched.keys().next().value);
      cookiesFor(v.url).then((cookies) => host({ type: "probe", url: v.url, cookies, ahead: true })).then(() => reply({ ok: true }));
      return true;
    }
    case "DDM_GET_VIDEOS": {
      const map = videosByTab.get(msg.tabId != null ? msg.tabId : tabId) || new Map();
      reply({ videos: Array.from(map.values()) });
      return false;
    }
    case "DDM_GET_SETTINGS":
      reply({ enabled: state.enabled });
      return false;
    case "DDM_SET":
      if ("enabled" in msg) state.enabled = !!msg.enabled;
      chrome.storage.local.set({ deskgetEnabled: state.enabled });
      reply({ enabled: state.enabled });
      return false;
    case "DDM_STATUS":
      host({ type: "ping" }).then((res) => {
        if (res.ok) refreshConfig(true);
        reply({ connected: res.ok, running: res.ok && res.reply.running, error: res.ok ? "" : res.error });
      });
      return true;
  }
  return false;
});

// ---------------------------------------------------------------- 4. tabs
function forgetTab(tabId) { videosByTab.delete(tabId); }
chrome.tabs.onRemoved.addListener(forgetTab);
chrome.tabs.onUpdated.addListener((tabId, info) => { if (info.status === "loading") { forgetTab(tabId); setBadge(tabId); } });

// ---------------------------------------------------------------- 5. right-click menu
chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create({ id: "deskget-link", title: "Download with DeskGet", contexts: ["link"] });
    chrome.contextMenus.create({ id: "deskget-media", title: "Download with DeskGet", contexts: ["image", "video", "audio"] });
    chrome.contextMenus.create({ id: "deskget-page", title: "Download this page's video with DeskGet", contexts: ["page"] });
    chrome.contextMenus.create({ id: "deskget-grab", title: "Grab every file on this page with DeskGet", contexts: ["page"] });
  });
  refreshConfig(true);
});
chrome.runtime.onStartup.addListener(() => refreshConfig(true));

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  const onPage = info.menuItemId === "deskget-page" || info.menuItemId === "deskget-grab";
  const url = info.linkUrl || info.srcUrl || (onPage ? info.pageUrl : "");
  if (!url || !/^https?:/i.test(url)) {
    notify("DeskGet can't fetch this", "It exists only inside the page (a blob or data link). Try the page's video instead.");
    return;
  }
  const res = await send({ url, referrer: (tab && tab.url) || "", source: "context-menu",
                           kind: info.menuItemId === "deskget-page" ? "video_page"
                               : info.menuItemId === "deskget-grab" ? "grab" : "" });
  if (!res.ok) notify("Not sent to DeskGet", res.error);
});
