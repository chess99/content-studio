#!/usr/bin/env python3
"""视频声音的本地分析、动作对位、分轨混音与响度检查；只依赖 FFmpeg。"""
from __future__ import annotations

import argparse
from array import array
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import struct
import wave

ROOT = Path(__file__).resolve().parents[1]
ANALYSIS_RATE = 48000
ROLES = ('voice', 'music', 'sfx', 'ambience')


def run(args: list[str]) -> subprocess.CompletedProcess:
    result = subprocess.run(args, capture_output=True, check=False)
    if result.returncode:
        raise ValueError(result.stderr.decode(errors='replace')[-2500:])
    return result


def ffmpeg(*args: str) -> subprocess.CompletedProcess:
    return run(['ffmpeg', '-hide_banner', '-nostdin', '-v', 'info', '-n', *map(str, args)])


def number(value, name: str, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f'{name} 须为 {low}–{high} 之间的有限数值')
    return float(value)


def external(path: Path) -> Path:
    path = path.expanduser().resolve()
    if path == ROOT or ROOT in path.parents:
        raise ValueError('声音产物须保存在内容库或外部临时目录')
    return path


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def probe(path: Path) -> dict:
    return json.loads(run(['ffprobe', '-v', 'error', '-show_format', '-show_streams', '-of', 'json', str(path)]).stdout)


def pcm(path: Path, start: float = 0, duration: float | None = None) -> array:
    args = ['-ss', str(start), '-i', str(path)]
    if duration is not None:
        args += ['-t', str(duration)]
    raw = ffmpeg(*args, '-map', '0:a:0', '-ac', '1', '-ar', str(ANALYSIS_RATE), '-f', 'f32le', '-').stdout
    values = array('f')
    values.frombytes(raw)
    if sys.byteorder != 'little':
        values.byteswap()
    if not values or any(not math.isfinite(v) for v in values):
        raise ValueError(f'没有有效音频采样：{path}')
    return values


def db(value: float) -> float | None:
    return round(20 * math.log10(value), 3) if value > 0 else None


def rms(values) -> float:
    return math.sqrt(sum(v * v for v in values) / len(values)) if values else 0.0


def analyze_values(values: array) -> dict:
    peak_index = max(range(len(values)), key=lambda i: abs(values[i]))
    peak = abs(values[peak_index])
    # Energy/activity is an alignment aid, not speech recognition or word alignment.
    threshold = max(10 ** (-60 / 20), peak * 0.1)
    onset = next((i for i, v in enumerate(values) if abs(v) >= threshold), None)
    window = round(ANALYSIS_RATE * 0.02)
    bins = [(i / ANALYSIS_RATE, (i + min(window, len(values) - i)) / ANALYSIS_RATE,
             rms(values[i:i + window])) for i in range(0, len(values), window)]
    active_threshold = max(10 ** (-50 / 20), max(v for _, _, v in bins) * 10 ** (-30 / 20))
    active = []
    for start, end, level in bins:
        if level < active_threshold:
            continue
        if active and start - active[-1][1] <= 0.15:
            active[-1][1] = end
        else:
            active.append([start, end])
    return {'duration': len(values) / ANALYSIS_RATE, 'onset': onset / ANALYSIS_RATE if onset is not None else None,
            'peak': peak_index / ANALYSIS_RATE, 'samplePeakDbfs': db(peak), 'rmsDbfs': db(rms(values)),
            'activeRegions': active, 'analysisRate': ANALYSIS_RATE}


def inspect(path: Path) -> dict:
    metadata = probe(path)
    streams = [s for s in metadata['streams'] if s['codec_type'] == 'audio']
    if not streams:
        raise ValueError('文件没有音频流')
    return {**analyze_values(pcm(path)), 'file': str(path.resolve()), 'sha256': sha(path),
            'codec': streams[0]['codec_name'], 'sampleRate': streams[0]['sample_rate'], 'channels': streams[0]['channels']}


