"""按视频显示顺序取帧，逐页写出附真实时码的联系表。只依赖标准库和 FFmpeg。"""

from __future__ import annotations

import math
import re
import struct
import subprocess
import tempfile
import zlib
from array import array
from bisect import bisect_left
from contextlib import contextmanager
from fractions import Fraction
from itertools import pairwise
from pathlib import Path

PAGE_SIZE = 12
LABEL_HEIGHT = 32
BACKGROUND = bytes((24, 32, 31))


@contextmanager
def _stream(command: list[str]):
    """Drain stdout incrementally. Keep diagnostics off the pipe to avoid deadlocks."""
    with tempfile.TemporaryFile() as errors, subprocess.Popen(
        command, stdout=subprocess.PIPE, stderr=errors
    ) as process:
        try:
            yield process.stdout
        except BaseException as error:
            process.kill()
            process.wait()
            if isinstance(error, RuntimeError) and errors.tell():
                errors.seek(max(0, errors.tell() - 1200))
                detail = errors.read().decode('utf-8', 'replace').strip()
                raise RuntimeError(f'{error} ({command[0]}: {detail})') from error
            raise
        status = process.wait()
        size = errors.tell()
        if status or size:  # Both commands use -v error. ffprobe can exit 0 after decoder errors.
            errors.seek(max(0, size - 2000))
            detail = errors.read().decode('utf-8', 'replace').strip()
            raise RuntimeError(f'{command[0]} 读取失败 ({status}) {detail}')


def time_base(stream: dict) -> Fraction:
    try:
        tick = Fraction(stream['time_base'])
        if tick > 0 and math.isfinite(tick):
            return tick
    except (KeyError, TypeError, ValueError, ZeroDivisionError, OverflowError):
        pass
    raise ValueError('无法读取视频时间基准 time_base')


class FrameTimes(array):
    """Relative display times plus the stream origin and final decoded frame duration."""
    origin = 0.0
    last_duration = 0.0

    def __new__(cls):
        return super().__new__(cls, 'd')


def read_pts(video: Path, stream: dict) -> FrameTimes:
    """Index frame PTS in display order. One double per frame, without loading ffprobe JSON."""
    tick = time_base(stream)
    numerator, denominator = tick.numerator, tick.denominator
    pts = FrameTimes()
    start = None
    command = [
        'ffprobe', '-v', 'error', '-threads', '2', '-select_streams', 'V:0',
        '-show_entries', 'frame=pts,duration,pkt_duration', '-of', 'compact=p=1', str(video),
    ]
    with _stream(command) as lines:
        for line in lines:
            # Some codecs also emit side_data records, including empty trailing fields.
            if not line.startswith(b'frame'):
                continue
            match = re.match(rb'frame\|pts=(-?\d+)(?:\||\s|$)', line)
            if match is None:
                raise ValueError(f'第 {len(pts)} 帧缺少有效 PTS')
            raw = int(match[1])
            if start is None:
                start = raw
                pts.origin = start * numerator / denominator
            seconds = (raw - start) * numerator / denominator
            if not math.isfinite(seconds) or (pts and seconds <= pts[-1]):
                raise ValueError(f'第 {len(pts)} 帧的 PTS 无效或未递增')
            pts.append(seconds)
            last = line
    if not pts:
        raise ValueError('未读到带 PTS 的视频帧')
    duration = re.search(rb'\|(?:pkt_)?duration=(\d+)', last)
    if duration:
        pts.last_duration = int(duration[1]) * numerator / denominator
    return pts


def variable_rate(pts: array, tick: float | Fraction) -> bool:
    # A rational constant frame rate can round to alternating adjacent time-base ticks.
    if len(pts) < 3:
        return False
    gaps = (b - a for a, b in pairwise(pts))
    lo = hi = next(gaps)
    tolerance = float(tick) * 1.01
    for gap in gaps:
        lo, hi = min(lo, gap), max(hi, gap)
        if hi - lo > tolerance:
            return True
    return False


