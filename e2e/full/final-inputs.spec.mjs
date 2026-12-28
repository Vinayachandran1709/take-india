import { randomUUID } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { test, expect } from '../acceptance/fixtures.mjs';
import { API, DASH, STORE, DAY, createOwner, result, book, publicBooking, control, snapshot, clock, bookingId } from './helpers.mjs';
import { fillTime } from '../time-input.mjs';

test('blank booking date and one optional generic note require an explicit disclosed submission', async ({ page }) => {
  const owner = await createOwner(page.request);
  const field = await result(await owner.call('POST', `/services/${owner.service.id}/custom-fields`, {
    field_label: 'Anything we should know?', field_type: 'TEXT', is_required: true,
  }), 201);
  expect(field.is_required).toBe(false);
  const calls = [];
  page.on('request', request => { if (new URL(request.url()).pathname.endsWith('/available-slots')) calls.push(request); });
  await page.goto(`${STORE}/${owner.merchant.slug}/services/${owner.service.id}`);
  await expect(page.getByLabel('Booking date', { exact: true })).toHaveValue('');
  await expect(page.getByText('No times left on this date. Please choose another date.', { exact: true })).toHaveCount(0);
  expect(calls.length).toBe(0);
  const note = page.getByLabel('Anything we should know? (optional)', { exact: true });
  await expect(note).toHaveCount(1); expect(await note.getAttribute('required')).toBeNull();
  await expect(page.getByLabel('Note for the business (optional)')).toHaveCount(0);
  const offers = page.getByRole('checkbox', { name: /reminders and offers on WhatsApp/ });
  await expect(page.getByRole('checkbox', { name: /WhatsApp/ })).toHaveCount(1);
  await expect(offers).not.toBeChecked();
  await expect(page.getByText(/can message you on WhatsApp about this booking/)).toBeVisible();
  await page.getByLabel('Booking date', { exact: true }).fill(DAY);
  await page.getByRole('button', { name: '10:00 AM', exact: true }).click();
  await page.getByLabel('Full name').fill('Synthetic Input Customer');
  await page.getByLabel('Mobile number').fill('9000000002');
  const submitted = page.waitForResponse(response => response.url() === `${API}/bookings/initiate` && response.request().method() === 'POST');
  await page.getByRole('button', { name: 'Confirm booking', exact: true }).click();
  const saved = await result(await submitted, 201);
  expect(saved.booking_status).toBe('CONFIRMED');
  await control(page.request, 'idle', {});
  expect((await snapshot(owner)).logs.map(row => row.template).sort()).toEqual(['owner_new_booking_v1']);
});

