import { test, expect } from './fixtures.mjs';
import { API, STORE, createOwner, book, bookingId, result, control, snapshot } from '../full/helpers.mjs';

async function setupPair(page, browser) {
  const a = await createOwner(page.request);
  const context = await browser.newContext();
  const b = await createOwner(context.request, { vertical: 'YOGA_DANCE', mode: 'BATCH' });
  for (const [index, owner] of [a, b].entries()) {
    owner.merchant = await result(await owner.call('PATCH', '/merchant/me', {
      business_name: `Synthetic Business ${index ? 'Beta' : 'Alpha'}`, phone_number: `900000001${index}`,
      timezone: index ? 'Asia/Dubai' : 'Asia/Kolkata',
    }));
    owner.service = await result(await owner.call('PATCH', `/services/${owner.service.id}`, { title: `Synthetic ${index ? 'Beta Class' : 'Alpha Appointment'}` }));
  }
  return { a, b, context };
}

test('shared sender keeps same-phone bookings template parameters links consent and receipts tenant-scoped', async ({ page, browser }) => {
  const { a, b, context } = await setupPair(page, browser);
  try {
    const bookings = [];
    for (const owner of [a, b]) bookings.push(await book(owner, { whatsapp_consent: true }));
    await control(a.request, 'idle', {});
    let inbox = await control(a.request, 'inbox');
    for (const [index, owner] of [a, b].entries()) {
      const booking = bookings[index], saved = await snapshot(owner);
      expect(saved.bookings.length).toBe(1); expect(saved.logs.length).toBe(2);
      expect(saved.logs.every(log => log.booking_id === saved.bookings[0].id)).toBe(true);
      const customer = inbox.messages.find(message => message.id === saved.logs.find(row => row.template === 'booking_confirmation_v1').provider_id);
      expect(customer.recipient === '919000000002' && customer.language === 'en').toBe(true);
      expect(JSON.stringify(customer.parameters) === JSON.stringify([owner.service.title, owner.merchant.business_name,
        '07 Jan 2030, 10:00 AM', `${STORE}/manage/${booking.management_token}`])).toBe(true);
      const alert = inbox.messages.find(message => message.id === saved.logs.find(row => row.template === 'owner_new_booking_v1').provider_id);
      expect(alert.recipient === `91900000001${index}`).toBe(true);
      expect(JSON.stringify(alert.parameters) === JSON.stringify(['Synthetic Customer', owner.service.title, '07 Jan 2030, 10:00 AM', 'Pay at venue', 'https://app.typein.co/'])).toBe(true);
    }
    // Rescheduling remains in merchant-local wall time for each timezone, with its own manage token.
    for (const [index, owner] of [a, b].entries()) {
      const booking = bookings[index];
      const payload = owner.service.booking_mode === 'BATCH'
        ? { new_booking_date: '2030-01-14', new_start_time: '10:00', new_batch_schedule_id: owner.batches[0].id }
        : { new_booking_date: '2030-01-08', new_start_time: '11:00' };
      await result(await owner.request.post(`${API}/manage/${booking.management_token}/reschedule`, { data: payload }));
    }
    await control(a.request, 'idle', {});
    inbox = await control(a.request, 'inbox');
    for (const [index, owner] of [a, b].entries()) {
      const message = inbox.messages.find(row => row.template === 'reschedule_confirmation_v1' && row.parameters[1] === owner.merchant.business_name);
      expect(JSON.stringify(message.parameters) === JSON.stringify([owner.service.title, owner.merchant.business_name,
        index ? '14 Jan 2030, 10:00 AM' : '08 Jan 2030, 11:00 AM', `${STORE}/manage/${bookings[index].management_token}`])).toBe(true);
    }
    await result(await a.request.post(`${API}/manage/${bookings[0].management_token}/cancel`));
    await result(await b.call('POST', `/merchants/me/bookings/${await bookingId(b, bookings[1].booking_reference)}/cancel`));
    await control(a.request, 'idle', {});
    inbox = await control(a.request, 'inbox');
    expect(inbox.messages.some(row => row.template === 'booking_cancelled_v1' &&
      JSON.stringify(row.parameters) === JSON.stringify([a.service.title, a.merchant.business_name, '08 Jan 2030, 11:00 AM', `${STORE}/${a.merchant.slug}`]))).toBe(true);
    expect(inbox.messages.some(row => row.template === 'booking_cancelled_by_business_v1' &&
      JSON.stringify(row.parameters) === JSON.stringify([b.merchant.business_name, b.service.title, '14 Jan 2030, 10:00 AM', `${STORE}/${b.merchant.slug}`]))).toBe(true);
    expect(inbox.messages.some(row => row.template === 'owner_booking_changed_v1' && row.recipient === '919000000010' &&
      JSON.stringify(row.parameters) === JSON.stringify(['Synthetic Customer', a.service.title, 'Cancelled by customer', 'https://app.typein.co/']))).toBe(true);
    const aLog = (await snapshot(a)).logs[0], bBefore = await snapshot(b);
    await control(a.request, 'whatsapp-status', { id: aLog.provider_id, status: 'delivered' });
    expect((await control(a.request, 'whatsapp-status', { id: aLog.provider_id, status: 'delivered' })).result.status).toBe('duplicate');
    expect((await snapshot(a)).logs.find(row => row.provider_id === aLog.provider_id).status).toBe('delivered');
    expect(JSON.stringify((await snapshot(b)).logs) === JSON.stringify(bBefore.logs)).toBe(true);
    const noConsent = await book(a, { start_time: '12:00', whatsapp_consent: false });
    await control(a.request, 'idle', {});
    const noConsentState = await snapshot(a);
    const added = noConsentState.logs.filter(row => row.booking_id === noConsentState.bookings.find(row => row.reference === noConsent.booking_reference).id);
    expect(added.length === 1 && added[0].template === 'owner_new_booking_v1').toBe(true);
  } finally { await context.close(); }
});

