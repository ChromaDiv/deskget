"""Browser integration: clipboard monitor + extension notes.

v1: clipboard monitoring (a URL copied to the clipboard is offered as a
new download) is implemented in the GUI. Full browser interception via a
native-messaging host is a v2 item — see extensions/chrome/README.md.
The helper here only decides whether a clipboard string looks like a
downloadable link.
"""
from __future__ import annotations

import re

_URL_RE = re.compile(r"^https?://\S+$", re.I)
_DOWNLOAD_EXTS = {
    ".zip", ".rar", ".7z", ".exe", ".msi", ".iso", ".pdf", ".mp4", ".mkv",
    ".mp3", ".flac", ".dmg", ".apk", ".tar", ".gz", ".doc", ".docx",
    ".xls", ".xlsx", ".ppt", ".pptx",
}


def looks_like_download_url(text: str) -> bool:
    """True if the clipboard text is an http(s) URL, preferably to a file."""
    text = (text or "").strip()
    if not _URL_RE.match(text):
        return False
    lower = text.lower().split("?")[0]
    return any(lower.endswith(ext) for ext in _DOWNLOAD_EXTS) or True
