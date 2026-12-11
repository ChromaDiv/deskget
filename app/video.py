"""Video downloads through yt-dlp, running inside the app.

* ``classify_video_job`` decides whether a browser job needs yt-dlp (a video page, a stream) or
  is a plain file the segmented engine downloads faster.
* ``probe`` lists a video page's title, picture, length and qualities for the quality picker.
* ``run`` downloads one video item with live progress, pause and cancel. Fragmented streams are
  fetched eight fragments at a time.
* ``update_ytdlp`` fetches the newest yt-dlp into the app folder; it is used ahead of the copy
  built into the app, because video sites change and yt-dlp keeps up with them.
* ffmpeg joins separate video and audio into one file (needed above 720p on most sites). The app
  uses one on the PATH, or one it downloaded into its folder.
"""
from __future__ import annotations

import glob
import os
import shutil
import sys
import threading
import time
from typing import Optional

from .models import DownloadItem, Status
from .store import app_dir

VIDEO_PAGE_HOSTS = (
    "youtube.com", "youtu.be", "vimeo.com", "dailymotion.com", "twitch.tv", "facebook.com",
    "fb.watch", "instagram.com", "tiktok.com", "x.com", "twitter.com", "reddit.com",
    "soundcloud.com", "bilibili.com", "streamable.com", "rumble.com", "kick.com",
)
STREAM_EXTS = (".m3u8", ".mpd")
QUALITIES = ["best", "2160", "1440", "1080", "720", "480", "360", "audio"]

_lock = threading.Lock()
_loaded = False


def _use_updated_copy() -> None:
    """Put the downloaded yt-dlp (a zip of Python code) ahead of the built-in one."""
    global _loaded
    with _lock:
        if _loaded:
            return
        _loaded = True
        z = os.path.join(app_dir(), "yt-dlp", "yt-dlp.zip")
        if os.path.exists(z) and z not in sys.path:
            sys.path.insert(0, z)


def ytdlp():
    _use_updated_copy()
    try:
        import yt_dlp  # noqa: F401
        return yt_dlp
    except Exception:  # noqa: BLE001 - missing or broken: video support is off, files still work
        return None


def ytdlp_version() -> str:
    y = ytdlp()
    if not y:
        return ""
    try:
        return y.version.__version__
    except AttributeError:
        return "unknown"


def ffmpeg_path() -> str:
    exe = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    local = os.path.join(app_dir(), "ffmpeg", exe)
    if os.path.exists(local):
        return local
    if getattr(sys, "frozen", False):
        beside = os.path.join(os.path.dirname(sys.executable), exe)
        if os.path.exists(beside):
            return beside
    return shutil.which("ffmpeg") or ""


def _host_in(url: str, hosts) -> bool:
    from urllib.parse import urlparse
    h = (urlparse(url or "").hostname or "").lower()
    return any(h == x or h.endswith("." + x) for x in hosts)


def is_video_page(url: str) -> bool:
    return _host_in(url, VIDEO_PAGE_HOSTS)


def is_stream_url(url: str) -> bool:
    low = (url or "").lower().split("?")[0].split("#")[0]
    return low.endswith(STREAM_EXTS)


def classify_video_job(job: dict) -> dict:
    """{"needs_yt_dlp", "mode": "yt_dlp"|"direct", "download_url", "is_video"} for a browser job."""
    job = job or {}
    url = job.get("url") or ""
    page_url = job.get("page_url") or job.get("pageUrl") or ""
    kind = job.get("kind") or ""
    is_video = kind in ("video", "video_page")
    needs = bool(job.get("needs_yt_dlp")) or kind == "video_page"
    needs = needs or is_video_page(url) or is_stream_url(url)
    if kind == "video_page" and page_url:
        download_url = page_url
    elif is_stream_url(url) and page_url and is_video_page(page_url):
        download_url = page_url
    else:
        download_url = url
    return {"needs_yt_dlp": needs, "mode": "yt_dlp" if needs else "direct",
            "download_url": download_url, "is_video": is_video}


