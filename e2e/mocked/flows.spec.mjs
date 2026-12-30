import { test, expect } from '@playwright/test';
import { mkdir } from 'node:fs/promises';
import { resolve } from 'node:path';
import { API, STORE, verifyTrialLinks } from '../full/helpers.mjs';

const bookingFilterCases = [
  ['CONFIRMED', 'Confirmed'], ['COMPLETED', 'Attended'], ['NO_SHOW', 'No-show'],
  ['CANCELLED', 'Cancelled'], ['PENDING_PAYMENT', 'Waiting for payment'],
  ['PAYMENT_UNDER_REVIEW', 'Payment to check'], ['EXPIRED', 'Expired'],
];

async function openBookingFilters(page) {
  await page.goto('http://127.0.0.1:3517/login');
  await page.getByLabel('Email address').fill('owner@example.test');
  await page.getByLabel('Password', { exact: true }).fill('synthetic-browser-password');
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page).toHaveURL('http://127.0.0.1:3517/dashboard');
  const response = page.waitForResponse(row => {
    const url = new URL(row.url());
    return url.pathname === '/api/v1/merchants/me/today' && url.searchParams.get('calendar_day') === 'true';
  });
  await page.goto('http://127.0.0.1:3517/dashboard/bookings');
  expect((await response).status()).toBe(200);
  await expect(page.getByRole('region',{name:'Selected day'})).toBeVisible();
  const filtered = page.waitForResponse(row => {
    const url = new URL(row.url());
    return url.pathname === '/api/v1/merchants/me/bookings' && url.searchParams.has('search');
  });
  await page.getByRole('button',{name:'Search',exact:true}).click();
  return new URL((await filtered).url()).searchParams;
}

test('booking status filter selects friendly labels but sends exact API enums', async ({ page }) => {
  await openBookingFilters(page);
  const upcoming = page.waitForResponse(row => new URL(row.url()).pathname === '/api/v1/merchants/me/bookings' && new URL(row.url()).searchParams.get('limit') === '25' && new URL(row.url()).searchParams.get('period') === 'upcoming');
  await page.getByRole('combobox', { name: 'Dates', exact: true }).selectOption('upcoming');
  await upcoming;
  const status = page.getByRole('combobox', { name: 'Status', exact: true });
  for (const [value, label] of bookingFilterCases) {
    const response = page.waitForResponse(row => new URL(row.url()).pathname === '/api/v1/merchants/me/bookings' && new URL(row.url()).searchParams.get('limit') === '25');
    // Select by the visible label: initial React state alone cannot catch this bug.
    await status.selectOption({ label });
    const result = await response;
    expect(result.status()).toBe(200);
    const params = new URL(result.url()).searchParams;
    expect(params.get('booking_status')).toBe(value);
    expect(params.get('period')).toBe('upcoming');
    await expect(status).toHaveValue(value);
    await expect(status.locator('option:checked')).toHaveText(label);
  }
  await status.selectOption({ label: 'All statuses' });
  await expect(status).toHaveValue('');
  const cleared = page.waitForResponse(row => new URL(row.url()).pathname === '/api/v1/merchants/me/bookings' && new URL(row.url()).searchParams.get('limit') === '25');
  await page.getByRole('combobox', { name: 'Dates', exact: true }).selectOption('past');
  expect(new URL((await cleared).url()).searchParams.has('booking_status')).toBe(false);
  await expect(page.getByRole('alert')).toHaveCount(0);
});

