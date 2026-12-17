#!/usr/bin/env node
// Renderer-independent speech evidence and semantic cue resolution.
import {createHash} from 'node:crypto';
import {readFile, writeFile, mkdir} from 'node:fs/promises';
import {dirname, resolve, basename} from 'node:path';
import {pathToFileURL} from 'node:url';
import {execFile} from 'node:child_process';
import {promisify} from 'node:util';

const exec = promisify(execFile);
export const sha256 = value => createHash('sha256').update(value).digest('hex');
export const spokenKey = text => String(text).normalize('NFKC').toLowerCase().replace(/[\p{P}\p{Z}\s]/gu, '');
const fail = message => { throw new Error(message); };
const finite = value => typeof value === 'number' && Number.isFinite(value);

// Only explicit word evidence is accepted. Segment-level SRT/ASR is not word timing.
export function transcriptWords(raw) {
  const words = Array.isArray(raw) ? raw : raw.words ?? raw.word_segments
    ?? (Array.isArray(raw.segments) && raw.segments.every(s => Array.isArray(s.words))
      ? raw.segments.flatMap(s => s.words) : undefined);
  if (!Array.isArray(words) || !words.length) fail('缺少词级时间戳；不能把句级字幕当作逐词测量。');
  return words.map(w => ({text: w.word ?? w.text, start: w.start, end: w.end}));
}

function indexWords(words, durationSeconds) {
  if (!Array.isArray(words) || !words.length || !finite(durationSeconds) || durationSeconds <= 0) {
    fail('时间戳需要非空 words 和有效音频时长。');
  }
  let text = '', previousEnd = 0;
  const starts = new Map(), ends = new Map();
  for (const word of words) {
    if (typeof word.text !== 'string' || !finite(word.start) || !finite(word.end)
      || word.start < previousEnd || word.start < 0 || word.end <= word.start || word.end > durationSeconds) {
      fail('词级时间戳缺失、重叠、倒序或超出音频边界。');
    }
    previousEnd = word.end;
    const key = spokenKey(word.text);
    if (!key) continue;
    starts.set(text.length, word.start);
    text += key;
    ends.set(text.length, word.end);
  }
  if (!text) fail('时间戳中没有可对齐文字。');
  return {text, starts, ends};
}

export function createTiming({audio, speechText, transcript, provider, durationSeconds}) {
  if (typeof provider !== 'string' || !provider.trim() || typeof speechText !== 'string' || !spokenKey(speechText)) {
    fail('需要转写服务名称和实际口播文本。');
  }
  const audioSha256 = sha256(audio), speechTextSha256 = sha256(speechText);
  let words, effectiveProvider = provider;
  if (transcript?.kind === 'tts-alignment') {
    if (transcript.model !== 'doubao-seed-tts-3.0' || transcript.unit !== 'seconds'
      || transcript.audioSha256 !== audioSha256 || transcript.inputSha256 !== speechTextSha256) {
      fail('豆包对齐文件的模型、时间单位、音频或稿件摘要不匹配；请使用同一次合成的文件。');
    }
    if (provider !== 'doubao-seed-tts-3.0' || !Array.isArray(transcript.alignment)
      || transcript.alignment.some(segment => !Array.isArray(segment?.words)
        || segment.words.some(word => typeof word?.word !== 'string'))) {
      fail('豆包合成对齐格式或 provider 无效。');
    }
    words = transcript.alignment.flatMap(segment => segment.words)
      .filter(word => spokenKey(word.word))
      .map(word => ({text: word.word, start: word.startTime, end: word.endTime}));
    effectiveProvider = 'doubao-seed-tts-3.0:provider-alignment';
  } else {
    words = transcriptWords(transcript);
  }
  const index = indexWords(words, durationSeconds);
  if (index.text !== spokenKey(speechText)) fail('转写与口播文本不一致；请核对漏词、数字及术语后重新导入。');
  return {schemaVersion: 1, provider: effectiveProvider, audioSha256, speechTextSha256, durationSeconds, words};
}

export async function loadTiming(timingPath, audioFile, speechText) {
  const timing = JSON.parse(await readFile(timingPath, 'utf8'));
  if (timing.schemaVersion !== 1 || timing.audioSha256 !== sha256(await readFile(audioFile))) {
    fail('时间戳对应其他音频版本，请重新导入。');
  }
  if (timing.speechTextSha256 !== sha256(speechText)) fail('口播稿已修改，请重新生成配音并导入时间戳。');
  return timing;
}

