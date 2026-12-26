import { expect, test } from '@playwright/test';
import { randomUUID } from 'node:crypto';
import safe from '../safe-diagnostics.cjs';
import { ownerRequest } from '../recover-session.mjs';

export const API = 'http://127.0.0.1:3999/api/v1';
export const DASH = 'http://127.0.0.1:3517';
export const STORE = 'http://127.0.0.1:3300';
export const DAY = '2030-01-07';
const guardedRequests = new WeakSet();
export function restrictRequests(request) {
  if (guardedRequests.has(request)) return;
  const fetch = request.fetch.bind(request);
  request.fetch = (url, options = {}) => {
    const target = new URL(url);
    if (target.protocol !== 'http:' || target.hostname !== '127.0.0.1' || target.username || target.password ||
        !['3300', '3517', '3998', '3999'].includes(target.port)) throw new Error('FULL_LOCAL=REFUSED request destination');
    return fetch(url, { ...options, maxRedirects: 0 });
  };
  guardedRequests.add(request);
}

export async function result(response, expected = 200) {
  const route = safe.routeFor(response.url()), status = response.status();
  return test.step('http-status', async step => {
    step.annotations.push({ type: 'typein-route', description: route },
      { type: 'typein-status', description: String(status) },
      { type: 'typein-expected-status', description: String(expected) });
    if (status !== expected) {
      try {
        const code = (await response.json())?.error?.code;
        // The reporter admits only its fixed application-code allowlist.
        step.annotations.push({ type: 'typein-application-code', description: typeof code === 'string' ? code : '' });
      } catch { /* Preserve the original HTTP-status failure if a response is not JSON. */ }
    }
    expect(status).toBe(expected);
    return status === 204 ? null : response.json();
  });
}
export async function control(request, path, data) {
  restrictRequests(request);
  return result(await request.fetch(`http://127.0.0.1:3998/${path}`, {
    method: data === undefined ? 'GET' : 'POST', data,
    headers: { 'X-Control-Key': process.env.TYPEIN_FULL_NONCE },
  }));
}
export async function clock(request, now) { return control(request, 'clock', { now }); }
export async function snapshot(owner) { return control(owner.request, 'snapshot', { merchant_id: owner.merchant.id }); }

export async function ownerSession(request, merchant, email, password, csrf) {
  const owner = { request, merchant, email, password, csrf };
  owner.login = async () => {
    const data = await result(await request.post(`${API}/auth/login`, { data: { email: owner.email, password: owner.password }, headers: { Origin: DASH } }));
    owner.csrf = data.csrf_token; owner.merchant = data.merchant;
  };
  owner.call = ownerRequest(request, owner, API, DASH);
  owner.service = (await result(await owner.call('GET', '/services')))[0];
  owner.batches = await result(await owner.call('GET', `/services/${owner.service.id}/batch-schedules`));
  return owner;
}

