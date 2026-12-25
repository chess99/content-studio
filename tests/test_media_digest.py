import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import media_digest
import media_review
import transcribe_video
import vision_ocr


class MediaDigestTests(unittest.TestCase):
    def test_throttle_and_cap_frames_keeps_interval_and_bounds(self):
        cands = [(float(i), Path(f"f{i}.jpg")) for i in range(0, 40)]
        out = media_review.throttle_and_cap_frames(cands, min_interval=3.0, max_frames=6)
        self.assertEqual(len(out), 6)
        self.assertEqual(out[0][0], 0.0)
        for a, b in zip(out, out[1:]):
            self.assertGreaterEqual(b[0] - a[0], 3.0)

    def test_dedup_ocr_lines_removes_repeated_overlay_text(self):
        frames = [
            (0.0, ["土豆看财报", "韭菜指数 35.2"]),
            (5.0, ["土豆看财报", "韭菜指数 35.2", "神秘土豆 82%"]),
            (10.0, ["土豆看财报", "神秘土豆 82%"]),
        ]
        deduped = media_digest.dedup_ocr_lines(frames)
        self.assertEqual(len(deduped), 2)
        self.assertEqual(deduped[0], (0.0, ["土豆看财报", "韭菜指数 35.2"]))
        self.assertEqual(deduped[1], (5.0, ["神秘土豆 82%"]))

    def test_clamp_prompt_respects_whisper_budget(self):
        long_prompt = "测试词 " * 100
        clamped = transcribe_video.clamp_prompt(long_prompt)
        self.assertLessEqual(len(clamped), transcribe_video.MAX_PROMPT_CHARS)

    def test_extract_keyframes_from_video(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / "sample.mp4"
            subprocess.run([
                "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=white:s=320x240:r=30:d=3",
                "-an", "-c:v", "libx264", str(video),
            ], check=True)
            frames = media_review.extract_keyframes(video, Path(tmp) / "frames", max_frames=1)
            self.assertEqual(len(frames), 1)
            self.assertTrue(Path(frames[0]["path"]).is_file())

    def test_extracts_text_without_writing_beside_the_video(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp).resolve() / "media" / "123"
            src.mkdir(parents=True)
            (src / "source.mp4").write_bytes(b"video")
            (src / "metadata.json").write_text(json.dumps({"title": "样片", "source_url": "https://example.org/123"}))
            (src / "keyframes").mkdir()
            (src / "keyframes" / "old.jpg").write_bytes(b"original")
            (src / "transcript.json").write_text("original")
            workdirs = []

            def frames(video, dest, **kwargs):
                workdirs.append(dest.parent)
                dest.mkdir()
                frame = dest / "frame.jpg"
                frame.write_bytes(b"image")
                return [{"path": str(frame), "timestamp": 5}]

            def transcribe(video, dest, **kwargs):
                workdirs.append(dest)
                path = dest / "transcript.json"
                path.write_text(json.dumps({"segments": [{"start": 0, "text": "口播内容"}]}))
                return {"json": str(path)}

            with patch.object(media_review, "extract_keyframes", side_effect=frames), \
                 patch.object(vision_ocr, "ocr_images", side_effect=lambda paths: {str(paths[0]): ["屏幕文字"]}), \
                 patch.object(transcribe_video, "transcribe", side_effect=transcribe), \
                 contextlib.redirect_stdout(io.StringIO()) as stdout:
                self.assertEqual(media_digest.main([str(src.parent)]), 0)

            for term in ("样片", "https://example.org/123", "[00:05]", "屏幕文字", "口播内容"):
                self.assertIn(term, stdout.getvalue())
            self.assertEqual(len(workdirs), 2)
            self.assertTrue(all(not d.exists() for d in workdirs))
            self.assertEqual((src / "transcript.json").read_text(), "original")
            self.assertEqual((src / "keyframes" / "old.jpg").read_bytes(), b"original")
            self.assertEqual(len(list(src.rglob("*"))), 5)
            self.assertEqual(list(src.parent.iterdir()), [src])

    def test_export_is_opt_in_and_writes_one_file_for_the_batch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("a", "b"):
                folder = root / "media" / name
                folder.mkdir(parents=True)
                (folder / "source.mp4").touch()

            def transcribe(video, dest, **kwargs):
                path = dest / "transcript.json"
                path.write_text(json.dumps({"segments": [{"start": 1, "text": "视频" + video.parent.name}]}))
                return {"json": str(path)}

            out = root / "out"
            with patch.object(media_review, "extract_keyframes") as extract, \
                 patch.object(transcribe_video, "transcribe", side_effect=transcribe):
                media_digest.digest_batch(root / "media", out, enable_ocr=False)
                extract.assert_not_called()
            self.assertEqual(list(out.iterdir()), [out / "summary.md"])
            text = (out / "summary.md").read_text(encoding="utf-8")
            self.assertLess(text.index("视频a"), text.index("视频b"))
            with self.assertRaises(FileExistsError):
                media_digest.digest_batch(root / "media", out)

    def test_failed_extraction_leaves_no_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root / "source.mp4"
            video.touch()
            with patch.object(transcribe_video, "transcribe", side_effect=RuntimeError("无法转写")) as call, \
                 contextlib.redirect_stderr(io.StringIO()) as errors:
                self.assertEqual(media_digest.main([str(video), "--no-ocr", "-o", str(root / "out")]), 1)
            self.assertIn("无法转写", errors.getvalue())
            self.assertFalse(call.call_args.args[1].exists())
            self.assertEqual(list(root.iterdir()), [video])

    def test_external_output_rejects_repo_paths(self):
        with self.assertRaises(ValueError):
            media_digest.external_output(media_digest.ROOT / "tmp_out")

    def test_throttle_and_cap_frames_max_frames_one(self):
        cands = [(float(i * 5), Path(f"f{i}.jpg")) for i in range(4)]
        out = media_review.throttle_and_cap_frames(cands, min_interval=3.0, max_frames=1)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0][0], 0.0)

    def test_select_samples_round_robin_covers_all_buckets(self):
        items = [
            {"id": "a1", "mix_name": "韭菜指数", "digg_count": 500},
            {"id": "a2", "mix_name": "韭菜指数", "digg_count": 400},
            {"id": "b1", "mix_name": "价值投资财报解析", "digg_count": 100},
            {"id": "c1", "mix_name": "指数点评专栏", "digg_count": 50},
        ]
        picked = media_digest.select_samples(items, limit=3)
        self.assertEqual(len(picked), 3)
        self.assertEqual({item["mix_name"] for item in picked}, {"韭菜指数", "价值投资财报解析", "指数点评专栏"})

    def test_transcribe_cache_key_and_sibling_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root / "sample.mp4"
            video.write_bytes(b"fake-video-bytes")
            out_dir = root / "out"
            fake_segs = [{"start": 0.0, "end": 1.2, "text": "测试字幕"}]

            with patch.object(transcribe_video, "detect_backend", return_value="mlx-whisper"), \
                 patch.object(transcribe_video, "extract_wav", return_value=None), \
                 patch.object(transcribe_video, "run_mlx_whisper_inproc", return_value=fake_segs) as run_mock:
                r1 = transcribe_video.transcribe(video, out_dir, language="zh")
                self.assertEqual(r1["status"], "transcribed")
                self.assertEqual(run_mock.call_count, 1)

                r2 = transcribe_video.transcribe(video, out_dir, language="zh")
                self.assertEqual(r2["status"], "cached")
                self.assertEqual(run_mock.call_count, 1)

                # Changing language must invalidate cache.
                r3 = transcribe_video.transcribe(video, out_dir, language="en")
                self.assertEqual(r3["status"], "transcribed")
                self.assertEqual(run_mock.call_count, 2)

                # Deleting a sibling artifact must invalidate cache.
                Path(r3["srt"]).unlink()
                r4 = transcribe_video.transcribe(video, out_dir, language="en")
                self.assertEqual(r4["status"], "transcribed")
                self.assertEqual(run_mock.call_count, 3)

    def test_douyin_id_from_url_supports_vid_param(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "media-download" / "scripts"))
        import douyin_download

        url = "https://www.douyin.com/user/MS4wLjABAAAALkYyu_xD5Tw5RTuBGdKdpf4TItqYi0epJoxlWNtC2VI?from_tab_name=main&vid=7712808981005094195"
        self.assertEqual(douyin_download.id_from_url(url), "7712808981005094195")


if __name__ == "__main__":
    unittest.main()
