import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))

import media_review
import review_player


class PlayerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.srt = self.root / '双语.srt'
        self.video = self.root / '测试 + #1% (A).mp4'
        self.out = self.root / 'report'

    def captions(self, text, duration=2):
        self.srt.write_text(text, encoding='utf-8')
        return review_player.parse_srt(self.srt, duration)

    def test_srt_utf8_bom_multiline_overlap_density(self):
        rows, info = self.captions(
            '\ufeff1\r\n00:00:00,000 --> 00:00:01,500\r\n一\r\n二\r\n \r\n'
            '2\r\n00:00:00.333 --> 00:00:00.666\r\n三 四\r\n\r\n'
            '00:00:01,000 --> 00:00:02,000\r\n末条')
        self.assertEqual(('一\n二', 0.333), (rows[0]['text'], rows[1]['start']))
        self.assertEqual([2, 3], info['overlapAt'])
        self.assertEqual({'index': 2, 'charsPerSecond': 6.0}, info['densest'])

    def test_invalid_text_or_times(self):
        for block in ('', '1\nbad\n文字', '1\n00:00:00,100 --> 00:00:01,999\n \n',
                      '00:00:00,100 --> 00:00:00,100\n零',
                      '00:00:00,100 --> 00:00:02,001\n越界',
                      '00:00:00,600 --> 00:00:01,000\n甲\n\n00:00:00,500 --> 00:00:01,100\n乙',
                      '00:70:67,000 --> 00:01:07,100\n错'):
            with self.subTest(block=block), self.assertRaises(ValueError):
                self.captions(block)
        self.captions('00:00:00,100 --> 00:00:01,667\n舍入', duration=5/3)

    def test_missing_subtitle_separator_cannot_hide_late_cue(self):
        for seq in ['2\n', '']:
            with self.subTest(seq=seq), self.assertRaisesRegex(ValueError, '空行'):
                self.captions('1\n00:00:00,000 --> 00:00:00,400\n第一段\n' + seq +
                              '00:00:03,500 --> 00:00:06,700\n越界')

    def test_safe_embedded_json_and_relative_links(self):
        self.out.mkdir()
        self.video.write_bytes(b'fixture')
        value = '</script><img src=x onerror=alert(1)>&'
        rows, info = self.captions(f'1\n00:00:00,020 --> 00:00:00,040\n{value}')
        report = {'duration': 2, 'audioTracks': 1, 'timing': 'vfr', 'ok': True,
                  'cueSamples': [{'id': value, 'frame': 1, 't': .05, 'question': value}],
                  'subtitles': info, 'source': str(self.video)}
        name = review_player.write_player(self.video, self.out, report, [0, .042, .1], rows)
        html = (self.out / name).read_text(encoding='utf-8')
        self.assertNotIn(str(self.root), html)
        self.assertNotIn(value, html)
        self.assertNotIn('@@REVIEW_DATA@@', html)
        data = json.loads(re.search('application/json">(.+?)</script>', html, re.DOTALL)[1])
        self.assertIn('%23', data['src'])
        self.assertIn('%25', data['src'])
        self.assertEqual(value, data['captions'][0]['text'])
        self.assertEqual(value, data['cues'][0]['question'])
        self.assertEqual(hashlib.sha256(b'fixture').hexdigest(), data['sha256'])
        with patch('review_player.os.path.relpath', side_effect=ValueError):
            self.assertEqual('', review_player._source(self.video, self.out))

    def test_questions_are_optional_text(self):
        data = {'schemaVersion': 1, 'events': [{'t': .1, 'id': 'jump', 'question': ' 被挡住了吗？ '}]}
        self.assertEqual('被挡住了吗？', media_review.cue_samples(data, 1, 24)[0]['question'])
        for bad in (True, None, '   '):
            data['events'][0]['question'] = bad
            with self.assertRaisesRegex(ValueError, 'question'):
                media_review.cue_samples(data, 1, 24)

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), '需要 FFmpeg')
    def test_cli_checks_subtitles_without_making_player_mandatory(self):
        subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-f', 'lavfi', '-i',
                        'color=red:s=80x128:d=1:r=4', '-c:v', 'mpeg4', str(self.video)], check=True)
        self.srt.write_text('1\n00:00:00,020 --> 00:00:01,100\n超时', encoding='utf-8')
        bad = media_review.review(self.video, self.out, srt=self.srt)
        self.assertFalse(bad['ok'])
        self.assertIn('超出', bad['errors'][0])
        self.assertFalse((self.out / 'review.html').exists())
        self.assertTrue((self.out / 'contact-sheet.png').is_file())
        self.srt.write_text('1\n00:00:00,020 --> 00:00:01,000\n测试', encoding='utf-8')
        cmd = [sys.executable, media_review.__file__, str(self.video), '--srt', str(self.srt),
               '--player', '--output-dir', str(self.root / 'ok')]
        ok = json.loads(subprocess.check_output(cmd, text=True))
        self.assertTrue(ok['ok'])
        self.assertEqual(ok['visualReview'], 'pending')
        self.assertEqual(ok['listeningReview'], 'not-applicable')
        self.assertTrue((self.root / 'ok' / ok['player']).is_file())
        self.assertEqual(ok['subtitles']['count'], 1)
        self.assertNotEqual(subprocess.run(cmd, capture_output=True, check=False).returncode, 0)


if __name__ == '__main__':
    unittest.main()
