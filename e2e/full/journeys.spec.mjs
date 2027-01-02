import { fillTime } from '../time-input.mjs';
import { test, expect } from '../acceptance/fixtures.mjs';
import { randomUUID } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { API, DASH, STORE, DAY, result, control, clock, snapshot, createOwner, ownerSession,
  intent, publicBooking, book, bookingId, claim, exception, billingEvent, restrictRequests , verifyAlertPhone } from './helpers.mjs';

test('salon customer selects nail-style options and a second consecutive service', async ({ page }) => {
  const owner = await createOwner(page.request, { vertical: 'NAIL_STUDIO', advance: '25' });
  const variant = randomUUID(), removal = randomUUID();
  await result(await owner.call('PATCH', `/services/${owner.service.id}`, {
    appointment_options: {
      allow_combination: true,
      variants: [{ id: variant, label: 'Long extensions', price: '150', minutes: 75 }],
      add_ons: [{ id: removal, label: 'Old gel removal', price: '40', minutes: 15 }],
    },
  }));
  await result(await owner.call('POST', '/services', {
    title: 'Finish', category: 'Nails', booking_mode: 'APPOINTMENT', duration_minutes: 15,
    price: '30', advance_token_amount: '15', appointment_options: { allow_combination: true },
  }), 201);
  await page.goto(`/${owner.merchant.slug}/services/${owner.service.id}?date=${DAY}`);
  await page.getByLabel('Service option').selectOption(variant);
  await page.getByRole('checkbox', { name: /Old gel removal/ }).check();
  await page.getByRole('checkbox', { name: /Finish/ }).check();
  await expect(page.getByText(/220.*105 min/)).toBeVisible();
  await expect(page.getByText(/40.*advance/)).toBeVisible();
  await page.getByRole('button', { name: '10:00 AM', exact: true }).click();
  await page.getByLabel('Full name').fill('Synthetic Appointment');
  await page.getByLabel('Mobile number').fill('9000000005');
  await page.getByRole('button', { name: 'Hold my time and pay', exact: true }).click();
  await expect(page.getByText('Pay ₹40 to confirm', { exact: true })).toBeVisible();
  const bookings = await result(await owner.call('GET', '/merchants/me/bookings?period=all'));
  expect(bookings.items[0].appointment_items.map(item => item.kind)).toEqual(['service', 'add_on', 'service']);
  expect(Number(bookings.items[0].total_amount)).toBe(220);
});

test('studio trial uses shared capacity and appears on the owner class roster', async ({ page }) => {
  const owner = await createOwner(page.request, { vertical: 'YOGA_DANCE', mode: 'BATCH', capacity: 2, advance: '25' });
  await result(await owner.call('PATCH', `/services/${owner.service.id}`, { demo_seats_per_session: 1 }));
  await page.goto(`/${owner.merchant.slug}/services/${owner.service.id}?date=${DAY}`);
  await page.getByRole('checkbox', { name: /Book a free trial seat/ }).check();
  await expect(page.getByText('Free, nothing to pay', { exact: true })).toBeVisible();
  await expect(page.getByText('Pay at your visit', { exact: true })).toHaveCount(0);
  await page.getByRole('button', { name: /10:00 AM–11:00 AM/ }).click();
  await page.getByLabel('Full name').fill('Synthetic Trial');
  await page.getByLabel('Mobile number').fill('9000000008');
  await page.getByRole('button', { name: 'Confirm booking', exact: true }).click();
  await expect(page.getByText('Booking confirmed!', { exact: true })).toBeVisible();
  const rosterPath = `/merchants/me/bookings?period=all&class_date=${DAY}&class_schedule_id=${owner.batches[0].id}`;
  const roster = await result(await owner.call('GET', rosterPath));
  expect(roster.items.map(item => item.is_demo)).toEqual([true]);
  await page.goto(`${DASH}/dashboard/classes/${owner.batches[0].id}/${DAY}`);
  const row = page.getByRole('listitem').filter({ hasText: 'Synthetic Trial' });
  await expect(row.getByText('Synthetic Trial', { exact: true })).toBeVisible();
  expect(roster.items[0].can_mark_attendance).toBe(false);
  await expect(row.getByRole('button', { name: 'Present', exact: true })).toHaveCount(0);
  await expect(row.getByRole('button', { name: 'Absent', exact: true })).toHaveCount(0);
  if (page.viewportSize().width < 500) {
    await page.setViewportSize({ width: 390, height: 844 });
    const shots = path.resolve('..', 'work', 'stage-1-screens');
    fs.mkdirSync(shots, { recursive: true });
    await page.screenshot({ path: path.join(shots, 'go-live-future-class-roster.png'), fullPage: true, scale: 'css' });
  }
  await clock(page.request, '2030-01-07T04:30:00Z');
  await page.evaluate(() => window.dispatchEvent(new Event('focus')));
  const present = row.getByRole('button', { name: 'Present', exact: true });
  await expect(present).toBeVisible();
  await expect(row.getByRole('button', { name: 'Absent', exact: true })).toBeVisible();
  await present.click();
  await expect(present).toHaveAttribute('aria-pressed','true');
  expect((await result(await owner.call('GET', rosterPath))).items[0].booking_status).toBe('COMPLETED');
});

