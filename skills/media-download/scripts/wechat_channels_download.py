#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["wx-downloader==0.1.2"]
# ///
"""通过腾讯元宝解析微信视频号普通视频分享链接，校验后按分享码保存。"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from wx_channels_cli.auth import load_auth, login
from wx_channels_cli.client import YuanbaoClient
from wx_channels_cli.config import AppError
from wx_channels_cli.download import download_one


def share_id(text: str) -> str:
    match = re.search(r'https?://[^\s<>"“”]+', text)
    if match:
        url = urlsplit(match.group().rstrip('.,;，。；！!）)'))
        if url.scheme == 'https':
            if url.netloc == 'weixin.qq.com':
                path = re.fullmatch(r'/sph/([A-Za-z0-9_-]+)/?', url.path)
                if path:
                    return path[1]
            if (url.netloc == 'channels.weixin.qq.com'
                    and url.path == '/finder-preview/pages/sph'):
                ids = parse_qs(url.query).get('id', [])
                if len(ids) == 1 and re.fullmatch(r'[A-Za-z0-9_-]+', ids[0]):
                    return ids[0]
    raise AppError('请提供微信视频号 https://weixin.qq.com/sph/… 分享链接')


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def probe(path: Path) -> dict:
    result = subprocess.run(
        ['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(path)],
        capture_output=True, text=True, timeout=30,
    )
    if result.returncode:
        raise AppError('ffprobe 无法读取下载文件')
    data = json.loads(result.stdout)
    streams = data.get('streams', [])
    video = next((s for s in streams if s.get('codec_type') == 'video'
                  and not s.get('disposition', {}).get('attached_pic')), None)
    duration = float(data.get('format', {}).get('duration') or 0)
    if not video or not math.isfinite(duration) or duration <= 0:
        raise AppError('下载文件缺少有效视频流或时长')
    return {'method': 'ffprobe', 'width': video.get('width'), 'height': video.get('height'),
            'codec': video.get('codec_name'), 'duration_seconds': duration,
            'audio_tracks': sum(s.get('codec_type') == 'audio' for s in streams)}


def download(text: str, output: Path, *, allow_login: bool) -> dict:
    ident = share_id(text)
    source = f'https://weixin.qq.com/sph/{ident}'
    folder = output / ident
    video = folder / 'source.mp4'
    meta = folder / 'metadata.json'
    result = {'id': ident, 'directory': str(folder), 'files': 1}
    if folder.exists() or folder.is_symlink():
        if (not folder.is_symlink() and meta.is_file() and not meta.is_symlink()
                and video.is_file() and not video.is_symlink()):
            old = json.loads(meta.read_text(encoding='utf-8'))
            files = old.get('files') if isinstance(old, dict) else None
            if (isinstance(files, list) and len(files) == 1 and isinstance(files[0], dict)
                    and old.get('complete') is True and old.get('source_url') == source
                    and files[0].get('name') == video.name
                    and video.stat().st_size == files[0].get('size_bytes')
                    and sha256(video) == files[0].get('sha256')):
                return {**result, 'status': 'skipped'}
        raise AppError('已有目录缺少匹配的完整归档，请更换输出目录')

    if not shutil.which('ffprobe'):
        raise AppError('下载前请先安装 FFmpeg，校验视频需要 ffprobe')
    try:
        auth = load_auth()
    except AppError:
        if not allow_login:
            raise AppError('需要登录腾讯元宝，请在可交互环境中重试') from None
        login(emit=lambda message: print(message, file=sys.stderr, flush=True))
        auth = load_auth()

    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.wx-', dir=output) as tmp:
        config = {'download_dir': tmp, 'cache_dir': tmp, 'timeout': 60,
                  'retries': 2, 'quality': 'h264'}
        with YuanbaoClient(auth) as client:
            item = download_one(source, client, config)
        path = Path(item['path'])
        check = probe(path)
        record = {'name': video.name, 'kind': 'video', 'size_bytes': path.stat().st_size,
                  'sha256': sha256(path), 'verification': check}
        data = {'schema_version': 1, 'id': ident, 'source_url': source, 'type': 'video',
                'title': item['description'], 'author': item['author'],
                'complete': True, 'expected_file_count': 1, 'files': [record]}
        ready = Path(tmp) / 'ready'
        ready.mkdir()
        path.rename(ready / video.name)
        (ready / meta.name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n',
                                        encoding='utf-8')
        ready.rename(folder)
    return {**result, 'status': 'downloaded', 'verification': check}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('url', help='视频号短链、预览页链接或包含链接的分享文字')
    parser.add_argument('-o', '--output', required=True, type=Path)
    parser.add_argument('--no-login', action='store_true', help='没有本地登录状态时直接退出')
    args = parser.parse_args(argv)
    try:
        result = download(args.url, args.output.expanduser().resolve(), allow_login=not args.no_login)
    except (AppError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
        message = str(exc) if isinstance(exc, AppError) else type(exc).__name__
        print(json.dumps({'status': 'failed', 'error': message}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