def nearest(pts: array, target: float) -> int:
    """Choose the earlier frame at an exact midpoint, even for fractional time bases."""
    index = bisect_left(pts, target)
    if index == 0:
        return 0
    if index == len(pts) or target <= (pts[index - 1] + pts[index]) / 2 + 1e-12:
        return index - 1
    return index


def layout(stream: dict) -> dict:
    try:
        aspect = float(Fraction(stream['sample_aspect_ratio'].replace(':', '/')))
    except (KeyError, AttributeError, ValueError, ZeroDivisionError):
        aspect = 1
    ratio = stream['width'] * (aspect if aspect > 0 else 1) / stream['height']
    rotation = next((s['rotation'] for s in stream.get('side_data_list', []) if 'rotation' in s),
                    stream.get('tags', {}).get('rotate', 0))
    if round(float(rotation) / 90) % 2:
        ratio = 1 / ratio  # FFmpeg automatically applies the stream display matrix.
    w, h, cols = (270, 480, 4) if ratio < 1 else (480, 270, 3)
    return {'columns': cols, 'rows': PAGE_SIZE // cols, 'frameWidth': w,
            'frameHeight': h, 'labelHeight': LABEL_HEIGHT}


# Fixed bitmap glyphs work on machines without Pillow, fonts or FFmpeg drawtext.
DIGITS = {
    '0': (14, 17, 19, 21, 25, 17, 14), '1': (4, 12, 4, 4, 4, 4, 14),
    '2': (14, 17, 1, 6, 8, 16, 31), '3': (30, 1, 1, 14, 1, 1, 30),
    '4': (2, 6, 10, 18, 31, 2, 2), '5': (31, 16, 30, 1, 1, 17, 14),
    '6': (6, 8, 16, 30, 17, 17, 14), '7': (31, 1, 2, 4, 8, 8, 8),
    '8': (14, 17, 17, 14, 17, 17, 14), '9': (14, 17, 17, 15, 1, 2, 12),
    '.': (0, 0, 0, 0, 0, 6, 6), ':': (0, 6, 6, 0, 6, 6, 0),
    'F': (31, 16, 16, 30, 16, 16, 16), ' ': (0,) * 7, 's': (0, 0, 15, 16, 14, 1, 30),
}


