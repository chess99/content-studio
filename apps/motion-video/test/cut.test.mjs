import test from 'node:test';
import assert from 'node:assert/strict';
import {execFileSync, spawnSync} from 'node:child_process';
import {mkdtempSync, mkdirSync, readFileSync, rmSync, symlinkSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {APP} from '../scripts/video.mjs';
import {timeline, inspect, render} from '../scripts/cut.mjs';

const cli = fileURLToPath(new URL('../scripts/cut.mjs', import.meta.url));
const first = {id: 'a', intent: 'first', src: 'A 1.mp4', origin: 'capture', rights: 'own', evidence: 'test',
  inFrame: 2, frames: 4, cue: 3};
const second = {id: 'b', intent: 'second', src: 'B.png', origin: 'generated', rights: 'own', frames: 6};
const base = {width: 320, height: 240, fps: 10, shots: [first, second]};

function fixture(t) {
  const dir = mkdtempSync(join(tmpdir(), 'motion-cut-'));
  t.after(() => rmSync(dir, {recursive: true, force: true}));
  const root = join(dir, 'media');
  mkdirSync(root);
  const path = join(root, 'cut.json');
  function save(plan) {
    writeFileSync(path, JSON.stringify(plan));
    return path;
  }
  return {root, dir, save};
}

test('cuts use contiguous half-open intervals, source IN never moves the local cue', () => {
  const result = timeline(base);
  assert.equal(result.totalFrames, 10);
  assert.deepEqual(result.shots.map(s => [s.startFrame, s.endFrame, s.cueFrame]), [[0, 4, 3], [4, 10, 4]]);
  assert.equal(result.shots[0].evidence, 'test');
  for (const change of [{id: 'b'}, {intent: ''}, {rights: '  '}, {cue: 4}, {cue: -1}, {frames: 0}, {frames: 1.2},
    {inFrame: -1}, {origin: 'generated'}, {origin: 'program'}, {origin: 'fake'}, {endFrame: 8}]) {
    assert.throws(() => timeline({...base, shots: [{...first, ...change}, second]}));
  }
  for (const change of [{shots: []}, {fps: 29.97}, {schemaVersion: 2}, {master: null}, {width: 321}]) {
    assert.throws(() => timeline({...base, ...change}));
  }
});

test('local sources cannot traverse the plan directory and repo outputs cannot escape checks via symlinks', t => {
  const {dir, root, save} = fixture(t);
  const outside = join(dir, 'outside.mp4');
  writeFileSync(outside, 'not media');
  symlinkSync(outside, join(root, 'alias.mp4'));
  symlinkSync(APP, join(root, 'repo'), 'dir');
  for (const src of [outside, '../outside.mp4', 'alias.mp4', 'file:///x.mp4', 'https://example.invalid/x.mp4', 'C:\\x.mp4']) {
    assert.throws(() => inspect(save({...base, shots: [{...first, src}, second]})), /素材/);
  }
  const plan = save(base);
  assert.throws(() => render(plan, join(root, 'repo', 'bad.mp4')), /仓库/);
  assert.throws(() => render(plan, join(root, 'alias.mp4')), /已存在/);
  assert.equal(readFileSync(outside, 'utf8'), 'not media');
});

test('a composite can carry a viewing question but cannot prove an event', () => {
  const mixed = {...second, origin: 'mixed', question: '变化发生在哪里？'};
  const result = timeline({...base, shots: [first, mixed]});
  assert.equal(result.shots[1].question, mixed.question);
  for (const change of [{question: false}, {question: '  '}, {evidence: 'simulated'}]) {
    assert.throws(() => timeline({...base, shots: [first, {...mixed, ...change}]}));
  }
});

const binaries = ['ffmpeg', 'ffprobe'].every(bin => spawnSync(bin, ['-version']).status === 0);
test('real assembly: decode source IN, hold stills, replace a shot, isolate master and never overwrite', {
  skip: !binaries && 'ffmpeg + ffprobe required',
}, t => {
  const {root, save} = fixture(t);
  const ff = (...args) => execFileSync('ffmpeg', ['-v', 'error', '-nostdin', ...args], {cwd: root});
  const lavfi = source => ['-f', 'lavfi', '-i', source];
  ff(...lavfi('color=red:s=320x240:r=10:d=0.3'), ...lavfi('color=lime:s=320x240:r=10:d=0.5'), ...lavfi('sine=d=0.8'),
    '-filter_complex', '[0:v][1:v]concat=n=2:v=1:a=0[v]', '-map', '[v]', '-map', '2:a', '-c:v', 'libx264', '-bf', '0', first.src);
  ff(...lavfi('color=blue:s=320x240'), '-threads', '1', '-frames:v', '1', second.src);
  ff(...lavfi('anullsrc=r=48000:d=1'), 'silent.wav');
  const plan = save({...base, master: 'silent.wav', shots: [first, {...second, question: '颜色换对了吗？'}]});
  const cues = JSON.parse(execFileSync(process.execPath, [cli, 'cues', '--plan', plan]));
  assert.deepEqual(cues, {schemaVersion: 1, fps: 10, events: [{id: 'a', t: 0.3}, {id: 'b', t: 0.4, question: '颜色换对了吗？'}]});
  const output = join(root, 'master.mp4');
  const report = render(plan, output);
  assert.equal(report.shots[0].sourceFrames, 8);
  assert.equal(report.shots[1].sourceFrames, 1);
  const audio = ff('-i', output, '-map', '0:a', '-f', 's16le', 'pipe:1');
  assert.ok(audio.length >= 95000 && audio.every(b => b === 0));
  const pixels = ff('-i', output, '-map', '0:v', '-vf', 'scale=1:1,format=rgb24', '-f', 'rawvideo', 'pipe:1');
  assert.equal(pixels.length, 30);
  for (let i = 0; i < 10; i++) {
    const channel = i === 0 ? 0 : i < 4 ? 1 : 2;
    assert.ok(pixels[i * 3 + channel] > 200, 'wrong color on frame ' + i);
  }
  const before = readFileSync(output);
  const revised = {...first, id: 'b', inFrame: 0, frames: 6};
  save({...base, shots: [first, revised]});
  assert.throws(() => render(plan, output), /已存在/);
  const next = render(plan, join(root, 'muted.mp4'));
  assert.equal(next.shots[1].startFrame, 4);
  assert.equal(next.shots[1].still, false);
  assert.deepEqual(readFileSync(output), before);
  writeFileSync(join(root, 'fake.mp4'), '#EXTM3U\n#EXTINF:1,\nA 1.mp4\n#EXT-X-ENDLIST\n');
  for (const change of [{inFrame: 5}, {src: second.src}, {src: 'fake.mp4'}]) {
    assert.throws(() => inspect(save({...base, shots: [{...first, ...change}, second]})), /超出|ffprobe/);
  }
  // Same average fps, one deliberately delayed frame.
  ff('-i', first.src, '-an', '-c:v', 'copy', '-bsf:v',
    "setts=pts='if(eq(N,3),PTS+400,PTS)':dts='if(eq(N,3),DTS+400,DTS)'", 'vfr.mp4');
  assert.throws(() => inspect(save({...base, shots: [{...first, src: 'vfr.mp4'}, second]})), /恒定/);
  assert.throws(() => inspect(save({...base, width: 640})), /画幅/);
  assert.throws(() => inspect(save({...base, fps: 5})), /恒定/);
  assert.throws(() => inspect(save({...base, master: 'silent.wav', shots: [first, {...second, frames: 10}]})), /音轨/);
});
