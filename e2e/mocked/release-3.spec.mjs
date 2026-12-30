import { test, expect } from '@playwright/test';

const DASH = 'http://127.0.0.1:3517';
const API = 'http://127.0.0.1:3999/api/v1';
const SERVICE = '00000000-0000-4000-8000-000000000002';

export async function signIn(page, request) {
  await request.post('http://127.0.0.1:3999/__reset');
  await page.goto(DASH + '/login');
  await page.getByLabel('Email address').fill('owner@example.test');
  await page.getByLabel('Password', { exact: true }).fill('synthetic-browser-password');
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page).toHaveURL(DASH + '/dashboard');
}

const json = (route, body, status = 200) => route.fulfill({ status, contentType: 'application/json',
  headers: { 'Access-Control-Allow-Origin': DASH, 'Access-Control-Allow-Credentials': 'true',
    'Access-Control-Allow-Headers': 'Content-Type, X-CSRF-Token', 'Access-Control-Allow-Methods': 'GET, POST, PATCH, DELETE, OPTIONS' },
  body: JSON.stringify(body) });
const answer = (page, url, body, status) => page.route(url, route =>
  route.request().method() === 'OPTIONS' ? json(route, {}) : json(route, body, status));

async function quickAddRoutes(page) {
  await answer(page, API + '/merchants/me/quick-services', [{ id: SERVICE, title: 'Synthetic appointment',
    is_active: true, booking_mode: 'APPOINTMENT', price: '100.00', payment_mode: 'NONE' }]);
  await answer(page, API + '/merchants/me/quick-services/*/questions', []);
  await answer(page, API + '/merchants/me/clients/suggest*', []);
  await answer(page, API + '/merchants/me/next-free*', { closed: false, appointment_total: null,
    slots: [{ day: '2030-01-09', start_time: '10:00', available_staff: [] }] });
  await answer(page, API + '/bookings/manual', { owner_booking_id: SERVICE, booking_date: '2030-01-09',
    start_time: '10:00', booking_status: 'CONFIRMED' }, 201);
}

test('Release 3 Add another starts an empty booking and keeps only the day', async ({ page, request }) => {
  await signIn(page, request);
  await quickAddRoutes(page);
  await page.getByRole('button', { name: 'Quick add', exact: true }).click();
  const sheet = page.getByRole('dialog', { name: 'Quick add' });
  await sheet.getByLabel('Phone or name').fill('9000000002');
  await sheet.getByLabel('Name', { exact: true }).fill('First Client');
  await sheet.getByRole('button', { name: 'Synthetic appointment', exact: true }).click();
  await sheet.getByRole('button', { name: 'Pick a day', exact: true }).click();
  await sheet.getByLabel('Date', { exact: true }).fill('2030-01-09');
  await sheet.getByRole('button', { name: /10:00 AM$/ }).click();
  await sheet.getByText('More options', { exact: true }).click();
  await sheet.getByLabel('Note', { exact: true }).fill('Only for the first client');
  await sheet.getByLabel('Payment', { exact: true }).selectOption('RECEIVED');
  await sheet.getByLabel('Amount', { exact: true }).fill('100');
  await sheet.getByLabel(/The customer agreed/).check();
  await sheet.getByRole('button', { name: 'Add booking', exact: true }).click();
  await expect(sheet.getByRole('status')).toContainText('Booked. First Client');
  await sheet.getByRole('button', { name: 'Add another', exact: true }).click();

  await expect(sheet.getByLabel('Phone or name')).toHaveValue('');
  await expect(sheet.getByLabel(/The customer agreed/)).not.toBeChecked();
  const service = sheet.getByRole('button', { name: 'Synthetic appointment', exact: true });
  await expect(service).toHaveAttribute('aria-pressed', 'false');
  await expect(sheet.getByText('More options', { exact: true })).toHaveCount(0);
  await service.click();
  await expect(sheet.getByLabel('Date', { exact: true })).toHaveValue('2030-01-09');
  await sheet.getByText('More options', { exact: true }).click();
  await expect(sheet.getByLabel('Note', { exact: true })).toHaveValue('');
  await expect(sheet.getByLabel('Payment', { exact: true })).toHaveValue('');
  await expect(sheet.getByLabel('Amount', { exact: true })).toHaveCount(0);
});