def format_selector(quality: str, have_ffmpeg: bool) -> str:
    q = (quality or "best").lower()
    if q == "audio":
        return "ba[ext=m4a]/ba/b" if not have_ffmpeg else "ba/b"
    cap = f"[height<={int(q)}]" if q.isdigit() else ""
    if have_ffmpeg:
        return f"bv*{cap}+ba/b{cap}/bv*+ba/b"
    # Without ffmpeg only single-file formats can be saved (usually 720p at most).
    return f"b{cap}[acodec!=none][vcodec!=none]/b{cap}/b"


def _base_opts(proxy: str = "", cookies_from: str = "") -> dict:
    opts = {
        "quiet": True, "no_warnings": True, "noprogress": True, "noplaylist": True,
        "socket_timeout": 20, "retries": 10, "fragment_retries": 10,
        "concurrent_fragment_downloads": 8,
        # Pieces of 10 MB keep sites that slow down long requests at full speed.
        "http_chunk_size": 10 * 1024 * 1024,
        "continuedl": True, "overwrites": False,
    }
    ff = ffmpeg_path()
    if ff:
        opts["ffmpeg_location"] = ff
    if proxy:
        opts["proxy"] = proxy
    return opts


def probe(url: str, proxy: str = "") -> dict:
    y = ytdlp()
    if not y:
        raise RuntimeError("Video support is not available")
    opts = _base_opts(proxy)
    opts["skip_download"] = True
    with y.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    if info.get("_type") == "playlist" and info.get("entries"):
        first = next((e for e in info["entries"] if e), None)
        if first:
            info = first
    heights = sorted({int(f["height"]) for f in info.get("formats") or []
                      if f.get("height") and f.get("vcodec") not in (None, "none")}, reverse=True)
    have_ff = bool(ffmpeg_path())
    options = []
    best_single = max([int(f.get("height") or 0) for f in info.get("formats") or []
                       if f.get("vcodec") not in (None, "none") and f.get("acodec") not in (None, "none")]
                      or [0])
    for h in heights:
        if h < 144:
            continue
        label = {2160: "4K", 1440: "1440p", 1080: "1080p", 720: "720p", 480: "480p", 360: "360p",
                 240: "240p", 144: "144p"}.get(h, f"{h}p")
        needs_ff = h > best_single
        options.append({"quality": str(h), "label": label, "height": h,
                        "size": _estimate(info, h), "needs_ffmpeg": needs_ff and not have_ff})
    options.append({"quality": "audio", "label": "Audio only", "height": 0,
                    "size": _estimate(info, 0), "needs_ffmpeg": False})
    return {
        "title": info.get("title") or "video", "thumbnail": info.get("thumbnail") or "",
        "duration": info.get("duration") or 0, "uploader": info.get("uploader") or info.get("channel") or "",
        "site": info.get("extractor_key") or "", "url": info.get("webpage_url") or url,
        "options": _dedupe(options), "ffmpeg": have_ff,
    }


def _dedupe(options: list[dict]) -> list[dict]:
    seen, out = set(), []
    for o in options:
        if o["label"] in seen:
            continue
        seen.add(o["label"])
        out.append(o)
    return out


def _estimate(info: dict, height: int) -> int:
    fmts = info.get("formats") or []
    dur = info.get("duration") or 0

    def size(f):
        s = f.get("filesize") or f.get("filesize_approx")
        if not s and f.get("tbr") and dur:
            s = f["tbr"] * 1000 / 8 * dur
        return int(s or 0)

    audio = max((size(f) for f in fmts if f.get("vcodec") in (None, "none") and f.get("acodec") not in (None, "none")), default=0)
    if height == 0:
        return audio
    vids = [size(f) for f in fmts if f.get("height") == height and f.get("vcodec") not in (None, "none")]
    return (max(vids) + audio) if vids and max(vids) else -1


class _Stop(Exception):
    pass


