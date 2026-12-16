"""YouTube support pieces that work offline: cookies for yt-dlp, runtime choice, plain errors."""
import os

from app import video


def test_cookie_file_is_netscape_for_the_site_and_skips_bad_values():
    path = video.cookie_file({"SID": "abc", "bad": "x\ty", "PREF": "f6=8"}, "https://www.youtube.com/watch?v=1")
    try:
        lines = open(path, encoding="utf-8").read().splitlines()
    finally:
        os.remove(path)
    assert lines[0] == "# Netscape HTTP Cookie File"
    rows = [l.split("\t") for l in lines[1:]]
    assert {r[5] for r in rows} == {"SID", "PREF"}
    assert all(r[0] == ".youtube.com" and len(r) == 7 for r in rows)


def test_no_cookies_no_file():
    assert video.cookie_file({}, "https://youtu.be/x") == ""


def test_short_links_use_youtube_cookies():
    path = video.cookie_file({"SID": "1"}, "https://youtu.be/abc")
    try:
        assert "\t".join([".youtube.com", "TRUE"]) in open(path, encoding="utf-8").read()
    finally:
        os.remove(path)


def test_runtime_found_on_path_is_offered(monkeypatch):
    monkeypatch.setattr(video, "deno_path", lambda: "")
    monkeypatch.setattr(video.shutil, "which", lambda n, **_: "/usr/bin/node" if n == "node" else None)
    assert video.js_runtimes() == {"node": {"path": "/usr/bin/node"}}
    assert not video.needs_js_runtime("https://www.youtube.com/watch?v=1")
    opts = video._base_opts()
    assert opts["js_runtimes"] == {"node": {"path": "/usr/bin/node"}}
    assert "ejs:github" in opts["remote_components"]


def test_youtube_without_runtime_needs_one(monkeypatch):
    monkeypatch.setattr(video, "deno_path", lambda: "")
    monkeypatch.setattr(video.shutil, "which", lambda n, **_: None)
    assert video.needs_js_runtime("https://www.youtube.com/watch?v=1")
    assert not video.needs_js_runtime("https://vimeo.com/1")


def test_deno_download_matches_the_platform(monkeypatch):
    monkeypatch.setattr(video.sys, "platform", "win32")
    assert video.deno_url().endswith("deno-x86_64-pc-windows-msvc.zip")


def test_plain_words_for_youtube_errors():
    assert "not a bot" in video._friendly_video_error("[youtube] x: Sign in to confirm you're not a bot.")
    assert "Get YouTube support" in video._friendly_video_error("No supported JavaScript runtime could be found")
