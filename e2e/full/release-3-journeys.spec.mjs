// Release 3, section 8.3: one full journey for each of the nine business types.
// The customer books, the owner sees it and prepares the message, the customer changes and cancels.
import { test, expect } from '../acceptance/fixtures.mjs';
import { API, DASH, DAY, STORE, bookingId, createOwner, result } from './helpers.mjs';

const NEXT = '2030-01-14';
const LONG = 'Synthetic Venkatanarasimharajuvaripeta Subramaniam Lakshminarayanan';
const TYPES = [
  { name: 'salon', vertical: 'SALON', advance: '25' },
  { name: 'nail studio', vertical: 'NAIL_STUDIO', advance: '40' },
  { name: 'yoga studio', vertical: 'YOGA_DANCE', mode: 'BATCH', trial: true, plan: { name: 'Monthly yoga', kind: 'MONTHLY', price: '700', months: 1 } },
  { name: 'dance studio', vertical: 'YOGA_DANCE', mode: 'BATCH', advance: '25', seats: 2, plan: { name: 'Monthly dance', kind: 'MONTHLY', price: '900', months: 1 } },
  { name: 'gym', vertical: 'GYM_FITNESS', plan: { name: 'Monthly gym', kind: 'MONTHLY', price: '1200', months: 1 } },
  { name: 'beauty clinic', vertical: 'BEAUTY_CLINIC', neutral: true, plan: { name: 'Five sessions', kind: 'SESSIONS', price: '5000', sessions: 5, valid_days: 90 } },
  { name: 'wellness clinic', vertical: 'HEALTH_WELLNESS', neutral: true, plan: { name: 'Ten visits', kind: 'SESSIONS', price: '6000', sessions: 10, valid_days: 90 } },
  { name: 'bridal studio', vertical: 'BRIDAL_STUDIO', advance: '50' },
  { name: 'workshops', vertical: 'YOGA_DANCE', mode: 'BATCH', full: true, seats: 3 },
];

async function fits(page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
}

async function customerBooks(page, owner, type) {
  const batch = type.mode === 'BATCH';
  await page.goto(`${STORE}/${owner.merchant.slug}`);
  await fits(page);
  await page.locator('#services').getByRole('link').filter({ has: page.getByRole('heading', { name: 'Synthetic service', exact: true }) }).first().click();
  await expect(page.getByRole('heading', { level: 1, name: 'Synthetic service', exact: true })).toBeVisible();
  await page.getByLabel(batch ? /^(Booking|Class) date|^Date/ : 'Booking date').first().fill(DAY);
  if (type.trial) await page.getByRole('checkbox', { name: /Book a free trial seat/ }).check();
  await page.getByRole('button', { name: batch ? /10:00 AM.*11:00 AM/ : '10:00 AM', exact: !batch }).click();
  await page.getByLabel('Full name', { exact: true }).fill(LONG);
  await page.getByLabel('Mobile number', { exact: true }).fill('9000000002');
  if (type.seats) {
    await page.getByRole('combobox', { name: /^How many people/ }).selectOption(String(type.seats));
    for (let seat = 2; seat <= type.seats; seat++) await page.getByLabel(`Person ${seat}`, { exact: true }).fill(`Synthetic Guest ${seat}`);
  }
  for (const box of await page.getByRole('checkbox', { name: /cancel|not returned|refund/i }).all()) await box.check();
  await fits(page);
  const pays = type.full || type.advance;
  const created = page.waitForResponse(answer => answer.url() === API + '/bookings/initiate' && answer.request().method() === 'POST');
  await page.getByRole('button', { name: pays ? 'Hold my time and pay' : 'Confirm booking', exact: true }).click();
  const booking = await result(await created, 201);
  if (pays) {
    const amount = (type.full ? 100 : Number(type.advance)) * (type.seats ?? 1);
    await expect(page.getByRole('heading', { name: `Pay ₹${amount} to confirm`, exact: true })).toBeVisible();
    await page.getByRole('button', { name: "I've paid", exact: true }).click();
    await expect(page.getByText(/will check the payment/)).toBeVisible();
    return { booking, amount };
  }
  await expect(page.getByText('Booking confirmed!', { exact: true })).toBeVisible();
  return { booking, amount: 0 };
}

async function message(page, button = /^Send message/) {
  await page.getByRole('button', { name: 'More', exact: true }).last().click();
  await page.getByRole('dialog', { name: 'More booking actions' }).getByRole('button', { name: button }).click();
  const open = page.getByRole('link', { name: 'Open WhatsApp', exact: true });
  await expect(open).toHaveAttribute('href', /wa[.]me/);
  const url = new URL(await open.getAttribute('href'));
  expect(url.pathname).toBe('/919000000002');
  await fits(page);
  return url.searchParams.get('text');
}

