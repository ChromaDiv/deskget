"""The download engine: one Downloader per download, many connections per Downloader.

How it is fast:

* One probe request. A GET for the first byte (``Range: bytes=0-0``) returns the size, whether
  the server can serve ranges, the file name and its validators in a single round trip.
* Segments with work stealing. The file is split into N ranges fetched in parallel. A
  connection that finishes takes half of the largest range still left, so no connection idles
  while bytes remain and one slow connection never becomes the tail of the download.
* No locks on the write path. Each connection has its own file handle and writes at its own
  offset (``os.pwrite`` where the OS has it), straight into one pre-allocated file. There are no
  part files to merge at the end.
* Keep-alive. Each connection keeps one HTTP session, so a stolen range costs no new TCP or TLS
  handshake.
* Back-pressure. A server that answers 429 or 503 gets fewer connections, not a failed download.

How it is safe:

* Bytes go to ``<name>.ddmpart`` and the file only takes its real name when it is whole (and
  its checksum matches, when one was given).
* Progress is written to ``<name>.ddm.json`` every two seconds and on pause, so a crash, a
  reboot or a closed laptop resumes with only the missing bytes.
* On resume the server's ETag, Last-Modified and size are checked; a file that changed on the
  server starts again from zero instead of being stitched from two versions.

Only the standard library and ``requests``. Progress is reported through a plain callback.
"""
from __future__ import annotations

import json
import mimetypes
import os
import re
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable, Optional

import requests
import urllib3

from .models import UNKNOWN_END, DownloadItem, Segment, Status, category_for
from .utils import filename_from_url, hash_file, sanitize_filename, unique_path

CHUNK = 256 * 1024                 # bytes per read
MIN_STEAL = 1024 * 1024            # a range is split only when more than twice this is left
CONNECT_TIMEOUT = 15
READ_TIMEOUT = 30
SAVE_EVERY = 2.0                   # seconds between resume-state writes
TICK = 0.25                        # monitor period: progress callbacks, state, spawning
MAX_CONNECTIONS = 32
DEFAULT_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/131.0 Safari/537.36 DeskGet/2.0")
# Some servers hang up on anything that claims to be a browser but is not one; they get this.
PLAIN_UA = "DeskGet/2.0"

FATAL_CODES = {400, 401, 403, 404, 405, 410, 451}
THROTTLE_CODES = {429, 503}


class FatalHTTPError(Exception):
    """The server refused the file itself (expired link, no access, gone)."""

    def __init__(self, code: int, reason: str = ""):
        self.code = code
        super().__init__(describe_http_error(code, reason))


MAX_REFUSALS = 6        # 403/404 answers tolerated after the link has worked (mirror networks)
RAMP_START = 4          # connections opened at first
RAMP_STEP = 2           # added each second while every open one is receiving
RAMP_EVERY = 1.0


class ThrottledError(Exception):
    def __init__(self, retry_after: float):
        self.retry_after = retry_after
        super().__init__(f"server asked to slow down ({retry_after:.0f}s)")


class RangeRefusedError(Exception):
    """The server said it serves ranges, then sent the whole file to a range request."""


def describe_http_error(code: int, reason: str = "") -> str:
    hints = {
        401: "the server needs a user name and password",
        403: "the link was refused, or it expired; use Refresh link with a new one",
        404: "the file is not on the server any more",
        410: "the file is gone from the server",
        451: "the file is blocked where you are",
    }
    hint = hints.get(code)
    return f"HTTP {code}" + (f": {hint}" if hint else (f" {reason}" if reason else ""))


class TokenBucket:
    """Thread-safe token bucket rate limiter in bytes per second. 0 = unlimited."""

    def __init__(self, rate: float):
        self.rate = float(rate or 0)
        self._tokens = 0.0
        self._last = time.monotonic()
        self._lock = threading.Lock()

    def set_rate(self, rate: float) -> None:
        with self._lock:
            self.rate = float(rate or 0)
            self._tokens = 0.0
            self._last = time.monotonic()

    def consume(self, n: int, cancelled: Optional[Callable[[], bool]] = None) -> None:
        """Block until ``n`` bytes may be spent. Returns at once when unlimited or cancelled."""
        while True:
            with self._lock:
                rate = self.rate
                if rate <= 0:
                    return
                now = time.monotonic()
                # Allow a burst of up to one second (and at least one chunk), never more.
                cap = max(rate, float(n))
                self._tokens = min(cap, self._tokens + (now - self._last) * rate)
                self._last = now
                if self._tokens >= n:
                    self._tokens -= n
                    return
                wait = (n - self._tokens) / rate
            if cancelled is not None and cancelled():
                return
            time.sleep(min(wait, 0.2))


