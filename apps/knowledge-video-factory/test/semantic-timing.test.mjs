import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp, writeFile, readFile, rm, mkdir} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join, resolve} from 'node:path';
import {execFile} from 'node:child_process';
import {promisify} from 'node:util';
import {createTiming, loadTiming, resolveSpeechTiming, sha256} from '../../../tools/semantic_timing.mjs';
const exec = promisify(execFile);
const words = [
  {word: '现在', start: 0.1, end: 0.4}, {word: '价格', start: 0.6, end: 0.9},
  {word: '下降', start: 1.2, end: 1.6}, {word: '了', start: 1.7, end: 1.8},
];
const speechText = '现在价格下降了。';
const create = (text = speechText, items = words) => createTiming({audio: Buffer.from('audio'), speechText: text,
  transcript: {segments: [{words: items}]}, provider: 'test-fixture', durationSeconds: 2});

test('speech evidence controls captions and cues with silence, lead and playback speed', () => {
  const timing = create();
  const result = resolveSpeechTiming({timing, speechText, fps: 30, leadFrames: 3, playbackRate: 2,
    captionChunks: ['现在', '价格下降了。'], cues: [{id: 'price', phrase: '价格', offsetSeconds: 0.1}]});
  assert.deepEqual(result.captions, [{text: '现在', startFrame: 5, endFrame: 9},
    {text: '价格下降了。', startFrame: 12, endFrame: 30}]);
  assert.deepEqual(result.events, [{id: 'price', frame: 15, t: 0.5}]);
  const later = create(speechText, words.map(w => ({...w, start: w.start + 0.1, end: w.end + 0.1})));
  assert.equal(resolveSpeechTiming({timing: later, speechText, fps: 30,
    cues: [{id: 'price', phrase: '价格'}]}).events[0].frame, 21);
});

test('display text can differ from pronunciation through explicit caption mapping', () => {
  const text = '增长百分之十';
  const timing = create(text, [{word: '增长', start: 0, end: 0.3}, {word: '百分之十', start: 0.4, end: 1.5}]);
  const props = {timing, speechText: text, fps: 30, captionChunks: ['增长', '10%']};
  assert.throws(() => resolveSpeechTiming(props), /captionSpeechChunks/);
  assert.equal(resolveSpeechTiming({...props, captionSpeechChunks: ['增长', '百分之十']}).captions[1].startFrame, 12);
});

test('ambiguous phrases, missing measurements and unsupported granularity fail visibly', () => {
  const timing = create('价格价格', [{word: '价格', start: 0.1, end: 0.4}, {word: '价格', start: 0.7, end: 1}]);
  const props = {timing, speechText: '价格价格', fps: 30};
  assert.throws(() => resolveSpeechTiming({...props, cues: [{id: 'p', phrase: '价格'}]}), /重复/);
  assert.equal(resolveSpeechTiming({...props, cues: [{id: 'p', phrase: '价格', occurrence: 2}]}).events[0].frame, 21);
  assert.throws(() => resolveSpeechTiming({...props, cues: [{id: 'p', phrase: '格'}]}), /重复/);
  assert.throws(() => resolveSpeechTiming({...props, cues: [{id: 'p', phrase: '格', occurrence: 2}]}), /测量词内部/);
  assert.throws(() => createTiming({audio: Buffer.from('a'), speechText, provider: 'test', durationSeconds: 2,
    transcript: {segments: [{text: speechText, start: 0, end: 2}]}}), /词级/);
  assert.throws(() => create('价格', words), /不一致/);
  assert.throws(() => create(speechText, [...words].reverse()), /倒序/);
});

test('Doubao streaming alignment stays bound to the exact generated audio and text', () => {
  const audio = Buffer.from('audio');
  const opts = {audio, speechText, provider: 'doubao-seed-tts-3.0', durationSeconds: 2};
  const transcript = {kind: 'tts-alignment', model: opts.provider, unit: 'seconds',
    audioSha256: sha256(audio), inputSha256: sha256(speechText),
    alignment: [{words: [...words.map(w => ({word: w.word, startTime: w.start, endTime: w.end})),
      {word: '。', startTime: 1.8, endTime: 1.8}]}]};
  const timing = createTiming({...opts, transcript});
  assert.equal(timing.provider, 'doubao-seed-tts-3.0:provider-alignment');
  assert.equal(timing.words[1].start, 0.6);
  assert.throws(() => createTiming({...opts, audio: Buffer.from('new'), transcript}), /摘要不匹配/);
  assert.throws(() => createTiming({...opts, speechText: speechText + '！', transcript}), /摘要不匹配/);
  assert.throws(() => createTiming({...opts, transcript: {...transcript, alignment: []}}), /非空 words/);
});

