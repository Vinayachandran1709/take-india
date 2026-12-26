import { test, expect } from '@playwright/test';
import { mkdir } from 'node:fs/promises';
import { resolve } from 'node:path';

const DASH = 'http://127.0.0.1:3517';
const id = '00000000-0000-4000-8000-000000000004';

async function capture390(page, name) {
  if (page.viewportSize()?.width >= 500) return;
  await page.setViewportSize({ width: 390, height: 844 });
  const dir = resolve('..', 'work', 'stage-1-screens');
  await mkdir(dir, { recursive: true });
  await page.screenshot({ path: resolve(dir, name + '.png'), fullPage: true });
}

test.beforeEach(async ({ page, request }) => {
  await request.post('http://127.0.0.1:3999/__reset');
  await page.route('**/*', route => {
    const url = new URL(route.request().url());
    return ['http:', 'https:'].includes(url.protocol) && !['127.0.0.1', 'localhost'].includes(url.hostname)
      ? route.abort() : route.continue();
  });
});

async function login(page, pathname) {
  await page.goto(DASH + pathname);
  await page.getByLabel('Email address').fill('owner@example.test');
  await page.getByLabel('Password', { exact: true }).fill('synthetic-browser-password');
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page).toHaveURL(DASH + pathname);
}

test('booking link survives sign in and unavailable bookings get a clear error', async ({ page }) => {
  await login(page, '/dashboard/bookings/' + id + '?open=alert');
  await expect(page.getByRole('heading', { name: 'Booking', exact: true })).toBeVisible();
  await expect(page.getByText(/TI-SYNTHETIC-1/)).toBeVisible();
  await capture390(page, 'booking-detail');
  await page.goto(DASH + '/dashboard');
  await expect(page.getByRole('link', { name: 'Synthetic appointment' })).toHaveAttribute('href', '/dashboard/bookings/' + id);
  await expect(page.getByRole('link', { name: 'Unverified UPI · Review in Bookings' })).toHaveAttribute('href', '/dashboard/bookings/' + id);
  await capture390(page, 'agenda');
  await page.getByRole('link', { name: 'Synthetic appointment' }).click();
  await page.getByRole('link', { name: '← All bookings' }).click();
  await expect(page.getByRole('heading', { name: 'Bookings', exact: true })).toBeVisible();
  await expect(page.getByText(/TI-SYNTHETIC-1/)).toBeVisible();
  await capture390(page, 'bookings');
  await page.goto(DASH + '/dashboard/bookings/00000000-0000-4000-8000-000000000099');
  await expect(page.getByRole('alert')).toHaveText('This booking was not found in this account.');
});

test('owner alert contact checks support email and WhatsApp', async ({ page }) => {
  await login(page, '/dashboard/settings');
  await expect(page.getByRole('heading', { name: 'Where you get booking alerts' })).toBeVisible();
  await page.getByRole('button', { name: 'Send confirmation link' }).click();
  await expect(page.locator('#alerts').getByRole('status')).toHaveText('Check your email for the link.');
  await page.getByRole('button', { name: 'Confirm on WhatsApp' }).click();
  await expect(page.getByRole('link', { name: 'Open WhatsApp' })).toHaveAttribute('href', /VERIFY%20MOCK22$/);
  await capture390(page, 'contact-settings');
  await page.goto(DASH + '/verify-email#token=' + 'x'.repeat(43));
  await expect(page).toHaveURL(DASH + '/verify-email');
  await capture390(page, 'verify-email');
  await page.getByRole('button', { name: 'Confirm email' }).click();
  await expect(page.getByRole('status')).toHaveText('Email confirmed.');
  await expect(page.getByRole('link', { name: 'Open dashboard' })).toBeVisible();
});
