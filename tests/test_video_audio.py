import json
import math
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import video_audio as audio
import sfx_catalog as sources


def tone(path, duration, generator):
    rate = 16000
    with wave.open(str(path), 'wb') as output:
        output.setparams((1, 2, rate, 0, 'NONE', 'uncompressed'))
        output.writeframes(b''.join(struct.pack('<h', round(32767 * generator(i / rate)))
                                    for i in range(round(duration * rate))))


class AudioTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='audio-integration-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.voice = self.root / 'voice.wav'
        self.music = self.root / 'music.wav'
        self.click = self.root / 'click.wav'
        tone(self.voice, 3, lambda t: 0.18 * math.sin(2 * math.pi * 310 * t)
             if 0.6 < t < 1.3 or 2 < t < 2.7 else 0)
        tone(self.music, 3, lambda t: 0.07 * math.sin(2 * math.pi * 130 * t))
        tone(self.click, 0.4, lambda t: 0.4 * math.sin(2 * math.pi * 900 * t) * math.exp(-(t - 0.12) * 40)
             if t >= 0.12 else 0)

    def plan(self):
        return {'schemaVersion': 1, 'duration': 3, 'fps': 30,
                'events': [{'id': 'selected', 't': 1.6}], 'clips': [
                    {'id': 'voice', 'role': 'voice', 'file': 'voice.wav', 'at': 0},
                    {'id': 'music', 'role': 'music', 'file': 'music.wav', 'at': 0},
                    {'id': 'click', 'role': 'sfx', 'file': 'click.wav', 'gainDb': -8,
                     'sync': {'event': 'selected', 'anchor': 'onset'}}]}

    def test_overlapping_delayed_clips_are_trimmed_and_padded_to_finite_samples(self):
        plan = self.root / 'overlap.json'
        plan.write_text(json.dumps({'schemaVersion': 1, 'duration': 8, 'fps': 30, 'clips': [
            {'id': 'first', 'role': 'ambience', 'file': 'music.wav', 'at': 0},
            {'id': 'second', 'role': 'ambience', 'file': 'music.wav', 'at': 2},
        ]}))
        output = self.root / 'out'
        audio.mix(plan, output)
        stem = output / 'ambience.wav'
        self.assertLess(stem.stat().st_size, 8 * 48000 * 8 + 65536)
        self.assertEqual(len(audio.pcm(stem)), 8 * 48000)
        self.assertEqual(max(audio.pcm(stem, 6, 1)), 0)

    def test_actual_audio_landmarks_include_file_leading_silence(self):
        result = audio.inspect(self.click)
        self.assertAlmostEqual(result['onset'], 0.12, delta=0.002)
        self.assertGreater(result['peak'], 0.12)
        self.assertIsNone(audio.analyze_values(audio.array('f', [0] * 500))['onset'])
        self.assertEqual(result['sha256'], audio.sha(self.click))

    def test_ducking_uses_deepest_overlap_and_recovers(self):
        windows = [{'start': 1, 'end': 2, 'db': d, 'attack': .04, 'release': .3} for d in (6, 12)]
        self.assertAlmostEqual(audio.duck_factor(1.5, windows), 10 ** (-12 / 20))
        self.assertEqual(audio.duck_factor(0, windows), 1)
        self.assertEqual(audio.duck_factor(2.4, windows), 1)

    def test_mixing_produces_real_stems_alignment_and_encoded_measurements(self):
        plan = self.root / 'plan.json'
        data = self.plan()
        data['clips'][-1].update(fadeIn=0, fadeOut=0)
        plan.write_text(json.dumps(data))
        result = audio.mix(plan, self.root / 'mix')
        self.assertTrue(result['technicalOk'], result)
        self.assertEqual(result['normalization']['passes'], 2)
        self.assertLessEqual(result['encoded']['input_tp'], -1.4)
        self.assertLess(abs(result['encoded']['input_i'] + 16), 1)
        self.assertEqual(result['listeningReview'], 'pending')
        self.assertLess(abs(result['cues'][0]['alignment']['measuredErrorFrames']), 1)
        original_peak = audio.inspect(self.click)['samplePeakDbfs']
        stem_peak = audio.inspect(self.root / 'mix/sfx.wav')['samplePeakDbfs']
        self.assertAlmostEqual(stem_peak, original_peak - 8, delta=.3)
        raw = audio.rms(audio.pcm(self.root / 'mix/music.wav', .8, .2))
        quiet = audio.rms(audio.pcm(self.root / 'mix/music-ducked.wav', .8, .2))
        self.assertAlmostEqual(quiet / raw, 10 ** (-12 / 20), delta=.015)
        restored = audio.rms(audio.pcm(self.root / 'mix/music-ducked.wav', .2, .2))
        self.assertAlmostEqual(restored / raw, 1, delta=.02)
        video = self.root / 'silent.mp4'
        audio.ffmpeg('-f', 'lavfi', '-i', 'color=c=white:s=320x240:r=30:d=3', '-an', '-c:v', 'libx264', video)
        report = audio.mux(video, self.root / 'mix/master.wav', self.root / 'final.mp4', audio.targets({}))
        self.assertTrue(report['technicalOk'])
        self.assertEqual(report['sha256'], audio.sha(self.root / 'final.mp4'))
        self.assertTrue((self.root / 'final.audio-review.json').is_file())
        with self.assertRaises(ValueError):
            audio.mix(plan, self.root / 'mix')
        with self.assertRaises(ValueError):
            audio.mux(video, self.root / 'mix/master.wav', self.root / 'final.mp4', audio.targets({}))

    def test_invalid_or_conflicting_inputs_fail_before_creating_output(self):
        for duration in (float('nan'), 0, True, 700):
            with self.assertRaises(ValueError):
                audio.prepare_plan({**self.plan(), 'duration': duration}, self.root)
        plan = self.plan()
        plan['clips'][-1]['at'] = 1
        with self.assertRaises(ValueError):
            audio.prepare_plan(plan, self.root)
        with self.assertRaises(ValueError):
            audio.prepare_plan(self.plan(), self.root, self.voice)
        with self.assertRaises(ValueError):
            audio.external(audio.ROOT / 'output')
        # A linked ancestor still cannot redirect sound products into the tool repo.
        (self.root / 'repo').symlink_to(audio.ROOT, target_is_directory=True)
        with self.assertRaises(ValueError):
            audio.external(self.root / 'repo/new-output')

    def test_same_cue_sheet_and_peak_alignment_with_preroll(self):
        cues = self.root / 'cues.json'
        cues.write_text(json.dumps({'schemaVersion': 1, 'fps': 30, 'events': [{'id':'impact','t':.05}]}))
        plan = {'schemaVersion':1,'fps':30,'duration':3,'cues':'cues.json','clips':[
            {'id':'impact','role':'sfx','file':'click.wav','sync':{'event':'impact','anchor':'peak'}}]}
        clips, config, warnings = audio.prepare_plan(plan, self.root)
        self.assertEqual(clips[0]['at'], 0)
        self.assertGreater(clips[0]['preRollTrimmed'], .06)
        self.assertTrue(warnings)