export function resolveSpeechTiming({timing, speechText, captionChunks, captionSpeechChunks,
  cues = [], fps, leadFrames = 0, playbackRate = 1}) {
  if (!finite(fps) || fps <= 0 || !Number.isInteger(leadFrames) || leadFrames < 0
    || !finite(playbackRate) || playbackRate <= 0) fail('无效的 fps、leadFrames 或 playbackRate。');
  const index = indexWords(timing.words, timing.durationSeconds);
  if (index.text !== spokenKey(speechText) || timing.speechTextSha256 !== sha256(speechText)) {
    fail('词级时间戳与当前口播文本不一致。');
  }
  const frameAt = seconds => leadFrames + Math.round(seconds / playbackRate * fps);
  const boundary = (position, edge) => {
    const seconds = index[edge === 'start' ? 'starts' : 'ends'].get(position);
    if (seconds === undefined) fail('语义或字幕边界位于一个测量词内部；请提供更细的时间戳或调整分组。');
    return seconds;
  };
  const display = captionChunks ?? [speechText];
  const speech = captionSpeechChunks ?? display;
  if (!Array.isArray(display) || !display.length || display.some(t => typeof t !== 'string' || !t.trim())
    || !Array.isArray(speech) || speech.length !== display.length
    || speech.some(t => typeof t !== 'string' || !spokenKey(t))
    || speech.map(spokenKey).join('') !== index.text) {
    fail('字幕口播分组必须完整覆盖 speechText；展示与读法不同时提供 captionSpeechChunks。');
  }
  let cursor = 0;
  const captions = display.map((text, i) => {
    const startFrame = frameAt(boundary(cursor, 'start'));
    cursor += spokenKey(speech[i]).length;
    const endFrame = frameAt(boundary(cursor, 'end'));
    if (endFrame <= startFrame) fail('字幕短于一帧，请合并字幕分组。');
    return {text, startFrame, endFrame};
  });
  if (!Array.isArray(cues)) fail('semanticCues 必须是数组。');
  const ids = new Set();
  const events = cues.map(cue => {
    if (typeof cue.id !== 'string' || !/^[A-Za-z0-9][A-Za-z0-9._-]*$/.test(cue.id) || ids.has(cue.id)) {
      fail('语义关键点 id 为空、重复或含不支持的字符。');
    }
    ids.add(cue.id);
    const phrase = typeof cue.phrase === 'string' ? spokenKey(cue.phrase) : '';
    if (!phrase) fail(`${cue.id} 缺少 phrase。`);
    const matches = [];
    for (let p = index.text.indexOf(phrase); p >= 0; p = index.text.indexOf(phrase, p + 1)) matches.push(p);
    if (!matches.length) fail(`${cue.id} 的词句未出现在口播中。`);
    if (matches.length > 1 && cue.occurrence === undefined) fail(`${cue.id} 的词句重复，请指定 occurrence（从 1 开始）。`);
    const occurrence = cue.occurrence ?? 1;
    if (!Number.isInteger(occurrence) || occurrence < 1 || occurrence > matches.length) fail(`${cue.id} 的 occurrence 越界。`);
    const edge = cue.edge ?? 'start';
    if (!['start', 'end'].includes(edge)) fail(`${cue.id} 的 edge 必须是 start 或 end。`);
    const position = matches[occurrence - 1] + (edge === 'end' ? phrase.length : 0);
    const offset = cue.offsetSeconds ?? 0;
    if (!finite(offset)) fail(`${cue.id} 的 offsetSeconds 无效。`);
    // Authored offsets are in final program seconds; evidence uses original audio seconds.
    const frame = frameAt(boundary(position, edge)) + Math.round(offset * fps);
    const endFrame = leadFrames + Math.ceil(timing.durationSeconds / playbackRate * fps);
    if (frame < 0 || frame >= endFrame) fail(`${cue.id} 超出播放区间。`);
    return {id: cue.id, frame, t: frame / fps};
  });
  return {method: 'measured-word-boundaries', captions, events};
}

function flags(args) {
  const result = {};
  for (let i = 0; i < args.length; i += 2) {
    if (!args[i]?.startsWith('--') || !args[i + 1] || args[i + 1].startsWith('--')) fail(`参数缺值：${args[i]}`);
    result[args[i].slice(2)] = args[i + 1];
  }
  return result;
}

async function main() {
  const [command, ...rest] = process.argv.slice(2);
  if (!command || command === '--help') {
    console.log('import --audio FILE --transcript JSON --speech-file TXT --provider NAME --output JSON\n'
      + 'resolve --audio FILE --timing JSON --scene JSON --fps 30 --output JSON');
    return;
  }
  const args = flags(rest);
  const required = command === 'import' ? ['audio', 'transcript', 'speech-file', 'provider', 'output']
    : command === 'resolve' ? ['audio', 'timing', 'scene', 'fps', 'output'] : fail('命令必须是 import 或 resolve。');
  for (const key of required) if (!args[key]) fail(`缺少 --${key}`);
  for (const key of Object.keys(args)) if (!required.includes(key)) fail(`未知参数 --${key}`);
  const output = resolve(args.output);
  if (Object.entries(args).some(([key, value]) => !['output', 'provider', 'fps'].includes(key) && resolve(value) === output)) {
    fail('输出不能覆盖输入文件。');
  }
  let result;
  if (command === 'import') {
    const {stdout} = await exec('ffprobe', ['-v', 'error', '-show_entries', 'format=duration', '-of', 'json', args.audio]);
    const raw = await readFile(args.transcript);
    result = createTiming({audio: await readFile(args.audio), speechText: await readFile(args['speech-file'], 'utf8'),
      transcript: JSON.parse(raw), provider: args.provider, durationSeconds: Number(JSON.parse(stdout).format.duration)});
    result.transcriptSha256 = sha256(raw);
    result.transcriptFile = basename(args.transcript);
  } else {
    const scene = JSON.parse(await readFile(args.scene, 'utf8'));
    const timing = await loadTiming(args.timing, args.audio, scene.speechText);
    const resolved = resolveSpeechTiming({timing, ...scene, cues: scene.semanticCues, fps: Number(args.fps)});
    result = {schemaVersion: 1, fps: Number(args.fps), ...resolved};
  }
  await mkdir(dirname(output), {recursive: true});
  await writeFile(output, JSON.stringify(result, null, 2) + '\n');
  console.log(output);
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  main().catch(error => { console.error(error.message); process.exitCode = 1; });
}
