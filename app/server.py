"""The local HTTP server between the core and the interface.

* Serves the interface (``app/ui``) and a JSON API under ``/api``.
* Live updates go out as server-sent events on ``/api/events``, four times a second, carrying
  only what changed.
* Every API call needs the token the app made at start-up (a header, or ``?t=`` for the event
  stream), and only a local Host header is accepted, so web pages in a browser cannot drive it.
"""
from __future__ import annotations

import json
import mimetypes
import os
import secrets
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional
from urllib.parse import parse_qs, urlparse

from .core import App

UI_DIR = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                      "app", "ui")
MAX_BODY = 2 * 1024 * 1024


class Server:
    def __init__(self, app: App, host: str = "127.0.0.1", port: int = 0, token: Optional[str] = None,
                 allow_hosts: Optional[set[str]] = None):
        self.app = app
        self.token = token or secrets.token_urlsafe(24)
        self.allow_hosts = {"127.0.0.1", "localhost"} | (allow_hosts or set())
        self.httpd = _HTTPServer((host, port), _make_handler(self))
        self.port = self.httpd.server_address[1]
        self.host = host
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True, name="deskget-http")

    def start(self) -> None:
        self.thread.start()

    def stop(self) -> None:
        self.httpd.shutdown()

    def url(self, host: Optional[str] = None) -> str:
        return f"http://{host or '127.0.0.1'}:{self.port}/?t={self.token}"


class _HTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def handle_error(self, request, client_address):
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionResetError, BrokenPipeError, ConnectionAbortedError)):
            return
        super().handle_error(request, client_address)


