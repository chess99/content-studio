import { chromium } from 'playwright-core';
import { mkdir } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';

export const home = 'https://creator.douyin.com/creator-micro/home';
export const upload = 'https://creator.douyin.com/creator-micro/content/upload';

export async function session() {
  const profile = fileURLToPath(new URL('./profiles/creator', import.meta.url));
  await mkdir(profile, { recursive: true, mode: 0o700 });
  const context = await chromium.launchPersistentContext(profile, {
    channel: 'chrome',
    headless: false,
    locale: 'zh-CN',
    viewport: { width: 1440, height: 960 },
  });
  const page = context.pages()[0] || (await context.newPage());
  page.setDefaultTimeout(12000);
  return { context, page };
}

export async function account(page, timeout = 15000) {
  if (new URL(page.url()).origin !== new URL(home).origin) throw Error('不在抖音创作者中心');
  const identity = page.getByText(/^抖音号[：:]\s*\S+$/);
  await identity.waitFor({ timeout });
  return (await identity.innerText()).replace(/^抖音号[：:]\s*/, '').trim();
}
