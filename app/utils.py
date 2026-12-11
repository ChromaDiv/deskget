"""Small helpers: formatting, filename sanitising, checksums."""
from __future__ import annotations

import hashlib
import os
import re
import time

_UNITS = ["B", "KB", "MB", "GB", "TB"]
_ILLEGAL = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {"CON", "PRN", "AUX", "NUL", "COM1", "COM2", "COM3", "COM4", "COM5",
             "COM6", "COM7", "COM8", "COM9", "LPT1", "LPT2", "LPT3", "LPT4",
             "LPT5", "LPT6", "LPT7", "LPT8", "LPT9"}


def format_size(n: float) -> str:
    """1234567 -> '1.18 MB'. Negative or unknown -> '—'."""
    if n is None or n < 0:
        return "—"
    size = float(n)
    for unit in _UNITS:
        if size < 1024 or unit == _UNITS[-1]:
            return f"{size:.2f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024
    return f"{size:.2f} TB"


def format_speed(bps: float) -> str:
    if bps is None or bps <= 0:
        return "—"
    return format_size(bps) + "/s"


def format_eta(seconds: float) -> str:
    if seconds is None or seconds < 0:
        return "—"
    s = int(seconds)
    if s < 60:
        return f"{s}s"
    m, s = divmod(s, 60)
    if m < 60:
        return f"{m}m {s:02d}s"
    h, m = divmod(m, 60)
    return f"{h}h {m:02d}m"


def format_time(ts: float) -> str:
    if not ts:
        return "—"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


def sanitize_filename(name: str, fallback: str = "download") -> str:
    """Make a string safe as a Windows filename."""
    name = _ILLEGAL.sub("_", name).strip(" .")
    if not name:
        return fallback
    stem, dot, ext = name.rpartition(".")
    if stem.upper() in _RESERVED:
        name = "_" + name
    # Windows MAX_PATH safety: keep names reasonably short.
    if len(name.encode("utf-8", "ignore")) > 200:
        name = name[:180] + (("." + ext) if dot else "")
    return name


def filename_from_url(url: str, content_disposition: str | None = None,
                      content_type: str | None = None) -> str:
    """Best-effort filename from Content-Disposition, else the URL path."""
    if content_disposition:
        m = re.search(r"filename\*\s*=\s*([\w-]+)?'[^']*'([^;\r\n]+)", content_disposition, re.I)
        if m:
            from urllib.parse import unquote
            charset = (m.group(1) or "utf-8").strip()
            try:
                return sanitize_filename(unquote(m.group(2).strip().strip('"'), encoding=charset))
            except LookupError:
                return sanitize_filename(unquote(m.group(2).strip().strip('"')))
        m = re.search(r'filename="?([^";\r\n]+)"?', content_disposition, re.I)
        if m:
            return sanitize_filename(m.group(1))
    from urllib.parse import urlparse, unquote
    path = urlparse(url).path.rstrip("/")
    name = unquote(path.rsplit("/", 1)[-1]) if path else ""
    if not name:
        name = "download"
    return sanitize_filename(name)


def hash_file(path: str, algo: str = "sha256", chunk: int = 1024 * 1024) -> str:
    h = hashlib.new(algo)
    with open(path, "rb") as f:
        while True:
            data = f.read(chunk)
            if not data:
                break
            h.update(data)
    return h.hexdigest()


def verify_checksum(path: str, expected: str, algo: str = "sha256") -> bool:
    expected = expected.strip().lower()
    if ":" in expected:
        algo, expected = expected.split(":", 1)
    return hash_file(path, algo) == expected


def ensure_dir(path: str) -> str:
    os.makedirs(path, exist_ok=True)
    return path


def unique_path(path: str) -> str:
    """``a.zip`` -> ``a (1).zip`` -> ``a (2).zip``: the first name not taken on disk."""
    if not os.path.exists(path) and not os.path.exists(path + ".ddmpart"):
        return path
    folder, name = os.path.split(path)
    stem, ext = os.path.splitext(name)
    if stem.lower().endswith(".tar"):
        stem, ext = stem[:-4], ".tar" + ext
    n = 1
    while True:
        candidate = os.path.join(folder, f"{stem} ({n}){ext}")
        if not os.path.exists(candidate) and not os.path.exists(candidate + ".ddmpart"):
            return candidate
        n += 1