test('booking filter controls retain valid dates search and checkbox query values', async ({ page }) => {
  const initial = await openBookingFilters(page);
  expect(Object.fromEntries(initial)).toMatchObject({ period: 'all', search: '', offset: '0', limit: '25', needs_verification: 'false', refund_due: 'false' });
  expect(initial.has('booking_status')).toBe(false);
  for (const period of ['upcoming', 'past', 'all']) {
    const response = page.waitForResponse(row => new URL(row.url()).pathname === '/api/v1/merchants/me/bookings' && new URL(row.url()).searchParams.get('limit') === '25');
    await page.getByRole('combobox', { name: 'Dates', exact: true }).selectOption(period);
    expect(new URL((await response).url()).searchParams.get('period')).toBe(period);
  }
  for (const [label, key] of [['Needs verification', 'needs_verification'], ['Refund review due', 'refund_due']]) {
    const response = page.waitForResponse(row => new URL(row.url()).pathname === '/api/v1/merchants/me/bookings' && new URL(row.url()).searchParams.get('limit') === '25');
    await page.getByRole('checkbox', { name: label, exact: true }).check();
    expect(new URL((await response).url()).searchParams.get(key)).toBe('true');
  }
  await page.getByLabel('Customer, phone, service or reference', { exact: true }).fill('  Synthetic  ');
  const searched = page.waitForResponse(row => new URL(row.url()).pathname === '/api/v1/merchants/me/bookings' && new URL(row.url()).searchParams.get('limit') === '25');
  await page.getByRole('button', { name: 'Search bookings', exact: true }).click();
  expect(Object.fromEntries(new URL((await searched).url()).searchParams)).toMatchObject({ period: 'all', search: 'Synthetic', needs_verification: 'true', refund_due: 'true', offset: '0', limit: '25' });
  await expect(page.getByRole('alert')).toHaveCount(0);
});

test.beforeEach(async ({ page, request }) => {
  await request.post('http://127.0.0.1:3999/__reset');
  await page.route('**/*', route => {
    const url = new URL(route.request().url());
    if (url.origin === 'https://challenges.cloudflare.com' && url.pathname === '/turnstile/v0/api.js') return route.fulfill({ contentType: 'text/javascript', body: `window.turnstile={render:(el,options)=>{window.mockVerification=options;queueMicrotask(()=>options.callback(crypto.randomUUID()));return 'synthetic';},remove:()=>{},reset:()=>window.mockVerification.callback(crypto.randomUUID())};` });
    if (['http:', 'https:'].includes(url.protocol) && !['127.0.0.1', 'localhost'].includes(url.hostname)) return route.abort();
    return route.continue();
  });
});

test('public pages link to signup and preserve V1 booking transport', async ({ page }) => {
  await verifyTrialLinks(page);
  await page.goto(`${STORE}/synthetic-studio`);
  await page.getByRole('link', { name: /Synthetic appointment/ }).click();
  await page.getByLabel('Booking date', { exact: true }).fill('2030-01-07');
  await page.getByRole('button', { name: '10:00 AM', exact: true }).click();
  await page.getByLabel('Full name').fill('Synthetic Booking');
  await page.getByLabel('Mobile number').fill('9000000002');
  const response = page.waitForResponse(row => row.url() === `${API}/bookings/initiate` && row.request().method() === 'POST');
  await page.getByRole('button', { name: 'Hold my time and pay', exact: true }).click();
  expect((await response).status()).toBe(201);
});

