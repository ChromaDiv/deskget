"""The app's core: settings, the download list, the change feed for the interface, the browser
inbox, the clipboard, notifications and the tools (ffmpeg, yt-dlp) the app can fetch for itself.

Nothing here draws anything. ``server.py`` exposes it to the interface over local HTTP.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
import zipfile
from collections import deque
from typing import Any, Callable, Optional
from urllib.parse import unquote, urlparse

from . import __version__, grabber, system, video
from .engine import Downloader, FatalHTTPError, ThrottledError, make_session, probe
from .manager import DownloadManager, Queue
from .models import ACTIVE, CATEGORIES, DownloadItem, Status, category_for
from .store import ListStore, Settings, app_dir, import_v1_history

URL_RE = re.compile(r"^https?://[^\s<>\"]+$", re.I)


class App:
    def __init__(self, home: Optional[str] = None):
        if home:
            os.environ["DESKDM_HOME"] = home
        self.home = app_dir()
        self.inbox = os.path.join(self.home, "inbox")
        os.makedirs(self.inbox, exist_ok=True)
        self.settings = Settings.load(os.path.join(self.home, "settings.json"))
        self.list_store = ListStore(os.path.join(self.home, "downloads.json"))
        self._lock = threading.RLock()
        self._versions: dict[str, int] = {}
        self._seq = 0
        self._events: deque[tuple[int, dict]] = deque(maxlen=200)
        self._event_seq = 0
        self._removed: deque[tuple[int, str]] = deque(maxlen=2000)
        self._save_due = 0.0
        self._speed_history: deque[int] = deque([0] * 90, maxlen=90)
        self._stop = threading.Event()
        self._last_clip = ""
        self._clip_seq = -2
        self._keep_awake = system.KeepAwake()
        self.tools: dict[str, dict] = {}
        self._probes: dict[str, tuple] = {}     # video url -> (when, what yt-dlp said), 5 min
        self._probing: dict[str, threading.Event] = {}   # video url -> done, while one runs
        self._pending: dict[str, dict] = {}     # browser links waiting for the user to answer
        self.on_popup = None                    # desktop shell: open a "new download" or progress window
        self.on_show_window: Optional[Callable[[], None]] = None
        self.on_quit: Optional[Callable[[], None]] = None
        self.on_notify: Optional[Callable[[str, str], None]] = None
        self.window_visible = True
        self.manager = DownloadManager(
            self.settings, on_change=self._item_changed, on_finished=self._item_finished,
            on_all_done=self._all_done, video_runner=self._run_video)
        items, queues = self.list_store.load()
        known = {i.id for i in items}
        items += [i for i in import_v1_history(os.path.join(self.home, "history.db")) if i.id not in known]
        self.manager.restore(items, [Queue.from_dict(q) for q in queues])
        for it in self.manager.items:
            self._bump(it.id)

    # -- lifecycle -----------------------------------------------------------------------------
    def start(self) -> None:
        self.manager.start()
        threading.Thread(target=self._loop, daemon=True, name="deskget-core").start()

    def shutdown(self) -> None:
        video.stop_spare()
        self._stop.set()
        self.manager.stop()
        self._keep_awake.set(False)
        self.save(force=True)

    def _loop(self) -> None:
        last_sample = 0.0
        while not self._stop.wait(0.5):
            try:
                now = time.monotonic()
                if now - last_sample >= 1.0:
                    last_sample = now
                    self._speed_history.append(int(self.manager.total_speed()))
                    self._keep_awake.set(any(i.status in ACTIVE for i in self.manager.items))
                self._poll_inbox()
                if self.settings["clipboard_monitoring"]:
                    self._poll_clipboard()
                if self._save_due and now >= self._save_due:
                    self.save(force=True)
            except Exception:  # noqa: BLE001 - the core loop must keep going
                pass

    # -- change feed -----------------------------------------------------------------------------
    def _bump(self, item_id: str) -> None:
        with self._lock:
            self._seq += 1
            self._versions[item_id] = self._seq

    def _item_changed(self, item: DownloadItem) -> None:
        self._bump(item.id)
        self._schedule_save(2.0)

    def _schedule_save(self, delay: float) -> None:
        due = time.monotonic() + delay
        if not self._save_due or due < self._save_due:
            self._save_due = due

    def save(self, force: bool = False) -> None:
        self._save_due = 0.0
        self.list_store.save(list(self.manager.items), [q.to_dict() for q in self.manager.queues])

    def emit(self, kind: str, **data: Any) -> None:
        with self._lock:
            self._event_seq += 1
            self._events.append((self._event_seq, {"type": kind, **data}))
            self._seq += 1

    def changes_since(self, seq: int, event_seq: int) -> dict:
        """Everything the interface has not seen: changed items, removals, events and stats."""
        with self._lock:
            ids = [i for i, v in self._versions.items() if v > seq]
            removed = [i for s, i in self._removed if s > seq]
            events = [e for s, e in self._events if s > event_seq]
            cur, ev = self._seq, self._event_seq
        items = []
        for i in ids:
            it = self.manager.get(i)
            if it is not None:
                items.append(it.to_view())
        return {"seq": cur, "event_seq": ev, "items": items, "removed": removed,
                "events": events, "stats": self.stats(), "queues": self.queue_views()}

    def stats(self) -> dict:
        items = self.manager.items
        counts = {"all": len(items), "active": 0, "queued": 0, "completed": 0, "unfinished": 0,
                  "failed": 0}
        cats = {c: 0 for c in CATEGORIES}
        for i in items:
            if i.status in ACTIVE:
                counts["active"] += 1
            if i.status == Status.QUEUED:
                counts["queued"] += 1
            if i.status == Status.COMPLETED:
                counts["completed"] += 1
            else:
                counts["unfinished"] += 1
            if i.status == Status.ERROR:
                counts["failed"] += 1
            cats[i.category if i.category in cats else "Other"] += 1
        free = -1
        try:
            folder = self.settings["default_folder"]
            probe_dir = folder if os.path.exists(folder) else os.path.expanduser("~")
            free = shutil.disk_usage(probe_dir).free
        except OSError:
            pass
        return {"speed": int(self.manager.total_speed()), "history": list(self._speed_history),
                "counts": counts, "categories": cats, "after_all": self.manager.after_all,
                "limiter": bool(self.settings["speed_limiter_on"]),
                "limit": int(self.settings["global_speed_limit"]), "disk_free": free,
                "tools": self.tools}

    def queue_views(self) -> list[dict]:
        out = []
        for q in self.manager.queues:
            d = q.to_dict()
            d["count"] = sum(1 for i in self.manager.items if i.queue == q.id and i.status != Status.COMPLETED)
            out.append(d)
        return out

    def full_state(self) -> dict:
        with self._lock:
            seq, ev = self._seq, self._event_seq
        return {
            "seq": seq, "event_seq": ev, "version": __version__,
            "items": [i.to_view() for i in self.manager.items],
            "queues": self.queue_views(), "stats": self.stats(),
            "settings": self.public_settings(), "categories": CATEGORIES,
            "env": self.environment(), "offers": list(self._pending.values()),
            "popups": bool(self.on_popup),
        }

    def offer_done(self, offer_id: str) -> None:
        self._pending.pop(offer_id, None)

    def environment(self) -> dict:
        return {"platform": system.sys.platform, "video": bool(video.ytdlp()),
                "ytdlp": video.ytdlp_version(), "ffmpeg": bool(video.ffmpeg_path()), "jsrt": next(iter(video.js_runtimes()), ""),
                "home": self.home, "inbox": self.inbox, "version": __version__,
                "host_installed": _host_installed(),
                "extension_dir": os.path.join(self.home, "browser-extension")}

    def public_settings(self) -> dict:
        d = dict(self.settings.data)
        return d

    # -- items -----------------------------------------------------------------------------------
    def _item(self, item_id: str) -> DownloadItem:
        it = self.manager.get(item_id)
        if it is None:
            raise KeyError("That download is not in the list any more")
        return it

    def probe_url(self, url: str, headers: Optional[dict] = None, username: str = "",
                  password: str = "", cookies: Optional[dict] = None) -> dict:
        url = (url or "").strip()
        if not URL_RE.match(url):
            raise ValueError("Enter a link that starts with http:// or https://")
        if video.is_video_page(url) or video.is_stream_url(url):
            if video.ytdlp():
                # The browser's quality menu and then the New download window ask about the same
                # video within moments: answer the second from the first.
                # One that is already running (the extension checks ahead while the video plays)
                # is waited for, not started again.
                with self._lock:
                    hit = self._probes.get(url)
                    if hit and time.monotonic() - hit[0] < 300:
                        return dict(hit[1])
                    running = self._probing.get(url)
                    if running is None:
                        self._probing[url] = threading.Event()
                if running is not None:
                    running.wait(240)
                    hit = self._probes.get(url)
                    if hit:
                        return dict(hit[1])
                    return self.probe_url(url, headers, username, password, cookies)   # it failed: try ourselves
                try:
                    self.ensure_js_runtime(url)
                    info = video.probe(url, proxy=str(self.settings["proxy"] or ""), cookies=cookies)
                    info["kind"] = "video"
                    info["folder"] = self.settings.folder_for("Video")
                    with self._lock:
                        self._probes[url] = (time.monotonic(), dict(info))
                        while len(self._probes) > 20:
                            self._probes.pop(next(iter(self._probes)))
                    return info
                finally:
                    with self._lock:
                        done = self._probing.pop(url, None)
                    if done:
                        done.set()
        with make_session(str(self.settings["user_agent"] or ""), headers, None,
                          str(self.settings["proxy"] or ""), username, password, pool=1) as s:
            try:
                pr = probe(s, url)
            except FatalHTTPError as exc:
                if exc.code == 401:
                    return {"kind": "file", "needs_auth": True, "error": str(exc), "url": url,
                            "filename": _name_from_url(url), "size": -1}
                raise
            except ThrottledError:
                return {"kind": "file", "url": url, "filename": _name_from_url(url), "size": -1,
                        "resumable": False, "category": category_for(_name_from_url(url)),
                        "folder": self.settings.folder_for(category_for(_name_from_url(url)))}
        cat = category_for(pr.filename, pr.mime)
        is_page = pr.mime in ("text/html", "application/xhtml+xml")
        return {"kind": "file", "url": url, "final_url": pr.url, "filename": pr.filename,
                "size": pr.size, "resumable": pr.supports_ranges, "mime": pr.mime,
                "category": cat, "folder": self.settings.folder_for(cat), "is_page": is_page,
                "duplicate": self._duplicate(url)}

    def _duplicate(self, url: str) -> Optional[dict]:
        for it in self.manager.items:
            if it.url == url:
                return {"id": it.id, "status": it.status.value, "filename": it.filename}
        return None

    def add(self, data: dict) -> list[str]:
        urls = data.get("urls") or [data.get("url", "")]
        urls = [u.strip() for u in urls if isinstance(u, str) and u.strip()]
        if not urls:
            raise ValueError("Enter a link that starts with http:// or https://")
        bad = [u for u in urls if not URL_RE.match(u)]
        if bad:
            raise ValueError(f"Not a download link: {bad[0][:80]}")
        start = data.get("start", "now")            # now | later | paused
        queue = str(data.get("queue") or ("main" if start == "later" else ""))
        ids = []
        single = len(urls) == 1
        for url in urls:
            kind = data.get("kind") or ("video" if (video.is_video_page(url) and video.ytdlp()) else "file")
            filename = (data.get("filename") or "").strip() if single else ""
            category = data.get("category") or category_for(filename or _name_from_url(url))
            if kind == "video":
                category = "Video" if data.get("quality") != "audio" else "Music"
            folder = (data.get("folder") or "").strip() if single or data.get("folder_fixed") else ""
            folder = folder or self.settings.folder_for(category)
            item = DownloadItem(
                url=url, filename=filename, folder=folder, category=category, queue=queue,
                connections=int(data.get("connections") or self.settings["max_connections"]),
                speed_limit=int(data.get("speed_limit") or 0),
                checksum=(data.get("checksum") or "").strip() if single else "",
                username=data.get("username") or "", password=data.get("password") or "",
                headers=dict(data.get("headers") or {}), cookies=dict(data.get("cookies") or {}),
                page_url=data.get("referer") or "", kind=kind)
            if item.page_url and "Referer" not in item.headers:
                item.headers["Referer"] = item.page_url
            if kind == "video":
                # get_ffmpeg: you asked for ffmpeg and it is still downloading; the video waits for it.
                will_have_ff = bool(video.ffmpeg_path()) or (
                    bool(data.get("get_ffmpeg")) and self.tools.get("ffmpeg", {}).get("state") in ("downloading", "done"))
                item.video_format = video.format_selector(
                    str(data.get("quality") or self.settings["video_quality"]), will_have_ff)
                item.connections = 8
            self.manager.add(item, start=start != "paused")
            ids.append(item.id)
        self.save(force=True)
        return ids

    def action(self, ids: list[str], action: str, arg: Any = None) -> None:
        m = self.manager
        for item_id in ids:
            it = m.get(item_id)
            if it is None:
                continue
            if action == "pause":
                m.pause(it)
            elif action == "resume":
                m.resume(it)
            elif action in ("delete", "delete_file"):
                m.remove(it, delete_file=action == "delete_file")
                with self._lock:
                    self._seq += 1
                    self._removed.append((self._seq, it.id))
                    self._versions.pop(it.id, None)
                continue
            elif action == "redownload":
                m.redownload(it)
            elif action in ("up", "down", "top", "bottom"):
                m.move(it, action)
            elif action == "queue":
                m.set_queue(it, str(arg or ""))
            elif action == "speed_limit":
                m.set_speed_limit(it, int(arg or 0))
            elif action == "connections":
                m.set_connections(it, int(arg or 16))
            self._bump(it.id)
        self.save(force=True)

    def update_item(self, item_id: str, data: dict) -> None:
        it = self._item(item_id)
        if "url" in data and data["url"] and data["url"] != it.url:
            if not URL_RE.match(data["url"]):
                raise ValueError("Enter a link that starts with http:// or https://")
            self.manager.refresh_url(it, data["url"].strip())
        if "speed_limit" in data:
            self.manager.set_speed_limit(it, int(data["speed_limit"] or 0))
        if "connections" in data:
            self.manager.set_connections(it, int(data["connections"] or 16))
        if "checksum" in data:
            it.checksum = str(data["checksum"] or "").strip()
        if "username" in data:
            it.username = str(data["username"] or "")
            if data.get("password") is not None:
                it.password = str(data["password"])
        if "filename" in data and it.status != Status.COMPLETED and not self.manager.is_running(it):
            name = str(data["filename"] or "").strip()
            if name:
                from .utils import sanitize_filename
                new = sanitize_filename(name)
                if new != it.filename:
                    old_part, old_state = it.part_path, it.state_path
                    it.filename = new
                    for a, b in ((old_part, it.part_path), (old_state, it.state_path)):
                        if os.path.exists(a):
                            os.replace(a, b)
        self._bump(it.id)
        self.save(force=True)

    def open_item(self, item_id: str, what: str) -> bool:
        it = self._item(item_id)
        if what == "file":
            return system.open_file(it.dest_path)
        path = it.dest_path if os.path.exists(it.dest_path) else it.folder
        return system.show_in_folder(path)

    def clear(self, which: str) -> int:
        """Remove finished entries from the list (files stay on disk)."""
        drop = [i for i in self.manager.items
                if (which == "completed" and i.status == Status.COMPLETED)
                or (which == "failed" and i.status in (Status.ERROR, Status.CANCELLED))]
        self.action([i.id for i in drop], "delete")
        return len(drop)

    # -- settings and queues ---------------------------------------------------------------------
    def save_settings(self, values: dict) -> dict:
        before = self.settings["start_with_system"]
        self.settings.update(values)
        if "category_folders" in values and isinstance(values["category_folders"], dict):
            self.settings["category_folders"] = {k: str(v) for k, v in values["category_folders"].items()
                                                 if k in CATEGORIES and v}
        self.settings.save()
        if self.settings["start_with_system"] != before:
            system.set_start_with_system(bool(self.settings["start_with_system"]))
        self.manager.apply_settings()
        self.emit("settings", settings=self.public_settings())
        return self.public_settings()

    def queue_action(self, data: dict) -> None:
        act = data.get("action")
        qid = str(data.get("id") or "")
        if act == "save":
            self.manager.save_queue(data.get("queue") or {})
        elif act == "delete":
            self.manager.delete_queue(qid)
        elif act == "start":
            self.manager.start_queue(qid)
        elif act == "stop":
            self.manager.stop_queue(qid)
        for it in self.manager.items:
            if it.queue == qid:
                self._bump(it.id)
        self.save(force=True)
        self.emit("queues")

    def set_after_all(self, action: str) -> None:
        if action not in ("nothing", "quit", "sleep", "shutdown"):
            raise ValueError("Unknown action")
        self.manager.after_all = action
        if action != "nothing":
            self.manager._had_work = any(i.status in ACTIVE or i.status == Status.QUEUED
                                         for i in self.manager.items)
        self.emit("after_all", action=action)

    # -- endings ---------------------------------------------------------------------------------
    def _item_finished(self, item: DownloadItem, ok: bool) -> None:
        self._bump(item.id)
        self.save(force=True)
        if item.status == Status.COMPLETED:
            self.emit("completed", id=item.id, filename=item.filename, path=item.dest_path,
                      size=item.size)
            self._notify("Download complete", item.filename)
        elif item.status == Status.ERROR:
            self.emit("failed", id=item.id, filename=item.filename, error=item.error)
            self._notify("Download stopped", f"{item.filename}: {item.error}")

    def _notify(self, title: str, body: str) -> None:
        if not self.settings["notify"]:
            return
        if self.on_notify and not self.window_visible:
            try:
                self.on_notify(title, body)
            except Exception:  # noqa: BLE001
                pass

    def _all_done(self, action: str) -> None:
        self.emit("all_done", action=action)
        if action == "quit":
            threading.Timer(3.0, self._quit).start()
        elif action in ("sleep", "shutdown"):
            self.save(force=True)
            delay = 30.0 if action == "sleep" else 0.0   # Windows itself gives shutdown 60 s
            threading.Timer(delay, lambda: system.power_action(action)).start()

    def _quit(self) -> None:
        if self.on_quit:
            self.on_quit()

    def cancel_power(self) -> None:
        system.cancel_shutdown()
        self.emit("power_cancelled")

    # -- video -----------------------------------------------------------------------------------
    def _run_video(self, item: DownloadItem, job) -> bool:
        self.ensure_js_runtime(item.url)
        if "+ba" in (item.video_format or "") and not video.ffmpeg_path() \
                and self.tools.get("ffmpeg", {}).get("state") == "downloading":
            self.ensure_tool("ffmpeg")   # wait for the ffmpeg you asked for; never fetch it unasked
        return video.run(item, job, proxy=str(self.settings["proxy"] or ""))

    def ensure_js_runtime(self, url: str) -> None:
        """YouTube needs a JavaScript runtime. Without one, fetch Deno now, once, and wait for it."""
        if video.needs_js_runtime(url):
            self.ensure_tool("deno")

    def ensure_tool(self, name: str) -> None:
        """Fetch a helper (deno, ffmpeg) now and wait for it; share a fetch already under way."""
        if self.tools.get(name, {}).get("state") == "downloading":
            for _ in range(1200):
                time.sleep(0.5)
                if self.tools.get(name, {}).get("state") != "downloading":
                    break
            return
        self.tools[name] = {"state": "downloading", "progress": 0.0, "error": ""}
        self._tool_thread(name)

    # -- grabber and batch ------------------------------------------------------------------------
    def grab(self, url: str, depth: int = 0) -> dict:
        if not URL_RE.match((url or "").strip()):
            raise ValueError("Enter the page's address, starting with http:// or https://")
        return grabber.grab(url.strip(), depth=max(0, min(2, int(depth or 0))))

    @staticmethod
    def expand(pattern: str) -> list[str]:
        return grabber.expand(pattern or "")

    # -- browser jobs ------------------------------------------------------------------------------
    def external(self, job: dict) -> dict:
        """A link from the browser extension, the command line or another copy of the app."""
        url = str(job.get("url") or "").strip()
        if not URL_RE.match(url):
            raise ValueError("bad url")
        if job.get("kind") == "grab":
            # "Grab every file on this page" from the browser: the window opens its grabber on it.
            self.emit("grab", url=url)
            if self.on_show_window:
                try:
                    self.on_show_window()
                except Exception:  # noqa: BLE001
                    pass
            return {"status": "ok"}
        info = video.classify_video_job(job)
        if info["needs_yt_dlp"]:
            url = info["download_url"]
        offer = {
            "url": url, "filename": job.get("filename") or "", "referer": job.get("referrer") or "",
            "size": job.get("filesize") or -1, "source": job.get("source") or "browser",
            "kind": "video" if info["needs_yt_dlp"] else "file", "title": job.get("title") or "",
            "cookies": job.get("cookies") or {}, "headers": {},
            "quality": str(job.get("quality") or "")[:10],   # picked on the video in the browser
        }
        ua = job.get("userAgent")
        if ua:
            offer["headers"]["User-Agent"] = ua
        if job.get("auto_start") or job.get("silent"):
            ids = self.add({"url": url, "filename": offer["filename"], "referer": offer["referer"],
                            "cookies": offer["cookies"], "headers": offer["headers"],
                            "kind": offer["kind"]})
            return {"status": "ok", "ids": ids}
        offer["id"] = os.urandom(6).hex()
        self._pending[offer["id"]] = offer
        if len(self._pending) > 30:
            self._pending.pop(next(iter(self._pending)))
        if self.on_popup and self.settings["show_new_window"]:
            try:
                self.on_popup("offer", offer["id"])
                return {"status": "ok"}
            except Exception:  # noqa: BLE001 - fall back to the main window's Add dialog
                pass
        self.emit("offer", offer=offer)
        if self.on_show_window:
            try:
                self.on_show_window()
            except Exception:  # noqa: BLE001
                pass
        return {"status": "ok"}

    def _poll_inbox(self) -> None:
        try:
            names = sorted(n for n in os.listdir(self.inbox) if n.endswith(".json"))
        except OSError:
            return
        for name in names:
            path = os.path.join(self.inbox, name)
            try:
                with open(path, encoding="utf-8") as f:
                    job = json.load(f)
                os.remove(path)
                if isinstance(job, dict):
                    self.external(job)
            except (OSError, ValueError):
                try:
                    os.replace(path, path + ".error")
                except OSError:
                    pass

    def _poll_clipboard(self) -> None:
        seq = system.clipboard_seq()
        if seq != -1 and seq == self._clip_seq:
            return
        self._clip_seq = seq
        text = system.read_clipboard().strip()
        if not text or text == self._last_clip or len(text) > 4000:
            return
        first_run = self._last_clip == ""
        self._last_clip = text
        if first_run or not URL_RE.match(text):
            return
        if not _looks_downloadable(text, self.settings["browser_types"]):
            return
        if self._duplicate(text):
            return
        self.emit("clipboard", url=text)

    # -- tools -------------------------------------------------------------------------------------
    def get_tool(self, name: str) -> None:
        if name not in ("ffmpeg", "ytdlp", "deno"):
            raise ValueError("Unknown tool")
        if self.tools.get(name, {}).get("state") == "downloading":
            return
        if name == "ffmpeg" and not video.ffmpeg_url():
            raise ValueError("Install ffmpeg with your system's package manager")
        self.tools[name] = {"state": "downloading", "progress": 0.0, "error": ""}
        threading.Thread(target=self._tool_thread, args=(name,), daemon=True).start()

    def _tool_thread(self, name: str) -> None:
        folder = os.path.join(self.home, {"ffmpeg": "ffmpeg", "deno": "deno"}.get(name, "yt-dlp"))
        os.makedirs(folder, exist_ok=True)
        url = {"ffmpeg": video.ffmpeg_url(), "deno": video.deno_url()}.get(name, video.YTDLP_URL)
        fname = {"ffmpeg": "ffmpeg.zip", "deno": "deno.zip"}.get(name, "yt-dlp.zip.new")
        item = DownloadItem(url=url, folder=folder, filename=fname, connections=8)
        for p in (item.dest_path, item.part_path, item.state_path):
            if os.path.exists(p):
                os.remove(p)

        def progress(it: DownloadItem) -> None:
            self.tools[name]["progress"] = round(it.progress, 3)
            with self._lock:
                self._seq += 1

        dl = Downloader(item, on_progress=progress, proxy=str(self.settings["proxy"] or ""),
                        on_exists="overwrite")
        ok = dl.run()
        try:
            if not ok:
                raise RuntimeError(item.error or "the download failed")
            if name == "ffmpeg":
                wanted = ("ffmpeg.exe", "ffprobe.exe") if os.name == "nt" else ("ffmpeg", "ffprobe")
                got = []
                with zipfile.ZipFile(item.dest_path) as z:
                    for member in z.namelist():
                        base = os.path.basename(member)
                        if base in wanted:
                            target = os.path.join(folder, base)
                            with z.open(member) as src, open(target + ".new", "wb") as dst:
                                shutil.copyfileobj(src, dst, 1024 * 1024)
                            if os.name != "nt":
                                os.chmod(target + ".new", 0o755)
                            os.replace(target + ".new", target)
                            got.append(base)
                os.remove(item.dest_path)
                if wanted[0] not in got:
                    raise RuntimeError("the download is not ffmpeg")
            elif name == "deno":
                exe = "deno.exe" if os.name == "nt" else "deno"
                with zipfile.ZipFile(item.dest_path) as z:
                    if exe not in z.namelist():
                        raise RuntimeError("the download is not Deno")
                    with z.open(exe) as src, open(os.path.join(folder, exe + ".new"), "wb") as dst:
                        shutil.copyfileobj(src, dst, 1024 * 1024)
                os.chmod(os.path.join(folder, exe + ".new"), 0o755)
                os.replace(os.path.join(folder, exe + ".new"), os.path.join(folder, exe))
                os.remove(item.dest_path)
            else:
                with zipfile.ZipFile(item.dest_path) as z:
                    if "yt_dlp/__init__.py" not in z.namelist():
                        raise RuntimeError("the download is not yt-dlp")
                os.replace(item.dest_path, os.path.join(folder, "yt-dlp.zip"))
            self.tools[name] = {"state": "done", "progress": 1.0, "error": "",
                                "note": "Restart the app to use the new version" if name == "ytdlp" else ""}
        except Exception as exc:  # noqa: BLE001
            self.tools[name] = {"state": "error", "progress": 0.0, "error": str(exc)}
        self.emit("tool", name=name, tool=self.tools[name], env=self.environment())


def _name_from_url(url: str) -> str:
    path = unquote(urlparse(url).path.rstrip("/"))
    return path.rsplit("/", 1)[-1] or "download"


def _looks_downloadable(url: str, types: str) -> bool:
    if video.is_video_page(url):
        path = urlparse(url).path
        return "watch" in url or "/video" in path or "youtu.be" in url or "/reel" in path or "/status/" in path
    ext = os.path.splitext(urlparse(url).path)[1].lower().lstrip(".")
    return bool(ext) and ext in set((types or "").split())


def _host_installed() -> bool:
    return system.browser_host_installed()