def label(second: float, frame: int | None, width: int, height: int = LABEL_HEIGHT) -> bytearray:
    elapsed, millis = divmod(round(second * 1000), 1000)
    hours, elapsed = divmod(elapsed, 3600)
    minutes, secs = divmod(elapsed, 60)
    code = f'{hours:02}:{minutes:02}:{secs:02}.{millis:03}'
    text = f'{code} F{frame:04}' if frame is not None else f'{second:.2f}s'
    pixels = bytearray(BACKGROUND) * (width * height)
    scale = min(2, (width - 12) // (6 * len(text)))
    top = (height - 7 * scale) // 2
    for i, char in enumerate(text):
        color = bytes((244, 240, 232) if i <= len(code) else (105, 224, 207)) * scale
        for y, bits in enumerate(DIGITS[char]):
            for x in range(5):
                if bits & (16 >> x):
                    at = ((top + y * scale) * width + 6 + (i * 6 + x) * scale) * 3
                    for _ in range(scale):
                        pixels[at:at + len(color)] = color
                        at += width * 3
    return pixels


def _save_png(path: Path, width: int, height: int, scanlines: bytearray):
    """Single 8-bit RGB page with unfiltered scanlines (one leading zero per row)."""
    def chunk(tag, data):
        out.write(struct.pack('>I', len(data)))
        out.write(tag)
        out.write(data)
        out.write(struct.pack('>I', zlib.crc32(data, zlib.crc32(tag))))

    with path.open('xb') as out:
        out.write(b'\x89PNG\r\n\x1a\n')
        chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
        chunk(b'IDAT', zlib.compress(scanlines, level=3))
        chunk(b'IEND', b'')


def _page(pipe, path: Path, indices: list[int], pts: array, grid: dict) -> list[dict]:
    w, h, cols = grid['frameWidth'], grid['frameHeight'], grid['columns']
    width = w * min(cols, len(indices))
    height = (h + LABEL_HEIGHT) * math.ceil(len(indices) / cols)
    stride = width * 3 + 1
    canvas = bytearray(b'\0' + BACKGROUND * width) * height
    samples = []
    for cell, index in enumerate(indices):
        raw = pipe.read(w * h * 3)
        if len(raw) != w * h * 3:
            raise RuntimeError(f'第 {index} 帧解码不完整')
        x, y = (cell % cols) * w, (cell // cols) * (h + LABEL_HEIGHT)
        at = y * stride + 1 + x * 3
        for pixels in (raw, label(pts[index], index, w)):
            for i in range(0, len(pixels), 3 * w):
                canvas[at:at + w * 3] = pixels[i:i + w * 3]
                at += stride
        samples.append({'frame': index, 't': pts[index], 'sheet': path.name, 'cell': cell})
    _save_png(path, width, height, canvas)
    return samples


def _selection(indices: list[int]) -> str:
    """Compact consecutive cues, then balance the expression to stay below FFmpeg's depth limit."""
    spans = []
    for index in indices:
        if spans and index == spans[-1][1] + 1:
            spans[-1][1] = index
        else:
            spans.append([index, index])

    def branch(lo, hi):
        if hi - lo == 1:
            first, last = spans[lo]
            return f'eq(n,{first})' if first == last else f'between(n,{first},{last})'
        mid = (lo + hi) // 2
        return f'if(lt(n,{spans[mid][0]}),{branch(lo, mid)},{branch(mid, hi)})'

    return branch(0, len(spans))


def render(video: Path, output: Path, stream: dict, pts: array, indices: list[int]) -> dict:
    """Decode one batch of selected display-order frames. Stage pages until the count matches."""
    if not indices or indices != sorted(set(indices)) or indices[0] < 0 or indices[-1] >= len(pts):
        raise ValueError('抽帧序号须在视频范围内且严格递增')
    pages = [output.name] + [f'{output.stem}-{n:02}{output.suffix}'
                             for n in range(2, math.ceil(len(indices) / PAGE_SIZE) + 1)]
    for name in pages:
        target = output.parent / name
        if target.exists() or target.is_symlink():
            raise ValueError(f'联系表已存在，请使用新路径 {target}')
    grid = layout(stream)
    w, h = grid['frameWidth'], grid['frameHeight']
    selection = _selection(indices)
    vf = (f"select='{selection}',"
          f"scale='if(gt(dar,{w}/{h}),{w},max(1,round({h}*dar)))':"
          f"'if(gt(dar,{w}/{h}),max(1,round({w}/dar)),{h})',"
          f"format=rgb24,setsar=1,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=0x18201f")
    command = [
        'ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-threads', '2', '-filter_threads', '1',
        '-i', str(video), '-map', '0:V:0', '-vf', vf, '-fps_mode', 'passthrough',
        '-c:v', 'rawvideo', '-threads:v', '1', '-pix_fmt', 'rgb24', '-f', 'rawvideo', 'pipe:1',
    ]
    samples = []
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        with _stream(command) as pipe:
            for number, name in enumerate(pages):
                start = number * PAGE_SIZE
                page = Path(folder) / name
                samples.extend(_page(pipe, page, indices[start:start + PAGE_SIZE], pts, grid))
            if pipe.read(1):
                raise RuntimeError('解码帧数超过预期')
        for name in pages:
            (Path(folder) / name).replace(output.parent / name)
    return {'contactSheets': pages, 'sheetLayout': grid, 'sampleFrames': samples,
            'samples': [s['t'] for s in samples]}