for (const [vertical, label] of [['SALON', 'Salon'], ['BRIDAL_STUDIO', 'Bridal studio'], ['NAIL_STUDIO', 'Nail studio'],
  ['YOGA_DANCE', 'Yoga or dance studio'], ['BEAUTY_CLINIC', 'Beauty clinic'], ['HEALTH_WELLNESS', 'Health and wellness clinic']]) {
  test(`real signup-to-link and persisted mobile booking: ${label}`, async ({ page }, testInfo) => {
    const started = Date.now(), id = randomUUID().slice(0, 8);
    const email = `synthetic-${id}@example.com`, password = randomUUID() + randomUUID();
    await page.goto(`${DASH}/signup`);
    await page.getByLabel('Email address').fill(email);
    await page.getByLabel('Password', { exact: true }).fill(password);
    await page.getByRole('button', { name: 'Create account', exact: true }).click();
    await expect(page.getByRole('heading', { name: /Step 2 of 4/ })).toBeVisible();
    await page.getByLabel('Business name', { exact: true }).fill(`Synthetic ${id}`);
    await page.getByLabel('Owner name', { exact: true }).fill('Synthetic Owner');
    await page.getByLabel('Business type', { exact: true }).selectOption(vertical);
    await page.getByLabel('Business WhatsApp number (customers message this number)').fill('9000000001');
    await page.getByLabel('City', { exact: true }).fill('Chennai');
    await page.getByLabel('Booking link name').fill(`synthetic-${id}`);
    await page.getByRole('button', { name: 'Save business details' }).click();
    await expect(page.getByRole('heading', { name: /Step 3 of 4/ })).toBeVisible();
    await page.reload();
    await page.getByLabel('First service name').fill('First service');
    await page.getByLabel('Do you personally provide services?').selectOption(vertical==='SALON'?'yes':'no');
    await page.getByLabel('Price (₹)', { exact: true }).fill('100');
    if (vertical === 'YOGA_DANCE') {
      await page.getByLabel('Seats per class').fill('2');
      await page.getByLabel('Teacher (optional)').fill('Synthetic Teacher');
      await fillTime(page, 'start', '10:00'); await fillTime(page, 'end', '11:00');
      await page.getByRole('checkbox', { name: 'Monday', exact: true }).check();
    }
    await page.getByRole('button', { name: 'Save first service' }).click();
    await page.getByRole('button', { name: 'Finish setup' }).click();
    await expect(page.getByRole('heading', { name: 'Setup saved', exact: true })).toBeVisible();
    await expect(page.getByLabel('Public booking link')).toHaveValue(`${STORE}/synthetic-${id}`);
    expect(Date.now() - started < 300000).toBe(true);
    const merchant = await result(await page.request.get(`${API}/auth/me`, { headers: { Origin: DASH } }));
    const nonce = await result(await page.request.get(`${API}/auth/csrf`, { headers: { Origin: DASH } }));
    const owner = await ownerSession(page.request, merchant, email, password, nonce.csrf_token);
    await verifyAlertPhone(owner);
    await page.goto(`/${merchant.slug}`);
    await expect(page.getByText(label, { exact: true })).toBeVisible();
    if (vertical === 'SALON') {
      const folder = path.resolve('..', 'work/browser-full'); fs.mkdirSync(folder, { recursive: true });
      await page.screenshot({ path: path.join(folder, `public-${testInfo.project.name}.png`), fullPage: true });
    }
    await expect(page.getByRole('navigation', { name: 'Contact and booking' }).getByRole('link', { name: 'Call', exact: true })).toBeVisible();
    await page.goto(`/${merchant.slug}/services/${owner.service.id}?date=${DAY}`);
    await page.getByRole('button', { name: vertical === 'YOGA_DANCE' ? /10:00 AM–11:00 AM/ : '10:00 AM', exact: vertical !== 'YOGA_DANCE' }).click();
    await page.getByLabel('Full name').fill('Synthetic Customer');
    await page.getByLabel('Mobile number').fill('9000000002');
    await page.getByRole('button', { name: 'Confirm booking', exact: true }).click();
    await expect(page.getByText('Booking confirmed!', { exact: true })).toBeVisible();
    const saved = await snapshot(owner);
    expect(saved.bookings.length === 1 && saved.bookings[0].status === 'CONFIRMED').toBe(true);
    await control(owner.request, 'idle', {});
    const notified = (await snapshot(owner)).logs;
    expect(notified.map(row => row.template)).toEqual(['owner_new_booking_v1']);
    expect((await result(await owner.call('GET', '/merchants/me/message-tasks'))).items.map(item => item.kind)).toEqual(['CONFIRMED']);
    const download = page.waitForEvent('download');
    await page.getByRole('link', { name: 'Add to calendar (.ics)' }).click();
    expect((await download).suggestedFilename()).toBe('typein-booking.ics');
    await page.goto(`${DASH}/dashboard`); await page.reload();
    await expect(page.getByRole('heading', { name: 'Today', exact: true })).toBeVisible();
    expect(await page.evaluate(() => localStorage.getItem('take_india_token') === null)).toBe(true);
  });
}

test('PostgreSQL last-seat and normalized-phone demo races have exactly one success', async ({ page }) => {
  const owner = await createOwner(page.request, { mode: 'BATCH', capacity: 1 });
  const responses = await Promise.all([publicBooking(owner), publicBooking(owner, { customer_phone: '9000000003' })]);
  expect(responses.filter(r => r.status() === 201).length).toBe(1);
  expect(responses.filter(r => r.status() === 400 || r.status() === 409).length).toBe(1);
  expect((await snapshot(owner)).bookings.filter(b => b.status === 'CONFIRMED').length).toBe(1);
  const demo = await createOwner(page.request, { mode: 'BATCH', capacity: 5, demo: true });
  const trials = await Promise.all([publicBooking(demo), publicBooking(demo, { customer_name: 'synthetic customer', customer_phone: '+91 90000 00002' })]);
  expect(trials.filter(r => r.status() === 201).length).toBe(1);
  expect((await snapshot(demo)).bookings.filter(b => b.demo && b.status === 'CONFIRMED').length).toBe(1);
  const winning = await trials.find(response => response.status() === 201).json();
  const identifier = await bookingId(demo, winning.booking_reference);
  await result(await demo.call('POST', `/merchants/me/bookings/${identifier}/cancel`));
  expect((await publicBooking(demo, { customer_name: 'Synthetic Customer' })).status()).toBe(201);
  expect((await publicBooking(demo, { customer_name: 'Synthetic Second Person' })).status()).toBe(201);
  await page.goto(`/${demo.merchant.slug}`);
  await expect(page.getByText('Free demo class · one per person')).toBeVisible();
});

test('rapid challenge replay is unique across tenants in actual PostgreSQL', async ({ page }) => {
  const first = await createOwner(page.request), second = await createOwner(page.request);
  const token = `synthetic-${randomUUID()}`;
  const outcomes = await Promise.all([publicBooking(first, { turnstile_token: token }), publicBooking(second, { turnstile_token: token })]);
  expect(outcomes.filter(r => r.status() === 201).length).toBe(1);
  expect(outcomes.filter(r => r.status() === 400).length).toBe(1);
  expect((await snapshot(first)).bookings.length + (await snapshot(second)).bookings.length).toBe(1);
});

