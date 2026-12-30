// Release 3, section 3: every demo store, at 390 px and 1280 px, on the real API and database.
import { expect, test } from '@playwright/test';
import { API, STORE, clock, control, providerRoutes, restrictRequests } from './helpers.mjs';

const START = Date.parse('2030-01-01T04:00:00Z');
const STORES = [
  { slug: 'demo-salon', main: 'Haircut', second: { service: 'Hair colour', pay: true } },
  { slug: 'demo-nails', main: 'Basic hand care', second: { service: 'Gel polish', pay: true } },
  { slug: 'demo-yoga', main: 'Morning yoga', second: { service: 'Evening yoga', trial: true }, plan: '10-class plan' },
  { slug: 'demo-dance', main: 'Beginner dance', second: { service: 'Weekend dance', trial: true }, plan: 'Monthly plan' },
  { slug: 'demo-gym', main: 'Group circuit class', second: { service: 'Personal training' }, plan: 'Monthly membership' },
  { slug: 'demo-beauty-clinic', main: 'First consultation', plan: '5-session pack' },
  { slug: 'demo-wellness', main: 'First visit', second: { service: 'Online visit' }, plan: '10-visit pack' },
  { slug: 'demo-bridal', main: 'Bridal consultation', second: { service: 'Bridal makeup trial', pay: true } },
  { slug: 'demo-workshop', main: 'Film dance workshop', pay: true, second: { service: 'Contemporary workshop', pay: true, seats: 3 } },
];
// A payment address, a UPI or WhatsApp link, a phone link or any number a real person could own.
const REAL_DATA = /upi:\/\/|wa\.me|whatsapp:\/\/|tel:|@(?:upi|ok[a-z]+|ybl|paytm|ibl|axl)\b|(?<![\d.a-f-])(?:\+?91[ -]?)?[6-9]\d{9}(?!\d)/i;

function watch(page) {
  const problems = [];
  page.on('response', async response => {
    if (!response.url().startsWith(API) || response.request().method() === 'OPTIONS') return;
    const body = await response.text().catch(() => '');
    if (REAL_DATA.test(body)) problems.push('real data in ' + new URL(response.url()).pathname.split('/')[3]);
  });
  page.on('pageerror', error => problems.push(error.name));
  return problems;
}

