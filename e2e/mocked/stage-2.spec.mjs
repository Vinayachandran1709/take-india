
import { test, expect } from '@playwright/test';
import { mkdir } from 'node:fs/promises';
import { resolve } from 'node:path';

const DASH = 'http://127.0.0.1:3517';

test('Stage 2 phone shell has five controls, returns sheet focus and retains the offline list', async ({ page, request, context }) => {
  await request.post('http://127.0.0.1:3999/__reset');
  await page.goto(DASH + '/login');
  await page.getByLabel('Email address').fill('owner@example.test');
  await page.getByLabel('Password', { exact: true }).fill('synthetic-browser-password');
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page).toHaveURL(DASH + '/dashboard');
  await expect(page.getByRole('heading', { name: 'Today', exact: true })).toBeVisible();
  await page.getByRole('button', {name: /Tomorrow/}).click();
  await expect(page.getByText('No visits tomorrow.', {exact:true})).toBeVisible();
  await page.getByRole('button', {name: /^Today/}).click();
  const nav = page.getByRole('navigation', { name: 'Dashboard', exact: true });
  const narrow = page.viewportSize().width < 500;
  await expect(nav.getByRole('link', { name: 'Today', exact: true })).toHaveAttribute('aria-current', 'page');
  if (narrow) await expect(nav.locator('a,button')).toHaveCount(5);
  const add = page.getByRole('button', { name: 'Quick add', exact: true });
  await add.click();
  await expect(page.getByRole('dialog')).toHaveAccessibleName('Quick add');
  await expect(page.getByLabel('Phone or name')).toBeVisible();
  const screenshots = resolve('..', 'work', 'stage-2-screens');
  await mkdir(screenshots, { recursive: true });
  if (narrow) {
    for (const width of [360, 390]) {
      await page.setViewportSize({ width, height: 850 });
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      await page.screenshot({ path: resolve(screenshots, 'quick-add-' + width + '.png'), scale: 'css' });
    }
  } else {
    await page.setViewportSize({ width: 1280, height: 900 });
    await page.screenshot({ path: resolve(screenshots, 'quick-add-1280.png'), scale: 'css' });
  }
  await page.getByRole('dialog').getByRole('button', { name: 'Close', exact: true }).click();
  await expect(add).toBeFocused();
  await expect(page.getByText(/No visits today|Synthetic appointment/).first()).toBeVisible();
  await context.setOffline(true);
  await expect(page.getByText(/No internet. Showing the list from/)).toBeVisible();
  await expect(add).toBeDisabled();
  await context.setOffline(false);
  await expect(add).toBeEnabled();
  await page.goto(DASH + '/dashboard/customers');
  await expect(page).toHaveURL(DASH + '/dashboard/clients');
  const manifest = await request.get(DASH + '/manifest.webmanifest');
  expect(manifest.ok()).toBe(true);
  expect(await manifest.json()).toMatchObject({ name: 'typein', display: 'standalone', start_url: '/dashboard' });
  const cacheData = await page.evaluate(async () => ({
    stored: Array.from({ length: localStorage.length }, (_, index) => localStorage.key(index)),
    urls: (await Promise.all((await caches.keys()).map(async key =>
      (await (await caches.open(key)).keys()).map(request => new URL(request.url).pathname)))).flat(),
  }));
  expect(cacheData.stored.filter(x => x !== 'typein.install-card-dismissed')).toEqual([]);
  expect(cacheData.urls.every(url => url === '/offline.html')).toBe(true);
});

test('Stage 2 calendar and detail keep auxiliary actions in More', async ({ page, request }) => {
  await request.post('http://127.0.0.1:3999/__reset');
  await page.goto(DASH + '/dashboard/bookings');
  await page.getByLabel('Email address').fill('owner@example.test');
  await page.getByLabel('Password', { exact: true }).fill('synthetic-browser-password');
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page.getByRole('region', {name:'Booking calendar'})).toBeVisible();
  await page.getByRole('button', {name:'Open month',exact:true}).click();
  await expect(page.getByRole('region', {name:'Booking calendar'}).getByRole('listitem')).toHaveCount(42);
  await page.getByRole('region',{name:'Selected day'}).getByRole('link',{name:/Synthetic Customer/}).click();
  await expect(page.getByRole('heading', {name:'Money',exact:true})).toBeVisible();
  await expect(page.getByRole('button', {name:'Copy private link',exact:true})).toHaveCount(0);
  await page.getByRole('main').getByRole('button', {name:'More',exact:true}).click();
  await expect(page.getByRole('dialog', {name:'More booking actions'})).toBeVisible();
  await expect(page.getByRole('button', {name:'Copy private link',exact:true})).toBeVisible();
  await page.getByRole('dialog').getByRole('button', {name:'Close',exact:true}).click();
  await expect(page.getByRole('main').getByRole('button', {name:'More',exact:true})).toBeFocused();
});