def run(item: DownloadItem, job, proxy: str = "") -> bool:
    """Download one video item. ``job`` gives ``paused`` and ``cancelled`` events."""
    y = ytdlp()
    if not y:
        item.status = Status.ERROR
        item.error = "Video support is not available in this build"
        return False
    os.makedirs(item.folder, exist_ok=True)
    opts = _base_opts(proxy)
    have_ff = bool(ffmpeg_path())
    opts["format"] = item.video_format or format_selector("best", have_ff)
    title = os.path.splitext(item.filename)[0] if item.filename else "%(title).180B"
    title = title.replace("%", "%%") if item.filename else title
    opts["outtmpl"] = {"default": os.path.join(item.folder, f"{title} [%(id)s].%(ext)s"),
                       "pl_video": os.path.join(item.folder, f"{title} [%(id)s].%(ext)s")}
    if have_ff:
        opts["merge_output_format"] = "mp4"
        if item.video_format and item.video_format.startswith("ba"):
            opts["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": "m4a"}]
    if item.headers.get("Referer"):
        opts["http_headers"] = {"Referer": item.headers["Referer"]}
    totals: dict[str, int] = {}
    done: dict[str, int] = {}
    started = time.monotonic()
    item.speed, item.eta = 0.0, -1

    def hook(d: dict) -> None:
        if job.cancelled.is_set() or job.paused.is_set():
            raise _Stop()
        name = d.get("filename") or d.get("tmpfilename") or "x"
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            if total:
                totals[name] = int(total)
            done[name] = int(d.get("downloaded_bytes") or 0)
            item.downloaded = sum(done.values())
            t = sum(totals.values())
            item.size = t if t else -1
            item.speed = float(d.get("speed") or 0.0)
            item.eta = float(d.get("eta") if d.get("eta") is not None else -1)
            item.active_connections = 8 if d.get("fragment_index") else 1
            job.manager._changed(item)
        elif d.get("status") == "finished":
            if name in totals:
                done[name] = totals[name]
            fn = d.get("filename") or ""
            if fn:
                item.filename = os.path.basename(fn)

    opts["progress_hooks"] = [hook]
    final: Optional[str] = None
    try:
        with y.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(item.url, download=True)
            if info:
                reqs = info.get("requested_downloads") or []
                final = (reqs[0].get("filepath") if reqs else None) or ydl.prepare_filename(info)
                if not item.filename or "%(" in item.filename:
                    item.filename = os.path.basename(final)
        if final and os.path.exists(final):
            item.filename = os.path.basename(final)
            item.size = item.downloaded = os.path.getsize(final)
        item.status = Status.COMPLETED
        item.completed_at = time.time()
        item.speed, item.eta, item.active_connections = 0.0, -1, 0
        item.error = ""
        return True
    except _Stop:
        item.speed, item.eta, item.active_connections = 0.0, -1, 0
        if job.cancelled.is_set():
            item.status = Status.CANCELLED
            _remove_parts(item.folder, started)
        else:
            item.status = Status.PAUSED
        return False
    except Exception as exc:  # noqa: BLE001 - yt-dlp raises its own DownloadError and others
        if isinstance(exc, getattr(y.utils, "DownloadError", ())) and "_Stop" in repr(exc):
            item.status = Status.CANCELLED if job.cancelled.is_set() else Status.PAUSED
            return False
        item.status = Status.ERROR
        msg = str(exc).replace("ERROR: ", "").strip()
        item.error = _friendly_video_error(msg)
        item.speed, item.eta, item.active_connections = 0.0, -1, 0
        return False


def _remove_parts(folder: str, since: float) -> None:
    for p in glob.glob(os.path.join(folder, "*.part")) + glob.glob(os.path.join(folder, "*.ytdl")):
        try:
            if os.path.getmtime(p) >= time.time() - (time.monotonic() - since) - 5:
                os.remove(p)
        except OSError:
            pass


def _friendly_video_error(msg: str) -> str:
    low = msg.lower()
    if "sign in" in low or "login" in low or "private" in low:
        return "The site needs you signed in to show this video"
    if "unsupported url" in low:
        return "This page has no video yt-dlp can read"
    if "ffmpeg" in low:
        return "This quality needs ffmpeg: get it in Settings, Video, or pick 720p or lower"
    if "http error 403" in low:
        return "The site refused the video (HTTP 403): update video support in Settings, Video"
    return msg[:300]


YTDLP_URL = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp"
FFMPEG_WIN_URL = ("https://github.com/yt-dlp/FFmpeg-Builds/releases/download/latest/"
                  "ffmpeg-master-latest-win64-gpl.zip")
