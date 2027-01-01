import { openDashboardPage } from '../dashboard-nav.mjs';
import { mkdir } from 'node:fs/promises';
import { resolve } from 'node:path';
import { randomUUID } from 'node:crypto';
import { test, expect, signIn } from '../acceptance/fixtures.mjs';
import { API, DASH, STORE, DAY, createOwner, result, book, bookingId, claim, clock, control, snapshot, verifyAlertPhone, ownerSession, providerRoutes } from './helpers.mjs';

const shotDir = resolve('..', 'work', 'stage-1-screens');
async function capture(page, name) {
  if ((page.viewportSize()?.width ?? 500) >= 500) return;
  await page.setViewportSize({ width: 360, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await mkdir(shotDir, { recursive: true });
  await page.screenshot({ path: resolve(shotDir, name + '.png'), fullPage: true, scale: 'css' });
}
const customerPath = booking => STORE + '/manage/' + booking.management_token;
const storefront = owner => STORE + '/' + owner.merchant.slug;
const servicePage = owner => storefront(owner) + '/services/' + owner.service.id;
const card = (page, id) => page.goto(DASH + '/dashboard/bookings/' + id);

async function receive(owner, id) {
  return result(await owner.call('POST', '/merchants/me/bookings/' + id + '/payment/received', { received: true }));
}
async function allowCopy(page) {
  await page.evaluate(() => Object.defineProperty(navigator, 'clipboard', {
    configurable: true, value: { writeText: value => { window.stage1Copy = value; return Promise.resolve(); } },
  }));
}

test('Stage 1 journey 1: full-payment setup, both contact checks, photos, questions and store', async ({ page }) => {
  const slug = 'synthetic-' + randomUUID().slice(0, 8);
  const email = slug + '@example.com';
  const password = randomUUID() + randomUUID();
  await page.goto(DASH + '/signup');
  await expect(page.getByLabel('Email address')).toBeVisible();
  await capture(page, 'onboarding-create-account');
  await page.getByLabel('Email address').fill(email);
  await page.getByLabel('Password', {exact:true}).fill(password);
  await page.getByRole('button', {name:'Create account',exact:true}).click();
  await expect(page.getByRole('heading', {name:/Step 2 of 4/})).toBeVisible();
  await page.getByLabel('Business name',{exact:true}).fill('Synthetic Studio');
  await page.getByLabel('Owner name',{exact:true}).fill('Synthetic Owner');
  await page.getByLabel('Business type',{exact:true}).selectOption('SALON');
  await page.getByLabel('Business WhatsApp number (customers message this number)').fill('9000000001');
  await page.getByLabel('City',{exact:true}).fill('Chennai');
  await page.getByLabel('Booking link name').fill(slug);
  await capture(page, 'onboarding-business');
  await page.getByRole('button',{name:'Save business details'}).click();
  await expect(page.getByRole('heading',{name:/Step 3 of 4/})).toBeVisible();
  await page.getByLabel('First service name').fill('Synthetic service');
  await page.getByLabel('Do you personally provide services?').selectOption('yes');
  await page.getByLabel('Price (₹)',{exact:true}).fill('100');
  await page.getByLabel('How do customers pay?').selectOption('FULL');
  await page.getByLabel('UPI ID',{exact:true}).fill('synthetic@upi');
  await page.getByLabel('Payee name',{exact:true}).fill('Synthetic Studio');
  await capture(page, 'onboarding-full-payment-service');
  await page.getByRole('button',{name:'Save first service'}).click();
  await expect(page.getByRole('heading',{name:/Step 4 of 4/})).toBeVisible();
  await capture(page, 'onboarding-booking-changes');
  await page.getByRole('button',{name:'Finish setup'}).click();
  await expect(page.getByRole('heading',{name:'Setup saved',exact:true})).toBeVisible();
  await capture(page, 'onboarding-ready-to-share');
  const merchant = await result(await page.request.get(API + '/auth/me', {headers:{Origin:DASH}}));
  const nonce = await result(await page.request.get(API + '/auth/csrf', {headers:{Origin:DASH}}));
  const owner = await ownerSession(page.request,merchant,email,password,nonce.csrf_token);
  expect(owner.service.payment_mode).toBe('FULL');
  await result(await owner.call('POST', '/merchants/me/contact-check/email', {}));
  const inbox = await control(page.request, 'inbox');
  const confirmed = inbox.emails.find(message => Boolean(message.verify_url));
  expect(Boolean(confirmed)).toBe(true);
  await page.goto(confirmed.verify_url);
  await page.getByRole('button', {name:'Confirm email',exact:true}).click();
  await expect(page.getByText('Email confirmed.',{ exact:true })).toBeVisible();
  await verifyAlertPhone(owner);

  await page.goto(DASH + '/dashboard/services');
  const form = page.getByRole('article').filter({ has: page.getByRole('heading', { name: 'Synthetic service', exact: true }) });
  await form.getByLabel('Synthetic service, new photo file', {exact:true}).setInputFiles({
    name: 'synthetic.png', mimeType: 'image/png',
    buffer: Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAEAAAAAwCAIAAAAuKetIAAAAaUlEQVR4nNXOQREAIAzAsFITWEIK/hUgYg+uUZC176FM4iRO4iRO4iRO4iRO4iRO4iRO4iRO4iRO4iRO4iRO4iRO4iRO4iRO4iRO4iRO4iRO4iRO4iRO4iRO4iRO4iRO4iRO4iTO34GpBw7OASew96KfAAAAAElFTkSuQmCC', 'base64'),
  });
  await expect(form.getByRole('heading', { name: 'Photos (1 of 4)' })).toBeVisible();
  await openDashboardPage(page, 'Questions');
  await page.getByRole('button',{name:'Add question',exact:true}).click();
  await page.getByLabel('Question',{exact:true}).fill('Can I arrive early?');
  await page.getByLabel('Answer',{exact:true}).fill('Yes, five minutes is enough.');
  await page.getByRole('button',{name:'Save',exact:true}).click();
  await expect(page.getByText('Questions saved.',{exact:true})).toBeVisible();
  await page.goto(storefront(owner));
  await expect(page.getByRole('img', {name:'Synthetic service, photo 1',exact:true})).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Common questions', exact: true })).toBeVisible();
  await capture(page, 'store-photos-and-questions');
  await page.goto(servicePage(owner));
  await expect(page.getByText('Pay the full amount now to confirm', {exact:true})).toBeVisible();
  await capture(page, 'booking-form-full-payment');
  await page.goto(DASH + '/dashboard/settings');
  await expect(page.getByRole('heading',{name:'Booking times',exact:true})).toBeVisible();
  await capture(page, 'settings-all-sections');
});

test('Stage 1 journey 2: no payment and customer/owner messages open their own WhatsApp', async ({ page }) => {
  const owner = await createOwner(page.request);
  await page.goto(servicePage(owner));
  await expect(page.getByText('Pay at your visit', {exact:true})).toBeVisible();
  await capture(page, 'booking-form-pay-at-visit');
  await page.getByLabel('Booking date', {exact:true}).fill(DAY);
  await page.getByRole('button', {name:'10:00 AM',exact:true}).click();
  await page.getByLabel('Full name').fill('Synthetic Customer');
  await page.getByLabel('Mobile number').fill('9000000002');
  await page.getByRole('button', {name:'Confirm booking',exact:true}).click();
  const message = page.getByRole('link', {name:/Message .* on WhatsApp \(optional\)/});
  await expect(message).toHaveAttribute('href', /wa[.]me/);
  expect(new URL(await message.getAttribute('href')).pathname).toBe('/919000000001');
  const list = await result(await owner.call('GET', '/merchants/me/bookings?period=all'));
  await card(page, list.items[0].id);
  await page.getByRole('button',{name:'More',exact:true}).click();
  await page.getByRole('dialog',{name:'More booking actions'}).getByRole('button',{name:'Send message',exact:true}).click();
  const openWhatsApp = page.getByRole('link', {name:'Open WhatsApp',exact:true});
  await expect(openWhatsApp).toHaveAttribute('href', /wa[.]me/);
  expect(new URL(await openWhatsApp.getAttribute('href')).pathname).toBe('/919000000002');
  await capture(page, 'owner-message-sheet');
  await allowCopy(page);
  await page.getByRole('button', {name:'Copy message',exact:true}).click();
  await expect(page.getByText('Message copied.',{exact:true})).toBeVisible();
  await expect(page.getByRole('dialog')).toBeVisible();
  await openWhatsApp.evaluate(element => element.addEventListener('click', event => event.preventDefault()));
  await openWhatsApp.click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await page.getByRole('button',{name:'More',exact:true}).click();
  await expect(page.getByRole('dialog',{name:'More booking actions'}).getByRole('button',{name:'Send message again',exact:true})).toBeVisible();
});

test('Stage 1 journey 3: advance copy, claim, timed owner reminder and confirmation', async ({ page }) => {
  const owner = await createOwner(page.request, { advance: '25' });
  await verifyAlertPhone(owner);
  await control(page.request, 'provider-mode', {failed_whatsapp:true, whatsapp_error_code:130429});
  await page.goto(servicePage(owner));
  await expect(page.getByText('Pay ₹25 now, the rest at your visit',{exact:true})).toBeVisible();
  await capture(page, 'booking-form-advance');
  await clock(page.request, '2030-01-01T03:00:00Z');
  const booking = await book(owner, { whatsapp_consent:true });
  const id = await bookingId(owner, booking.booking_reference);
  await page.goto(customerPath(booking));
  await expect(page.getByRole('heading',{name:'Pay ₹25 to confirm',exact:true})).toBeVisible();
  await expect(page.getByRole('link',{name:'Pay with UPI app',exact:true})).toHaveCount(0);
  await capture(page, 'payment-without-app-button');
  await result(await owner.call('PATCH','/merchant/me',{upi_button_enabled:true}));
  await page.reload();
  const payByApp = page.getByRole('link',{name:'Pay with UPI app',exact:true});
  await expect(payByApp).toHaveAttribute('href', /[?&]tr=TI/);
  await capture(page, 'payment-with-app-button');
  await payByApp.evaluate(element => element.addEventListener('click', event => event.preventDefault()));
  await payByApp.click();
  await expect(page.getByText('Nothing opened, or the payment failed? Copy the UPI ID and pay in your UPI app.', {exact:true})).toBeVisible();
  await allowCopy(page);
  await page.getByRole('button', {name:'Copy UPI ID',exact:true}).click();
  await expect(page.getByText('UPI ID copied.',{exact:true})).toBeVisible();
  await page.getByRole('button', {name:"I've paid",exact:true}).click();
  await expect(page.getByRole('heading', {name:'Payment sent for checking',exact:true})).toBeVisible();
  await capture(page, 'payment-being-checked');
  await control(page.request, 'idle', {});
  expect((await snapshot(owner)).logs.some(log => log.kind === 'OWNER_PAYMENT_CHECK' && log.status === 'queued')).toBe(true);
  await clock(page.request, '2030-01-01T03:30:00Z');
  await control(page.request, 'stage-1-reminders', {merchant_id:owner.merchant.id});
  expect((await snapshot(owner)).logs.filter(log => log.booking_id === id && log.kind === 'OWNER_PAYMENT_REMINDER')).toHaveLength(1);
  await page.goto(DASH + '/dashboard');
  await expect(page.getByRole('heading', {name:'Needs you',exact:true})).toBeVisible();
  await capture(page, 'agenda-payments-and-messages');
  await card(page,id);
  await expect(page.getByText('Customer says they paid ₹25',{exact:true})).toBeVisible();
  await capture(page, 'booking-payment-claimed');
  await page.getByRole('button', {name:'Payment received (₹25)',exact:true}).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Continue', exact: true }).click();
  await expect(page.getByText('₹25 received',{exact:true})).toBeVisible();
  await capture(page, 'booking-payment-received');
  await page.getByRole('button',{name:'More',exact:true}).click();
  await page.getByRole('dialog',{name:'More booking actions'}).getByRole('button',{name:'Send message',exact:true}).click();
  await expect(page.getByRole('dialog')).toContainText('We received ₹25.');
});

test('Stage 1 journey 4: rejecting the claim reopens the booking time', async ({ page }) => {
  const owner = await createOwner(page.request, {advance:'25'});
  const booking = await book(owner, {whatsapp_consent:true});
  const id = await bookingId(owner,booking.booking_reference);
  await card(page,id);
  await expect(page.getByText('Waiting for payment of ₹25',{exact:true})).toBeVisible();
  await capture(page, 'booking-payment-awaiting');
  await claim(owner,booking);
  await page.reload();
  await page.getByRole('button',{name:'Payment not received',exact:true}).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Continue', exact: true }).click();
  await expect(page.getByText('Payment of ₹25 not received',{exact:true})).toBeVisible();
  await capture(page, 'booking-payment-not-received');
  await page.getByRole('button',{name:'More',exact:true}).click();
  await page.getByRole('dialog',{name:'More booking actions'}).getByRole('button',{name:'Send message',exact:true}).click();
  await expect(page.getByRole('dialog')).toContainText('we could not find your payment of ₹25');
  const reopened = await book(owner,{customer_phone:'9000000003'});
  expect(reopened.booking_status).toBe('PENDING_PAYMENT');
});

test('Stage 1 journey 5: customer moves and cancels on both sides of the refund cutoff', async ({ page }) => {
  const owner = await createOwner(page.request,{advance:'25'});
  await result(await owner.call('PATCH','/merchant/me',{change_cutoff_hours:0,advance_rule:'REFUND_UNTIL',advance_refund_hours:12}));
  const first = await book(owner,{whatsapp_consent:true,retention_acknowledged:true});
  const second = await book(owner,{whatsapp_consent:true,retention_acknowledged:true,start_time:'13:00',customer_phone:'9000000003'});
  const firstId = await bookingId(owner,first.booking_reference);
  const secondId = await bookingId(owner,second.booking_reference);
  await receive(owner,firstId); await receive(owner,secondId);
  await page.goto(customerPath(first));
  await expect(page.getByText(/cancel more than 12 hours before/)).toBeVisible();
  await page.getByRole('button',{name:'11:00 AM',exact:true}).click();
  await page.getByRole('button',{name:'Reschedule booking',exact:true}).click();
  await expect(page.getByText('Your booking has been rescheduled.',{exact:true})).toBeVisible();
  await page.getByRole('button',{name:'Cancel booking',exact:true}).click();
  await expect(page.getByText('We will return your ₹25.',{exact:true})).toBeVisible();
  await clock(page.request,'2030-01-07T02:00:00Z');
  await page.goto(customerPath(second));
  await page.getByRole('button',{name:'Cancel booking',exact:true}).click();
  await expect(page.getByText('As per the rule you accepted, the payment is not returned.',{exact:true})).toBeVisible();
  const preview = id => owner.call('POST','/merchants/me/bookings/' + id + '/message-preview',{kind:'CANCELLED_AS_ASKED'});
  expect((await result(await preview(firstId))).text).toContain('We will return your ₹25.');
  expect((await result(await preview(secondId))).text).toContain('As per the rule you accepted, the payment is not returned.');
});

test('Stage 1 journey 6: owner applies both cancellation reasons', async ({ page }) => {
  const owner = await createOwner(page.request,{advance:'25'});
  await result(await owner.call('PATCH','/merchant/me',{advance_rule:'KEEP'}));
  for (const [reason,start,phone,allowed] of [['The customer asked to cancel','10:00','9000000002',true],['We need to cancel','12:00','9000000003',false]]) {
    const booking = await book(owner,{whatsapp_consent:true,retention_acknowledged:true,start_time:start,customer_phone:phone});
    const id = await bookingId(owner,booking.booking_reference);
    await receive(owner,id);
    await card(page,id);
    await page.getByRole('button',{name:'More',exact:true}).click();
    await page.getByRole('dialog',{name:'More booking actions'}).getByRole('button',{name:'Cancel booking',exact:true}).click();
    await page.getByRole('button',{name:reason,exact:true}).click();
    await expect(page.getByText('Cancelled',{exact:true})).toBeVisible();
    await page.getByRole('button',{name:'More',exact:true}).click();
    await expect(page.getByRole('dialog',{name:'More booking actions'}).getByRole('button',{name:'Keep the money (customer accepted this rule)',exact:true})).toHaveCount(Number(allowed));
  }
});

test('Stage 1 journey 7: shared class trial seat and full class', async ({ page }) => {
  const owner = await createOwner(page.request,{vertical:'YOGA_DANCE',mode:'BATCH',capacity:2});
  await result(await owner.call('PATCH','/services/' + owner.service.id,{demo_seats_per_session:1}));
  const demo = await book(owner,{use_demo_seat:true});
  expect(demo.is_demo).toBe(true);
  await book(owner,{customer_phone:'9000000003'});
  await page.goto(storefront(owner));
  await page.getByRole('button',{name:/Mon.*7|7.*Mon/}).click();
  await expect(page.getByText('Full or unavailable',{exact:true})).toBeVisible();
});

test('Stage 1 journey 8: half-hour intervals and fifteen-minute gaps agree with bookings', async ({ page }) => {
  const owner = await createOwner(page.request);
  await result(await owner.call('PATCH','/services/' + owner.service.id,{duration_minutes:90}));
  await result(await owner.call('PATCH','/merchant/me',{slot_interval_minutes:30,buffer_minutes:15}));
  await book(owner);
  await book(owner,{customer_phone:'9000000003',start_time:'14:00'});
  await page.goto(servicePage(owner));
  await page.getByLabel('Booking date',{exact:true}).fill(DAY);
  await expect(page.getByRole('button',{name:'12:00 PM',exact:true})).toBeVisible();
  await expect(page.getByRole('button',{name:'12:30 PM',exact:true})).toHaveCount(0);
});

test('Stage 1 journey 9: owner can move a combined booking with hidden staff', async ({ page }) => {
  const owner = await createOwner(page.request,{solo:true});
  const main = await result(await owner.call('PATCH','/services/' + owner.service.id,{appointment_options:{allow_combination:true}}));
  const extra = await result(await owner.call('POST','/services',{
    title:'Synthetic extra',category:'Services',booking_mode:'APPOINTMENT',duration_minutes:30,
    price:'50',appointment_options:{allow_combination:true},staff_member_ids:main.staff_member_ids,
  }),201);
  const total = await result(await page.request.get(API + '/storefront/' + owner.merchant.slug + '/available-slots', {params:{
    service_id:owner.service.id,date:DAY,additional_service_ids:extra.id,
  }}));
  const booking = await book(owner,{
    appointment:{additional_service_ids:[extra.id]},expected_appointment:total.appointment_total,
    staff_member_id:main.staff_member_ids[0],
  });
  await result(await owner.call('PATCH','/merchant/me',{show_staff_to_customers:false}));
  const id = await bookingId(owner,booking.booking_reference);
  await card(page,id);
  await page.getByRole('button',{name:'Move',exact:true}).click();
  const choices = await result(await owner.call('GET','/merchants/me/bookings/' + id + '/available-slots?date=' + DAY));
  expect(choices.available_slots.find(slot=>slot.start_time==='10:00')).toMatchObject({available:true,end_time:'11:30'});
  expect(choices.available_slots.some(slot=>slot.available_staff.some(member=>member.name==='Synthetic Owner'))).toBe(true);
  await page.getByRole('combobox',{name:/^Available time/}).selectOption({label:'12:00 PM · Synthetic Owner'});
  await page.getByRole('checkbox',{name:'The customer agreed to this new time.',exact:true}).check();
  await page.getByRole('button',{name:'Confirm reschedule',exact:true}).click();
  await expect(page.getByText(/12:00 PM.*1:30 PM/)).toBeVisible();
});

test('Stage 1 journey 10: old store and service URLs still reach the new address', async ({ page }) => {
  const owner = await createOwner(page.request);
  const previous = storefront(owner);
  const newSlug = 'synthetic-renamed-' + randomUUID().slice(0,8);
  await result(await owner.call('PATCH','/merchant/me',{slug:newSlug}));
  await page.goto(previous);
  await expect(page).toHaveURL(STORE + '/' + newSlug);
  await page.goto(previous + '/services/' + owner.service.id);
  await expect(page).toHaveURL(STORE + '/' + newSlug + '/services/' + owner.service.id);
});

test('Stage 1 journey 11: reset invalidates old private links', async ({ page }) => {
  const owner = await createOwner(page.request);
  const booking = await book(owner);
  const id = await bookingId(owner,booking.booking_reference);
  const earlier = await result(await owner.call('POST','/merchants/me/bookings/' + id + '/manage-link'));
  await card(page,id);
  await allowCopy(page);
  await page.getByRole('button',{name:'More',exact:true}).click();
  await page.getByRole('dialog',{name:'More booking actions'}).getByRole('button',{name:'Make a new link',exact:true}).click();
  await page.getByRole('dialog',{name:'All old links for this booking will stop working. Continue?'}).getByRole('button', { name: 'Continue', exact: true }).click();
  await expect(page.getByText('New link copied. Old links no longer work.',{exact:true})).toBeVisible();
  const fresh = await page.evaluate(()=>window.stage1Copy);
  for (const url of [customerPath(booking),earlier.url]) {
    await page.goto(url);
    await expect(page.getByRole('heading',{name:'Invalid or expired link',exact:true})).toBeVisible();
  }
  await page.goto(fresh);
  await expect(page.getByRole('heading',{name:'Manage your booking',exact:true})).toBeVisible();
  await capture(page,'manage-new-link');
});

test('Stage 1 journey 12: owner alert opens one booking after sign-in', async ({ page, browser }) => {
  const owner = await createOwner(page.request);
  await verifyAlertPhone(owner);
  const booked = await book(owner);
  const id = await bookingId(owner,booked.booking_reference);
  await control(page.request,'idle',{});
  const inbox = await control(page.request,'inbox');
  const message = inbox.messages.find(item=>JSON.stringify(item).includes('/dashboard/bookings/' + id));
  expect(Boolean(message)).toBe(true);
  const context = await browser.newContext();
  try {
    const pastSignIn = await context.newPage();
    await providerRoutes(pastSignIn);
    await pastSignIn.goto(DASH + '/dashboard/bookings/' + id);
    await signIn(pastSignIn,owner,false);
    await expect(pastSignIn).toHaveURL(DASH + '/dashboard/bookings/' + id);
    await expect(pastSignIn.getByText(booked.booking_reference,{exact:false})).toBeVisible();
  } finally { await context.close(); }
});

test('Stage 1 journey 13: customer data removal leaves money and lets the same phone book again', async ({ page }) => {
  const owner = await createOwner(page.request);
  const initial = await book(owner,{whatsapp_consent:true});
  const removed = await control(page.request,'stage-1-forget-customer',{merchant_id:owner.merchant.id,phone:'+919000000002'});
  expect(removed).toMatchObject({customers:1,bookings:1});
  await page.goto(customerPath(initial));
  await expect(page.getByRole('heading',{name:'Invalid or expired link',exact:true})).toBeVisible();
  const again = await book(owner,{start_time:'11:00'});
  await page.goto(customerPath(again));
  await expect(page.getByRole('heading',{name:'Manage your booking',exact:true})).toBeVisible();
  expect((await snapshot(owner)).bookings).toHaveLength(2);
});
