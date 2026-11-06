import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp, writeFile, rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join, resolve} from 'node:path';
import {execFile} from 'node:child_process';
import {promisify} from 'node:util';
const exec = promisify(execFile);
const wrapper = resolve(import.meta.dirname, '../scripts/hypit.mjs');
const cli = args => exec(process.execPath, [wrapper, ...args]);

test('pinned executable checks and plans an external project without a Runtime', async t => {
  const dir = await mkdtemp(join(tmpdir(), 'hypit-entry-'));
  t.after(() => rm(dir, {recursive: true, force: true}));
  await writeFile(join(dir, 'package.json'), JSON.stringify({name: 'hypit-test', private: true, hypit: {project: true}}));
  await writeFile(join(dir, 'main.svml'), '<?svml using="@hypit/markup@1"?>\n<svml>\n'
    + '<import as="text" from="@hypit/text@1"/><import as="kit" source="./direction.svs"/>'
    + '<text:Value id="words">Local production.</text:Value><text:Render id="prompt" template={kit.performance}>'
    + '<text:Set name="dialogue" text={words}/></text:Render></svml>');
  await writeFile(join(dir, 'direction.svs'), '<?svml using="@hypit/text/svs@1"?>\n'
    + '<sheet version="1" id="performance">text-template.performance { separator: paragraph; }'
    + 'text-template.performance.block.dialogue {kind: slot; order: 10; slot: dialogue;}</sheet>');
  await writeFile(join(dir, 'build.svrun'), '<?svml using="@hypit/markup/run@1"?>\n'
    + '<svrun version="1"><author source="./main.svml"/><target output="prompt"/></svrun>');
  assert.match((await cli(['version'])).stdout, /@hypit\/hypit 0\.3\.1/);
  assert.equal(JSON.parse((await cli(['--project-dir', dir, 'check', 'build.svrun', '--json'])).stdout).ok, true);
  const plan = JSON.parse((await cli(['--project-dir', dir, 'plan', 'build.svrun', '--json'])).stdout);
  assert.equal(plan.ok, true); assert.equal(plan.requestCount, 0);
});

test('repository-local projects and competing project flags are rejected', async () => {
  await assert.rejects(() => cli(['--project-dir', resolve(import.meta.dirname, '..'), 'paths']), /仓库之外/);
  await assert.rejects(() => cli(['check', 'main.svml']), /--project-dir/);
  await assert.rejects(() => cli(['version', '--project=somewhere']), /再次传入/);
});
