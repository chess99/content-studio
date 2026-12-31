"""本地字幕核对与审片工作页。只引用原片和同目录联系表，不嵌入媒体。"""
from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Sequence
from pathlib import Path
from urllib.parse import quote

TIME = r'([0-9]{2,}):([0-5][0-9]):([0-5][0-9])[,\.]([0-9]{3})'
TIMING = re.compile(TIME + r'\s*-->\s*' + TIME)
TEMPLATE = Path(__file__).with_name('review_player.html')


def _ms(parts: Sequence[str]) -> int:
    h, m, s, ms = map(int, parts)
    return ((h * 60 + m) * 60 + s) * 1000 + ms


def parse_srt(path: Path, duration: float) -> tuple[list[dict], dict]:
    """解析 UTF-8 SRT。保留原文与换行，重叠和阅读速度留给人看。"""
    text = path.read_text(encoding='utf-8-sig').strip()
    if not text:
        raise ValueError('字幕文件为空')
    lines = []
    overlaps = []
    previous_start, latest_end = -1, 0
    for index, block in enumerate(re.split(r'\n[ \t]*\n+', text), 1):
        rows = block.strip().splitlines()
        if rows and rows[0].strip().isdecimal():
            rows.pop(0)
        match = TIMING.fullmatch(rows[0].strip()) if rows else None
        body = '\n'.join(rows[1:]).strip()
        if not match or not body or '\0' in body:
            raise ValueError(f'第 {index} 段 SRT 缺少有效时码或正文')
        if any(TIMING.fullmatch(row.strip()) for row in rows[1:]):
            raise ValueError(f'第 {index} 段 SRT 正文内另有时码，请在两段之间留空行')
        values = match.groups()
        start, end = _ms(values[:4]), _ms(values[4:])
        if start >= end or start < previous_start:
            raise ValueError(f'第 {index} 段 SRT 时间倒置或顺序错误')
        # A subtitle rounded to the nearest ms may straddle the encoded endpoint.
        if start >= duration * 1000 or end > duration * 1000 + .500001:
            raise ValueError(f'第 {index} 段 SRT 超出视频时长')
        if start < latest_end:
            overlaps.append(index)
        previous_start, latest_end = start, max(end, latest_end)
        count = sum(not c.isspace() for c in body)
        lines.append({'index': index, 'start': start / 1000, 'end': end / 1000, 'text': body,
                      'cps': round(1000 * count / (end - start), 1)})
    fastest = max(lines, key=lambda row: row['cps'])
    return lines, {'name': path.name, 'count': len(lines), 'overlapAt': overlaps,
                   'densest': {'index': fastest['index'], 'charsPerSecond': fastest['cps']}}


def _source(video: Path, output: Path) -> str:
    try:
        relative = Path(os.path.relpath(video, output))
    except ValueError:  # Windows 跨卷时用页面内的本机选片器。
        return ''
    # 浏览器不应把文件名中的 #、问号、冒号、百分号当作媒体指令。
    return quote(relative.as_posix(), safe='/')


def _inline_json(data: dict) -> str:
    return (json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
            .replace('&', r'\u0026').replace('<', r'\u003c').replace('>', r'\u003e'))


def write_player(video: Path, output: Path, report: dict, pts: Sequence[float],
                 captions: list[dict], *, offset: float = 0.0, media_start: float = 0.0) -> str:
    """从可信模板生成单文件查看器。将原始探测信息、绝对路径留在 JSON 报告中。"""
    with video.open('rb') as src:
        digest = _digest(src)
    data = {
        'video': video.name, 'src': _source(video, output), 'sha256': digest,
        'offset': offset, 'origin': getattr(pts, 'origin', 0.0), 'mediaStart': media_start,
        'duration': report['duration'], 'pts': list(pts), 'ok': report['ok'],
        'timing': report['timing'], 'cues': report.get('cueSamples', []),
        'sheets': report.get('contactSheets', []), 'samples': report.get('sampleFrames', []),
        'captions': captions, 'overlapAt': report.get('subtitles', {}).get('overlapAt', []),
        'sound': bool(report['audioTracks']),
    }
    target = output / 'review.html'
    html = TEMPLATE.read_text(encoding='utf-8').replace('@@REVIEW_DATA@@', _inline_json(data))
    target.write_text(html, encoding='utf-8')
    report['sourceSha256'] = digest
    return target.name


def _digest(src) -> str:
    digest = hashlib.sha256()
    for block in iter(lambda: src.read(1 << 20), b''):
        digest.update(block)
    return digest.hexdigest()
