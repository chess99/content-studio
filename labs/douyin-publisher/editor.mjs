import { claim } from './post.mjs';
import { home, upload, account } from './session.mjs';

export async function checkAccount(page, post) {
  await page.goto(home, { waitUntil: 'domcontentloaded' });
  const actual = await account(page, 30000);
  if (actual !== post.account) throw Error('抖音账号不符，已停止');
  console.log('账号匹配', actual);
}

export async function start(page, post) {
  await checkAccount(page, post);
  await page.goto(upload, { waitUntil: 'domcontentloaded' });
  await page.getByRole('button', { name: '上传视频', exact: true }).waitFor({ timeout: 30000 });
  if (
    await page
      .getByText(/继续编辑|上次未发布/)
      .first()
      .isVisible()
  )
    throw Error('检测到已有草稿，保留原状');
  await page.locator('input[type=file]').setInputFiles(post.video);
  await page.locator('input[placeholder^="填写作品标题"]').waitFor({ timeout: 180000 });
}

const title = (page) => page.getByPlaceholder(/^填写作品标题/);
const description = (page) => page.locator('[contenteditable=true]:visible');
const text = (page, value) => page.getByText(value, { exact: true });
const slot = (page, label) => text(page, label).locator('../..');
const aiLabel = '内容由AI生成';
const normalize = (value) =>
  value
    .replace(/[\u200b\ufeff]/g, '')
    .replace(/\s+/g, ' ')
    .trim();

export async function verify(page, post) {
  if (
    new URL(page.url()).origin !== new URL(home).origin ||
    new URL(page.url()).pathname !== '/creator-micro/content/post/video'
  )
    throw Error('投稿页面不匹配');
  if (
    (await title(page).inputValue()) !== post.title ||
    normalize(await description(page).innerText()) !== normalize(post.description)
  )
    throw Error('标题或描述回读不一致');
  if (!(await page.locator('video').count())) await text(page, '预览视频').click();
  await page.locator('video').first().waitFor({ state: 'attached' });
  await page.waitForFunction(() => document.querySelector('video')?.duration > 0, null, {
    timeout: 30000,
  });
  const durations = await page.locator('video').evaluateAll((v) => v.map((el) => el.duration));
  if (durations.length !== 1 || !(Math.abs(durations[0] - post.seconds) < 0.5))
    throw Error('视频时长不匹配');
  await text(page, '重新上传').waitFor();
  for (const [label, aspect] of [
    ['竖封面3:4', 3 / 4],
    ['横封面4:3', 4 / 3],
  ]) {
    const img = slot(page, label).locator('img');
    await img.waitFor();
    const ratio = await img.evaluate((el) => el.naturalWidth / el.naturalHeight);
    if (!(Math.abs(aspect - ratio) < 0.01)) throw Error('封面未生效 ' + label);
  }
  const content = await page.locator('body').innerText();
  if (post.ai && !/自主声明\s*内容由AI生成/.test(content)) throw Error('AI 声明未生效');
  if (/上传失败|上传中\s*\d+%|封面检测中|封面缺失|上传封面|存在违规/.test(content))
    throw Error('检测尚未完成或页面有警告');
  const selected = await page
    .locator('label:visible')
    .evaluateAll((labels) =>
      labels
        .filter((label) => label.querySelector('input')?.checked)
        .map((label) => label.innerText.trim()),
    );
  for (const choice of ['不同时发布', '公开', '立即发布']) {
    if (!selected.includes(choice)) throw Error('未选中 ' + choice);
  }
  const button = page.getByRole('button', { name: '发布', exact: true });
  if (!(await button.isVisible()) || !(await button.isEnabled())) throw Error('发布按钮不可用');
  return button;
}

export async function fill(page, post) {
  const hint = text(page, '我知道了');
  if (await hint.isVisible()) await hint.click();
  await title(page).fill(post.title);
  if (post.ai) {
    await text(page, '请选择自主声明').click();
    await page.locator('label').filter({ hasText: aiLabel }).click();
    const confirm = page.getByRole('button', { name: '确定', exact: true });
    await confirm.click();
    await confirm.waitFor({ state: 'hidden' });
  }
  const editor = description(page);
  await editor.click();
  await editor.press('ControlOrMeta+a');
  await page.keyboard.insertText(normalize(post.description));
  await editor.press('End');
  await text(page, '基础信息').click();
}