class SpeedMeter:
    """Bytes per second over a rolling window, smoothed so the number reads steadily."""

    def __init__(self, window: float = 2.0):
        self.window = window
        self._samples: deque[tuple[float, int]] = deque()
        self._lock = threading.Lock()
        self._smooth = 0.0

    def add(self, n: int) -> None:
        now = time.monotonic()
        with self._lock:
            self._samples.append((now, n))

    def speed(self) -> float:
        now = time.monotonic()
        with self._lock:
            cutoff = now - self.window
            while self._samples and self._samples[0][0] < cutoff:
                self._samples.popleft()
            if not self._samples:
                raw = 0.0
            else:
                span = max(now - self._samples[0][0], 0.5)
                raw = sum(n for _, n in self._samples) / span
        # Exponential smoothing: steady to read, still quick to follow a real change.
        self._smooth = raw if self._smooth == 0 else self._smooth * 0.6 + raw * 0.4
        if raw == 0:
            self._smooth = 0.0
        return self._smooth


@dataclass
class ProbeResult:
    url: str                 # final URL after redirects
    size: int                # -1 unknown
    supports_ranges: bool
    filename: str
    mime: str
    etag: str
    last_modified: str
    status: int


def make_session(user_agent: str = DEFAULT_UA, headers: Optional[dict] = None,
                 cookies: Optional[dict] = None, proxy: str = "",
                 username: str = "", password: str = "", pool: int = 4) -> requests.Session:
    s = requests.Session()
    adapter = requests.adapters.HTTPAdapter(pool_connections=pool, pool_maxsize=pool, max_retries=0)
    s.mount("http://", adapter)
    s.mount("https://", adapter)
    # identity: a gzip-encoded body would not match the byte ranges we ask for.
    s.headers.update({"User-Agent": user_agent or DEFAULT_UA, "Accept-Encoding": "identity",
                      "Accept": "*/*"})
    if headers:
        s.headers.update({str(k): str(v) for k, v in headers.items()})
    if cookies:
        s.cookies.update(cookies)
    if proxy:
        s.proxies = {"http": proxy, "https": proxy}
    if username:
        s.auth = (username, password)
    return s


_CONTENT_RANGE = re.compile(r"bytes\s+(\d+)-(\d+)/(\d+|\*)", re.I)


def probe(session: requests.Session, url: str) -> ProbeResult:
    """Learn size, range support, name and validators in one request."""
    resp = session.get(url, headers={"Range": "bytes=0-0"}, stream=True, allow_redirects=True,
                       timeout=(CONNECT_TIMEOUT, READ_TIMEOUT))
    try:
        code = resp.status_code
        if code in FATAL_CODES:
            raise FatalHTTPError(code, resp.reason or "")
        if code in THROTTLE_CODES:
            raise ThrottledError(_retry_after(resp))
        size, ranges = -1, False
        if code == 206:
            m = _CONTENT_RANGE.search(resp.headers.get("Content-Range", ""))
            if m and m.group(3) != "*":
                size, ranges = int(m.group(3)), True
        elif code == 200:
            # A 200 to a range request means the server ignores ranges, whatever it advertises.
            size = int(resp.headers.get("Content-Length") or -1)
        elif code == 416:
            size, ranges = 0, True   # an empty file
        else:
            raise requests.HTTPError(f"HTTP {code} {resp.reason or ''}".strip())
        mime = resp.headers.get("Content-Type", "").split(";")[0].strip().lower()
        name = filename_from_url(resp.url, resp.headers.get("Content-Disposition"), mime)
        if "." not in name and mime and mime not in ("application/octet-stream", "text/plain"):
            ext = mimetypes.guess_extension(mime) or ""
            name += ext
        return ProbeResult(
            url=resp.url, size=size, supports_ranges=ranges, filename=name, mime=mime,
            etag=resp.headers.get("ETag", ""), last_modified=resp.headers.get("Last-Modified", ""),
            status=code)
    finally:
        resp.close()


