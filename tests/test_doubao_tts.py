"""仅用模拟 HTTP 响应验证豆包流式接口，不需要凭据或网络。"""

import base64
import contextlib
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import doubao_tts as tts

READY = {"event": "ready", "session_id": "test"}
AUDIO_BYTES = b"ID3\x04" + b"\0" * 6 + b"\xff\xf3" + b"\0" * 32
AUDIO = {"event": "audio", "audio": base64.b64encode(AUDIO_BYTES).decode()}
ALIGN = {"event": "alignment", "text": "你好", "words": [
    {"word": "你好", "startTime": 0.1234, "endTime": 0.5678}]}
FINAL = {"event": "final", "is_final": True, "reason": "TTS_STREAM_FINAL_REASON_CLOSED"}
KEY = "fake-private-test-key"


def response(*events, status=200, mime="text/plain; charset=utf-8", remaining=0):
    lines = [e if isinstance(e, bytes) else json.dumps(e, ensure_ascii=False).encode() for e in events]
    # 7 字节缓冲，强制跨块读取 JSON、中文及 Base64；最后一行没有换行符。
    stream = io.BufferedReader(io.BytesIO(b"\r\n".join(lines)), buffer_size=7)
    stream.status, stream.headers, stream.length = status, {"Content-Type": mime}, remaining
    return stream


class DoubaoTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.script = self.base / "script.txt"
        self.script.write_bytes("你好，world!".encode())
        self.output = self.base / "take"
        self.args = ["--text-file", str(self.script), "--voice-id", "a/b?#", "--instructions", "自然克制"]
        self.paid = ["--execute", "--max-billable-chars", "11"]
        mock = patch.object(tts.http.client, "HTTPSConnection")
        self.https = mock.start()
        self.addCleanup(mock.stop)
        self.conn = self.https.return_value
        env = patch.dict(os.environ, {"DOUBAO_TTS_API_KEY": KEY})
        env.start()
        self.addCleanup(env.stop)

    def invoke(self, *flags, output=None, expected=1):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = tts.main(self.args + ["--output-dir", str(output or self.output), *flags])
        self.assertEqual(code, expected, stderr.getvalue())
        self.assertNotIn(KEY, stdout.getvalue() + stderr.getvalue())
        self.assertNotIn("你好", stdout.getvalue() + stderr.getvalue())
        return stdout.getvalue()

    def test_estimate_only_default_and_budget_gates(self):
        self.assertEqual(tts.billable_chars("日本のアニメ"), 8)
        self.assertEqual(tts.billable_chars("𠮷α \r\n"), 6)
        plan = json.loads(self.invoke(expected=0))
        self.assertTrue(plan["dryRun"])
        self.assertEqual(plan["estimatedBillableChars"], 11)
        self.invoke("--execute")
        self.invoke("--execute", "--max-billable-chars", "10")
        os.environ.pop("DOUBAO_TTS_API_KEY")
        self.invoke(*self.paid)
        self.invoke(expected=0)
        self.https.assert_not_called()
        self.assertEqual(list(self.base.iterdir()), [self.script])

    def test_input_and_destination_guards_before_request(self):
        self.invoke(*self.paid, output="relative")
        self.invoke(*self.paid, output=tts.ROOT / "not-allowed")
        self.invoke(*self.paid, output=self.script)
        self.output.mkdir()
        self.invoke(*self.paid)
        self.assertEqual(self.script.read_text(encoding="utf-8"), "你好，world!")
        for text in ("  ", "a" * 10001):
            self.script.write_text(text, encoding="utf-8")
            self.invoke("--execute", "--max-billable-chars", "20000", output=self.base / "new")
        self.https.assert_not_called()

    def test_symlink_into_repo_rejected(self):
        link = self.base / "link"
        try:
            link.symlink_to(tts.ROOT, target_is_directory=True)
        except OSError:
            self.skipTest("平台不支持创建目录符号链接")
        self.invoke(*self.paid, output=link / "not-allowed")
        self.https.assert_not_called()

    def test_one_post_and_jsonl_alignment_bound_to_audio(self):
        second = {"event": "audio", "audio": base64.b64encode(b"second").decode()}
        self.conn.getresponse.return_value = response(READY, AUDIO, ALIGN, second, FINAL)
        result = json.loads(self.invoke(*self.paid, expected=0))
        self.https.assert_called_once_with("voice.cn-beijing.volces.com", timeout=180)
        self.conn.request.assert_called_once()
        args, kwargs = self.conn.request.call_args
        self.assertEqual(args, ("POST", "/api/v3/text-to-speech/a%2Fb%3F%23/streaming"))
        self.assertEqual(kwargs["headers"], {"X-Api-Key": KEY, "X-Request-Id": result["requestId"],
                                              "Content-Type": "application/json"})
        self.assertEqual(json.loads(kwargs["body"]), {
            "text": "你好，world!", "model_id": "doubao-seed-tts-3.0", "language_code": "zh",
            "voice_settings": {"instructions": ["自然克制"]}, "enable_subtitle": True,
            "output_format": {"format": "mp3", "sample_rate": 24000, "bit_rate": 160000}})
        raw = (self.output / "alignment.json").read_text(encoding="utf-8")
        self.assertNotIn(KEY, raw)
        info = json.loads(raw)
        self.assertEqual((info["kind"], info["unit"]), ("tts-alignment", "seconds"))
        self.assertEqual(info["alignment"], [{"text": "你好", "words": ALIGN["words"]}])
        self.assertEqual(info["inputSha256"], hashlib.sha256(self.script.read_bytes()).hexdigest())
        self.assertEqual(info["audioSha256"], hashlib.sha256(AUDIO_BYTES + b"second").hexdigest())
        self.assertEqual((self.output / info["audio"]).read_bytes(), AUDIO_BYTES + b"second")
        self.invoke(*self.paid)
        self.conn.request.assert_called_once()

    def test_optional_alignment_not_invented(self):
        self.conn.getresponse.return_value = response(READY, AUDIO, FINAL)
        self.assertEqual(json.loads(self.invoke(*self.paid, expected=0))["alignmentSegments"], 0)
        self.assertEqual(json.loads((self.output / "alignment.json").read_bytes())["alignment"], [])

    def test_fail_closed_no_artifacts_no_redirect_no_retry(self):
        for events in [
            response(status=307), response(status=429), response(status=503), response(mime="text/event-stream"),
            response(AUDIO, FINAL), response(READY, FINAL), response(READY, AUDIO),
            response(READY, AUDIO, FINAL, remaining=1), response(READY, AUDIO, FINAL, AUDIO),
            response(READY, AUDIO, {**FINAL, "is_final": 1}), response(READY, AUDIO, {**FINAL, "reason": "failed"}),
            response(READY, AUDIO, {"event": "error", "error": {"message": KEY}}),
            response(READY, {**AUDIO, "audio": base64.b64encode(b"not-mp3-data").decode()}, FINAL),
            response(READY, AUDIO, b'{"event":'), response(READY, AUDIO, {**AUDIO, "audio": "***"}, FINAL),
            response(READY, AUDIO, {**ALIGN, "words": [{"word": "x", "startTime": 1, "endTime": 0}]}, FINAL),
        ]:
            with self.subTest(status=events.status):
                self.conn.reset_mock()
                self.conn.getresponse.return_value = events
                self.invoke(*self.paid)
                self.conn.request.assert_called_once()
                self.conn.close.assert_called_once()
                self.assertEqual(list(self.base.iterdir()), [self.script])

    def test_locked_destination_or_late_arrival_never_overwritten(self):
        lock = self.base / ".take.doubao.lock"
        lock.write_text("first-request", encoding="ascii")
        self.invoke(*self.paid)
        self.https.assert_not_called()
        self.assertEqual(lock.read_text(encoding="ascii"), "first-request")
        lock.unlink()

        def concurrent_writer():
            self.output.mkdir()
            return response(READY, AUDIO, FINAL)

        self.conn.getresponse.side_effect = concurrent_writer
        self.invoke(*self.paid)
        self.assertEqual(list(self.output.iterdir()), [])
        self.assertFalse(lock.exists())

    def test_timeout_does_not_expose_headers_or_retry(self):
        self.conn.request.side_effect = TimeoutError(KEY)
        self.invoke(*self.paid)
        self.conn.request.assert_called_once()
        self.assertEqual(list(self.base.iterdir()), [self.script])


if __name__ == "__main__":
    unittest.main()
