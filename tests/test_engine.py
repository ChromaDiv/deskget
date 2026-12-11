"""Engine tests against a local server: segmentation, stealing, resume, failures, limits."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.engine import Downloader, SpeedMeter, TokenBucket, make_session, probe  # noqa: E402
from app.models import DownloadItem, Segment, Status, category_for  # noqa: E402
from app.utils import (filename_from_url, format_size, format_speed, sanitize_filename,  # noqa: E402
                       unique_path)
from tests import fakeserver  # noqa: E402

MB = 1024 * 1024


class TestUtils(unittest.TestCase):
    def test_format(self):
        self.assertEqual(format_size(0), "0 B")
        self.assertEqual(format_size(1536), "1.50 KB")
        self.assertEqual(format_size(-1), "—")
        self.assertEqual(format_speed(0), "—")

    def test_sanitize(self):
        self.assertEqual(sanitize_filename('a<b":c?.txt'), "a_b__c_.txt")
        self.assertEqual(sanitize_filename("CON.txt"), "_CON.txt")
        self.assertEqual(sanitize_filename(""), "download")

    def test_filename_from_headers(self):
        self.assertEqual(filename_from_url("https://x.y/a/b.zip?x=1"), "b.zip")
        self.assertEqual(filename_from_url("https://x.y/", 'attachment; filename="r e.pdf"'), "r e.pdf")
        self.assertEqual(filename_from_url("https://x.y/", "attachment; filename*=UTF-8''%C3%A9t%C3%A9.txt"),
                         "été.txt")

    def test_category(self):
        self.assertEqual(category_for("movie.mp4"), "Video")
        self.assertEqual(category_for("x", "application/pdf"), "Documents")
        self.assertEqual(category_for("weird.xyz"), "Other")

    def test_unique_path(self):
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, "a.tar.gz")
            self.assertEqual(unique_path(p), p)
            open(p, "w").close()
            self.assertEqual(os.path.basename(unique_path(p)), "a (1).tar.gz")
        finally:
            shutil.rmtree(d)

    def test_segment(self):
        s = Segment(10, 19)
        self.assertEqual((s.pos, s.total, s.remaining, s.done), (10, 10, 10, 0))
        s.pos = 20
        self.assertTrue(s.is_done)


class TestLimiters(unittest.TestCase):
    def test_unlimited(self):
        TokenBucket(0).consume(10 ** 9)

    def test_rate(self):
        b = TokenBucket(1 * MB)
        t = time.monotonic()
        for _ in range(8):
            b.consume(256 * 1024)
        self.assertGreater(time.monotonic() - t, 1.5)

    def test_meter(self):
        m = SpeedMeter()
        m.add(MB)
        self.assertGreater(m.speed(), 0)


class EngineCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.state = fakeserver.State()
        cls.data = fakeserver.random_bytes(24 * MB)
        for name in ("file.bin", "noranges.bin", "liar.bin", "chunked.bin", "throttle.bin", "drop.bin", "limited.bin", "mirrors.bin"):
            cls.state.put(name, cls.data)
        cls.state.put("slow.bin", cls.data[: 6 * MB])
        cls.state.put("small.bin", b"hello world")
        cls.state.put("empty.bin", b"")
        cls.srv, cls.base = fakeserver.start(cls.state)

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="ddm-test-")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def item(self, name: str, **kw) -> DownloadItem:
        return DownloadItem(url=f"{self.base}/{name}", folder=self.dir, **kw)

    def check_file(self, item: DownloadItem, data: bytes):
        self.assertEqual(item.status, Status.COMPLETED, item.error)
        with open(item.dest_path, "rb") as f:
            got = f.read()
        self.assertEqual(len(got), len(data))
        self.assertEqual(hashlib.sha256(got).hexdigest(), hashlib.sha256(data).hexdigest())
        self.assertFalse(os.path.exists(item.part_path))
        self.assertFalse(os.path.exists(item.state_path))


class TestEngine(EngineCase):
    def test_probe(self):
        with make_session() as s:
            pr = probe(s, f"{self.base}/file.bin")
        self.assertEqual(pr.size, len(self.data))
        self.assertTrue(pr.supports_ranges)
        self.assertEqual(pr.filename, "file.bin")
        with make_session() as s:
            pr = probe(s, f"{self.base}/noranges.bin")
        self.assertFalse(pr.supports_ranges)

    def test_segmented(self):
        it = self.item("file.bin", connections=16)
        self.assertTrue(Downloader(it).run())
        self.check_file(it, self.data)
        self.assertGreater(len(it.segments), 1)

    def test_one_connection(self):
        it = self.item("file.bin", connections=1)
        self.assertTrue(Downloader(it).run())
        self.check_file(it, self.data)

    def test_no_ranges(self):
        it = self.item("noranges.bin", connections=16)
        self.assertTrue(Downloader(it).run())
        self.check_file(it, self.data)
        self.assertFalse(it.supports_ranges)

    def test_server_lies_about_ranges(self):
        it = self.item("liar.bin", connections=8)
        self.assertTrue(Downloader(it).run())
        self.check_file(it, self.data)

    def test_unknown_size(self):
        it = self.item("chunked.bin")
        self.assertTrue(Downloader(it).run())
        self.check_file(it, self.data)
        self.assertEqual(it.size, len(self.data))

    def test_small_and_empty(self):
        it = self.item("small.bin")
        self.assertTrue(Downloader(it).run())
        self.check_file(it, b"hello world")
        it = self.item("empty.bin")
        self.assertTrue(Downloader(it).run(), it.error)
        self.check_file(it, b"")

    def test_throttle_backs_off(self):
        self.state.throttled = 0
        it = self.item("throttle.bin", connections=8)
        self.assertTrue(Downloader(it).run())
        self.check_file(it, self.data)

    def test_server_that_limits_connections(self):
        # Like real mirrors: two at once, 429 for the rest. The download must finish, intact, and quickly.
        self.state.limited_refused = 0
        it = self.item("limited.bin", connections=16)
        t = time.monotonic()
        self.assertTrue(Downloader(it).run(), it.error)
        self.check_file(it, self.data)
        self.assertLess(time.monotonic() - t, 20)

    def test_one_connection_reads_on_through_pieces(self):
        # Pieces left from an earlier run are read in one request when they sit side by side.
        before = self.state.range_requests
        it = self.item("file.bin", connections=1, filename="file.bin")
        it.size = len(self.data)
        it.supports_ranges = True
        step = len(self.data) // 6
        it.segments = [Segment(i * step, (i + 1) * step - 1 if i < 5 else len(self.data) - 1) for i in range(6)]
        open(it.part_path, "wb").close()
        os.truncate(it.part_path, len(self.data))
        self.assertTrue(Downloader(it).run(), it.error)
        self.check_file(it, self.data)
        self.assertLessEqual(self.state.range_requests - before, 3)   # probe + one or two reads, not six

    def test_a_bad_mirror_does_not_end_the_download(self):
        it = self.item("mirrors.bin", connections=8)
        self.assertTrue(Downloader(it).run(), it.error)
        self.check_file(it, self.data)

    def test_drops_are_retried(self):
        it = self.item("drop.bin", connections=8)
        self.assertTrue(Downloader(it, max_retries=400).run(), it.error)
        self.check_file(it, self.data)

    def test_expired_link(self):
        it = self.item("expired.bin")
        self.assertFalse(Downloader(it).run())
        self.assertEqual(it.status, Status.ERROR)
        self.assertIn("403", it.error)

    def test_existing_file_is_kept(self):
        open(os.path.join(self.dir, "small.bin"), "wb").write(b"mine")
        it = self.item("small.bin")
        self.assertTrue(Downloader(it).run())
        self.assertEqual(it.filename, "small (1).bin")
        self.assertEqual(open(os.path.join(self.dir, "small.bin"), "rb").read(), b"mine")

    def test_checksum(self):
        good = hashlib.sha256(self.data).hexdigest()
        it = self.item("file.bin", checksum="sha256:" + good)
        self.assertTrue(Downloader(it).run())
        it = self.item("file.bin", checksum="0" * 64, filename="bad.bin")
        self.assertFalse(Downloader(it).run())
        self.assertIn("checksum", it.error.lower())

    def test_pause_and_resume(self):
        it = self.item("slow.bin", connections=4)
        dl = Downloader(it)
        t = threading.Thread(target=dl.run)
        t.start()
        time.sleep(1.5)
        dl.pause()
        t.join(10)
        self.assertEqual(it.status, Status.PAUSED)
        self.assertTrue(os.path.exists(it.state_path))
        done_before = it.downloaded
        self.assertGreater(done_before, 0)
        self.assertLess(done_before, 6 * MB)
        # A fresh item, as after an app restart: the state file carries the progress.
        again = DownloadItem(url=it.url, folder=it.folder, filename=it.filename)
        seen = []
        dl2 = Downloader(again, on_progress=lambda x: seen.append(x.downloaded))
        self.assertTrue(dl2.run(), again.error)
        self.assertGreaterEqual(min(x for x in seen if x > 0), done_before - 1)
        self.check_file(again, self.data[: 6 * MB])

    def test_changed_file_restarts(self):
        it = self.item("slow.bin", connections=2)
        dl = Downloader(it)
        t = threading.Thread(target=dl.run)
        t.start()
        time.sleep(1.0)
        dl.pause()
        t.join(10)
        new = fakeserver.random_bytes(6 * MB, seed=7)
        self.state.put("slow.bin", new)
        try:
            again = DownloadItem(url=it.url, folder=it.folder, filename=it.filename)
            self.assertTrue(Downloader(again).run())
            self.check_file(again, new)
        finally:
            self.state.put("slow.bin", self.data[: 6 * MB])

    def test_stealing_beats_one_connection(self):
        # Each connection is capped at 256 KB/s: 8 connections must be several times faster.
        it1 = self.item("slow.bin", connections=1, filename="one.bin")
        t = time.monotonic()
        dl = Downloader(it1)
        th = threading.Thread(target=dl.run)
        th.start()
        time.sleep(3)
        dl.pause()
        th.join(10)
        one_rate = it1.downloaded / (time.monotonic() - t)
        it8 = self.item("slow.bin", connections=8, filename="eight.bin")
        t = time.monotonic()
        self.assertTrue(Downloader(it8).run())
        eight_rate = len(self.data[: 6 * MB]) / (time.monotonic() - t)
        self.assertGreater(eight_rate, one_rate * 4)

    def test_speed_limit(self):
        it = self.item("file.bin", speed_limit=4 * MB, connections=8)
        t = time.monotonic()
        dl = Downloader(it)
        th = threading.Thread(target=dl.run)
        th.start()
        time.sleep(2.5)
        rate = it.downloaded / (time.monotonic() - t)
        dl.cancel()
        th.join(10)
        self.assertLess(rate, 6 * MB)

    def test_state_file(self):
        it = self.item("slow.bin", connections=3)
        dl = Downloader(it)
        th = threading.Thread(target=dl.run)
        th.start()
        time.sleep(3)   # longer than SAVE_EVERY: a crash now still keeps progress
        with open(it.state_path) as f:
            st = json.load(f)
        self.assertEqual(st["size"], 6 * MB)
        dl.cancel()
        th.join(10)


if __name__ == "__main__":
    unittest.main()
