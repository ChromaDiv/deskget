"""The browser helper (native messaging host), driven over its real stdio protocol."""
from __future__ import annotations

import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest

from app.core import App
from app.server import Server
from app import system

HOST = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "native_host.py")


def talk(home: str, *messages: dict) -> list[dict]:
    env = dict(os.environ, DESKDM_HOME=home)
    proc = subprocess.Popen([sys.executable, "-I", HOST], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env)
    out = []
    try:
        for m in messages:
            raw = json.dumps(m).encode()
            proc.stdin.write(struct.pack("<I", len(raw)) + raw)
            proc.stdin.flush()
            n = struct.unpack("<I", proc.stdout.read(4))[0]
            out.append(json.loads(proc.stdout.read(n)))
    finally:
        proc.stdin.close()
        proc.wait(timeout=10)
    return out


class HostTest(unittest.TestCase):
    def test_ping_config_and_bad_link(self):
        with tempfile.TemporaryDirectory() as home:
            with open(os.path.join(home, "settings.json"), "w") as f:
                json.dump({"browser_types": "zip iso", "skip_sites": "mail.example"}, f)
            ping, cfg, bad = talk(home, {"type": "ping"}, {"type": "config"}, {"url": "javascript:alert(1)"})
        self.assertEqual(ping["status"], "ok")
        self.assertFalse(ping["running"])
        self.assertEqual(cfg["config"]["browser_types"], "zip iso")
        self.assertEqual(bad["status"], "error")

    def test_not_running_leaves_job_in_inbox_and_says_so(self):
        with tempfile.TemporaryDirectory() as home:
            (reply,) = talk(home, {"url": "https://example.com/a.zip", "cookies": {"s": "1"}})
            jobs = os.listdir(os.path.join(home, "inbox"))
        # No DeskGet next to the script here, so it cannot be started: the extension must keep the download.
        self.assertEqual(reply["status"], "error")
        self.assertEqual(len(jobs), 1)

    def test_running_app_gets_the_offer_directly(self):
        with tempfile.TemporaryDirectory() as home:
            app = App(home=home)
            app.start()
            srv = Server(app)
            srv.start()
            system.write_instance(srv.port, srv.token)
            try:
                (reply,) = talk(home, {"url": "https://example.com/b.iso", "filename": "b.iso",
                                       "cookies": {"session": "abc"}})
                self.assertEqual(reply, {"status": "ok", "delivered": "app"})
                offers = app.full_state()["offers"]
                self.assertEqual(offers[0]["url"], "https://example.com/b.iso")
                self.assertEqual(offers[0]["cookies"], {"session": "abc"})
                self.assertEqual(os.listdir(os.path.join(home, "inbox")), [])
            finally:
                app.shutdown()
                srv.stop()


if __name__ == "__main__":
    unittest.main()
