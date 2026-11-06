import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from asset_reuse import can_reuse, record_output


class AssetReuseTests(unittest.TestCase):
    def test_request_and_output_must_both_match(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'voice.mp3'
            request = {'text': '价格下降了', 'voice': 'host', 'speed': 1.05}
            self.assertFalse(can_reuse(path, request))
            path.write_bytes(b'a' * 2000)
            with self.assertRaisesRegex(ValueError, '复用记录'):
                can_reuse(path, request)
            record_output(path, request, request['text'])
            self.assertTrue(can_reuse(path, request))
            for changed in ({**request, 'text': '价格涨了'}, {**request, 'voice': 'other'}, {**request, 'speed': 1.1}):
                with self.assertRaises(ValueError):
                    can_reuse(path, changed)
            path.write_bytes(b'b' * 2000)
            with self.assertRaises(ValueError):
                can_reuse(path, request)


if __name__ == '__main__':
    unittest.main()