test('advance hold claim receipt not-received and late receipt preserve capacity and refund review', async ({ page }) => {
  const owner = await createOwner(page.request, { advance: '25' });
  const held = await book(owner, { whatsapp_consent: true });
  expect(held.booking_status).toBe('PENDING_PAYMENT');
  expect((await snapshot(owner)).logs.length).toBe(0);
  expect((await publicBooking(owner, { start_time: '11:00' })).status()).toBe(429);
  await Promise.all([claim(owner, held), claim(owner, held)]);
  await control(owner.request, 'idle', {});
  expect((await snapshot(owner)).logs.length).toBe(1);
  let state = await snapshot(owner);
  expect(state.bookings[0].advance === 'CLAIMED' && state.bookings[0].paid === '0.00').toBe(true);
  expect(state.bookings[0].status).toBe('PAYMENT_UNDER_REVIEW');
  expect(state.logs.map(l=>l.template)).toEqual(['owner_new_booking_v1']);
  expect((await publicBooking(owner,{start_time:'10:00'})).status()).toBe(409);
  const id = state.bookings[0].id;
  const pendingDrafts = async () => (await result(await owner.call('GET', '/merchants/me/message-tasks'))).items;
  await result(await owner.call('POST', `/merchants/me/bookings/${id}/payment/received`, { received: true }));
  await result(await owner.call('POST', `/merchants/me/bookings/${id}/payment/received`, { received: true }));
  expect((await pendingDrafts()).map(row => [row.booking_id, row.kind])).toEqual([[id, 'CONFIRMED']]);
  await result(await owner.call('POST', `/merchants/me/bookings/${id}/cancel`));
  await control(owner.request, 'idle', {});
  expect((await pendingDrafts()).map(row => [row.booking_id, row.kind])).toEqual([[id, 'CANCELLED_BY_BUSINESS']]);
  expect((await snapshot(owner)).logs.map(row => row.template)).toEqual(['owner_new_booking_v1']);
  state = await snapshot(owner);
  expect(state.bookings[0].refund_due && state.bookings[0].advance === 'RECEIVED').toBe(true);
  const other = await book(owner, { customer_phone: '9000000003', start_time: '11:00' });
  const otherId = await bookingId(owner, other.booking_reference);
  await result(await owner.call('POST', `/merchants/me/bookings/${otherId}/payment/not-received`, {}));
  expect((await snapshot(owner)).bookings.find(b => b.id === otherId).refund_due).toBe(false);
  const late = await book(owner, { customer_phone: '9000000004', start_time: '12:00', whatsapp_consent: true });
  const lateId = await bookingId(owner, late.booking_reference);
  await clock(owner.request, '2030-01-01T00:30:00+00:00');
  const before = (await snapshot(owner)).logs.length;
  const raced = await Promise.all([
    owner.request.post(`${API}/manage/${late.management_token}/payment-claim`, { data: {} }),
    owner.call('POST', `/merchants/me/bookings/${lateId}/payment/received`, { received: true }),
  ]);
  expect(raced[0].status()).toBe(409); expect(raced[1].status()).toBe(200);
  await result(await owner.call('POST', `/merchants/me/bookings/${lateId}/payment/received`, { received: true }));
  const after = await snapshot(owner), closed = after.bookings.find(b => b.id === lateId);
  expect(closed.status === 'EXPIRED' && closed.advance === 'RECEIVED' && closed.refund_due).toBe(true);
  expect(after.logs.length).toBe(before);
  // Availability still needs a new normal booking; receipt never revives this one.
  expect((await publicBooking(owner, { customer_phone: '9000000004', start_time: '12:00' })).status()).toBe(201);
});

test('strict cutoff boundaries owner attestation and old manage links work on the real API', async ({ page }) => {
  const owner = await createOwner(page.request);
  const booking = await book(owner, { whatsapp_consent: true });
  const url = `${API}/manage/${booking.management_token}`;
  await clock(owner.request, '2030-01-06T04:29:59+00:00');
  expect((await result(await owner.request.get(url))).can_cancel).toBe(true);
  await clock(owner.request, '2030-01-06T04:30:00+00:00');
  let managed = await result(await owner.request.get(url));
  expect(managed.can_cancel === false && managed.can_reschedule === false).toBe(true);
  expect((await owner.request.post(`${url}/cancel`)).status()).toBe(400);
  await clock(owner.request, '2030-01-06T04:30:01+00:00');
  expect((await result(await owner.request.get(url))).can_reschedule).toBe(false);
  const id = await bookingId(owner, booking.booking_reference);
  const target = { new_booking_date: '2030-01-08', new_start_time: '11:00' };
  expect((await owner.call('POST', `/merchants/me/bookings/${id}/reschedule`, target)).status()).toBe(400);
  await result(await owner.call('POST', `/merchants/me/bookings/${id}/reschedule`, { ...target, customer_agreed: true }));
  managed = await result(await owner.request.get(url));
  expect(managed.booking_date === '2030-01-08' && managed.start_time === '11:00:00' && !managed.refund_due).toBe(true);
  // Original link works until seven days after the moved visit ends.
  await clock(owner.request, '2030-01-15T06:29:59+00:00');
  expect((await owner.request.get(url)).status()).toBe(200);
  await clock(owner.request, '2030-01-15T06:30:00+00:00');
  expect((await owner.request.get(url)).status()).toBe(404);
});