test('timing evidence is bound to the exact audio and script version', async t => {
  const dir = await mkdtemp(join(tmpdir(), 'speech-evidence-'));
  t.after(() => rm(dir, {recursive: true, force: true}));
  const audio = join(dir, 'voice.wav'), file = join(dir, 'timing.json');
  await writeFile(audio, 'audio'); await writeFile(file, JSON.stringify(create()));
  await loadTiming(file, audio, speechText);
  await assert.rejects(() => loadTiming(file, audio, speechText + '！'), /口播稿已修改/);
  await writeFile(audio, 'another take');
  await assert.rejects(() => loadTiming(file, audio, speechText), /其他音频/);
});

test('project preparation exports cues and applies semantic visual windows; legacy captions remain available', async t => {
  const project = await mkdtemp(join(tmpdir(), 'knowledge-semantic-'));
  const key = project.split(/[\\/]/).at(-1).toLowerCase();
  const app = resolve(import.meta.dirname, '..');
  const cache = join(app, 'public/generated', key);
  const tempProps = join(app, 'tmp', `${key}-render-props.json`);
  t.after(async () => {await rm(project, {recursive: true, force: true}); await rm(cache, {recursive: true, force: true}); await rm(tempProps, {force: true});});
  await mkdir(join(cache, 'audio'), {recursive: true});
  await mkdir(join(project, 'input')); await mkdir(join(project, 'publish'));
  const audio = join(cache, 'audio', 's01.wav');
  await exec('ffmpeg', ['-v', 'error', '-f', 'lavfi', '-i', 'sine=frequency=350:duration=2', audio]);
  const config = {title: '测试', video: {fps: 30, width: 540, height: 960},
    voice: {provider: 'prebuilt', audioSubdirectory: 'audio', audioExtension: 'wav', leadSeconds: 0, tailSeconds: 0}};
  const scene = {id: 's01', speechText, displayText: speechText, captionChunks: ['现在', '价格下降了。'],
    sourceIds: ['source'], timingFile: 'timing.json', semanticCues: [{id: 'price', phrase: '价格'}]};
  await writeFile(join(project, 'raw-words.json'), JSON.stringify({words}));
  await writeFile(join(project, 'speech.txt'), speechText);
  await writeFile(join(project, 'scene.json'), JSON.stringify(scene));
  const tool = resolve(app, '../../tools/semantic_timing.mjs');
  await exec(process.execPath, [tool, 'import', '--audio', audio, '--transcript', join(project, 'raw-words.json'),
    '--speech-file', join(project, 'speech.txt'), '--provider', 'test-fixture', '--output', join(project, 'timing.json')]);
  await exec(process.execPath, [tool, 'resolve', '--audio', audio, '--timing', join(project, 'timing.json'),
    '--scene', join(project, 'scene.json'), '--fps', '30', '--output', join(project, 'resolved.json')]);
  assert.equal(JSON.parse(await readFile(join(project, 'resolved.json'), 'utf8')).events[0].frame, 18);
  await writeFile(join(project, 'config.json'), JSON.stringify(config));
  await writeFile(join(project, 'script.json'), JSON.stringify({scenes: [scene]}));
  await writeFile(join(project, 'storyboard.json'), JSON.stringify({scenes: [{id: 's01', visual: {template: 'hook', atCue: 'price'}}]}));
  await writeFile(join(project, 'input/sources.json'), JSON.stringify({sources: [{id: 'source'}]}));
  await writeFile(join(project, 'input/data.csv'), 'series,year,value,sourceId\n');
  const prepare = () => exec(process.execPath, [join(app, 'scripts/prepare-project.mjs'), '--project-dir', project]);
  await prepare();
  let timeline = JSON.parse(await readFile(join(project, 'timeline.json'), 'utf8'));
  assert.equal(timeline.scenes[0].visualStartFrame, 18);
  assert.equal(timeline.scenes[0].visualDurationInFrames, 42);
  assert.equal(timeline.scenes[0].captionTiming, 'measured-word-boundaries');
  assert.deepEqual(JSON.parse(await readFile(join(project, 'speech-cues.json'), 'utf8')).events, [{id: 's01.price', t: 0.6}]);
  delete scene.timingFile;
  await writeFile(join(project, 'script.json'), JSON.stringify({scenes: [scene]}));
  await assert.rejects(prepare, /需要 timingFile/);
  delete scene.semanticCues;
  await writeFile(join(project, 'script.json'), JSON.stringify({scenes: [scene]}));
  await writeFile(join(project, 'storyboard.json'), JSON.stringify({scenes: [{id: 's01', visual: {template: 'hook'}}]}));
  await prepare();
  timeline = JSON.parse(await readFile(join(project, 'timeline.json'), 'utf8'));
  assert.equal(timeline.scenes[0].captionTiming, 'weighted-duration');
  assert.deepEqual(JSON.parse(await readFile(join(project, 'speech-cues.json'), 'utf8')).events, []);
});