class SourceTests(unittest.TestCase):
    def test_license_filter_does_not_trust_query_and_keeps_feedback(self):
        def card(sid, license_name, license_url, duration='.3'):
            return f'''<div class="bw-search__result"><div data-sound-id="{sid}" data-title="Click" data-username="Artist"
             data-duration="{duration}" data-num-downloads="100" data-mp3="https://cdn.freesound.org/previews/1/{sid}-lq.mp3">
             <div class="max-h-60px">A real switch <b>recording</b>.</div>
             <a href="{license_url}" title="License: {license_name}">license</a>
             <span aria-label="Average rating of 4.6"></span><span class="bw-rating__count">(43)</span></div></div>'''
        html = card('1', 'Creative Commons 0', 'https://creativecommons.org/publicdomain/zero/1.0/')
        html += card('2', 'Attribution NonCommercial', 'https://creativecommons.org/licenses/by-nc/4.0/')
        html += card('3', 'Attribution', 'https://creativecommons.org/licenses/by/3.0/')
        html += card('4', 'Creative Commons 0', '', duration='19')
        html += card('5', 'Attribution', 'https://creativecommons.org/licenses/by-nc/4.0/')
        results = sources.parse_results(html, {'cc0'}, 15)
        self.assertEqual([r['id'] for r in results], ['1'])
        self.assertEqual(results[0]['ratingCount'], 43)
        self.assertIn('recording', results[0]['description'])
        self.assertTrue(results[0]['previewUrl'].endswith('-hq.mp3'))
        self.assertFalse(results[0]['auditioned'])
        self.assertEqual([r['id'] for r in sources.parse_results(html, {'cc0','by'}, 15)], ['1','3'])

    def test_download_rejects_unknown_id_and_unsafe_hosts(self):
        for url in ('http://cdn.freesound.org/test', 'file:///etc/passwd', 'https://example.com/test'):
            with self.assertRaises(ValueError):
                sources.fetch(url)
        with self.assertRaises(ValueError):
            sources.download(Path('unused.json'), '../escape', Path('/tmp/unused-output'))


if __name__ == '__main__':
    unittest.main()