test('all five exceptions stale-preview rejection overlapping resources and idempotent cancellation', async ({ page }) => {
  const owner = await createOwner(page.request, { mode: 'BATCH', capacity: 2, advance: '25' });
  const first = await book(owner, { whatsapp_consent: true }); await claim(owner, first);
  const change = await exception(owner, { kind: 'CHANGE_SESSION', booking_date: DAY, batch_schedule_id: owner.batches[0].id, max_capacity: 1 });
  const second = await book(owner, { customer_phone: '9000000003', whatsapp_consent: true }); await claim(owner, second);
  expect((await change.confirm()).status()).toBe(409);
  const refreshed = await exception(owner, change.confirmation.operation.draft);
  expect(refreshed.preview.affected.length).toBe(2);
  await result(await refreshed.confirm());
  await control(owner.request, 'idle', {});
  const notifications = (await snapshot(owner)).logs;
  expect(notifications.length).toBe(2);
  for (const booking of (await snapshot(owner)).bookings) {
    expect(notifications.filter(row => row.booking_id === booking.id).map(row => row.template).sort()).toEqual([
      'owner_new_booking_v1',
    ]);
  }
  expect((await result(await owner.call('GET', '/merchants/me/message-tasks'))).items.map(item => item.kind))
    .toEqual(['CANCELLED_BY_BUSINESS', 'CANCELLED_BY_BUSINESS']);
  const count = (await snapshot(owner)).logs.length;
  await result(await refreshed.confirm());
  const closed = await snapshot(owner);
  expect(closed.bookings.every(b => b.status === 'CANCELLED' && b.refund_due)).toBe(true);
  expect(closed.logs.length).toBe(count);
  const collision = { request_id: randomUUID(), action: 'create', draft: { kind: 'CANCEL_SESSION', booking_date: DAY, batch_schedule_id: owner.batches[0].id } };
  expect((await owner.call('POST', '/merchants/me/schedule-exceptions/preview', collision)).status()).toBe(409);
  const next = await book(owner, { customer_phone: '9000000004' }); await claim(owner, next);
  const fullSession = await result(await publicBooking(owner, { customer_phone: '9000000005' }), 409);
  expect(fullSession.error.code).toBe('BATCH_FULL');
  const extra = await exception(owner, { kind: 'EXTRA_SESSION', service_id: owner.service.id, booking_date: '2030-01-08', start_time: '14:00', end_time: '15:00', max_capacity: 3 });
  await result(await extra.confirm());
  const slots = await result(await owner.request.get(`${API}/storefront/${owner.merchant.slug}/available-slots?service_id=${owner.service.id}&date=2030-01-08`));
  expect(slots.available_slots.some(slot => slot.start_time === '14:00:00' || slot.start_time === '14:00')).toBe(true);
  const cancel = await exception(owner, { kind: 'CANCEL_SESSION', batch_schedule_id: owner.batches[0].id, booking_date: '2030-01-14' });
  await result(await cancel.confirm());
  const cancelledSlots = await result(await owner.request.get(`${API}/storefront/${owner.merchant.slug}/available-slots?service_id=${owner.service.id}&date=2030-01-14`));
  expect(cancelledSlots.available_slots.length).toBe(0);
  const teacher = (await result(await owner.call('GET', '/staff')))[0];
  const appointment = await result(await owner.call('POST', '/services', { title: 'Teacher appointment', category: 'Services', booking_mode: 'APPOINTMENT', price: '100', duration_minutes: 60, staff_member_ids: [teacher.id] }), 201);
  const availability = async date => result(await owner.request.get(`${API}/storefront/${owner.merchant.slug}/available-slots?service_id=${appointment.id}&date=${date}`));
  expect((await availability('2030-01-09')).available_slots.some(slot => slot.available)).toBe(true);
  const blocked = await exception(owner, { kind: 'BLOCK_DAY', booking_date: '2030-01-09' }); await result(await blocked.confirm());
  expect((await availability('2030-01-09')).available_slots.some(slot => slot.available)).toBe(false);
  expect((await availability('2030-01-10')).available_slots.some(slot => slot.available && slot.start_time === '10:00')).toBe(true);
  const off = await exception(owner, { kind: 'STAFF_OFF', booking_date: '2030-01-10', staff_member_id: teacher.id, start_time: '10:00', end_time: '12:00' }); await result(await off.confirm());
  expect((await availability('2030-01-10')).available_slots.some(slot => slot.available && slot.start_time === '10:00')).toBe(false);
  const other = await result(await owner.call('POST', '/staff', { name: 'Independent Synthetic Teacher' }), 201);
  const independent = await exception(owner, { kind: 'STAFF_OFF', booking_date: '2030-01-10', staff_member_id: other.id, start_time: '10:00', end_time: '12:00' }); await result(await independent.confirm());
  const recorded = await result(await owner.call('GET', '/merchants/me/schedule-exceptions'));
  expect(new Set(recorded.filter(row => row.is_active).map(row => row.draft.kind)).size).toBe(5);
});

test('manual overrides attendance customer definitions safe CSV and tenant isolation use persisted rows', async ({ page, browser }) => {
  const owner = await createOwner(page.request);
  await result(await owner.call('PATCH','/merchant/me',{public_booking_limit:3}));
  const entries = [];
  for (const start_time of ['10:00', '11:00', '12:00']) entries.push(await book(owner, { start_time, customer_name: '=HYPERLINK("synthetic")' }));
  const thirdId = await bookingId(owner, entries[2].booking_reference);
  await result(await owner.call('POST', `/merchants/me/bookings/${thirdId}/cancel`));
  expect((await publicBooking(owner, { start_time: '13:00' })).status()).toBe(429);
  const manual = await result(await owner.call('POST', '/bookings/manual', intent(owner, { start_time: '13:00', customer_name: '=HYPERLINK("synthetic")', turnstile_token: undefined })), 201);
  expect(manual.booking_status).toBe('CONFIRMED');
  const otherContext = await browser.newContext();
  try {
    const outsider = await createOwner(otherContext.request);
    expect((await outsider.call('POST', `/merchants/me/bookings/${thirdId}/cancel`)).status()).toBe(404);
    const privateList = await result(await outsider.call('GET', '/merchants/me/bookings?period=all'));
    expect(privateList.total).toBe(0);
  } finally { await otherContext.close(); }
  await clock(owner.request, '2030-01-07T12:00:00+00:00');
  const ids = await Promise.all(entries.slice(0, 2).map(item => bookingId(owner, item.booking_reference)));
  await result(await owner.call('POST', `/merchants/me/bookings/${ids[0]}/attendance`, { attended: true }));
  await result(await owner.call('POST', `/merchants/me/bookings/${ids[0]}/attendance`, { attended: true }));
  await result(await owner.call('POST', `/merchants/me/bookings/${ids[1]}/attendance`, { attended: false }));
  const customers = await result(await owner.call('GET', '/merchants/me/customers'));
  expect(customers.items[0].booking_count).toBe(3); // attended + no-show + confirmed manual
  expect(customers.items[0].last_visit_date).toBe(DAY);
  const csv = await owner.call('GET', '/merchants/me/customers/export.csv');
  expect(csv.status()).toBe(200);
  expect((await csv.text()).includes("'=HYPERLINK")).toBe(true);
  await page.goto(`${DASH}/dashboard/bookings`);
  await page.getByRole('button',{name:'Search',exact:true}).click();
  await expect(page.getByRole('combobox',{name:'Dates',exact:true})).toHaveValue('all');
  await expect(page.getByText(entries[0].booking_reference, { exact: false })).toBeVisible();
  await page.goto(`${DASH}/dashboard/customers`);
  await expect(page.getByRole('heading', { name: 'Clients', exact: true })).toBeVisible();
});