def loudness(path: Path, target: dict) -> dict:
    text = ffmpeg('-i', path, '-map', '0:a:0', '-af',
                  f"loudnorm=I={target['lufs']}:TP={target['truePeak']}:LRA={target['lra']}:print_format=json",
                  '-f', 'null', '-').stderr.decode()
    matches = re.findall(r'\{[^{}]*"input_i"[^{}]*\}', text, re.S)
    if not matches:
        raise ValueError('FFmpeg 未返回响度测量')
    raw = json.loads(matches[-1])
    result = {key: float(value) for key, value in raw.items() if key not in ('normalization_type',)}
    if any(not math.isfinite(result[k]) for k in ('input_i', 'input_tp', 'input_lra', 'input_thresh', 'target_offset')):
        raise ValueError('音轨静音或无法进行有效响度测量')
    result['normalization_type'] = raw.get('normalization_type')
    return result


def targets(config: dict) -> dict:
    return {'lufs': number(config.get('lufs', -16), 'master.lufs', -40, -5),
            'truePeak': number(config.get('truePeak', -1.5), 'master.truePeak', -8, -0.5),
            'lra': number(config.get('lra', 11), 'master.lra', 1, 30)}


def normalize(source: Path, output: Path, target: dict) -> dict:
    # Leave 0.5 dB before AAC and measure the encoded result again.
    internal = {**target, 'truePeak': target['truePeak'] - 0.5}
    stats = loudness(source, internal)
    options = ':'.join(f'{key}={stats[value]}' for key, value in (
        ('measured_I', 'input_i'), ('measured_TP', 'input_tp'), ('measured_LRA', 'input_lra'),
        ('measured_thresh', 'input_thresh'), ('offset', 'target_offset')))
    result = ffmpeg('-i', source, '-map', '0:a:0', '-af',
                    f"loudnorm=I={internal['lufs']}:TP={internal['truePeak']}:LRA={internal['lra']}:{options}:linear=true:print_format=json",
                    '-ar', '48000', '-ac', '2', '-c:a', 'pcm_s24le', output)
    match = re.findall(r'\{[^{}]*"normalization_type"[^{}]*\}', result.stderr.decode(), re.S)
    return {'passes': 2, 'input': stats, 'mode': json.loads(match[-1])['normalization_type'] if match else 'unknown',
            'requested': target, 'encodingHeadroomDb': 0.5}


def duck_factor(t: float, windows: list[dict]) -> float:
    return min([1.0] + [1 - (1 - 10 ** (-w['db'] / 20)) * min(
        max(0, (t - w['start'] + w['attack']) / w['attack']), 1,
        max(0, (w['end'] + w['release'] - t) / w['release'])) for w in windows])


def write_envelope(path: Path, duration: float, windows: list[dict]) -> None:
    # A low-rate control signal avoids arbitrarily deep FFmpeg expressions for
    # long narration. It is resampled and multiplied with the background bus.
    with wave.open(str(path), 'wb') as output:
        output.setparams((1, 2, 200, 0, 'NONE', 'not compressed'))
        output.writeframes(b''.join(struct.pack('<h', round(32767 * duck_factor(i / 200, windows)))
                                    for i in range(math.ceil(duration * 200))))