test('homepage links to signup and loads the portrait film only on play', async ({ page }) => {
  await page.goto('/');
  const trials = page.getByRole('link', { name: 'Start free trial', exact: true });
  expect(await trials.count()).toBeGreaterThan(1);
  for (const link of await trials.all()) await expect(link).toHaveAttribute('href', 'https://app.typein.co/signup');
  await expect(page.locator('form')).toHaveCount(0);
  await expect(page.getByText(/coming soon|early access|waitlist/i)).toHaveCount(0);
  await expect(page.locator('video, iframe')).toHaveCount(0);
  await page.getByRole('button', { name: /Play the typein film/ }).click();
  const film = page.getByLabel('typein product film');
  await expect(film).toHaveCSS('object-fit', 'contain');
  await expect(film).toHaveAttribute('src', '/home/typein-film.mp4');
  await page.getByRole('link', { name: 'Shipping', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Shipping policy', exact: true })).toBeVisible();
  await expect(page.getByText('We do not sell or ship physical goods.', { exact: false })).toBeVisible();
});

test('a free class says that nothing has to be paid', async ({ page }) => {
  await page.goto('/synthetic-studio');
  await page.getByRole('link', { name: /Synthetic demo/ }).click();
  await expect(page.getByText('Free, nothing to pay', { exact: true })).toBeVisible();
  await expect(page.getByText('Pay at your visit', { exact: true })).toHaveCount(0);
});

test('advance claim shows unverified receipt and copy fallback remains available', async ({ page }) => {
  await page.goto('/synthetic-studio');
  await expect(page.getByText('Free demo class · one per person')).toBeVisible();
  await page.getByRole('link', { name: /Synthetic appointment/ }).click();
  await page.getByLabel('Booking date', { exact: true }).fill('2030-01-07');
  await page.getByRole('button', { name: '10:00 AM', exact: true }).click();
  await page.getByLabel('Full name').fill('Synthetic Customer');
  await page.getByLabel('Mobile number').fill('9000000002');
  await page.getByRole('button', { name: 'Hold my time and pay', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Pay ₹25 to confirm', exact: true })).toBeVisible();
  await expect(page.getByLabel('UPI ID', { exact: true })).toHaveValue('synthetic@upi');
  await expect(page.getByRole('link', { name: 'Pay with UPI app', exact: true })).toHaveCount(0);
  await page.evaluate(() => Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: () => Promise.reject(new Error('Synthetic denied clipboard')) } }));
  await page.getByRole('button', { name: 'Copy UPI ID' }).click();
  await expect(page.getByRole('status')).toContainText('Press and hold to copy.');
  const claimRoute = 'http://127.0.0.1:3999/api/v1/manage/*/payment-claim';
  await page.route(claimRoute, route => route.fulfill({ status: 500, json: {} }));
  await page.getByRole('button', { name: "I've paid", exact: true }).click();
  await expect(page.getByText('We could not save this. Refresh the page before you try again.', { exact: true })).toBeVisible();
  await page.unroute(claimRoute);
  await page.getByRole('button', { name: "I've paid", exact: true }).click();
  await expect(page.getByText('will check the payment and confirm your booking. Your time stays held.', { exact: false })).toBeVisible();
});

for (const [amount, allowed] of [['2000.00', true], ['2000.01', false]]) {
  test('Save QR follows the payment limit for ' + amount, async ({ page }, testInfo) => {
    expect((await page.request.post('http://127.0.0.1:3999/__payment-amount', { data: { amount } })).ok()).toBe(true);
    const response = await page.request.post(API + '/bookings/initiate', { data: {} });
    const { management_token: token } = await response.json();
    await page.goto('/manage/' + token);
    await expect(page.getByLabel('Amount', { exact: true })).toHaveValue(allowed ? '2000' : '2000.01');
    await page.getByText('Paying from another phone? Scan the QR', { exact: true }).click();
    await expect(page.getByRole('link', { name: 'Save QR', exact: true })).toHaveCount(allowed ? 1 : 0);
    if (allowed && testInfo.project.name === 'mobile-chrome') {
      await page.setViewportSize({ width: 390, height: 844 });
      const dir = resolve('..', 'work', 'stage-1-screens');
      await mkdir(dir, { recursive: true });
      await page.screenshot({ path: resolve(dir, 'manage-payment.png'), fullPage: true, scale: 'css' });
    }
  });
}

test('offers are separate and a stopped booking stays stopped after reload', async ({ page }) => {
  await page.goto('/synthetic-studio/services/00000000-0000-4000-8000-000000000002');
  const offers = page.getByRole('checkbox', { name: 'Synthetic Studio can also send me reminders and offers on WhatsApp (optional)' });
  await expect(offers).not.toBeChecked();
  await page.getByLabel('Booking date', { exact: true }).fill('2030-01-07');
  await page.getByRole('button', { name: '10:00 AM', exact: true }).click();
  await page.getByLabel('Full name').fill('Synthetic Consent');
  await page.getByLabel('Mobile number').fill('9000000002');
  const sent = page.waitForRequest(request => request.url() === API + '/bookings/initiate' && request.method() === 'POST');
  await page.getByRole('button', { name: 'Hold my time and pay', exact: true }).click();
  expect((await sent).postDataJSON()).toMatchObject({ whatsapp_consent: true, offers_consent: false });
  await page.getByRole('link', { name: 'View or change this booking' }).click();
  const stop = page.getByRole('button', { name: 'Stop WhatsApp messages from Synthetic Studio' });
  await stop.click();
  await expect(page.getByText('Synthetic Studio has been asked not to message you on WhatsApp.')).toBeVisible();
  await page.reload();
  await expect(stop).toHaveCount(0);
});

test('homepage, pricing, terms and signup agree on the 7-day trial', async ({ page }) => {
  for (const [route, offer] of [
    ['/', 'Your first 7 days are free'],
    ['/pricing', 'Try typein free for 7 days'],
    ['/terms', '7 days free after completing setup'],
  ]) {
    await page.goto(route);
    await expect(page.locator('main')).toContainText(offer);
    await expect(page.locator('main')).toContainText('₹1,999');
    await expect(page.locator('main')).not.toContainText(/30[- ]days?|one month free/i);
  }
  await page.goto('http://127.0.0.1:3517/signup');
  await expect(page.getByText(/7-day trial starts when you finish setup/)).toBeVisible();
  await expect(page.getByLabel('Email address')).toBeVisible();
  await expect(page.getByLabel('Password', { exact: true })).toBeVisible();
});

test('owner manually adds with consent attestation and verifies claimed receipt', async ({ page }) => {
  await page.goto('http://127.0.0.1:3517/login');
  await page.getByLabel('Email address').fill('owner@example.test');
  await page.getByLabel('Password', { exact: true }).fill('synthetic-browser-password');
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page).toHaveURL('http://127.0.0.1:3517/dashboard');
  await page.goto('http://127.0.0.1:3517/dashboard/bookings');
  await page.getByRole('navigation',{name:'Dashboard'}).getByRole('button',{name:'Quick add',exact:true})
    .or(page.getByRole('button',{name:'Quick add',exact:true})).first().click();
  const add = page.getByRole('dialog',{name:'Quick add'});
  await add.getByRole('button',{name:'Synthetic appointment',exact:true}).click();
  await add.getByRole('button',{name:/10:00 AM/}).first().click();
  await add.getByLabel('Phone or name',{exact:true}).fill('9000000003');
  await add.getByLabel('Name',{exact:true}).fill('Synthetic Manual');
  await add.getByText('More options',{exact:true}).click();
  await add.getByLabel('Payment',{exact:true}).selectOption('LINK');
  const consent = add.getByRole('checkbox', { name: 'The customer agreed to WhatsApp messages about their bookings' });
  await expect(consent).not.toBeChecked();
  await consent.check();
  await page.getByRole('button', { name: 'Add booking', exact: true }).click();
  await expect(add.getByRole('status')).toContainText('Time held for 30 minutes');
  await expect(add.getByRole('button', { name: 'Send on WhatsApp', exact: true })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Share on WhatsApp', exact: true })).toHaveCount(0);
  if (page.viewportSize().width < 500) {
    await page.setViewportSize({ width: 390, height: 844 });
    const dir = resolve('..', 'work', 'stage-1-screens');
    await mkdir(dir, { recursive: true });
    await page.screenshot({ path: resolve(dir, 'manual-booking.png'), fullPage: true, scale: 'css' });
  }
  await add.getByRole('link',{name:'Open booking',exact:true}).click();
  await page.getByRole('button', { name: 'Payment received (₹25)', exact: true }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Continue', exact: true }).click();
  await expect(page.getByText('₹25 received')).toBeVisible();
});

test('exception changes require visible preview and explicit cancellation review', async ({ page, request }) => {
  await page.goto('http://127.0.0.1:3517/login');
  await page.getByLabel('Email address').fill('owner@example.test');
  await page.getByLabel('Password', { exact: true }).fill('synthetic-browser-password');
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page).toHaveURL('http://127.0.0.1:3517/dashboard');
  await page.goto('http://127.0.0.1:3517/dashboard/schedules');
  await page.getByLabel('Exception date', { exact: true }).fill('2030-01-07');
  await page.getByRole('button', { name: 'Preview exception', exact: true }).click();
  await expect(page.getByRole('heading', { name: '1 affected booking(s) will be cancelled' })).toBeVisible();
  const confirm = page.getByRole('button', { name: 'Confirm reviewed change', exact: true });
  await expect(confirm).toBeDisabled();
  await page.getByRole('checkbox', { name: 'I reviewed the impact on bookings and approve this exact schedule change.' }).check();
  await confirm.click();
  await expect(page.getByRole('status').filter({ hasText: 'Saved. 1 booking(s) cancelled' })).toBeVisible();
  const state = await (await request.get('http://127.0.0.1:3999/__counts')).json();
  expect(state).toEqual({ confirmations: 1, booking_status: 'CANCELLED' });
});

test('cookie sign-in survives reload and logout removes access', async ({ page }) => {
  await page.goto('http://127.0.0.1:3517/login');
  await page.getByLabel('Email address').fill('owner@example.test');
  await page.getByLabel('Password', { exact: true }).fill('synthetic-browser-password');
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page).toHaveURL('http://127.0.0.1:3517/dashboard');
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Today', exact: true })).toBeVisible();
  expect(await page.evaluate(() => localStorage.getItem('take_india_token'))).toBeNull();
  await page.getByRole('navigation', { name: 'Dashboard', exact: true })
    .getByRole('link', { name: 'More', exact: true }).click();
  await page.getByRole('button', { name: 'Sign out', exact: true }).click();
  await expect(page).toHaveURL('http://127.0.0.1:3517/login');
  await page.goto('http://127.0.0.1:3517/dashboard');
  await expect(page.getByRole('button', { name: 'Sign in', exact: true })).toBeVisible();
});

