import { openDashboardPage } from '../dashboard-nav.mjs';
import { test, expect, signIn } from './fixtures.mjs';
import { API, DASH, STORE, createOwner, book, bookingId, clock, control, verifySeparateWaitlist } from '../full/helpers.mjs';

test('early-access transport remains separate from V1 with explicit acknowledgement and failures', async ({ page }) => {
  await verifySeparateWaitlist(page);
});

const tabs = [['Today', 'Today'], ['Bookings', 'Bookings'], ['Clients', 'Clients'],
  ['Services and staff', 'Services & staff'], ['Settings', 'Business settings'], ['Billing', 'Your subscription']];
async function openTab(page, name) {
  if (['Today','Bookings','Clients'].includes(name)) {
    await page.getByRole('link', {name,exact:true}).click();
  } else {
    await openDashboardPage(page, name);
  }
}
const barrier = () => { let release; const done = new Promise(resolve => { release = resolve; }); return { done, release }; };
const metric = (info, name, value) => info.annotations.push({ type: 'typein-metric', description: JSON.stringify({ name, value: Math.round(value) }) });

test('cold auth warm tabs deep links and delayed or failed revalidation keep usable correct views', async ({ page }, info) => {
  const owner = await createOwner(page.request);
  const booking = await book(owner);
  const pathToBooking = '/dashboard/bookings/' + await bookingId(owner, booking.booking_reference);
  const dayEntry = page.getByRole('region',{name:'Selected day'}).locator('a[href="' + pathToBooking + '"]');
  await clock(owner.request, '2030-01-07T00:00:00+00:00');
  const auth = barrier(), captured = barrier();
  await page.route(`${API}/auth/me`, async route => { const response = await route.fetch(); captured.release(); await auth.done; await route.fulfill({ response }); });
  let merchantReads = 0, bookingReads = 0;
  page.on('request', request => {
    const path = new URL(request.url()).pathname;
    if (path === '/api/v1/merchant/me') merchantReads++;
    if (path === '/api/v1/merchants/me/bookings') bookingReads++;
  });
  const started = performance.now();
  await page.goto(`${DASH}/dashboard/bookings`); await captured.done;
  await expect(page.getByRole('status', { name: 'Checking sign-in', exact: true })).toBeVisible();
  await expect(dayEntry).toHaveCount(0);
  auth.release();
  await expect(dayEntry).toBeVisible();
  metric(info, 'cold_ready_ms', performance.now() - started);
  await page.unroute(`${API}/auth/me`);
  for (const [name, heading] of tabs) {
    await openTab(page, name);
    await expect(page.getByRole('heading', { name: heading, exact: true })).toBeVisible();
  }
  // Warm remount uses actual cached responses, while all transport responses still come from the real API.
  const delayedDay = url => url.href.startsWith(API + '/merchants/me/today?')
    && url.searchParams.get('calendar_day') === 'true';
  await page.route(delayedDay, async route => {
    await new Promise(resolve => setTimeout(resolve, 750));
    await route.continue();
  });
  for (const [name, heading] of [...tabs].reverse()) {
    await openTab(page, name);
    await expect(page.getByRole('heading', { name: heading, exact: true })).toBeVisible();
    expect(await page.getByText(/^(Checking your account|Loading (bookings|settings|customers|billing details))…$/).count()).toBe(0);
  }
  const warm = performance.now();
  await page.getByRole('link', { name: 'Bookings', exact: true }).click();
  await expect(dayEntry).toBeVisible({ timeout: 500 });
  metric(info, 'warm_content_ms', performance.now() - warm);
  await page.unroute(delayedDay);
  await page.route(`${API}/merchants/me/bookings?*`, async route => {
    if (new URL(route.request().url()).searchParams.get('period') === 'past') return route.fulfill({ status: 503, contentType: 'application/json', body: JSON.stringify({ error: { code: 'SYNTHETIC_UNAVAILABLE', message: 'Synthetic temporary failure' } }) });
    return route.continue();
  });
  await page.getByRole('button',{name:'Search',exact:true}).click();
  await page.getByRole('combobox', { name: 'Dates', exact: true }).selectOption('past');
  await expect(page.getByRole('alert').filter({ hasText: 'Synthetic temporary failure' })).toBeVisible();
  expect(await page.getByText(booking.booking_reference, { exact: false }).isVisible()).toBe(false);
  expect(await page.getByText('No bookings match these filters.', { exact: true }).isVisible()).toBe(false);
  await page.getByRole('combobox', { name: 'Dates', exact: true }).selectOption('today');
  await expect(page.getByText(booking.booking_reference, { exact: false })).toBeVisible();
  await page.unroute(`${API}/merchants/me/bookings?*`);
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Bookings', exact: true })).toBeVisible();
  await page.getByRole('link', { name: 'Clients', exact: true }).click();
  await page.goBack(); await expect(page.getByRole('heading', { name: 'Bookings', exact: true })).toBeVisible();
  await page.goForward(); await expect(page.getByRole('heading', { name: 'Clients', exact: true })).toBeVisible();
  await page.keyboard.press('Tab');
  expect(await page.locator(':focus').count()).toBe(1);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
  metric(info, 'merchant_reads', merchantReads); metric(info, 'booking_reads', bookingReads);
  for (const path of ['/', '/pricing', '/terms', '/privacy', '/refund-policy', '/shipping-policy', '/contact']) {
    expect((await page.goto(`${STORE}${path}`)).status()).toBe(200);
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
  }
  expect((await page.request.get(`${API}/storefront/synthetic-does-not-exist`)).status()).toBe(404);
  // Next.js commits HTTP200 before a streamed notFound; assert its actual UI and indexing contract.
  await page.goto(`${STORE}/synthetic-does-not-exist`);
  await expect(page.getByRole('heading', { name: '404', exact: true })).toBeVisible();
  await expect(page.locator('meta[name="robots"]').first()).toHaveAttribute('content', /noindex/);
  await page.goto(`${DASH}/forgot-password`);
  await expect(page.getByRole('button', { name: 'Send reset instructions', exact: true })).toBeVisible();
});