test('shared sender paused rate-limited and rejected sends remain bounded without crossing owner fallbacks', async ({ page, browser }, info) => {
  const { a, b, context } = await setupPair(page, browser);
  try {
    for (const [code, attempts, start_time] of [[132015, 1, '10:00'], [130429, 3, '11:00'], [131026, 1, '12:00']]) {
      await control(a.request, 'provider-mode', { whatsapp_error_code: code });
      const booking = await book(a, { start_time, whatsapp_consent: true });
      await control(a.request, 'idle', {});
      const saved = await snapshot(a), id = saved.bookings.find(row => row.reference === booking.booking_reference).id;
      expect(saved.bookings.find(row => row.id === id).status).toBe('CONFIRMED');
      const logs = saved.logs.filter(row => row.booking_id === id);
      expect(logs.length).toBe(2);
      expect(logs.every(row => row.status === 'failed' && row.attempts === attempts)).toBe(true);
      const inbox = await control(a.request, 'inbox');
      expect(inbox.emails.every(mail => mail.to === a.email)).toBe(true);
      expect((await snapshot(b)).logs.length).toBe(0);
    }
    const inbox = await control(a.request, 'inbox');
    info.annotations.push({ type: 'typein-metric', description: JSON.stringify({ name: 'send_attempts', value: inbox.whatsapp_attempts.length }) });
    expect(inbox.emails.length).toBe(3);
    expect(inbox.whatsapp_attempts.length).toBe(10); // two recipients x (1 + 3 + 1)
    await control(a.request, 'provider-mode', {});
    await book(b, { whatsapp_consent: true }); await control(b.request, 'idle', {});
    const recovered = (await snapshot(b)).logs;
    expect(recovered.length).toBe(2);
    expect(recovered.every(row => row.status === 'sent' && row.attempts === 1)).toBe(true);
    expect((await control(b.request, 'inbox')).emails.every(mail => mail.to !== b.email)).toBe(true);
  } finally { await context.close(); }
});
