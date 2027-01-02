// Release 3, sections 4 to 6: Help, Billing, staff hours, clients, plans and payment names.
import { test, expect } from '@playwright/test';
import { signIn } from './sign-in.mjs';

const DASH = 'http://127.0.0.1:3517';
const API = 'http://127.0.0.1:3999/api/v1';
const ID = '00000000-0000-4000-8000-000000000071';
const headers = { 'Access-Control-Allow-Origin': DASH, 'Access-Control-Allow-Credentials': 'true',
  'Access-Control-Allow-Headers': 'Content-Type, X-CSRF-Token', 'Access-Control-Allow-Methods': 'GET, POST, PATCH, DELETE, OPTIONS' };
const answer = (page, url, reply) => page.route(url, async route => {
  if (route.request().method() === 'OPTIONS') return route.fulfill({ status: 204, headers });
  const value = typeof reply === 'function' ? await reply(route.request()) : reply;
  if (value === undefined) return route.fallback();
  const [body, status = 200] = Array.isArray(value) && value.reply ? value : [value];
  return route.fulfill({ status, headers, contentType: 'application/json', body: JSON.stringify(body) });
});
const fail = (code, message, status, details) => Object.assign([{ error: { code, message, details } }, status], { reply: true });

async function helpText(page) {
  const buttons = page.getByRole('link', { name: 'Help, opens WhatsApp', exact: true }).filter({ visible: true });
  await expect(buttons.first()).toBeVisible();
  const box = await buttons.first().boundingBox();
  expect(box.width).toBeGreaterThanOrEqual(44); expect(box.height).toBeGreaterThanOrEqual(44);
  expect(box.x + box.width).toBeLessThanOrEqual(page.viewportSize().width);
  const url = new URL(await buttons.first().getAttribute('href'));
  expect(url.origin + url.pathname).toBe('https://wa.me/918610958827');
  expect([...url.searchParams.keys()]).toEqual(['text']);
  return url.searchParams.get('text');
}
const billing = changes => ({ effective_status: 'trialing', trial_ends_at: '2030-01-15T00:00:00Z', days_left: 7,
  current_period_end: null, grace_ends_at: null, cancel_at_period_end: false, has_subscription: false,
  locked: false, authorization_confirmed: false, processing: false, ...changes });
async function changeOwner(page, change) {
  await page.route(API + '/auth/me', async route => {
    const response = await route.fetch();
    const body = await response.json();
    return response.ok() ? route.fulfill({ response, json: change(body) }) : route.fulfill({ response });
  });
}

test('Help on signed-out pages names the page and no business', async ({ page, request }) => {
  await request.post('http://127.0.0.1:3999/__reset');
  for (const [path, name] of [['/login', 'Sign in'], ['/signup', 'Create account'], ['/forgot-password', 'Forgot password'],
    ['/reset-password#token=synthetic-private-token', 'New password'], ['/verify-email#token=synthetic-private-token', 'Confirm email']]) {
    await page.goto(DASH + path);
    expect(await helpText(page)).toBe(`Hi, I need help with typein. Page: ${name}.`);
  }
});

test('Help is on every setup step', async ({ page, request }) => {
  await signIn(page, request);
  let step = 'profile';
  await changeOwner(page, owner => ({ ...owner, onboarding_status: step }));
  await answer(page, API + '/onboarding', async () => ({ first_service: null, merchant:
    { ...(await (await page.request.get(API + '/auth/me')).json()), onboarding_status: step } }));
  for (const [value, name] of [['profile', 'your business'], ['service', 'first service'], ['policy', 'booking changes']]) {
    step = value;
    await page.goto(DASH + '/onboarding');
    await expect(page.getByRole('heading', { level: 1 })).toContainText(/Step \d of 4/);
    expect(await helpText(page)).toContain(`Page: Set up, ${name}.`);
  }
});

test('Help in the app sits in the frame, names the business and hides ids', async ({ page, request }) => {
  await signIn(page, request);
  const owner = await (await page.request.get(API + '/auth/me')).json();
  await answer(page, API + '/billing', { summary: billing(), payments: [] });
  for (const [path, name] of [['', 'Today'], ['/billing', 'Billing'], ['/clients/' + ID, 'Client'], ['/plans/' + ID, 'Plan'], ['/more', 'More']]) {
    await page.goto(DASH + '/dashboard' + path);
    expect(await helpText(page)).toBe(`Hi, I need help with typein. Business: ${owner.business_name}. Page: ${name}.`);
  }
  const mobile = page.viewportSize().width < 1024;
  const frame = mobile ? page.getByRole('banner') : page.getByRole('complementary').first();
  const help = frame.getByRole('link', { name: 'Help, opens WhatsApp' });
  await expect(help).toBeVisible();
  await expect(help).toHaveCSS('position', 'static');
});

