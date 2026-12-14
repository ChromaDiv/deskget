// DeskGet — content script: finds videos on the page and offers a download button.
// IDM-style: videos are detected AUTOMATICALLY as soon as they start
// playing — no hover needed. The floating "Download video" button is
// shown while a video is playing (and on hover when paused).
//
// Detection sources, in order:
//  1. <video>/<audio> elements (currentSrc / src / <source> srcs)
//  2. blob: sources and known video-page hosts (YouTube, Vimeo, …) —
//     these have no downloadable file URL, so the PAGE URL is sent
//     instead (kind "video_page", the app downloads it via yt-dlp).
//  3. .m3u8 / .mpd streams — flagged needs_yt_dlp (segmented download
//     of a playlist would fail, yt-dlp handles it).
// Tiny preview/ad clips (<3s, or muted autoplay <5s) are skipped.
(function () {
  "use strict";

  var VIDEO_PAGE_HOSTS = ["youtube.com", "youtu.be", "vimeo.com", "dailymotion.com",
    "twitch.tv", "facebook.com", "instagram.com", "tiktok.com"];
  var STREAM_RE = /\.(m3u8|mpd)(\?|#|$)/i;

  // src -> last-sent timestamp, to dedupe (don't spam the same video).
  var sent = {};
  var SENT_TTL_MS = 60 * 1000;
  // media element -> button element, for cleanup / repositioning.
  var buttons = new WeakMap();

  function log() {
    try { console.log.apply(console, ["[DeskGet]"].concat(Array.prototype.slice.call(arguments))); } catch (e) {}
  }


  function send(type, payload) {
    try { chrome.runtime.sendMessage(Object.assign({ type: type }, payload)); }
    catch (e) { log("send failed:", e); }
  }

  function isVideoPageHost(hostname) {
    var h = (hostname || "").toLowerCase();
    return VIDEO_PAGE_HOSTS.some(function (host) { return h === host || h.endsWith("." + host); });
  }

  function pageTitle() {
    return (document.title || "").trim();
  }

  function mediaTitle(media) {
    return (media.getAttribute("title") || media.getAttribute("aria-label") ||
      (media.closest("[data-title]") || {}).getAttribute?.("data-title") ||
      pageTitle() || "video").trim();
  }

  function collectSources(media) {
    var srcs = [];
    var push = function (s) { if (s && srcs.indexOf(s) === -1) srcs.push(s); };
    push(media.currentSrc); push(media.src);
    Array.prototype.forEach.call(media.querySelectorAll("source"), function (s) { push(s.src); });
    return srcs;
  }

  function bestDirectSrc(srcs) {
    // Prefer a real http(s) file URL over blob: / data:.
    for (var i = 0; i < srcs.length; i++) {
      if (/^https?:\/\//i.test(srcs[i])) return srcs[i];
    }
    return srcs[0] || "";
  }

  // Build the video record for one media element, or null if it should
  // be skipped (too short / no usable source / no page video).
  function describe(media) {
    var srcs = collectSources(media);
    var direct = bestDirectSrc(srcs);
    var hasBlob = srcs.some(function (s) { return s.indexOf("blob:") === 0; });
    var isStream = srcs.some(function (s) { return STREAM_RE.test(s); }) || STREAM_RE.test(direct);
    var onVideoPage = isVideoPageHost(location.hostname);
    var duration = isFinite(media.duration) ? media.duration : null;
    var isPlaying = !media.paused && !media.ended && media.readyState > 2;

    // Skip tiny clips / muted autoplay previews.
    if (duration !== null && duration < 3) {
      log("skip: video too short (" + duration.toFixed(1) + "s):", direct || location.href);
      return null;
    }
    if (media.muted && media.autoplay && duration !== null && duration < 5) {
      log("skip: muted autoplay preview (" + duration.toFixed(1) + "s)");
      return null;
    }

    var title = mediaTitle(media);
    if (hasBlob || onVideoPage || !direct) {
      // No downloadable file: the page itself is the job (yt-dlp).
      return {
        kind: "video_page",
        url: location.href,                 // download target = page URL
        page_url: location.href,
        direct_url: direct || "",
        title: title,
        duration: duration,
        is_stream: isStream || hasBlob,
        needs_yt_dlp: true,
        is_playing: isPlaying,
        hostname: location.hostname
      };
    }
    return {
      kind: "video",
      url: direct,
      page_url: location.href,
      direct_url: direct,
      title: title,
      duration: duration,
      is_stream: isStream,
      needs_yt_dlp: isStream,
      is_playing: isPlaying,
      hostname: location.hostname
    };
  }

  function dedupeKey(video) {
    return video.kind + "|" + video.url;
  }

  function report(media, reason) {
    var video = describe(media);
    if (!video) return;
    var key = dedupeKey(video);
    var now = Date.now();
    // Re-report the same video only when it (re)starts playing, and at
    // most once a minute for the same src.
    var isNewPlay = video.is_playing && reason === "play";
    if (sent[key] && now - sent[key] < SENT_TTL_MS && !isNewPlay) return;
    sent[key] = now;
    log("video detected (" + reason + "):", video.title, video.url);
    send("DDM_VIDEO_DETECTED", { video: video, source: "content-script" });
  }

  // --- IDM-style floating button -------------------------------------
  function ensureButton(media) {
    var btn = buttons.get(media);
    if (btn && btn.isConnected) return btn;
    btn = document.createElement("button");
    btn.type = "button";
    btn.className = "deskget-video-btn";
    btn.title = "Download this video with DeskGet";
    btn.setAttribute("aria-label", "Download this video with DeskGet");
    btn.innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 4v12M6.5 10.5 12 16l5.5-5.5M5 20h14"/></svg><span>Download video</span>';
    btn.style.cssText = "position:absolute;z-index:2147483647;top:10px;right:10px;display:none;" +
      "align-items:center;gap:7px;background:#0e0f10;color:#dafa9c;border:1px solid rgba(218,250,156,.45);" +
      "border-radius:8px;padding:7px 11px;font:600 13px/1 system-ui,-apple-system,'Segoe UI',sans-serif;cursor:pointer;" +
      "box-shadow:0 6px 18px -4px rgba(0,0,0,.55);";
    // Players listen for presses on their own layers (YouTube pauses the video): keep ours to us.
    ["pointerdown", "mousedown", "mouseup", "dblclick"].forEach(function (t) {
      btn.addEventListener(t, function (e) { e.stopPropagation(); });
    });
    btn.addEventListener("click", function (e) {
      e.preventDefault(); e.stopPropagation();
      var video = describe(media);
      if (video) send("DDM_VIDEO", { video: video, source: "video-button" });
    });
    // On YouTube the video sits under the player's control layers, so a button beside the video
    // can be seen but not pressed. Put it on the player itself, above those layers.
    var wrap = (media.closest && media.closest(".html5-video-player")) || media.parentElement;
    if (wrap && getComputedStyle(wrap).position === "static") wrap.style.position = "relative";
    (wrap || document.body).appendChild(btn);
    buttons.set(media, btn);
    return btn;
  }

  function updateButton(media) {
    var video = describe(media);
    var btn = buttons.get(media);
    if (!video) { if (btn) btn.style.display = "none"; return; }
    btn = ensureButton(media);
    var playing = !media.paused && !media.ended;
    // Visible while playing (automatic); on hover when paused.
    btn.style.display = playing ? "inline-flex" : "none";
    btn.dataset.ddmPlaying = playing ? "1" : "";
  }

  function attach(media) {
    if (!media || media.dataset.ddmGrabbed) return;
    media.dataset.ddmGrabbed = "1";
    ["play", "playing"].forEach(function (ev) {
      media.addEventListener(ev, function () { report(media, "play"); updateButton(media); });
    });
    ["loadedmetadata", "loadeddata", "pause", "ended"].forEach(function (ev) {
      media.addEventListener(ev, function () { updateButton(media); });
    });
    media.addEventListener("mouseenter", function () {
      var btn = buttons.get(media); if (btn && describe(media)) btn.style.display = "inline-flex";
    });
    media.addEventListener("mouseleave", function () {
      var btn = buttons.get(media);
      if (btn && (media.paused || media.ended)) btn.style.display = "none";
    });
    // Report immediately if it is already playing / has a source.
    if (!media.paused) report(media, "scan");
    updateButton(media);
  }

  // File links need no handler here: the browser's own download is handed over by the
  // background worker, which keeps the browser's copy until DeskGet has accepted it.

  // --- scanning --------------------------------------------------------
  function scan() {
    document.querySelectorAll("video, audio").forEach(function (media) {
      attach(media);
      // A new element with a src, or a src change, is a detection even
      // before it plays, so the popup can list it.
      if (media.currentSrc || media.src) report(media, "scan");
      updateButton(media);
    });
  }
  var pending = 0;
  function soon() { if (!pending) pending = setTimeout(function () { pending = 0; scan(); }, 400); }
  scan();
  setInterval(scan, 3000);
  new MutationObserver(soon).observe(document.documentElement, { childList: true, subtree: true });
})();
