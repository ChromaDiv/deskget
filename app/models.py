"""Data models: download status, categories, segments and the DownloadItem record.

Pure data. No network or UI code here, so the engine, the API server and the
tests can all import it.
"""
from __future__ import annotations

import os
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum


class Status(str, Enum):
    QUEUED = "Queued"          # waiting: in a queue, or about to start
    DOWNLOADING = "Downloading"
    PAUSED = "Paused"          # stopped by the user, resumable
    COMPLETED = "Completed"
    ERROR = "Error"            # stopped by a failure, resumable when it can be
    CANCELLED = "Cancelled"
    VERIFYING = "Verifying"    # checksum running after the last byte


ACTIVE = (Status.DOWNLOADING, Status.VERIFYING)
UNFINISHED = (Status.QUEUED, Status.DOWNLOADING, Status.PAUSED, Status.ERROR, Status.VERIFYING)

CATEGORY_EXTENSIONS: dict[str, set[str]] = {
    "Video": {".mp4", ".mkv", ".avi", ".mov", ".webm", ".flv", ".wmv", ".mpg", ".mpeg",
              ".m4v", ".3gp", ".ts"},
    "Music": {".mp3", ".flac", ".wav", ".ogg", ".m4a", ".aac", ".wma", ".opus", ".aiff"},
    "Documents": {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".rtf",
                  ".epub", ".csv", ".odt", ".ods", ".odp", ".md", ".pages", ".key", ".numbers"},
    "Programs": {".exe", ".msi", ".msix", ".appx", ".dmg", ".pkg", ".apk", ".deb", ".rpm",
                 ".appimage", ".jar"},
    "Compressed": {".zip", ".rar", ".7z", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".zst",
                   ".iso", ".img", ".cab"},
    "Images": {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".svg", ".tiff", ".heic",
               ".avif", ".psd", ".raw"},
}
CATEGORIES = ["Video", "Music", "Documents", "Programs", "Compressed", "Images", "Other"]

MIME_CATEGORY_PREFIX = {
    "video/": "Video",
    "audio/": "Music",
    "application/pdf": "Documents",
    "application/msword": "Documents",
    "application/vnd.openxmlformats": "Documents",
    "application/zip": "Compressed",
    "application/x-zip": "Compressed",
    "application/x-rar": "Compressed",
    "application/vnd.rar": "Compressed",
    "application/x-7z-compressed": "Compressed",
    "application/gzip": "Compressed",
    "application/x-iso9660-image": "Compressed",
    "application/x-msdownload": "Programs",
    "application/x-msi": "Programs",
    "application/vnd.android.package-archive": "Programs",
    "application/x-apple-diskimage": "Programs",
    "image/": "Images",
}


def category_for(filename: str, mime: str | None = None) -> str:
    """Category from the file extension, falling back to the MIME type."""
    ext = os.path.splitext(filename or "")[1].lower()
    for cat, exts in CATEGORY_EXTENSIONS.items():
        if ext in exts:
            return cat
    if mime:
        mime = mime.lower()
        for prefix, cat in MIME_CATEGORY_PREFIX.items():
            if mime.startswith(prefix):
                return cat
    return "Other"


@dataclass
class Segment:
    """One byte range of a download. ``pos`` is the next byte to fetch; ``end`` is inclusive."""
    start: int
    end: int
    pos: int = -1

    def __post_init__(self) -> None:
        if self.pos < 0:
            self.pos = self.start

    @property
    def total(self) -> int:
        return max(0, self.end - self.start + 1)

    @property
    def done(self) -> int:
        return max(0, min(self.pos, self.end + 1) - self.start)

    @property
    def remaining(self) -> int:
        return max(0, self.end - self.pos + 1)

    @property
    def is_done(self) -> bool:
        return self.pos > self.end

    def to_dict(self) -> dict:
        return {"start": self.start, "end": self.end, "pos": self.pos}

    @classmethod
    def from_dict(cls, d: dict) -> "Segment":
        return cls(start=int(d["start"]), end=int(d["end"]), pos=int(d.get("pos", d["start"])))


UNKNOWN_END = 2 ** 62  # end of the one segment of a download whose size the server never says


