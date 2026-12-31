import { session, home, account } from './session.mjs';
const { context, page } = await session();
try {
  await page.goto(home, { waitUntil: 'domcontentloaded' });
  await page
    .getByText(/抖音号[：:]|扫码登录|登录抖音|抖音扫码|获取验证码/)
    .first()
    .waitFor({ timeout: 25000 })
    .catch(() => {});
  if (!(await page.getByText(/^抖音号[：:]\s*\S+$/).isVisible())) {
    console.log('请在独立 Chrome 窗口完成抖音登录，最多等待 15 分钟。');
  }
  const id = await account(page, 900000);
  console.log('已登录抖音号', id);
} finally {
  await context.close();
}