def prepare_plan(plan: dict, base: Path, voice: Path | None = None) -> tuple[list[dict], dict, list[str]]:
    if not isinstance(plan, dict) or plan.get('schemaVersion') != 1:
        raise ValueError('audio-plan.schemaVersion 须为 1')
    duration = number(plan.get('duration'), 'duration', 0.1, 600)
    fps = number(plan.get('fps', 30), 'fps', 1, 120)
    clips = plan.get('clips', [])
    if not isinstance(clips, list) or len(clips) > 128:
        raise ValueError('clips 须为不超过 128 项的数组')
    if not all(isinstance(c, dict) for c in clips):
        raise ValueError('clip 须为对象')
    clips = list(clips)
    if voice:
        if any(c.get('role') == 'voice' for c in clips):
            raise ValueError('--voice 与 plan 中的人声轨只能选择一种')
        clips.insert(0, {'id': 'rendered-voice', 'role': 'voice', 'file': str(voice.resolve()), 'at': 0,
                         'source': {'kind': 'rendered', 'license': 'project-input'}})
    if not clips:
        raise ValueError('没有要混合的声音')
    cue_data = json.loads((base / plan['cues']).read_text(encoding='utf-8')) if plan.get('cues') else plan
    events = {}
    if cue_data.get('fps', fps) != fps:
        raise ValueError('关键点表与声音计划 fps 不一致')
    for event in cue_data.get('events', []):
        key = event.get('id')
        if not isinstance(key, str) or not key or key in events:
            raise ValueError('关键点 id 无效或重复')
        events[key] = number(event.get('t'), 'event.t', 0, duration)
    prepared, warnings, ids = [], [], set()
    for clip in clips:
        if not isinstance(clip, dict):
            raise ValueError('clip 须为对象')
        key, role = clip.get('id'), clip.get('role')
        if not isinstance(key, str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}', key) or key in ids or role not in ROLES:
            raise ValueError('clip id 或 role 无效、重复')
        ids.add(key)
        path = (base / clip['file']).resolve()
        source_duration = float(probe(path)['format']['duration'])
        start_in = number(clip.get('trimStart', 0), 'trimStart', 0, source_duration)
        length = number(clip.get('duration', min(source_duration - start_in, duration)), 'clip.duration', 0.001, min(source_duration - start_in, 600))
        stats = analyze_values(pcm(path, start_in, length))
        if stats['onset'] is None:
            raise ValueError(f'{key} 所选片段静音')
        offset = None
        sync = clip.get('sync')
        if sync:
            if 'at' in clip or sync.get('event') not in events or sync.get('anchor') not in ('onset', 'peak'):
                raise ValueError('sync 须指定已有 event 和 onset/peak，不能同时设置 at')
            offset = stats[sync['anchor']]
            start = events[sync['event']] - offset
        else:
            start = number(clip.get('at', 0), 'clip.at', 0, duration)
        pre_roll = max(0, -start)
        if pre_roll:
            warnings.append(f'{key} 片头前的 {pre_roll:.3f} 秒已裁去')
        start_in += pre_roll
        length = min(length - pre_roll, duration - max(0, start))
        if length <= 0:
            raise ValueError(f'{key} 没有位于影片内的声音')
        gain = number(clip.get('gainDb', 0), 'gainDb', -60, 24)
        fade_in = number(clip.get('fadeIn', min(0.005, length / 4)), 'fadeIn', 0, length)
        fade_out = number(clip.get('fadeOut', min(0.02, length / 4)), 'fadeOut', 0, length)
        source = clip.get('source', {})
        if not isinstance(source, dict) or not source.get('license'):
            warnings.append(f'{key} 缺少来源许可记录')
        prepared.append({**clip, 'path': path, 'at': max(0, start), 'trimStart': start_in,
                         'duration': length, 'gainDb': gain, 'fadeIn': fade_in, 'fadeOut': fade_out,
                         'analysis': stats, 'source': source, 'preRollTrimmed': pre_roll,
                         'alignment': {'event': sync['event'], 'anchor': sync['anchor'],
                                       'eventTime': events[sync['event']], 'offset': offset,
                                       'scheduledErrorFrames': 0.0} if sync else None})
    return prepared, {'duration': duration, 'fps': fps, 'master': targets(plan.get('master', {}))}, warnings


