"""DeskGet browser helper: the Chrome/Edge native-messaging host.

Standalone (no imports from the app package) so it builds as its own small program,
deskget-host, next to DeskGet. Chrome talks to it over stdio: a 4-byte little-endian length,
then UTF-8 JSON.

Messages it understands:

    {"type": "ping"}                      -> {"status": "ok", "running": bool, "version": "..."}
    {"type": "config"}                    -> {"status": "ok", "config": {...browser settings...}}
    {"url": ..., "filename": ..., ...}    -> hand a download to DeskGet

A download goes straight to the running app over its local API (the app then shows its
confirm dialog). When DeskGet is not running, the job is written to the inbox folder and the
app is started; it picks the job up on launch. The reply says whether the job was delivered,
so the extension only cancels the browser's own download when DeskGet really has it.
"""
from __future__ import annotations

import json
import os
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid

VERSION = "2.1.2"
IS_WIN = os.name == "nt"
IS_MAC = sys.platform == "darwin"


def home() -> str:
    # Same folder the app uses (kept from v1 so existing installs carry on).
    path = os.environ.get("DESKDM_HOME") or os.path.join(os.path.expanduser("~"), ".desk-dm")
    os.makedirs(path, exist_ok=True)
    return path


def inbox_dir() -> str:
    path = os.path.join(home(), "inbox")
    os.makedirs(path, exist_ok=True)
    return path


def log(msg: str) -> None:
    try:
        path = os.path.join(home(), "browser-helper.log")
        if os.path.exists(path) and os.path.getsize(path) > 256 * 1024:
            os.replace(path, path + ".old")
        with open(path, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except OSError:
        pass


# -- the running app ------------------------------------------------------------------------

def instance() -> dict | None:
    try:
        with open(os.path.join(home(), "instance.json"), encoding="utf-8") as f:
            info = json.load(f)
        return info if info.get("port") and info.get("token") else None
    except (OSError, ValueError):
        return None


def call(info: dict, path: str, payload: dict | None = None, timeout: float = 4) -> dict | None:
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(
        f"http://127.0.0.1:{int(info['port'])}{path}", data=data,
        method="GET" if payload is None else "POST",
        headers={"X-DDM-Token": str(info["token"]), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read() or b"{}")
    except Exception as exc:  # noqa: BLE001 - an unreachable app is an ordinary answer
        log(f"call {path} failed: {exc}")
        return None


def running() -> dict | None:
    info = instance()
    # Patient: a busy DeskGet that answers late must not be taken for a closed one.
    if info and call(info, "/api/ping", timeout=6) is not None:
        return info
    return None


def find_app() -> list[str] | None:
    """The command that starts DeskGet, looked for next to this helper."""
    here = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__))
    if IS_MAC:
        # Inside DeskGet.app/Contents/MacOS/ (or Resources/): open the bundle.
        p = here
        for _ in range(4):
            if p.endswith(".app"):
                return ["open", "-g", p]
            p = os.path.dirname(p)
        return ["open", "-g", "-a", "DeskGet"]
    for name in ("DeskGet.exe", "DeskDownloadManager.exe", "deskget"):
        for folder in (here, os.path.dirname(here)):
            exe = os.path.join(folder, name)
            if os.path.isfile(exe):
                return [exe]
    return None


def launch() -> bool:
    cmd = find_app()
    if not cmd:
        return False
    try:
        if cmd[0] == "open":
            # macOS `open` returns at once, with a failure code when there is no such app;
            # only a real start counts, or the browser would drop its own download for nothing.
            done = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                  stdin=subprocess.DEVNULL, timeout=15)
            if done.returncode != 0:
                log(f"launch failed: {' '.join(cmd)} exited {done.returncode}")
                return False
            return True
        kwargs: dict = {}
        if IS_WIN:
            kwargs["creationflags"] = 0x08000000 | 0x00000008  # no window, detached
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         stdin=subprocess.DEVNULL, close_fds=True, **kwargs)
        return True
    except (OSError, subprocess.TimeoutExpired) as exc:
        log(f"launch failed: {exc}")
        return False


# -- messages -------------------------------------------------------------------------------

BROWSER_KEYS = ("browser_types", "browser_min_size_kb", "skip_sites")


def config() -> dict:
    out = {"browser_types": "", "browser_min_size_kb": 0, "skip_sites": ""}
    try:
        with open(os.path.join(home(), "settings.json"), encoding="utf-8") as f:
            data = json.load(f)
        for k in BROWSER_KEYS:
            if k in data:
                out[k] = data[k]
    except (OSError, ValueError):
        pass
    return out