async function checkPage(page) {
  await expect(page.getByText('Demo store. Bookings here are not real.', { exact: true })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Start free trial' }).first()).toHaveAttribute('href', /\/signup$/);
  await expect(page.locator('meta[name="robots"]').first()).toHaveAttribute('content', /noindex/);
  const seen = await page.evaluate(() => ({
    wide: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    html: document.body.innerText + [...document.links].map(link => link.href).join(' '),
  }));
  expect(seen.wide).toBeLessThanOrEqual(0);
  expect(REAL_DATA.test(seen.html)).toBe(false);
}

async function previews(page, { message }) {
  const area = page.getByRole('region', { name: 'Demo previews' });
  await expect(area.getByText('The WhatsApp message you can send with one tap')).toBeVisible();
  await expect(area.getByText('What you see in typein')).toBeVisible();
  await expect(area.getByText('Preview', { exact: true })).toHaveCount(2);
  await expect(area.getByText(/^Demo Customer/)).toBeVisible();
  if (message) await expect(area.getByText(/^Hi Demo/)).toBeVisible();
  return area;
}

async function payInDemo(page, request, now, done) {
  await expect(page.getByText('In a real store your customer pays your UPI ID here. This is a demo, do not pay.')).toBeVisible();
  await expect(page.getByText(/UPI Ref No|Copy UPI ID|Scan the QR/)).toHaveCount(0);
  await checkPage(page);
  await page.getByRole('button', { name: "I've paid (demo)" }).click();
  const area = await previews(page, { message: false });
  await expect(area.getByText('Payment to check', { exact: true })).toBeVisible();
  await clock(request, new Date(now + 6000).toISOString());
  await expect(area.getByText(done, { exact: true })).toBeVisible();
  await previews(page, { message: true });
}

async function bookService(page, request, slug, now, { service, pay = false, trial = false, seats = 1 }) {
  await page.goto(`${STORE}/${slug}`);
  await page.locator('#services').getByRole('link').filter({ has: page.getByRole('heading', { name: service, exact: true }) }).click();
  await expect(page.getByRole('heading', { level: 1, name: service, exact: true })).toBeVisible();
  await checkPage(page);
  const id = new URL(page.url()).pathname.split('/').pop();
  let day;
  for (let offset = 1; offset < 25 && !day; offset++) {
    const date = new Date(now + offset * 86400000).toISOString().slice(0, 10);
    const found = await (await request.get(`${API}/storefront/${slug}/available-slots?service_id=${id}&date=${date}`)).json();
    if (found.available_slots?.some(slot => slot.available)) day = date;
  }
  expect(Boolean(day)).toBe(true);
  if (trial) await page.getByLabel(/Book a free trial seat/).check();
  if (slug === 'demo-workshop') await expect(page.getByLabel('Booking date')).toHaveValue(day);
  else await page.getByLabel('Booking date').fill(day);
  await page.locator('#booking-form').getByRole('button', { name: /^\d{1,2}:\d{2} (AM|PM)/ }).first().click();
  await expect(page.getByLabel('Full name')).toHaveValue('Demo Customer');
  for (const label of ['Full name', 'Mobile number']) await expect(page.getByLabel(label)).not.toBeEditable();
  await expect(page.getByLabel(/Anything we should know|Remember my name|reminders and offers/)).toHaveCount(0);
  if (seats > 1) await page.getByLabel('How many people?').selectOption(String(seats));
  await checkPage(page);
  await page.getByRole('button', { name: pay ? 'Hold my time and pay' : 'Confirm booking' }).click();
  if (pay) await payInDemo(page, request, now, 'Confirmed');
  await expect(page.getByText('Booking confirmed!')).toBeVisible();
  const area = await previews(page, { message: true });
  if (trial) await expect(area.getByText('Free trial', { exact: true })).toBeVisible();
  if (seats > 1) await expect(area.getByText(`Demo Customer and ${seats - 1} more`)).toBeVisible();
  await checkPage(page);
}

async function joinPlan(page, request, slug, now, name) {
  await page.goto(`${STORE}/${slug}`);
  await page.locator('#plans article').filter({ has: page.getByRole('heading', { name, exact: true }) }).getByRole('link', { name: 'Join' }).click();
  await expect(page.getByRole('heading', { level: 1, name, exact: true })).toBeVisible();
  await expect(page.getByLabel('Mobile number')).not.toBeEditable();
  await checkPage(page);
  const join = page.getByRole('button', { name: 'Join', exact: true });
  await expect(join).toBeEnabled();
  const classes = page.getByRole('group', { name: 'Choose your classes' });
  if (await classes.count()) await classes.getByRole('checkbox').first().check();
  await join.click();
  await payInDemo(page, request, now, 'Active');
  await page.getByRole('link', { name: 'Save your private plan page' }).click();
  await expect(page.getByRole('heading', { name: 'Book with my plan' })).toBeVisible();
  await previews(page, { message: true });
  await checkPage(page);
}

test.beforeAll(async ({ request }) => {
  await control(request, 'scenario', {});
  await control(request, 'demo-stores', {});
});

for (const width of [390, 1280]) for (const store of STORES) {
  test(`${store.slug} at ${width} px`, async ({ page, request }, info) => {
    test.skip(info.project.name !== 'desktop-chrome', 'this test sets both widths itself');
    restrictRequests(request);
    // Each store starts a new hour of demo visits and a clean minute.
    await control(request, 'scenario', {});
    let now = START;
    await clock(request, new Date(now).toISOString());
    await page.setViewportSize({ width, height: width === 390 ? 844 : 800 });
    await providerRoutes(page);
    const problems = watch(page);
    await page.goto(`${STORE}/${store.slug}`);
    const picture = page.locator(`img[src="/demo/${store.slug}.svg"]`);
    await expect(picture).toBeVisible();
    expect(await picture.evaluate(image => image.complete && image.naturalWidth > 0)).toBe(true);
    await expect(page.getByRole('heading', { level: 1 })).toBeInViewport();
    await expect(page.locator('script[type="application/ld+json"]')).toHaveCount(0);
    await checkPage(page);
    await bookService(page, request, store.slug, now, { service: store.main, pay: store.pay });
    if (store.second) await bookService(page, request, store.slug, now += 60000, store.second);
    if (store.plan) await joinPlan(page, request, store.slug, now += 60000, store.plan);
    expect(problems).toEqual([]);
  });
}

test('the demo page lists all nine stores', async ({ page }) => {
  await providerRoutes(page);
  await page.goto(`${STORE}/demo`);
  await expect(page.getByRole('heading', { level: 1, name: 'See how your store can look.' })).toBeVisible();
  await expect(page.locator('#main-content').getByRole('link', { name: 'Start free trial' })).toHaveAttribute('href', 'https://app.typein.co/signup');
  const cards = page.getByRole('region', { name: 'Demo stores' }).getByRole('link');
  await expect(cards).toHaveCount(9);
  expect(await cards.evaluateAll(links => links.map(link => link.getAttribute('href')))).toEqual(STORES.map(store => `/${store.slug}`));
  for (const card of await cards.all()) {
    await card.scrollIntoViewIfNeeded();
    await expect.poll(() => card.locator('img').evaluate(image => image.complete && image.naturalWidth > 0)).toBe(true);
  }
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
});

test('a store opened from the demo page is a new page, so the marketing tag cannot follow', async ({ page, request }) => {
  await control(request, 'scenario', {});
  await providerRoutes(page);
  await page.goto(`${STORE}/demo`);
  // The tag itself runs only on the live site. Anything left in this page stands for it.
  await page.evaluate(() => { window.leftFromDemoPage = true; });
  await page.locator('a[href="/demo-salon"]').click();
  await page.waitForURL(`${STORE}/demo-salon`);
  await expect(page.locator('#services')).toBeVisible();
  expect(await page.evaluate(() => 'leftFromDemoPage' in window)).toBe(false);
});

test('a demo booking can be changed and cancelled', async ({ page, request }, info) => {
  test.skip(info.project.name !== 'desktop-chrome', 'one run is enough');
  await control(request, 'scenario', {});
  await clock(request, new Date(START).toISOString());
  await providerRoutes(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await bookService(page, request, 'demo-salon', START, { service: 'Manicure' });
  await page.getByRole('link', { name: 'View or change this booking' }).click();
  await expect(page.getByRole('heading', { name: 'Manage your booking' })).toBeVisible();
  await expect(page.getByRole('button', { name: /Stop WhatsApp/ })).toHaveCount(0);
  await previews(page, { message: true });
  await checkPage(page);
  await page.getByRole('group', { name: 'Available times' }).getByRole('button').last().click();
  await page.getByRole('button', { name: 'Reschedule booking' }).click();
  await expect(page.getByText('Your booking has been rescheduled.')).toBeVisible();
  await page.getByRole('button', { name: 'Cancel booking' }).click();
  const area = page.getByRole('region', { name: 'Demo previews' });
  await expect(area.getByText('Cancelled', { exact: true })).toBeVisible();
  await expect(area.getByText(/^Hi Demo/)).toContainText('cancelled');
  await checkPage(page);
});

test('a partner code goes from a demo store to the sign-up page', async ({ page, request, context }) => {
  await control(request, 'scenario', {});
  await control(request, 'demo-stores', {});
  await page.route('https://app.typein.co/**', route => route.fulfill({ status: 200, contentType: 'text/html', body: 'sign-up' }));
  await page.goto(`${STORE}/demo-salon?referralCode=Creator_1`);
  await expect(page).toHaveURL(`${STORE}/demo-salon`);
  expect((await context.cookies(STORE)).find(cookie => cookie.name === 'typein_ref').value).toMatch(/^Creator_1\.\d+$/);
  await page.locator('#services').getByRole('link').first().click();
  await expect(page).toHaveURL(/\/demo-salon\/services\//);
  await page.getByRole('link', { name: 'Start free trial' }).first().click();
  await expect(page).toHaveURL('https://app.typein.co/signup?referralCode=Creator_1');
});
