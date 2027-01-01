import { openDashboardPage } from '../dashboard-nav.mjs';
import { test, expect } from '@playwright/test';
import { mkdir } from 'node:fs/promises';
import { resolve } from 'node:path';
import { fillTime } from '../time-input.mjs';

const DASH = 'http://127.0.0.1:3517';
const id = '00000000-0000-4000-8000-000000000004';

async function capture390(page, name, section) {
  if (page.viewportSize()?.width >= 500) return;
  await page.setViewportSize({ width: 360, height: 844 });
  expect(await page.evaluate(() => {
    const nav = document.querySelector('nav[aria-label="Dashboard"]');
    return document.documentElement.scrollWidth <= window.innerWidth &&
      (!nav || nav.scrollWidth <= nav.clientWidth);
  })).toBe(true);
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => {
    const nav = document.querySelector('nav[aria-label="Dashboard"]');
    return document.documentElement.scrollWidth <= window.innerWidth &&
      (!nav || nav.scrollWidth <= nav.clientWidth);
  })).toBe(true);
  const dir = resolve('..', 'work', 'stage-1-screens');
  await mkdir(dir, { recursive: true });
  const path = resolve(dir, name + '.png');
  if (section) {
    const clip = await section.evaluate(el => {
      const { top, height } = el.getBoundingClientRect();
      return { x: 0, y: top + window.scrollY, width: window.innerWidth, height };
    });
    await page.screenshot({ path, clip, fullPage: true, scale: 'css' });
  } else {
    await page.screenshot({ path, fullPage: true, scale: 'css' });
  }
}

