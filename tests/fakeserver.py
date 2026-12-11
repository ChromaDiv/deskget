"""A configurable local HTTP server for the engine tests. No internet needed.

Files live in memory. Behaviour is chosen per path:

/file.bin            ranges, Content-Length, ETag
/noranges.bin        no ranges: 200 with the whole body to every request
/liar.bin            says Accept-Ranges but answers ranges with 200 and the whole body
/chunked.bin         no Content-Length, no ranges (size unknown until the end)
/slow.bin            ranges, each connection capped at ``SLOW_RATE`` bytes per second
/throttle.bin        ranges, the first ``THROTTLE_N`` range requests get 429
/expired.bin         403
/drop.bin            ranges, every connection drops after ``DROP_AFTER`` bytes
/mirrors.bin         ranges; every third range request after the probe gets 404 (a bad mirror)
/limited.bin         ranges, at most ``LIMIT_CONCURRENT`` requests at once; the rest get 429 (no Retry-After)
/page.html           an HTML page with links, for the grabber
"""
from __future__ import annotations

import hashlib
import http.server
import os
import re
import threading
import time

SLOW_RATE = 256 * 1024
THROTTLE_N = 3
DROP_AFTER = 300 * 1024
LIMIT_CONCURRENT = 2


class State:
    def __init__(self):
        self.files: dict[str, bytes] = {}
        self.etags: dict[str, str] = {}
        self.throttled = 0
        self.lock = threading.Lock()
        self.range_requests = 0
        self.connections_seen = 0
        self.limited_open = 0
        self.limited_refused = 0
        self.mirror_hits = 0

    def put(self, name: str, data: bytes) -> None:
        self.files[name] = data
        self.etags[name] = '"' + hashlib.md5(data).hexdigest()[:16] + '"'


def make_handler(state: State):
    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def do_HEAD(self):
            self._serve(head=True)

        def do_GET(self):
            self._serve(head=False)

        def _serve(self, head: bool):
            name = self.path.split("?")[0].lstrip("/")
            with state.lock:
                state.connections_seen += 1
            if name == "expired.bin":
                self._simple(403, b"forbidden")
                return
            if name == "page.html":
                body = state.files.get("page.html", b"")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if not head:
                    self.wfile.write(body)
                return
            data = state.files.get(name)
            if data is None:
                self._simple(404, b"not found")
                return
            size = len(data)
            rng = self.headers.get("Range")
            ranges_ok = name not in ("noranges.bin", "chunked.bin", "liar.bin")
            if rng and name == "throttle.bin":
                with state.lock:
                    if state.throttled < THROTTLE_N:
                        state.throttled += 1
                        self.send_response(429)
                        self.send_header("Retry-After", "1")
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        return
            if name == "mirrors.bin" and rng and not rng.startswith("bytes=0-"):
                with state.lock:
                    state.mirror_hits += 1
                    bad = state.mirror_hits % 3 == 0       # every third piece lands on a broken mirror
                if bad:
                    self.send_response(404)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
            if name == "limited.bin" and rng:
                with state.lock:
                    if state.limited_open >= LIMIT_CONCURRENT:
                        state.limited_refused += 1
                        refuse = True
                    else:
                        state.limited_open += 1
                        refuse = False
                if refuse:
                    self.send_response(429)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                try:
                    self._serve_range(name, data, rng, head)
                finally:
                    with state.lock:
                        state.limited_open -= 1
                return
            m = re.match(r"bytes=(\d*)-(\d*)$", rng or "")
            if ranges_ok and m:
                with state.lock:
                    state.range_requests += 1
                start = int(m.group(1) or 0)
                end = int(m.group(2)) if m.group(2) else size - 1
                if start >= size:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                end = min(end, size - 1)
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                body = data[start:end + 1]
            else:
                self.send_response(200)
                body = data
            self.send_header("Content-Type", "application/octet-stream")
            if name != "chunked.bin":
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Accept-Ranges", "bytes" if (ranges_ok or name == "liar.bin") else "none")
                self.send_header("ETag", state.etags[name])
            else:
                self.send_header("Connection", "close")
            self.send_header("Content-Disposition", f'attachment; filename="{name}"')
            self.end_headers()
            if head:
                return
            try:
                self._send_body(name, body)
            except (BrokenPipeError, ConnectionResetError):
                pass
            if name == "chunked.bin":
                self.close_connection = True

        def _serve_range(self, name: str, data: bytes, rng: str, head: bool):
            m = re.match(r"bytes=(\d*)-(\d*)$", rng)
            size = len(data)
            start = int(m.group(1) or 0)
            end = min(int(m.group(2)) if m.group(2) else size - 1, size - 1)
            with state.lock:
                state.range_requests += 1
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Content-Length", str(end - start + 1))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("ETag", state.etags[name])
            self.end_headers()
            if head:
                return
            body = data[start:end + 1]
            try:
                for i in range(0, len(body), 64 * 1024):   # a little slow, so connections overlap
                    self.wfile.write(body[i:i + 64 * 1024])
                    time.sleep(0.002)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def _send_body(self, name: str, body: bytes):
            if name == "slow.bin":
                step = 32 * 1024
                for i in range(0, len(body), step):
                    self.wfile.write(body[i:i + step])
                    time.sleep(step / SLOW_RATE)
                return
            if name == "drop.bin":
                self.wfile.write(body[:DROP_AFTER])
                self.close_connection = True
                self.connection.shutdown(2)
                return
            step = 256 * 1024
            for i in range(0, len(body), step):
                self.wfile.write(body[i:i + step])

        def _simple(self, code: int, body: bytes):
            self.send_response(code)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return Handler


class QuietServer(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        pass


def start(state: State) -> tuple[QuietServer, str]:
    srv = QuietServer(("127.0.0.1", 0), make_handler(state))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def random_bytes(n: int, seed: int = 1) -> bytes:
    # Fast, deterministic, incompressible enough.
    import random
    r = random.Random(seed)
    return r.randbytes(n)


if __name__ == "__main__":  # manual use: python tests/fakeserver.py
    st = State()
    st.put("file.bin", random_bytes(50 * 1024 * 1024))
    srv, base = start(st)
    print(base)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    os._exit(0)
