#!/usr/bin/env node
import {readFile, realpath} from 'node:fs/promises';
import {dirname, join, relative, resolve, isAbsolute} from 'node:path';
import {fileURLToPath} from 'node:url';
import {spawn} from 'node:child_process';

const root = resolve(import.meta.dirname, '..');
const workspace = resolve(root, '../..');
const args = process.argv.slice(2);
if (!args.length || args[0] === '--help') {
  console.log('node apps/hypit-video/scripts/hypit.mjs version\n'
    + 'node apps/hypit-video/scripts/hypit.mjs --project-dir <外部视频工程> <Hypit 命令与参数>');
  process.exit(0);
}
try {
  let project;
  const index = args.indexOf('--project-dir');
  if (index >= 0) {
    const value = args[index + 1];
    if (!value || value.startsWith('--')) throw new Error('--project-dir 后缺少目录。');
    project = await realpath(resolve(value));
    args.splice(index, 2);
    const rel = relative(await realpath(workspace), project);
    if (rel === '' || (!rel.startsWith('..' + (process.platform === 'win32' ? '\\' : '/')) && rel !== '..' && !isAbsolute(rel))) {
      throw new Error('视频工程必须位于 content-studio 仓库之外。');
    }
  } else if (args[0] !== 'version') {
    throw new Error('请通过 --project-dir 指定外部视频工程。');
  }
  if (!args.length || args.some(arg => arg === '--project' || arg.startsWith('--project='))) {
    throw new Error('工程由 --project-dir 选择，请勿再次传入 --project。');
  }
  const entry = fileURLToPath(import.meta.resolve('@hypit/hypit/cli'));
  let packageDir = dirname(entry);
  while (true) {
    try {
      const metadata = JSON.parse(await readFile(join(packageDir, 'package.json'), 'utf8'));
      if (metadata.name === '@hypit/hypit') break;
    } catch {}
    const parent = dirname(packageDir);
    if (parent === packageDir) throw new Error('无法定位 Hypit 发行包，请先安装本 app 的依赖。');
    packageDir = parent;
  }
  const child = spawn(process.execPath, [join(packageDir, 'bin/hypit.mjs'), ...args], {
    cwd: project ?? root, stdio: 'inherit', windowsHide: true,
  });
  child.on('error', error => {console.error(error.message); process.exitCode = 1;});
  child.on('exit', (code, signal) => {process.exitCode = signal ? 1 : code ?? 1;});
} catch (error) {
  console.error(error.code === 'MODULE_NOT_FOUND' ? '请先运行 npm --prefix apps/hypit-video ci。' : error.message);
  process.exitCode = 1;
}
