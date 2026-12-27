// Explicit mocked-browser surface. In-memory synthetic data; never imports app/DB/providers.
import http from 'node:http';
import { randomBytes, randomUUID } from 'node:crypto';

const merchantId = '00000000-0000-4000-8000-000000000001';
const serviceId = '00000000-0000-4000-8000-000000000002';
const demoId = '00000000-0000-4000-8000-000000000003';
const bookingId = '00000000-0000-4000-8000-000000000004';
const merchant = { id: merchantId, business_name: 'Synthetic Studio', owner_name: 'Synthetic Owner',
  business_type: 'SALON', slug: 'synthetic-studio', phone_number: '+919000000001',
  email_verified: false, alert_phone: '+919000000001', alert_phone_verified: false,
  email: 'owner@example.test', timezone: 'Asia/Kolkata', address: null, logo_url: null,
  cover_image_url: null, is_active: true, accepting_bookings: true, change_cutoff_hours: 24,
  onboarding_status: 'complete', business_vertical: 'SALON', city: 'Chennai',
  upi_id: 'synthetic@upi', upi_payee_name: 'Synthetic Studio', upi_button_enabled: false,
  advance_rule: 'REFUND_UNTIL', advance_refund_hours: 0,
  slot_interval_minutes: 30, min_notice_minutes: 60, buffer_minutes: 0, booking_window_days: 90,
  booking_window_end: '2030-04-07',
  billing: { effective_status: 'trialing', days_left: 14, locked: false } };
const common = { description: 'Synthetic local browser fixture', category: 'Services',
  duration_minutes: 60, max_capacity: null, prep_lead_time_hours: null, custom_fields: [],
  allow_cancellations: true, cancel_cutoff_hours: 24, reschedule_cutoff_hours: 24,
  is_active: true, staff_member_ids: [] };
const services = [{ ...common, id: serviceId, title: 'Synthetic appointment', booking_mode: 'APPOINTMENT',
  price: '100.00', advance_token_amount: '25.00', payment_mode: 'ADVANCE', is_free_demo: false },
{ ...common, id: demoId, title: 'Synthetic demo', booking_mode: 'BATCH', price: '0.00',
  advance_token_amount: '0.00', payment_mode: 'NONE', max_capacity: 5, is_free_demo: true }];