test('owner-only notification triggers signed receipts dedupe order and fallback use actual logs', async ({ page }) => {
  const owner = await createOwner(page.request);
  await verifyAlertPhone(owner);
  const first = await book(owner, { whatsapp_consent: true });
  await result(await owner.request.post(`${API}/manage/${first.management_token}/reschedule`, { data: { new_booking_date: '2030-01-08', new_start_time: '11:00' } }));
  await result(await owner.request.post(`${API}/manage/${first.management_token}/cancel`));
  const second = await book(owner, { customer_phone: '9000000003', start_time: '12:00', whatsapp_consent: true });
  await result(await owner.call('POST', `/merchants/me/bookings/${await bookingId(owner, second.booking_reference)}/cancel`));
  await control(owner.request, 'idle', {});
  let inbox = await control(owner.request, 'inbox');
  expect(new Set(inbox.messages.map(message => message.template))).toEqual(new Set([
    'owner_new_booking_v1', 'owner_booking_changed_v1',
  ]));
  const id = inbox.messages[0].id;
  const counts = (await snapshot(owner)).inbox_counts;
  expect((await control(owner.request, 'whatsapp-status', { id, status: 'delivered', bad_signature: true })).http_status).toBe(403);
  expect((await control(owner.request, 'whatsapp-status', { id, status: 'delivered' })).http_status).toBe(200);
  expect((await control(owner.request, 'whatsapp-status', { id, status: 'delivered' })).result.status).toBe('duplicate');
  await control(owner.request, 'whatsapp-status', { id, status: 'read' });
  await control(owner.request, 'whatsapp-status', { id, status: 'failed' });
  expect((await snapshot(owner)).logs.find(row => row.provider_id === id).status).toBe('read');
  const separate = (await snapshot(owner)).inbox_counts;
  expect(separate.whatsapp > counts.whatsapp && separate.meta === counts.meta).toBe(true);
  await control(owner.request, 'provider-mode', { failed_whatsapp: true });
  const unaffected = await book(owner, { customer_phone: '9000000004', start_time: '13:00', whatsapp_consent: true });
  await control(owner.request, 'idle', {});
  const saved = await snapshot(owner);
  expect(saved.bookings.find(b => b.reference === unaffected.booking_reference).status).toBe('CONFIRMED');
  expect(saved.logs.filter(row => row.status === 'failed' && row.attempts === 1).length).toBe(1);
  inbox = await control(owner.request, 'inbox');
  expect(inbox.emails.filter(mail => mail.to === owner.email && mail.subject === 'typein: New booking').length).toBe(1);
});

test('trial Checkout is transitional cancellation preserves trial and resubscription is owned', async ({ page, browser }) => {
  const owner = await createOwner(page.request);
  const originalTrial = owner.merchant.billing.trial_ends_at;
  await page.goto(`${DASH}/dashboard/billing`);
  await page.getByRole('button', { name: 'Subscribe', exact: true }).click();
  await expect(page.getByText('Subscription authorization received.', { exact: false })).toBeVisible();
  const authorized = await result(await owner.call('GET', '/billing'));
  expect(authorized.summary.authorization_confirmed).toBe(true);
  expect(authorized.summary.processing).toBe(false);
  expect(authorized.summary.effective_status).toBe('trialing');
  expect(authorized.payments.length).toBe(0);
  const subscriptions = await control(owner.request, 'subscriptions');
  const subscription = subscriptions.at(-1);
  expect(subscription.plan_id === 'plan_synthetic' && subscription.quantity === 1 && subscription.total_count === 120 && Boolean(subscription.start_at)).toBe(true);
  let billing = await result(await owner.call('GET', '/billing'));
  expect(billing.summary.effective_status === 'trialing' && billing.payments.length === 0).toBe(true);
  expect((await billingEvent(owner, subscription.id, 'subscription.authenticated')).result.status).toBe('applied');
  await page.reload();
  await expect(page.getByText('Subscription authorization received.', { exact: false })).toBeVisible();
  await page.getByRole('button', { name: 'Cancel subscription', exact: true }).click();
  await page.getByRole('button', { name: 'Confirm cancellation', exact: true }).click();
  await expect(page.getByText('Your subscription is cancelled.', { exact: false })).toBeVisible();
  expect((await result(await owner.call('GET', '/billing'))).summary.effective_status).toBe('cancelled');
  billing = await result(await owner.call('GET', '/billing'));
  expect(billing.summary.trial_ends_at === originalTrial && billing.summary.locked === false).toBe(true);
  const again = await result(await owner.call('POST', '/billing/subscribe', { plan_id: 'client-cannot-choose', amount: 1 }));
  expect(again.subscription_id !== subscription.id).toBe(true);
  const outsiderContext = await browser.newContext();
  try {
    const outsider = await createOwner(outsiderContext.request);
    const forged = await control(owner.request, 'checkout', { subscription_id: again.subscription_id });
    expect((await outsider.call('POST', '/billing/confirm', forged)).status()).toBe(400);
  } finally { await outsiderContext.close(); }
});

test('approved subscription stays open after the trial until the first charge or three days', async ({ page }) => {
  const owner = await createOwner(page.request);
  const end = new Date(owner.merchant.billing.trial_ends_at).getTime(), day = 86400000;
  const at = async time => { await clock(owner.request, new Date(time).toISOString()); await owner.login(); };
  const summary = async () => (await result(await owner.call('GET', '/billing'))).summary;
  const sub = await result(await owner.call('POST', '/billing/subscribe', {}));
  // A confirmation that typein cannot check counts only when Razorpay itself says it is approved.
  const unknown = { ...await control(owner.request, 'checkout', { subscription_id: sub.subscription_id }), razorpay_signature: '0'.repeat(64) };
  expect((await owner.call('POST', '/billing/confirm', unknown)).status()).toBe(400);
  expect((await billingEvent(owner, sub.subscription_id, 'subscription.authenticated')).result.status).toBe('applied');
  expect((await result(await owner.call('POST', '/billing/confirm', unknown))).status).toBe('authorized');
  await at(end + day);
  expect(await summary()).toMatchObject({ effective_status: 'payment_pending', locked: false });
  expect((await owner.call('GET', '/services')).status()).toBe(200);
  await at(end + 3 * day);
  expect(await summary()).toMatchObject({ effective_status: 'expired', locked: true });
  expect((await owner.call('GET', '/services')).status()).toBe(403);
  expect((await billingEvent(owner, sub.subscription_id, 'subscription.charged')).result.status).toBe('applied');
  expect(await summary()).toMatchObject({ effective_status: 'active', locked: false });
});

