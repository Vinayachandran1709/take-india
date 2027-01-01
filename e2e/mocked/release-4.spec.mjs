// Release 4: Instagram auto DM and the owner's own WhatsApp number, at 360, 390 and 1280 px.
import { test, expect } from '@playwright/test';
import { signIn } from './sign-in.mjs';

const DASH = 'http://127.0.0.1:3517';
const API = 'http://127.0.0.1:3999/api/v1';
const headers = { 'Access-Control-Allow-Origin': DASH, 'Access-Control-Allow-Credentials': 'true',
  'Access-Control-Allow-Headers': 'Content-Type, X-CSRF-Token', 'Access-Control-Allow-Methods': 'GET, POST, PUT, PATCH, DELETE, OPTIONS' };
const answer = (page, url, reply) => page.route(url, async route => {
  if (route.request().method() === 'OPTIONS') return route.fulfill({ status: 204, headers });
  const value = typeof reply === 'function' ? await reply(route.request()) : reply;
  if (value === undefined) return route.fallback();
  const [body, status = 200] = Array.isArray(value) && value.reply ? value : [value];
  return route.fulfill({ status, headers, contentType: 'application/json', body: JSON.stringify(body) });
});
const fail = (code, message, status) => Object.assign([{ error: { code, message } }, status], { reply: true });
async function changeOwner(page, change) {
  await page.route(API + '/auth/me', async route => {
    const response = await route.fetch();
    return response.ok() ? route.fulfill({ response, json: { ...await response.json(), ...change } }) : route.fulfill({ response });
  });
}
// Each project is one device. The phone project also runs the narrow phone.
const widths = page => page.viewportSize().width < 1024 ? [360, 390] : [1280];
async function fits(page) {
  for (const width of widths(page)) {
    await page.setViewportSize({ width, height: 800 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), `${width} px`).toBeLessThanOrEqual(0);
  }
}
const IG = API + '/merchants/me/instagram';
const empty = { status: 'NOT_CONNECTED', username: null, store_url: 'https://typein.co/glow', most: 20, auto_dms: [],
  services: [{ id: '00000000-0000-4000-8000-000000000001', title: 'Hair spa' }] };
const PIXEL = 'data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7';

test('Instagram is hidden from a business that may not use it', async ({ page, request }) => {
  await signIn(page, request);
  await page.goto(DASH + '/dashboard/more');
  await expect(page.getByRole('link', { name: 'Settings' }).first()).toBeVisible();
  await expect(page.getByRole('link', { name: 'Instagram auto DM' })).toHaveCount(0);
  await page.goto(DASH + '/dashboard/instagram');
  await expect(page).toHaveURL(DASH + '/dashboard');
});