test('Help is on the locked page and the error page', async ({ page, request }) => {
  await signIn(page, request);
  let locked = true;
  await changeOwner(page, owner => locked ? { ...owner, billing: billing({ effective_status: 'expired', locked: true }) } : owner);
  await page.goto(DASH + '/dashboard/clients');
  await expect(page.getByRole('heading', { name: 'Your account needs a subscription' })).toBeVisible();
  expect(await helpText(page)).toContain('Page: Account locked.');
  locked = false;
  await answer(page, API + '/merchants/me/clients?*', { total: 1, items: null });
  await page.goto(DASH + '/dashboard/clients');
  await expect(page.getByRole('heading', { name: 'This page did not open' })).toBeVisible();
  await expect(page.getByText(/TypeError|Cannot read|Unexpected Application/)).toHaveCount(0);
  expect(await helpText(page)).toMatch(/Business: .+\. Page: Error page\.$/);
});

test('Billing never shows a technical error when checkout cannot open', async ({ page, request }) => {
  await signIn(page, request);
  await answer(page, API + '/billing', { summary: billing(), payments: [] });
  let reply = fail('BILLING_UNAVAILABLE', 'Billing provider returned an invalid response', 503);
  await answer(page, API + '/billing/subscribe', () => reply);
  await page.route('https://checkout.razorpay.com/**', route => route.abort());
  await page.goto(DASH + '/dashboard/billing');
  const alert = page.getByRole('main').getByRole('alert');
  for (const next of [reply, { subscription_id: 'sub_test', key_id: 'rzp_test_x', amount_paise: 199900 }]) {
    reply = next;
    await page.getByRole('button', { name: 'Subscribe', exact: true }).click();
    await expect(alert).toHaveText('Online payment is not available now. Message us and we will help.');
    await expect(page.getByRole('main').getByRole('link', { name: 'Help, opens WhatsApp' })).toBeVisible();
  }
  reply = fail('BILLING_PERIOD_ACTIVE', 'Your paid period is still active; subscribe after it ends', 409);
  await page.getByRole('button', { name: 'Subscribe', exact: true }).click();
  await expect(alert).toHaveText('Your paid period is still active; subscribe after it ends');
});

test('Billing explains access that typein keeps open', async ({ page, request }) => {
  await signIn(page, request);
  await answer(page, API + '/billing', { payments: [], summary: billing({ effective_status: 'past_due',
    grace_ends_at: '2030-01-02T00:00:00Z', manual_access_until: '2030-02-15' }) });
  await page.goto(DASH + '/dashboard/billing');
  await expect(page.getByText('typein keeps your account open until 15 Feb 2030.')).toBeVisible();
  await expect(page.getByText(/Your payment needs attention/)).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Subscribe', exact: true })).toBeVisible();
});

