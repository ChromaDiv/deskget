"""Video downloads through yt-dlp, running inside the app.

* ``classify_video_job`` decides whether a browser job needs yt-dlp (a video page, a stream) or
  is a plain file the segmented engine downloads faster.
* ``probe`` lists a video page's title, picture, length and qualities for the quality picker.
* ``run`` downloads one video item with live progress, pause and cancel. Fragmented streams are
  fetched eight fragments at a time.
* Both run yt-dlp in a separate worker process (``video_worker``). yt-dlp is pure Python and can
  keep the interpreter busy for seconds at a time on YouTube's player code; inside the app's own
  process that starves the window, which Windows then marks "Not responding".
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


def _which(name: str) -> str:
    """Like shutil.which, but also the usual Mac/Linux install folders: an app started from the
    Dock or Finder gets only /usr/bin:/bin, so Homebrew's tools are otherwise invisible."""
    found = shutil.which(name)
    if found or os.name == "nt":
        return found or ""
    extra = ["/opt/homebrew/bin", "/usr/local/bin", os.path.expanduser("~/.deno/bin"), os.path.expanduser("~/.bun/bin")]
    return shutil.which(name, path=os.pathsep.join(extra)) or ""


def ffmpeg_path() -> str:
    exe = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    local = os.path.join(app_dir(), "ffmpeg", exe)
    if os.path.exists(local):
        return local
    if getattr(sys, "frozen", False):
        beside = os.path.join(os.path.dirname(sys.executable), exe)
        if os.path.exists(beside):
            return beside
    return _which("ffmpeg")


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


def _base_opts(proxy: str = "", cookiefile: str = "") -> dict:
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
    runtimes = js_runtimes()
    if runtimes:
        opts["js_runtimes"] = runtimes
    # If the solver scripts built into the app are ever out of date, fetch current ones.
    opts["remote_components"] = ["ejs:github"]
    if cookiefile:
        opts["cookiefile"] = cookiefile
    return opts


def _probe_here(url: str, proxy: str = "", cookies: Optional[dict] = None) -> dict:
    y = ytdlp()
    if not y:
        raise RuntimeError("Video support is not available")
    jar = cookie_file(cookies or {}, url)
    opts = _base_opts(proxy, jar)
    opts["skip_download"] = True
    youtube = _host_in(url, ("youtube.com", "youtu.be"))
    if youtube:
        # The quality list comes from YouTube's DASH formats; its HLS list adds a second or two
        # and nothing to pick from. Live streams have only HLS: asked again with it below.
        opts["extractor_args"] = {"youtube": {"skip": ["hls"]}}
    try:
        with y.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
        if youtube and (info.get("is_live") or not any(f.get("height") for f in info.get("formats") or [])):
            opts.pop("extractor_args", None)
            with y.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
    except Exception as exc:  # noqa: BLE001 - shown to the user in plain words
        raise RuntimeError(_friendly_video_error(str(exc).replace("ERROR: ", "").strip())) from None
    finally:
        if jar:
            try:
                os.remove(jar)
            except OSError:
                pass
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


