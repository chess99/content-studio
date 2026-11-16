import argparse
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/media-download/scripts"))
import bilibili_download as bili


BV = "BV1DQ7k6JE4P"
URL = f"https://www.bilibili.com/video/{BV}/?p=1"


class BilibiliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.output = Path(self.temp.name).resolve()

    def test_input_scope_and_part_preservation(self):
        self.assertEqual(bili.normalize_url(BV), URL)
        self.assertEqual(bili.normalize_url("av123"), "https://www.bilibili.com/video/av123/?p=1")
        self.assertEqual(bili.normalize_url(f"https://m.bilibili.com/video/{BV}?p=2&spm_id=x"), URL[:-1] + "2")
        for value in ("https://bilibili.com.evil/video/" + BV, "file:///tmp/a", "https://space.bilibili.com/123",
                      "https://www.bilibili.com/bangumi/play/ep123", URL[:-1] + "0", URL[:-1] + "bad"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                bili.normalize_url(value)

    def test_short_link_redirect_is_checked(self):
        response = MagicMock()
        response.__enter__.return_value.url = URL[:-1] + "3&share_source=x"
        with patch.object(bili, "urlopen", return_value=response):
            self.assertEqual(bili.normalize_url("https://b23.tv/abc"), URL[:-1] + "3")
        response.__enter__.return_value.url = "https://example.com/video/" + BV
        with patch.object(bili, "urlopen", return_value=response), self.assertRaises(ValueError):
            bili.normalize_url("https://b23.tv/abc")

    def test_output_rejects_repository_and_resolved_symlink(self):
        repository = Path(__file__).resolve().parents[1]
        for path in (repository, repository / "cache"):
            with self.assertRaises(ValueError):
                bili.external_output(path)
        link = self.output / "repo"
        link.symlink_to(repository, target_is_directory=True)
        with self.assertRaises(ValueError):
            bili.external_output(link / "cache")

    def complete_archive(self):
        directory = self.output / BV / "p001"
        directory.mkdir(parents=True)
        video = directory / "source.mp4"
        video.write_bytes(b"video fixture")
        record = {"complete": True, "files": [{"name": video.name, "role": "video",
                  "bytes": video.stat().st_size, "sha256": bili.digest(video)}]}
        bili.save_json(directory / "metadata.json", record)
        return directory, video, record

    def test_archive_hash_and_missing_file(self):
        directory, video, record = self.complete_archive()
        self.assertEqual(bili.verify_archive(directory), record)
        video.write_bytes(b"corrupted")
        with self.assertRaises(ValueError):
            bili.verify_archive(directory)
        video.unlink()
        with self.assertRaises(ValueError):
            bili.verify_archive(directory)

    def test_complete_archive_cannot_point_outside_part(self):
        directory, video, record = self.complete_archive()
        record["files"][0]["name"] = "../../secret"
        bili.save_json(directory / "metadata.json", record)
        with self.assertRaises(ValueError):
            bili.verify_archive(directory)

    def test_completed_bv_skips_without_network(self):
        directory, _, _ = self.complete_archive()
        args = argparse.Namespace(output=self.output, force=False)
        with patch("yt_dlp.YoutubeDL") as ydl:
            self.assertEqual(bili.archive_part(URL, args, {}), {"status": "skipped", "directory": str(directory)})
            ydl.assert_not_called()

    def test_probe_requires_both_streams_and_full_duration(self):
        data = {"streams": [{"codec_type": "video", "height": 1080}, {"codec_type": "audio"}],
                "format": {"duration": "100"}}
        with patch.object(bili.subprocess, "run") as run:
            run.return_value.stdout = json.dumps(data)
            self.assertEqual(bili.probe_video(Path("source.mp4"), 100)["duration"], 100)
            with self.assertRaises(ValueError):
                bili.probe_video(Path("source.mp4"), 200)
            data["streams"].pop()
            run.return_value.stdout = json.dumps(data)
            with self.assertRaises(ValueError):
                bili.probe_video(Path("source.mp4"), 100)

    def test_metadata_excludes_transient_urls_and_headers(self):
        info = {"id": BV + "_p2", "title": "测试", "url": "signed-secret", "http_headers": {"Cookie": "secret"}}
        metadata = bili.metadata_for(info, URL[:-1] + "2", 2, "test")
        self.assertEqual(metadata["id"], BV)
        self.assertNotIn("secret", json.dumps(metadata))

    def test_all_parts_is_explicit_and_does_not_expand_single_selection(self):
        with patch("yt_dlp.YoutubeDL") as ydl:
            self.assertEqual(bili.part_urls(URL[:-1] + "2", False, {}), [URL[:-1] + "2"])
            ydl.assert_not_called()
            ydl.return_value.__enter__.return_value.extract_info.return_value = {
                "_type": "playlist", "entries": [{"url": URL}, {"url": URL[:-1] + "2"}]}
            self.assertEqual(bili.part_urls(URL, True, {}), [URL, URL[:-1] + "2"])

    def test_metadata_preview_preserves_incomplete_download(self):
        directory = self.output / BV / "p001"
        directory.mkdir(parents=True)
        progress = {"complete": False, "files": [{"name": "source.mp4.part"}]}
        bili.save_json(directory / "metadata.json", progress)
        args = argparse.Namespace(output=self.output, force=False, metadata_only=True)
        with patch("yt_dlp.YoutubeDL") as ydl:
            ydl.return_value.__enter__.return_value.extract_info.return_value = {
                "id": BV + "_p1", "title": "预览", "formats": [{"format_id": "30080", "url": "secret"}]}
            self.assertEqual(bili.archive_part(URL, args, {})["status"], "metadata")
        self.assertEqual(json.loads((directory / "metadata.json").read_text()), progress)
        self.assertNotIn("secret", (directory / "metadata-preview.json").read_text())

    def test_merge_failure_does_not_mark_archive_complete(self):
        args = argparse.Namespace(output=self.output, force=False, metadata_only=False)
        with patch("yt_dlp.YoutubeDL") as ydl:
            ydl.return_value.__enter__.return_value.extract_info.side_effect = [
                {"id": BV + "_p1", "title": "待下载"}, RuntimeError("download interrupted")]
            with self.assertRaises(RuntimeError):
                bili.archive_part(URL, args, {})
        self.assertFalse(json.loads((self.output / BV / "p001/metadata.json").read_text())["complete"])

    def test_cookie_input_remains_read_only_on_yt_dlp_close(self):
        from yt_dlp import YoutubeDL
        cookie = self.output / "session.txt"
        original = "# Netscape HTTP Cookie File\n.bilibili.com\tTRUE\t/\tTRUE\t2147483647\tTEST\tfixture\n"
        cookie.write_text(original)
        args = argparse.Namespace(subtitles=False, cookies=cookie)
        options = bili.ydl_options(args)
        self.assertNotIn("cookiefile", options)
        with YoutubeDL(options) as ydl:
            ydl.cookiejar = options["_cookie_jar"]
        self.assertEqual(cookie.read_text(), original)

    def test_failed_part_does_not_stop_other_inputs(self):
        with patch.object(bili, "ydl_options", return_value={}), patch.object(bili, "archive_part") as archive:
            archive.side_effect = [ValueError("failed part"), {"status": "downloaded"}]
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = bili.main([BV, BV, "-o", str(self.output), "--metadata-only"])
            self.assertEqual(code, 1)
            self.assertEqual([json.loads(line)["status"] for line in output.getvalue().splitlines()], ["failed", "downloaded"])


if __name__ == "__main__":
    unittest.main()
