#!/usr/bin/env python3
"""生成视频技术报告、单遍 FFmpeg 场景关键帧与带时间码的抽帧联系表；无需在线服务。"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def run(args: list[str]) -> str:
    result = subprocess.run(args, capture_output=True, text=True, check=False)
    if result.returncode:
        raise RuntimeError(result.stderr.strip()[-3000:])
    return result.stdout


def probe(path: Path) -> dict:
    return json.loads(run(['ffprobe', '-v', 'error', '-show_format', '-show_streams', '-of', 'json', str(path)]))


def assess(metadata: dict, expected_duration: float | None = None,
           expected_size: tuple[int, int] | None = None, require_audio: bool = False) -> dict:
    videos = [s for s in metadata.get('streams', []) if s.get('codec_type') == 'video' and not s.get('disposition', {}).get('attached_pic')]
    audio = [s for s in metadata.get('streams', []) if s.get('codec_type') == 'audio']
    errors = []
    if not videos:
        return {'ok': False, 'errors': ['没有视频流'], 'visualReview': 'pending', 'listeningReview': 'pending'}
    video = videos[0]
    duration = float(video.get('duration') or metadata.get('format', {}).get('duration', 0))
    if not math.isfinite(duration) or duration <= 0:
        errors.append('无法读取有效时长')
    if expected_duration is not None and abs(duration - expected_duration) > 0.15:
        errors.append(f'时长 {duration:.3f}s，与预期 {expected_duration}s 不符')
    size = (video.get('width'), video.get('height'))
    if expected_size is not None and size != expected_size:
        errors.append(f'画幅 {size}，与预期 {expected_size} 不符')
    if require_audio and not audio:
        errors.append('缺少要求的音轨')
    if video.get('pix_fmt') not in ('yuv420p', 'yuvj420p'):
        errors.append('像素格式非通用 8-bit 4:2:0，请核对目标平台兼容性')
    return {'ok': not errors, 'errors': errors, 'duration': duration, 'width': size[0], 'height': size[1],
            'videoCodec': video.get('codec_name'), 'pixelFormat': video.get('pix_fmt'),
            'frameRate': video.get('avg_frame_rate'), 'audioTracks': len(audio),
            'visualReview': 'pending', 'listeningReview': 'pending' if audio else 'not-applicable'}


def sample_times(duration: float, count: int) -> list[float]:
    # Exclude the exact endpoint, which has no frame. Include the first frame.
    end = max(0, duration - min(0.1, duration / 4))
    return [round(i * end / (count - 1), 3) for i in range(count)]


# Tiny fixed glyphs keep timestamps portable when FFmpeg lacks libfreetype/drawtext.
DIGITS = {
    '0': ['111','101','101','101','111'], '1': ['010','110','010','010','111'],
    '2': ['111','001','111','100','111'], '3': ['111','001','111','001','111'],
    '4': ['101','101','111','001','001'], '5': ['111','100','111','001','111'],
    '6': ['111','100','111','101','111'], '7': ['111','001','010','010','010'],
    '8': ['111','101','111','101','111'], '9': ['111','101','111','001','111'],
    '.': ['000','000','000','000','010'], 's': ['000','011','100','011','110'],
}


def timestamp_ppm(second: float, path: Path) -> None:
    width, height, scale = 480, 30, 3
    pixels = bytearray(bytes((24, 32, 31)) * width * height)
    for i, char in enumerate(f'{second:.2f}s'):
        for y, row in enumerate(DIGITS[char]):
            for x, bit in enumerate(row):
                if bit == '1':
                    for dy in range(scale):
                        for dx in range(scale):
                            offset = ((7 + y * scale + dy) * width + 12 + i * 12 + x * scale + dx) * 3
                            pixels[offset:offset + 3] = bytes((244, 240, 232))
    path.write_bytes(f'P6\n{width} {height}\n255\n'.encode() + pixels)


def cue_samples(cues: dict, duration: float, fps: float) -> list[dict]:
    """Validate a shared cue sheet and sample either side of each intended hit."""
    if cues.get('schemaVersion') != 1:
        raise ValueError('cues.schemaVersion 须为 1')
    declared_fps = cues.get('fps', fps)
    if (isinstance(declared_fps, bool) or not isinstance(declared_fps, (float, int))
            or not math.isfinite(declared_fps) or declared_fps <= 0 or abs(declared_fps - fps) > 0.01):
        raise ValueError('cues.fps 与视频帧率不一致')
    events = cues.get('events')
    if not isinstance(events, list) or not 1 <= len(events) <= 60:
        raise ValueError('cues.events 须含 1–60 个关键点；长片可按段检查')
    result, ids = [], set()
    end = max(0, duration - 1 / fps)
    for event in events:
        if not isinstance(event, dict):
            raise ValueError('关键点须为对象')
        name, second = event.get('id'), event.get('t')
        if not isinstance(name, str) or not name.strip() or name in ids:
            raise ValueError('关键点 id 须为非空且唯一的字符串')
        if (isinstance(second, bool) or not isinstance(second, (int, float))
                or not math.isfinite(second) or not 0 <= second < duration):
            raise ValueError(f'关键点 {name} 超出视频时长或时间无效')
        ids.add(name)
        result.append({'id': name, 't': second,
                       'samples': [round(max(0, min(end, second + offset / fps)), 6) for offset in (-1, 0, 1)]})
    return result


def throttle_and_cap_frames(candidates: list[tuple[float, Path]], *,
                            min_interval: float = 3.0, max_frames: int = 16) -> list[tuple[float, Path]]:
    """按最小时间间隔节流并限制最大关键帧数量，保留时间分布均匀性。"""
    if not candidates or max_frames <= 0:
        return []
    filtered: list[tuple[float, Path]] = []
    for ts, path in sorted(candidates, key=lambda x: x[0]):
        if not filtered or (ts - filtered[-1][0]) >= min_interval:
            filtered.append((ts, path))
    if len(filtered) <= max_frames:
        return filtered
    if max_frames == 1:
        return [filtered[0]]
    # Uniformly downsample across the timeline while keeping first and last frames.
    last_idx = len(filtered) - 1
    indices = sorted({round(i * last_idx / (max_frames - 1)) for i in range(max_frames)})
    return [filtered[i] for i in indices]


def extract_keyframes(video: Path, output_dir: Path, *, duration: float | None = None,
                      scene_threshold: float = 0.12, min_interval: float = 3.0,
                      max_frames: int = 16, width: int = 1280) -> list[dict]:
    """单遍 FFmpeg 场景变化抽帧 + 最小间隔节流 + 均匀兜底，输出高清关键帧供 OCR/审片。"""
    video = video.resolve()
    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    if duration is None:
        meta = probe(video)
        duration = float(meta.get('format', {}).get('duration') or 0)
    if duration <= 0:
        raise ValueError('无法读取有效视频时长')

    # Single-pass scene detection on 1 fps downsampled stream (fast + catches PPT/chart switches).
    with tempfile.TemporaryDirectory(prefix='content-studio-scene-') as tmp:
        tmp_dir = Path(tmp)
        vf = (f"fps=1,select='eq(n\\,0)+gt(scene\\,{scene_threshold})',"
              f"scale='min({width},iw)':-2,showinfo")
        proc = subprocess.run(
            ['ffmpeg', '-v', 'info', '-nostdin', '-i', str(video),
             '-vf', vf, '-fps_mode', 'vfr', str(tmp_dir / 'raw_%04d.jpg')],
            capture_output=True, text=True, check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"场景抽帧失败：{proc.stderr.strip()[-1000:]}")
        timestamps = [float(m.group(1)) for m in re.finditer(r'pts_time:([0-9]+(?:\.[0-9]+)?)', proc.stderr)]
        raw_files = sorted(tmp_dir.glob('raw_*.jpg'))
        candidates = list(zip(timestamps, raw_files))
        selected = throttle_and_cap_frames(candidates, min_interval=min_interval, max_frames=max_frames)

        # Fallback: if talking-head video had <4 scene cuts, do single-pass uniform sampling.
        if len(selected) < min(4, max_frames):
            fallback_count = min(max_frames, max(6, int(duration // 25) + 4))
            interval = max(min_interval, duration / fallback_count)
            fb_dir = tmp_dir / 'fallback'
            fb_dir.mkdir()
            fb_vf = f"fps=1/{interval:.3f},scale='min({width},iw)':-2,showinfo"
            fb_proc = subprocess.run(
                ['ffmpeg', '-v', 'info', '-nostdin', '-i', str(video),
                 '-vf', fb_vf, '-frames:v', str(fallback_count), str(fb_dir / 'fb_%04d.jpg')],
                capture_output=True, text=True, check=False,
            )
            if fb_proc.returncode != 0:
                raise RuntimeError(f"均匀兜底抽帧失败：{fb_proc.stderr.strip()[-1000:]}")
            fb_ts = [float(m.group(1)) for m in re.finditer(r'pts_time:([0-9]+(?:\.[0-9]+)?)', fb_proc.stderr)]
            fb_files = sorted(fb_dir.glob('fb_*.jpg'))
            selected = list(zip(fb_ts, fb_files))[:max_frames]

        results: list[dict] = []
        for idx, (ts, src) in enumerate(selected, 1):
            dest = output_dir / f'frame-{idx:03d}-{int(round(ts)):04d}s.jpg'
            dest.write_bytes(src.read_bytes())
            results.append({'index': idx, 'timestamp': round(ts, 2), 'path': str(dest), 'name': dest.name})
        return results


def contact_sheet(video: Path, output: Path, duration: float, count: int,
                  times: list[float] | None = None) -> list[float]:
    """构建带时间码的联系表：均匀抽帧走单遍 FFmpeg，任意 cue 时间点走并发抽取。"""
    if times is None:
        times = sample_times(duration, count)
        # Fast single-pass uniform extraction for contact sheet.
        cols = 3
        rows = math.ceil(len(times) / cols)
        fps_expr = f"{len(times)}/{max(duration, 0.1):.6f}"
        vf = (f"fps={fps_expr},scale=480:270:force_original_aspect_ratio=decrease,"
              f"pad=480:270:(ow-iw)/2:(oh-ih)/2:color=0x18201f,setsar=1,"
              f"tile={cols}x{rows}")
        run(['ffmpeg', '-v', 'error', '-nostdin', '-i', str(video),
             '-vf', vf, '-frames:v', '1', str(output)])
        return times

    with tempfile.TemporaryDirectory(prefix='content-studio-frames-') as folder:
        temporary = Path(folder)

        def render_one(item: tuple[int, float]) -> None:
            i, second = item
            label = temporary / f'timestamp_{i:03}.ppm'
            timestamp_ppm(second, label)
            vf = ("[0:v:0]scale=480:270:force_original_aspect_ratio=decrease,"
                  "pad=480:270:(ow-iw)/2:(oh-ih)/2:color=0x18201f,setsar=1[frame];"
                  "[frame][1:v]vstack=inputs=2[out]")
            run(['ffmpeg', '-v', 'error', '-nostdin', '-ss', str(second), '-i', str(video),
                 '-i', str(label), '-filter_complex', vf, '-map', '[out]', '-frames:v', '1',
                 str(temporary / f'{i:03}.png')])

        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(render_one, enumerate(times)))

        run(['ffmpeg', '-v', 'error', '-nostdin', '-framerate', '1', '-i', str(temporary / '%03d.png'),
             '-vf', f'tile=3x{math.ceil(len(times) / 3)}', '-frames:v', '1', str(output)])
    return times


def review(video: Path, output: Path, **kwargs) -> dict:
    video, output = video.resolve(), output.resolve()
    if output == ROOT or ROOT in output.parents:
        raise ValueError('检查产物须写入外部主题目录或临时目录')
    if output.exists():
        raise ValueError('输出目录已存在，请使用新目录保留上次检查')
    count = kwargs.pop('count', 12)
    cues_path = kwargs.pop('cues_path', None)
    metadata = probe(video)
    report = assess(metadata, **kwargs)
    times = None
    if cues_path is not None:
        if report.get('duration', 0) <= 0:
            raise ValueError('无法为缺少有效时长的视频检查关键点')
        try:
            fps = float(Fraction(report['frameRate']))
            if not math.isfinite(fps) or fps <= 0:
                raise ValueError()
        except (ValueError, ZeroDivisionError, TypeError):
            raise ValueError('无法读取有效视频帧率') from None
        cues = json.loads(Path(cues_path).read_text(encoding='utf-8'))
        if not isinstance(cues, dict):
            raise ValueError('cues 文件须为 JSON 对象')
        report['cueSamples'] = cue_samples(cues, report['duration'], fps)
        report['cueSource'] = str(Path(cues_path).resolve())
        times = sorted(set(sample_times(report['duration'], count)
                           + [t for event in report['cueSamples'] for t in event['samples']]))
    output.mkdir(parents=True)
    (output / 'probe.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + '\n')
    if report.get('duration', 0) > 0:
        try:
            report['samples'] = contact_sheet(video, output / 'contact-sheet.png', report['duration'], count, times)
        except RuntimeError as error:
            report['ok'] = False
            report['errors'].append(f'抽帧失败：{error}')
    report['source'] = str(video)
    (output / 'review.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('video', type=Path)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--expect-duration', type=float)
    parser.add_argument('--expect-size', help='例如 1920x1080')
    parser.add_argument('--require-audio', action='store_true')
    parser.add_argument('--cues', type=Path, help='共享关键点 JSON；额外抽取动作前、落点及动作后画面')
    parser.add_argument('--samples', type=int, default=12, choices=range(3, 31))
    args = parser.parse_args()
    size = None
    if args.expect_size:
        try:
            size = tuple(map(int, args.expect_size.split('x')))
            if len(size) != 2 or min(size) <= 0:
                raise ValueError()
        except ValueError:
            parser.error('--expect-size 须为正整数宽x高，例如 1920x1080')
    if args.expect_duration is not None and (not math.isfinite(args.expect_duration) or args.expect_duration <= 0):
        parser.error('--expect-duration 须为正数')
    report = review(args.video, args.output_dir, expected_duration=args.expect_duration,
                    expected_size=size, require_audio=args.require_audio, count=args.samples, cues_path=args.cues)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