def _run_here(item: DownloadItem, job, proxy: str = "") -> bool:
    """Download one video item in this process. ``job`` gives ``paused`` and ``cancelled`` events."""
    y = ytdlp()
    if not y:
        item.status = Status.ERROR
        item.error = "Video support is not available in this build"
        return False
    os.makedirs(item.folder, exist_ok=True)
    jar = cookie_file(item.cookies, item.url)
    opts = _base_opts(proxy, jar)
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
    expected = [0]      # the whole video's size, picture and sound together, once yt-dlp knows it
    started = time.monotonic()
    item.speed, item.eta = 0.0, -1

    def whole_size(info: dict) -> int:
        parts = info.get("requested_formats") or [info]
        secs = float(info.get("duration") or 0)
        sizes = [int(f.get("filesize") or f.get("filesize_approx")
                     or (float(f.get("tbr") or 0) * secs * 125)) for f in parts]   # tbr is kbit/s
        return sum(sizes) if all(sizes) else 0

    def hook(d: dict) -> None:
        if job.cancelled.is_set() or job.paused.is_set():
            raise _Stop()
        name = d.get("filename") or d.get("tmpfilename") or "x"
        if d.get("status") == "downloading":
            if not expected[0]:
                expected[0] = whole_size(d.get("info_dict") or {})
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            if total:
                totals[name] = int(total)
            done[name] = int(d.get("downloaded_bytes") or 0)
            item.downloaded = sum(done.values())
            # Picture and sound come one after the other: count both from the start, so the bar
            # only ever moves forward.
            t = max(expected[0], sum(totals.values()), item.downloaded)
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

    def fetch():
        with y.YoutubeDL(opts) as ydl:
            return ydl, ydl.extract_info(item.url, download=True)

    try:
        try:
            ydl, info = fetch()
        except Exception as exc:  # noqa: BLE001
            # The quality picked earlier may not be offered now (YouTube changes the list per
            # request): take the best the page does offer instead of stopping.
            if "requested format is not available" not in str(exc).lower():
                raise
            opts["format"] = "bv*+ba/b" if have_ff else "b/bv*"
            ydl, info = fetch()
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
        _drop(jar)
        return True
    except _Stop:
        _drop(jar)
        item.speed, item.eta, item.active_connections = 0.0, -1, 0
        if job.cancelled.is_set():
            item.status = Status.CANCELLED
            _remove_parts(item.folder, started)
        else:
            item.status = Status.PAUSED
        return False
    except Exception as exc:  # noqa: BLE001 - yt-dlp raises its own DownloadError and others
        _drop(jar)
        if isinstance(exc, getattr(y.utils, "DownloadError", ())) and "_Stop" in repr(exc):
            item.status = Status.CANCELLED if job.cancelled.is_set() else Status.PAUSED
            return False
        item.status = Status.ERROR
        msg = str(exc).replace("ERROR: ", "").strip()
        item.error = _friendly_video_error(msg)
        item.speed, item.eta, item.active_connections = 0.0, -1, 0
        return False


def _drop(path: str) -> None:
    if path:
        try:
            os.remove(path)
        except OSError:
            pass


def _remove_parts(folder: str, since: float) -> None:
    for p in glob.glob(os.path.join(folder, "*.part")) + glob.glob(os.path.join(folder, "*.ytdl")):
        try:
            if os.path.getmtime(p) >= time.time() - (time.monotonic() - since) - 5:
                os.remove(p)
        except OSError:
            pass


def _friendly_video_error(msg: str) -> str:
    low = msg.lower()
    if "confirm you" in low and "bot" in low:
        return ("YouTube asked to confirm you're not a bot. Sign in to YouTube in your browser, "
                "then send the video again from the DeskGet extension")
    if "javascript runtime" in low or "challenge" in low or "n function" in low:
        return "YouTube support isn't ready: in Settings, Video, press Get YouTube support"
    if "sign in" in low or "login" in low or "private" in low:
        return "The site needs you signed in to show this video"
    if "unsupported url" in low:
        return "This page has no video yt-dlp can read"
    if "requested format is not available" in low or "only images are available" in low:
        return ("The site offered no video to save. For YouTube: in Settings, Video, check that "
                "YouTube support is ready, then try again")
    if "ffmpeg" in low:
        return "This quality needs ffmpeg: get it in Settings, Video, or pick 720p or lower"
    if "http error 403" in low:
        return "The site refused the video (HTTP 403): update video support in Settings, Video"
    return msg[:300]


YTDLP_URL = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp"

# YouTube hides its video links behind JavaScript challenges. yt-dlp solves them with a JavaScript
# runtime; Deno is the one it recommends. DeskGet uses Deno or Node if the computer has one, and
# otherwise fetches Deno (about 40 MB) into its own folder the first time a YouTube video is asked for.
_DENO_BASE = "https://github.com/denoland/deno/releases/latest/download/"


def deno_url() -> str:
    import platform
    arm = platform.machine().lower() in ("arm64", "aarch64")
    if sys.platform == "win32":
        name = "deno-x86_64-pc-windows-msvc.zip"
    elif sys.platform == "darwin":
        name = "deno-aarch64-apple-darwin.zip" if arm else "deno-x86_64-apple-darwin.zip"
    else:
        name = "deno-aarch64-unknown-linux-gnu.zip" if arm else "deno-x86_64-unknown-linux-gnu.zip"
    return _DENO_BASE + name


def deno_path() -> str:
    exe = "deno.exe" if os.name == "nt" else "deno"
    local = os.path.join(app_dir(), "deno", exe)
    if os.path.exists(local):
        return local
    return _which("deno")