def job_from(msg: dict) -> dict:
    cookies = msg.get("cookies") if isinstance(msg.get("cookies"), dict) else {}
    return {
        "id": uuid.uuid4().hex[:12],
        "url": msg["url"],
        "filename": str(msg.get("filename") or msg.get("title") or "")[:300],
        "filesize": msg.get("filesize"),
        "referrer": str(msg.get("referrer") or ""),
        "userAgent": str(msg.get("userAgent") or ""),
        "source": str(msg.get("source") or "browser"),
        "kind": str(msg.get("kind") or ""),
        "title": str(msg.get("title") or ""),
        "page_url": str(msg.get("page_url") or msg.get("pageUrl") or ""),
        "direct_url": str(msg.get("direct_url") or msg.get("directUrl") or ""),
        "needs_yt_dlp": bool(msg.get("needs_yt_dlp")),
        "is_stream": bool(msg.get("is_stream")),
        "duration": msg.get("duration"),
        "cookies": {str(k)[:200]: str(v)[:4096] for k, v in list(cookies.items())[:80]},
        "quality": str(msg.get("quality") or "")[:10],
    }


def probe(msg: dict) -> dict:
    """The qualities of a video page, for the menu on the video's Download button."""
    url = msg.get("url")
    if not isinstance(url, str) or not url.startswith(("http://", "https://")) or len(url) > 16384:
        return {"status": "error", "message": "That is not a video link"}
    info = running()
    if not info and msg.get("ahead"):
        return {"status": "error", "message": "DeskGet is not running"}   # never start it for that
    if not info:
        if not launch():
            return {"status": "error", "message": "DeskGet is not running and could not be started"}
        for _ in range(60):                     # give a starting DeskGet up to half a minute
            time.sleep(0.5)
            info = running()
            if info:
                break
        if not info:
            return {"status": "error", "message": "DeskGet did not start in time"}
    cookies = msg.get("cookies") if isinstance(msg.get("cookies"), dict) else {}
    body = json.dumps({"url": url, "cookies": {str(k)[:200]: str(v)[:4096] for k, v in list(cookies.items())[:80]}}).encode()
    req = urllib.request.Request(
        f"http://127.0.0.1:{int(info['port'])}/api/probe", data=body, method="POST",
        headers={"X-DDM-Token": str(info["token"]), "Content-Type": "application/json"})
    try:
        # Long: the first YouTube check may also fetch DeskGet's YouTube helper.
        with urllib.request.urlopen(req, timeout=180) as r:
            return {"status": "ok", "probe": json.loads(r.read() or b"{}")}
    except urllib.error.HTTPError as exc:
        try:
            message = json.loads(exc.read() or b"{}").get("error") or str(exc)
        except ValueError:
            message = str(exc)
        return {"status": "error", "message": message}
    except Exception as exc:  # noqa: BLE001
        log(f"probe failed: {exc}")
        return {"status": "error", "message": "DeskGet did not answer"}


def handle(msg: dict) -> dict:
    if not isinstance(msg, dict):
        return {"status": "error", "message": "bad message"}
    kind = msg.get("type")
    if kind == "ping":
        return {"status": "ok", "running": running() is not None, "version": VERSION}
    if kind == "config":
        return {"status": "ok", "config": config()}
    if kind == "probe":
        return probe(msg)
    url = msg.get("url")
    if not isinstance(url, str) or not url.startswith(("http://", "https://")) or len(url) > 16384:
        return {"status": "error", "message": "That is not a download link"}
    job = job_from(msg)
    info = running()
    if info:
        res = call(info, "/api/external", job, timeout=15)
        if res is not None and res.get("status") == "ok":
            log(f"sent to app: {url[:200]}")
            return {"status": "ok", "delivered": "app"}
    # Not running (or it did not answer): leave the job for it, then start it.
    with open(os.path.join(inbox_dir(), f"{job['id']}.json"), "w", encoding="utf-8") as f:
        json.dump(job, f)
    if launch():
        log(f"queued and started DeskGet: {url[:200]}")
        return {"status": "ok", "delivered": "inbox", "launched": True}
    log(f"DeskGet not found; left in inbox: {url[:200]}")
    return {"status": "error", "message": "DeskGet is not running and could not be started"}


# -- native messaging framing ---------------------------------------------------------------

def read_message(stream) -> dict | None:
    raw_len = stream.read(4)
    if len(raw_len) < 4:
        return None
    length = struct.unpack("<I", raw_len)[0]
    if length <= 0 or length > 4 * 1024 * 1024:
        raise ValueError(f"bad message length: {length}")
    raw = stream.read(length)
    if len(raw) < length:
        return None
    return json.loads(raw.decode("utf-8"))


def write_message(stream, msg: dict) -> None:
    raw = json.dumps(msg).encode("utf-8")
    stream.write(struct.pack("<I", len(raw)))
    stream.write(raw)
    stream.flush()


def main() -> int:
    inp, out = sys.stdin.buffer, sys.stdout.buffer
    while True:
        try:
            msg = read_message(inp)
        except Exception as exc:  # noqa: BLE001
            log(f"read error: {exc}")
            break
        if msg is None:
            break
        try:
            reply = handle(msg)
        except Exception as exc:  # noqa: BLE001 - the helper must always answer
            reply = {"status": "error", "message": str(exc)[:300]}
        try:
            write_message(out, reply)
        except Exception as exc:  # noqa: BLE001
            log(f"write error: {exc}")
            break
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