test.beforeEach(async ({ page, request }) => {
  await request.post('http://127.0.0.1:3999/__reset');
  await page.route('https://challenges.cloudflare.com/turnstile/v0/api.js*', route => route.fulfill({
    contentType: 'text/javascript',
    body: "window.turnstile={render:(_el, options)=>{queueMicrotask(()=>options.callback(crypto.randomUUID()));return 'synthetic';},remove:()=>{}};",
  }));
  await page.route('**/*', route => {
    const url = new URL(route.request().url());
    if (url.origin === 'https://challenges.cloudflare.com' && url.pathname === '/turnstile/v0/api.js') return route.fallback();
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
  await page.goto(DASH + '/dashboard/agenda');
  await expect(page.getByRole('link', { name: 'Synthetic appointment', exact: true })).toHaveAttribute('href', '/dashboard/bookings/' + id);
  const waiting = page.getByRole('region', { name: 'Payments to check (1)' });
  await expect(waiting.getByRole('link', { name: /Synthetic Customer.*₹25.*Synthetic appointment.*min ago/ })).toHaveAttribute('href', '/dashboard/bookings/' + id);
  await capture390(page, 'agenda');
  await page.getByRole('link', { name: 'Synthetic appointment', exact: true }).click();
  await page.getByRole('link', { name: '← All bookings' }).click();
  await expect(page.getByRole('heading', { name: 'Bookings', exact: true })).toBeVisible();
  const entry = page.getByRole('region',{name:'Selected day'}).getByRole('link',{name:/Synthetic Customer/});
  await expect(entry).toHaveAttribute('href', '/dashboard/bookings/' + id);
  await capture390(page, 'bookings');
  await entry.click();
  await expect(page.getByText(/TI-SYNTHETIC-1/)).toBeVisible();
  await page.goto(DASH + '/dashboard/bookings/00000000-0000-4000-8000-000000000099');
  await expect(page.getByRole('alert')).toHaveText('This booking was not found in this account.');
});

test('refund and checkbox controls keep their labels beside them and show the updated rules', async ({ page }) => {
  await page.route('http://127.0.0.1:3999/api/v1/merchant/me/change-policy', async route => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...await response.json(), requires_owner_choice: true } });
  });
  await login(page, '/dashboard/settings');
  const upi = page.locator('section').filter({ has: page.getByRole('heading', { name: 'UPI payments', exact: true }) });
  const refund = upi.getByRole('radio', { name: 'Return the money if they cancel more than', exact: true });
  const keep = upi.getByRole('radio', { name: 'Do not return the money. They can still move the booking.', exact: true });
  const hours = upi.getByRole('spinbutton', { name: 'Refund cutoff hours' });
  await expect(refund).toBeChecked();
  await expect(hours).toBeEnabled();
  expect(await refund.evaluate(input => {
    const label = input.labels[0];
    const box = input.getBoundingClientRect();
    const text = label.getBoundingClientRect();
    return box.width < 30 && box.right < text.left && box.top < text.bottom;
  })).toBe(true);
  await expect(hours).toHaveCSS('display', 'inline-block');
  await keep.check();
  await expect(hours).toBeDisabled();
  await refund.check();
  await expect(hours).toBeEnabled();
  const received = upi.getByRole('checkbox', { name: 'The ₹1 reached my account' });
  await expect(received.locator('..')).toHaveCSS('display', 'flex');
  await expect(page.getByRole('checkbox', { name: 'Monday', exact: true }).locator('..')).toHaveCSS('display', 'flex');
  await expect(page.getByText('Choose one rule for all services', { exact: true })).toBeVisible();
  await expect(page.getByText('One rule for every service. Customers can change a booking until this many hours before it starts. After that, they contact you.', { exact: true })).toBeVisible();
  await expect(page.getByText('If you hide staff, typein picks someone who is free. Customers can still move a booking when online cancelling is off.', { exact: true })).toBeVisible();
  await capture390(page, 'stage-1-staging-upi-settings', upi);

  await openDashboardPage(page, 'Services and staff');
  await expect(page.getByText('Add what customers can book and who does it.', { exact: true })).toBeVisible();
  await expect(page.getByText('The rules for changing a booking are in Settings.', { exact: true })).toBeVisible();
  await expect(page.getByText('Who does this service? Leave empty if you do not assign staff.', { exact: true })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Change this in Settings' }).first()).toHaveAttribute('href', '/dashboard/settings');
  await page.getByRole('combobox').filter({ has: page.locator('option[value="BATCH"]') }).selectOption({ label: 'Class' });
  const trial = page.getByRole('checkbox', { name: 'Free trial class (customers pay nothing)', exact: true });
  await expect(trial.locator('..')).toHaveCSS('display', 'flex');
  await expect(page.getByText('Customers pay nothing for this service.', { exact: true })).toBeVisible();
  await capture390(page, 'stage-1-staging-services');

  await page.getByRole('link', { name: 'Bookings', exact: true }).click();
  await page.getByRole('button',{name:'Quick add',exact:true}).first().click();
  await expect(page.getByRole('dialog',{name:'Quick add'})).toBeVisible();
  const consent = page.getByRole('checkbox', { name: 'The customer agreed to WhatsApp messages about their bookings' });
  await page.getByRole('dialog',{name:'Quick add'}).getByLabel('Phone or name').fill('9000000003');
  await expect(consent.locator('..')).toHaveCSS('display', 'flex');
  await capture390(page, 'stage-1-staging-add-booking');
});

test('owner alert contact checks support email and WhatsApp', async ({ page }) => {
  await login(page, '/dashboard/settings');
  await expect(page.getByRole('heading', { name: 'Where you get booking alerts' })).toBeVisible();
  const emailFallback = page.getByText('Until your WhatsApp number is confirmed, alerts go to your email.', { exact: true });
  await expect(emailFallback).toBeVisible();
  await page.getByRole('button', { name: 'Send confirmation link' }).click();
  await expect(page.locator('#alerts').getByRole('status')).toHaveText('Check your email for the link.');
  await page.getByRole('button', { name: 'Confirm on WhatsApp' }).click();
  await expect(page.getByRole('link', { name: 'Open WhatsApp' })).toHaveAttribute('href', /VERIFY%20MOCK22$/);
  await capture390(page, 'contact-settings');
  await page.route('http://127.0.0.1:3999/api/v1/merchant/me', async route => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...await response.json(), alert_phone_verified: true } });
  });
  await page.reload();
  await expect(page.locator('#alerts').getByText('Confirmed', { exact: true })).toBeVisible();
  await expect(emailFallback).toHaveCount(0);
  await page.goto(DASH + '/verify-email#token=' + 'x'.repeat(43));
  await expect(page).toHaveURL(DASH + '/verify-email');
  await capture390(page, 'verify-email');
  await page.getByRole('button', { name: 'Confirm email' }).click();
  await expect(page.getByRole('status')).toHaveText('Email confirmed.');
  await expect(page.getByRole('link', { name: 'Open dashboard' })).toBeVisible();
});

