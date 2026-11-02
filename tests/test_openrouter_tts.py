import io
import json
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import openrouter_tts as tts


class Response(io.BytesIO):
    def __init__(self, data=b"mp3-bytes" * 300, mime="audio/mpeg"):
        super().__init__(data)
        self.headers = {"Content-Type": mime, "X-Generation-Id": "generation-1"}


class OpenRouterTests(unittest.TestCase):
    def test_raw_audio_and_free_route_without_unsupported_fish_fields(self):
        with patch.object(tts.urllib.request, "urlopen", return_value=Response()) as call:
            data, metadata = tts.request_speech("输入海边，筛成视频。", "secret", model="s2.1-pro-free")
        request = call.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(payload["model"], "fish-audio/s2.1-pro-free:free")
        self.assertEqual(set(payload), {"model", "input", "voice", "response_format"})
        self.assertTrue(data.startswith(b"mp3-bytes"))
        self.assertEqual(metadata["generationId"], "generation-1")
        self.assertNotIn("secret", json.dumps(metadata))

    def test_non_audio_success_is_rejected(self):
        with patch.object(tts.urllib.request, "urlopen", return_value=Response(b'{}', "application/json")):
            with self.assertRaisesRegex(RuntimeError, "MP3"):
                tts.request_speech("测试", "secret")

    def test_rate_limit_retries_same_free_model(self):
        error = urllib.error.HTTPError(tts.ENDPOINT, 429, "rate limited", {}, io.BytesIO(b'{}'))
        with patch.object(tts.urllib.request, "urlopen", side_effect=[error, Response()]) as call, patch.object(tts.time, "sleep"):
            tts.request_speech("测试", "secret")
        self.assertEqual(call.call_count, 2)
        self.assertTrue(all(json.loads(c.args[0].data)["model"].endswith(":free") for c in call.call_args_list))

    def test_auth_error_has_no_retry_or_secret(self):
        body = json.dumps({"error": {"message": "invalid secret"}}).encode()
        error = urllib.error.HTTPError(tts.ENDPOINT, 401, "invalid", {}, io.BytesIO(body))
        with patch.object(tts.urllib.request, "urlopen", side_effect=error) as call:
            with self.assertRaises(RuntimeError) as failure:
                tts.request_speech("测试", "secret")
        self.assertEqual(call.call_count, 1)
        self.assertNotIn("secret", str(failure.exception))

    def test_existing_audio_is_preserved_without_network_request(self):
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "voice.mp3"
            destination.write_bytes(b"original")
            with patch.object(tts, "request_speech") as call:
                with self.assertRaises(FileExistsError):
                    tts.synthesize("测试", destination, "secret")
            self.assertFalse(call.called)
            self.assertEqual(destination.read_bytes(), b"original")


if __name__ == "__main__":
    unittest.main()