def js_runtimes() -> dict:
    """The JavaScript runtimes yt-dlp may use, best first. Empty when the computer has none."""
    out = {}
    d = deno_path()
    if d:
        out["deno"] = {"path": d}
    for name in ("node", "bun"):
        p = _which(name)
        if p:
            out[name] = {"path": p}
    return out


def needs_js_runtime(url: str) -> bool:
    return _host_in(url, ("youtube.com", "youtu.be")) and not js_runtimes()


def cookie_file(cookies: dict, url: str) -> str:
    """Write the browser's cookies for this site as a Netscape cookie file yt-dlp can read.

    The extension sends the cookies of the page the video is on, so a signed-in browser lets
    yt-dlp past "confirm you're not a bot" and age checks. The caller deletes the file."""
    import tempfile
    from urllib.parse import urlparse
    if not cookies:
        return ""
    host = (urlparse(url).hostname or "").lower()
    if host.startswith("www.") or host.startswith("m."):
        host = host.split(".", 1)[1]
    if host == "youtu.be":
        host = "youtube.com"
    expires = int(time.time()) + 86400
    lines = ["# Netscape HTTP Cookie File"]
    for k, v in cookies.items():
        k, v = str(k), str(v)
        if not k or any(c in k + v for c in "\t\r\n"):
            continue
        lines.append("\t".join(["." + host, "TRUE", "/", "TRUE", str(expires), k, v]))
    fd, path = tempfile.mkstemp(prefix="deskget-cookies-", suffix=".txt")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path
# ffmpeg is never fetched on its own: DeskGet asks first, then gets it from its own GitHub release.
FFMPEG_BASE = "https://github.com/ChromaDiv/deskget/releases/download/ffmpeg/"


def ffmpeg_url() -> str:
    """The ffmpeg zip for this computer (ffmpeg and ffprobe at its top), or "" where there is none."""
    import platform
    if os.name == "nt":
        return FFMPEG_BASE + "ffmpeg-windows-x64.zip"
    if sys.platform == "darwin":
        return FFMPEG_BASE + ("ffmpeg-macos-arm64.zip" if platform.machine() == "arm64" else "ffmpeg-macos-x64.zip")
    return ""


# ---------------------------------------------------------------- worker process
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROBE_TIMEOUT = 240           # seconds; fetching Deno on first use happens before this starts


def _worker_cmd(folder: str) -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "--video-worker", folder]
    return [sys.executable, os.path.join(ROOT, "run.py"), "--video-worker", folder]


def _spawn():
    import subprocess
    import tempfile
    folder = tempfile.mkdtemp(prefix="deskget-video-")
    err = open(os.path.join(folder, "err.txt"), "w", encoding="utf-8")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    proc = subprocess.Popen(_worker_cmd(folder), stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=err, creationflags=flags)
    return folder, proc, err


_spare = None             # (folder, proc, err): a worker started ahead, waiting for a job
_spare_lock = threading.Lock()
_spare_wanted = False


def warm() -> None:
    """Keep one worker started and waiting, so the next video check or download starts at once.
    Called by the windowed app; tests and the server mode start workers only when needed."""
    global _spare, _spare_wanted
    _spare_wanted = True
    with _spare_lock:
        if _spare and _spare[1].poll() is None:
            return
        try:
            _spare = _spawn()
        except OSError:
            _spare = None


def _take_spare():
    global _spare
    with _spare_lock:
        s, _spare = _spare, None
    if s and s[1].poll() is None:
        return s
    if s:
        _discard(s)
    return None


def _discard(s) -> None:
    folder, proc, err = s
    if proc.poll() is None:
        open(os.path.join(folder, "quit"), "w").close()
        try:
            proc.wait(3)
        except Exception:  # noqa: BLE001
            proc.kill()
    try:
        err.close()
    except OSError:
        pass
    shutil.rmtree(folder, ignore_errors=True)


def stop_spare() -> None:
    global _spare_wanted
    _spare_wanted = False
    s = _take_spare()
    if s:
        _discard(s)