test('expired trial signed paid cycle duplicate history grace lock recovery and paid cancellation', async ({ page }) => {
  const owner = await createOwner(page.request);
  const existing = await book(owner, { booking_date: '2030-03-07' });
  await clock(owner.request, '2030-02-02T00:00:00+00:00');
  expect((await owner.request.get(`${API}/auth/me`, { headers: { Origin: DASH } })).status()).toBe(401);
  expect((await owner.request.post(`${API}/auth/refresh`, { data: {}, headers: { Origin: DASH, 'X-CSRF-Token': owner.csrf } })).status()).toBe(401);
  await owner.login();
  expect((await owner.call('GET', '/services')).status()).toBe(403);
  expect((await owner.request.get(`${API}/manage/${existing.management_token}`)).status()).toBe(200);
  const sub = await result(await owner.call('POST', '/billing/subscribe', { plan_id: 'untrusted' }));
  const metadata = (await control(owner.request, 'subscriptions')).find(row => row.id === sub.subscription_id);
  expect(metadata.start_at === undefined && metadata.plan_id === 'plan_synthetic').toBe(true);
  const confirmation = await control(owner.request, 'checkout', { subscription_id: sub.subscription_id });
  expect((await result(await owner.call('POST', '/billing/confirm', confirmation))).status).toBe('processing');
  expect((await result(await owner.call('GET', '/billing'))).summary.locked).toBe(true);
  expect((await billingEvent(owner, sub.subscription_id, 'subscription.charged', { bad_signature: true })).http_status).toBe(400);
  for (const invalid of [{ plan_id: 'other' }, { amount: 1 }, { currency: 'USD' }]) {
    expect((await billingEvent(owner, sub.subscription_id, 'subscription.charged', invalid)).result.status).toBe('ignored');
  }
  const event_id = `synthetic-${randomUUID()}`, payment_id = `pay_${randomUUID().replaceAll('-', '')}`;
  const charged = { event_id, payment_id };
  expect((await billingEvent(owner, sub.subscription_id, 'subscription.charged', charged)).result.status).toBe('applied');
  expect((await billingEvent(owner, sub.subscription_id, 'subscription.charged', charged)).result.status).toBe('duplicate');
  await billingEvent(owner, sub.subscription_id, 'subscription.charged', { payment_id });
  expect((await snapshot(owner)).payment_count).toBe(1);
  expect((await result(await owner.call('GET', '/billing'))).summary.locked).toBe(false);
  await billingEvent(owner, sub.subscription_id, 'subscription.pending', { event_offset: -1 });
  expect((await result(await owner.call('GET', '/billing'))).summary.effective_status).toBe('active');
  await billingEvent(owner, sub.subscription_id, 'subscription.pending', { event_offset: 1 });
  const grace = (await result(await owner.call('GET', '/billing'))).summary.grace_ends_at;
  await clock(owner.request, '2030-02-03T00:00:00+00:00');
  await billingEvent(owner, sub.subscription_id, 'subscription.halted');
  expect((await result(await owner.call('GET', '/billing'))).summary.grace_ends_at).toBe(grace);
  await clock(owner.request, '2030-02-05T00:00:01+00:00');
  expect((await owner.call('GET', '/services')).status()).toBe(403);
  expect((await owner.request.get(`${API}/manage/${existing.management_token}`)).status()).toBe(200);
  await page.goto(`${DASH}/dashboard/billing`);
  await expect(page.getByText('Your account is locked until billing is resolved.', { exact: false })).toBeVisible();
  await clock(owner.request, '2030-02-05T00:00:02+00:00');
  await billingEvent(owner, sub.subscription_id, 'subscription.charged', { payment_id: `pay_${randomUUID().replaceAll('-', '')}` });
  expect((await result(await owner.call('GET', '/billing'))).summary.locked).toBe(false);
  expect((await snapshot(owner)).payment_count).toBe(2);
  expect((await result(await owner.call('POST', '/billing/cancel', {}))).status).toBe('cancel_scheduled');
  await billingEvent(owner, sub.subscription_id, 'subscription.cancelled', { event_offset: 1 });
  const paid = await result(await owner.call('GET', '/billing'));
  expect(paid.summary.locked).toBe(false);
  await clock(owner.request, paid.summary.current_period_end); await owner.login();
  expect((await result(await owner.call('GET', '/billing'))).summary.locked).toBe(true);
  expect((await owner.call('POST', '/billing/subscribe', {})).status()).toBe(200);
});

test('real cookies refresh replay CSRF reset single-use expiry and logout are enforced', async ({ page }) => {
  const owner = await createOwner(page.request);
  await clock(owner.request, '2030-01-01T01:01:00+00:00');
  await page.goto(`${DASH}/dashboard`); await page.reload();
  await expect(page.getByRole('heading', { name: 'Today', exact: true })).toBeVisible();
  const cookies = await page.context().cookies(`${API}/auth/refresh`);
  expect(cookies.filter(cookie => cookie.name.startsWith('typein_')).every(cookie => cookie.httpOnly)).toBe(true);
  const pinnedCookie = cookies.map(cookie => `${cookie.name}=${cookie.value}`).join('; ');
  const headers = { Origin: DASH, 'X-CSRF-Token': owner.csrf, Cookie: pinnedCookie };
  const refreshed = await Promise.all([owner.request.post(`${API}/auth/refresh`, { headers, data: {} }), owner.request.post(`${API}/auth/refresh`, { headers, data: {} })]);
  expect(refreshed.map(r => r.status()).sort()).toEqual([200, 409]);
  expect((await owner.request.patch(`${API}/merchant/me`, { headers: { Origin: DASH }, data: { city: 'Rejected City' } })).status()).toBe(403);
  const rejected = await owner.request.patch(`${API}/merchant/me`, { headers: { Origin: 'https://untrusted.example', 'X-CSRF-Token': owner.csrf }, data: { city: 'Rejected City' } });
  expect(rejected.status()).toBe(403); expect(rejected.headers()['access-control-allow-origin']).toBeUndefined();
  await clock(owner.request, '2030-01-01T01:01:31+00:00');
  expect((await owner.request.post(`${API}/auth/refresh`, { headers, data: {} })).status()).toBe(401);
  await owner.login();
  await page.goto(`${DASH}/forgot-password`); await page.getByLabel('Email address').fill(owner.email);
  await page.getByRole('button', { name: 'Send reset instructions' }).click();
  await expect(page.getByRole('status')).toContainText('If an active account exists');
  await control(owner.request, 'idle', {});
  const resetUrl = (await control(owner.request, 'inbox')).emails.find(mail => mail.to === owner.email && mail.reset_url).reset_url;
  const nextPassword = randomUUID() + randomUUID();
  await page.goto(resetUrl); await expect(page).toHaveURL(`${DASH}/reset-password`);
  await page.getByLabel('New password', { exact: true }).fill(nextPassword);
  await page.getByLabel('Confirm new password').fill(nextPassword);
  await page.getByRole('button', { name: 'Save new password' }).click();
  await expect(page.getByRole('status')).toContainText('Password updated');
  await page.goto(resetUrl); await page.getByLabel('New password', { exact: true }).fill(nextPassword);
  await page.getByLabel('Confirm new password').fill(nextPassword); await page.getByRole('button', { name: 'Save new password' }).click();
  await expect(page.getByRole('alert')).toContainText('invalid or expired');
  expect((await owner.request.post(`${API}/auth/login`, { data: { email: owner.email, password: owner.password }, headers: { Origin: DASH } })).status()).toBe(401);
  owner.password = nextPassword;
  const newAuth = await result(await owner.request.post(`${API}/auth/login`, { data: { email: owner.email, password: nextPassword }, headers: { Origin: DASH } }));
  owner.csrf = newAuth.csrf_token;
  await result(await owner.request.post(`${API}/auth/forgot-password`, { data: { email: owner.email }, headers: { Origin: DASH } })); await control(owner.request, 'idle', {});
  const expired = (await control(owner.request, 'inbox')).emails.filter(mail => mail.to === owner.email && mail.reset_url).at(-1).reset_url;
  await clock(owner.request, '2030-01-01T01:31:31+00:00');
  const token = new URLSearchParams(new URL(expired).hash.slice(1)).get('token');
  expect((await owner.request.post(`${API}/auth/reset-password`, { headers: { Origin: DASH }, data: { token, password: randomUUID() } })).status()).toBe(400);
  await result(await owner.call('POST', '/auth/logout', {}), 204);
  expect((await owner.request.get(`${API}/auth/me`, { headers: { Origin: DASH } })).status()).toBe(401);
});

