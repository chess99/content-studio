import { session } from './session.mjs';
import { validate, previous } from './post.mjs';
import { checkAccount, start, fill, covers, submit, receipt } from './editor.mjs';

async function main([command, file, ...flags]) {
  const publish = command === 'publish';
  if (
    !['validate', 'status', 'publish'].includes(command) ||
    !file ||
    (publish ? flags.length !== 1 || flags[0] !== '--confirm-public' : flags.length)
  ) {
    throw Error('用法：node cli.mjs validate|status|publish douyin.json（仅发布时加 --confirm-public）');
  }
  const post = await validate(file);
  const last = await previous(post);
  if (command === 'validate') return { post, last };
  if (publish && last) throw Error('已有提交记录，不重复上传。请运行 status 核对。');
  const { context, page } = await session();
  try {
    if (!publish) {
      await checkAccount(page, post);
      return await receipt(page, post, last?.id);
    }
    await start(page, post);
    await fill(page, post);
    await covers(page, post);
    const save = await submit(page, post);
    const result = await receipt(page, post);
    await save(result);
    return result;
  } finally {
    await context.close();
  }
}

main(process.argv.slice(2))
  .then((result) => console.log(JSON.stringify(result, null, 2)))
  .catch((err) => {
    console.error(err.message);
    process.exitCode = 1;
  });