test('four-screen setup resumes on reload and produces a share link', async ({ page }) => {
  await page.goto('http://127.0.0.1:3517/signup');
  await page.getByLabel('Email address').fill('pilot@example.com');
  await page.getByLabel('Password', { exact: true }).fill('synthetic-browser-password');
  await page.getByRole('button', { name: 'Create account', exact: true }).click();
  await expect(page.getByRole('heading', { name: /Step 2 of 4/ })).toBeVisible();
  await page.getByLabel('Business name', { exact: true }).fill('Synthetic Pilot');
  await page.getByLabel('Owner name', { exact: true }).fill('Synthetic Owner');
  await page.getByLabel('Business type', { exact: true }).selectOption('BRIDAL_STUDIO');
  await page.getByLabel('Business WhatsApp number (customers message this number)').fill('9000000001');
  await page.getByLabel('City', { exact: true }).fill('Chennai');
  await page.getByLabel('Booking link name').fill('synthetic-pilot');
  if (page.viewportSize().width < 500) {
    await page.setViewportSize({ width: 390, height: 844 });
    const dir = resolve('..', 'work', 'stage-1-screens');
    await mkdir(dir, { recursive: true });
    await page.screenshot({ path: resolve(dir, 'onboarding-profile.png'), fullPage: true, scale: 'css' });
  }
  await page.getByRole('button', { name: 'Save business details' }).click();
  await expect(page.getByRole('heading', { name: /Step 3 of 4/ })).toBeVisible();
  await page.reload();
  await expect(page.getByRole('heading', { name: /Step 3 of 4/ })).toBeVisible();
  await page.getByLabel('Do you personally provide services?').selectOption('yes');
  await page.getByLabel('First service name').fill('Consultation');
  await page.getByLabel('Price (₹)', { exact: true }).fill('500');
  await page.getByRole('button', { name: 'Save first service' }).click();
  await expect(page.getByRole('heading', { name: /Step 4 of 4/ })).toBeVisible();
  await page.getByRole('button', { name: 'Finish setup' }).click();
  await expect(page.getByRole('heading', { name: 'Setup saved', exact: true })).toBeVisible();
  await expect(page.getByLabel('Public booking link')).toHaveValue('http://127.0.0.1:3300/synthetic-pilot');
  await expect(page.getByRole('link', { name: 'Download QR PNG' })).toHaveAttribute('download', 'booking-page-qr.png');
});