class _Worker:
    """One yt-dlp job in its own process. Talks through files in a private temp folder, which
    works the same in a windowed app, where there may be no usable stdout."""

    def __init__(self, request: dict):
        import json
        spare = _take_spare()
        self.dir, self.proc, self.err = spare if spare else _spawn()
        tmp = os.path.join(self.dir, "request.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(request, f)
        os.replace(tmp, os.path.join(self.dir, "request.json"))   # whole, or not there at all
        self.out = os.path.join(self.dir, "out.jsonl")
        self._pos = 0
        self._buf = ""
        if _spare_wanted:
            threading.Thread(target=warm, daemon=True, name="deskget-video-spare").start()

    def lines(self):
        import json
        try:
            with open(self.out, encoding="utf-8") as f:
                f.seek(self._pos)
                chunk = f.read()
                self._pos = f.tell()
        except OSError:
            return []
        self._buf += chunk
        *done, self._buf = self._buf.split("\n")
        out = []
        for line in done:
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
        return out

    def stop(self) -> None:
        open(os.path.join(self.dir, "stop"), "w").close()

    def error_text(self) -> str:
        try:
            self.err.flush()
            with open(os.path.join(self.dir, "err.txt"), encoding="utf-8", errors="replace") as f:
                tail = f.read()[-400:].strip().splitlines()
            return tail[-1] if tail else ""
        except OSError:
            return ""

    def close(self) -> None:
        if self.proc.poll() is None:
            self.proc.kill()
            try:
                self.proc.wait(5)
            except Exception:  # noqa: BLE001
                pass
        try:
            self.err.close()
        except OSError:
            pass
        shutil.rmtree(self.dir, ignore_errors=True)


def probe(url: str, proxy: str = "", cookies: Optional[dict] = None) -> dict:
    """Title, picture, length and qualities of a video page, read by yt-dlp in a worker."""
    w = _Worker({"op": "probe", "url": url, "proxy": proxy, "cookies": cookies or {}})
    try:
        deadline = time.monotonic() + PROBE_TIMEOUT
        while True:
            for msg in w.lines():
                if "result" in msg:
                    return msg["result"]
                if "error" in msg:
                    raise RuntimeError(msg["error"])
            if w.proc.poll() is not None:
                for msg in w.lines():
                    if "result" in msg:
                        return msg["result"]
                    if "error" in msg:
                        raise RuntimeError(msg["error"])
                raise RuntimeError("Video support stopped unexpectedly" + (f": {w.error_text()}" if w.error_text() else ""))
            if time.monotonic() > deadline:
                raise RuntimeError("The site took too long to answer. Try again.")
            time.sleep(0.15)
    finally:
        w.close()


def run(item: DownloadItem, job, proxy: str = "") -> bool:
    """Download one video item through a worker, mirroring its progress onto ``item``."""
    w = _Worker({"op": "run", "proxy": proxy, "item": {
        "url": item.url, "folder": item.folder, "filename": item.filename,
        "video_format": item.video_format, "cookies": item.cookies, "headers": item.headers}})
    started = time.monotonic()
    stop_sent = 0.0
    item.speed, item.eta = 0.0, -1
    try:
        while True:
            final = None
            for msg in w.lines():
                if "progress" in msg:
                    p = msg["progress"]
                    item.downloaded, item.size = p["downloaded"], p["size"]
                    item.speed, item.eta = p["speed"], p["eta"]
                    item.active_connections = p["connections"]
                    if p.get("filename"):
                        item.filename = p["filename"]
                    job.manager._changed(item)
                elif "final" in msg:
                    final = msg["final"]
            if final is None and w.proc.poll() is not None:
                final = next((m["final"] for m in w.lines() if "final" in m), None)
                if final is None:
                    final = {"status": "error", "error": "Video support stopped unexpectedly"
                             + (f": {w.error_text()}" if w.error_text() else "")}
            if final is not None:
                break
            if (job.cancelled.is_set() or job.paused.is_set()) and not stop_sent:
                w.stop()
                stop_sent = time.monotonic()
            if stop_sent and time.monotonic() - stop_sent > 10:
                final = {"status": "stopped"}      # it didn't stop by itself: close() ends it
                break
            time.sleep(0.2)
    finally:
        w.close()
    item.speed, item.eta, item.active_connections = 0.0, -1, 0
    st = final.get("status")
    if st == "completed":
        if final.get("filename"):
            item.filename = final["filename"]
        if final.get("size", -1) >= 0:
            item.size = item.downloaded = final["size"]
        item.status = Status.COMPLETED
        item.completed_at = time.time()
        item.error = ""
        return True
    if st == "stopped" or job.cancelled.is_set() or job.paused.is_set():
        if job.cancelled.is_set():
            item.status = Status.CANCELLED
            _remove_parts(item.folder, started)
        else:
            item.status = Status.PAUSED
        return False
    item.status = Status.ERROR
    item.error = final.get("error") or "The video could not be saved"
    return False
