"""End-to-end timing checks using tiny synthetic, independently coloured frames."""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from array import array
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import media_review
import review_frames


class FrameIndexTests(unittest.TestCase):
    def read(self, data: bytes) -> array:
        stream = contextlib.nullcontext(io.BytesIO(data))
        with patch.object(review_frames, '_stream', return_value=stream):
            return review_frames.read_pts(Path('sample.mp4'), {'time_base': '1/1000'})

    def test_display_order_and_relative_times(self):
        pts = self.read(b'frame|pts=-30|duration=30|\nside_data|x=y\nframe|pts=0|duration=170\n'
                        b'frame|pts=170|duration=10\n')
        self.assertEqual(list(pts), [0, 0.03, 0.2])
        self.assertEqual(pts.origin, -0.03)
        self.assertEqual(pts.last_duration, 0.01)
        self.assertEqual(review_frames.nearest(pts, 0.115), 1)  # midpoint
        self.assertEqual(review_frames.nearest(pts, 0.12), 2)
        self.assertTrue(review_frames.variable_rate(pts, 0.001))
        self.assertFalse(review_frames.variable_rate(array('d', [0, .033, .067, .1]), 0.001))

    def test_sorted_nearest_samples_cover_first_and_last_even_when_targets_collide(self):
        pts = array('d', [0, 0.1, 0.3, 0.8, 0.9, 1.2])
        self.assertEqual(media_review._indices(pts, 1.3, 4), {0, 2, 3, 5})
        self.assertEqual(media_review._indices(pts, 1.3, 30), set(range(6)))
        self.assertEqual(media_review._indices(array('d', [0]), 0.1, 30), {0})

    def test_invalid_indices_do_not_fall_back_to_guessed_fps(self):
        for data in (b'', b'frame|pts=N/A\n', b'frame|duration=10\n',
                     b'frame|pts=12\nframe|pts=12\n', b'frame|pts=2\nframe|pts=1\n'):
            with self.subTest(data=data), self.assertRaises(ValueError):
                self.read(data)
        for base in ('invalid', '0/1', '1/0', '-1/100'):
            with self.subTest(base=base), self.assertRaises(ValueError):
                review_frames.time_base({'time_base': base})

    def test_vfr_without_declared_or_average_rate(self):
        cues = {'schemaVersion': 1, 'events': [{'id': 'pause', 't': 0.71}]}
        report = {'timing': 'vfr', 'duration': 1, 'frameRate': '0/0'}
        pts = array('d', [0, .4, .7, .9])
        self.assertEqual(media_review._cue_frames(cues, report, pts)[0]['samples'], [.4, .7, .9])
        for bad in [None, False, 0, -3]:
            with self.subTest(fps=bad), self.assertRaisesRegex(ValueError, 'fps'):
                media_review._cue_frames({**cues, 'fps': bad}, report, pts)

    def test_container_end_cannot_stand_in_for_unknown_video_end(self):
        pts = self.read(b'frame|pts=2000|duration=N/A\nframe|pts=2200|duration=N/A\n')
        stream = {'codec_type': 'video', 'time_base': '1/1000', 'pix_fmt': 'yuv420p'}
        for origin, tracks in [(2, [stream]), (0, [stream, {'codec_type': 'audio'}])]:
            pts.origin = origin
            meta = {'streams': tracks, 'format': {'start_time': str(origin), 'duration': '4.2'}}
            with self.subTest(start=origin), tempfile.TemporaryDirectory() as temp, \
                    patch.object(media_review, 'probe', return_value=meta), \
                    patch.object(media_review, 'frame_times', return_value=pts):
                report = media_review.review(Path('movie.webm'), Path(temp) / 'out')
                self.assertFalse(report['ok'])
                self.assertIn('画面终点', report['errors'][0])

    def test_bad_decode_never_publishes_partial_sheets(self):
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp) / 'contact-sheet.png'
            stream = {'width': 160, 'height': 90}
            frame = bytes(480 * 270 * 3)
            for payload in (frame[:-1], frame + b'extra'):
                decoder = contextlib.nullcontext(io.BytesIO(payload))
                with patch.object(review_frames, '_stream', return_value=decoder), self.assertRaises(RuntimeError):
                    review_frames.render(Path('video'), dest, stream, array('d', [0]), [0])
                self.assertEqual(list(dest.parent.iterdir()), [])
            second = dest.with_name('contact-sheet-02.png')
            second.write_bytes(b'old')
            with self.assertRaisesRegex(ValueError, '已存在'):
                review_frames.render(Path('video'), dest, stream, array('d', range(13)), list(range(13)))
            self.assertFalse(dest.exists())
            self.assertEqual(second.read_bytes(), b'old')

    def test_rotation_and_anamorphic_display(self):
        rotated = {'width': 160, 'height': 90, 'side_data_list': [{'rotation': -90}]}
        self.assertEqual(review_frames.layout(rotated)['frameWidth'], 270)
        wide = {'width': 90, 'height': 120, 'sample_aspect_ratio': '2:1'}
        self.assertEqual(review_frames.layout(wide)['frameWidth'], 480)


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'requires ffmpeg and ffprobe')
class ContactSheetTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.video = self.root / 'synthetic.mp4'
        self.out = self.root / 'review'

    @staticmethod
    def color(i):
        # An adjacent-frame mix-up changes every sample by much more than 4:2:0 rounding.
        return bytes(35 + (i * k % 190) for k in (47, 73, 109))

    def encode(self, count=15, w=54, h=96, pts=None):
        raw = b''.join(self.color(i) * (w * h) for i in range(count))
        timing = ['-vf', f"setpts='{pts}'", '-fps_mode', 'passthrough'] if pts else []
        subprocess.run([
            'ffmpeg', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{w}x{h}',
            '-framerate', '10', '-i', 'pipe:0', '-filter_threads', '1', *timing,
            '-an', '-c:v', 'libx264', '-threads', '1',
            '-bf', '0', '-qp', '0', '-pix_fmt', 'yuv420p', str(self.video)
        ], check=True, input=raw)

    def cues(self, times):
        path = self.root / 'cues.json'
        events = [{'id': f'cue-{i}', 't': t} for i, t in enumerate(times)]
        path.write_text(json.dumps({'schemaVersion': 1, 'fps': 10, 'events': events}), encoding='utf-8')
        return path

    def check_pixels(self, report):
        grid = report['sheetLayout']
        w, h, label = grid['frameWidth'], grid['frameHeight'], grid['labelHeight']
        for name in report['contactSheets']:
            path = self.out / name
            with path.open('rb') as file:
                width, height = struct.unpack('>II', file.read(24)[16:])
            raw = subprocess.check_output([
                'ffmpeg', '-v', 'error', '-threads', '1', '-i', str(path), '-pix_fmt', 'rgb24',
                '-threads:v', '1', '-f', 'rawvideo', 'pipe:1'
            ])
            self.assertEqual(len(raw), width * height * 3)
            items = [s for s in report['sampleFrames'] if s['sheet'] == name]
            self.assertEqual([item['cell'] for item in items], list(range(len(items))))
            for item in items:
                row, col = divmod(item['cell'], grid['columns'])
                x, y = col * w, row * (h + label)
                index = ((y + h // 2) * width + x + w // 2) * 3
                pixel = raw[index:index + 3]
                expected = self.color(item['frame'])
                self.assertLessEqual(max(abs(a - b) for a, b in zip(pixel, expected)), 8, item)
                footer = b''.join(raw[(j * width + x) * 3:(j * width + x + w) * 3]
                                  for j in range(y + h, y + h + label))
                self.assertEqual(footer, review_frames.label(item['t'], item['frame'], w))
                self.assertGreaterEqual(len(set(footer)), 6)

    def test_redirected_utf8_in_legacy_locale(self):
        # Use ASCII file names so a Latin-1 pipe and a C locale are isolated from path handling.
        question = '为什么这行没了？'
        self.encode(5)
        movie = self.root / 'labelled.mp4'
        subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-i', str(self.video), '-c', 'copy',
                        '-metadata', 'title=留住边缘', str(movie)], check=True)
        cues = self.root / 'cues.json'
        cues.write_text(json.dumps({'schemaVersion': 1, 'events': [
            {'id': 'zoom', 't': .3, 'question': question}]}), encoding='utf-8')
        env = dict(os.environ, PYTHONUTF8='0', LC_ALL='C', PYTHONCOERCECLOCALE='0',
                   PYTHONIOENCODING='latin-1')
        result = subprocess.run([sys.executable, '-B', media_review.__file__, movie.name,
                                 '--cues', cues.name, '--player', '--output-dir', self.out.name],
                                cwd=self.root, capture_output=True, env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        saved = json.loads((self.out / 'review.json').read_text(encoding='utf-8'))
        self.assertEqual(saved, json.loads(result.stdout.decode('utf-8')))
        self.assertEqual(saved['cueSamples'][0]['question'], question)
        meta = json.loads((self.out / 'probe.json').read_text(encoding='utf-8'))
        self.assertEqual(meta['format']['tags']['title'], '留住边缘')
        self.assertIn(question, (self.out / 'review.html').read_text(encoding='utf-8'))

    def test_uniform_sampling_includes_true_last_frame_and_pages(self):
        self.encode(15)
        report = media_review.review(self.video, self.out, count=15)
        self.assertTrue(report['ok'], report['errors'])
        self.assertEqual(report['frameCount'], 15)
        self.assertEqual(report['timing'], 'cfr')
        self.assertEqual(report['contactSheets'], ['contact-sheet.png', 'contact-sheet-02.png'])
        self.assertEqual(report['sheetLayout']['frameHeight'], 480)
        self.assertEqual([s['frame'] for s in report['sampleFrames']], list(range(15)))
        for i, t in enumerate(report['samples']):
            self.assertAlmostEqual(t, i / 10)
        self.assertEqual(report['visualReview'], 'pending')
        self.assertEqual(json.loads((self.out / 'review.json').read_text(encoding='utf-8')), report)
        self.check_pixels(report)
        with self.assertRaises(ValueError):
            media_review.review(self.video, self.out)

    def test_vfr_uses_neighbor_indices_instead_of_average_fps(self):
        # Six display timestamps in source ticks, offset by two seconds.
        self.video = self.video.with_suffix('.mkv')
        self.encode(6, 96, 54, '20+if(lte(N,1),N,if(eq(N,2),3,if(eq(N,3),8,if(eq(N,4),9,12))))')
        cues = self.cues([0, 0.41, 0.55, 0.56, 1.2])
        report = media_review.review(self.video, self.out, count=3, cues_path=cues)
        self.assertTrue(report['ok'], report['errors'])
        self.assertEqual(report['timing'], 'vfr')
        self.assertAlmostEqual(report['duration'], 1.3)
        self.assertEqual(report['sheetLayout']['frameWidth'], 480)
        self.assertEqual([s['frame'] for s in report['sampleFrames']], list(range(6)))
        self.assertEqual([round(s, 3) for s in report['samples']], [0, 0.1, 0.3, 0.8, 0.9, 1.2])
        events = report['cueSamples']
        self.assertEqual([e['frame'] for e in events], [0, 2, 2, 3, 5])
        self.assertEqual(events[0]['frames'], [0, 1])
        self.assertEqual(events[1]['frames'], [1, 2, 3])
        self.assertEqual(events[-1]['frames'], [4, 5])
        for event in events:
            self.assertEqual(event['samples'], [report['samples'][i] for i in event['frames']])
        self.check_pixels(report)

    def test_sixty_cues_still_launch_only_one_ffmpeg_decoder(self):
        self.encode(240)
        cues = self.cues([(4 * i + 1) / 10 for i in range(60)])
        with patch.object(subprocess, 'Popen', wraps=subprocess.Popen) as calls:
            report = media_review.review(self.video, self.out, count=30, cues_path=cues)
        self.assertTrue(report['ok'], report['errors'])
        decoders = [c for c in calls.call_args_list if c.args and c.args[0][0] == 'ffmpeg']
        self.assertEqual(len(decoders), 1)
        self.assertEqual(len(report['cueSamples']), 60)
        selected = [s['frame'] for s in report['sampleFrames']]
        self.assertEqual(selected, sorted(set(selected)))
        self.assertEqual(selected[-1], 239)
        self.assertTrue({i for i in range(240) if i % 4 != 3}.issubset(selected))
        self.assertGreaterEqual(len(report['contactSheets']), 15)

    def test_legacy_explicit_times_resolve_to_actual_frames(self):
        self.encode(4)
        path = self.root / 'selected.png'
        result = media_review.contact_sheet(self.video, path, 0.4, 3, [0.19, 0.16, 0.005])
        self.assertEqual(result, [0, 0.2])
        self.assertTrue(path.exists())

    def test_bad_cues_and_bad_pts_are_not_successful_checks(self):
        self.encode(4)
        with self.assertRaises(ValueError):
            media_review.review(self.video, self.out, cues_path=self.cues([2.0]))
        self.assertFalse(self.out.exists())
        with patch.object(media_review, 'frame_times', side_effect=ValueError('PTS invalid')):
            report = media_review.review(self.video, self.out)
        self.assertFalse(report['ok'])
        self.assertIn('PTS', report['errors'][0])
        self.assertFalse((self.out / 'contact-sheet.png').exists())


if __name__ == '__main__':
    unittest.main()