async function uploadCover(page, file) {
  const drop = page.locator('.semi-upload:visible').filter({ hasText: '点击上传文件或拖拽文件到这里' });
  await drop.locator('input.semi-upload-hidden-input').setInputFiles(file);
  // 编辑器异步解码并绘制画布，切换过快会把上一张同步到另一个比例。
  await page.waitForTimeout(2500);
}

export async function covers(page, post) {
  await slot(page, '竖封面3:4').getByText('选择封面', { exact: true }).click();
  await page.getByText(/竖封面预览/).waitFor();
  await uploadCover(page, post.cover34);
  await text(page, '设置横封面').last().click();
  await page.getByText(/横封面预览/).waitFor();
  await uploadCover(page, post.cover43);
  await text(page, '完成').click();
  await text(page, '上传封面').waitFor({ state: 'hidden', timeout: 30000 });
  await page
    .getByText(/封面(效果)?检测通过/)
    .first()
    .waitFor({ timeout: 90000 });
}

export async function submit(page, post) {
  const button = await verify(page, post);
  const record = await claim(post);
  console.log('校验通过，单次提交');
  await button.click();
  await page.waitForURL(/\/content\/manage(?:[/?#]|$)/, {
    timeout: 60000,
    waitUntil: 'domcontentloaded',
  });
  await record({ status: 'submitted' });
  console.log('已跳转作品管理');
  return record;
}

// 管理列表首屏可能短暂沿用提交前的缓存。只刷新列表，绝不重试提交。
export async function receipt(page, post, knownId) {
  const origin = new URL(home).origin;
  const detailPath = '/creator-micro/work-management/work-detail/';
  let detail = page;
  if (knownId) {
    if (!/^\d+$/.test(knownId)) throw Error('作品 ID 格式有误');
    await page.goto(origin + detailPath + knownId, { waitUntil: 'domcontentloaded' });
  } else {
    const heading = page.locator('[class*="creator-work-card__title-"]').filter({ hasText: post.title });
    for (let attempt = 0; attempt < 4; attempt++) {
      await page.goto(origin + '/creator-micro/content/manage', { waitUntil: 'domcontentloaded' });
      if (
        await heading
          .first()
          .waitFor({ timeout: 6000 })
          .then(
            () => true,
            () => false,
          )
      )
        break;
    }
    if ((await heading.count()) !== 1) throw Error('未找到唯一匹配作品，请在作品管理核对，勿重复发布');
    const popup = page.waitForEvent('popup', { timeout: 12000 });
    [detail] = await Promise.all([popup, heading.click()]);
    await detail.waitForURL(origin + detailPath + '**');
  }
  const url = new URL(detail.url());
  const id = url.pathname.slice(detailPath.length);
  if (url.origin !== origin || !url.pathname.startsWith(detailPath) || !/^\d+$/.test(id))
    throw Error('作品详情地址异常');
  await detail.getByText(post.title, { exact: false }).first().waitFor({ timeout: 25000 });
  const body = await detail.locator('body').innerText();
  const stamp = body.match(/\d{4}年\d{1,2}月\d{1,2}日 \d\d:\d\d/);
  const duration = body.match(/(?:^|\n)(\d{2}):(\d{2})\n/);
  if (
    !stamp ||
    !duration ||
    Math.abs(Number(duration[1]) * 60 + Number(duration[2]) - post.seconds) > 1 ||
    !normalize(body).includes(normalize(post.description).slice(0, 20))
  )
    throw Error('作品时间、时长或文案不匹配');
  const status =
    body.split('\n').find((line) => /^(作品状态正常|审核中|审核未通过|减少作品推荐|私密)$/.test(line)) ||
    '状态待核对';
  return { id, status, publishedAt: stamp[0], link: 'https://www.douyin.com/video/' + id };
}
