"""Create synthetic source files in fresh external folders; never use creative assets."""

import json
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import conform_shot

FFMPEG = shutil.which('ffmpeg') and shutil.which('ffprobe')


def transparent_png(path, *, blue=80, width=64, animated=False):
    def chunk(tag, data):
        body = tag + data
        return struct.pack('>I', len(data)) + body + struct.pack('>I', zlib.crc32(body))

    header = chunk(b'IHDR', struct.pack('>IIBBBBB', width, 32, 8, 6, 0, 0, 0))
    animation = chunk(b'acTL', struct.pack('>II', 1, 1)) if animated else b''
    row = (bytes((255, 255, 255, 0)) * (width // 4) + bytes((240, 32, 40, 128)) * (width // 4)
           + bytes((5, 20, blue, 255)) * (width // 2))
    pixels = chunk(b'IDAT', zlib.compress((b'\0' + row) * 32))
    path.write_bytes(b'\x89PNG\r\n\x1a\n' + header + animation + pixels + chunk(b'IEND', b''))


def decode(path):
    return subprocess.check_output([
        'ffmpeg', '-v', 'error', '-threads', '1', '-filter_threads', '1', '-i', str(path),
        '-pix_fmt', 'rgb24', '-threads:v', '1', '-f', 'rawvideo', 'pipe:1'
    ])


def timestamps(path):
    payload = subprocess.check_output([
        'ffprobe', '-v', 'error', '-threads', '1', '-select_streams', 'v:0', '-of', 'json',
        '-show_entries', 'frame=pts_time', str(path)
    ])
    return [float(frame['pts_time']) for frame in json.loads(payload)['frames']]


class ConformShotTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.base = self.root / 'video'
        self.base.mkdir()
        self.shots = self.base / 'shots'
        self.shots.mkdir()
        self.target = self.shots / 'scene.mp4'
        self.first = self.base / '帧-009.png'
        transparent_png(self.first)

    def run_shot(self, **overrides):
        options = {'root': str(self.base), 'first': self.first.name, 'frames': 1, 'fps': 10,
                       'background': '#1254cc', 'output': 'shots/scene.mp4', 'size': '240x320'}
        return conform_shot.conform(**{**options, **overrides})

    def test_rejects_unsafe_paths_and_options_before_invoking_tools(self):
        with patch.object(conform_shot, 'encode') as encode, patch.object(conform_shot, 'probe') as probe:
            for path in ('../bad.mp4', '/absolute.mp4', 'https://site/video.mp4', 'concat:a.mp4|b.mp4',
                         '-vf', '$(echo bad).mp4', 'source.webm;echo', 'lists/input.m3u8', 'x%04d.png',
                         'file:local.mp4', 'shots/a\\b.mp4', 'shots/../x.mp4'):
                with self.subTest(path=path), self.assertRaises((ValueError, OSError)):
                    self.run_shot(first=None, video=path, start='0')
            for options in ({'root': '.'}, {'root': str(conform_shot.ROOT)}, {'output': '../bad.mp4'},
                            {'output': 'shots/x.wav'}, {'first': 'frame-*.png'}, {'fps': 61}, {'fps': True},
                            {'size': '241x320'}, {'size': '4098x240'}, {'frames': 0}, {'frames': 6001},
                            {'start': '0'}, {'drop_audio': True}, {'background': None},
                            {'background': '#000000;null'}, {'first': None, 'video': 'x.webm', 'start': 'NaN'}):
                with self.subTest(options=options), self.assertRaises((ValueError, OSError)):
                    self.run_shot(**options)
            encode.assert_not_called()
            probe.assert_not_called()

    def test_rejects_symlink_escapes_and_existing_artifacts(self):
        (self.base / 'escape').symlink_to(self.root, target_is_directory=True)
        outside = self.root / 'test-001.png'
        transparent_png(outside)
        (self.base / 'test-001.png').symlink_to(outside)
        for case in ({'first': 'test-001.png'}, {'first': 'escape/test-001.png'}, {'output': 'escape/x.mp4'}):
            with self.subTest(case=case), self.assertRaises(ValueError):
                self.run_shot(**case)
        self.target.symlink_to(self.root / 'new.mp4')
        with self.assertRaises(ValueError):
            self.run_shot()
        self.target.unlink()
        self.target.write_bytes(b'original')
        with self.assertRaises(ValueError):
            self.run_shot()
        self.assertEqual(self.target.read_bytes(), b'original')

    def test_sequence_must_be_contiguous_static_and_consistent(self):
        transparent_png(self.base / '帧-011.png')
        with self.assertRaisesRegex(ValueError, '帧-010'):
            self.run_shot(frames=3)
        transparent_png(self.base / '帧-010.png', width=80)
        with self.assertRaisesRegex(ValueError, '画幅'):
            self.run_shot(frames=2)
        transparent_png(self.first, animated=True)
        with self.assertRaisesRegex(ValueError, 'APNG'):
            self.run_shot()
        transparent_png(self.first)
        self.first.write_bytes(self.first.read_bytes() * 2)
        with self.assertRaisesRegex(ValueError, '一张'):
            self.run_shot()
        self.assertEqual(list(self.shots.iterdir()), [])

    def pixel(self, raw, frame, x, y, expected):
        start = ((frame * 320 + y) * 240 + x) * 3
        pixel = raw[start:start + 3]
        self.assertEqual(len(pixel), 3)
        self.assertLessEqual(max(abs(a - b) for a, b in zip(pixel, expected)), 9, (frame, pixel, expected))

    @unittest.skipUnless(FFMPEG, '需要 FFmpeg')
    def test_transparency_background_padding_and_exact_frames(self):
        for i in range(10):
            transparent_png(self.base / f'帧-{9+i:03}.png', blue=20 + 20*i)
        report = self.run_shot(frames=10)
        self.assertEqual(report['source']['last'], '帧-018.png')
        self.assertEqual(report['audioTracks'], 0)
        self.assertEqual(timestamps(self.target), [i / 10 for i in range(10)])
        raw = decode(self.target)
        self.pixel(raw, 0, 190, 35, (18, 84, 204))  # top letterbox
        self.pixel(raw, 0, 15, 160, (18, 84, 204))  # fully transparent
        self.pixel(raw, 0, 90, 160, (129, 58, 122))  # red at 50% over blue
        for i in range(10):
            self.pixel(raw, i, 230, 160, (5, 20, 20 + 20*i))

    @unittest.skipUnless(FFMPEG, '需要 FFmpeg')
    def test_webm_variable_cadence_sound_and_out_of_range(self):
        colors = [(236, 18, 25), (35, 177, 74), (0, 96, 221), (218, 191, 17), (122, 46, 161), (247, 90, 25)]
        inputs = ['ffconcat version 1.0']
        for i, (rgb, seconds) in enumerate(zip(colors, (.12, .20, .48, .12, .28, .20))):
            (self.base / f'{i}.ppm').write_bytes(b'P6\n64 32\n255\n' + bytes(rgb) * 64 * 32)
            inputs.extend([f'file {i}.ppm', f'duration {seconds}'])
        fixture = self.base / 'fixture.ffconcat'
        fixture.write_text('\n'.join(inputs) + '\n', encoding='ascii')
        # The private fixture builder uses a local manifest. The tool does not accept it.
        source = self.base / 'capture.webm'
        subprocess.run([
            'ffmpeg', '-v', 'error', '-f', 'concat', '-i', str(fixture), '-f', 'lavfi', '-i',
            'anullsrc=r=48000:cl=stereo:d=1.24', '-filter_threads', '1', '-c:v', 'libvpx-vp9',
            '-threads', '1', '-lossless', '1', '-speed', '8', '-fps_mode', 'passthrough',
            '-pix_fmt', 'yuv420p', '-c:a', 'libopus', str(source)
        ], check=True)
        pts = timestamps(source)
        self.assertEqual([round(t - pts[0], 3) for t in pts], [0, .12, .32, .80, .92, 1.2])
        options = {'first': None, 'video': source.name, 'start': '0.1', 'background': None}
        with self.assertRaisesRegex(ValueError, 'drop-audio'):
            self.run_shot(**options)
        with self.assertRaises(ValueError):
            self.run_shot(**options, drop_audio=True, frames=20)
        with self.assertRaises(ValueError):
            self.run_shot(first=None, video=source.name, start='5', drop_audio=True, frames=1)
        self.assertEqual(list(self.shots.iterdir()), [])
        report = self.run_shot(**options, drop_audio=True, frames=10)
        self.assertEqual((report['source']['audioTracks'], report['audioTracks']), (1, 0))
        self.assertEqual(timestamps(self.target), [i / 10 for i in range(10)])
        raw = decode(self.target)
        for i, source_index in enumerate((0, 1, 1, 2, 2, 2, 2, 3, 3, 4)):
            self.pixel(raw, i, 120, 160, colors[source_index])
        self.pixel(raw, 0, 120, 10, (0, 0, 0))

    @unittest.skipUnless(FFMPEG, '需要 FFmpeg')
    def test_renamed_playlist_is_not_media(self):
        (self.base / 'fake.mp4').write_text('ffconcat version 1.0\nfile 帧-009.png\n', encoding='utf-8')
        with self.assertRaises(ValueError):
            self.run_shot(first=None, video='fake.mp4', start='0')
        self.assertEqual(list(self.shots.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