export async function createOwner(request, { vertical = 'SALON', mode = 'APPOINTMENT', capacity = 2, advance = '0', full = false, demo = false, solo = false } = {}) {
  restrictRequests(request);
  const id = randomUUID().slice(0, 8);
  const email = `synthetic-${id}@example.com`, password = randomUUID() + randomUUID();
  const auth = await result(await request.post(`${API}/auth/signup`, { data: { email, password }, headers: { Origin: DASH } }), 201);
  const headers = { Origin: DASH, 'X-CSRF-Token': auth.csrf_token };
  const identity = await result(await request.post(`${API}/onboarding/identity`, { headers, data: {
    business_name: `Synthetic ${id}`, owner_name: 'Synthetic Owner', business_vertical: vertical,
    phone_number: '9000000001', city: 'Chennai', slug: `synthetic-${id}`,
  } }));
  if (solo) {
    expect(identity.merchant.billing.trial_ends_at).toBeNull();
    await clock(request,'2030-01-01T00:05:00+00:00');
    const invalid = await request.post(API+'/onboarding/first-service',{headers,data:{
      owner_provides_services:true,service:{title:'Synthetic service',category:'Services',booking_mode:'APPOINTMENT',
        duration_minutes:60,price:'100',advance_token_amount:'25',staff_member_ids:[]},classes:[] }});
    expect(invalid.status()).toBe(400);
    expect((await invalid.json()).error.code).toBe('UPI_REQUIRED');
  }
  const batch = mode === 'BATCH';
  await result(await request.post(`${API}/onboarding/first-service`, { headers, data: {
    owner_provides_services:solo,
    ...(full || Number(advance)>0 ? { upi_id:'synthetic@upi',upi_payee_name:'Synthetic Studio' } : {}),
    service: { title: 'Synthetic service', category: batch ? 'Classes' : 'Services', booking_mode: mode,
      price: demo ? '0' : '100', advance_token_amount: advance, ...(full ? { payment_mode: 'FULL' } : {}), is_free_demo: demo,
      duration_minutes: batch ? null : 60, max_capacity: batch ? capacity : null, staff_member_ids: [] },
    classes: batch ? [{ day_of_week: 1, start_time: '10:00', end_time: '11:00', max_capacity: capacity }] : [],
    teacher_name: batch ? 'Synthetic Teacher' : null,
  } }));
  const finished = await result(await request.post(`${API}/onboarding/finish`, { headers, data: { change_cutoff_hours: 24 } }));
  if(solo){
    expect(Date.parse(finished.merchant.billing.trial_ends_at)).toBe(Date.parse('2030-01-15T00:05:00Z'));
    expect(finished.hours.length).toBe(7);
    expect(finished.hours.every(d=>!d.is_closed && d.open_time.startsWith('10:00') && d.close_time.startsWith('20:00'))).toBe(true);
  }
  const owner = await ownerSession(request, finished.merchant || identity.merchant, email, password, auth.csrf_token);
  if (Number(advance) > 0) await result(await owner.call('PATCH', '/merchant/me', { upi_id: 'synthetic@upi', upi_payee_name: 'Synthetic Studio' }));
  return owner;
}

export async function verifyAlertPhone(owner, raw = '9000000001') {
  const check = await result(await owner.call('POST', '/merchants/me/contact-check/phone', {}));
  const verified = await control(owner.request, 'verify-alert-phone', { phone: '91' + raw, code: check.code });
  expect(verified.http_status).toBe(200);
  const contact = await result(await owner.call('GET', '/merchant/me'));
  expect(contact.alert_phone_verified).toBe(true);
}

export function intent(owner, changes = {}) {
  return { service_id: owner.service.id, customer_name: 'Synthetic Customer', customer_phone: '9000000002',
    booking_date: DAY, ...(owner.service.booking_mode === 'BATCH' ? { batch_schedule_id: owner.batches[0].id } : { start_time: '10:00' }),
    turnstile_token: `synthetic-${randomUUID()}`, whatsapp_consent: false, ...changes };
}
export function publicBooking(owner, changes = {}) {
  return owner.request.post(`${API}/bookings/initiate`, { data: intent(owner, changes), headers: { Origin: STORE } });
}
export async function book(owner, changes = {}) { return result(await publicBooking(owner, changes), 201); }
export async function bookingId(owner, reference) {
  const page = await result(await owner.call('GET', '/merchants/me/bookings?period=all'));
  const item = page.items.find(row => row.booking_reference === reference);
  expect(Boolean(item)).toBe(true);
  return item.id;
}
export async function claim(owner, booking) {
  return result(await owner.request.post(`${API}/manage/${booking.management_token}/payment-claim`, { data: { transaction_reference: 'SYNTHETICCLAIM' } }));
}
export async function exception(owner, draft) {
  const operation = { request_id: randomUUID(), action: 'create', draft };
  const preview = await result(await owner.call('POST', '/merchants/me/schedule-exceptions/preview', operation));
  const confirmation = { operation, preview_hash: preview.preview_hash, confirm_cancellations: true };
  return { preview, confirmation, confirm: () => owner.call('POST', '/merchants/me/schedule-exceptions/confirm', confirmation) };
}
export async function billingEvent(owner, subscription, event, extra = {}) {
  return control(owner.request, 'billing-event', { subscription_id: subscription, event, ...extra });
}

