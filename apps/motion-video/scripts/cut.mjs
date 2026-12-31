#!/usr/bin/env node
import {spawnSync} from 'node:child_process';
import {linkSync, lstatSync, mkdtempSync, readFileSync, realpathSync, rmSync, statSync} from 'node:fs';
import {basename, dirname, extname, isAbsolute, join, relative, resolve, sep} from 'node:path';
import {fileURLToPath} from 'node:url';
import {parseArgs} from 'node:util';
import {dimensions, externalPath} from './video.mjs';

function check(condition, message) {
  if (!condition) throw new Error(message);
}
function fields(value, allowed, label) {
  check(value && typeof value === 'object' && !Array.isArray(value), label + ' 须为对象。');
  for (const key of Object.keys(value)) check(allowed.includes(key), `${label} 未知字段：${key}`);
}
const text = s => typeof s === 'string' && s.trim().length > 0;
const frame = n => Number.isSafeInteger(n) && n >= 0;

// All intervals are [startFrame, endFrame). Seconds only appear at the review/audio boundary.
export function timeline(plan) {
  fields(plan, ['schemaVersion', 'fps', 'width', 'height', 'master', 'shots'], '片单');
  const {schemaVersion = 1, fps, width, height, master, shots} = plan;
  check(schemaVersion === 1, '仅支持 schemaVersion: 1。');
  check(Number.isInteger(fps) && fps >= 1 && fps <= 60, 'fps 须为 1–60 的整数。');
  check(Array.isArray(shots) && shots.length >= 1 && shots.length <= 60, 'shots 须含 1–60 镜。');
  check(master === undefined || text(master), 'master 须为 WAV 相对路径。');
  const ids = new Set();
  let totalFrames = 0;
  const cuts = shots.map((shot, index) => {
    fields(shot, ['id', 'intent', 'src', 'origin', 'rights', 'evidence', 'frames', 'inFrame', 'cue', 'question'], `shots[${index}]`);
    const {id, intent, src, origin, rights, evidence, inFrame = 0, frames, cue = 0} = shot;
    check(text(id) && id === id.trim() && !ids.has(id), `shots[${index}] 的 id 须非空、唯一且无首尾空格。`);
    ids.add(id);
    check(text(intent) && text(src) && text(rights), `${id} 缺少叙事作用 intent、素材 src 或授权说明 rights。`);
    check(['capture', 'program', 'generated', 'mixed'].includes(origin), `${id} 的 origin 须为 capture/program/generated/mixed。`);
    check(evidence === undefined || (origin === 'capture' && text(evidence)), `${id}：仅 capture 可标注事实证据 evidence。`);
    check(shot.question === undefined || text(shot.question), `${id} 的审片问题 question 须为非空文本。`);
    check(frame(frames) && frames > 0 && frame(inFrame) && frame(inFrame + frames), `${id} 的 inFrame/frames 无效。`);
    check(frame(cue) && cue < frames, `${id} 的 cue 须在镜头内。`);
    const startFrame = totalFrames;
    totalFrames += frames;
    return {...shot, inFrame, startFrame, endFrame: totalFrames, cueFrame: startFrame + cue};
  });
  dimensions(width, height, totalFrames / fps);
  return {schemaVersion, fps, width, height, master, totalFrames, shots: cuts};
}

const formats = new Map([['.mp4', 'mov'], ['.mov', 'mov'], ['.png', 'png_pipe'], ['.jpg', 'jpeg_pipe'], ['.jpeg', 'jpeg_pipe']]);
function asset(dir, src, audio = false) {
  check(!isAbsolute(src) && !/[:\\\x00-\x1f]/.test(src) && !src.split('/').includes('..'), `素材须为片单目录内的本地相对路径：${src}`);
  const path = externalPath(realpathSync(join(dir, src)));
  const rel = relative(dir, path);
  check(!isAbsolute(rel) && rel !== '..' && !rel.startsWith('..' + sep) && statSync(path).isFile(), `素材越界或不是文件：${src}`);
  const ext = extname(src).toLowerCase();
  const format = audio ? (ext === '.wav' && 'wav') : formats.get(ext);
  check(format, `格式不支持：${src}（视频 MP4/MOV，静帧 PNG/JPEG，整片音轨 WAV）。`);
  // Refuse playlists, image sequences and animated PNGs even when renamed as a valid input.
  return {path, format, args: ['-protocol_whitelist', 'file', '-format_whitelist', format, '-i', path]};
}

function run(command, args) {
  const result = spawnSync(command, ['-v', 'error', ...args], {encoding: 'utf8', maxBuffer: 32 * 1024 * 1024});
  if (result.error) throw result.error;
  check(result.status === 0 && !result.stderr.trim(), `${command} 失败：${result.stderr.trim() || result.signal || result.status}`);
  return result.stdout;
}

function probeVideo(input, {width, height, fps}) {
  const {streams, frames} = JSON.parse(run('ffprobe', [...input.args, '-select_streams', 'v', '-of', 'json',
    '-show_entries', 'stream=sample_aspect_ratio,avg_frame_rate,time_base:stream_side_data=rotation:stream_disposition=attached_pic:frame=best_effort_timestamp,width,height:frame_side_data=']));
  const name = basename(input.path);
  const [video] = streams;
  check(streams.length === 1 && frames?.length && !video.disposition.attached_pic, `${name} 须有且仅有一个可解码画面流。`);
  check(frames.every(f => f.width === width && f.height === height) && (!video.sample_aspect_ratio || video.sample_aspect_ratio === '1:1')
    && !video.side_data_list?.some(s => s.rotation), `${name} 画幅不符，请先转为 ${width}×${height} 方形像素、无旋转。`);
  if (input.format !== 'mov') {
    check(frames.length === 1, `${name} 须为单帧图片。`);
    return {still: true, sourceFrames: 1};
  }
  const [num, den] = video.time_base.split('/').map(Number);
  const first = frames[0].best_effort_timestamp;
  check(video.avg_frame_rate === `${fps}/1` && frames.every((f, i) =>
    Math.abs((f.best_effort_timestamp - first) * num * fps - i * den) <= num * fps / 2),
  `${name} 须先转为恒定 ${fps} fps。`);
  return {still: false, sourceFrames: frames.length};
}