test('reset form removes the fragment and validates matching passwords', async ({ page }) => {
  // Runtime-only synthetic reset value; no real account or email is involved.
  await page.goto(`http://127.0.0.1:3517/reset-password#token=${'x'.repeat(43)}`);
  await expect(page).toHaveURL('http://127.0.0.1:3517/reset-password');
  await page.getByLabel('New password', { exact: true }).fill('synthetic-new-password');
  await page.getByLabel('Confirm new password').fill('synthetic-different-password');
  await page.getByRole('button', { name: 'Save new password' }).click();
  await expect(page.getByRole('alert')).toHaveText('The passwords do not match.');
  await page.getByLabel('Confirm new password').fill('synthetic-new-password');
  await page.getByRole('button', { name: 'Save new password' }).click();
  await expect(page.getByRole('status')).toHaveText('Password updated. Sign in again.');
  // Reopening a link in the same document must restore the form and scrub its fragment.
  await page.goto(`http://127.0.0.1:3517/reset-password#token=${'y'.repeat(43)}`);
  await expect(page).toHaveURL('http://127.0.0.1:3517/reset-password');
  await expect(page.getByLabel('New password', { exact: true })).toBeVisible();
  await expect(page.getByRole('status')).toHaveCount(0);
});

for (const [index, label] of ['Salon', 'Bridal studio', 'Nail studio', 'Yoga or dance studio', 'Beauty clinic', 'Health and wellness clinic'].entries()) {
  test(`one storefront template supports ${label}, contact actions and metadata`, async ({ page }) => {
    await page.goto(`/synthetic-type-${index}`);
    await expect(page.getByText(label, { exact: true })).toBeVisible();
    const actions = page.getByRole('navigation', { name: 'Contact and booking' });
    await expect(actions.getByRole('link', { name: 'Call', exact: true })).toHaveAttribute('href', 'tel:+919000000001');
    await expect(actions.getByRole('link', { name: 'WhatsApp', exact: true })).toHaveAttribute('href', 'https://wa.me/919000000001');
    await expect(actions.getByRole('link', { name: 'Directions', exact: true })).toHaveAttribute('href', /google\.com\/maps\/search/);
    await expect(page.getByRole('heading', { name: 'Business hours', exact: true })).toBeVisible();
    const structured = JSON.parse(await page.locator('script[type="application/ld+json"]').textContent());
    expect(structured['@type']).toBe('LocalBusiness');
    expect(structured.openingHoursSpecification[0].opens).toBe('10:00');
    await expect(page.locator('meta[property="og:title"]')).toHaveAttribute('content', 'Synthetic Studio');
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  });
}