test('no customer cancellation keeps rescheduling and internally assigned staff with no public names', async ({ page, browser }) => {
  const owner = await createOwner(page.request);
  const member = await result(await owner.call('POST', '/staff', { name: 'Internal Synthetic Professional' }), 201);
  await result(await owner.call('PATCH', `/services/${owner.service.id}`, { staff_member_ids: [member.id] }));
  await result(await owner.call('PATCH', '/merchant/me', { customer_cancellations_allowed: false, show_staff_to_customers: false }));
  const slots = await result(await page.request.get(`${API}/storefront/${owner.merchant.slug}/available-slots?service_id=${owner.service.id}&date=${DAY}`));
  expect(slots.available_slots.some(slot => slot.available)).toBe(true);
  expect(slots.available_slots.every(slot => !slot.available_staff.length && !slot.teacher_name)).toBe(true);
  const internalResponse = await owner.call('GET', `/merchants/me/available-slots?service_id=${owner.service.id}&date=${DAY}`);
  expect(internalResponse.headers()['cache-control']).toBe('no-store');
  const internal = await result(internalResponse);
  expect(internal.available_slots.some(slot => slot.available_staff.some(item => item.id === member.id))).toBe(true);
  const stranger = await browser.newContext();
  try {
    expect((await stranger.request.get(`${API}/merchants/me/available-slots?service_id=${owner.service.id}&date=${DAY}`)).status()).toBe(401);
    const outsider = await createOwner(stranger.request);
    expect((await outsider.call('GET', `/merchants/me/available-slots?service_id=${owner.service.id}&date=${DAY}`)).status()).toBe(404);
  } finally { await stranger.close(); }
  const forged = await publicBooking(owner, { staff_member_id: member.id });
  expect(forged.status()).toBe(400);
  const saved = await book(owner);
  const managed = await result(await page.request.get(`${API}/manage/${saved.management_token}`));
  expect(managed.can_cancel).toBe(false); expect(managed.can_reschedule).toBe(true);
  expect((await page.request.post(`${API}/manage/${saved.management_token}/cancel`)).status()).toBe(400);
  const list = await result(await owner.call('GET', '/merchants/me/bookings?period=all'));
  expect(list.items[0].staff_member_id).toBe(member.id);
  await page.goto(`${STORE}/${owner.merchant.slug}/services/${owner.service.id}?date=${DAY}`);
  await expect(page.getByText(/Customer cancellation is unavailable/)).toBeVisible();
  await page.getByRole('button', { name: '11:00 AM', exact: true }).click();
  await expect(page.getByRole('combobox', { name: /Preferred professional/ })).toHaveCount(0);
  expect((await page.locator('body').innerText()).includes(member.name)).toBe(false);
  await result(await owner.call('POST', `/merchants/me/bookings/${await bookingId(owner, saved.booking_reference)}/cancel`, {}));
  expect((await snapshot(owner)).bookings[0].status).toBe('CANCELLED');
  const second = await result(await owner.call('POST','/staff',{name:'Another Synthetic Professional'}),201);
  await result(await owner.call('PATCH','/services/'+owner.service.id,{staff_member_ids:[member.id, second.id]}));
  await page.goto(`${DASH}/dashboard/bookings`);
  await page.getByRole('button',{name:'Quick add',exact:true}).first().click();
  const manual = page.getByRole('dialog',{name:'Quick add'});
  await manual.getByRole('button',{name:owner.service.title,exact:true}).click();
  await manual.getByRole('button',{name:'Pick a day',exact:true}).click();
  await manual.getByLabel('Date',{exact:true}).fill(DAY);
  await manual.getByRole('button',{name:/10:00 AM/}).first().click();
  await manual.getByRole('combobox', { name: /^Staff/ }).selectOption({ label: member.name });
  await expect(manual.getByRole('combobox', { name: /^Staff/ })).toHaveValue(member.id);
});

test('owner and private-link withdrawals are tenant-scoped idempotent and stop future customer updates', async ({ page, browser }) => {
  const owner = await createOwner(page.request);
  const saved = await book(owner, { whatsapp_consent: true });
  const id = await bookingId(owner, saved.booking_reference);
  await control(page.request, 'idle', {});
  const baselineLogs = (await snapshot(owner)).logs;
  const baseline = baselineLogs.length;
  const counts = rows => rows.reduce((totals, row) => {
    totals[row.template] = (totals[row.template] ?? 0) + 1;
    return totals;
  }, {});
  const before = counts(baselineLogs);
  expect(before.booking_confirmation_v1).toBeUndefined();
  expect((await result(await owner.call('GET', '/merchants/me/message-tasks'))).total).toBe(1);
  expect(before.owner_new_booking_v1).toBe(1);
  const otherContext = await browser.newContext();
  try {
    const outsider = await createOwner(otherContext.request);
    expect((await outsider.call('POST', `/merchant/bookings/${id}/whatsapp/stop`, {})).status()).toBe(404);
  } finally { await otherContext.close(); }
  for (let n = 0; n < 2; n++) expect((await result(await owner.call('POST', `/merchant/bookings/${id}/whatsapp/stop`, {}))).whatsapp_updates_enabled).toBe(false);
  const rows = await result(await owner.call('GET', '/merchants/me/bookings?period=all'));
  expect(rows.items[0].can_message).toBe(false);
  expect((await result(await owner.call('GET', '/merchants/me/message-tasks'))).total).toBe(0);
  await result(await page.request.post(`${API}/manage/${saved.management_token}/reschedule`, { data: { new_booking_date: DAY, new_start_time: '11:00' } }));
  await control(page.request, 'idle', {});
  const afterReschedule = (await snapshot(owner)).logs;
  expect(afterReschedule.length).toBe(baseline + 1);
  expect(counts(afterReschedule)).toEqual({ ...before,
    owner_booking_changed_v1: (before.owner_booking_changed_v1 ?? 0) + 1 });
  expect((await page.request.post(`${API}/manage/${'a'.repeat(64)}/whatsapp/stop`)).status()).toBe(404);
  await page.goto(`${STORE}/manage/${saved.management_token}`);
  await expect(page.getByRole('button', { name: 'Stop WhatsApp messages from ' + owner.merchant.business_name, exact: true })).toHaveCount(0);
  expect((await result(await page.request.get(API + '/manage/' + saved.management_token))).whatsapp_updates_enabled).toBe(false);
  for (let n = 0; n < 2; n++) await result(await page.request.post(`${API}/manage/${saved.management_token}/whatsapp/stop`));
  await result(await page.request.post(`${API}/manage/${saved.management_token}/cancel`));
  await control(page.request, 'idle', {});
  const finalLogs = (await snapshot(owner)).logs;
  expect(finalLogs.length).toBe(baseline + 2);
  expect(counts(finalLogs)).toEqual({ ...before,
    owner_booking_changed_v1: (before.owner_booking_changed_v1 ?? 0) + 2 });
  expect(finalLogs.filter(row => row.template === 'booking_confirmation_v1').length).toBe(0);
  expect(finalLogs.filter(row => ['reschedule_confirmation_v1', 'booking_cancelled_v1'].includes(row.template)).length).toBe(0);
});

