"""The yt-dlp worker process: ``DeskGet --video-worker <folder>``.

The app writes ``request.json`` into the folder and reads JSON lines back from ``out.jsonl``.
A file named ``stop`` in the folder asks a download to stop (pause or cancel). Keeping yt-dlp out
of the app's own process keeps the window responsive however long yt-dlp works.
"""
from __future__ import annotations

import json
import os
import threading
import time


IDLE_LIMIT = 30 * 60   # a spare worker nobody used in half an hour leaves


def _orphaned(parent: int) -> bool:
    """The app that started this worker has quit or crashed (the worker was handed to another parent)."""
    return os.getppid() != parent


def main(folder: str) -> int:
    from . import video
    from .models import DownloadItem

    # Load yt-dlp first, then wait for the job: the app keeps one worker started ahead like this,
    # so a quality check begins at once instead of after the seconds a cold start takes.
    parent = os.getppid()
    video.ytdlp()
    req_path = os.path.join(folder, "request.json")
    started = time.monotonic()
    while not os.path.exists(req_path):
        if time.monotonic() - started > IDLE_LIMIT or os.path.exists(os.path.join(folder, "quit")) or _orphaned(parent):
            return 0
        time.sleep(0.03)
    with open(req_path, encoding="utf-8") as f:
        req = json.load(f)
    out = open(os.path.join(folder, "out.jsonl"), "a", encoding="utf-8")

    def write(msg: dict) -> None:
        out.write(json.dumps(msg) + "\n")
        out.flush()

    if req.get("op") == "probe":
        try:
            write({"result": video._probe_here(req["url"], req.get("proxy", ""), req.get("cookies") or {})})
        except Exception as exc:  # noqa: BLE001 - goes back to the app as plain words
            write({"error": str(exc) or type(exc).__name__})
        return 0

    d = req["item"]
    item = DownloadItem(url=d["url"], folder=d["folder"], filename=d.get("filename") or "",
                        cookies=d.get("cookies") or {}, headers=d.get("headers") or {}, kind="video")
    item.video_format = d.get("video_format") or ""

    class Manager:
        last = 0.0

        def _changed(self, it):
            now = time.monotonic()
            if now - self.last < 0.25:
                return
            self.last = now
            write({"progress": {"downloaded": it.downloaded, "size": it.size, "speed": it.speed,
                                "eta": it.eta, "connections": it.active_connections,
                                "filename": it.filename}})

    class Job:
        paused = threading.Event()
        cancelled = threading.Event()
        manager = Manager()

    def watch_stop() -> None:
        stop = os.path.join(folder, "stop")
        while not Job.paused.is_set():
            if os.path.exists(stop) or _orphaned(parent):  # the app is gone: pause rather than download unseen
                Job.paused.set()
            time.sleep(0.2)

    threading.Thread(target=watch_stop, daemon=True).start()
    try:
        ok = video._run_here(item, Job, req.get("proxy", ""))
    except Exception as exc:  # noqa: BLE001
        write({"final": {"status": "error", "error": str(exc)[:300]}})
        return 0
    if ok:
        write({"final": {"status": "completed", "filename": item.filename, "size": item.size}})
    elif Job.paused.is_set():
        write({"final": {"status": "stopped"}})
    else:
        write({"final": {"status": "error", "error": item.error}})
    Job.paused.set()
    return 0