def _make_handler(server: Server):
    app = server.app

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "DeskGet"

        def log_message(self, *args):
            pass

        # -- plumbing ------------------------------------------------------------------------
        def _host_ok(self) -> bool:
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
            return host in server.allow_hosts

        def _token_ok(self, query: dict) -> bool:
            tok = self.headers.get("X-DDM-Token") or (query.get("t") or [""])[0]
            return secrets.compare_digest(str(tok), server.token)

        def _json(self, code: int, data) -> None:
            body = json.dumps(data, separators=(",", ":")).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _body(self) -> dict:
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0:
                return {}
            if n > MAX_BODY:
                raise ValueError("Request too large")
            data = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
            if not isinstance(data, dict):
                raise ValueError("Expected a JSON object")
            return data

        # -- routes --------------------------------------------------------------------------
        def do_GET(self):
            if not self._host_ok():
                self._json(403, {"error": "forbidden host"})
                return
            u = urlparse(self.path)
            q = parse_qs(u.query)
            if u.path.startswith("/api/"):
                if not self._token_ok(q):
                    self._json(401, {"error": "bad token"})
                    return
                if u.path == "/api/ping":
                    self._json(200, {"ok": True, "app": "deskdm"})
                elif u.path == "/api/state":
                    self._json(200, app.full_state())
                elif u.path == "/api/events":
                    self._events(q)
                elif u.path == "/api/export":
                    which = (q.get("which") or ["all"])[0]
                    links = [i.url for i in app.manager.items
                             if which == "all" or (which == "unfinished" and i.status.value != "Completed")]
                    self._json(200, {"text": "\n".join(links)})
                else:
                    self._json(404, {"error": "not found"})
                return
            self._static(u.path)

        def do_POST(self):
            if not self._host_ok():
                self._json(403, {"error": "forbidden host"})
                return
            u = urlparse(self.path)
            if not self._token_ok(parse_qs(u.query)):
                self._json(401, {"error": "bad token"})
                return
            try:
                data = self._body()
                result = self._post(u.path, data)
                self._json(200, result if result is not None else {"ok": True})
            except KeyError as exc:
                self._json(404, {"error": str(exc).strip("'\"")})
            except (ValueError, TypeError) as exc:
                self._json(400, {"error": str(exc)})
            except Exception as exc:  # noqa: BLE001 - shown to the user, logged for us
                traceback.print_exc()
                self._json(500, {"error": _short(exc)})

        def _post(self, path: str, d: dict):
            if path == "/api/probe":
                cookies = d.get("cookies") if isinstance(d.get("cookies"), dict) else None
                return app.probe_url(d.get("url", ""), d.get("headers") or None,
                                     d.get("username", ""), d.get("password", ""), cookies)
            if path == "/api/add":
                return {"ids": app.add(d)}
            if path == "/api/action":
                app.action(list(d.get("ids") or []), str(d.get("action", "")), d.get("arg"))
                return None
            if path == "/api/item":
                app.update_item(str(d.get("id", "")), d)
                return None
            if path == "/api/open":
                return {"ok": app.open_item(str(d.get("id", "")), str(d.get("what", "file")))}
            if path == "/api/clear":
                return {"removed": app.clear(str(d.get("which", "completed")))}
            if path == "/api/settings":
                return {"settings": app.save_settings(d)}
            if path == "/api/queue":
                app.queue_action(d)
                return {"queues": app.queue_views()}
            if path == "/api/after-all":
                app.set_after_all(str(d.get("action", "nothing")))
                return None
            if path == "/api/cancel-power":
                app.cancel_power()
                return None
            if path == "/api/grab":
                return app.grab(d.get("url", ""), int(d.get("depth") or 0))
            if path == "/api/expand":
                return {"urls": app.expand(d.get("pattern", ""))}
            if path == "/api/pause-all":
                app.manager.pause_all()
                return None
            if path == "/api/resume-all":
                app.manager.resume_all()
                return None
            if path == "/api/external":
                return app.external(d)
            if path == "/api/offer-done":
                app.offer_done(str(d.get("id", "")))
                return None
            if path == "/api/tool":
                app.get_tool(str(d.get("name", "")))
                return None
            if path == "/api/popup":
                kind, pid = str(d.get("kind", "")), str(d.get("id", ""))
                if kind not in ("offer", "progress") or not pid:
                    raise ValueError("bad popup")
                if not app.on_popup:
                    return {"ok": False}
                app.on_popup(kind, pid)
                return {"ok": True}
            if path == "/api/show":
                if app.on_show_window:
                    app.on_show_window()
                return None
            if path == "/api/quit":
                threading.Timer(0.2, lambda: app.on_quit and app.on_quit()).start()
                return None
            if path == "/api/open-folder":
                from . import system
                if d.get("which") == "extension":
                    folder = system.install_extension_folder() or ""
                    if not folder:
                        raise ValueError("The browser extension is missing from this copy of DeskGet")
                    return {"ok": system.open_file(folder), "path": folder}
                folder = str(app.settings["default_folder"])
                os.makedirs(folder, exist_ok=True)
                return {"ok": system.open_file(folder)}
            if path == "/api/clipboard":
                # Offer the copied text in the Add dialog only when it is a link.
                from . import system
                text = (system.read_clipboard() or "").strip()
                first = text.split()[0] if text else ""
                ok = first.lower().startswith(("http://", "https://")) and len(first) < 8192
                return {"url": first if ok else ""}
            if path == "/api/open-url":
                url = str(d.get("url", ""))
                allowed = ("https://mymaclab.com/", "https://github.com/ChromaDiv/")
                if not url.startswith(allowed):
                    raise ValueError("Only DeskGet's own pages open from here")
                import webbrowser
                webbrowser.open(url)
                return None
            raise KeyError("Unknown request")

        def _events(self, q: dict) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            seq = int((q.get("seq") or ["0"])[0] or 0)
            ev = int((q.get("ev") or ["0"])[0] or 0)
            last_beat = 0.0
            try:
                while True:
                    ch = app.changes_since(seq, ev)
                    now = time.monotonic()
                    if ch["seq"] != seq or ch["items"] or ch["removed"] or ch["events"] or now - last_beat > 1.0:
                        seq, ev = ch["seq"], ch["event_seq"]
                        payload = json.dumps(ch, separators=(",", ":"))
                        self.wfile.write(f"data: {payload}\n\n".encode())
                        self.wfile.flush()
                        last_beat = now
                    time.sleep(0.25)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                return

        def _static(self, path: str) -> None:
            if path in ("", "/"):
                path = "/index.html"
            full = os.path.normpath(os.path.join(UI_DIR, path.lstrip("/")))
            if not full.startswith(os.path.normpath(UI_DIR) + os.sep) or not os.path.isfile(full):
                self._json(404, {"error": "not found"})
                return
            ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
            if full.endswith(".js"):
                ctype = "text/javascript"
            with open(full, "rb") as f:
                body = f.read()
            self.send_response(200)
            self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith("text") else ""))
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; img-src 'self' https: data:; style-src 'self' 'unsafe-inline'; "
                             "script-src 'self'; connect-src 'self'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

    return Handler


def _short(exc: BaseException) -> str:
    text = str(exc) or type(exc).__name__
    return text[:300]