@dataclass
class DownloadItem:
    """One download. The engine updates the progress fields from its threads."""
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    url: str = ""
    page_url: str = ""                # where the link was found (Referer), if known
    filename: str = ""
    folder: str = ""
    size: int = -1                    # -1 = unknown
    downloaded: int = 0
    status: Status = Status.QUEUED
    category: str = "Other"
    queue: str = ""                   # "" = start now; else a queue id ("main", ...)
    connections: int = 16
    speed_limit: int = 0              # bytes/s, 0 = unlimited
    checksum: str = ""                # "sha256:<hex>", "md5:<hex>" or bare hex (sha256)
    username: str = ""                # HTTP auth for this download
    password: str = ""
    headers: dict = field(default_factory=dict)
    cookies: dict = field(default_factory=dict)
    segments: list[Segment] = field(default_factory=list)
    kind: str = "file"                # "file" or "video" (yt-dlp)
    video_format: str = ""            # yt-dlp format selector for kind == "video"
    speed: float = 0.0                # bytes/s, smoothed
    eta: float = -1.0                 # seconds, -1 = unknown
    error: str = ""
    created_at: float = field(default_factory=time.time)
    started_at: float = 0.0
    completed_at: float = 0.0
    supports_ranges: bool = False
    mime: str = ""
    etag: str = ""                    # validators: a changed file restarts from zero
    last_modified: str = ""
    retries: int = 0
    active_connections: int = 0
    order: float = field(default_factory=time.time)   # position in its queue

    @property
    def dest_path(self) -> str:
        return os.path.join(self.folder, self.filename) if self.folder else self.filename

    @property
    def part_path(self) -> str:
        """Where the bytes go until the download is whole; renamed to dest_path at the end."""
        return self.dest_path + ".ddmpart"

    @property
    def state_path(self) -> str:
        return self.dest_path + ".ddm.json"

    @property
    def progress(self) -> float:
        if self.size and self.size > 0:
            return min(1.0, self.downloaded / self.size)
        return 1.0 if self.status == Status.COMPLETED else 0.0

    @property
    def resumable(self) -> bool:
        return self.supports_ranges and self.size > 0

    def to_dict(self, secrets: bool = True) -> dict:
        d = {
            "id": self.id, "url": self.url, "page_url": self.page_url,
            "filename": self.filename, "folder": self.folder, "size": self.size,
            "downloaded": self.downloaded, "status": self.status.value,
            "category": self.category, "queue": self.queue,
            "connections": self.connections, "speed_limit": self.speed_limit,
            "checksum": self.checksum, "headers": self.headers, "cookies": self.cookies,
            "username": self.username,
            "segments": [s.to_dict() for s in self.segments],
            "kind": self.kind, "video_format": self.video_format,
            "supports_ranges": self.supports_ranges, "mime": self.mime,
            "etag": self.etag, "last_modified": self.last_modified,
            "created_at": self.created_at, "started_at": self.started_at,
            "completed_at": self.completed_at, "error": self.error, "order": self.order,
        }
        if secrets:
            d["password"] = self.password
        return d

    def to_view(self) -> dict:
        """What the interface needs: no secrets, cookies or headers, segments as plain numbers."""
        segs = self.segments
        if len(segs) == 1 and segs[0].end >= UNKNOWN_END:
            seg_view = []
        else:
            seg_view = [[s.start, s.end, s.pos] for s in segs]
        return {
            "id": self.id, "url": self.url, "page_url": self.page_url,
            "filename": self.filename, "folder": self.folder, "path": self.dest_path,
            "size": self.size, "downloaded": self.downloaded, "status": self.status.value,
            "category": self.category, "queue": self.queue, "connections": self.connections,
            "speed_limit": self.speed_limit, "checksum": self.checksum,
            "has_auth": bool(self.username), "kind": self.kind,
            "segments": seg_view, "speed": round(self.speed), "eta": round(self.eta, 1),
            "error": self.error, "created_at": self.created_at,
            "started_at": self.started_at,
            "completed_at": self.completed_at, "resumable": self.resumable,
            "active_connections": self.active_connections, "order": self.order,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "DownloadItem":
        item = cls(
            id=d.get("id") or uuid.uuid4().hex[:12], url=d.get("url", ""),
            page_url=d.get("page_url", ""), filename=d.get("filename", ""),
            folder=d.get("folder", ""), size=int(d.get("size", -1) or -1),
            downloaded=int(d.get("downloaded", 0) or 0),
            category=d.get("category", "Other"), queue=d.get("queue", ""),
            connections=int(d.get("connections", 16) or 16),
            speed_limit=int(d.get("speed_limit", 0) or 0),
            checksum=d.get("checksum", ""), username=d.get("username", ""),
            password=d.get("password", ""), headers=dict(d.get("headers") or {}),
            cookies=dict(d.get("cookies") or {}), kind=d.get("kind", "file"),
            video_format=d.get("video_format", ""),
            supports_ranges=bool(d.get("supports_ranges", False)), mime=d.get("mime", ""),
            etag=d.get("etag", ""), last_modified=d.get("last_modified", ""),
            created_at=float(d.get("created_at") or time.time()),
            started_at=float(d.get("started_at") or 0.0),
            completed_at=float(d.get("completed_at") or 0.0),
            error=d.get("error", ""), order=float(d.get("order") or d.get("created_at") or time.time()),
        )
        try:
            item.status = Status(d.get("status", "Queued"))
        except ValueError:
            item.status = Status.QUEUED
        item.segments = [Segment.from_dict(s) for s in d.get("segments", [])]
        return item
