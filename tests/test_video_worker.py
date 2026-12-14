"""yt-dlp runs in a worker process, so the window stays responsive. Checked end to end here."""
import functools
import http.server
import os
import threading

from app import video
from app.models import DownloadItem, Status


class _Mgr:
    def __init__(self):
        self.calls = 0

    def _changed(self, item):
        self.calls += 1


class _Job:
    def __init__(self):
        self.paused = threading.Event()
        self.cancelled = threading.Event()
        self.manager = _Mgr()


def _serve(folder):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=folder)
    handler.log_message = lambda *a: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def test_probe_error_comes_back_in_words(tmp_path):
    try:
        video.probe("http://127.0.0.1:9/nothing-here.mp4")
    except RuntimeError as exc:
        assert str(exc)            # a message, not a crash or a hang
    else:
        raise AssertionError("expected an error")


def test_worker_downloads_a_video_file(tmp_path):
    src = tmp_path / "site"
    src.mkdir()
    (src / "clip.mp4").write_bytes(os.urandom(300_000))
    srv = _serve(str(src))
    try:
        out = tmp_path / "out"
        item = DownloadItem(url=f"http://127.0.0.1:{srv.server_port}/clip.mp4", folder=str(out),
                            filename="", kind="video")
        item.video_format = "b"
        job = _Job()
        ok = video.run(item, job)
        assert ok, item.error
        assert item.status == Status.COMPLETED
        saved = [p for p in out.iterdir() if p.suffix == ".mp4"]
        assert saved and saved[0].stat().st_size == 300_000
        assert item.filename == saved[0].name
    finally:
        srv.shutdown()


class _Slow(http.server.BaseHTTPRequestHandler):
    SIZE = 8 * 1024 * 1024

    def log_message(self, *a):
        pass

    def do_HEAD(self):
        self._head()

    def _head(self):
        self.send_response(200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Content-Length", str(self.SIZE))
        self.end_headers()

    def do_GET(self):
        import time
        self._head()
        try:
            for _ in range(self.SIZE // 65536):
                self.wfile.write(b"\0" * 65536)
                time.sleep(0.05)
        except OSError:
            pass


def test_pause_stops_the_worker_quickly(tmp_path):
    import time
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Slow)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        item = DownloadItem(url=f"http://127.0.0.1:{srv.server_port}/long.mp4", folder=str(tmp_path),
                            filename="", kind="video")
        item.video_format = "b"
        job = _Job()
        result = {}
        t = threading.Thread(target=lambda: result.setdefault("ok", video.run(item, job)))
        t.start()
        deadline = time.monotonic() + 30
        while item.downloaded <= 0 and time.monotonic() < deadline:
            time.sleep(0.1)
        assert item.downloaded > 0, "no progress came back from the worker"
        job.paused.set()
        t0 = time.monotonic()
        t.join(15)
        assert not t.is_alive()
        assert time.monotonic() - t0 < 5
        assert result["ok"] is False and item.status == Status.PAUSED
    finally:
        srv.shutdown()


def test_a_spare_worker_is_used_and_replaced(tmp_path):
    video.warm()
    try:
        first = video._spare
        assert first and first[1].poll() is None
        try:
            video.probe("http://127.0.0.1:9/nothing-here.mp4")
        except RuntimeError:
            pass
        import time
        for _ in range(50):                      # a new spare is started for the next job
            if video._spare and video._spare is not first:
                break
            time.sleep(0.1)
        assert video._spare and video._spare is not first
    finally:
        video.stop_spare()
    assert video._spare is None