test('timetable filters preserve date/session and remembered details never retain consent', async ({ page }) => {
  await page.goto('/synthetic-studio');
  await expect(page.getByRole('button', {name:'Today',exact:true})).toHaveAttribute('aria-pressed','true');
  await page.getByLabel('Teacher filter').selectOption('Synthetic Teacher');
  if (page.viewportSize().width < 500) {
    await page.setViewportSize({ width: 390, height: 844 });
    const dir = resolve('..', 'work', 'stage-1-screens');
    await mkdir(dir, { recursive: true });
    await page.getByRole('heading', { name: 'Class timetable' }).scrollIntoViewIfNeeded();
    await page.screenshot({ path: resolve(dir, 'class-timetable.png'), fullPage: true, scale: 'css' });
  }
  await page.getByRole('link', { name: 'Book class', exact: true }).click();
  await expect(page.getByLabel('Booking date', { exact: true })).toHaveValue('2030-01-07');
  await expect(page.getByRole('button', { name: 'Confirm booking', exact: true })).toBeDisabled();
  await page.goto('/synthetic-studio/services/00000000-0000-4000-8000-000000000002');
  await page.getByLabel('Booking date', { exact: true }).fill('2030-01-07');
  await page.getByRole('button', { name: '10:00 AM', exact: true }).click();
  await page.getByLabel('Full name').fill('Remembered Synthetic');
  await page.getByLabel('Mobile number').fill('9000000002');
  await page.getByRole('checkbox', { name: 'Remember my name and phone on this device' }).check();
  await page.getByRole('button', { name: 'Hold my time and pay', exact: true }).click();
  await page.getByRole('button', { name: "I've paid", exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Payment sent for checking', exact: true })).toBeVisible();
  await expect(page.getByRole('link',{name:'Add to calendar (.ics)'})).toHaveCount(0);
  expect((await page.request.post('http://127.0.0.1:3999/__verify')).ok()).toBe(true);
  await page.getByRole('link',{name:'View or change this booking'}).click();
  await test.step('confirmed booking calendar export', async () => {
    const downloaded = page.waitForEvent('download');
    await page.getByRole('link', { name: 'Add to calendar (.ics)' }).click();
    expect((await downloaded).suggestedFilename()).toBe('typein-booking.ics');
  });
  await page.goBack();
  await page.reload();
  await expect(page.getByLabel('Full name')).toHaveValue('Remembered Synthetic');
  await expect(page.getByLabel('Mobile number')).toHaveValue('9000000002');
  await expect(page.getByRole('checkbox', { name: /Send me WhatsApp booking updates/ })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Hold my time and pay', exact: true })).toBeDisabled();
  expect(await page.evaluate(() => JSON.stringify(localStorage))).not.toContain('consent');
  await page.getByRole('checkbox', { name: 'Remember my name and phone on this device' }).uncheck();
  await page.goBack();
  await page.reload();
  await expect(page.getByLabel('Full name')).toHaveValue('');
});

test('expired verification disables submission and a failed attempt gets a fresh token', async ({ page }) => {
  const tokens = [];
  await page.route('**/api/v1/bookings/initiate', route => {
    tokens.push(route.request().postDataJSON().turnstile_token);
    if (tokens.length === 1) return route.fulfill({ status: 400, contentType: 'application/json',
      headers: { 'Access-Control-Allow-Origin': 'http://127.0.0.1:3300' },
      body: JSON.stringify({ error: { code: 'VERIFICATION_REQUIRED', message: 'Refresh verification' } }) });
    return route.continue();
  });
  await page.goto('/synthetic-studio/services/00000000-0000-4000-8000-000000000002');
  await page.getByLabel('Booking date', { exact: true }).fill('2030-01-07');
  await page.getByRole('button', { name: '10:00 AM', exact: true }).click();
  await page.getByLabel('Full name').fill('Synthetic Verification');
  await page.getByLabel('Mobile number').fill('9000000002');
  const submit = page.getByRole('button', { name: 'Hold my time and pay', exact: true });
  await expect(submit).toBeEnabled();
  await page.evaluate(() => window.mockVerification['expired-callback']());
  await expect(submit).toBeDisabled();
  await page.evaluate(() => window.mockVerification.callback(crypto.randomUUID()));
  await submit.click();
  await expect(page.getByRole('alert').filter({ hasText: 'Refresh verification' })).toHaveText('Refresh verification');
  await expect(submit).toBeEnabled();
  await submit.click();
  await expect(page.getByRole('heading', { name: 'Pay ₹25 to confirm', exact: true })).toBeVisible();
  expect(tokens.length === 2 && tokens[0] !== tokens[1]).toBe(true);
});


for (const { path, label, available } of [
  { path: '/synthetic-studio/services/00000000-0000-4000-8000-000000000002', label: 'Booking date',
    available: page => page.getByRole('button', { name: '10:00 AM', exact: true }) },
  { path: '/synthetic-studio', label: 'Class date',
    available: page => page.getByRole('link', { name: 'Book class', exact: true }) },
]) {
  test(label + ' waits for hydration before accepting input', async ({ page }) => {
    let release;
    const paused = new Promise(resolve => { release = resolve; });
    await page.route('**/_next/static/**/*.js', async route => {
      await paused;
      await route.continue();
    });
    const date = label === 'Class date' ? page.getByRole('button',{name:'Today',exact:true}) : page.getByLabel(label, { exact: true });
    try {
      await page.goto(path, { waitUntil: 'commit' });
      await expect(date).toBeVisible();
      // Check the rendered HTML while every hydration script is held.
      expect(await date.isDisabled()).toBe(true);
      if (label === 'Booking date') {
        expect(await page.getByLabel('Full name').isDisabled()).toBe(true);
      }
    } finally {
      release();
    }
    if (label === 'Booking date') await date.fill('2030-01-07');
    else await expect(date).toBeEnabled();
    await expect(available(page)).toBeVisible();
  });
}

test('payment and manage controls are disabled until the page can handle input', async ({ page }) => {
  const booking = await (await page.request.post(API + '/bookings/initiate', { data: {} })).json();
  let release;
  const paused = new Promise(resolve => { release = resolve; });
  await page.route('**/_next/static/**/*.js', async route => {
    await paused;
    await route.continue();
  });
  const claim = page.getByRole('button', { name: "I've paid", exact: true });
  const reference = page.getByLabel('UPI Ref No or UTR (optional)', {exact:true});
  const copy = page.getByRole('button', { name:'Copy UPI ID',exact:true });
  const stop = page.getByRole('button', { name: 'Stop WhatsApp messages from Synthetic Studio', exact: true });
  try {
    const response = await page.goto('/manage/' + booking.management_token, { waitUntil:'commit' });
    expect((await response.allHeaders())['referrer-policy']).toBe('no-referrer');
    await expect(claim).toBeDisabled();
    await expect(reference).toBeDisabled();
    await expect(copy).toBeDisabled();
    await expect(stop).toBeDisabled();
  } finally { release(); }
  await expect(claim).toBeEnabled();
  await expect(reference).toBeEnabled();
  await expect(copy).toBeEnabled();
  await expect(stop).toBeEnabled();
});
