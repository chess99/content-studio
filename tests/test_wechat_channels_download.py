import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / 'skills/media-download/scripts/wechat_channels_download.py'
spec = importlib.util.spec_from_file_location('wechat_channels_download', SCRIPT)
dl = importlib.util.module_from_spec(spec)
try:
    spec.loader.exec_module(dl)
except ModuleNotFoundError as exc:
    if exc.name != 'wx_channels_cli':
        raise
    raise unittest.SkipTest('请使用 uv run --with wx-downloader==0.1.2 运行测试')

LINK = 'https://weixin.qq.com/sph/AbC_42'


class WechatTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_normalization(self):
        self.assertEqual(dl.share_id(f'分享 {LINK}?tracking=secret。'), 'AbC_42')
        self.assertEqual(dl.share_id('https://channels.weixin.qq.com/finder-preview/pages/sph?id=AbC_42'), 'AbC_42')
        for text in ('https://weixin.qq.com.example/sph/123', LINK + '/other',
                     'https://weixin.qq.com/sph/..', 'https://user@weixin.qq.com/sph/123'):
            with self.assertRaises(dl.AppError):
                dl.share_id(text)

    @patch.object(dl.shutil, 'which', return_value='ffprobe')
    def test_no_login(self, _which):
        with patch.object(dl, 'load_auth', side_effect=dl.AppError('expired')), patch.object(dl, 'login') as login:
            with self.assertRaisesRegex(dl.AppError, '需要登录'):
                dl.download(LINK, self.root, allow_login=False)
            login.assert_not_called()

    @staticmethod
    def fake_download(source, client, config):
        path = Path(config['download_dir']) / 'example.mp4'
        subprocess.run(['ffmpeg', '-loglevel', 'error', '-f', 'lavfi', '-i', 'color=size=64x48',
                        '-f', 'lavfi', '-i', 'anullsrc', '-t', '0.3', '-c:v', 'mpeg4', str(path)], check=True)
        return {'path': str(path), 'description': '标题', 'author': '作者', 'url': 'secret'}

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), '需要 FFmpeg')
    def test_first_login_download_and_offline_reuse(self):
        with (patch.object(dl, 'load_auth', side_effect=[dl.AppError('missing'), {}]),
              patch.object(dl, 'login') as login, patch.object(dl, 'YuanbaoClient'),
              patch.object(dl, 'download_one', side_effect=self.fake_download) as fetch):
            info = dl.download(LINK + '?tracking=secret', self.root, allow_login=True)
            self.assertEqual(info['verification']['audio_tracks'], 1)
            self.assertEqual(info['verification']['width'], 64)
            self.assertEqual(fetch.call_args.args[0], LINK)
            login.assert_called_once()
            folder = Path(info['directory'])
            meta = json.loads((folder / 'metadata.json').read_text())
            self.assertNotIn('secret', json.dumps(meta))
            self.assertEqual(meta['source_url'], LINK)
            self.assertEqual(dl.download(LINK, self.root, allow_login=False)['status'], 'skipped')
            video = folder / 'source.mp4'
            video.write_bytes(b'X' * video.stat().st_size)
            with self.assertRaisesRegex(dl.AppError, '已有目录'):
                dl.download(LINK, self.root, allow_login=True)
            fetch.assert_called_once()

    def test_reject_audio_or_cover(self):
        for streams in ([{'codec_type': 'audio'}],
                        [{'codec_type': 'video', 'disposition': {'attached_pic': 1}}]):
            data = {'format': {'duration': '5'}, 'streams': streams}
            result = subprocess.CompletedProcess([], 0, stdout=json.dumps(data))
            with patch.object(subprocess, 'run', return_value=result), self.assertRaises(dl.AppError):
                dl.probe(self.root / 'source.mp4')

    @patch.object(dl.shutil, 'which', return_value='ffprobe')
    def test_error_cleans_up_partial_download(self, _which):
        with (patch.object(dl, 'load_auth', return_value={}), patch.object(dl, 'YuanbaoClient'),
              patch.object(dl, 'download_one', side_effect=dl.AppError('failed'))):
            with self.assertRaises(dl.AppError):
                dl.download(LINK, self.root, allow_login=False)
        self.assertEqual(list(self.root.iterdir()), [])
