import importlib.util
import json
from contextlib import ExitStack
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))
SPEC = importlib.util.spec_from_file_location("generate_fish_project", SCRIPTS_DIR / "generate-fish-project.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


class FishVoiceSettingsTests(unittest.TestCase):
    def setUp(self):
        self.config = {
            "voice": {
                "provider": "fish-audio",
                "model": "s2.1-pro-free",
                "referenceId": "configured-voice",
                "rate": 1.05,
                "audioSubdirectory": "audio-fish",
                "audioExtension": "mp3",
            },
            "gates": {"scriptApproved": True},
        }

    def test_reads_defaults_from_project_config(self):
        result = MODULE.resolve_voice_settings(self.config)
        self.assertEqual(result["referenceId"], "configured-voice")
        self.assertEqual(result["model"], "s2.1-pro-free")
        self.assertEqual(result["speed"], 1.05)

    def test_cli_values_override_project_config(self):
        result = MODULE.resolve_voice_settings(
            self.config,
            reference_id="override-voice",
            model="s2.1-pro",
            speed=1.12,
        )
        self.assertEqual(result["referenceId"], "override-voice")
        self.assertEqual(result["model"], "s2.1-pro")
        self.assertEqual(result["speed"], 1.12)

    def test_rejects_missing_reference_id(self):
        self.config["voice"].pop("referenceId")
        with self.assertRaisesRegex(ValueError, "referenceId"):
            MODULE.resolve_voice_settings(self.config)

    def test_rejects_non_fish_default_provider(self):
        self.config["voice"]["provider"] = "qwen3-tts"
        with self.assertRaisesRegex(ValueError, "voice.provider"):
            MODULE.resolve_voice_settings(self.config)

    def test_requires_script_approval(self):
        self.config["gates"]["scriptApproved"] = False
        with self.assertRaisesRegex(RuntimeError, "人工审核"):
            MODULE.require_script_approval(self.config)

    def test_openrouter_sample_uses_shared_adapter_and_portable_path(self):
        self.config["voice"]["model"] = "fish-audio/s2.1-pro-free:free"
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            (project / "config.json").write_text(json.dumps(self.config))
            (project / "script.json").write_text(json.dumps({"scenes": [{"displayText": str(i)} for i in range(5)]}))
            with patch.object(sys, "argv", ["generate-fish-project.py", "--project-dir", directory, "--transport", "openrouter", "--sample"]), \
                 patch.object(MODULE, "resolve_project", return_value=(project, "test")), \
                 patch.object(MODULE, "load_env", return_value={}), \
                 patch.object(MODULE, "load_settings", return_value={}), \
                 patch.object(MODULE, "load_api_key", return_value="test-key"), \
                 patch.object(MODULE, "synthesize", side_effect=lambda text, path, *a, **kw: (path.write_bytes(b'a' * 2000), {"duration": 1})[1]) as speech, \
                 patch.object(MODULE, "request_audio") as direct:
                MODULE.main()
            self.assertFalse(direct.called)
            self.assertEqual(speech.call_args.args[0], "0 4")
            self.assertEqual(speech.call_args.args[1].parent, project / "publish/voice-samples")
            self.assertNotIn(":", speech.call_args.args[1].name)

    def test_reuses_matching_audio_offline_and_checks_all_jobs_before_requests(self):
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            project = Path(directory)
            self.config['voice']['audioSubdirectory'] = str(project / 'audio')
            (project / 'config.json').write_text(json.dumps(self.config))
            scenes = [{'id': 'one', 'displayText': '第一句', 'speechText': '第一句'},
                      {'id': 'two', 'displayText': '第二句', 'speechText': '第二句'}]
            (project / 'script.json').write_text(json.dumps({'scenes': scenes}))
            stack.enter_context(patch.object(MODULE, 'resolve_project', return_value=(project, 'test')))
            stack.enter_context(patch.object(MODULE, 'load_env', return_value={}))
            stack.enter_context(patch.object(MODULE, 'load_settings', return_value={}))
            stack.enter_context(patch.dict(MODULE.os.environ, {'FISH_AUDIO_API_KEY': 'test-key'}))
            direct = stack.enter_context(patch.object(MODULE, 'request_audio', return_value=b'a' * 2000))
            arguments = ['generate-fish-project.py', '--project-dir', directory]
            with patch.object(sys, 'argv', arguments):
                MODULE.main()
            self.assertEqual(direct.call_count, 2)
            direct.reset_mock()
            with patch.dict(MODULE.os.environ, {}, clear=True), patch.object(sys, 'argv', arguments):
                MODULE.main()
            direct.assert_not_called()
            # The first missing output must not be sent before detecting a stale later output.
            (project / 'audio/one.mp3').unlink()
            scenes[1]['speechText'] = '已经修改的第二句'
            (project / 'script.json').write_text(json.dumps({'scenes': scenes}))
            with patch.object(sys, 'argv', arguments), self.assertRaisesRegex(ValueError, '请求或文件已变化'):
                MODULE.main()
            direct.assert_not_called()
            # A selected forced revision does not regenerate the other scene.
            with patch.object(sys, 'argv', arguments + ['--scene', 'two', '--force']):
                MODULE.main()
            self.assertEqual(direct.call_count, 1)
            self.assertIn('已经修改的第二句', direct.call_args.args[2].decode())
            self.assertFalse((project / 'audio/one.mp3').exists())


if __name__ == "__main__":
    unittest.main()
