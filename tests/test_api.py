"""The local API the window talks to: auth, adding, live state, queues, grabber, settings."""
from __future__ import annotations

import json
import os
import tempfile
import time
import unittest
import urllib.error
import urllib.request

from app.core import App
from app.server import Server
from tests import fakeserver


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = fakeserver.State()
        cls.data = fakeserver.random_bytes(6 * 1024 * 1024, seed=7)
        cls.files.put("file.bin", cls.data)
        cls.files.put("slow.bin", fakeserver.random_bytes(8 * 1024 * 1024, seed=8))
        cls.files.put("page.html", b'<html><body><a href="/file.bin">The file</a> <a href="/slow.bin">slow</a>'
                                    b' <a href="/notes.txt">notes</a> <a href="https://elsewhere.example/x.zip">x</a></body></html>')
        cls.srv, cls.base = fakeserver.start(cls.files)

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = os.path.join(self.tmp.name, "home")
        self.dl = os.path.join(self.tmp.name, "dl")
        self.app = App(home=self.home)
        self.app.settings.update({"default_folder": self.dl, "clipboard_monitoring": False})
        self.app.start()
        self.server = Server(self.app, token="t0k")
        self.server.start()
        self.url = f"http://127.0.0.1:{self.server.port}"

    def tearDown(self):
        self.app.shutdown()
        self.server.stop()
        self.tmp.cleanup()

    # -- helpers
    def call(self, path, body=None, token="t0k", host=None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["X-DDM-Token"] = token
        if host:
            headers["Host"] = host
        req = urllib.request.Request(self.url + path, data=None if body is None else json.dumps(body).encode(),
                                     headers=headers, method="GET" if body is None else "POST")
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def wait_status(self, item_id, want, timeout=30):
        end = time.time() + timeout
        while time.time() < end:
            _, st = self.call("/api/state")
            it = next((i for i in st["items"] if i["id"] == item_id), None)
            if it and it["status"] in want:
                return it
            time.sleep(0.1)
        self.fail(f"{item_id} never reached {want}: {it}")

    # -- tests
    def test_token_and_host_are_checked(self):
        self.assertEqual(self.call("/api/state", token="")[0], 401)
        self.assertEqual(self.call("/api/state", token="wrong")[0], 401)
        self.assertEqual(self.call("/api/state", host="evil.example")[0], 403)
        self.assertEqual(self.call("/api/state")[0], 200)

    def test_probe_reports_size_name_and_resume(self):
        code, d = self.call("/api/probe", {"url": self.base + "/file.bin"})
        self.assertEqual(code, 200)
        self.assertEqual(d["size"], len(self.data))
        self.assertEqual(d["filename"], "file.bin")
        self.assertTrue(d["resumable"])

    def test_add_downloads_and_file_is_exact(self):
        _, r = self.call("/api/add", {"urls": [self.base + "/file.bin"], "start": "now"})
        it = self.wait_status(r["ids"][0], {"Completed", "Error"})
        self.assertEqual(it["status"], "Completed", it.get("error"))
        with open(it["path"], "rb") as f:
            self.assertEqual(f.read(), self.data)

    def test_bad_link_is_refused_with_a_reason(self):
        code, d = self.call("/api/add", {"urls": ["ftp://nope"]})
        self.assertEqual(code, 400)
        self.assertIn("link", d["error"].lower())

    def test_later_waits_in_queue_until_started(self):
        _, r = self.call("/api/add", {"urls": [self.base + "/file.bin"], "start": "later", "queue": "main"})
        time.sleep(1.0)
        _, st = self.call("/api/state")
        self.assertEqual(next(i for i in st["items"] if i["id"] == r["ids"][0])["status"], "Queued")
        self.call("/api/queue", {"action": "start", "id": "main"})
        self.assertEqual(self.wait_status(r["ids"][0], {"Completed"})["status"], "Completed")

    def test_pause_and_resume_keep_bytes(self):
        _, r = self.call("/api/add", {"urls": [self.base + "/slow.bin"], "start": "now", "connections": 2})
        item_id = r["ids"][0]
        self.wait_status(item_id, {"Downloading"})
        time.sleep(1.5)
        self.call("/api/action", {"ids": [item_id], "action": "pause"})
        it = self.wait_status(item_id, {"Paused"})
        self.assertGreater(it["downloaded"], 0)
        self.call("/api/action", {"ids": [item_id], "action": "resume"})
        self.assertEqual(self.wait_status(item_id, {"Downloading", "Completed"})["status"] in ("Downloading", "Completed"), True)
        self.call("/api/action", {"ids": [item_id], "action": "delete"})

    def test_grab_finds_same_site_files(self):
        code, d = self.call("/api/grab", {"url": self.base + "/page.html", "depth": 0})
        self.assertEqual(code, 200)
        names = sorted(f["name"] for f in d["files"])
        self.assertIn("file.bin", names)
        self.assertIn("slow.bin", names)

    def test_expand_ranges(self):
        _, d = self.call("/api/expand", {"pattern": "http://h/img[01-03].jpg"})
        self.assertEqual(d["urls"], ["http://h/img01.jpg", "http://h/img02.jpg", "http://h/img03.jpg"])

    def test_settings_are_typed_and_saved(self):
        _, d = self.call("/api/settings", {"max_connections": "24", "theme": "light"})
        self.assertEqual(d["settings"]["max_connections"], 24)
        with open(os.path.join(self.home, "settings.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["theme"], "light")

    def test_open_url_only_opens_own_pages(self):
        code, _ = self.call("/api/open-url", {"url": "file:///etc/passwd"})
        self.assertEqual(code, 400)

    def test_browser_offer_waits_for_confirmation(self):
        _, r = self.call("/api/external", {"url": self.base + "/file.bin", "filename": "file.bin"})
        self.assertEqual(r["status"], "ok")
        _, st = self.call("/api/state")
        self.assertEqual(len(st["offers"]), 1)
        self.assertEqual(st["items"], [])          # nothing starts until the user says so
        self.call("/api/offer-done", {"id": st["offers"][0]["id"]})
        _, st = self.call("/api/state")
        self.assertEqual(st["offers"], [])

    def test_browser_grab_opens_the_grabber_and_adds_nothing(self):
        _, r = self.call("/api/external", {"url": self.base + "/page.html", "kind": "grab"})
        self.assertEqual(r["status"], "ok")
        events = self.app.changes_since(0, 0)["events"]
        self.assertIn({"type": "grab", "url": self.base + "/page.html"}, events)
        _, st = self.call("/api/state")
        self.assertEqual(st["items"], [])
        self.assertEqual(st["offers"], [])


if __name__ == "__main__":
    unittest.main()