test('Billing says that the first payment is on its way after the trial', async ({ page, request }) => {
  await signIn(page, request);
  await answer(page, API + '/billing', { payments: [], summary: billing({ effective_status: 'payment_pending', days_left: 0,
    has_subscription: true, authorization_confirmed: true, grace_ends_at: '2030-01-18T00:00:00Z' }) });
  await page.goto(DASH + '/dashboard/billing');
  await expect(page.getByText('Your free trial has ended. Razorpay will take your first payment. You do not need to pay again. You can use typein until 18 Jan 2030 while we wait for it.')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Subscribe', exact: true })).toHaveCount(0);
  await page.getByRole('button', { name: 'Cancel subscription', exact: true }).click();
  await expect(page.getByText('Cancel now? Your free trial has ended, so your account will be locked.')).toBeVisible();
});

test('Billing hides Subscribe when hand-given access does not need it', async ({ page, request }) => {
  await signIn(page, request);
  await answer(page, API + '/billing', { payments: [], summary: billing({ has_subscription: true,
    authorization_confirmed: true, manual_access_until: '2030-02-15' }) });
  await page.goto(DASH + '/dashboard/billing');
  await expect(page.getByText(/Subscription authorization received/)).toBeVisible();
  await expect(page.getByRole('button', { name: 'Subscribe', exact: true })).toHaveCount(0);
});

test('After paying, no message asks the owner to pay or try again', async ({ page, request, context }) => {
  await signIn(page, request);
  await answer(page, API + '/billing', { summary: billing(), payments: [] });
  await answer(page, API + '/billing/subscribe', { subscription_id: 'sub_test', key_id: 'rzp_test_x', amount_paise: 199900 });
  await page.route('https://checkout.razorpay.com/**', route => route.fulfill({ contentType: 'text/javascript',
    body: 'window.Razorpay = class { constructor(options) { window.paid = options.handler; } open() {} };' }));
  await answer(page, API + '/billing/confirm', fail('BILLING_CONFIRMATION_INVALID', 'Subscription confirmation is invalid', 400));
  await page.goto(DASH + '/dashboard/billing');
  const pay = page.getByRole('button', { name: 'Subscribe', exact: true });
  const alert = page.getByRole('main').getByRole('alert');
  for (const offline of [false, true]) {
    await pay.click();
    await expect(pay).toBeEnabled();
    await context.setOffline(offline);
    await page.evaluate(() => window.paid({}));
    await expect(alert).toHaveText('We could not check your payment yet. Do not pay again. Message us and we will help.', { timeout: 15_000 });
  }
  await context.setOffline(false);
});

for (const [name, before, after, text] of [
  ['during the trial', {}, { has_subscription: true, authorization_confirmed: true }, /Subscription authorization received/],
  ['after the trial', { effective_status: 'expired', locked: true, days_left: 0 }, { effective_status: 'active', has_subscription: true, authorization_confirmed: true, current_period_end: '2030-02-01T00:00:00Z' }, 'Current period ends'],
]) {
  test(`Paying ${name} shows the real result when Razorpay's confirmation is refused`, async ({ page, request }) => {
    await signIn(page, request);
    let refused = false, looks = 0;
    // Razorpay's webhook reaches typein a little later than the refused confirmation.
    await answer(page, API + '/billing', () => ({ payments: [], summary: billing(refused && ++looks > 1 ? after : before) }));
    await answer(page, API + '/billing/subscribe', { subscription_id: 'sub_test', key_id: 'rzp_test_x', amount_paise: 199900 });
    await page.route('https://checkout.razorpay.com/**', route => route.fulfill({ contentType: 'text/javascript',
      body: 'window.Razorpay = class { constructor(options) { window.paid = options.handler; } open() {} };' }));
    await answer(page, API + '/billing/confirm', () => {
      refused = true;
      return fail('BILLING_CONFIRMATION_INVALID', 'Subscription confirmation is invalid', 400);
    });
    await page.goto(DASH + '/dashboard/billing');
    const main = page.getByRole('main');
    await main.getByRole('button', { name: 'Subscribe', exact: true }).click();
    await page.waitForFunction(() => window.paid);
    await page.evaluate(() => window.paid({}));
    await expect(main.getByText(text)).toBeVisible({ timeout: 15_000 });
    await expect(main.getByText(/could not check your payment/)).toHaveCount(0);
    await expect(main.getByRole('button', { name: 'Subscribe', exact: true })).toHaveCount(0);
  });
}

test('More has Staff hours for a business without classes', async ({ page, request }) => {
  await signIn(page, request);
  let staff = [];
  await answer(page, API + '/services', []);
  await answer(page, API + '/staff', () => staff);
  await page.goto(DASH + '/dashboard/more');
  await expect(page.getByRole('main').getByRole('link', { name: 'Settings', exact: true })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Staff hours', exact: true })).toHaveCount(0);
  staff = [{ id: ID, name: 'Asha', is_active: true, created_at: '2030-01-01T00:00:00Z', weekly_hours: {} }];
  await page.reload();
  await page.getByRole('link', { name: 'Staff hours', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Staff hours', level: 1 })).toBeVisible();
  await expect(page.getByText('Asha · weekly availability')).toBeVisible();
});

test('Add client saves without a booking and Give a plan opens on the client page', async ({ page, request }) => {
  await signIn(page, request);
  const sent = [];
  let reply = fail('PHONE_EXISTS', 'This number is already saved for Mira Rao.', 409, { id: ID, name: 'Mira Rao' });
  await answer(page, API + '/merchants/me/clients', request => {
    if (request.method() !== 'POST') return undefined;
    sent.push(request.postDataJSON());
    return reply;
  });
  await answer(page, API + `/merchants/me/clients/${ID}*`, { id: ID, name: 'Asha Rao', phone: '+919000000001', notes_allowed: true,
    people: [{ id: ID, name: 'Asha Rao', active: true }, { id: ID.replace('71', '72'), name: 'Kiran', active: true }],
    message_allowed: true, offers_allowed: false, permission_since: '2030-01-01T00:00:00Z', offers_since: null, stopped_at: null,
    next_visit: null, past_count: 0, plans: [], upcoming: [], past: [], money: [] });
  await answer(page, API + '/merchants/me/plan-offers', [{ id: ID, name: 'Monthly', kind: 'SESSIONS', price: '100', is_active: true, services: [] }]);
  await page.goto(DASH + '/dashboard/clients');
  await page.getByRole('button', { name: 'Add client', exact: true }).click();
  const sheet = page.getByRole('dialog', { name: 'Add client' });
  await sheet.getByLabel('Name', { exact: true }).fill('Asha Rao');
  await sheet.getByLabel('Phone', { exact: true }).fill('9000000001');
  await sheet.getByRole('button', { name: 'Add another person' }).click();
  await sheet.getByLabel('Another person').fill('Kiran');
  await sheet.getByLabel(/The client agreed/).check();
  await sheet.getByRole('button', { name: 'Save client' }).click();
  await expect(sheet.getByRole('alert')).toContainText('This number is already saved for Mira Rao.');
  await expect(sheet.getByRole('link', { name: 'Open Mira Rao' })).toHaveAttribute('href', '/dashboard/clients/' + ID);
  reply = { id: ID };
  await sheet.getByRole('button', { name: 'Save client' }).click();
  await expect(page).toHaveURL(DASH + '/dashboard/clients/' + ID);
  expect(sent[1]).toEqual({ id: sent[0].id, name: 'Asha Rao', phone: '9000000001', people: ['Asha Rao', 'Kiran'], permission: true });

  await page.getByRole('button', { name: 'Give a plan', exact: true }).click();
  await page.getByRole('dialog', { name: 'Who is the plan for?' }).getByRole('button', { name: 'Kiran', exact: true }).click();
  const plan = page.getByRole('dialog', { name: 'Give a plan to Kiran' });
  await plan.getByRole('combobox', { name: /^Plan/ }).selectOption({ label: 'Monthly' });
  await plan.getByLabel('Payment received').check();
  await expect(plan.getByLabel('Method').locator('option')).toHaveText(['UPI', 'Cash', 'Card', 'Other']);
});

test('Plans shows every plan in parts and searches', async ({ page, request }) => {
  await signIn(page, request);
  const all = Array.from({ length: 53 }, (_, index) => ({ id: ID.slice(0, -2) + String(index).padStart(2, '0'),
    person: `Student ${index}`, name: 'Monthly', status: 'ACTIVE', price: '100.00', paid_till: null }));
  await answer(page, API + '/merchants/me/plan-offers', []);
  await answer(page, API + '/merchants/me/plans?*', request => {
    const query = new URL(request.url()).searchParams;
    const offset = Number(query.get('offset'));
    return all.filter(plan => plan.person.includes(query.get('search'))).slice(offset, offset + 50);
  });
  await page.goto(DASH + '/dashboard/plans');
  const rows = page.getByRole('main').getByRole('link', { name: /^Student/ });
  await expect(rows).toHaveCount(50);
  await page.getByRole('button', { name: 'Show more plans' }).click();
  await expect(rows).toHaveCount(53);
  await expect(page.getByRole('button', { name: 'Show more plans' })).toHaveCount(0);
  await page.getByLabel('Name, phone or plan').fill('Student 52');
  await page.getByRole('button', { name: 'Search', exact: true }).click();
  await expect(rows).toHaveText(['Student 52 · Monthly · Active']);
  await page.getByLabel('Name, phone or plan').fill('nobody');
  await page.getByRole('button', { name: 'Search', exact: true }).click();
  await expect(page.getByText('No plans match your search.')).toBeVisible();
});

test('payment names are UPI, Cash, Card and Other on a plan', async ({ page, request }) => {
  await signIn(page, request);
  await answer(page, API + '/merchants/me/plans/' + ID, { id: ID, person: 'Asha', name: 'Monthly', status: 'ACTIVE', kind: 'MONTHLY',
    price: '100.00', bookings: [], entries: ['UPI', 'CASH', 'CARD', 'OTHER'].map((method, index) => ({ id: String(index), amount: '10.00',
      method, received_on: '2030-01-01', can_void: false })) });
  await page.goto(DASH + '/dashboard/plans/' + ID);
  for (const name of ['UPI', 'Cash', 'Card', 'Other']) await expect(page.getByText(new RegExp(`· ${name}$`))).toBeVisible();
  await page.getByRole('button', { name: 'Payment received', exact: true }).click();
  await expect(page.getByLabel('Method').locator('option')).toHaveText(['UPI', 'Cash', 'Card', 'Other']);
});

test('Today shows the day of every payment to check', async ({ page, request }) => {
  await signIn(page, request);
  const card = (id, day, at) => ({ kind: 'payment', id, name: 'Same Customer', description: 'Synthetic appointment',
    amount: '500.00', day, at });
  await page.route(API + '/merchants/me/today*', async route => {
    if (route.request().method() === 'OPTIONS') return route.fallback();
    const response = await route.fetch();
    const attention = [card(ID, '2030-01-09', '12:00:00'), card(ID.replace('71', '72'), '2030-01-10', '12:00:00')];
    return route.fulfill({ response, json: { ...await response.json(), attention, attention_count: 2 } });
  });
  await page.goto(DASH + '/dashboard');
  const needs = page.getByRole('region', { name: 'Needs you' });
  await expect(needs.getByText('Synthetic appointment · Wed, 9 Jan, 12:00 PM', { exact: true })).toBeVisible();
  await expect(needs.getByText('Synthetic appointment · Thu, 10 Jan, 12:00 PM', { exact: true })).toBeVisible();
});
