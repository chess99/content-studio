import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { createReadStream } from 'node:fs';
import { mkdir, readFile, stat, writeFile } from 'node:fs/promises';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

function probe(file) {
  return JSON.parse(
    execFileSync(
      'ffprobe',
      [
        '-v',
        'error',
        '-show_entries',
        'stream=codec_type,width,height:format=duration',
        '-of',
        'json',
        file,
      ],
      { encoding: 'utf8' },
    ),
  );
}

export async function validate(file) {
  const data = JSON.parse(await readFile(file, 'utf8'));
  for (const key of ['account', 'title', 'description', 'video', 'cover34', 'cover43']) {
    if (typeof data[key] !== 'string' || !data[key].trim()) throw Error('请填写 ' + key);
    data[key] = data[key].trim();
  }
  if ([...data.title].length > 30 || /[\n\r]/.test(data.title)) throw Error('标题请控制在一行 30 字内');
  if (data.description.length > 1000) throw Error('描述超过 1000 字');
  if (typeof data.ai !== 'boolean') throw Error('需明确 ai 布尔值');
  const path = (name) => resolve(dirname(file), name);
  data.video = path(data.video);
  const { size } = await stat(data.video);
  const { streams, format } = probe(data.video);
  const video = streams.find((s) => s.codec_type === 'video');
  const seconds = Number(format.duration);
  if (!video || !(seconds > 0 && seconds <= 3600) || size > 16e9)
    throw Error('视频格式、时长或大小不合要求');
  for (const [key, ratio] of [
    ['cover34', 3 / 4],
    ['cover43', 4 / 3],
  ]) {
    data[key] = path(data[key]);
    const image = probe(data[key]).streams[0];
    if (!image.width || Math.abs(image.width / image.height - ratio) > 0.005)
      throw Error(key + ' 比例不匹配');
  }
  const hash = createHash('sha256');
  for await (const chunk of createReadStream(data.video)) hash.update(chunk);
  return {
    ...data,
    seconds,
    size,
    width: video.width,
    height: video.height,
    sha256: hash.digest('hex'),
  };
}

// 按账号与视频内容去重，提交后即使回执丢失也不自动补发。
const runtime = fileURLToPath(new URL('./runtime', import.meta.url));
function recordFor(post, dir) {
  const id = createHash('sha256')
    .update(JSON.stringify([post.account, post.sha256]))
    .digest('hex');
  return resolve(dir, id + '.json');
}

export async function previous(post, dir = runtime) {
  try {
    return JSON.parse(await readFile(recordFor(post, dir), 'utf8'));
  } catch (err) {
    if (err.code === 'ENOENT') return null;
    throw err;
  }
}

export async function claim(post, dir = runtime) {
  await mkdir(dir, { recursive: true, mode: 0o700 });
  const record = recordFor(post, dir);
  const state = { title: post.title, time: new Date().toISOString(), status: 'pending' };
  try {
    await writeFile(record, JSON.stringify(state), { flag: 'wx', mode: 0o600 });
  } catch (err) {
    if (err.code === 'EEXIST') throw Error('已有提交记录，请先核对作品管理。' + record);
    throw err;
  }
  return async (result) => writeFile(record, JSON.stringify({ ...state, ...result }, null, 2));
}