def mix(plan_path: Path, output: Path, voice: Path | None = None) -> dict:
    output = external(output)
    if output.exists():
        raise ValueError('输出目录已存在，请使用新版本目录')
    plan = json.loads(plan_path.read_text(encoding='utf-8'))
    clips, config, warnings = prepare_plan(plan, plan_path.resolve().parent, voice)
    output.mkdir(parents=True)
    duration, fps = config['duration'], config['fps']
    windows, prepared_files, errors = [], [], []
    with tempfile.TemporaryDirectory(prefix='video-audio-') as folder:
        work = Path(folder)
        for i, clip in enumerate(clips):
            file = work / f'clip-{i}.wav'
            filters = [f"volume={clip['gainDb']}dB"]
            # In FFmpeg duration=0 means use the sample-count default, not bypass.
            if clip['fadeIn'] > 0:
                filters.append(f"afade=t=in:d={clip['fadeIn']}")
            if clip['fadeOut'] > 0:
                filters.append(f"afade=t=out:st={max(0, clip['duration']-clip['fadeOut'])}:d={clip['fadeOut']}")
            ffmpeg('-ss', clip['trimStart'], '-i', clip['path'], '-t', clip['duration'], '-map', '0:a:0',
                   '-af', ','.join(filters), '-ar', '48000', '-ac', '2', '-c:a', 'pcm_f32le', file)
            prepared_files.append(file)
            after = analyze_values(pcm(file))
            if clip['alignment']:
                alignment = clip['alignment']
                measured = clip['at'] + after[alignment['anchor']]
                alignment['measuredErrorFrames'] = round((measured - alignment['eventTime']) * fps, 4)
                if abs(alignment['measuredErrorFrames']) > 2:
                    errors.append(f"{clip['id']} 淡入淡出后的声学落点偏差超过 2 帧")
            if clip['role'] == 'voice':
                for start, end in after['activeRegions']:
                    windows.append({'start': start + clip['at'], 'end': end + clip['at'], 'db': number(clip.get('duckDb', 12), 'voice.duckDb', 0, 24),
                                    'attack': 0.04, 'release': 0.3, 'reason': clip['id']})
            elif clip['role'] == 'sfx' and clip.get('duckDb', 0):
                amount = number(clip['duckDb'], 'duckDb', 0, 18)
                windows.append({'start': clip['at'], 'end': clip['at'] + clip['duration'], 'db': amount,
                                'attack': 0.04, 'release': 0.25, 'reason': clip['id']})
        stems = {}
        envelope = work / 'envelope.wav'
        write_envelope(envelope, duration, windows)
        for role in ROLES:
            members = [(i, c) for i, c in enumerate(clips) if c['role'] == role]
            if not members:
                continue
            args, parts = [], []
            for n, (i, clip) in enumerate(members):
                args += ['-i', str(prepared_files[i])]
                parts.append(f"[{n}:a]adelay={round(clip['at'] * 48000)}S:all=1[t{n}]")
            inputs = ''.join(f'[t{i}]' for i in range(len(members)))
            # Bound padding at its source. A timestamp-based trim after an infinite
            # apad can keep emitting silence if amix supplies discontinuous PTS.
            samples = round(duration * ANALYSIS_RATE)
            parts.append(f'{inputs}amix=inputs={len(members)}:normalize=0,'
                         f'apad=whole_len={samples},atrim=end_sample={samples},asetpts=N/SR/TB[stem]')
            stem = output / f'{role}.wav'
            byte_limit = samples * 2 * 4 + 65536
            ffmpeg(*args, '-filter_complex', ';'.join(parts), '-map', '[stem]', '-ar', '48000', '-ac', '2',
                   '-c:a', 'pcm_f32le', '-t', duration, '-fs', byte_limit, stem)
            if stem.stat().st_size >= byte_limit or abs(float(probe(stem)['format']['duration']) - duration) > 1 / ANALYSIS_RATE:
                raise ValueError(f'{role} 分轨超出预期长度，请检查输入音频')
            stems[role] = stem
            if role in ('music', 'ambience') and windows:
                ducked = output / f'{role}-ducked.wav'
                ffmpeg('-i', stem, '-i', envelope, '-filter_complex',
                       '[1:a]aresample=48000,pan=stereo|c0=c0|c1=c0[env];[0:a][env]amultiply[ducked]', '-map', '[ducked]',
                       '-ar', '48000', '-ac', '2', '-c:a', 'pcm_f32le', ducked)
                stems[role] = ducked
        args = [arg for path in stems.values() for arg in ('-i', str(path))]
        labels = ''.join(f'[{i}:a]' for i in range(len(stems)))
        raw = work / 'mix.wav'
        ffmpeg(*args, '-filter_complex', f'{labels}amix=inputs={len(stems)}:normalize=0[mix]', '-map', '[mix]', '-c:a', 'pcm_f32le', raw)
        norm = normalize(raw, output / 'master.wav', config['master'])
    ffmpeg('-i', output / 'master.wav', '-c:a', 'aac', '-b:a', '256k', output / 'preview.m4a')
    encoded = loudness(output / 'preview.m4a', config['master'])
    if encoded['input_tp'] > config['master']['truePeak'] + 0.1:
        errors.append('AAC 编码后的 true peak 超出设定上限')
    if abs(encoded['input_i'] - config['master']['lufs']) > 1:
        warnings.append('目标响度与最终测量差异超过 1 LU，需结合动态与峰值限制试听')
    # Required cues cannot silently disappear behind a resolver's fallback/skip.
    timing = []
    for clip in clips:
        if clip['role'] != 'sfx':
            continue
        at = clip['alignment']['eventTime'] if clip['alignment'] else clip['at'] + clip['analysis']['peak']
        at = max(0, min(at, duration - 0.001))
        level = db(rms(pcm(output / 'sfx.wav', max(0, at - 0.03), min(0.1, duration - at))))
        if level is None or level < -65:
            (errors if clip.get('required', True) else warnings).append(f"{clip['id']} 在关键点没有可测的音效能量")
        timing.append({'id': clip['id'], 'at': at, 'isolatedRmsDbfs': level, 'alignment': clip['alignment']})
    report = {'schemaVersion': 1, 'technicalOk': not errors, 'errors': errors, 'warnings': warnings,
              'duration': duration, 'fps': fps, 'planSha256': sha(plan_path), 'normalization': norm,
              'encoded': encoded, 'ducking': {'method': 'energy-regions-and-cues', 'overlap': 'deepest-wins', 'windows': windows},
              'clips': [{k: str(v) if isinstance(v, Path) else v for k, v in c.items()} | {'sha256': sha(c['path'])} for c in clips],
              'cues': timing, 'stems': {r: str(p) for r, p in stems.items()},
              'masterSha256': sha(output / 'master.wav'), 'listeningReview': 'pending'}
    (output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return report


def mux(video: Path, audio: Path, output: Path, target: dict) -> dict:
    output = external(output)
    if output.exists() or output.with_suffix('.audio-review.json').exists():
        raise ValueError('输出已存在，请使用新文件名')
    video_meta = probe(video)
    if not any(s['codec_type'] == 'video' for s in video_meta['streams']):
        raise ValueError('输入没有视频流')
    duration = float(video_meta['format']['duration'])
    audio_duration = float(probe(audio)['format']['duration'])
    if abs(duration - audio_duration) > 0.12:
        raise ValueError('声音与视频时长不一致，拒绝静默截断或补齐')
    output.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg('-i', video, '-i', audio, '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy', '-c:a', 'aac',
           '-b:a', '256k', '-t', duration, '-movflags', '+faststart', output)
    encoded = loudness(output, target)
    errors = ['编码后的 true peak 超出上限'] if encoded['input_tp'] > target['truePeak'] + 0.1 else []
    report = {'technicalOk': not errors, 'errors': errors, 'file': str(output), 'sha256': sha(output),
              'audioSha256': sha(audio), 'encoded': encoded, 'target': target, 'listeningReview': 'pending'}
    output.with_suffix('.audio-review.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    view = sub.add_parser('inspect'); view.add_argument('file', type=Path)
    mixer = sub.add_parser('mix'); mixer.add_argument('plan', type=Path); mixer.add_argument('--output-dir', type=Path, required=True); mixer.add_argument('--voice', type=Path)
    master = sub.add_parser('normalize'); master.add_argument('file', type=Path); master.add_argument('--output-dir', type=Path, required=True)
    joiner = sub.add_parser('mux'); joiner.add_argument('video', type=Path); joiner.add_argument('--audio', type=Path, required=True); joiner.add_argument('--output', type=Path, required=True)
    for command in (master, joiner):
        command.add_argument('--lufs', type=float, default=-16); command.add_argument('--true-peak', type=float, default=-1.5)
    args = parser.parse_args()
    try:
        if args.command == 'inspect':
            report = inspect(args.file)
        elif args.command == 'mix':
            report = mix(args.plan, args.output_dir, args.voice)
        elif args.command == 'normalize':
            duration = float(probe(args.file)['format']['duration'])
            with tempfile.TemporaryDirectory(prefix='audio-master-plan-') as temp:
                path = Path(temp) / 'plan.json'
                path.write_text(json.dumps({'schemaVersion': 1, 'duration': duration,
                    'master': {'lufs': args.lufs, 'truePeak': args.true_peak},
                    'clips': [{'id': 'input', 'role': 'voice', 'file': str(args.file.resolve()),
                               'source': {'kind': 'provided', 'license': 'project-input'}}]}), encoding='utf-8')
                report = mix(path, args.output_dir)
        else:
            report = mux(args.video, args.audio, args.output, targets({'lufs': args.lufs, 'truePeak': args.true_peak}))
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report.get('technicalOk', True) else 1
    except (ValueError, KeyError, OSError, TypeError) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding='utf-8')
    raise SystemExit(main())
