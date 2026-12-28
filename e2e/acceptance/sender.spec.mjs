import { test, expect } from './fixtures.mjs';
import { API, DASH, STORE, createOwner, book, bookingId, result, control, snapshot, verifyAlertPhone, clock } from '../full/helpers.mjs';

async function setupPair(page, browser) {
  const a = await createOwner(page.request);
  const context = await browser.newContext();
  const b = await createOwner(context.request, { vertical: 'YOGA_DANCE', mode: 'BATCH' });
  for (const [index, owner] of [a, b].entries()) {
    owner.merchant = await result(await owner.call('PATCH', '/merchant/me', {
      business_name: `Synthetic Business ${index ? 'Beta' : 'Alpha'}`, phone_number: `900000001${index}`,
      timezone: index ? 'Asia/Dubai' : 'Asia/Kolkata',
    }));
    await verifyAlertPhone(owner, `900000001${index}`);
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
      const saved = await snapshot(owner);
      expect(saved.bookings.length).toBe(1); expect(saved.logs.length).toBe(1);
      expect(saved.logs.every(log => log.booking_id === saved.bookings[0].id)).toBe(true);
      const drafts = await result(await owner.call('GET', '/merchants/me/message-tasks'));
      expect(drafts.items.map(task => [task.booking_id, task.kind])).toEqual([[saved.bookings[0].id, 'CONFIRMED']]);
      const draft = await result(await owner.call('POST', `/merchants/me/bookings/${saved.bookings[0].id}/message-preview`, { kind: 'CONFIRMED' }));
      expect(draft.text).toContain(owner.merchant.business_name);
      expect(draft.text).toContain(owner.service.title);
      expect(draft.text).toContain('Mon, 7 Jan, 10:00 AM');
      const link = draft.text.split('View or change your booking: ')[1];
      expect(link.startsWith(STORE + '/manage/') && link !== STORE + '/manage/' + bookings[index].management_token).toBe(true);
      expect((await owner.request.get(link.replace(STORE, API))).status()).toBe(200);
      expect(inbox.messages.some(message => message.recipient === '919000000002')).toBe(false);
      const alert = inbox.messages.find(message => message.id === saved.logs.find(row => row.template === 'owner_new_booking_v1').provider_id);
      expect(alert.recipient === `91900000001${index}`).toBe(true);
      expect(JSON.stringify(alert.parameters) === JSON.stringify(['Synthetic Customer', owner.service.title, 'Mon, 7 Jan, 10:00 AM', '₹100, pay at visit', `${DASH}/dashboard/bookings/${saved.bookings[0].id}`])).toBe(true);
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
      const message = inbox.messages.find(row => row.template === 'owner_booking_changed_v1' && row.recipient === `91900000001${index}`);
      expect(message.parameters.slice(0, 3)).toEqual(['Synthetic Customer', owner.service.title,
        index ? 'Moved to Mon, 14 Jan, 10:00 AM' : 'Moved to Tue, 8 Jan, 11:00 AM']);
      expect((await result(await owner.call('GET', '/merchants/me/message-tasks'))).total).toBe(0);
      expect((await owner.request.get(`${API}/manage/${bookings[index].management_token}`)).status()).toBe(200);
    }
    await result(await a.request.post(`${API}/manage/${bookings[0].management_token}/cancel`));
    await result(await b.call('POST', `/merchants/me/bookings/${await bookingId(b, bookings[1].booking_reference)}/cancel`));
    await control(a.request, 'idle', {});
    inbox = await control(a.request, 'inbox');
    expect(inbox.messages.every(row => ['owner_new_booking_v1', 'owner_booking_changed_v1'].includes(row.template) &&
      row.recipient !== '919000000002')).toBe(true);
    expect((await result(await a.call('GET', '/merchants/me/message-tasks'))).total).toBe(0);
    const bTask = (await result(await b.call('GET', '/merchants/me/message-tasks'))).items[0];
    expect(bTask.kind).toBe('CANCELLED_BY_BUSINESS');
    expect((await a.call('POST', `/merchants/me/bookings/${bTask.booking_id}/message-preview`, { kind: bTask.kind })).status()).toBe(404);
    const cancelled = await result(await b.call('POST', `/merchants/me/bookings/${bTask.booking_id}/message-preview`, { kind: bTask.kind }));
    expect(cancelled.text).toContain(`Book another time: ${STORE}/${b.merchant.slug}`);
    const aId = await bookingId(a, bookings[0].booking_reference);
    expect(inbox.messages.some(row => row.template === 'owner_booking_changed_v1' && row.recipient === '919000000010' &&
      JSON.stringify(row.parameters) === JSON.stringify(['Synthetic Customer', a.service.title,
        'Cancelled by customer', `${DASH}/dashboard/bookings/${aId}`]))).toBe(true);
    const aLog = (await snapshot(a)).logs[0], bBefore = await snapshot(b);
    await control(a.request, 'whatsapp-status', { id: aLog.provider_id, status: 'delivered' });
    expect((await control(a.request, 'whatsapp-status', { id: aLog.provider_id, status: 'delivered' })).result.status).toBe('duplicate');
    expect((await snapshot(a)).logs.find(row => row.provider_id === aLog.provider_id).status).toBe('delivered');
    expect(JSON.stringify((await snapshot(b)).logs) === JSON.stringify(bBefore.logs)).toBe(true);
    // The existing permission is household-wide within this business. An unchecked
    // field on another booking does not revoke it. A new client has no permission.
    const returning = await book(a, { start_time: '12:00', whatsapp_consent: false });
    const noConsent = await book(a, { start_time: '13:00', customer_phone: '9000000014', whatsapp_consent: false });
    await control(a.request, 'idle', {});
    const noConsentState = await snapshot(a);
    for (const booking of [returning,noConsent]) {
      const id=noConsentState.bookings.find(row=>row.reference===booking.booking_reference).id;
      const added=noConsentState.logs.filter(row=>row.booking_id===id);
      expect(added.map(row=>row.template)).toEqual(['owner_new_booking_v1']);
    }
    const returningId = await bookingId(a, returning.booking_reference);
    const firstTimeId = await bookingId(a, noConsent.booking_reference);
    const prepared = await result(await a.call('GET', '/merchants/me/message-tasks'));
    expect(prepared.items.map(task=>[task.booking_id,task.kind])).toEqual([[returningId,'CONFIRMED']]);
    const refused=await result(await a.call('POST', '/merchants/me/bookings/'+firstTimeId+'/message-preview', {kind:'CONFIRMED'}),409);
    expect(refused.error.code).toBe('NO_CONSENT');
    const providerInbox = await control(a.request, 'inbox');
    expect(providerInbox.messages.every(message=>!['919000000002','919000000014'].includes(message.recipient))).toBe(true);
  } finally { await context.close(); }
});

