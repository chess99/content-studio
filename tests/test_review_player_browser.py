"""可选的离线浏览器回归。直接运行 python3 tests/test_review_player_browser.py。

需要本机已有 Python Playwright、支持 H.264 的 Chromium 和带 libx264 的 FFmpeg。
可用 CHROMIUM 指定浏览器可执行文件。默认 unittest 发现时跳过，不下载依赖。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / 'tools'
ORIGIN = 'https://review.invalid'


def encode(path: Path) -> None:
    # 第 n 帧三通道均为 35 + 15n，按像素独立验证实际播放的帧。
    frames = b''.join(bytes([35 + n * 15]) * 112 * 64 * 3 for n in range(12))
    # 视频从 2s 开始，静音音轨约 1s。F2 的相对显示区间为 [0.4, 1.8)。
    subprocess.run([
        'ffmpeg', '-nostdin', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
        '-s', '112x64', '-r', '5', '-i', 'pipe:0',
        '-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo:d=5',
        '-vf', "setpts='2/TB+PTS+if(gte(N,3),6,0)'", '-fps_mode', 'vfr',
        '-af', 'asetpts=PTS+1/TB', '-c:a', 'aac', '-c:v', 'libx264', '-bf', '2',
        '-threads:v', '1', '-crf', '12', '-pix_fmt', 'yuv420p', str(path),
    ], input=frames, check=True)


def fixtures(page, html: Path, video: Path) -> None:
    """模拟同源静态文件及 Range，离线浏览器不需要本地端口。"""
    source = video.read_bytes()

    def serve(route):
        req = route.request
        if req.url == ORIGIN + '/review/review.html':
            return route.fulfill(content_type='text/html; charset=utf-8', body=html.read_bytes())
        if req.url != ORIGIN + '/' + video.name:
            return route.abort()
        headers = {'Accept-Ranges': 'bytes'}
        match = re.fullmatch(r'bytes=(\d+)-(\d*)', req.headers.get('range', ''))
        if not match:
            return route.fulfill(content_type='video/mp4', headers=headers, body=source)
        start, end = int(match[1]), min(len(source) - 1, int(match[2] or len(source)))
        if start > end:
            return route.fulfill(status=416, headers={'Content-Range': f'bytes */{len(source)}'})
        headers['Content-Range'] = f'bytes {start}-{end}/{len(source)}'
        return route.fulfill(status=206, content_type='video/mp4', headers=headers, body=source[start:end+1])

    page.route('**/*', serve)
    page.goto(ORIGIN + '/review/review.html')


@unittest.skipUnless(__name__ == '__main__' or os.getenv('REVIEW_BROWSER') == '1',
                     '可选浏览器回归，直接运行本文件或设置 REVIEW_BROWSER=1')
class BrowserTest(unittest.TestCase):
    def test_vfr_with_early_audio(self):
        try:
            from playwright.sync_api import expect, sync_playwright
        except ImportError:
            self.skipTest('未安装 Python Playwright')
        if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
            self.skipTest('需要 FFmpeg 和 FFprobe')
        if b'libx264 ' not in subprocess.check_output(['ffmpeg', '-hide_banner', '-encoders']):
            self.skipTest('需要 libx264 编码器')

        sys.path.insert(0, str(TOOLS))
        self.addCleanup(sys.path.remove, str(TOOLS))
        import media_review
        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
            exe = os.getenv('CHROMIUM') or shutil.which('chromium') or pw.chromium.executable_path
            if not Path(exe).is_file():
                self.skipTest('未找到本机 Chromium，可通过 CHROMIUM 指定')
            browser = pw.chromium.launch(executable_path=exe, headless=True,
                                         args=['--disable-background-networking', '--mute-audio'])
            context = browser.new_context(offline=True, service_workers='block')
            page = context.new_page()
            page.set_default_timeout(10000)
            if not page.evaluate("""document.createElement('video').canPlayType('video/mp4; codecs="avc1.64001e"')"""):
                self.skipTest('当前浏览器不支持 H.264')
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            root = Path(tmp)
            video, srt, out = root/'review.mp4', root/'captions.srt', root/'review'
            encode(video)
            srt.write_text('1\n00:00:00,000 --> 00:00:00,175\n首帧\n\n'
                           '2\n00:00:00,800 --> 00:00:01,500\n静止期间\n', encoding='utf-8')
            report = media_review.review(video, out, count=5, srt=srt, player=True)
            self.assertTrue(report['ok'], report['errors'])
            self.assertEqual(report['timing'], 'vfr')
            meta = json.loads((out/'probe.json').read_text(encoding='utf-8'))
            self.assertAlmostEqual(float(media_review.video_stream(meta)['start_time']), 2, places=3)
            self.assertTrue(0 < float(meta['format']['start_time']) < 2)
            fixtures(page, out/report['player'], video)
            clip, sub = page.locator('#video'), page.locator('#subtitle')
            expect(clip).to_have_js_property('readyState', 4, timeout=15000)
            page.locator('#showCaps').check()
            expect(sub).to_be_hidden()

            def check_frame(index):
                expect(clip).to_have_js_property('seeking', False)
                expect(page.locator('#frame')).to_have_text(f'F{index}')
                gray = clip.evaluate("""video => {
                    const ctx = document.createElement('canvas').getContext('2d')
                    ctx.drawImage(video, 0, 0)
                    return ctx.getImageData(52, 31, 1, 1).data[0]
                }""")
                self.assertAlmostEqual(gray, 35 + 15 * index, delta=4)

            page.locator('#transcript').click()
            page.locator('#list button').first.click()
            check_frame(0)
            expect(sub).to_be_visible()
            page.locator('#list button').nth(1).click()
            check_frame(2)
            expect(sub).to_have_text('静止期间')
            expect(sub).to_be_visible()
            expect(page.locator('#time')).to_have_text('00:00.800')
            page.keyboard.press('n')
            expect(page.locator('#note')).to_be_focused()
            page.locator('#note').fill('字幕太快')
            page.locator('#add').click()
            for index in (3, 4):
                page.keyboard.press('ArrowRight')
                check_frame(index)
            expect(sub).to_be_hidden()
            page.locator('#notes .item').click()
            check_frame(2)
            expect(sub).to_be_visible()
            expect(page.locator('#time')).to_have_text('00:00.800')

            with page.expect_download() as download:
                page.locator('#save').click()
            text = download.value.path().read_text(encoding='utf-8')
            self.assertIn('00:00.800 · F2', text)
            self.assertIn('字幕太快', text)
            self.assertIn(hashlib.sha256(video.read_bytes()).hexdigest(), text)
            self.assertNotIn(str(root), text)
            # 首看隐藏文件名与答案，已有记录仍可在返回后打开。
            page.evaluate("location.hash = 'first'")
            expect(page.locator('#firstPrompt')).to_be_visible()
            for element in ('name', 'list', 'showCaps', 'subtitle'):
                expect(page.locator('#' + element)).to_be_hidden()
            expect(clip).to_have_js_property('muted', True)
            page.locator('#first').click()
            expect(page.locator('#name')).to_have_text(video.name)
            page.locator('#notes .item').click()
            check_frame(2)
            self.assertEqual(errors, [])
            context.close()
            browser.close()


if __name__ == '__main__':
    unittest.main()