test('inactive schedule identity is reusable while historical bookings and future guards survive', async ({ page }, info) => {
  const owner = await createOwner(page.request, { mode: 'BATCH' });
  const loaded = page.waitForResponse(response => {
    const url = new URL(response.url());
    return url.pathname.endsWith('/opening-times') && url.searchParams.has('date');
  });
  await page.goto(`${STORE}/${owner.merchant.slug}`);
  await expect(page.getByRole('button', { name:'Today',exact:true })).toHaveAttribute('aria-pressed','true');
  expect((await loaded).status()).toBe(200);
  await expect(page.getByRole('group', {name:'Class date'}).getByRole('button')).toHaveCount(7);
  const old = owner.batches[0];
  const saved = await book(owner);
  expect((await owner.call('DELETE', `/services/${owner.service.id}/batch-schedules/${old.id}`)).status()).toBe(409);
  await clock(page.request, '2030-01-08T00:00:00Z');
  await result(await owner.call('DELETE', `/services/${owner.service.id}/batch-schedules/${old.id}`), 204);
  const values = { day_of_week: old.day_of_week, start_time: old.start_time, end_time: old.end_time, max_capacity: old.max_capacity };
  const replacement = await result(await owner.call('POST', `/services/${owner.service.id}/batch-schedules`, values), 201);
  expect(replacement.id !== old.id).toBe(true);
  expect((await owner.call('POST', `/services/${owner.service.id}/batch-schedules`, values)).status()).toBe(409);
  expect((await owner.call('PATCH', `/services/${owner.service.id}/batch-schedules/${old.id}`, { is_active: true })).status()).toBe(409);
  const identities = await result(await owner.call('GET', `/services/${owner.service.id}/batch-schedules`));
  expect(identities.filter(row => row.is_active).map(row => row.id)).toEqual([replacement.id]);
  expect(identities.some(row => row.id === old.id && !row.is_active)).toBe(true);
  const observed = await snapshot(owner);
  for (const [name, value] of Object.entries(observed.conflict_observations)) {
    info.annotations.push({ type: 'typein-metric', description: JSON.stringify({ name, value }) });
  }
  expect(observed.handled_schedule_conflicts).toBe(2);
  await result(await owner.call('PATCH', `/services/${owner.service.id}/batch-schedules/${replacement.id}`, { start_time: '11:00', end_time: '12:00' }));
  const available = await result(await page.request.get(`${API}/storefront/${owner.merchant.slug}/available-slots?service_id=${owner.service.id}&date=2030-01-14`));
  expect(available.available_slots.length).toBe(1);
  expect(available.available_slots[0].start_time).toBe('11:00');
  const history = await result(await page.request.get(`${API}/manage/${saved.management_token}`));
  expect(history.start_time).toBe('10:00:00'); expect(history.booking_status).toBe('CONFIRMED');
});