for (const status of [500, 503]) {
  test(`Release 3 a short ${status} server error keeps the dashboard and the open form`, async ({ page, request }) => {
    await signIn(page, request);
    await quickAddRoutes(page);
    await page.getByRole('button', { name: 'Quick add', exact: true }).click();
    const sheet = page.getByRole('dialog', { name: 'Quick add' });
    await sheet.getByLabel('Phone or name').fill('9000000002');
    await sheet.getByLabel('Name', { exact: true }).fill('Half Typed');
    await answer(page, API + '/auth/me', { error: { code: 'UNAVAILABLE', message: 'Try again.' } }, status);
    const checked = page.waitForResponse(reply => reply.url() === API + '/auth/me' && reply.request().method() === 'GET');
    await page.evaluate(() => window.dispatchEvent(new Event('focus')));
    expect((await checked).status()).toBe(status);
    await page.waitForTimeout(300);
    await expect(sheet.getByLabel('Name', { exact: true })).toHaveValue('Half Typed');
    await expect(page.getByText('Sign-in could not be checked.')).toHaveCount(0);
    await page.unroute(API + '/auth/me');
    await answer(page, API + '/auth/me', {}, 401);
    await answer(page, API + '/auth/refresh', {}, 401);
    await page.evaluate(() => window.dispatchEvent(new Event('focus')));
    await expect(page).toHaveURL(DASH + '/login');
  });
}

test('Release 3 a server error keeps an open booking and its form', async ({ page, request }) => {
  await signIn(page, request);
  const path = '/merchants/me/bookings/00000000-0000-4000-8000-000000000004';
  await page.goto(DASH + '/dashboard/bookings/00000000-0000-4000-8000-000000000004');
  const heading = page.getByRole('heading', { name: 'Synthetic Customer', exact: true });
  await expect(heading).toBeVisible();
  await answer(page, API + path, { error: { code: 'UNAVAILABLE', message: 'Try again soon.' } }, 503);
  await page.evaluate(() => window.dispatchEvent(new Event('focus')));
  await expect(page.getByRole('alert')).toContainText('Try again soon.');
  await expect(heading).toBeVisible();
});

test('Release 3 staff with future bookings stay and the owner sees which bookings', async ({ page, request }) => {
  await signIn(page, request);
  const id = '00000000-0000-4000-8000-000000000009';
  const message = 'Asha has 2 future bookings. Move or cancel them first.';
  await answer(page, API + '/staff', [{ id, name: 'Asha', is_active: true }]);
  await answer(page, API + '/staff/' + id, { error: { code: 'STAFF_HAS_BOOKINGS', message, details: { count: 2 } } }, 409);
  let asked = '';
  await page.route(API + '/merchants/me/bookings?*', route => {
    asked = route.request().url(); return route.fallback();
  });
  await page.goto(DASH + '/dashboard/services');
  await page.getByRole('button', { name: 'Disable Asha', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText(message);
  await expect(page.getByRole('button', { name: 'Disable Asha', exact: true })).toBeVisible();
  await page.getByRole('link', { name: 'See these bookings', exact: true }).click();
  await expect(page.getByText('Future bookings of one staff member.')).toBeVisible();
  await expect.poll(() => asked).toContain('future_staff_id=' + id);
  // Cancelled bookings of a day are for all staff.
  await page.route(API + '/merchants/me/today?*', async route => {
    if (route.request().method() === 'OPTIONS') return route.fallback();
    const response = await route.fetch();
    return route.fulfill({ response, json: { ...(await response.json()), cancelled: 3 } });
  });
  await page.getByRole('button', { name: 'Day view', exact: true }).click();
  await page.getByRole('button', { name: '3 cancelled', exact: true }).click();
  await expect.poll(() => asked).toContain('status=CANCELLED');
  expect(asked).not.toContain('future_staff_id');
  await expect(page.getByText('Future bookings of one staff member.')).toHaveCount(0);
});
