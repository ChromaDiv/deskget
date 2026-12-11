"""Persistence: settings, the download list and the queues, as JSON files in the app folder.

Every write goes to a temporary file first and then replaces the old one, so a crash or a power
cut never leaves a half-written list behind. A v1 ``history.db`` is imported once.
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import threading
import time
from typing import Any

from .models import DownloadItem, Status


def app_dir() -> str:
    override = os.environ.get("DESKDM_HOME")
    if override:
        path = override
    else:
        path = os.path.join(os.path.expanduser("~"), ".desk-dm")
    os.makedirs(path, exist_ok=True)
    return path


def default_download_folder() -> str:
    home = os.path.expanduser("~")
    downloads = os.path.join(home, "Downloads")
    if sys.platform == "win32":
        try:
            import ctypes
            # FOLDERID_Downloads: the real Downloads folder, even when the user moved it.
            buf = ctypes.c_wchar_p()
            folder_id = _guid("{374DE290-123F-4565-9164-39C4925E467B}")
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(folder_id), 0, None,
                                                          ctypes.byref(buf)) == 0:
                downloads = buf.value
                ctypes.windll.ole32.CoTaskMemFree(buf)
        except Exception:  # noqa: BLE001
            pass
    return downloads


def _guid(text: str):
    import ctypes
    import uuid as _uuid

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort),
                    ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_ubyte * 8)]

    u = _uuid.UUID(text)
    g = GUID()
    g.Data1, g.Data2, g.Data3 = u.time_low, u.time_mid, u.time_hi_version
    for i, b in enumerate(u.bytes[8:]):
        g.Data4[i] = b
    return g


DEFAULT_SETTINGS: dict[str, Any] = {
    "default_folder": "",                 # "" = <Downloads>/DeskGet at first run
    "folder_per_category": True,
    "category_folders": {},              # category -> folder override
    "max_connections": 16,
    "max_concurrent": 4,                 # start-now downloads at once
    "global_speed_limit": 2 * 1024 * 1024,
    "speed_limiter_on": False,
    "max_retries": 20,
    "on_exists": "rename",               # rename | overwrite
    "clipboard_monitoring": True,
    "resume_on_start": True,
    "show_complete_dialog": True,
    "show_new_window": True,              # ask in a small window before a browser download starts
    "show_progress_window": True,         # a progress window for each download started from it
    "notify": True,
    "sound": True,
    "theme": "system",                   # system | dark | light
    "accent": "lime",
    "proxy": "",
    "user_agent": "",
    "start_with_system": False,
    "minimize_to_tray": True,
    "video_quality": "best",             # best | 2160 | 1440 | 1080 | 720 | 480 | audio
    "video_container": "mp4",
    "browser_types": "zip rar 7z exe msi iso pdf mp4 mkv avi mov webm mp3 flac wav m4a dmg pkg "
                     "apk tar gz bz2 xz doc docx xls xlsx ppt pptx epub torrent img",
    "browser_min_size_kb": 0,
    "skip_sites": "",
    "onboarded": False,
}


class Settings:
    def __init__(self, path: str, data: dict | None = None):
        self.path = path
        self.data = dict(DEFAULT_SETTINGS)
        if data:
            self.data.update(data)
        if not self.data.get("default_folder"):
            self.data["default_folder"] = os.path.join(default_download_folder(), "DeskGet")

    @classmethod
    def load(cls, path: str) -> "Settings":
        try:
            with open(path, encoding="utf-8") as f:
                loaded = json.load(f)
            if not isinstance(loaded, dict):
                loaded = {}
        except (OSError, ValueError):
            loaded = {}
        return cls(path, loaded)

    def save(self) -> None:
        _atomic_json(self.path, self.data)

    def __getitem__(self, key):
        return self.data.get(key, DEFAULT_SETTINGS.get(key))

    def __setitem__(self, key, value):
        self.data[key] = value

    def update(self, values: dict) -> None:
        for k, v in values.items():
            if k not in DEFAULT_SETTINGS:
                continue
            default = DEFAULT_SETTINGS[k]
            if isinstance(default, bool):
                v = bool(v)
            elif isinstance(default, int):
                try:
                    v = int(v)
                except (TypeError, ValueError):
                    continue
            elif isinstance(default, str):
                v = str(v)
            self.data[k] = v

    def folder_for(self, category: str) -> str:
        override = (self.data.get("category_folders") or {}).get(category)
        if override:
            return override
        base = self.data.get("default_folder")
        if self.data.get("folder_per_category", True):
            return os.path.join(base, category)
        return base


class ListStore:
    """downloads.json: every download with its segments, plus the queues."""

    def __init__(self, path: str):
        self.path = path
        self._lock = threading.Lock()
        self._dirty = threading.Event()
        self._last = 0.0

    def load(self) -> tuple[list[DownloadItem], list[dict]]:
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return [], []
        items = []
        for d in data.get("items", []):
            try:
                items.append(DownloadItem.from_dict(d))
            except (TypeError, ValueError, KeyError):
                continue
        return items, list(data.get("queues", []))

    def save(self, items: list[DownloadItem], queues: list[dict]) -> None:
        with self._lock:
            data = {"version": 2, "saved_at": time.time(),
                    "items": [i.to_dict() for i in items], "queues": queues}
            _atomic_json(self.path, data)
            self._last = time.monotonic()


def import_v1_history(db_path: str) -> list[DownloadItem]:
    """Desk Download Manager 1.x (the old name of DeskGet) kept finished downloads in SQLite: bring them along once."""
    if not os.path.exists(db_path):
        return []
    items = []
    try:
        conn = sqlite3.connect(db_path)
        rows = conn.execute("SELECT id,url,filename,folder,size,downloaded,status,category,"
                            "created_at,completed_at,error FROM downloads").fetchall()
        conn.close()
        for r in rows:
            d = dict(zip(["id", "url", "filename", "folder", "size", "downloaded", "status",
                          "category", "created_at", "completed_at", "error"], r))
            it = DownloadItem.from_dict(d)
            if it.status in (Status.DOWNLOADING, Status.VERIFYING, Status.QUEUED):
                it.status = Status.PAUSED
            items.append(it)
        os.replace(db_path, db_path + ".imported")
    except (sqlite3.Error, OSError):
        return items
    return items


def _atomic_json(path: str, data: Any) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)
