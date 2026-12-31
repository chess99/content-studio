#!/usr/bin/env python3
"""检查任意来源的成片，生成技术报告、分页联系表和可选的离线审片页。"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
import tempfile
from array import array
from fractions import Fraction
from pathlib import Path

if __package__:
    from . import review_frames, review_player
else:
    import review_frames
    import review_player

ROOT = Path(__file__).resolve().parents[1]


def run(args: list[str]) -> str:
    result = subprocess.run(args, capture_output=True, encoding='utf-8', errors='replace', check=False)
    if result.returncode:
        raise RuntimeError(result.stderr.strip()[-3000:])
    return result.stdout


def probe(path: Path) -> dict:
    return json.loads(run(['ffprobe', '-v', 'error', '-show_format', '-show_streams', '-of', 'json', str(path)]))


def video_stream(metadata: dict) -> dict | None:
    """Use the first video stream excluding attached cover art, matching V:0."""
    return next((s for s in metadata.get('streams', []) if s.get('codec_type') == 'video'
                 and not s.get('disposition', {}).get('attached_pic')
                 and not s.get('disposition', {}).get('timed_thumbnails')
                 and not s.get('disposition', {}).get('still_image')), None)


def frame_times(video: Path, *, metadata: dict | None = None) -> review_frames.FrameTimes:
    """按零基帧号索引，返回相对首帧 PTS 的实际秒数，适用于固定或可变帧率。"""
    stream = video_stream(metadata if metadata is not None else probe(video))
    if stream is None:
        raise ValueError('没有视频流')
    return review_frames.read_pts(video, stream)


def assess(metadata: dict, expected_duration: float | None = None,
           expected_size: tuple[int, int] | None = None, require_audio: bool = False, *,
           measured_duration: float | None = None) -> dict:
    video = video_stream(metadata)
    audio = [s for s in metadata.get('streams', []) if s.get('codec_type') == 'audio']
    errors = []
    if video is None:
        return {'ok': False, 'errors': ['没有视频流'], 'visualReview': 'pending', 'listeningReview': 'pending'}
    try:
        duration = float(video.get('duration') or metadata.get('format', {}).get('duration', 0))
    except (TypeError, ValueError):
        duration = 0
    if measured_duration is not None:
        duration = measured_duration
    if not math.isfinite(duration) or duration <= 0:
        duration = 0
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


def sample_times(duration: float, count: int, *, last_frame: float | None = None) -> list[float]:
    """没有帧索引时保留原估算方式。审片时以最后一帧的真实时码为末端。"""
    if count < 2:
        raise ValueError('至少需要两个取样目标')
    if last_frame is not None:
        return [i * last_frame / (count - 1) for i in range(count)]
    end = max(0, duration - min(0.1, duration / 4))
    return [round(i * end / (count - 1), 3) for i in range(count)]


def timestamp_ppm(second: float, path: Path) -> None:
    """保留独立时间标签接口。联系表直接在每格下方写入帧号和时码。"""
    path.write_bytes(b'P6\n480 30\n255\n' + review_frames.label(second, None, 480, 30))


def _events(cues: dict, duration: float, fps: float | None) -> list[dict]:
    """Check event times without inventing a frame rate for VFR media."""
    if type(cues.get('schemaVersion')) is not int or cues['schemaVersion'] != 1:
        raise ValueError('cues.schemaVersion 须为 1')
    if 'fps' in cues:
        rate = cues['fps']
        if (isinstance(rate, bool) or not isinstance(rate, (float, int))
                or not math.isfinite(rate) or rate <= 0):
            raise ValueError('cues.fps 须为正数')
        if fps is not None and abs(rate - fps) > 0.01:
            raise ValueError('cues.fps 与视频帧率不一致')
    events = cues.get('events')
    if not isinstance(events, list) or not 1 <= len(events) <= 60:
        raise ValueError('cues.events 须含 1–60 个关键点；长片可按段检查')
    result, ids = [], set()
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
        item = {'id': name, 't': second}
        if 'question' in event:
            if not isinstance(event['question'], str) or not event['question'].strip():
                raise ValueError(f'关键点 {name} 的 question 须为非空文本')
            item['question'] = event['question'].strip()
        result.append(item)
    return result


def cue_samples(cues: dict, duration: float, fps: float) -> list[dict]:
    """Return nominal sample times for callers without an actual frame index."""
    if isinstance(fps, bool) or not isinstance(fps, (int, float)) or not math.isfinite(fps) or fps <= 0:
        raise ValueError('fps 须为正数')
    result = _events(cues, duration, fps)
    end = max(0, duration - 1 / fps)
    for item in result:
        item['samples'] = [round(max(0, min(end, item['t'] + offset / fps)), 6)
                           for offset in (-1, 0, 1)]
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
            capture_output=True, encoding='utf-8', errors='replace', check=False,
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
                capture_output=True, encoding='utf-8', errors='replace', check=False,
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


def _indices(pts: array, duration: float, count: int, times: list[float] | None = None) -> set[int]:
    if times is None:
        times = sample_times(duration, count, last_frame=pts[-1])
    elif any(not math.isfinite(t) or t < 0 or t >= duration for t in times):
        raise ValueError('抽帧时码无效或超出视频范围')
    return {review_frames.nearest(pts, t) for t in times}


def contact_sheet(video: Path, output: Path, duration: float, count: int,
                  times: list[float] | None = None) -> list[float]:
    """返回实际取样秒数。每页至多 12 张，续页在原文件名后添加 -02、-03 等。"""
    metadata = probe(video)
    pts = frame_times(video, metadata=metadata)
    indices = sorted(_indices(pts, duration, count, times))
    return review_frames.render(video, output, video_stream(metadata), pts, indices)['samples']


def _cue_frames(cues: dict, report: dict, pts: array) -> list[dict]:
    # On VFR, avg_frame_rate is not a timeline grid. Validate the declared authoring rate
    # independently, then look up each event by its actual time and adjacent frame indices.
    fps = None
    if report['timing'] == 'cfr' and 'fps' in cues:
        try:
            fps = float(Fraction(report['frameRate']))
            if not math.isfinite(fps) or fps <= 0:
                raise ValueError()
        except (ValueError, ZeroDivisionError, TypeError):
            raise ValueError('无法读取有效视频帧率') from None
    result = _events(cues, report['duration'], fps)
    for event in result:
        hit = review_frames.nearest(pts, event['t'])
        frames = list(range(max(0, hit - 1), min(len(pts), hit + 2)))
        event.update(frame=hit, frames=frames, samples=[pts[i] for i in frames])
    return result


def review(video: Path, output: Path, **kwargs) -> dict:
    video, output = video.resolve(), output.resolve()
    if output == ROOT or ROOT in output.parents:
        raise ValueError('检查产物须写入外部主题目录或临时目录')
    if output.exists():
        raise ValueError('输出目录已存在，请使用新目录保留上次检查')
    count = kwargs.pop('count', 12)
    cues_path = kwargs.pop('cues_path', None)
    srt = kwargs.pop('srt', None)
    player = kwargs.pop('player', False)
    metadata = probe(video)
    report = assess(metadata, **kwargs)
    pts = array('d')
    if report.get('duration', 0) > 0:
        stream = video_stream(metadata)
        try:
            pts = frame_times(video, metadata=metadata)
            tick = review_frames.time_base(stream)
            # Display order can differ from the muxer's duration, particularly with VFR,
            # B-frames, a nonzero first PTS, or an audio track longer than the video.
            measured = pts[-1] + pts.last_duration
            if pts.last_duration and abs(measured - report['duration']) > tick / 2:
                original = report['duration']
                report = assess(metadata, **kwargs, measured_duration=measured)
                report['metadataDuration'] = original
            elif (not pts.last_duration and not stream.get('duration')
                  and (pts.origin != 0 or len(metadata['streams']) != 1)):
                # A container may include a leading edit or an audio/subtitle tail.
                # The last frame's PTS marks its start. It does not tell us its end.
                raise ValueError('缺少视频流及末帧时长，无法从含起点偏移或多流的容器确认画面终点')
            elif pts[-1] >= report['duration']:
                raise ValueError('末帧 PTS 超出视频时长且缺少帧时长')
            report['frameCount'] = len(pts)
            report['timing'] = 'vfr' if review_frames.variable_rate(pts, tick) else 'cfr'
        except (ValueError, RuntimeError) as error:
            pts = array('d')
            report['ok'] = False
            report['errors'].append(f'帧索引失败：{error}')
    elif cues_path is not None:
        raise ValueError('无法为缺少有效时长的视频检查关键点')
    if pts:
        indices = _indices(pts, report['duration'], count)
        if cues_path is not None:
            cues = json.loads(Path(cues_path).read_text(encoding='utf-8'))
            if not isinstance(cues, dict):
                raise ValueError('cues 文件须为 JSON 对象')
            report['cueSamples'] = _cue_frames(cues, report, pts)
            report['cueSource'] = str(Path(cues_path).resolve())
            for event in report['cueSamples']:
                indices.update(event['frames'])
    captions = []
    if srt is not None:
        try:
            captions, report['subtitles'] = review_player.parse_srt(Path(srt), report.get('duration', 0))
        except (ValueError, OSError) as error:
            report['ok'] = False
            report['errors'].append(f'字幕检查失败：{error}')
    report['source'] = str(video)
    output.mkdir(parents=True)
    (output / 'probe.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if pts:
        try:
            report.update(review_frames.render(video, output / 'contact-sheet.png', stream, pts, sorted(indices)))
        except (ValueError, RuntimeError) as error:
            report['ok'] = False
            report['errors'].append(f'抽帧失败：{error}')
        if player:
            # Browser seeks refer to the earliest media stream, not necessarily the video.
            origin = float(metadata.get('format', {}).get('start_time') or 0)
            offset = max(0, pts.origin - origin)
            report['player'] = review_player.write_player(
                video, output, report, pts, captions, offset=offset, media_start=origin)
    (output / 'review.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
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
    parser.add_argument('--srt', type=Path, help='核对 UTF-8 SRT 时码，在审片页中切换字幕')
    parser.add_argument('--player', action='store_true', help='生成本地 review.html，引用原始视频')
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
    try:
        report = review(args.video, args.output_dir, expected_duration=args.expect_duration,
                        expected_size=size, require_audio=args.require_audio, count=args.samples,
                        cues_path=args.cues, srt=args.srt, player=args.player)
    except (OSError, RuntimeError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding='utf-8')
    raise SystemExit(main())