export async function providerRoutes(page) {
  await page.route('**/*', route => {
    const url = new URL(route.request().url());
    if (url.origin === 'https://challenges.cloudflare.com' && url.pathname === '/turnstile/v0/api.js') return route.fulfill({ contentType: 'text/javascript', body: `window.turnstile={render:(el,options)=>{window.syntheticVerification=options;queueMicrotask(()=>options.callback('synthetic-'+crypto.randomUUID()));return 'synthetic';},remove:()=>{},reset:()=>window.syntheticVerification.callback('synthetic-'+crypto.randomUUID())};` });
    if (url.origin === 'https://checkout.razorpay.com' && url.pathname === '/v1/checkout.js') return route.fulfill({ contentType: 'text/javascript', body: `window.Razorpay=class{constructor(options){this.options=options;}on(){} async open(){const r=await fetch('http://127.0.0.1:3998/checkout',{method:'POST',headers:{'Content-Type':'application/json','X-Control-Key':'${process.env.TYPEIN_FULL_NONCE}'},body:JSON.stringify({subscription_id:this.options.subscription_id})});this.options.handler(await r.json());}};` });
    if (['http:', 'https:'].includes(url.protocol) && url.hostname !== '127.0.0.1') return route.abort();
    return route.continue();
  });
}

export async function verifySeparateWaitlist(page) {
  const fakeWaitlist = 'http://127.0.0.1:3997/api/v1/waitlist';
  const requests = [];
  let mode = 'invalid', wrongDestination = 0;
  await page.route(`${API}/waitlist`, route => { wrongDestination++; return route.abort(); });
  await page.route(fakeWaitlist, route => {
    const request = route.request();
    const headers = { 'Access-Control-Allow-Origin': STORE,
      'Access-Control-Allow-Methods': 'POST, OPTIONS', 'Access-Control-Allow-Headers': 'Content-Type' };
    if (request.method() === 'OPTIONS') return route.fulfill({ status: 204, headers });
    requests.push({ url: request.url(), method: request.method(), data: request.postDataJSON() });
    return route.fulfill({ status: mode === 'invalid' ? 400 : mode === 'limited' ? 429 : 200,
      headers, contentType: 'application/json', body: JSON.stringify({ accepted: mode === 'accepted' }) });
  });
  await page.goto(`${STORE}/pricing#early-access`);
  await page.getByText("Prefer an early-access invitation?", { exact: true }).click();
  const form = page.locator('form').filter({ has: page.getByLabel('Name', { exact: true }) });
  const submit = form.getByRole('button', { name: 'Join early access', exact: true });
  await submit.click();
  expect(requests.length).toBe(0);
  expect(await form.locator(':invalid').count()).toBeGreaterThan(0);
  await expect(form.locator('option[value="Custom baker"]')).toHaveCount(0);
  await form.getByLabel('Name', { exact: true }).fill('Synthetic Early Access');
  await form.getByRole('combobox', { name: 'Business type', exact: true }).selectOption('Salon & hair studio');
  await form.getByLabel('WhatsApp number', { exact: true }).fill('9000000007');
  for (const [selected, message] of [['invalid', 'Check your name, business type and Indian WhatsApp number.'],
    ['limited', 'Too many attempts. Please wait a little before trying again.'],
    ['unacknowledged', 'Your registration could not be confirmed. Please try again; your details are still here.']]) {
    mode = selected;
    await submit.click();
    await expect(form.getByRole('status')).toHaveText(message);
    await expect(form.getByLabel('Name', { exact: true })).toHaveValue('Synthetic Early Access');
  }
  mode = 'accepted';
  await submit.click();
  await expect(form.getByRole('status')).toContainText("You're on the early-access list.");
  await expect(form.getByLabel('Name', { exact: true })).toHaveValue('');
  expect(requests.length).toBe(4);
  expect(wrongDestination).toBe(0);
  expect(requests.every(row => row.url === fakeWaitlist && row.method === 'POST' &&
    JSON.stringify(row.data) === JSON.stringify({ name: 'Synthetic Early Access',
      business_type: 'Salon & hair studio', whatsapp: '9000000007' }))).toBe(true);
  await expect(form.locator('a[href="https://app.typein.co/signup"]')).toHaveCount(0);
  await expect(page.getByRole('link', { name: 'Start free trial', exact: true }).first())
    .toHaveAttribute('href', 'https://app.typein.co/signup');
  return () => requests.length;
}