function checkAudio(input, {fps, totalFrames}, expected) {
  const {streams} = JSON.parse(run('ffprobe', [...input.args, '-select_streams', 'a', '-of', 'json', '-show_entries', 'stream=duration']));
  check(streams.length === Number(expected), `${basename(input.path)} 音轨数不符。`);
  if (expected) {
    const duration = Number(streams[0].duration);
    check(duration > 0 && Math.abs(duration * fps - totalFrames) <= 1.0001, '整片音轨与片单时长误差不得超过一帧。');
  }
}

function prepare(path) {
  check(!/^[\\/]{2}/.test(path), '片单须为本地路径。');
  const plan = externalPath(path);
  check(lstatSync(path).isFile() && statSync(plan).isFile(), '片单须为普通文件。');
  const report = timeline(JSON.parse(readFileSync(plan, 'utf8')));
  const dir = dirname(plan);
  const cache = new Map();
  const inputs = report.shots.map(shot => {
    const input = asset(dir, shot.src);
    if (!cache.has(input.path)) cache.set(input.path, {...probeVideo(input, report), origin: shot.origin, format: input.format});
    const {still, sourceFrames, origin, format} = cache.get(input.path);
    check(shot.origin === origin && input.format === format, shot.id + '：同一素材的来源或格式标注冲突。');
    check(still ? !shot.inFrame : shot.inFrame + shot.frames <= sourceFrames, `${shot.id} 超出源素材范围（${sourceFrames} 帧）。`);
    Object.assign(shot, {still, sourceFrames});
    return input;
  });
  if (report.master) {
    const master = asset(dir, report.master, true);
    checkAudio(master, report, true);
    inputs.push(master);
  }
  return {report, inputs};
}

export function inspect(path) {
  return prepare(path).report;
}

export function render(path, output) {
  check(output && isAbsolute(output) && !/^[\\/]{2}/.test(output) && extname(output).toLowerCase() === '.mp4', '输出须为绝对路径 MP4。');
  const dir = externalPath(realpathSync(dirname(output)));
  const target = join(dir, basename(output));
  check(!lstatSync(target, {throwIfNoEntry: false}), '输出已存在，请使用新文件名。');
  const {report, inputs} = prepare(path);
  const {fps, shots, totalFrames, master} = report;
  const filters = shots.map(({still, inFrame, frames}, i) => {
    const trim = still ? `loop=loop=${frames - 1}:size=1:start=0` : `trim=start_frame=${inFrame}:end_frame=${inFrame + frames}`;
    return `[${i}:v:0]${trim},setsar=1,format=yuv420p,settb=1/${fps},setpts=N[v${i}]`;
  });
  const labels = shots.map((_, i) => `[v${i}]`).join('');
  filters.push(`${labels}concat=n=${shots.length}:v=1:a=0,settb=1/${fps},setpts=N[out]`);
  // Discard all clip audio. Only the optional master survives, padded/trimmed by at most one frame.
  const samples = Math.round(totalFrames * 48000 / fps);
  const audio = master ? ['-map', `${shots.length}:a:0`, '-af', `aresample=48000,apad=whole_len=${samples},atrim=end_sample=${samples}`,
    '-c:a', 'aac', '-b:a', '192k'] : ['-an'];
  const temp = mkdtempSync(join(dir, '.cut-'));
  try {
    const movie = join(temp, 'cut.mp4');
    run('ffmpeg', ['-nostdin', '-n', '-xerror', '-filter_complex_threads', '1',
      ...inputs.flatMap(input => ['-threads', '1', ...input.args]), '-filter_complex', filters.join(';'), '-map', '[out]', ...audio,
      '-map_metadata', '-1', '-map_chapters', '-1', '-r', String(fps), '-c:v', 'libx264', '-crf', '17', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', movie]);
    const result = asset(temp, 'cut.mp4');
    check(probeVideo(result, report).sourceFrames === totalFrames, '装配后帧数不符。');
    checkAudio(result, report, Boolean(master));
    linkSync(movie, target); // Atomic publish without replacing an existing or concurrently created version.
    return {...report, output: target};
  } finally {
    rmSync(temp, {recursive: true, force: true});
  }
}

export function main(argv = process.argv.slice(2)) {
  const {values: {plan, output, help}, positionals: [cmd, extra]} = parseArgs({args: argv, allowPositionals: true,
    options: {plan: {type: 'string'}, output: {type: 'string'}, help: {type: 'boolean'}}});
  if (help) return console.log('cut.mjs inspect|validate|cues|render --plan /abs/cut.json [render: --output /abs/new.mp4]');
  check(extra === undefined && ['inspect', 'validate', 'cues', 'render'].includes(cmd), '请指定 inspect、validate、cues 或 render。');
  check(cmd === 'render' || output === undefined, '仅 render 接受 --output。');
  const report = cmd === 'render' ? render(plan, output) : inspect(plan);
  const {schemaVersion, fps, shots} = report;
  const events = shots.map(({id, cueFrame, question}) => ({id, t: cueFrame / fps, question}));
  console.log(JSON.stringify(cmd === 'cues' ? {schemaVersion, fps, events} : report, null, 2));
}
if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try { main(); } catch (error) { console.error(error.message); process.exitCode = 1; }
}