test('shared sender paused rate-limited and rejected sends remain bounded without crossing owner fallbacks', async ({ page, browser }, info) => {
  const { a, b, context } = await setupPair(page, browser);
  try {
    for (const [code, attempts, start_time] of [[132015, 1, '10:00'], [130429, 5, '11:00'], [131026, 1, '12:00']]) {
      await control(a.request, 'provider-mode', { whatsapp_error_code: code });
      const booking = await book(a, { start_time, whatsapp_consent: true });
      await control(a.request, 'idle', {});
      if (code === 130429) {
        for (const time of ['00:01', '00:06', '00:36', '02:36']) {
          const activeClock = await clock(a.request, `2030-01-01T${time}:00+00:00`);
          expect(activeClock.now).toContain(time);
          const retry = await control(a.request, 'retry-owner-alerts', { merchant_id: a.merchant.id });
          expect(retry.results).toEqual([time === '02:36' ? 'emailed' : 'queued']);
        }
      }
      const saved = await snapshot(a), id = saved.bookings.find(row => row.reference === booking.booking_reference).id;
      expect(saved.bookings.find(row => row.id === id).status).toBe('CONFIRMED');
      const logs = saved.logs.filter(row => row.booking_id === id);
      expect(logs.length).toBe(1);
      expect(logs.every(row => row.status === 'failed' && row.attempts === attempts)).toBe(true);
      const inbox = await control(a.request, 'inbox');
      expect(inbox.emails.every(mail => mail.to === a.email)).toBe(true);
      expect((await snapshot(b)).logs.length).toBe(0);
    }
    const inbox = await control(a.request, 'inbox');
    info.annotations.push({ type: 'typein-metric', description: JSON.stringify({ name: 'send_attempts', value: inbox.whatsapp_attempts.length }) });
    expect(inbox.emails.length).toBe(3);
    expect(inbox.whatsapp_attempts.length).toBe(7); // one owner per booking, attempts 1 + 5 + 1
    await control(a.request, 'provider-mode', {});
    await book(b, { whatsapp_consent: true }); await control(b.request, 'idle', {});
    const recovered = (await snapshot(b)).logs;
    expect(recovered.length).toBe(1);
    expect(recovered.every(row => row.status === 'sent' && row.attempts === 1)).toBe(true);
    expect((await control(b.request, 'inbox')).emails.every(mail => mail.to !== b.email)).toBe(true);
  } finally { await context.close(); }
});
