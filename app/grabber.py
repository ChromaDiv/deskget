"""Site grabber and batch links.

``grab``   reads a web page (and optionally the pages it links to on the same site) and lists
           every file it links to: links, images, video and audio sources, with their sizes.
``expand`` turns a pattern such as ``https://x.com/photo[001-120].jpg`` into its list of links.
"""
from __future__ import annotations

import itertools
import os
import re
import string
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from urllib.parse import unquote, urldefrag, urljoin, urlparse

import requests

from .engine import CONNECT_TIMEOUT, make_session
from .models import category_for

PAGE_EXTS = {"", ".html", ".htm", ".php", ".asp", ".aspx", ".jsp", ".shtml", "/"}
MAX_PAGES = 40
MAX_LINKS = 3000


class _LinkParser(HTMLParser):
    ATTRS = {"a": "href", "area": "href", "img": "src", "video": "src", "audio": "src",
             "source": "src", "track": "src", "embed": "src", "iframe": "src", "link": "href"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str, str]] = []   # (url, tag, text)
        self._a_href: str | None = None
        self._a_text: list[str] = []
        self.base = ""
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "base" and a.get("href"):
            self.base = a["href"]
        if tag == "title":
            self._in_title = True
        key = self.ATTRS.get(tag)
        if key and a.get(key):
            if tag == "a":
                self._a_href = a[key]
                self._a_text = []
            else:
                self.links.append((a[key], tag, a.get("alt") or a.get("title") or ""))
        if tag in ("img", "source") and a.get("srcset"):
            for part in a["srcset"].split(","):
                url = part.strip().split(" ")[0]
                if url:
                    self.links.append((url, tag, ""))
        if tag == "img" and a.get("data-src"):
            self.links.append((a["data-src"], tag, ""))

    def handle_data(self, data):
        if self._a_href is not None:
            self._a_text.append(data)
        if self._in_title:
            self.title += data

    def handle_endtag(self, tag):
        if tag == "a" and self._a_href is not None:
            self.links.append((self._a_href, "a", " ".join("".join(self._a_text).split())[:120]))
            self._a_href = None
        if tag == "title":
            self._in_title = False


def _ext(url: str) -> str:
    path = urlparse(url).path
    return os.path.splitext(unquote(path))[1].lower()


def _is_page(url: str) -> bool:
    return _ext(url) in PAGE_EXTS


def _name(url: str) -> str:
    path = unquote(urlparse(url).path.rstrip("/"))
    return path.rsplit("/", 1)[-1] or urlparse(url).netloc


def grab(url: str, depth: int = 0, same_site: bool = True, probe_sizes: bool = True,
         session: requests.Session | None = None) -> dict:
    """Return {"title", "pages", "files": [{url, name, ext, category, tag, text, size}]}."""
    own = session is None
    s = session or make_session(pool=8)
    try:
        start_host = urlparse(url).netloc
        seen_pages: set[str] = set()
        files: dict[str, dict] = {}
        queue = [(url, 0)]
        title = ""
        while queue and len(seen_pages) < MAX_PAGES:
            page, d = queue.pop(0)
            page = urldefrag(page)[0]
            if page in seen_pages:
                continue
            seen_pages.add(page)
            try:
                resp = s.get(page, timeout=(CONNECT_TIMEOUT, 20))
            except requests.RequestException:
                continue
            ctype = resp.headers.get("Content-Type", "")
            if "html" not in ctype and "xml" not in ctype:
                continue
            p = _LinkParser()
            try:
                p.feed(resp.text[:5_000_000])
            except Exception:  # noqa: BLE001 - broken HTML still gives its links
                pass
            if not title:
                title = " ".join(p.title.split())
            base = urljoin(resp.url, p.base) if p.base else resp.url
            for raw, tag, text in p.links:
                if raw.startswith(("javascript:", "mailto:", "tel:", "data:", "#")):
                    continue
                link = urldefrag(urljoin(base, raw.strip()))[0]
                if not link.startswith(("http://", "https://")):
                    continue
                if same_site and urlparse(link).netloc != start_host and tag in ("a", "area"):
                    if _is_page(link):
                        continue
                if _is_page(link) and tag in ("a", "area", "iframe"):
                    if d < depth and urlparse(link).netloc == start_host:
                        queue.append((link, d + 1))
                    continue
                if tag == "link":
                    continue
                if link not in files and len(files) < MAX_LINKS:
                    name = _name(link)
                    files[link] = {"url": link, "name": name, "ext": _ext(link).lstrip("."),
                                   "category": category_for(name), "tag": tag, "text": text,
                                   "size": -1, "page": page}
        result = list(files.values())
        if probe_sizes and result:
            _probe_sizes(s, result[:400])
        return {"title": title, "pages": len(seen_pages), "files": result}
    finally:
        if own:
            s.close()


def _probe_sizes(s: requests.Session, files: list[dict]) -> None:
    def head(f: dict) -> None:
        try:
            r = s.head(f["url"], allow_redirects=True, timeout=(CONNECT_TIMEOUT, 8))
            if r.ok:
                f["size"] = int(r.headers.get("Content-Length") or -1)
                ctype = r.headers.get("Content-Type", "").split(";")[0]
                if f["category"] == "Other":
                    f["category"] = category_for(f["name"], ctype)
        except (requests.RequestException, ValueError):
            pass

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(head, files))


# -- batch links ---------------------------------------------------------------------------

_RANGE = re.compile(r"\[([^\[\]]+?)-([^\[\]]+?)(?::(\d+))?\]")
MAX_BATCH = 10000


def expand(pattern: str) -> list[str]:
    """``a[1-3].jpg`` -> a1, a2, a3. ``[01-10]`` keeps the zero padding. ``[a-e]`` letters.
    ``[0-100:5]`` steps by 5. Several ranges combine. Plain lines are kept as they are."""
    out: list[str] = []
    for line in pattern.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = _RANGE.split(line)
        if len(parts) == 1:
            out.append(line)
            continue
        literals = parts[0::4]
        ranges = [_values(parts[i], parts[i + 1], parts[i + 2]) for i in range(1, len(parts), 4)]
        for combo in itertools.product(*ranges):
            s = literals[0]
            for value, lit in zip(combo, literals[1:]):
                s += value + lit
            out.append(s)
            if len(out) >= MAX_BATCH:
                return out
    return out


def _values(a: str, b: str, step: str | None) -> list[str]:
    st = max(1, int(step)) if step else 1
    if a.isdigit() and b.isdigit():
        lo, hi = int(a), int(b)
        width = len(a) if a.startswith("0") and len(a) > 1 else 0
        width = max(width, len(b) if b.startswith("0") and len(b) > 1 else 0)
        rng = range(lo, hi + 1, st) if lo <= hi else range(lo, hi - 1, -st)
        return [str(n).zfill(width) for n in rng]
    if len(a) == 1 and len(b) == 1 and a.isalpha() and b.isalpha():
        letters = string.ascii_lowercase if a.islower() else string.ascii_uppercase
        i, j = letters.index(a.lower() if a.islower() else a), letters.index(b.lower() if b.islower() else b)
        return list(letters[i:j + 1:st]) if i <= j else list(letters[i:j - 1 if j else None:-st])
    return [f"[{a}-{b}]"]
