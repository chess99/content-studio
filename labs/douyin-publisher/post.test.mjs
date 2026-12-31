import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, rm, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import { spawnSync } from 'node:child_process';
import { claim, previous, validate } from './post.mjs';

async function scratch(t) {
  const dir = await mkdtemp(join(tmpdir(), 'publisher-test-'));
  t.after(() => rm(dir, { recursive: true, force: true }));
  return dir;
}

test('同账号同视频只允许一次提交，改标题也不会解锁', async (t) => {
  const dir = await scratch(t);
  const a = { account: 'a', sha256: 'abcd', title: 'A' };
  assert.equal(await previous(a, dir), null);
  const trials = await Promise.allSettled([claim(a, dir), claim(a, dir)]);
  assert.equal(trials.filter((r) => r.status === 'fulfilled').length, 1);
  assert.equal((await previous(a, dir)).status, 'pending');
  await trials.find((r) => r.status === 'fulfilled').value({ status: 'submitted' });
  assert.equal((await previous(a, dir)).status, 'submitted');
  await assert.rejects(claim({ ...a, title: 'B' }, dir), /已有提交记录/);
  assert.equal(await previous({ ...a, account: 'b' }, dir), null);
});

test('描述、标题、AI 声明与封面参数在打开浏览器之前校验', async (t) => {
  const file = join(await scratch(t), 'post.json');
  const data = {
    title: '测试',
    description: '说明',
    video: 'v.mp4',
    account: 'test',
    ai: false,
    cover34: 'v.jpg',
    cover43: 'h.jpg',
  };
  for (const [delta, regex] of [
    [{ title: '甲'.repeat(31) }, /标题/],
    [{ description: 'a'.repeat(1001) }, /描述/],
    [{ ai: 'false' }, /布尔值/],
    [{ cover34: '' }, /cover34/],
  ]) {
    await writeFile(file, JSON.stringify({ ...data, ...delta }));
    await assert.rejects(validate(file), regex);
  }
});

test('缺少明确提交参数或多余参数都不能进入发布流程', () => {
  for (const args of [
    ['publish', 'fake.json'],
    ['validate', 'fake.json', '--confirm-public'],
    ['publish', 'fake.json', '--confirm-public', 'unexpected'],
  ]) {
    const result = spawnSync(process.execPath, ['cli.mjs', ...args], {
      encoding: 'utf8',
      cwd: new URL('.', import.meta.url),
    });
    assert.equal(result.status, 1);
    assert.match(result.stderr, /用法/);
  }
});
