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
  await expect(page.getByRole('button', { name: 'New auto DM' })).toHaveCount(0);
  await fits(page);
  await page.getByRole('button', { name: 'Connect Instagram' }).click();
  await expect(page.getByRole('heading', { name: 'Connected as @glow.studio' })).toBeVisible();
  await expect(page).toHaveURL(DASH + '/dashboard/instagram');
  expect(connects).toEqual([{ code: 'synthetic-code', state: 'synthetic-state' }]);
  await expect(page.getByText('Comment BOOK on your post from another account to test.')).toBeVisible();

  // The form is filled in already, so the owner can save at once.
  await page.getByRole('button', { name: 'New auto DM' }).click();
  const form = page.getByRole('dialog', { name: 'New auto DM' });
  await expect(form.getByLabel('All posts and Reels')).toBeChecked();
  await expect(form.getByLabel('Word', { exact: true })).toHaveValue('BOOK');
  await fits(page);
  await form.getByRole('button', { name: 'Save' }).click();
  await expect(form).toHaveCount(0);
  expect(saves[0]).toEqual({ media_id: null, media_url: null, any_comment: false, words: ['BOOK'], service_id: null,
    dm_text: 'Hi! Thanks for your comment. You can see our times and book here: {link}', reply_text: 'Sent you a DM 😊', is_active: true });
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

test('Instagram: cancelled login, personal account and an ended connection', async ({ page, request }) => {
  await signIn(page, request);
  await changeOwner(page, { instagram_dm_allowed: true });
  let state = empty;
  await answer(page, IG, () => state);
  await answer(page, IG + '/connect', fail('INSTAGRAM_PERSONAL', 'This is a personal Instagram account.', 409));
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