async function customerJoinsPlan(page, owner, plan, batch) {
  await result(await owner.call('PATCH', '/merchant/me', { upi_id: 'synthetic@upi', upi_payee_name: 'Synthetic Studio' }));
  const offer = await result(await owner.call('POST', '/merchants/me/plan-offers', { ...plan, service_ids: [owner.service.id] }), 201);
  await page.goto(`${STORE}/${owner.merchant.slug}/plans/${offer.id}`);
  await page.getByLabel('Full name', { exact: true }).fill('Synthetic Plan Buyer');
  await page.getByLabel('Mobile number', { exact: true }).fill('9000000005');
  await page.getByLabel('Start date', { exact: true }).fill(DAY);
  if (batch) await page.getByRole('group', { name: 'Choose your classes' }).getByRole('checkbox').first().check();
  await page.getByRole('button', { name: 'Join', exact: true }).click();
  await page.getByRole('button', { name: "I've paid", exact: true }).click();
  await expect(page.getByText(/will check your payment/)).toBeVisible();
  await page.getByRole('link', { name: 'Save your private plan page', exact: true }).click();
  await page.waitForURL(url => /^\/plan\/[A-Za-z0-9_-]{43}$/.test(url.pathname));
  const privatePage = page.url();
  await page.goto(DASH + '/dashboard');
  const decision = page.waitForResponse(answer => answer.url().endsWith('/decision') && answer.request().method() === 'POST');
  await page.getByRole('region', { name: 'Needs you' }).getByRole('button', { name: 'Received', exact: true }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Continue', exact: true }).click();
  expect((await result(await decision)).status).toBe('ACTIVE');
  await page.goto(privatePage);
  await expect(page.getByRole('heading', { name: plan.name, exact: true })).toBeVisible();
  await expect(page.getByText(/Active/).first()).toBeVisible();
  await fits(page);
}

for (const type of TYPES) {
  test(`Release 3 journey: ${type.name}`, async ({ page }) => {
    const owner = await createOwner(page.request, {
      vertical: type.vertical, mode: type.mode, advance: type.advance ?? '0', full: type.full, capacity: 6 });
    if (type.trial) await result(await owner.call('PATCH', '/services/' + owner.service.id, { demo_seats_per_session: 2 }));
    const { booking, amount } = await customerBooks(page, owner, type);
    const id = await bookingId(owner, booking.booking_reference);

    await page.goto(DASH + '/dashboard/bookings/' + id);
    await expect(page.getByText(LONG).first()).toBeVisible();
    if (amount) {
      await page.getByRole('button', { name: `Payment received (₹${amount})`, exact: true }).click();
      await page.getByRole('dialog').getByRole('button', { name: 'Continue', exact: true }).click();
      await expect(page.getByText(`₹${amount} received`, { exact: true })).toBeVisible();
    }
    const first = await message(page);
    expect(first).toContain('10:00');
    if (type.neutral) expect(first).not.toContain('Synthetic service');
    if (amount) expect(first).toContain(`₹${amount}`);

    await page.goto(`${STORE}/manage/${booking.management_token}`);
    await page.getByLabel('Date', { exact: true }).fill(NEXT);
    await page.getByRole('group', { name: 'Available times' }).getByRole('button').first().click();
    await page.getByRole('button', { name: 'Reschedule booking', exact: true }).click();
    await expect(page.getByText('Your booking has been rescheduled.', { exact: true })).toBeVisible();
    await fits(page);
    const moved = await result(await owner.call('GET', '/merchants/me/bookings/' + id));
    expect([moved.booking_date, moved.booking_status, moved.seats ?? 1]).toEqual([NEXT, 'CONFIRMED', type.seats ?? 1]);
    expect(Number(moved.amount_paid)).toBe(amount);
    await page.goto(DASH + '/dashboard/bookings/' + id);
    // The customer saw the new time on the page, so the owner is offered a reminder, not a second notice.
    const reminder = await message(page, 'Send reminder');
    expect(reminder).toMatch(/14 Jan/);
    if (type.neutral) expect(reminder).not.toContain('Synthetic service');

    await page.goto(`${STORE}/manage/${booking.management_token}`);
    await page.getByRole('button', { name: 'Cancel booking', exact: true }).click();
    await expect(page.getByRole('status').filter({ hasText: /cancelled/i }).first()).toBeVisible();
    const cancelled = await result(await owner.call('GET', '/merchants/me/bookings/' + id));
    expect(cancelled.booking_status).toBe('CANCELLED');
    await page.goto(DASH + '/dashboard/bookings/' + id);
    await expect(page.getByText(/^Cancelled/).first()).toBeVisible();

    if (type.plan) await customerJoinsPlan(page, owner, type.plan, type.mode === 'BATCH');
  });
}

test('the store buttons stay on one row on a small phone', async ({ page }) => {
  const owner = await createOwner(page.request, {});
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto(`${STORE}/${owner.merchant.slug}`);
  const bar = page.getByRole('navigation', { name: 'Contact and booking' });
  await expect(bar.getByRole('link')).toHaveText(['Book', 'WhatsApp', 'Call', 'Directions']);
  expect(new Set(await bar.getByRole('link').evaluateAll(links => links.map(link => link.offsetTop))).size).toBe(1);
  await fits(page);
});