test('creation burst reminder ledger and public SEO/deep links meet their actual contracts', async ({ page }) => {
  const owner = await createOwner(page.request);
  for (let attempt = 0; attempt < 10; attempt++) expect((await owner.request.post(`${API}/bookings/initiate`, { data: {} })).status()).toBe(400);
  const limited = await owner.request.post(`${API}/bookings/initiate`, { data: {} });
  expect(limited.status()).toBe(429); expect(Number(limited.headers()['retry-after']) > 0).toBe(true);
  expect((await owner.request.get(`${API}/storefront/${owner.merchant.slug}`)).status()).toBe(200);
  for (const now of ['2030-01-05T00:00:00+00:00', '2030-01-07T00:00:00+00:00', '2030-01-08T00:00:00+00:00']) {
    await clock(owner.request, now);
    const first = await control(owner.request, 'reminders', {}), repeated = await control(owner.request, 'reminders', {});
    expect(first.sent > 0 && repeated.sent === 0).toBe(true);
  }
  const mail = (await control(owner.request, 'inbox')).emails;
  expect(mail.some(row => row.subject.includes('3 days')) && mail.some(row => row.subject.includes('tomorrow')) && mail.some(row => row.subject.includes('has ended'))).toBe(true);
  await page.goto(`/${owner.merchant.slug}`);
  await expect(page.locator('meta[property="og:title"]')).toHaveAttribute('content', owner.merchant.business_name);
  const json = JSON.parse(await page.locator('script[type="application/ld+json"]').textContent());
  expect(json['@type']).toBe('LocalBusiness');
  const sitemap = await page.request.get(`${STORE}/sitemap.xml`), robots = await page.request.get(`${STORE}/robots.txt`);
  expect(sitemap.status()).toBe(200); expect((await sitemap.text()).includes(`/${owner.merchant.slug}`)).toBe(true);
  expect((await robots.text()).includes('Disallow: /manage/')).toBe(true);
  expect((await page.request.get(`${STORE}/booking/synthetic-retired`)).status()).toBe(404);
});

test('reserved names draft privacy and simultaneous slug choices are enforced by PostgreSQL', async ({ page, browser }) => {
  const other = await browser.newContext();
  restrictRequests(other.request);
  try {
    const signup = async request => result(await request.post(`${API}/auth/signup`, { headers: { Origin: DASH },
      data: { email: `synthetic-${randomUUID()}@example.com`, password: randomUUID() + randomUUID() } }), 201);
    const first = await signup(page.request), second = await signup(other.request);
    expect((await page.request.get(`${API}/storefront/${first.merchant.slug}`)).status()).toBe(404);
    for (const slug of ['shipping-policy', 'refund-policy', 'app', 'api', 'dashboard', 'manage']) {
      expect((await result(await page.request.get(`${API}/auth/slug-available?slug=${slug}`))).available).toBe(false);
    }
    const slug = `synthetic-${randomUUID().slice(0, 8)}`;
    const identity = { business_name: 'Synthetic Identity', owner_name: 'Synthetic Owner', phone_number: '9000000001', city: 'Chennai', business_vertical: 'SALON', slug };
    const choices = await Promise.all([[page.request, first], [other.request, second]].map(([request, auth]) => request.post(`${API}/onboarding/identity`, { data: identity, headers: { Origin: DASH, 'X-CSRF-Token': auth.csrf_token } })));
    expect(choices.map(response => response.status()).sort()).toEqual([200, 409]);
    const rejected = choices.find(response => response.status() === 409);
    expect((await rejected.json()).error.code).toBe('RESOURCE_CONFLICT');
  } finally { await other.close(); }
});

test('legacy conflicting policy keeps old link behavior until the explicit owner choice', async ({ page }) => {
  const owner = await createOwner(page.request);
  await result(await owner.call('POST', '/services', { title: 'Second synthetic policy', category: 'Services', booking_mode: 'APPOINTMENT', duration_minutes: 60, price: '100', staff_member_ids: [] }), 201);
  const historical = await control(owner.request, 'legacy-policy-fixture', { merchant_id: owner.merchant.id });
  owner.service = (await result(await owner.call('GET', '/services'))).find(service => service.id === historical.cancel_service_id);
  const policy = await result(await owner.call('GET', '/merchant/me/change-policy'));
  expect(policy.requires_owner_choice && policy.change_cutoff_hours === null).toBe(true);
  const booking = await book(owner);
  await clock(owner.request, '2030-01-06T04:30:00+00:00');
  const url = `${API}/manage/${booking.management_token}`;
  const before = await result(await owner.request.get(url));
  expect(before.policy_transition && !before.can_cancel && before.can_reschedule).toBe(true);
  await result(await owner.call('PATCH', '/merchant/me', { change_cutoff_hours: 12 }));
  const after = await result(await owner.request.get(url));
  expect(!after.policy_transition && after.can_cancel && after.can_reschedule).toBe(true);
  expect((await result(await owner.call('GET', '/services'))).every(service => service.cancel_cutoff_hours === 12 && service.reschedule_cutoff_hours === 12)).toBe(true);
});

test('pilot shared sender rejects stale and echo events and coalesces concurrent inbound messages',async ({page})=>{
  expect(await control(page.request,'inbound-probe',{})).toEqual({before:0,after:1,codes:Array(6).fill(200)});
});

