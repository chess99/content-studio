import json
from pathlib import Path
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

    def test_digest_batch_builds_digest_and_bundle_with_mocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            vid_dir = root / "media" / "7712808981005094195"
            vid_dir.mkdir(parents=True)
            video = vid_dir / "source.mp4"
            video.write_bytes(b"fake-video-bytes")
            (vid_dir / "metadata.json").write_text(
                json.dumps({"id": "7712808981005094195", "title": "11.27韭菜指数测试", "author": "土豆看财报", "source_url": "https://www.douyin.com/video/7712808981005094195"}),
                encoding="utf-8",
            )
            fake_frame = vid_dir / "keyframes" / "frame-001-0005s.jpg"
            fake_frame.parent.mkdir(parents=True)
            fake_frame.write_bytes(b"\xff\xd8\xff")
            fake_transcript = vid_dir / "transcript.json"
            fake_transcript.write_text(
                json.dumps({"segments": [{"start": 0.0, "end": 4.5, "text": "今天看韭菜指数和神秘土豆仓位"}]}),
                encoding="utf-8",
            )

            with patch.object(vision_ocr, "is_available", return_value=False), \
                 patch.object(vision_ocr, "ocr_images", return_value={str(fake_frame.resolve()): ["韭菜指数", "神秘土豆 92%"]}), \
                 patch.object(transcribe_video, "transcribe", return_value={"status": "cached", "json": str(fake_transcript)}):
                report = media_digest.digest_batch(root / "media", root / "out", workers=1)

            self.assertEqual(report["status"], "ok")
            self.assertEqual(report["count"], 1)
            bundle = Path(report["bundle_md"]).read_text(encoding="utf-8")
            self.assertIn("11.27韭菜指数测试", bundle)
            self.assertIn("神秘土豆 92%", bundle)
            self.assertIn("今天看韭菜指数和神秘土豆仓位", bundle)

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