test('owner edits persisted whole money and add-on minutes and resets accessible twelve-hour schedule fields', async ({ page }, info) => {
  if (info.project.name === 'mobile-chrome') await page.setViewportSize({ width: 390, height: 844 });
  const shots = path.resolve('..', 'work/final-input-screens');
  fs.mkdirSync(shots, { recursive: true });
  const owner = await createOwner(page.request);
  await result(await owner.call('PATCH', `/services/${owner.service.id}`, { appointment_options: {
    variants: [], add_ons: [{ id: randomUUID(), label: 'Extra care', price: '100', minutes: 10 }], allow_combination: false,
  } }));
  await test.step('use the existing authenticated owner session', async () => {
    await page.goto(`${DASH}/dashboard`);
    await expect(page.getByRole('navigation', { name: 'Dashboard', exact: true })).toBeVisible();
    const session = await result(await owner.call('GET', '/auth/me'));
    expect(session.id).toBe(owner.merchant.id);
  });
  await test.step('persisted whole money and typed add-on minutes', async () => {
    await page.goto(`${DASH}/dashboard/services`);
    const card = page.getByRole('article').filter({ has: page.getByRole('heading', { name: 'Synthetic service', exact: true }) });
    await expect(card.getByLabel('Price (₹)', { exact: true })).toHaveValue('100');
    await expect(card.getByRole('combobox', { name: 'How do customers pay?', exact: true })).toHaveValue('NONE');
    await expect(card.getByLabel('Advance amount (₹)', { exact: true })).toHaveCount(0);
    await card.getByText('Variants, add-ons and combinations', { exact: true }).click();
    const price = card.getByLabel('Additional price (₹)', { exact: true });
    await expect(price).toHaveValue('100'); await price.hover(); await page.mouse.wheel(0, 100); await expect(price).toHaveValue('100');
    const minutes = card.getByLabel('Extra minutes', { exact: true });
    await minutes.fill(''); await expect(minutes).toHaveValue(''); await minutes.fill('30');
    const savedOptions = page.waitForResponse(response => response.url() === `${API}/services/${owner.service.id}` && response.request().method() === 'PATCH');
    await card.getByRole('button', { name: 'Save service options', exact: true }).click();
    expect((await result(await savedOptions)).appointment_options.add_ons[0].minutes).toBe(30);
    await page.reload();
    await card.getByText('Variants, add-ons and combinations', { exact: true }).click();
    await expect(card.getByLabel('Extra minutes', { exact: true })).toHaveValue('30');
    await page.screenshot({ path: path.join(shots, `services-${info.project.name}.png`), fullPage: true });
  });
  await test.step('canonical noon entry and native form reset', async () => {
    await result(await owner.call('POST', '/services', { title: 'Input test class', category: 'Classes', booking_mode: 'BATCH', price: '100', max_capacity: 3 }), 201);
    await page.goto(`${DASH}/dashboard/schedules`);
    await page.getByRole('button',{name:'Add a weekly class',exact:true}).click();
    const form = page.getByRole('dialog',{name:'Add a weekly class'});
    await fillTime(form, 'start', '12:00'); await fillTime(form, 'end', '13:00');
    await form.getByLabel('Capacity', { exact: true }).fill('3');
    expect(await form.locator('input[name="start"]').inputValue()).toBe('12:00');
    const added = page.waitForResponse(response => response.url().endsWith('/batch-schedules') && response.request().method() === 'POST');
    await form.getByRole('button', { name: 'Add schedule', exact: true }).click(); await result(await added, 201);
    await expect(form).toHaveCount(0);
    await page.getByRole('button',{name:'Add a weekly class',exact:true}).click();
    await expect(form.getByRole('textbox', { name: 'start hour', exact: true })).toHaveValue('');
    await expect(form.locator('input[name="start"]')).toHaveValue('');
    await form.getByRole('button',{name:'Close',exact:true}).click();
  });
  await test.step('responsive twelve-hour weekly hours', async () => {
    await page.goto(`${DASH}/dashboard/settings`);
    await expect(page.getByRole('textbox', { name: 'Monday opens hour', exact: true })).toHaveValue('10');
    await expect(page.getByRole('combobox', { name: 'Monday opens AM or PM', exact: true })).toHaveValue('AM');
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await page.screenshot({ path: path.join(shots, `settings-${info.project.name}.png`), fullPage: true });
  });
});