test('Instagram: connect, first auto DM, switch, edit, delete and disconnect', async ({ page, request }) => {
  await signIn(page, request);
  await changeOwner(page, { instagram_dm_allowed: true });
  let state = structuredClone(empty);
  const saves = [], connects = [];
  await answer(page, IG, call => {
    if (call.method() === 'DELETE') state = { ...state, status: 'NOT_CONNECTED', username: null };
    return state;
  });
  await answer(page, IG + '/login', { url: DASH + '/dashboard/instagram?code=synthetic-code&state=synthetic-state#_' });
  await answer(page, IG + '/connect', call => {
    connects.push(call.postDataJSON());
    state = { ...state, status: 'CONNECTED', username: 'glow.studio' };
    return state;
  });
  await answer(page, IG + '/media', [
    { id: '500', url: 'https://www.instagram.com/p/a/', picture: PIXEL, at: '2030-01-05T10:00:00+0000' },
    { id: '501', url: 'https://www.instagram.com/reel/b/', picture: null, at: '2030-01-04T10:00:00+0000' }]);
  await answer(page, IG + '/auto-dms/*', call => {
    const id = call.url().split('/').at(-1), method = call.method();
    if (method === 'DELETE') state = { ...state, auto_dms: state.auto_dms.filter(item => item.id !== id) };
    else {
      const body = call.postDataJSON();
      saves.push(body);
      const old = state.auto_dms.find(item => item.id === id);
      state = { ...state, auto_dms: [{ sent_count: 12, ...old, id, ...body }, ...state.auto_dms.filter(item => item !== old)] };
    }
    return state;
  });

  await page.goto(DASH + '/dashboard/more');
  await page.getByRole('link', { name: 'Instagram auto DM' }).click();
  await expect(page.getByRole('heading', { name: 'Instagram auto DM', level: 1 })).toBeVisible();
  await expect(page.getByText('You need a professional Instagram account.')).toBeVisible();
  await expect(page.getByText('Log in with Instagram or Facebook, and choose only the Instagram account of this business.')).toBeVisible();
  await expect(page.getByRole('button', { name: 'New auto DM' })).toHaveCount(0);
  await fits(page);
  await page.getByRole('button', { name: 'Connect Instagram' }).click();
  await expect(page.getByRole('heading', { name: 'Connected as @glow.studio' })).toBeVisible();
  await expect(page).toHaveURL(DASH + '/dashboard/instagram');
  expect(connects).toEqual([{ code: 'synthetic-code', state: 'synthetic-state' }]);
  await expect(page.getByText('Comment BOOK on your post from another account to test.')).toBeVisible();
  await expect(page.getByText('switch on “Allow access to messages”')).toBeVisible();

  // The form is filled in already, so the owner can save at once.
  await page.getByRole('button', { name: 'New auto DM' }).click();
  const form = page.getByRole('dialog', { name: 'New auto DM' });
  await expect(form.getByLabel('All posts and Reels')).toBeChecked();
  await expect(form.getByLabel('Word', { exact: true })).toHaveValue('BOOK');
  await fits(page);
  await form.getByRole('button', { name: 'Save' }).click();
  await expect(form).toHaveCount(0);
  expect(saves[0]).toEqual({ media_id: null, media_url: null, any_comment: false, words: ['BOOK'], service_id: null,
    dm_text: 'Hi! Thanks for your comment. You can see our times and book here: {link}', reply_text: 'Sent you a DM 😊 Please check Message requests too', is_active: true });
  await expect(page.getByText('DMs sent: 12')).toBeVisible();
  await fits(page);

  await page.getByRole('switch').click();
  await expect(page.getByRole('switch')).not.toBeChecked();
  expect(saves[1]).toEqual({ is_active: false });

  await page.getByRole('button', { name: 'Edit' }).click();
  const edit = page.getByRole('dialog', { name: 'Edit auto DM' });
  await edit.getByLabel('One post').check();
  await edit.getByRole('button', { name: 'Save' }).click();
  await expect(edit.getByRole('alert')).toHaveText('Choose a post.');
  await edit.getByRole('button', { name: /^Post 1,/ }).click();
  await fits(page);
  await edit.getByLabel('Word', { exact: true }).fill('a, b, c, d, e, f');
  await edit.getByRole('button', { name: 'Save' }).click();
  await expect(edit.getByRole('alert')).toHaveText('Add 1 to 5 words, with a comma between them.');
  await edit.getByLabel('Any comment').check();
  await edit.getByRole('combobox').selectOption({ label: 'Hair spa' });
  await edit.getByLabel('Also reply under the comment').uncheck();
  await edit.getByRole('button', { name: 'Save' }).click();
  await expect(edit).toHaveCount(0);
  expect(saves[2]).toMatchObject({ media_id: '500', any_comment: true, words: [], reply_text: null, is_active: false,
    service_id: empty.services[0].id });
  await expect(page.getByRole('heading', { name: 'Any comment' })).toBeVisible();

  await page.getByRole('button', { name: 'Delete' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Delete' }).click();
  await expect(page.getByText('Nothing here yet.')).toBeVisible();
  await page.getByRole('button', { name: 'Disconnect' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Disconnect' }).click();
  await expect(page.getByRole('button', { name: 'Connect Instagram' })).toBeVisible();
});

test('Instagram: cancelled login, no shared account and an ended connection', async ({ page, request }) => {
  await signIn(page, request);
  await changeOwner(page, { instagram_dm_allowed: true });
  let state = empty;
  await answer(page, IG, () => state);
  await answer(page, IG + '/connect', fail('INSTAGRAM_NONE', 'No Instagram account was shared with typein.', 409));
  await page.goto(DASH + '/dashboard/instagram?error=access_denied&error_reason=user_denied&state=x');
  await expect(page.getByRole('main').getByRole('alert')).toHaveText('Instagram was not connected. You can try again.');
  await expect(page.getByRole('main').getByRole('link', { name: 'Help, opens WhatsApp' })).toBeVisible();
  await expect(page).toHaveURL(DASH + '/dashboard/instagram');
  await page.goto(DASH + '/dashboard/instagram?code=c&state=s');
  await expect(page.getByRole('main').getByRole('alert')).toContainText('Switch to professional account');
  await expect(page.getByRole('main').getByRole('alert')).toContainText('It is free.');
  await fits(page);
  state = { ...empty, status: 'RECONNECT', username: 'glow' };
  await page.goto(DASH + '/dashboard/instagram');
  await expect(page.getByRole('heading', { name: 'Connect Instagram again' })).toBeVisible();
  await expect(page.getByText('No DMs are sent until you connect again.')).toBeVisible();
  await fits(page);
});

// ---- The owner's own WhatsApp number ----
const WA = API + '/merchants/me/whatsapp';
const SIGNUP = { app_id: '222', config_id: '333', version: 'v27.0' };
const connection = (status, more = {}) => ({ status, phone: status === 'NOT_CONNECTED' ? null : '+91 90000 00001',
  needs_payment: false, payment_url: 'https://business.facebook.com/latest/billing_hub/', problem: false, signup: SIGNUP, ...more });
/** Meta's script without Meta. `answer` is what its window gives back. */
async function fakeFacebook(page, answer) {
  await page.route('https://connect.facebook.net/**', route => route.fulfill({ contentType: 'text/javascript', body: `
    window.FB = { init: options => { window.fbInit = options; }, login: (done, options) => {
      window.fbLogin = options;
      const say = (origin, data) => window.dispatchEvent(new MessageEvent('message', { origin, data: JSON.stringify(data) }));
      const answer = ${JSON.stringify(answer)};
      say('https://facebook.com.evil.example', { type: 'WA_EMBEDDED_SIGNUP', event: 'FINISH', data: { waba_id: '666' } });
      if (answer.account) say('https://www.facebook.com', { type: 'WA_EMBEDDED_SIGNUP',
        event: 'FINISH_WHATSAPP_BUSINESS_APP_ONBOARDING', data: { waba_id: answer.account, phone_number_id: '8001' } });
      if (answer.says) say('https://www.facebook.com', { type: 'WA_EMBEDDED_SIGNUP', ...answer.says });
      done({ authResponse: answer.code ? { code: answer.code } : null });
    } };` }));
}

test('WhatsApp: hidden from a business that may not use it', async ({ page, request }) => {
  await signIn(page, request);
  await page.goto(DASH + '/dashboard/settings');
  await expect(page.getByRole('heading', { name: 'Weekly operating hours' })).toBeVisible();
  await expect(page.getByText('Connect your WhatsApp')).toHaveCount(0);
  await page.goto(DASH + '/dashboard');
  await expect(page.getByRole('heading', { name: 'Today' })).toBeVisible();
  await expect(page.getByText('Connect your WhatsApp')).toHaveCount(0);
});

test('WhatsApp: Today card, connect, almost ready, payment, ready and disconnect', async ({ page, request }) => {
  await signIn(page, request);
  await changeOwner(page, { customer_messages_allowed: true });
  await fakeFacebook(page, { code: 'synthetic-code', account: '7001' });
  let state = connection('NOT_CONNECTED');
  const connects = [];
  await answer(page, WA, call => {
    if (call.method() === 'DELETE') state = connection('NOT_CONNECTED');
    return state;
  });
  await answer(page, WA + '/connect', call => {
    connects.push(call.postDataJSON());
    state = connection('CONNECTING');
    return state;
  });
  await page.goto(DASH + '/dashboard');
  await expect(page.getByRole('heading', { name: 'Connect your WhatsApp' })).toBeVisible();
  await fits(page);
  await page.getByRole('link', { name: 'Connect', exact: true }).click();
  const box = page.locator('#whatsapp');
  await expect(box.getByRole('listitem')).toHaveText([
    'Use WhatsApp Business app on your phone', 'Log in with Facebook', 'Scan the code']);
  await expect(box.getByText('WhatsApp also sends us your recent chats and contacts. We throw them away at once and never save them.',
    { exact: true })).toBeVisible();
  await fits(page);
  await box.getByRole('button', { name: 'Connect my WhatsApp' }).click();
  await expect(box.getByRole('listitem').filter({ hasText: 'Connecting' })).toHaveAttribute('aria-current', 'step');
  expect(connects).toEqual([{ code: 'synthetic-code', account_id: '7001', phone_number_id: '8001' }]);
  expect(await page.evaluate(() => [window.fbInit.appId, window.fbLogin.config_id, window.fbLogin.extras.featureType]))
    .toEqual(['222', '333', 'whatsapp_business_app_onboarding']);
  await fits(page);

  state = connection('ALMOST_READY', { needs_payment: true });
  await page.reload();
  await expect(box.getByRole('listitem').filter({ hasText: 'Almost ready' })).toHaveAttribute('aria-current', 'step');
  await expect(box.getByRole('link', { name: 'Add payment method' })).toHaveAttribute('href', state.payment_url);
  await fits(page);
  state = connection('ALMOST_READY', { problem: true });
  await page.reload();
  await expect(box.getByRole('alert')).toContainText('has not accepted everything yet');
  await expect(box.getByRole('link', { name: 'Help, opens WhatsApp' })).toBeVisible();
  state = connection('READY');
  await page.reload();
  await expect(box.getByRole('listitem').filter({ hasText: /^Ready$/ })).toHaveAttribute('aria-current', 'step');
  await expect(box.getByRole('alert')).toHaveCount(0);
  await fits(page);
  await box.getByRole('button', { name: 'Disconnect' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Disconnect' }).click();
  await expect(box.getByRole('button', { name: 'Connect my WhatsApp' })).toBeVisible();

  // The card stays away after Close, but a lost connection is always shown.
  await page.goto(DASH + '/dashboard');
  const card = page.getByRole('region', { name: 'Connect your WhatsApp' });
  await card.getByRole('button', { name: 'Close' }).click();
  await expect(card).toHaveCount(0);
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Today' })).toBeVisible();
  await expect(page.getByText('Connect your WhatsApp')).toHaveCount(0);
  state = connection('RECONNECT');
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Connect your WhatsApp again' })).toBeVisible();
  await fits(page);
});

test('WhatsApp: a closed window and a refused number give one sentence and Help', async ({ page, request }) => {
  await signIn(page, request);
  await changeOwner(page, { customer_messages_allowed: true });
  await fakeFacebook(page, {});
  await answer(page, WA, connection('NOT_CONNECTED'));
  await answer(page, WA + '/connect', fail('WHATSAPP_IN_USE', 'This number is connected to another typein business.', 409));
  await page.goto(DASH + '/dashboard/settings#whatsapp');
  const box = page.locator('#whatsapp');
  await box.getByRole('button', { name: 'Connect my WhatsApp' }).click();
  await expect(box.getByRole('alert')).toHaveText('WhatsApp was not connected. You can try again.');
  await expect(box.getByRole('link', { name: 'Help, opens WhatsApp' })).toBeVisible();
  await page.unroute('https://connect.facebook.net/**');
  await fakeFacebook(page, { code: 'synthetic-code', account: '7001' });
  await page.reload();
  await box.getByRole('button', { name: 'Connect my WhatsApp' }).click();
  await expect(box.getByRole('alert')).toHaveText('This number is connected to another typein business.');
  await fits(page);
});

test('WhatsApp: a number that is too new gets a clear message', async ({ page, request }) => {
  await signIn(page, request);
  await changeOwner(page, { customer_messages_allowed: true });
  await answer(page, WA, connection('NOT_CONNECTED'));
  const tooNew = 'WhatsApp says this number is too new. Use it in the WhatsApp Business app for some days, then try again.';
  const maybe = 'WhatsApp was not connected. If Facebook said that your number is not eligible, it may be too new. '
    + 'Use it in the WhatsApp Business app for some days, then try again.';
  const box = page.locator('#whatsapp');
  for (const [says, words] of [
    [{ event: 'ERROR', data: { error_code: 3441045, error_message: 'private words' } }, tooNew],
    [{ event: 'ERROR', data: { error_code: '3441077', error_message: 'private words' } }, tooNew],
    [{ event: 'CANCEL', data: { current_step: 'WHATSAPP_BUSINESS_APP_ONBOARDING_PHONE_CREATION' } }, maybe],
    [{ event: 'CANCEL', data: { current_step: 'ASSET_SELECTION' } }, 'WhatsApp was not connected. You can try again.'],
  ]) {
    await page.unroute('https://connect.facebook.net/**');
    await fakeFacebook(page, { says });
    await page.goto(DASH + '/dashboard/settings#whatsapp');
    await page.reload();
    await box.getByRole('button', { name: 'Connect my WhatsApp' }).click();
    await expect(box.getByRole('alert')).toHaveText(words);
    await expect(box.getByRole('link', { name: 'Help, opens WhatsApp' })).toBeVisible();
    await fits(page);
  }
});

test('WhatsApp: one small line on the booking page', async ({ page, request }) => {
  await signIn(page, request);
  let status = 'DELIVERED';
  await page.route(API + '/merchants/me/bookings/*', async route => {
    const response = await route.fetch();
    if (!response.ok() || route.request().method() !== 'GET') return route.fulfill({ response });
    return route.fulfill({ response, json: { ...await response.json(),
      auto_message: status && { kind: 'CONFIRMED', status, at: '2030-01-07T04:30:00Z' } } });
  });
  for (const [value, words] of [['DELIVERED', 'delivered'], ['NOT_SENT', 'not sent']]) {
    status = value;
    await page.goto(DASH + '/dashboard/bookings/00000000-0000-4000-8000-000000000004');
    await expect(page.getByText('WhatsApp message: ' + words, { exact: true })).toBeVisible();
    await fits(page);
  }
  status = null;
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Booking', exact: true })).toBeVisible();
  await expect(page.getByText('WhatsApp message:')).toHaveCount(0);
});

test('The button of a WhatsApp message opens the right page and nothing else', async ({ request }) => {
  const token = 'A'.repeat(43);
  for (const [code, target] of [['b-' + token, '/manage/' + token], ['p-' + token, '/plan/' + token],
    ['s-synthetic-studio', '/synthetic-studio'], ['b-short', '/'], ['s-%2F%2Fevil.example', '/'], ['x', '/']]) {
    const response = await request.get('/m/' + code, { maxRedirects: 0 });
    expect(response.status()).toBe(307);
    expect(response.headers().location).toBe(target);
    expect(response.headers()['cache-control']).toBe('no-store');
    expect(response.headers()['referrer-policy']).toBe('no-referrer');
  }
});