test('late GETs cannot undo mutations or expose another merchant after logout and login', async ({ page, browser }) => {
  const a = await createOwner(page.request);
  const first = await book(a);
  await clock(a.request, '2030-01-07T00:00:00+00:00');
  await page.goto(`${DASH}/dashboard/bookings`);
  await page.getByRole('button',{name:'Search',exact:true}).click();
  await expect(page.getByText(first.booking_reference, { exact: false })).toBeVisible();
  let hold = true;
  const oldRead = barrier(), oldCaptured = barrier();
  await page.route(`${API}/merchants/me/bookings?*`, async route => {
    if (!hold) return route.continue();
    hold = false;
    const response = await route.fetch(); oldCaptured.release(); await oldRead.done;
    await route.fulfill({ response });
  });
  await page.evaluate(() => window.dispatchEvent(new Event('focus'))); await oldCaptured.done;
  await page.getByRole('button', { name: 'More', exact: true }).click();
  await page.getByRole('dialog',{name:'More booking actions'}).getByRole('button', { name: 'Cancel booking', exact: true }).click();
  await page.getByRole('button', { name: 'We need to cancel', exact: true }).click();
  await expect(page.getByRole('list').getByText('Cancelled', { exact: true })).toBeVisible();
  oldRead.release();
  await control(a.request, 'idle', {});
  await expect(page.getByRole('list').getByText('Cancelled', { exact: true })).toBeVisible();
  await page.unroute(`${API}/merchants/me/bookings?*`);
  const stale = barrier(), staleCaptured = barrier();
  hold = true;
  await page.route(`${API}/merchants/me/bookings?*`, async route => {
    if (!hold) return route.continue();
    hold = false;
    const response = await route.fetch(); staleCaptured.release(); await stale.done;
    await route.fulfill({ response });
  });
  await page.evaluate(() => window.dispatchEvent(new Event('focus'))); await staleCaptured.done;
  const context = await browser.newContext();
  try {
    const b = await createOwner(context.request);
    const second = await book(b);
    await page.getByRole('navigation',{name:'Dashboard'}).getByRole('link',{name:'More',exact:true}).click();
    await page.getByRole('button', { name: 'Sign out', exact: true }).click();
    await expect(page.getByRole('button', { name: 'Sign in', exact: true })).toBeVisible();
    expect(await page.getByText(first.booking_reference, { exact: false }).isVisible()).toBe(false);
    await signIn(page, b, false);
    await page.getByRole('link', { name: 'Bookings', exact: true }).click();
    await page.getByRole('button',{name:'Search',exact:true}).click();
    await expect(page.getByText(second.booking_reference, { exact: false })).toBeVisible();
    stale.release(); await control(page.request, 'idle', {});
    await expect(page.getByText(second.booking_reference, { exact: false })).toBeVisible();
    expect(await page.getByText(first.booking_reference, { exact: false }).isVisible()).toBe(false);
    expect(await page.evaluate(() => Object.keys(localStorage).some(key => /cache|token|booking|customer/i.test(key)))).toBe(false);
  } finally { stale.release(); await context.close(); }
});
