"""把一段本地视频或一段连续编号的 PNG 转成 cut.mjs 可用的无声恒帧率镜头。"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMUXERS = {'.mp4': 'mov', '.mov': 'mov', '.webm': 'matroska', '.mkv': 'matroska'}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def external(path: Path) -> Path:
    check(not path.is_relative_to(ROOT), '素材及输出须在 content-studio 仓库以外')
    return path


def local(root: Path, name: str, *, new=False) -> Path:
    parts = name.split('/')
    check(not re.search(r'[\\:\x00-\x1f*?%|;$`<>&\[\]{}]', name)
          and all(p not in ('', '.', '..') and not p.startswith('-') for p in parts),
          f'须为根目录内的本地相对文件名，不接受网址、命令或通配符 {name!r}')
    path = external(root / name)
    check(path.parent.resolve(strict=True) == path.parent and not path.is_symlink(),
          f'路径含软链或越界 {name}')
    if new:
        check(not path.exists(), f'输出已存在，请换名 {name}')
    else:
        check(path.is_file(), f'缺少普通源文件 {name}')
    return path


def png_size(path: Path) -> tuple[int, int]:
    """Accept one static PNG per file, including transparent and indexed PNGs."""
    with path.open('rb') as src:
        check(src.read(16) == b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR', f'无效 PNG {path.name}')
        header = src.read(17)
        check(len(header) == 17, f'残缺的 PNG 头 {path.name}')
        width, height = struct.unpack('>II', header[:8])
        has_pixels = False
        while True:
            chunk = src.read(8)
            check(len(chunk) == 8, f'残缺的 PNG {path.name}')
            length, kind = struct.unpack('>I4s', chunk)
            check(kind not in (b'acTL', b'fcTL', b'fdAT'), f'序列不能含 APNG {path.name}')
            if kind == b'IDAT' and length:
                has_pixels = True
            src.seek(length + 4, os.SEEK_CUR)
            if kind == b'IEND':
                check(width and height and has_pixels and length == 0 and src.tell() == os.fstat(src.fileno()).st_size,
                      f'每个文件须恰含一张完整 PNG {path.name}')
                return width, height


def sequence(root: Path, first: str, count: int) -> list[Path]:
    match = re.fullmatch(r'(.*?)([0-9]+)(\.[Pp][Nn][Gg])', first)
    check(match, '--first 须指向以数字结尾的第一张 PNG，例如 frames/shot-0001.png')
    prefix, number, extension = match.groups()
    images = []
    previous = None
    for index in range(int(number), int(number) + count):
        path = local(root, f'{prefix}{index:0{len(number)}}{extension}')
        size = png_size(path)
        if previous is not None:
            check(size == previous, f'序列中途改变画幅 {path.name}')
        images.append(path)
        previous = size
    return images


def media_input(path: Path) -> list[str]:
    demuxer = DEMUXERS.get(path.suffix.lower())
    check(demuxer, '只接受本地 MP4、MOV、WebM 或 MKV')
    # Force a concrete container even for a playlist renamed to a permitted extension.
    return ['-protocol_whitelist', 'file', '-format_whitelist', demuxer, '-f', demuxer, '-i', str(path)]


def probe(path: Path, *, count=False) -> tuple[dict, int]:
    cmd = ['ffprobe', '-v', 'error', '-threads', '2', *media_input(path),
           '-show_streams', '-of', 'json']
    if count:
        cmd.append('-count_frames')
    result = subprocess.run(cmd, capture_output=True, encoding='utf-8', errors='replace', check=False)
    check(not result.returncode and not result.stderr.strip(), f'无法检查 {path.name} {result.stderr[-800:]}')
    streams = json.loads(result.stdout).get('streams', [])
    videos = [s for s in streams if s['codec_type'] == 'video']
    if count and not videos:
        raise ValueError('所选范围没有画面，请核对视频起点与时长')
    check(len(videos) == 1 and not videos[0].get('disposition', {}).get('attached_pic'),
          '输入须有且仅有一条视频流，不含封面流')
    return videos[0], sum(s['codec_type'] == 'audio' for s in streams)


def encode(inputs, images, target: Path, *, fps, frames, width, height, background, start_us):
    scale = f'scale={width}:{height}:force_original_aspect_ratio=decrease:flags=lanczos,setsar=1'
    color = '0x' + background[1:]
    if images:
        graph = (
            f'[0:v:0]{scale},format=rgba[fg];color=c={color}:s={width}x{height}:r={fps},format=rgb24[bg];'
            '[bg][fg]overlay=(W-w)/2:(H-h)/2:shortest=1:eof_action=endall:format=rgb:alpha=straight,'
            'format=yuv420p,setsar=1[out]'
        )
    else:
        # The time base exactly represents both a microsecond and an output frame.
        # Round each source PTS up, so the current picture holds until the next arrives.
        # Pad the source directly: a synthetic backdrop must never fill an empty range.
        graph = (
            f'[0:v:0]settb=1/{fps * 1_000_000},setpts=PTS-STARTPTS-{start_us * fps},'
            f'fps={fps}:start_time=0:round=up,{scale},format=rgb24,'
            f'pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color={color},format=yuv420p[out]'
        )
    cmd = ['ffmpeg', '-v', 'error', '-nostdin', '-xerror', '-n', '-threads', '2',
           '-filter_complex_threads', '1', '-err_detect', 'crccheck+explode', *inputs,
           '-filter_complex', graph, '-map', '[out]', '-an', '-map_metadata', '-1', '-map_chapters', '-1',
           '-frames:v', str(frames), '-r', str(fps), '-c:v', 'libx264', '-threads:v', '2',
           '-crf', '15', '-movflags', '+faststart', str(target)]
    with tempfile.TemporaryFile() as log:
        with subprocess.Popen(cmd, stdin=subprocess.PIPE if images else subprocess.DEVNULL, stderr=log) as child:
            if images:
                try:
                    with child.stdin:
                        for path in images:
                            with path.open('rb') as src:
                                shutil.copyfileobj(src, child.stdin)
                except BrokenPipeError:
                    pass  # The FFmpeg exit status and decoded frame count are checked below.
            code = child.wait()
        size = log.tell()
        if code or size:
            log.seek(max(0, size - 1500))
            raise ValueError(f"镜头编码失败 {log.read().decode('utf-8', 'replace').strip()}")


def conform(*, root: str, output: str, fps: int, frames: int, size: str, first: str | None = None,
            video: str | None = None, start: str | None = None, background: str | None = None,
            drop_audio: bool = False) -> dict:
    """Conform one shot, verify it, then publish via a no-clobber hard link."""
    check(Path(root).is_absolute() and not str(root).startswith(('//', '\\\\')), '--root 须为本地绝对路径')
    base = external(Path(root).resolve(strict=True))
    check(base.is_dir(), '--root 须为已有目录')
    target = local(base, output, new=True)
    check(target.suffix.lower() == '.mp4', '输出须为 MP4')
    check(type(fps) is int and 1 <= fps <= 60, 'fps 须为 1–60 的整数')
    check(type(frames) is int and 1 <= frames <= 600 * fps, '镜头至少一帧，最长 600 秒')
    check(re.fullmatch(r'[0-9]+x[0-9]+', size), '画幅示例为 1080x1920')
    width, height = map(int, size.split('x'))
    check(all(240 <= n <= 4096 and not n % 2 for n in (width, height)), '宽高须为 240–4096 的偶数')
    check((first is None) != (video is None), '任选 --first 或 --video 其中一个')
    check(background is None or re.fullmatch(r'#[0-9A-Fa-f]{6}', background), '背景须为 #RRGGBB')
    images, audio, start_us = [], 0, 0
    if first is not None:
        check(start is None and not drop_audio, 'PNG 序列从首文件开始，不接受 --start 或 --drop-audio')
        check(background, 'PNG 须明确指定 --background 合成透明区域和留边')
        images = sequence(base, first, frames)
        inputs = ['-protocol_whitelist', 'pipe', '-f', 'image2pipe', '-framerate', str(fps),
                  '-c:v', 'png', '-i', 'pipe:0']
        source = {'first': first, 'last': images[-1].relative_to(base).as_posix()}
    else:
        check(start is not None and re.fullmatch(r'[0-9]+(?:\.[0-9]{1,6})?', start),
              '视频须指定 --start，从首个画面起算的非负秒数，最多六位小数')
        whole, _, fraction = start.partition('.')
        start_us = int(whole) * 1_000_000 + int(fraction.ljust(6, '0'))
        path = local(base, video)
        stream, audio = probe(path)
        check(not audio or drop_audio, '源视频有音轨，确认另行保留后用 --drop-audio 只取画面')
        check(stream.get('sample_aspect_ratio') in (None, '1:1'), '视频须为方形像素')
        fmt = stream.get('pix_fmt', '')
        tags = {k.lower(): str(v) for k, v in stream.get('tags', {}).items()}
        check(not fmt.startswith(('rgba', 'argb', 'bgra', 'abgr', 'yuva', 'gbrap', 'ya', 'pal8'))
              and tags.get('alpha_mode', '0') == '0',
              '带透明通道的视频请先转为 PNG 序列并指定合成背景')
        inputs = media_input(path)
        source = {'video': video, 'start': start_us / 1_000_000, 'audioTracks': audio}
    background = background or '#000000'
    with tempfile.TemporaryDirectory(dir=target.parent, prefix='.shot-') as tmp:
        movie = Path(tmp) / 'shot.mp4'
        encode(inputs, images, movie, fps=fps, frames=frames, width=width, height=height,
               background=background, start_us=start_us)
        encoded, tracks = probe(movie, count=True)
        check(encoded.get('nb_read_frames') == str(frames), '无法取满指定帧数，请核对起点、源时长和缺帧')
        check(not tracks and encoded['width'] == width and encoded['height'] == height
              and encoded.get('avg_frame_rate') == f'{fps}/1' and encoded.get('pix_fmt') == 'yuv420p'
              and encoded.get('sample_aspect_ratio') == '1:1'
              and not any(s.get('rotation') for s in encoded.get('side_data_list', [])),
              '输出画幅、帧率、方向、像素格式或音轨不符')
        os.link(movie, target)
    return {'src': output, 'inFrame': 0, 'frames': frames, 'fps': fps, 'width': width, 'height': height,
            'source': source, 'background': background, 'audioTracks': 0}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--root', required=True, help='片单所在目录的绝对路径')
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--first', help='连续 PNG 的第一张，例如 frames/shot-0001.png')
    group.add_argument('--video', help='本地视频文件')
    parser.add_argument('--start', help='视频起点，距首帧的秒数')
    parser.add_argument('--frames', type=int, required=True, help='目标帧数，PNG 每张对应一帧')
    parser.add_argument('--fps', type=int, required=True)
    parser.add_argument('--size', required=True, help='例如 1080x1920')
    parser.add_argument('--background', help='透明区域与留边用色 #RRGGBB，视频默认黑色')
    parser.add_argument('--drop-audio', action='store_true', help='确认只转画面，源音轨另行保留')
    parser.add_argument('--output', required=True, help='根目录下新 MP4 的相对路径')
    try:
        report = conform(**vars(parser.parse_args()))
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding='utf-8')
    raise SystemExit(main())