const baselineMerchant = { ...merchant };
const hours = [{ day_of_week: 1, is_closed: false, open_time: '10:00:00', close_time: '19:00:00' }];
const verticals = ['SALON', 'BRIDAL_STUDIO', 'NAIL_STUDIO', 'YOGA_DANCE', 'BEAUTY_CLINIC', 'HEALTH_WELLNESS'];
const tinyPng = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jG3sAAAAASUVORK5CYII=';
const taskId = '00000000-0000-4000-8000-000000000005';
let token, status, ownerBooking, exceptions, confirmations, session, csrf, task, paymentAmount;
let photos = [];
let faqs = [];
let whatsappUpdates = true;
let legacyRequest = false;
function reset() {
  Object.assign(merchant, baselineMerchant);
  merchant.onboarding_status = 'complete'; merchant.slug = 'synthetic-studio';
  session = null; csrf = randomBytes(32).toString('hex');
  token = randomBytes(32).toString('base64url'); status = 'PENDING_PAYMENT'; paymentAmount = '25.00';
  exceptions = []; confirmations = 0; task = null; photos = []; faqs = []; whatsappUpdates = true; legacyRequest = false;
  ownerBooking = { id: bookingId, service_id: serviceId, service_title: services[0].title,
    booking_reference: 'TI-SYNTHETIC-1', customer_name: 'Synthetic Customer', customer_phone: '+919000000002',
    booking_date: '2030-01-07', start_time: '10:00:00', end_time: '11:00:00',
    booking_status: 'PAYMENT_UNDER_REVIEW', advance_status: 'CLAIMED', can_message: true, is_demo: false,
    payment_status: 'PENDING', total_amount: '100.00', amount_paid: '0.00',
    amount_to_pay: '25.00', payment_claimed_at: new Date(Date.now() - 30 * 60000).toISOString(),
    payment_review_required: true, refund_due: false, payment_txn_ref: null };
}
reset();
function booking() {
  return { booking_reference: 'TI-SYNTHETIC-1', booking_date: '2030-01-07', start_time: ownerBooking.start_time,
    end_time: ownerBooking.end_time, booking_status: status, advance_status: status === 'PAYMENT_UNDER_REVIEW' ? 'CLAIMED' : status === 'CONFIRMED' ? 'RECEIVED' : 'AWAITING',
    payment_status: 'PENDING', management_token: token, service_id: serviceId, merchant_id: merchantId,
    merchant_slug: merchant.slug, booking_mode: legacyRequest ? 'CUSTOM_ORDER' : 'APPOINTMENT', service_title: services[0].title,
    business_name: merchant.business_name, business_phone: merchant.phone_number,
    business_vertical: merchant.business_vertical, customer_name: ownerBooking.customer_name,
    whatsapp_updates_enabled: whatsappUpdates,
    timezone: merchant.timezone, change_cutoff_hours: 24,
    advance_rule: merchant.advance_rule, advance_refund_hours: merchant.advance_refund_hours,
    booking_window_end: merchant.booking_window_end,
    can_cancel: status === 'CONFIRMED', can_reschedule: status === 'CONFIRMED',
    amount_to_pay: paymentAmount, amount_paid: '0.00', server_now: new Date().toISOString(),
    hold_expires_at: status === 'PENDING_PAYMENT' ? new Date(Date.now() + 15 * 60000).toISOString() : null,
    payment: status === 'PENDING_PAYMENT' ? { upi_id: merchant.upi_id, payee_name: merchant.upi_payee_name,
      amount: paymentAmount, reference: 'TI-SYNTHETIC-1',
      upi_uri: merchant.upi_button_enabled ? 'upi://pay?pa=synthetic%40upi&am=25.00&cu=INR&tr=TISYNTHETIC1' : null,
      qr_image: tinyPng } : null };
}
const origins = new Set(['http://127.0.0.1:3300', 'http://127.0.0.1:3517']);
http.createServer(async (request, response) => {
  const origin = request.headers.origin;
  if (origins.has(origin)) { response.setHeader('Access-Control-Allow-Origin', origin); response.setHeader('Access-Control-Allow-Credentials', 'true'); }
  response.setHeader('Access-Control-Allow-Headers', 'Content-Type, Authorization, X-CSRF-Token');
  response.setHeader('Access-Control-Allow-Methods', 'GET, POST, PATCH, OPTIONS');
  response.setHeader('Content-Type', 'application/json');
  response.setHeader('Cache-Control', 'no-store');
  if (request.method === 'OPTIONS') { response.writeHead(204).end(); return; }
  const path = new URL(request.url, 'http://127.0.0.1:3999').pathname;
  const chunks = [];
  let size = 0;
  for await (const chunk of request) {
    size += chunk.length;
    if (size > 65536) { response.writeHead(413).end('{}'); return; }
    chunks.push(chunk);
  }
  const raw = Buffer.concat(chunks);
  const type = request.headers['content-type'] ?? '';
  const input = raw.length && type.includes('application/json') ? JSON.parse(raw.toString()) : {};
  const reply = (data, status = 200) => { response.writeHead(status).end(JSON.stringify(data)); };
  if (path === '/health') return reply({ mode: 'mocked-browser-no-db' });
  if (path === '/__reset') { reset(); return reply({ reset: true }); }
  if (path === '/__legacy-request' && request.method === 'POST') {
    legacyRequest = true;
    status = 'CONFIRMED';
    Object.assign(ownerBooking, { booking_status: status, advance_status: 'PAY_AT_VENUE' });
    return reply({ management_token: token });
  }
  if (path === '/__payment-amount' && request.method === 'POST') {
    if (!['2000.00', '2000.01'].includes(input.amount)) return reply({}, 400);
    paymentAmount = input.amount;
    return reply({ updated: true });
  }
  if (path === '/__verify' && request.method==='POST' && status==='PAYMENT_UNDER_REVIEW') { status='CONFIRMED'; return reply({ok:true}); }
  if (path === '/__counts') return reply({ confirmations, booking_status: ownerBooking.booking_status });
  const signedIn = session && request.headers.cookie?.includes(`mock_session=${session}`);
  if (path === '/api/v1/merchant/me/change-policy') return reply({
    change_cutoff_hours: merchant.change_cutoff_hours, requires_owner_choice: false, legacy_service_policies: [],
  });
  if (path === '/api/v1/operating-hours') return reply(hours);
  if (path.startsWith('/api/v1/media/') && photos.some(photo => new URL(photo.url).pathname === path)) {
    response.setHeader('Content-Type', 'image/png');
    response.writeHead(200).end(Buffer.from(tinyPng.split(',')[1], 'base64'));
    return;
  }
  if (path === '/api/v1/merchants/me/media' && signedIn) {
    if (request.method === 'GET') return reply(photos);
    if (request.method === 'POST' && type.startsWith('multipart/form-data')) {
      const form = await new Request('http://127.0.0.1:3999', {
        method: 'POST', body: raw, headers: { 'Content-Type': type },
      }).formData();
      const purpose = form.get('purpose');
      const id = randomUUID();
      const url = 'http://127.0.0.1:3999/api/v1/media/' + merchantId + '/' + id + '-large.webp';
      const photo = { id, purpose, url, thumb_url: url, width: 1, height: 1, service_id: form.get('service_id') };
      if (purpose === 'LOGO' || purpose === 'COVER') {
        photos = photos.filter(item => item.purpose !== purpose);
        merchant[purpose === 'LOGO' ? 'logo_url' : 'cover_image_url'] = url;
      }
      photos.push(photo);
      return reply(photo, 201);
    }
  }
  if (path === '/api/v1/merchant/me' && request.method === 'PATCH' && signedIn) {
    const changedVpa = Object.hasOwn(input, 'upi_id') && input.upi_id !== merchant.upi_id;
    Object.assign(merchant, input);
    if (changedVpa) merchant.upi_button_enabled = false;
    return reply(merchant);
  }
  if (path === '/api/v1/merchant/me' || path === '/api/v1/auth/me') return signedIn ? reply(merchant) : reply({ error: { message: 'Sign in to continue' } }, 401);
  if (path === '/api/v1/auth/login' || path === '/api/v1/auth/signup') {
    session = randomBytes(32).toString('base64url');
    response.setHeader('Set-Cookie', `mock_session=${session}; HttpOnly; SameSite=Lax; Path=/`);
    if (path.endsWith('/signup')) merchant.onboarding_status = 'profile';
    return reply({ access_token: '', csrf_token: csrf, merchant });
  }
  if (path === '/api/v1/auth/csrf') return signedIn ? reply({ csrf_token: csrf }) : reply({}, 401);
  if (path === '/api/v1/auth/refresh') return signedIn ? reply({ csrf_token: csrf, merchant }) : reply({}, 401);
  if (path === '/api/v1/auth/logout') {
    session = null; response.setHeader('Set-Cookie', 'mock_session=; Max-Age=0; HttpOnly; SameSite=Lax; Path=/');
    return reply({ message: 'Signed out' });
  }
  if (path === '/api/v1/auth/verify-email') { merchant.email_verified = true; return reply({ message: 'Email confirmed.' }); }
  if (path === '/api/v1/merchants/me/contact-check/email') return reply({ message: 'Check your email for the link.' });
  if (path === '/api/v1/merchants/me/contact-check/phone') return reply({
    code: 'MOCK22', whatsapp_url: 'https://wa.me/919000000009?text=VERIFY%20MOCK22', expires_at: '2030-01-07T00:15:00Z',
  });
  if (path === '/api/v1/auth/forgot-password') return reply({ message: 'If that account exists, a reset email will arrive shortly.' });
  if (path === '/api/v1/auth/reset-password') return reply({ message: 'Password updated. Sign in again.' });
  if (path === '/api/v1/onboarding') return reply({ merchant, first_service: null });
  if (path === '/api/v1/onboarding/identity') { Object.assign(merchant, input, { onboarding_status: 'service' }); return reply({ merchant, first_service: null }); }
  if (path === '/api/v1/onboarding/first-service') { merchant.onboarding_status = 'policy'; return reply({ merchant, first_service: services[0] }); }
  if (path === '/api/v1/onboarding/finish') { Object.assign(merchant, input, { onboarding_status: 'complete' }); return reply({ merchant, first_service: services[0] }); }
  if (path === '/api/v1/merchants/me/faqs' && signedIn) {
    if (request.method === 'PUT') faqs = input;
    return reply(faqs);
  }
  if (path === '/api/v1/merchants/me/share') return reply({ url: `http://127.0.0.1:3300/${merchant.slug}`, qr_image: tinyPng });
  if (path === '/api/v1/auth/slug-available') return reply({ available: true });
  if (path === '/api/v1/storefront') return reply({ slugs: ['synthetic-studio'] });
  if (path === '/api/v1/merchants/me/setup') return reply({ completed:8, hidden:false });
  if (path.endsWith('/opening-times')) {
    if (new URL(request.url,'http://127.0.0.1').searchParams.has('date')) return reply({
      [demoId]: [{ start_time:'10:00', end_time:'11:00', batch_schedule_id:demoId,
        remaining_capacity:5, teacher_name:'Synthetic Teacher', available:true }],
    });
    return reply({ [serviceId]: { date:'2030-01-07', time:'10:00' } });
  }
  if (path === '/api/v1/services' || path === '/api/v1/merchants/me/quick-services') return reply(services.map(service => ({ ...service, photos: photos.filter(photo => photo.service_id === service.id) })));
  if (path === '/api/v1/staff') return reply([]);
  if (path.endsWith('/batch-schedules')) return reply([]);
  if (path.endsWith('/custom-fields') || path.endsWith('/questions')) return reply([]);
  if (['/api/v1/storefront/synthetic-studio', '/api/v1/storefront/synthetic-old'].includes(path)) return reply({
    merchant: {...merchant,today:'2030-01-07'}, services: services.map(service => ({ ...service, photos: photos.filter(photo => photo.service_id === service.id) })),
    hours, categories: ['Services'], faqs: faqs.filter(item => item.is_active),
  });
  if (path.startsWith('/api/v1/storefront/synthetic-type-')) {
    const type = Number(path.split('-').at(-1));
    if (verticals[type]) return reply({ merchant: { ...merchant, slug: `synthetic-type-${type}`, business_vertical: verticals[type], address: 'Synthetic street', city: 'Chennai' }, services, hours, categories: ['Services'] });
  }
  if (legacyRequest && path.endsWith('/available-slots')) {
    return reply({ booking_mode: 'CUSTOM_ORDER', available_slots: [
      { start_time: '09:31', latest_start_time: '11:00', end_time: '12:00', available: true },
      { start_time: '14:00', latest_start_time: '17:00', end_time: '18:00', available: true },
    ] });
  }
  if (legacyRequest && path.endsWith('/reschedule') && request.method === 'POST') {
    const start = input.new_start_time;
    if (start < '14:00' || start > '17:00') return reply({ error: { message: 'Choose an available time' } }, 409);
    const [hour, minute] = start.split(':');
    ownerBooking.start_time = start;
    ownerBooking.end_time = String(Number(hour) + 1).padStart(2, '0') + ':' + minute;
    return reply({ booking_status: 'CONFIRMED' });
  }
  if (path.endsWith('/available-slots')) return reply({ available_slots: [{ start_time: '10:00', end_time: '11:00', available: true, available_staff: [], batch_schedule_id: demoId, remaining_capacity: 5, teacher_name: 'Synthetic Teacher' }] });
  if (path === `/api/v1/manage/${token}/calendar`) {
    response.setHeader('Content-Type', 'text/calendar'); response.setHeader('Content-Disposition', 'attachment; filename="typein-booking.ics"');
    response.writeHead(200).end('BEGIN:VCALENDAR\r\nVERSION:2.0\r\nEND:VCALENDAR\r\n'); return;
  }
  if (path === '/api/v1/bookings/initiate') {
    if (input.service_id === demoId) {
      status = 'CONFIRMED';
      Object.assign(ownerBooking, { booking_status: status, customer_name: input.customer_name,
        service_title: services[1].title, advance_status: 'PAY_AT_VENUE', can_send_reminder: true,
        pending_message_kind: input.whatsapp_consent ? 'CONFIRMED' : null, payment_review_required: false });
      if (input.whatsapp_consent) task = { id: taskId, booking_id: bookingId, kind: 'CONFIRMED',
        customer_name: ownerBooking.customer_name, service_title: ownerBooking.service_title,
        when: 'Mon, 7 Jan, 10:00 AM', created_at: new Date().toISOString() };
    }
    return reply(booking(), 201);
  }
  if (path === '/api/v1/merchants/me/clients/suggest') return reply([]);
  if (path === '/api/v1/merchants/me/clients') return reply({ items:[],total:0 });
  if (path === '/api/v1/merchants/me/next-free') return reply({
    slots:[{ day:'2030-01-07', start_time:'10:00', end_time:'11:00', available:true }],
    closed:false, appointment_total:null,
  });
  if (path === '/api/v1/bookings/manual') {
    ownerBooking.customer_name = input.customer_name;
    return reply({ owner_booking_id: bookingId, booking_reference: 'TI-SYNTHETIC-MANUAL', booking_status: 'PENDING_PAYMENT', booking_date: input.booking_date, start_time: input.start_time }, 201);
  }
  if (path === `/api/v1/manage/${token}`) return reply(booking());
  if (path === '/api/v1/merchants/me/follow-up') return reply({
    counts: { messages:task ? 1 : 0 }, items: task ? [{
      id:task.id, booking_id:task.booking_id, name:task.customer_name, detail:task.service_title,
      phone:'+919000000002', kind:task.kind,
    }] : [],
  });
  if (path === '/api/v1/merchants/me/message-tasks') return reply({ items: task ? [task] : [], total: task ? 1 : 0 });
  if (path === '/api/v1/merchants/me/bookings/' + bookingId + '/manage-link/reset' && signedIn) {
    token = randomBytes(32).toString('base64url');
    return reply({ url: 'http://127.0.0.1:3300/manage/' + token });
  }
  if (path === '/api/v1/merchants/me/bookings/' + bookingId + '/message-preview') {
    const text = 'Hi Synthetic, your booking details are ready.\n\nView or change your booking: http://127.0.0.1:3300/manage/' + token;
    return reply({ kind: input.kind, text, whatsapp_url: 'https://wa.me/919000000002?text=' + encodeURIComponent(text),
      customer_phone: '+919000000002', task_id: task?.kind === input.kind ? task.id : null });
  }
  if (path === '/api/v1/merchants/me/message-tasks/' + taskId + '/status') {
    task = null;
    ownerBooking.pending_message_kind = null;
    return reply({ status: input.status });
  }
  if (path === `/api/v1/manage/${token}/whatsapp/stop` && request.method === 'POST') {
    whatsappUpdates = false;
    return reply({ whatsapp_updates_enabled: false });
  }
  if (path === `/api/v1/manage/${token}/payment-claim`) { status = 'PAYMENT_UNDER_REVIEW'; return reply({ booking_status: status, advance_status: 'CLAIMED' }); }
  if (path === '/api/v1/merchants/me/bookings') return reply({ items: [ownerBooking], total: 1, offset: 0, limit: 25, timezone: merchant.timezone, merchant_slug: merchant.slug });
  if (path === "/api/v1/merchants/me/calendar") {
    const input = new URL(request.url, 'http://127.0.0.1:3999').searchParams;
    const today = ownerBooking.booking_date;
    const start = new Date((input.get('from') || today) + 'T00:00:00Z');
    const last = input.get('to') ? new Date(input.get('to') + 'T00:00:00Z') : new Date(+start+6*86400000);
    const length = Math.min(42, Math.max(1, Math.round((+last - +start) / 86400000) + 1));
    return reply({today,days:Array.from({length},(_,i)=>{
      const date = new Date(+start + i*86400000).toISOString().slice(0,10);
      return {date,visits:date===today ? 1:0,closed:false};
    })});
  }
  if (path === "/api/v1/merchants/me/today") {
    const today = ownerBooking.booking_date;
    const tomorrow = '2030-01-08';
    const date = new URL(request.url, 'http://127.0.0.1:3999').searchParams.get('date') || today;
    const visits = date === today ? [ownerBooking] : [];
    const attention = ownerBooking.booking_status === 'PAYMENT_UNDER_REVIEW' ? [{
      kind: 'payment', id: ownerBooking.id, name: ownerBooking.customer_name,
      description: ownerBooking.service_title, amount: ownerBooking.amount_to_pay,
      at: ownerBooking.start_time, day: today,
    }] : [];
    return reply({
      date, today, tomorrow, today_count: 1, tomorrow_count: 0, visits, classes: [], attention,
      attention_count: attention.length, closed: [], cancelled: 0, total: visits.length, offset: 0,
      show_staff: false, follow_up: {messages:task ? 1 : 0},
    });
  }
  if (path === "/api/v1/merchants/me/agenda") return reply({
    today: ownerBooking.booking_date, tomorrow: '2030-01-08', timezone: merchant.timezone,
    bookings: [ownerBooking],
  });
  if (path === "/api/v1/merchants/me/bookings/" + bookingId) return reply(ownerBooking);
  if (path === "/api/v1/merchants/me/bookings/" + bookingId + "/cancel") {
    ownerBooking.booking_status = 'CANCELLED';
    return reply({ booking_status: 'CANCELLED', refund_due: false });
  }
  if (path === '/api/v1/merchants/me/schedule-exceptions') return reply(exceptions);
  if (path === '/api/v1/merchants/me/schedule-exceptions/preview') return reply({ operation: input,
    change: input.draft, preview_hash: randomBytes(32).toString('hex'), affected: [{ id: bookingId,
      reference: ownerBooking.booking_reference, service: ownerBooking.service_title,
      date: ownerBooking.booking_date, time: ownerBooking.start_time, advance_status: 'CLAIMED' }] });
  if (path === '/api/v1/merchants/me/schedule-exceptions/confirm') {
    if (input.confirm_cancellations !== true) return reply({ error: { message: 'Review required' } }, 400);
    confirmations += 1; ownerBooking.booking_status = 'CANCELLED'; ownerBooking.refund_due = true;
    exceptions.push({ id: bookingId, is_active: true, draft: input.operation.draft });
    return reply({ cancelled: 1, idempotent: false });
  }
  if (path.endsWith('/payment/received')) { Object.assign(ownerBooking, { booking_status:'CONFIRMED', advance_status: 'RECEIVED', amount_paid: '25.00', payment_review_required: false }); return reply({ advance_status: 'RECEIVED' }); }
  return reply({ error: { message: 'Synthetic route not implemented' } }, 404);
}).listen(3999, '127.0.0.1');
