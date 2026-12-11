"""Sorting browser jobs into plain files and video pages, and the yt-dlp format choice."""
import unittest

from app import video


class VideoTest(unittest.TestCase):
    def test_pages_and_streams_go_to_ytdlp(self):
        self.assertTrue(video.classify_video_job({"url": "https://www.youtube.com/watch?v=x"})["needs_yt_dlp"])
        self.assertTrue(video.classify_video_job({"url": "https://cdn.example/a/master.m3u8"})["needs_yt_dlp"])
        page = video.classify_video_job({"url": "blob:https://x/1", "kind": "video_page", "page_url": "https://vimeo.com/1"})
        self.assertEqual(page["download_url"], "https://vimeo.com/1")

    def test_plain_files_stay_direct(self):
        job = video.classify_video_job({"url": "https://example.com/movie.mp4", "kind": "video"})
        self.assertEqual(job["mode"], "direct")
        self.assertEqual(job["download_url"], "https://example.com/movie.mp4")

    def test_format_selector(self):
        self.assertEqual(video.format_selector("1080", True), "bv*[height<=1080]+ba/b[height<=1080]/bv*+ba/b")
        self.assertIn("acodec!=none", video.format_selector("best", False))
        self.assertTrue(video.format_selector("audio", True).startswith("ba"))


if __name__ == "__main__":
    unittest.main()
