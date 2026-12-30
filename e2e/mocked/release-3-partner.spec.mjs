// Partner links: which pages read a creator's code, and how it reaches the sign-up page.
import { test, expect } from '@playwright/test';

const STORE = 'http://127.0.0.1:3300';
const DASH = 'http://127.0.0.1:3517';
const DAY = 24 * 60 * 60;
const line = 'You came through a partner link. We share your email with our partner programme to credit them.';
const saved = async context => (await context.cookies(STORE)).find(cookie => cookie.name === 'typein_ref');
const keep = (context, code, daysAgo) => context.addCookies([{ name: 'typein_ref', url: STORE,
  value: `${code}.${Math.floor(Date.now() / 1000) - daysAgo * DAY}` }]);

test.beforeEach(async ({ page, request }) => {
  await request.post('http://127.0.0.1:3999/__reset');
  // The live sign-up address opens the local one.
  await page.route('https://app.typein.co/**', route => route.fulfill({ status: 302,
    headers: { Location: DASH + new URL(route.request().url()).pathname + new URL(route.request().url()).search } }));
});

async function signUp(page) {
  await expect(page).toHaveURL(DASH + '/signup');
  const request = page.waitForRequest(value => value.method() === 'POST' && value.url().endsWith('/auth/signup'));
  await page.getByLabel('Email address').fill('partner@example.test');
  await page.getByLabel('Password', { exact: true }).fill('synthetic-password');
  await page.getByRole('button', { name: 'Create account' }).click();
  return (await request).postDataJSON();
}
const trial = page => page.getByRole('link', { name: 'Start free trial' }).filter({ visible: true }).first();

for (const blocked of [false, true]) {
  test(`link, home, pricing, sign-up ${blocked ? 'with cookies blocked' : 'with cookies'}`, async ({ page, context }) => {
    if (blocked) {
      await context.addInitScript(() => Object.defineProperty(Document.prototype, 'cookie', {
        get() { throw new DOMException('blocked', 'SecurityError'); }, set() { throw new DOMException('blocked', 'SecurityError'); } }));
    }
    await page.goto('/?referralCode=Creator_1-A&utm_source=insta#faq');
    await expect(page).toHaveURL(STORE + '/?utm_source=insta#faq');
    const cookie = await saved(context);
    expect(cookie.value).toMatch(/^Creator_1-A\.\d+$/);
    expect(Math.abs(cookie.expires - Date.now() / 1000 - 60 * DAY)).toBeLessThan(120);
    if (blocked) await context.clearCookies();
    // The page must be ready before its links can carry the code.
    await page.waitForLoadState('networkidle');
    await page.goto(await page.evaluate(() => {
      // A full page load, the hardest case without cookies.
      const link = Object.assign(document.createElement('a'), { href: '/pricing', textContent: 'Prices' });
      link.addEventListener('click', event => event.preventDefault());
      document.body.append(link); link.click();
      return link.href;
    }));
    await expect(page).toHaveURL(STORE + '/pricing');
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
    if (blocked) await context.clearCookies();
    await page.waitForLoadState('networkidle');
    await trial(page).click();
    await expect(page.getByText(line)).toBeVisible();
    const sent = await signUp(page);
    expect(sent.referral_code).toBe('Creator_1-A');
    expect(Math.abs(sent.referral_captured_at - Date.now() / 1000)).toBeLessThan(120);
  });
}

test('the code also comes through /demo and a direct sign-up link', async ({ page, context }) => {
  await page.goto('/demo?referralCode=Maker');
  await expect(page).toHaveURL(STORE + '/demo');
  await trial(page).click();
  expect((await signUp(page)).referral_code).toBe('Maker');
  await context.clearCookies();
  await page.goto(DASH + '/signup?referralCode=Direct');
  expect((await signUp(page)).referral_code).toBe('Direct');
});

test('wrong codes are ignored and leave the address', async ({ page, context }) => {
  for (const code of ['', 'a'.repeat(65), 'a'.repeat(3000), '<script>window.bad=1</script>', '"><img src=x>', 'a b', 'é']) {
    for (const start of [STORE + '/pricing', DASH + '/signup']) {
      await page.goto(start + '?referralCode=' + encodeURIComponent(code));
      await expect(page).toHaveURL(start);
      await expect(page.locator('body')).toBeVisible();
      expect(await saved(context)).toBeUndefined();
      expect(await page.evaluate(() => window.bad)).toBeUndefined();
    }
  }
  await expect(page.getByText(line)).toHaveCount(0);
  expect(await signUp(page)).not.toHaveProperty('referral_code');
});

test('the first creator keeps the credit for 60 days', async ({ page, context }) => {
  await keep(context, 'First', 59);
  await page.goto('/?referralCode=Second');
  expect((await saved(context)).value).toMatch(/^First\./);
  await page.goto(DASH + '/signup?referralCode=Second');
  const sent = await signUp(page);
  expect(sent.referral_code).toBe('First');
  expect(Math.round((Date.now() / 1000 - sent.referral_captured_at) / DAY)).toBe(59);
  await context.clearCookies();
  await keep(context, 'Old', 61);
  await page.goto(DASH + '/signup');
  expect(await signUp(page)).not.toHaveProperty('referral_code');
  await context.clearCookies();
  await keep(context, 'Old', 61);
  await page.goto('/?referralCode=Second');
  expect((await saved(context)).value).toMatch(/^Second\./);
});

test('a real store, booking page, private link and the owner app never read a code', async ({ page, context }) => {
  for (const url of ['/synthetic-studio', '/synthetic-studio/services/00000000-0000-4000-8000-000000000002',
    '/demo-salon/services/00000000-0000-4000-8000-000000000002', '/manage/synthetic-private-token',
    '/plan/synthetic-private-token', DASH + '/login', DASH + '/dashboard']) {
    await page.goto(url + '?referralCode=Creator');
    await expect(page.locator('body')).toBeVisible();
    expect(await saved(context)).toBeUndefined();
    expect(await page.evaluate(() => window.typeinReferral)).toBeUndefined();
    expect(await page.locator('#typein-referral').count()).toBe(0);
  }
});

test('no page loads a ReferralRocket script', async ({ page }) => {
  const seen = [];
  page.on('request', request => seen.push(request.url()));
  for (const url of ['/', '/pricing', '/demo', '/privacy', DASH + '/signup']) await page.goto(url + '?referralCode=Creator');
  expect(seen.filter(url => /referralrocket/i.test(url))).toEqual([]);
  await page.goto('/privacy');
  await expect(page.getByRole('heading', { name: 'Partner links' })).toBeVisible();
});