def _hung_up(exc: BaseException) -> bool:
    text = repr(exc)
    return "RemoteDisconnected" in text or "Connection aborted" in text or "ConnectionResetError" in text


def _retry_after(resp: requests.Response) -> float:
    try:
        return max(1.0, min(60.0, float(resp.headers.get("Retry-After", "5"))))
    except ValueError:
        return 5.0


class _Writer:
    """One handle per connection: positional writes, no shared lock."""

    def __init__(self, path: str):
        if hasattr(os, "pwrite"):
            self._fd = os.open(path, os.O_RDWR | getattr(os, "O_BINARY", 0))
            self._f = None
        else:
            self._fd = None
            self._f = open(path, "r+b", buffering=0)

    def write(self, offset: int, data: bytes) -> None:
        if self._fd is not None:
            view = memoryview(data)
            while view:
                n = os.pwrite(self._fd, view, offset)
                view, offset = view[n:], offset + n
        else:
            self._f.seek(offset)
            self._f.write(data)

    def close(self) -> None:
        try:
            if self._fd is not None:
                os.close(self._fd)
            elif self._f is not None:
                self._f.close()
        except OSError:
            pass


ProgressCallback = Callable[[DownloadItem], None]


class Downloader:
    """Downloads one DownloadItem. ``run`` blocks; call it from its own thread.

    ``on_progress`` is called about four times a second from the thread running ``run``.
    """

    def __init__(self, item: DownloadItem, on_progress: Optional[ProgressCallback] = None,
                 global_bucket: Optional[TokenBucket] = None, proxy: str = "",
                 user_agent: str = DEFAULT_UA, max_retries: int = 20,
                 on_exists: str = "rename"):
        self.item = item
        self.on_progress = on_progress
        self.global_bucket = global_bucket
        self.proxy = proxy or ""
        self.user_agent = user_agent or DEFAULT_UA
        self.max_retries = max(1, int(max_retries))
        self.on_exists = on_exists
        self._pause = threading.Event()
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._lock = threading.Lock()          # segments, claims, counters
        self._claimed: dict[int, int] = {}     # id(segment) -> thread that owns it
        self._workers: list[threading.Thread] = []
        self._meter = SpeedMeter()
        self._bucket = TokenBucket(item.speed_limit)
        self._fatal: Optional[BaseException] = None
        self._range_refused = False
        self._fail_streak = 0
        self._target = self._wanted_connections()
        self._throttled_until = 0.0
        self._throttled = False
        self._refusals = 0
        # Slow start: open a few connections, add more while the server keeps serving them.
        # Servers that limit connections or requests never see a burst; the rest reach full
        # width in a few seconds.
        self._ramp = RAMP_START
        self._ramp_at = 0.0
        self._last_save = 0.0

    # -- control ---------------------------------------------------------------------------
    def pause(self) -> None:
        self._pause.set()
        self._wake.set()

    def cancel(self) -> None:
        self._stop.set()
        self._wake.set()

    def set_speed_limit(self, rate: int) -> None:
        self.item.speed_limit = int(rate or 0)
        self._bucket.set_rate(self.item.speed_limit)

    def set_connections(self, n: int) -> None:
        self.item.connections = max(1, min(MAX_CONNECTIONS, int(n)))
        with self._lock:
            self._target = self._wanted_connections()
        self._wake.set()

    def _halted(self) -> bool:
        return self._pause.is_set() or self._stop.is_set() or self._fatal is not None

    def _wanted_connections(self) -> int:
        if not self.item.supports_ranges:
            return 1
        return max(1, min(MAX_CONNECTIONS, int(self.item.connections or 16)))

    # -- main ------------------------------------------------------------------------------
    def run(self) -> bool:
        """Returns True when the file is complete (and verified, when a checksum was given)."""
        item = self.item
        item.status = Status.DOWNLOADING
        item.error = ""
        item.started_at = item.started_at or time.time()
        self._emit()
        try:
            self._prepare()
            if self._halted():
                return self._finish_halted()
            ok = self._download()
            if self._range_refused and not self._halted():
                # The server lied about ranges: start again on one connection.
                item.supports_ranges = False
                item.segments = [Segment(0, item.size - 1 if item.size > 0 else UNKNOWN_END)]
                self._target = 1
                self._fail_streak = 0
                self._range_refused = False
                ok = self._download()
            if not ok:
                return self._finish_halted()
            return self._complete()
        except FatalHTTPError as exc:
            return self._fail(str(exc))
        except requests.RequestException as exc:
            return self._fail(_friendly(exc))
        except OSError as exc:
            return self._fail(f"Disk error: {exc.strerror or exc}")
        except Exception as exc:  # noqa: BLE001 - every failure is shown to the user
            return self._fail(f"{type(exc).__name__}: {exc}")

    def _finish_halted(self) -> bool:
        item = self.item
        item.speed, item.eta, item.active_connections = 0.0, -1, 0
        if self._fatal is not None:
            exc = self._fatal
            msg = str(exc) if isinstance(exc, FatalHTTPError) else _friendly(exc)
            return self._fail(msg)
        if self._stop.is_set():
            item.status = Status.CANCELLED
            self._emit()
            return False
        item.status = Status.PAUSED
        self._save_state()
        self._emit()
        return False

    def _fail(self, message: str) -> bool:
        item = self.item
        item.status = Status.ERROR
        item.error = message
        item.speed, item.eta, item.active_connections = 0.0, -1, 0
        self._save_state()
        self._emit()
        return False

    # -- preparation -----------------------------------------------------------------------
    def _session(self, pool: int = 2) -> requests.Session:
        it = self.item
        return make_session(self.user_agent, it.headers, it.cookies, self.proxy,
                            it.username, it.password, pool=pool)

    def _probe(self) -> ProbeResult:
        delay = 1.0
        # The browser's own identity, when the browser handed this over, is never replaced.
        can_switch = "user-agent" not in {k.lower() for k in self.item.headers}
        for attempt in range(5):
            try:
                with self._session(1) as s:
                    return probe(s, self.item.url)
            except ThrottledError as exc:
                if self._sleep(exc.retry_after):
                    raise
            except FatalHTTPError as exc:
                # Bot filters refuse a browser identity that lacks a real browser's other signals,
                # yet serve a client that says plainly what it is.
                if exc.code == 403 and can_switch and self.user_agent != PLAIN_UA:
                    self.user_agent = PLAIN_UA
                    continue
                raise
            except requests.ConnectionError as exc:
                if can_switch and self.user_agent != PLAIN_UA and _hung_up(exc):
                    # Dropped before any answer: try once more, saying plainly what we are.
                    self.user_agent = PLAIN_UA
                    continue
                if attempt == 4 or self._sleep(delay):
                    raise
                delay = min(delay * 2, 10)
            except requests.Timeout:
                if attempt == 4 or self._sleep(delay):
                    raise
                delay = min(delay * 2, 10)
        raise requests.ConnectionError("could not reach the server")

    def _prepare(self) -> None:
        item = self.item
        state = self._load_state()
        if state and not item.segments:
            item.segments = state["segments"]
            item.size = state.get("size", item.size)
            item.supports_ranges = state.get("supports_ranges", item.supports_ranges)
            item.etag = state.get("etag", item.etag)
            item.last_modified = state.get("last_modified", item.last_modified)

        resuming = bool(item.segments) and os.path.exists(item.part_path)
        if not resuming:
            item.segments = []
        pr = self._probe()
        if self._halted():
            return
        if resuming:
            changed = (
                (pr.size > 0 and item.size > 0 and pr.size != item.size)
                or (item.etag and pr.etag and _strip_weak(pr.etag) != _strip_weak(item.etag))
                or (item.last_modified and pr.last_modified and pr.last_modified != item.last_modified)
            )
            if changed or not pr.supports_ranges:
                # The file changed on the server, or it can no longer resume: start from zero.
                resuming = False
                item.segments = []
                item.downloaded = 0
        item.size = pr.size
        item.supports_ranges = pr.supports_ranges and pr.size > 0
        item.mime = pr.mime or item.mime
        item.etag, item.last_modified = pr.etag, pr.last_modified
        if not resuming:
            if not item.filename or item.filename == "download":
                item.filename = pr.filename
            item.filename = sanitize_filename(item.filename)
            if item.category in ("", "Other"):
                item.category = category_for(item.filename, item.mime)
            os.makedirs(item.folder or ".", exist_ok=True)
            if os.path.exists(item.dest_path) and self.on_exists != "overwrite":
                item.filename = os.path.basename(unique_path(item.dest_path))
            self._allocate()
            self._make_segments()
        self._target = self._wanted_connections()
        with self._lock:
            item.downloaded = sum(s.done for s in item.segments)
        self._save_state(force=True)

    def _allocate(self) -> None:
        path = self.item.part_path
        with open(path, "wb") as f:
            if self.item.size > 0:
                f.truncate(self.item.size)   # sparse on NTFS, APFS and ext4: instant

    def _make_segments(self) -> None:
        item = self.item
        if item.size == 0:
            item.segments = []
            return
        if not item.supports_ranges:
            end = item.size - 1 if item.size > 0 else UNKNOWN_END
            item.segments = [Segment(0, end)]
            return
        n = self._wanted_connections()
        n = max(1, min(n, item.size // MIN_STEAL or 1))
        base, rem = divmod(item.size, n)
        segs, start = [], 0
        for i in range(n):
            end = start + base - 1 + (1 if i < rem else 0)
            segs.append(Segment(start, end))
            start = end + 1
        item.segments = segs

    # -- downloading -----------------------------------------------------------------------
    def _download(self) -> bool:
        item = self.item
        if item.size == 0:
            return True
        self._workers = []
        self._spawn()
        while True:
            self._wake.wait(TICK)
            self._wake.clear()
            self._workers = [t for t in self._workers if t.is_alive()]
            self._update_progress()
            if self._halted():
                for t in self._workers:
                    t.join(timeout=READ_TIMEOUT + 5)
                self._update_progress()
                self._save_state(force=True)
                return False
            if self._range_refused:
                self._stop_workers_for_restart()
                return False
            if self._all_done():
                for t in self._workers:
                    t.join(timeout=2)
                self._update_progress()
                return True
            if not self._workers and not self._work_left():
                return self._all_done()
            self._spawn()
            self._save_state()
            self._emit()

    def _stop_workers_for_restart(self) -> None:
        self._pause.set()
        for t in self._workers:
            t.join(timeout=READ_TIMEOUT + 5)
        self._pause.clear()

    def _limit(self) -> int:
        return max(1, min(self._target, self._ramp))

    def _grow(self) -> None:
        """Open more connections while every open one is receiving and the server has not objected."""
        now = time.monotonic()
        if self._throttled or self._ramp >= self._target or now - self._ramp_at < RAMP_EVERY:
            return
        with self._lock:
            busy = len(self._claimed)
        if busy >= self._ramp and self._meter.speed() > 0:
            self._ramp += RAMP_STEP
            self._ramp_at = now

    def _spawn(self) -> None:
        if time.monotonic() < self._throttled_until:
            return
        self._grow()
        with self._lock:
            want = self._limit() - len([t for t in self._workers if t.is_alive()])
        for _ in range(max(0, want)):
            if not self._work_left():
                break
            t = threading.Thread(target=self._worker, daemon=True, name="deskget-conn")
            t.start()
            self._workers.append(t)

    def _work_left(self) -> bool:
        with self._lock:
            unclaimed = any(not s.is_done and id(s) not in self._claimed for s in self.item.segments)
            stealable = any(s.remaining > 2 * MIN_STEAL for s in self.item.segments if not s.is_done)
            return unclaimed or (stealable and self.item.supports_ranges)

    def _all_done(self) -> bool:
        with self._lock:
            return bool(self.item.segments) and all(s.is_done for s in self.item.segments)

    def _update_progress(self) -> None:
        item = self.item
        with self._lock:
            item.downloaded = sum(s.done for s in item.segments)
            item.active_connections = len(self._claimed)
        item.speed = self._meter.speed()
        if item.size > 0 and item.speed > 1:
            item.eta = max(0.0, (item.size - item.downloaded) / item.speed)
        else:
            item.eta = -1

    def _too_many(self) -> bool:
        with self._lock:
            return len(self._claimed) > self._limit()

    def _pick_segment(self) -> Optional[Segment]:
        """Claim the free range with the most bytes left, or steal half of the largest one."""
        with self._lock:
            if len(self._claimed) >= self._limit():
                return None
            seg = self._best_free()
            if seg is not None:
                self._claimed[id(seg)] = threading.get_ident()
                return seg
            if not self.item.supports_ranges:
                return None
            # A server that limits requests only gets new ones for big pieces.
            floor = 2 * MIN_STEAL if not self._throttled else 32 * MIN_STEAL
            victims = [s for s in self.item.segments if s.remaining > floor]
            if not victims:
                return None
            victim = max(victims, key=lambda s: s.remaining)
            # Leave the owner a whole chunk of slack so its read in flight stays its own.
            mid = victim.pos + victim.remaining // 2
            new = Segment(mid, victim.end)
            victim.end = mid - 1
            self.item.segments.append(new)
            self._claimed[id(new)] = threading.get_ident()
            return new

    def _best_free(self) -> Optional[Segment]:
        """The free piece to start on, chosen so each connection can read on with one request.

        Untouched free pieces that sit side by side form a stretch. A connection working just
        before a stretch will read on into it, so a new connection starts halfway along the
        longest stretch instead of next to its neighbour (caller holds the lock).
        """
        segs = sorted(self.item.segments, key=lambda s: s.start)
        best, best_bytes, best_led = None, -1, False
        i = 0
        while i < len(segs):
            s = segs[i]
            if s.is_done or id(s) in self._claimed:
                i += 1
                continue
            run = [s]
            j = i + 1
            while j < len(segs):
                n = segs[j]
                # Only untouched pieces can be read into from the one before.
                if n.is_done or id(n) in self._claimed or n.start != run[-1].end + 1 or n.pos != n.start:
                    break
                run.append(n)
                j += 1
            total = sum(x.remaining for x in run)
            prev = segs[i - 1] if i else None
            led = prev is not None and id(prev) in self._claimed and prev.end + 1 == s.start
            if total > best_bytes:
                best, best_bytes, best_led = run, total, led
            i += len(run)
        if best is None:
            return None
        if not best_led or len(best) == 1:
            return best[0]
        # Someone reads on into this stretch from the left: start at its byte midpoint.
        half, acc = best_bytes / 2, 0
        for x in best:
            acc += x.remaining
            if acc >= half:
                return x
        return best[-1]

    def _release(self, seg: Segment) -> None:
        with self._lock:
            if self._claimed.get(id(seg)) == threading.get_ident():
                del self._claimed[id(seg)]

    def _owns(self, seg: Segment) -> bool:
        return self._claimed.get(id(seg)) == threading.get_ident()

    def _worker(self) -> None:
        session = self._session()
        writer: Optional[_Writer] = None
        try:
            writer = _Writer(self.item.part_path)
            while not self._halted() and not self._range_refused:
                seg = self._pick_segment()
                if seg is None:
                    return
                try:
                    self._fetch(session, writer, seg)
                except FatalHTTPError as exc:
                    # Once the link has worked, a refusal on one connection is often one bad mirror
                    # behind a redirector; ask again a few times before calling the link dead.
                    with self._lock:
                        self._refusals += 1
                        refusals = self._refusals
                        self.item.retries += 1
                    if refusals > MAX_REFUSALS:
                        self._fatal = exc
                        self._wake.set()
                        return
                    self._release(seg)
                    if self._sleep(min(8.0, 0.5 * 2 ** refusals)):
                        return
                    continue
                except RangeRefusedError:
                    self._range_refused = True
                    self._wake.set()
                    return
                except ThrottledError as exc:
                    with self._lock:
                        # Keep the connections the server is serving; drop only this one.
                        working = len([k for k, owner in self._claimed.items()
                                       if owner != threading.get_ident()])
                        self._target = max(1, min(self._target - 1, working))
                        self._ramp = min(self._ramp, self._target)
                        self._throttled = True
                    self._throttled_until = time.monotonic() + exc.retry_after
                    self._release(seg)
                    return  # this connection goes away; the monitor brings one back later
                except (requests.RequestException, urllib3.exceptions.HTTPError, ConnectionError,
                        TimeoutError) as exc:
                    with self._lock:
                        self._fail_streak += 1
                        self.item.retries += 1
                        streak = self._fail_streak
                    if streak > self.max_retries:
                        self._fatal = exc
                        self._wake.set()
                        return
                    self._release(seg)
                    if self._sleep(min(30.0, 0.5 * 2 ** min(streak, 6))):
                        return
                    continue
                finally:
                    self._release(seg)
                if self._too_many():
                    return
        except OSError as exc:
            self._fatal = exc
            self._wake.set()
        finally:
            session.close()
            if writer is not None:
                writer.close()
            self._wake.set()

    def _fetch(self, session: requests.Session, writer: _Writer, seg: Segment) -> None:
        item = self.item
        headers = {}
        with self._lock:
            start = seg.pos if item.supports_ranges else 0
            req_end = seg.end
        if item.supports_ranges:
            # Open-ended: when this piece is done the same response can run straight on into the
            # next untouched piece (see _absorb_next), so one request often covers several pieces.
            # Servers that limit requests per minute see far fewer of them.
            headers["Range"] = f"bytes={start}-" if item.size > 0 else f"bytes={start}-{req_end}"
        resp = session.get(item.url, headers=headers, stream=True, allow_redirects=True,
                           timeout=(CONNECT_TIMEOUT, READ_TIMEOUT))
        try:
            code = resp.status_code
            if code in FATAL_CODES:
                raise FatalHTTPError(code, resp.reason or "")
            if code in THROTTLE_CODES:
                raise ThrottledError(_retry_after(resp))
            if code == 416:
                raise requests.HTTPError("HTTP 416: the server refused the byte range")
            if item.supports_ranges and code == 200:
                raise RangeRefusedError()
            if code not in (200, 206):
                raise requests.HTTPError(f"HTTP {code} {resp.reason or ''}".strip())
            if code == 206 and item.size > 0:
                # Mirror networks can answer each connection from a different server; a piece from
                # a server holding some other file would corrupt this one.
                m = _CONTENT_RANGE.search(resp.headers.get("Content-Range", ""))
                if m and (int(m.group(1)) != start or (m.group(3) != "*" and int(m.group(3)) != item.size)):
                    raise requests.HTTPError("a mirror answered with a different file; trying again")
            if not item.supports_ranges and seg.pos != 0:
                # A whole-file stream restarts at byte 0.
                with self._lock:
                    seg.pos = 0
            # The body starts at the byte we asked for, whatever happened to seg.pos since.
            offset = start
            raw = resp.raw
            cancelled = self._halted
            while True:
                if self._halted() or self._range_refused:
                    return
                chunk = raw.read(CHUNK, decode_content=False)
                if not chunk:
                    break
                with self._lock:
                    end = seg.end
                    if not self._owns(seg):
                        return
                if offset > end:
                    end = self._absorb_next(seg, offset)
                    if offset > end:
                        return  # finished, or the rest of this range was stolen
                if offset + len(chunk) - 1 > end:
                    tail = chunk[end - offset + 1:]
                    chunk = chunk[: end - offset + 1]
                else:
                    tail = b""
                self._bucket.consume(len(chunk), cancelled)
                if self.global_bucket is not None:
                    self.global_bucket.consume(len(chunk), cancelled)
                writer.write(offset, chunk)
                offset += len(chunk)
                with self._lock:
                    if not self._owns(seg):
                        return
                    seg.pos = max(seg.pos, offset)
                    self._fail_streak = 0
                    self._refusals = 0
                self._meter.add(len(chunk))
                if self._too_many():
                    return
                # The rest of this read belongs to the next piece(s): place every byte of it, or stop
                # this response, so the stream and `offset` never drift apart.
                while offset > end:
                    end = self._absorb_next(seg, offset)
                    if offset > end:
                        return
                    if not tail:
                        break
                    n = min(len(tail), end - offset + 1)
                    self._bucket.consume(n, cancelled)
                    if self.global_bucket is not None:
                        self.global_bucket.consume(n, cancelled)
                    writer.write(offset, tail[:n])
                    offset += n
                    tail = tail[n:]
                    with self._lock:
                        if not self._owns(seg):
                            return
                        seg.pos = max(seg.pos, offset)
                    self._meter.add(n)
                if tail:
                    return
        finally:
            resp.close()
        # The stream ended.
        if seg.pos <= seg.end:
            if item.size <= 0:
                with self._lock:           # unknown size: the end of the stream is the end of the file
                    seg.end = seg.pos - 1
                    item.size = seg.pos
            else:
                raise requests.ConnectionError("the connection closed before the range was complete")

    def _absorb_next(self, seg: Segment, offset: int) -> int:
        """Take over the untouched piece that starts right where this one ended; returns the new end."""
        if not self.item.supports_ranges or self.item.size <= 0:
            return seg.end
        with self._lock:
            if not self._owns(seg) or offset != seg.end + 1:
                return seg.end
            nxt = next((s for s in self.item.segments
                        if s is not seg and s.start == offset and s.pos == offset
                        and not s.is_done and id(s) not in self._claimed), None)
            if nxt is None:
                return seg.end
            seg.end = nxt.end
            self.item.segments.remove(nxt)
            return seg.end

    def _sleep(self, seconds: float) -> bool:
        """Sleep, waking early on pause or cancel. Returns True when halted."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if self._halted():
                return True
            time.sleep(min(0.2, end - time.monotonic()))
        return self._halted()

    # -- finishing -------------------------------------------------------------------------
    def _complete(self) -> bool:
        item = self.item
        item.speed, item.eta, item.active_connections = 0.0, -1, 0
        if item.size == 0 and not os.path.exists(item.part_path):
            open(item.part_path, "wb").close()
        if item.checksum:
            item.status = Status.VERIFYING
            self._emit()
            if not self._verify():
                return self._fail("The checksum does not match: the file is damaged or not the one expected")
        final = item.dest_path
        if os.path.exists(final):
            if self.on_exists == "overwrite":
                os.remove(final)
            else:
                final = unique_path(final)
                item.filename = os.path.basename(final)
        os.replace(item.part_path, final)
        item.downloaded = item.size if item.size > 0 else item.downloaded
        item.status = Status.COMPLETED
        item.completed_at = time.time()
        item.error = ""
        self._cleanup_state()
        self._emit()
        return True

    def _verify(self) -> bool:
        expected = (self.item.checksum or "").strip().lower()
        algo = "sha256"
        if ":" in expected:
            algo, expected = expected.split(":", 1)
        elif len(expected) == 32:
            algo = "md5"
        elif len(expected) == 40:
            algo = "sha1"
        elif len(expected) == 128:
            algo = "sha512"
        return hash_file(self.item.part_path, algo) == expected.strip()

    def _emit(self) -> None:
        if self.on_progress:
            try:
                self.on_progress(self.item)
            except Exception:  # noqa: BLE001 - a UI problem must never stop a download
                pass

    # -- resume state ----------------------------------------------------------------------
    def _save_state(self, force: bool = False) -> None:
        now = time.monotonic()
        if not force and now - self._last_save < SAVE_EVERY:
            return
        self._last_save = now
        item = self.item
        if not item.segments or not item.folder and not item.filename:
            return
        with self._lock:
            segs = [s.to_dict() for s in item.segments]
        data = {"version": 2, "url": item.url, "filename": item.filename, "size": item.size,
                "supports_ranges": item.supports_ranges, "segments": segs,
                "etag": item.etag, "last_modified": item.last_modified}
        try:
            tmp = item.state_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f)
            os.replace(tmp, item.state_path)
        except OSError:
            pass

    def _load_state(self) -> Optional[dict]:
        try:
            with open(self.item.state_path, encoding="utf-8") as f:
                data = json.load(f)
            data["segments"] = [Segment.from_dict(s) for s in data.get("segments", [])]
            return data
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def _cleanup_state(self) -> None:
        for path in (self.item.state_path, self.item.state_path + ".tmp"):
            try:
                os.remove(path)
            except OSError:
                pass


def _strip_weak(etag: str) -> str:
    return etag[2:] if etag.startswith("W/") else etag


def _friendly(exc: BaseException) -> str:
    if isinstance(exc, FatalHTTPError):
        return str(exc)
    if isinstance(exc, requests.exceptions.SSLError):
        return "The secure connection failed (the site's certificate was refused)"
    if isinstance(exc, requests.exceptions.ProxyError):
        return "The proxy refused the connection: check it in Settings, Connection"
    if isinstance(exc, requests.ConnectTimeout):
        return "The server did not answer: check your connection and try again"
    if isinstance(exc, requests.ConnectionError):
        text = str(exc)
        if "Name or service not known" in text or "getaddrinfo" in text or "NameResolution" in text:
            return "The server's name could not be found: check the link"
        return "The connection dropped: it resumes when you press Resume"
    if isinstance(exc, requests.Timeout):
        return "The server stopped sending data: it resumes when you press Resume"
    return f"{type(exc).__name__}: {exc}"