test('pilot UPI review expiry rejection recovery and disclosed retention', async ({page})=>{
  const owner=await createOwner(page.request,{advance:'25'});
  const api=(id,op,data={})=>owner.call('POST',`/merchants/me/bookings/${id}/${op}`,data);
  const all=async()=>result(await owner.call('GET','/merchants/me/bookings?period=all'));
  await result(await owner.call('PATCH','/merchant/me',{retain_advance:true}));
  expect((await publicBooking(owner)).status()).toBe(400);
  const hold=await book(owner,{retention_acknowledged:true,customer_note:'quiet room'});
  expect(Date.parse(hold.hold_expires_at)-Date.parse(hold.server_now)).toBe(900000);
  const id=await bookingId(owner,hold.booking_reference);
  const recovery=await api(id,'manage-link');
  expect(recovery.headers()['cache-control']).toBe('no-store');
  const recoveryPath=new URL((await result(recovery)).url).pathname;
  const listing=await all();
  expect(listing.items[0].customer_note).toBe('quiet room');
  expect(/management_token|token_hash|\/manage\/|public_booking_token/.test(JSON.stringify(listing))).toBe(false);
  expect((await claim(owner,hold)).booking_status).toBe('PAYMENT_UNDER_REVIEW');
  await clock(owner.request,'2030-01-01T02:00:00+00:00');
  await owner.login();
  expect((await result(await owner.request.get(API+recoveryPath))).booking_status).toBe('PAYMENT_UNDER_REVIEW');
  expect((await owner.request.get(API+recoveryPath+'/calendar')).status()).toBe(409);
  await result(await api(id,'payment/received',{received:true}));
  expect((await result(await owner.request.get(API+recoveryPath))).booking_status).toBe('CONFIRMED');
  await result(await owner.request.post(`${API}/manage/${hold.management_token}/cancel`));
  expect((await all()).items[0].can_retain).toBe(true);
  await result(await api(id,'refund-resolution',{outcome:'retained',note:'agreed',owner_attested:true}));
  expect((await all()).items[0].refund_due).toBe(false);
  const manual=await result(await owner.call('POST','/bookings/manual',intent(owner,{turnstile_token:undefined})),201);
  expect(manual.management_token).toBeNull();
  expect(Date.parse(manual.hold_expires_at)-Date.parse(manual.server_now)).toBe(1800000);
  const url=new URL((await result(await api(manual.owner_booking_id,'manage-link'))).url);
  await result(await owner.request.post(API+url.pathname+'/payment-claim',{data:{}}));
  await result(await api(manual.owner_booking_id,'payment/not-received'));
  const again=await book(owner,{retention_acknowledged:true,customer_phone:'9000000004'});
  const next=await bookingId(owner,again.booking_reference);
  await result(await api(next,'payment/received',{received:true}));
  await result(await api(next,'payment/balance',{received:true}));
  await result(await api(next,'cancel'));
  expect((await api(next,'refund-resolution',{owner_attested:true,outcome:'retained'})).status()).toBe(409);
});

test('pilot service edit and same phone preserve history, slug locks and attendance correction expires',async ({page})=>{
  // Start a day later, so the 7-day trial is still open 24 hours after the visit.
  await clock(page.request,'2030-01-02T00:00:00+00:00');
  const owner=await createOwner(page.request);
  const call=owner.call;
  const slug='new-'+randomUUID().slice(0,10);
  await result(await call('PATCH','/merchant/me',{slug,area:'Central',maps_url:'https://maps.app.goo.gl/sample'}));
  const first=await book(owner,{customer_name:'First visitor'});
  expect((await call('PATCH','/merchant/me',{slug:slug+'x'})).status()).toBe(409);
  await result(await call('PATCH',`/services/${owner.service.id}`,{title:'Changed service',price:'175',duration_minutes:30}));
  await book(owner,{start_time:'12:00',customer_name:'Second visitor'});
  const list=await result(await call('GET','/merchants/me/bookings?period=all'));
  const [original,second]=list.items;
  expect([original.customer_name,original.service_title,Number(original.total_amount)]).toEqual(['First visitor','Synthetic service',100]);
  expect([second.customer_name,second.service_title,Number(second.total_amount)]).toEqual(['Second visitor','Changed service',175]);
  const url=`${API}/manage/${first.management_token}`;
  await result(await owner.request.post(url+'/reschedule',{data:{new_booking_date:DAY,new_start_time:'14:00'}}));
  expect((await result(await owner.request.get(url))).end_time.slice(0,5)).toBe('15:00');
  const mark=(attended,confirm_correction=false)=>call('POST',`/merchants/me/bookings/${original.id}/attendance`,{attended,confirm_correction});
  await clock(owner.request,'2030-01-07T12:00:00+00:00');await owner.login();
  await result(await mark(false));
  expect((await mark(true)).status()).toBe(409);
  await result(await mark(true,true));
  const customers=await result(await call('GET','/merchants/me/customers'));
  expect([customers.items[0].attended_count,customers.items[0].no_show_count]).toEqual([1,0]);
  await clock(owner.request,'2030-01-08T12:00:00+00:00');await owner.login();
  expect((await mark(false,true)).status()).toBe(409);
});

test('pilot teacher change with capacity keeps the existing class at the same time',async ({page})=>{
  const owner=await createOwner(page.request,{mode:'BATCH'});
  await book(owner);
  const draft={kind:'CHANGE_SESSION',booking_date:DAY,batch_schedule_id:owner.batches[0].id,
    replace_teacher:true,new_staff_member_id:null,max_capacity:1};
  const change=await exception(owner,draft);
  expect(change.preview.keep_bookings).toBe(true);
  expect((await result(await change.confirm())).kept).toBe(1);
  expect((await snapshot(owner)).bookings[0].status).toBe('CONFIRMED');
});

test('pilot solo setup starts trial at finish, enforces all UPI edits and staff conflicts',async ({page})=>{
  const owner=await createOwner(page.request,{solo:true});
  const call=owner.call;
  expect(owner.service.staff_member_ids).toHaveLength(1);
  const path='/services/'+owner.service.id;
  const advance={advance_token_amount:'25'};
  const other={title:'Facial',category:'Services',booking_mode:'APPOINTMENT',price:'100',
    duration_minutes:60,staff_member_ids:owner.service.staff_member_ids};
  expect((await call('POST','/services',{...other,...advance})).status()).toBe(400);
  expect((await call('PATCH',path,advance)).status()).toBe(400);
  const upi={upi_id:'synthetic@upi',upi_payee_name:'Synthetic'};
  await result(await call('PATCH','/merchant/me',upi));
  const extra=await result(await call('POST','/services',{...other,...advance}),201);
  const clear=()=>call('PATCH','/merchant/me',{upi_id:null,upi_payee_name:null});
  const blocked=await clear();
  expect(blocked.status()).toBe(409);
  expect((await blocked.json()).error.message).toContain('Facial');
  expect((await call('PATCH','/merchant/me',{upi_id:'invalid'})).status()).toBe(400);
  const edit=data=>call('PATCH','/services/'+extra.id,data);
  await result(await edit({is_active:false}));
  await result(await clear());
  expect((await edit({is_active:true})).status()).toBe(400);
  await result(await edit({is_active:true,advance_token_amount:'0'}));
  await book(owner);
  expect((await publicBooking(owner,{service_id:extra.id,customer_phone:'9000000010'})).status()).toBe(409);
});