test('customer opens business WhatsApp and owner opens the draft without an automatic send', async ({ page, context, request }) => {
  const store = 'http://127.0.0.1:3300';
  const opened = [];
  await context.route('https://wa.me/**', route => {
    opened.push(new URL(route.request().url()));
    return route.fulfill({ body: 'Synthetic WhatsApp destination' });
  });
  await page.goto(store + '/synthetic-type-4/services/00000000-0000-4000-8000-000000000003');
  await page.getByLabel('Booking date', { exact: true }).fill('2030-01-07');
  await page.getByRole('button', { name: /10:00 AM/ }).first().click();
  await page.getByLabel('Full name').fill('Synthetic Customer');
  await page.getByLabel('Mobile number').fill('9000000002');
  await expect(page.getByRole('button', { name: 'Confirm booking', exact: true })).toBeEnabled();
  await capture390(page, 'booking-form');
  await page.getByRole('button', { name: 'Confirm booking', exact: true }).click();
  await expect(page.getByText('Booking confirmed!', { exact: true })).toBeVisible();
  await expect(page.getByText("You're all set. Nothing more to do.", { exact: true })).toBeVisible();
  const businessLink = page.getByRole('link', { name: 'Message Synthetic Studio on WhatsApp (optional)', exact: true });
  await expect(businessLink).toHaveAttribute('rel', 'noopener noreferrer');
  const href = new URL(await businessLink.getAttribute('href'));
  expect(href.pathname).toBe('/919000000001');
  expect(href.searchParams.get('text')).toBe('Hi Synthetic Studio, I booked a visit for Mon, 7 Jan, 10:00 AM. Name: Synthetic Customer. Booking TI-SYNTHETIC-1.');
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await capture390(page, 'booking-result');
  const popupReady = page.waitForEvent('popup');
  await businessLink.click();
  const popup = await popupReady;
  await expect(popup.getByText('Synthetic WhatsApp destination')).toBeVisible();
  await popup.close();
  expect(opened).toHaveLength(1);

  await page.evaluate(() => Object.defineProperty(navigator, 'clipboard', {
    configurable: true, value: { writeText: text => { window.mockCopied = text; return Promise.resolve(); } },
  }));
  await page.getByRole('button', { name: 'Copy my booking link' }).click();
  await expect(page.getByRole('status')).toHaveText('Link copied. Save it to change your booking later.');
  expect(await page.evaluate(() => window.mockCopied)).toContain('/manage/');
  await page.getByRole('link', { name: 'View or change this booking' }).click();
  await expect(page.getByRole('button', { name: 'Stop WhatsApp messages from Synthetic Studio' })).toBeVisible();
  await capture390(page, 'manage');
  await login(page, '/dashboard/agenda');
  const messages = page.locator('section').filter({ has: page.getByRole('heading', { name: 'Messages to send (1)' }) });
  await expect(messages.getByText(/Synthetic Customer/)).toBeVisible();
  await capture390(page, 'agenda-messages');
  await messages.getByRole('button', { name: 'Send', exact: true }).click();
  const draft = page.getByRole('dialog', { name: 'Message Synthetic Customer' });
  await expect(draft.getByRole('textbox', { name: 'Message' })).toHaveValue(/View or change your booking/);
  await expect(draft.getByRole('link', { name: 'Open WhatsApp' })).toHaveAttribute('href', /^https:\/\/wa\.me\/919000000002/);
  await expect(draft.getByText(/tap send/)).toBeVisible();
  expect(await draft.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
  await capture390(page, 'message-sheet');
  await page.evaluate(() => Object.defineProperty(navigator, 'clipboard', {
    configurable: true, value: { writeText: async () => {} },
  }));
  await draft.getByRole('button', { name: 'Copy message', exact: true }).click();
  await expect(draft.getByRole('status')).toHaveText('Message copied.');
  await expect(page.getByRole('heading', { name: /Messages to send/ })).toHaveCount(0);
  await expect(draft).toBeVisible();
  const ownerPopup = page.waitForEvent('popup');
  await draft.getByRole('link', { name: 'Open WhatsApp' }).click();
  const openedDraft = await ownerPopup;
  await expect(openedDraft.getByText('Synthetic WhatsApp destination')).toBeVisible();
  await openedDraft.close();
  expect(opened).toHaveLength(2);
  await expect(page.getByRole('heading', { name: /Messages to send/ })).toHaveCount(0);
  await expect(page.getByText(/Delivered|Message sent/)).toHaveCount(0);
  await page.goto(DASH + '/dashboard/bookings/' + id);
  await page.getByRole('button', { name: 'More', exact: true }).click();
  await page.getByRole('dialog',{name:'More booking actions'}).getByRole('button', { name: 'Send reminder', exact: true }).click();
  await expect(draft.getByRole('button', { name: 'Copy message', exact: true })).toBeVisible();
  await expect(draft.getByRole('button', { name: 'Not needed', exact: true })).toHaveCount(0);
  await page.evaluate(() => Object.defineProperty(navigator, 'clipboard', {
    configurable: true, value: { writeText: async () => {} },
  }));
  await draft.getByRole('button', { name: 'Copy message', exact: true }).click();
  await expect(draft.getByRole('status')).toHaveText('Message copied.');
  await expect(draft).toBeVisible();
  await draft.getByRole('button', { name: 'Close', exact: true }).click();

  const syntheticBooking = await request.post('http://127.0.0.1:3999/api/v1/bookings/initiate', {
    data: { service_id: '00000000-0000-4000-8000-000000000003', customer_name: 'Synthetic Customer', whatsapp_consent: true },
  });
  expect(syntheticBooking.status()).toBe(201);
  await page.goto(DASH + '/dashboard');
  await page.getByRole('link',{name:/Messages to send\s*1/}).click();
  const item = page.getByRole('listitem').filter({hasText:'Synthetic Customer'});
  await item.getByRole('button', { name: 'Send', exact: true }).click();
  await draft.getByRole('button', { name: 'Not needed', exact: true }).click();
  await expect(draft).toHaveCount(0);
  await expect(page.getByText('No messages to send.',{exact:true})).toBeVisible();
});

test('owner adds private-storage photos and customers see the gallery', async ({ page }) => {
  const image = {
    name: 'synthetic.png', mimeType: 'image/png',
    buffer: Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jG3sAAAAASUVORK5CYII=', 'base64'),
  };
  await login(page, '/dashboard/settings');
  await expect(page.getByRole('heading', { name: 'Logo and cover', exact: true })).toBeVisible();
  await page.getByLabel('Logo file', { exact: true }).setInputFiles(image);
  await expect(page.getByRole('img', { name: 'Logo', exact: true })).toBeVisible();
  await page.getByText('Use an image link instead', { exact: true }).click();
  await expect(page.getByRole('button', { name: 'Save image links', exact: true })).toBeVisible();
  await capture390(page, 'photo-settings');
  await openDashboardPage(page, 'Services and staff');
  const card = page.getByRole('article').filter({ has: page.getByRole('heading', { name: 'Synthetic appointment', exact: true }) });
  for (let count = 1; count <= 4; count++) {
    await card.getByLabel('Synthetic appointment, new photo file', { exact: true }).setInputFiles(image);
    await expect(card.getByRole('heading', { name: 'Photos (' + count + ' of 4)' })).toBeVisible();
  }
  await capture390(page, 'service-photos-dashboard');
  await page.goto('/synthetic-studio');
  await expect(page.getByRole('img', { name: 'Synthetic appointment, photo 1', exact: true })).toBeVisible();
  await page.getByRole('link', { name: /Synthetic appointment/ }).click();
  await expect(page.getByRole('heading', { name: 'Synthetic appointment', exact: true })).toBeVisible();
  await expect(page.getByRole('img', { name: 'Synthetic appointment, photo 1', exact: true })).toBeVisible();
  const fourth = page.getByRole('button', { name: 'Show photo 4', exact: true });
  for (const width of [360, 390]) {
    await page.setViewportSize({ width, height: 844 });
    await expect(fourth).toBeVisible();
    expect(await fourth.evaluate(el => el.getBoundingClientRect().right <= window.innerWidth)).toBe(true);
  }
  await fourth.click();
  await expect(fourth).toHaveAttribute('aria-pressed', 'true');
  await capture390(page, 'service-photos-storefront');
});

test('questions can be drafted, reordered, copied and read as plain text', async ({ page }) => {
  await login(page, '/dashboard/questions');
  await page.getByRole('button', { name: 'How do I pay?', exact: true }).click();
  await expect(page.getByLabel('Answer', { exact: true })).toHaveValue('');
  await page.getByLabel('Answer', { exact: true }).fill('<b>Pay at the visit</b>');
  await page.getByRole('button', { name: 'How early should I come?', exact: true }).click();
  await page.getByLabel('Answer', { exact: true }).nth(1).fill('Come five minutes early.');
  await page.getByRole('checkbox', { name: 'Show on store', exact: true }).nth(1).uncheck();
  await page.getByRole('button', { name: 'Move up', exact: true }).nth(1).click();
  await expect(page.getByLabel('Question', { exact: true }).first()).toHaveValue('How early should I come?');
  await page.getByRole('navigation', { name: 'Dashboard', exact: true })
    .getByRole('link', { name: 'More', exact: true }).click();
  await expect(page.getByRole('dialog')).toHaveAccessibleName('Leave with unsaved changes?');
  await page.getByRole('button', { name: 'Keep editing', exact: true }).click();
  await expect(page).toHaveURL(DASH + '/dashboard/questions');
  await page.evaluate(() => Object.defineProperty(navigator, 'clipboard', {
    configurable: true, value: { writeText: text => { window.mockFaqCopy = text; return Promise.resolve(); } },
  }));
  await page.getByRole('button', { name: 'Copy reply', exact: true }).nth(1).click();
  await expect(page.getByRole('status').filter({ hasText: 'Reply copied.' })).toBeVisible();
  expect(await page.evaluate(() => window.mockFaqCopy)).toBe(
    '<b>Pay at the visit</b>\n\nBook here: http://127.0.0.1:3300/synthetic-studio',
  );
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Questions saved.' })).toBeVisible();
  await capture390(page, 'common-questions-dashboard');
  await page.goto('/synthetic-studio');
  await page.getByText('How do I pay?', { exact: true }).click();
  await expect(page.getByText('<b>Pay at the visit</b>', { exact: true })).toBeVisible();
  await expect(page.getByText('How early should I come?', { exact: true })).toHaveCount(0);
  await expect(page.getByText('The business checks each payment and returns money directly when it is due.', { exact: false })).toBeVisible();
  await capture390(page, 'common-questions-storefront');
  await capture390(page, 'stage-1-staging-store');
});

test('old storefront and service addresses redirect to the current store', async ({ page }) => {
  await page.goto('/synthetic-old');
  await expect(page).toHaveURL('http://127.0.0.1:3300/synthetic-studio');
  const service = '/services/00000000-0000-4000-8000-000000000002';
  await page.goto('/synthetic-old' + service + '?date=2030-01-07');
  await expect(page).toHaveURL('http://127.0.0.1:3300/synthetic-studio' + service + '?date=2030-01-07');
  await expect(page.getByRole('heading', { name: 'Synthetic appointment', exact: true })).toBeVisible();
});

test('owner can replace a private link and the earlier link stops working', async ({ page, request }) => {
  const earlier = await request.post('http://127.0.0.1:3999/api/v1/bookings/initiate', { data: {} });
  const original = (await earlier.json()).management_token;
  await login(page, '/dashboard/bookings/' + id);
  await page.evaluate(() => Object.defineProperty(navigator, 'clipboard', {
    configurable: true, value: { writeText: value => { window.mockCopiedLink = value; return Promise.resolve(); } },
  }));
  await page.getByRole('button', { name: 'More', exact: true }).click();
  await page.getByRole('dialog',{name:'More booking actions'}).getByRole('button', { name: 'Make a new link', exact: true }).click();
  const check = page.getByRole('dialog',{name:'All old links for this booking will stop working. Continue?'});
  await expect(check).toBeVisible();
  await check.getByRole('button', { name: 'Continue', exact: true }).click();
  await expect(page.getByText('New link copied. Old links no longer work.', { exact: true })).toBeVisible();
  const replacement = await page.evaluate(() => window.mockCopiedLink);
  await page.goto('/manage/' + original);
  await expect(page.getByRole('heading', { name: 'Invalid or expired link', exact: true })).toBeVisible();
  await page.goto(replacement);
  await expect(page.getByRole('heading', { name: 'Manage your booking', exact: true })).toBeVisible();
});

const paymentCardSamples = [
    { name: 'pay-at-visit', data: { booking_status: 'CONFIRMED', advance_status: 'PAY_AT_VENUE' },
      text: ['₹100 to pay at the visit'] },
    { name: 'free', data: { booking_status: 'CONFIRMED', advance_status: 'PAY_AT_VENUE', total_amount: '0' },
      text: ['Free'], hide: ['Payment received (₹0)'] },
    { name: 'duplicate-reference', data: { payment_txn_ref: 'SYNTHETIC012', reference_used_before: true },
      text: ['Customer says they paid ₹25', 'Check your bank or UPI app before you accept this payment.',
        'This UPI reference was also used on another booking. Check carefully.',
        'UPI reference given by customer: SYNTHETIC012'],
      buttons: ['Payment received (₹25)', 'Payment not received', 'Customer does not want messages'] },
    { name: 'part-payment', data: { booking_status: 'CONFIRMED', advance_status: 'RECEIVED', amount_paid: '25' },
      text: ['₹25 received'], buttons: ['Remaining ₹75 received'] },
    { name: 'late-claim', data: { booking_status: 'CANCELLED', advance_status: 'CLAIMED', refund_due: true },
      text: ['Did this payment arrive? If yes, return it. If not, close this.'],
      buttons: ['Payment received (₹25). Booking stays closed, return the money', 'Money returned', 'Payment never arrived'] },
    { name: 'claim-agreed-rule', data: { booking_status: 'CANCELLED', advance_status: 'CLAIMED', refund_due: true, review_may_retain: true },
      text: ['Did this payment arrive? If yes, apply the rule the customer accepted. If not, close this.'],
      buttons: ['Payment received (₹25). Booking stays closed, apply the agreed cancellation rule'],
      hide: ['Keep the money (customer accepted this rule)'] },
    { name: 'refund-due', data: { booking_status: 'CANCELLED', advance_status: 'RECEIVED', amount_paid: '25', refund_due: true },
      text: ['Return ₹25 to the customer.'],
      buttons: ['Money returned'], hide: ['Keep the money (customer accepted this rule)'] },
    { name: 'claim-agreed-rule-verified', data: { booking_status: 'CANCELLED', advance_status: 'RECEIVED', amount_paid: '25', refund_due: true, can_retain: true },
      text: ['The cancellation rule the customer accepted applies.'],
      buttons: ['Money returned', 'Keep the money (customer accepted this rule)'] },
    { name: 'retained', data: { booking_status: 'CANCELLED', advance_status: 'RECEIVED', amount_paid: '25', refund_resolution: 'retained' },
      text: ['Money kept, as per the rule the customer accepted'] },
    { name: 'expired', data: { booking_status: 'EXPIRED', advance_status: 'NOT_RECEIVED' },
      text: ['Payment of ₹25 not received', 'Expired'],
      buttons: ['Payment received (₹25). Booking stays closed, return the money'] },
  ];
for (const sample of paymentCardSamples) {
  test('payment card wording for ' + sample.name, async ({ page }) => {
    await page.route('**/api/v1/merchants/me/bookings/' + id, async route => {
      const response = await route.fetch();
      await route.fulfill({ response, json: { ...await response.json(), ...sample.data } });
    });
    await login(page, '/dashboard/bookings/' + id);
    for (const message of sample.text) await expect(page.getByText(message, { exact: true })).toBeVisible();
    const secondary = new Set(['Customer does not want messages','Remaining ₹75 received','Money returned',
      'Payment never arrived','Keep the money (customer accepted this rule)']);
    for (const button of (sample.buttons ?? []).filter(value=>!secondary.has(value)))
      await expect(page.getByRole('button', { name: button, exact: true })).toBeVisible();
    await page.getByRole('button',{name:'More',exact:true}).click();
    const actions = page.getByRole('dialog',{name:'More booking actions'});
    for (const button of (sample.buttons ?? []).filter(value=>secondary.has(value)))
      await expect(actions.getByRole('button', { name: button, exact: true })).toBeVisible();
    for (const button of sample.hide ?? []) await expect(page.getByRole('button', { name: button, exact: true })).toHaveCount(0);
    if (sample.name === 'claim-agreed-rule-verified') {
      await expect(page.getByText('Return ₹25 to the customer.', { exact: true })).toHaveCount(0);
    }
    await expect(page.getByText(/receipt unverified|offline refund review|Payment needs owner verification/)).toHaveCount(0);
    if (sample.name === 'duplicate-reference') {
      await actions.getByRole('button', { name: 'Customer does not want messages', exact: true }).click();
      await expect(page.getByRole('dialog',{name:'Stop preparing WhatsApp messages for this client?'})).toBeVisible();
      await page.getByRole('dialog',{name:'Stop preparing WhatsApp messages for this client?'}).getByRole('button', { name: 'Go back', exact: true }).click();
    }
    await actions.getByRole('button',{name:'Close',exact:true}).click();
    await capture390(page, 'booking-card-' + sample.name);
  });
}

test('public policy screens describe direct payment and business messaging', async ({ page }) => {
  await page.goto('/privacy');
  await expect(page.getByRole('heading', { name: 'Privacy policy', exact: true })).toBeVisible();
  await expect(page.getByText(/Businesses contact their customers from their own WhatsApp number/)).toBeVisible();
  await capture390(page, 'privacy');
  await page.goto('/terms');
  await expect(page.getByRole('heading', { name: 'Terms of service', exact: true })).toBeVisible();
  await expect(page.getByText(/customers pay the business directly by UPI/)).toBeVisible();
  await capture390(page, 'terms');
  await page.goto('/refund-policy');
  await expect(page.getByRole('heading', { name: 'Refund & Cancellation', exact: true })).toBeVisible();
  await expect(page.getByText(/customers pay the business directly by UPI/)).toBeVisible();
  await capture390(page, 'refund-policy');
  await page.goto('/');
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
  await capture390(page, 'marketing-home');
});

test('both private views can move a legacy request inside a later time window', async ({ page, request }) => {
  const fixture = await request.post('http://127.0.0.1:3999/__legacy-request');
  expect(fixture.ok()).toBe(true);
  const { management_token: token } = await fixture.json();
  await page.goto('/manage/' + token);
  await page.getByRole('combobox', { name: 'Available time window', exact: true }).selectOption({ label: '2:00 PM–5:00 PM' });
  await fillTime(page, 'New start time', '15:15');
  await capture390(page, 'manage-request-split-hours');
  await page.getByRole('button', { name: 'Reschedule booking', exact: true }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Your booking has been rescheduled.' })).toBeVisible();
  await expect(page.getByText(/3:15 PM to 4:15 PM/)).toBeVisible();

  await login(page, '/dashboard/bookings/' + id);
  await page.getByRole('button', { name: 'Move', exact: true }).click();
  const form = page.getByRole('form', { name: 'Reschedule booking', exact: true });
  await form.getByRole('combobox', { name: 'Available time window', exact: true }).selectOption({ label: '2:00 PM–5:00 PM' });
  await fillTime(form, 'New start time', '16:15');
  await form.getByRole('checkbox', { name: 'The customer agreed to this new time.', exact: true }).check();
  await capture390(page, 'owner-request-split-hours');
  await form.getByRole('button', { name: 'Confirm reschedule', exact: true }).click();
  await expect(form).toHaveCount(0);
  await expect(page.getByText(/4:15 PM–5:15 PM/)).toBeVisible();
});
