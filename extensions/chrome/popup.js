// DeskGet popup: helper status, the two switches, videos on this tab, and a paste box.
"use strict";
const $ = (id) => document.getElementById(id);
const say = (text, bad) => { $("result").textContent = text; $("result").className = "result" + (bad ? " bad" : ""); };

chrome.runtime.sendMessage({ type: "DDM_STATUS" }, (res) => {
  const st = $("status");
  if (chrome.runtime.lastError || !res) { st.textContent = "Not connected"; st.className = "status bad"; return; }
  if (res.connected) {
    st.textContent = res.running ? "Ready" : "Ready, starts when needed";
    st.className = "status ok";
  } else {
    st.textContent = "Not connected"; st.className = "status bad";
    $("problem").hidden = false; $("problem").textContent = res.error;
  }
});

chrome.runtime.sendMessage({ type: "DDM_GET_SETTINGS" }, (res) => {
  if (!res) return;
  $("enabled").checked = res.enabled; $("autoVideos").checked = res.autoVideos;
});
$("enabled").addEventListener("change", (e) => chrome.runtime.sendMessage({ type: "DDM_SET", enabled: e.target.checked }));
$("autoVideos").addEventListener("change", (e) => chrome.runtime.sendMessage({ type: "DDM_SET", autoVideos: e.target.checked }));

function kindOf(v) {
  if (v.kind === "video_page" || v.needs_yt_dlp) return "Streamed video";
  return "Video file";
}
function time(sec) {
  if (sec == null || !isFinite(sec)) return "";
  const s = Math.round(sec);
  return ` · ${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

chrome.tabs.query({ active: true, currentWindow: true }, (tabs) => {
  const tabId = tabs && tabs[0] ? tabs[0].id : null;
  chrome.runtime.sendMessage({ type: "DDM_GET_VIDEOS", tabId }, (res) => {
    const videos = (res && res.videos) || [];
    if (!videos.length) return;
    const box = $("videos");
    box.textContent = "";
    for (const v of videos) {
      const row = document.createElement("div");
      row.className = "video";
      const text = document.createElement("div");
      const b = document.createElement("b"); b.textContent = v.title || v.url;
      const small = document.createElement("small"); small.textContent = kindOf(v) + time(v.duration);
      text.append(b, small);
      const btn = document.createElement("button"); btn.textContent = "Download";
      btn.addEventListener("click", () => {
        btn.disabled = true;
        chrome.runtime.sendMessage({ type: "DDM_VIDEO", video: v, source: "popup", tabId }, (r) => {
          btn.disabled = false;
          if (r && r.ok) say("Sent to DeskGet. Pick the quality there.");
          else say((r && r.error) || "DeskGet did not answer.", true);
        });
      });
      row.append(text, btn);
      box.append(row);
    }
  });
});

$("send").addEventListener("submit", (e) => {
  e.preventDefault();
  const url = $("url").value.trim();
  if (!/^https?:\/\//i.test(url)) { say("A link starts with http:// or https://", true); return; }
  chrome.runtime.sendMessage({ type: "DDM_LINK", url, source: "popup" }, (r) => {
    if (r && r.ok) { say("Sent to DeskGet."); $("url").value = ""; }
    else say((r && r.error) || "DeskGet did not answer.", true);
  });
});
