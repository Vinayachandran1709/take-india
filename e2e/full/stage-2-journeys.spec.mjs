import { mkdir } from 'node:fs/promises';
import { chromium } from '@playwright/test';
import { resolve } from 'node:path';
import { randomUUID } from 'node:crypto';

import { test, expect } from '../acceptance/fixtures.mjs';
import { fillTime } from '../time-input.mjs';
import { API, DASH, DAY, STORE, bookingId, book, claim, clock, createOwner, providerRoutes, result, verifyAlertPhone, ownerSession } from './helpers.mjs';

async function shot(page, filename, wide=false) {
  if (page.viewportSize().width >= 500 && !wide) return;
  const widths = page.viewportSize().width < 500 ? (wide ? [360,390] : [390]) : [1280];
  const folder = resolve('..','work','stage-2-screens');
  await mkdir(folder, { recursive:true });
  for (const width of widths) {
    await page.setViewportSize({width,height:850});
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    await page.screenshot({ path:resolve(folder, filename+'-'+width+'.png'), fullPage:true, scale:'css' });
  }
}

test('Stage 2 salon day checks a payment, adds a walk-in, and records cash and a return', async ({page}) => {
  const owner = await createOwner(page.request, {advance:'25'});
  const paid = await book(owner, {customer_name:'Synthetic Paid Client'});
  await claim(owner, paid);
  const missed = await book(owner, {customer_name:'Synthetic Missed Client',customer_phone:'9000000003',start_time:'11:00'});
  await claim(owner, missed);
  await result(await owner.call('POST','/merchants/me/bookings/'+await bookingId(owner,missed.booking_reference)+'/payment/received',{received:true}));
  await clock(page.request,'2030-01-07T06:31:00Z');
  await page.clock.setFixedTime(new Date('2030-01-07T06:31:00Z'));
  await owner.login();
  await page.goto(DASH + '/dashboard');
  const needs = page.getByRole('region',{name:'Needs you'});
  await expect(needs.getByText('Synthetic Paid Client', {exact:false})).toBeVisible();
  await shot(page,'today',true);
  await needs.getByRole('button',{name:'Received',exact:true}).click();
  await page.getByRole('dialog').getByRole('button',{name:'Continue',exact:true}).click();
  await expect(needs.getByText('Synthetic Paid Client',{exact:false})).toHaveCount(0);
  const nav = page.getByRole('navigation',{name:'Dashboard',exact:true});
  await nav.getByRole('button',{name:'Quick add',exact:true}).or(page.getByRole('button',{name:'Quick add',exact:true})).first().click();
  const quick = page.getByRole('dialog',{name:'Quick add'});
  await quick.getByLabel('Phone or name').fill('9000000008');
  await quick.getByLabel('Name',{exact:true}).fill('Synthetic Walk In');
  await quick.getByRole('button',{name:'Synthetic service',exact:true}).click();
  await quick.getByRole('button',{name:'Now',exact:true}).click();
  await quick.getByRole('button',{name:'Add booking',exact:true}).click();
  await expect(quick.getByRole('status')).toContainText('Booked.');
  await shot(page,'quick-add-saved');
  await quick.getByRole('button',{name:'Close',exact:true}).click();
  const row = page.getByRole('listitem').filter({has:page.getByRole('heading',{name:'Synthetic Walk In',exact:true})});
  await expect(row).toBeVisible();
  await row.getByRole('button',{name:'Done',exact:true}).click();
  const finish = page.getByRole('dialog',{name:'Finish visit'});
  await finish.getByRole('button',{name:'Received ₹100',exact:true}).click();
  await finish.getByLabel('Method',{exact:true}).selectOption({label:'Cash'});
  await finish.getByRole('button',{name:'4 weeks',exact:true}).click();
  await shot(page,'finish-cash');
  await finish.getByRole('button',{name:'Save',exact:true}).click();
  await expect(row.getByText('Done',{exact:true})).toBeVisible();
  const missedRow = page.getByRole('listitem').filter({has:page.getByRole('heading',{name:'Synthetic Missed Client',exact:true})});
  await missedRow.getByRole('button',{name:"Didn't come",exact:true}).click();
  await page.getByRole('dialog').getByRole('button',{name:'Yes, save',exact:true}).click();
  await expect(page.getByRole('dialog').getByText('Attendance saved.')).toBeVisible();
  await page.getByRole('dialog').getByRole('button',{name:'Close',exact:true}).click();
  await page.goto(DASH + '/dashboard/money');
  await expect(page.getByRole('heading',{name:'By person',exact:true})).toBeVisible();
  await expect(page.getByText('Cash',{exact:true})).toBeVisible();
  await expect(page.getByText('₹100',{exact:true})).toBeVisible();
  await shot(page,'money-day');
  await page.getByRole('button',{name:'Month',exact:true}).click();
  await expect(page.getByText('From bookings',{exact:true})).toBeVisible();
  await shot(page,'money-month');
});

test('Stage 2 a returning client books in four steps after opening Quick add', async ({page}, info) => {
  const owner = await createOwner(page.request);
  const first = await book(owner,{customer_name:'Synthetic Returning'});
  await clock(page.request,'2030-01-06T00:00:00Z');
  await owner.login();
  await page.clock.setFixedTime(new Date('2030-01-06T00:00:00Z'));
  await page.goto(DASH + '/dashboard/bookings/'+await bookingId(owner,first.booking_reference));
  await expect(page.getByRole('heading',{name:'Money',exact:true})).toBeVisible();
  await shot(page,'booking-detail',true);
  await page.getByRole('button',{name:'Quick add',exact:true}).click();
  const quick = page.getByRole('dialog',{name:'Quick add'});
  const started = Date.now();
  await quick.getByLabel('Phone or name',{exact:true}).fill('9000000002');
  await quick.getByRole('button',{name:/Synthetic Returning/}).click();
  const time = quick.getByRole('button',{name:/^Today.*AM|^Today.*PM|^Tomorrow.*AM|^Tomorrow.*PM/}).first();
  await time.click();
  await quick.getByRole('button',{name:'Add booking',exact:true}).click();
  await expect(quick.getByRole('status')).toContainText('Booked.');
  const seconds = (Date.now() - started) / 1000;
  info.annotations.push(
    {type:'typein-metric',description:JSON.stringify({name:'quick_add_taps',value:4})},
    {type:'typein-metric',description:JSON.stringify({name:'quick_add_ms',value:Math.round(seconds*1000)})},
  );
  expect(seconds).toBeLessThanOrEqual(10);
  await shot(page,'returning-saved');
});

test('Stage 2 staff without an unlock can book and cannot change UPI, open Money or export', async ({page}) => {
  const owner = await createOwner(page.request);
  await result(await owner.call('PUT','/auth/pin',{pin:'7092',password:owner.password}));
  await owner.login();
  await page.goto(DASH+'/dashboard');
  await expect(page.getByRole('heading',{name:'Today',exact:true})).toBeVisible();
  await page.getByRole('button',{name:'Quick add',exact:true}).first().click();
  const quick = page.getByRole('dialog',{name:'Quick add'});
  await expect(quick.getByRole('button',{name:'Synthetic service',exact:true})).toBeVisible();
  await expect(page.getByRole('dialog',{name:'Owner PIN'})).toHaveCount(0);
  await quick.getByLabel('Phone or name').fill('9000000009');
  await quick.getByLabel('Name',{exact:true}).fill('Synthetic Staff Booking');
  await quick.getByRole('button',{name:'Synthetic service',exact:true}).click();
  await quick.getByRole('button',{name:'Pick a day',exact:true}).click();
  await quick.getByLabel('Date',{exact:true}).fill(DAY);
  await quick.getByRole('button',{name:/10:00 AM$/}).click();
  await quick.getByRole('button',{name:'Add booking',exact:true}).click();
  await expect(quick.getByRole('status')).toContainText('Booked.');
  await quick.getByRole('button',{name:'Close',exact:true}).click();
  const downloads = [];
  page.on('download', file => downloads.push(file.suggestedFilename()));
  for (const route of ['/dashboard/settings','/dashboard/money','/dashboard/clients']) {
    await page.goto(DASH+route);
    if (route.endsWith('/clients')) await page.getByRole('button',{name:'Export CSV',exact:true}).click();
    const lock = page.getByRole('dialog',{name:'Owner PIN'});
    await expect(lock).toBeVisible();
    await shot(page,route.endsWith('settings')?'pin-settings':route.endsWith('money')?'pin-money':'pin-export');
    if (route.endsWith('settings')) {
      await lock.getByLabel('Owner PIN',{exact:true}).fill('7092');
      await lock.getByRole('button',{name:'Unlock',exact:true}).click();
      await expect(page.getByRole('button',{name:'Lock now',exact:true})).toBeVisible();
      await expect(lock).toHaveCount(0);
      await shot(page,'owner-settings');
      await page.getByRole('button',{name:'Lock now',exact:true}).click();
      await expect(page).toHaveURL(DASH+'/dashboard');
    } else if (route.endsWith('/clients')) {
      expect(downloads).toHaveLength(0);
      const download = page.waitForEvent('download');
      await lock.getByLabel('Owner PIN',{exact:true}).fill('7092');
      await lock.getByRole('button',{name:'Unlock',exact:true}).click();
      expect((await download).suggestedFilename()).toMatch(/\.csv$/);
      expect(downloads).toHaveLength(1);
    } else await lock.getByRole('button',{name:'Close',exact:true}).click();
  }
});

test('Stage 2 class students import and class attendance see the same household records', async ({page}) => {
  const owner = await createOwner(page.request,{vertical:'YOGA_DANCE', mode:'BATCH', capacity:25, advance:'25'});
  await result(await owner.call('POST','/merchants/me/plan-offers',{
    name:'Monthly Synthetic', kind:'MONTHLY', price:'700', months:1, service_ids:[owner.service.id],
  }),201);
  await page.goto(DASH + '/dashboard/clients/import');
  const csv = 'Name,Phone,Plan,Batch,Paid till\n' + Array.from({length:20},(_,index)=>
    `Synthetic Student ${index+1},98765121${String(index).padStart(2,'0')},Monthly Synthetic,Synthetic service Mon 10:00,7/1/2030`).join('\n');
  await page.getByLabel('File',{exact:true}).setInputFiles({name:'synthetic.csv',mimeType:'text/csv',buffer:Buffer.from(csv)});
  await page.getByRole('button',{name:'Preview',exact:true}).click();
  await expect(page.getByText('20 ready · 0 with a problem',{exact:true})).toBeVisible();
  await shot(page,'client-import-preview',true);
  await page.getByRole('button',{name:/^Import 20/}).click();
  await expect(page.getByText('20 added · 0 updated.',{exact:true})).toBeVisible();
  await page.getByRole('link',{name:'Open students',exact:true}).click();
  await expect(page.getByRole('link',{name:'Synthetic Student 1',exact:true})).toBeVisible();
  await shot(page,'clients',true);
  await page.getByRole('link',{name:'Synthetic Student 1',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Synthetic Student 1',exact:true})).toBeVisible();
  await expect(page.getByRole('heading',{name:'People',exact:true})).toBeVisible();
  await shot(page,'client-profile');
  await result(await owner.call('PATCH','/services/'+owner.service.id,{demo_seats_per_session:1}));
  for (const [name,phone,trial] of [
    ['Synthetic One-Time Student','9000000004',false],['Synthetic Trial Student','9000000005',true],
  ]) {
    await page.goto(STORE+'/'+owner.merchant.slug+'/services/'+owner.service.id+'?date='+DAY);
    if(trial) await page.getByRole('checkbox',{name:/Book a free trial seat/}).check();
    await page.getByRole('button',{name:/10:00 AM.*11:00 AM/}).click();
    await page.getByLabel('Full name',{exact:true}).fill(name);
    await page.getByLabel('Mobile number',{exact:true}).fill(phone);
    const created=page.waitForResponse(r=>r.url()===API+'/bookings/initiate' && r.request().method()==='POST');
    await page.getByRole('button',{name:trial?'Confirm booking':'Hold my time and pay',exact:true}).click();
    const booking=await result(await created,201);
    if (!trial) {
      await page.getByRole('button',{name:"I've paid",exact:true}).click();
      await expect(page.getByText(/will check the payment and confirm/)).toBeVisible();
      const id=await bookingId(owner,booking.booking_reference);
      await result(await owner.call('POST','/merchants/me/bookings/'+id+'/payment/received',{received:true}));
    } else await expect(page.getByText('Booking confirmed!',{exact:true})).toBeVisible();
  }
  await page.goto(DASH + '/dashboard/classes/'+owner.batches[0].id+'/'+DAY);
  await expect(page.getByRole('link',{name:'Synthetic Student 1',exact:true})).toBeVisible();
  await expect(page.getByRole('link',{name:'Synthetic One-Time Student',exact:true})).toBeVisible();
  await expect(page.getByRole('link',{name:'Synthetic Trial Student',exact:true})).toBeVisible();
  await shot(page,'class-roster',true);
  await clock(page.request,'2030-01-07T05:01:00Z');
  await owner.login();
  await page.reload();
  await page.getByRole('button',{name:'Mark the rest present',exact:true}).click();
  await page.getByRole('dialog').getByRole('button',{name:'Continue',exact:true}).click();
  await expect(page.getByText(/22 of 22 came/)).toBeVisible();
  await page.goto(DASH+'/dashboard/follow-up?tab=fees');
  await expect(page.getByRole('heading',{name:'Synthetic Student 1',exact:true})).toBeVisible();
  const plans=await result(await owner.call('GET','/merchants/me/plans'));
  const student=plans.find(row=>row.person==='Synthetic Student 1');
  expect(student.paid_till).toBe(DAY);
  const privatePlan=await result(await owner.call('POST','/merchants/me/plans/'+student.id+'/link'));
  await page.goto(privatePlan.url);
  await page.getByRole('button',{name:'Pay ₹700',exact:true}).click();
  await page.getByRole('button',{name:"I've paid",exact:true}).click();
  await expect(page.getByRole('status')).toContainText('will check your payment');
  await page.goto(DASH+'/dashboard');
  const attention=page.getByRole('region',{name:'Needs you'});
  const decision=page.waitForResponse(r=>r.url()===API+'/merchants/me/plans/'+student.id+'/decision' && r.request().method()==='POST');
  await attention.getByRole('button',{name:'Received',exact:true}).click();
  await page.getByRole('dialog').getByRole('button',{name:'Continue',exact:true}).click();
  expect(await result(await decision)).toEqual({status:'ACTIVE',can_prepare_message:false});
  await expect(page.getByRole('status').filter({hasText:'Plan is active. No permission for WhatsApp messages yet.'})).toBeVisible();
  const renewed=await result(await owner.call('GET','/merchants/me/plans/'+student.id));
  // The first day not paid for is 8 January, which anchors this imported plan's renewal.
  expect(renewed.paid_till).toBe('2030-02-07');
  await page.goto(privatePlan.url);
  await expect(page.getByText(/^Active · Paid till 7 Feb(?: 2030)?$/)).toBeVisible();
  const alternative=await result(await owner.call('POST','/services/'+owner.service.id+'/batch-schedules',{
    day_of_week:2, start_time:'11:00', end_time:'12:00', max_capacity:25,
  }),201);
  await page.clock.setFixedTime(new Date('2030-01-07T05:01:00Z'));
  await page.goto(DASH+'/dashboard/plans/'+student.id);
  await page.getByRole('button',{name:'Move to another batch',exact:true}).click();
  const move=page.getByRole('dialog',{name:'Move to another batch'});
  await move.getByLabel('Move from this date',{exact:true}).fill('2030-01-08');
  await move.getByRole('checkbox',{name:/Mon.*10:00 AM/}).check();
  await move.getByRole('checkbox',{name:/Tue.*11:00 AM/}).check();
  await shot(page,'move-student');
  await move.getByRole('button',{name:'Save',exact:true}).click();
  await expect(move).toHaveCount(0);
  const monday=await result(await owner.call('GET','/merchants/me/classes/'+owner.batches[0].id+'/2030-01-07'));
  const nextMonday=await result(await owner.call('GET','/merchants/me/classes/'+owner.batches[0].id+'/2030-01-14'));
  const tuesday=await result(await owner.call('GET','/merchants/me/classes/'+alternative.id+'/2030-01-08'));
  expect(monday.roster.some(row=>row.name==='Synthetic Student 1' && row.mark==='PRESENT')).toBe(true);
  expect(nextMonday.roster.some(row=>row.name==='Synthetic Student 1')).toBe(false);
  expect(tuesday.roster.some(row=>row.name==='Synthetic Student 1')).toBe(true);
});

test('Stage 2 setup checklist and one request for storefront availability', async ({page}) => {
  const owner = await createOwner(page.request);
  await verifyAlertPhone(owner);
  await page.goto(DASH + '/dashboard/setup');
  await expect(page.getByRole('heading',{name:'Finish setting up',exact:true})).toBeVisible();
  await expect(page.getByRole('heading',{name:'Go live',exact:true})).toBeVisible();
  await shot(page,'setup');
  const requests = [];
  page.on('request', row => {
    const url = new URL(row.url());
    if (url.pathname.endsWith('/opening-times') && !url.searchParams.has('date')) requests.push(url.pathname);
  });
  await page.goto(STORE+'/'+owner.merchant.slug);
  await expect(page.getByText(/^Next free:/)).toBeVisible();
  expect(requests).toHaveLength(1);
  await shot(page,'store-next-free');
  const booking = await book(owner);
  await page.goto(STORE+'/manage/'+booking.management_token);
  await expect(page.getByRole('link',{name:'Book again',exact:true})).toBeVisible();
  await shot(page,'private-booking');
});

test('Stage 2 a parent pays for three workshop seats and two come', async ({page}) => {
  const owner = await createOwner(page.request,{vertical:'YOGA_DANCE',mode:'BATCH',advance:'25'});
  const session = await result(await owner.call('POST','/merchants/me/classes/workshops',{
    request_id:randomUUID(), title:'Synthetic Workshop',day:DAY,start_time:'13:00',end_time:'14:00',
    capacity:4,price:'100',advance:'100',
  }),201);
  const path = '/merchants/me/classes/'+session.id+'/'+DAY;
  const lesson = await result(await owner.call('GET',path));
  await page.goto(STORE+'/'+owner.merchant.slug+'/services/'+lesson.service_id+'?date='+DAY);
  await page.getByRole('button',{name:/1:00 PM.*2:00 PM/}).click();
  await page.getByLabel('Full name').fill('Synthetic Parent');
  await page.getByLabel('Mobile number').fill('9000000004');
  await page.getByRole('radio',{name:'Someone else',exact:true}).check();
  await page.getByLabel('Their name',{exact:true}).fill('Synthetic Guest One');
  await page.getByRole('combobox',{name:/^How many people/}).selectOption('3');
  await expect(page.getByLabel('Person 1',{exact:true})).toHaveValue('Synthetic Guest One');
  await page.getByLabel('Person 2',{exact:true}).fill('Synthetic Guest Two');
  await page.getByLabel('Person 3',{exact:true}).fill('Synthetic Guest Three');
  await expect(page.getByText('All 3 seats move or cancel together.',{exact:true})).toBeVisible();
  await shot(page,'workshop-three-guests');
  const created = page.waitForResponse(r=>r.url()===API+'/bookings/initiate' && r.request().method()==='POST');
  await page.getByRole('button',{name:'Hold my time and pay',exact:true}).click();
  const booking = await result(await created,201);
  expect(booking.seats).toBe(3);
  await expect(page.getByRole('heading',{name:'Pay ₹300 to confirm',exact:true})).toBeVisible();
  await shot(page,'workshop-payment');
  await page.getByRole('button',{name:"I've paid",exact:true}).click();
  await expect(page.getByText(/will check the payment and confirm your booking/)).toBeVisible();
  const id = await bookingId(owner,booking.booking_reference);
  await page.goto(DASH+'/dashboard/bookings/'+id);
  await page.getByRole('button',{name:'Payment received (₹300)',exact:true}).click();
  await page.getByRole('dialog').getByRole('button',{name:'Continue',exact:true}).click();
  await expect(page.getByText('₹300 received',{exact:true})).toBeVisible();
  await clock(page.request,'2030-01-07T08:00:00Z');
  await owner.login();
  await page.goto(DASH+'/dashboard/classes/'+session.id+'/'+DAY);
  for (const [person,mark] of [['One','Present'],['Two','Present'],['Three','Absent']]) {
    const row=page.getByRole('listitem').filter({has:page.getByRole('link',{name:'Synthetic Guest '+person,exact:true})});
    await row.getByRole('button',{name:mark,exact:true}).click();
    await expect(row.getByRole('button',{name:mark,exact:true})).toHaveAttribute('aria-pressed','true');
  }
  await expect(page.getByText(/2 of 3 came/)).toBeVisible();
  await shot(page,'workshop-attendance');
  const detail = await result(await owner.call('GET','/merchants/me/bookings/'+id));
  expect(detail.booking_status).toBe('COMPLETED');
  expect(Number(detail.amount_paid)).toBe(300);
});

test('Stage 2 closed hours preserve a booked visit and remove store times', async ({page}) => {
  const owner = await createOwner(page.request);
  const existing = await book(owner,{start_time:'14:00'});
  const id = await bookingId(owner,existing.booking_reference);
  await page.goto(DASH+'/dashboard/block-time');
  await page.getByRole('combobox',{name:'Exception type',exact:true}).selectOption('BLOCK_HOURS');
  await page.getByLabel('Exception date',{exact:true}).fill(DAY);
  await fillTime(page,'Exception starts','14:00');
  await fillTime(page,'Exception ends','16:00');
  await page.getByRole('button',{name:'Preview exception',exact:true}).click();
  await expect(page.getByText('This visit is still booked.',{exact:true})).toBeVisible();
  await shot(page,'closed-hours-review');
  await page.getByRole('checkbox',{name:/approve this exact schedule change/}).check();
  await page.getByRole('button',{name:'Confirm reviewed change',exact:true}).click();
  await expect(page.getByText('Close a few hours',{exact:false}).last()).toBeVisible();
  await page.goto(STORE+'/'+owner.merchant.slug+'/services/'+owner.service.id+'?date='+DAY);
  await expect(page.getByRole('button',{name:'10:00 AM',exact:true})).toBeVisible();
  for (const hour of ['2:00 PM','2:30 PM','3:00 PM','3:30 PM'])
    await expect(page.getByRole('button',{name:hour,exact:true})).toHaveCount(0);
  const saved=await result(await owner.call('GET','/merchants/me/bookings/'+id));
  expect(saved.booking_status).toBe('CONFIRMED');
  expect(saved.start_time).toBe('14:00:00');
});

test('Stage 2 keeps the day offline and one booking survives a slow double submit', async ({page,context}) => {
  const owner=await createOwner(page.request);
  await book(owner,{customer_name:'Synthetic Already Booked'});
  await clock(page.request,'2030-01-06T00:00:00Z');
  await owner.login();
  await page.clock.setFixedTime(new Date('2030-01-06T00:00:00Z'));
  await page.goto(DASH+'/dashboard');
  await page.getByRole('button',{name:/^Tomorrow/}).click();
  await expect(page.getByText('Synthetic Already Booked',{exact:true})).toBeVisible();
  await context.setOffline(true);
  try {
    await expect(page.getByText(/Showing the list from/)).toBeVisible();
    await expect(page.getByText('Synthetic Already Booked',{exact:true})).toBeVisible();
    await expect(page.getByRole('button',{name:'Quick add',exact:true}).first()).toBeDisabled();
    await shot(page,'today-offline');
  } finally {
    await context.setOffline(false);
  }
  await expect(page.getByText(/Showing the list from/)).toHaveCount(0);
  await page.getByRole('button',{name:'Quick add',exact:true}).first().click();
  const quick=page.getByRole('dialog',{name:'Quick add'});
  await quick.getByLabel('Phone or name').fill('9000000003');
  await quick.getByLabel('Name',{exact:true}).fill('Synthetic Slow Request');
  await quick.getByRole('button',{name:'Synthetic service',exact:true}).click();
  await quick.getByRole('button',{name:'Pick a day',exact:true}).click();
  await quick.getByLabel('Date',{exact:true}).fill(DAY);
  await quick.getByRole('button',{name:/11:00 AM$/}).click();
  let release;
  const hold=new Promise(resolve=>{release=resolve;});
  await page.route(API+'/bookings/manual',async route=>{await hold; await route.continue();});
  try {
    const button=quick.getByRole('button',{name:'Add booking',exact:true});
    await button.evaluate(el=>{el.click();el.click();});
    await expect(quick.getByRole('button',{name:'Saving…',exact:true})).toBeDisabled();
  } finally {
    release();
  }
  await expect(quick.getByRole('status')).toContainText('Booked.');
  const rows=await result(await owner.call('GET','/merchants/me/bookings?period=all'));
  expect(rows.items.filter(row=>row.customer_name==='Synthetic Slow Request')).toHaveLength(1);
});

test('Stage 2 install files serve a generic offline page and cache no private data', async () => {
  // Chrome deliberately prohibits installation in the default incognito test context.
  const context=await chromium.launchPersistentContext('', {
    channel:'chrome', serviceWorkers:'allow',
    proxy:{server:'http://127.0.0.1:1',bypass:'127.0.0.1'},
    args:['--disable-background-networking'],
  });
  try {
    const page=await context.newPage();
    await providerRoutes(page);
    await page.goto(DASH+'/login');
    const manifestURL=await page.locator('link[rel="manifest"]').getAttribute('href');
    const manifest=await result(await page.request.get(new URL(manifestURL,DASH).href));
    expect(manifest).toMatchObject({name:'typein',display:'standalone',start_url:'/dashboard'});
    for (const icon of manifest.icons) {
      const image=await page.request.get(new URL(icon.src,DASH).href);
      expect(image.ok()).toBe(true);
    }
    await page.waitForFunction(()=>Boolean(navigator.serviceWorker.controller));
    const cached=await page.evaluate(async()=>[].concat(...await Promise.all(
      (await caches.keys()).map(async key=>(await (await caches.open(key)).keys()).map(url=>new URL(url.url).pathname)),
    )));
    expect(cached).toEqual(['/offline.html']);
    const browserStorage=await page.evaluate(async()=>({
      local:Object.keys(localStorage),
      session:Object.keys(sessionStorage),
      databases:(await indexedDB.databases()).map(item=>item.name),
    }));
    expect(browserStorage).toEqual({local:[],session:[],databases:[]});
    const cdp=await context.newCDPSession(page);
    const status=await cdp.send('Page.getInstallabilityErrors');
    expect(status.installabilityErrors).toEqual([]);
    await context.setOffline(true);
    await page.goto(DASH+'/dashboard');
    await expect(page.getByText('You are offline. Check your internet and try again.',{exact:true})).toBeVisible();
    await expect(page.getByRole('link',{name:'Try again',exact:true})).toBeVisible();
  } finally {
    await context.close();
  }
});

test('Stage 2 a repeat preview omits one conflict and cancels this and later visits', async ({page}) => {
  const owner=await createOwner(page.request);
  await book(owner,{booking_date:'2030-01-11',customer_name:'Synthetic Conflict'});
  await page.clock.setFixedTime(new Date('2030-01-01T00:00:00Z'));
  await page.goto(DASH+'/dashboard');
  await page.getByRole('button',{name:'Quick add',exact:true}).first().click();
  const quick=page.getByRole('dialog',{name:'Quick add'});
  await quick.getByLabel('Phone or name').fill('9000000007');
  await quick.getByLabel('Name',{exact:true}).fill('Synthetic Repeat');
  await quick.getByRole('button',{name:'Synthetic service',exact:true}).click();
  await quick.getByRole('button',{name:'Pick a day',exact:true}).click();
  await quick.getByLabel('Date',{exact:true}).fill('2030-01-08');
  await quick.getByRole('button',{name:/10:00 AM/}).first().click();
  await quick.getByText('More options',{exact:true}).click();
  await quick.getByRole('checkbox',{name:'Repeat',exact:true}).check();
  await quick.getByRole('checkbox',{name:'Tue',exact:true}).check();
  await quick.getByRole('checkbox',{name:'Fri',exact:true}).check();
  await quick.getByLabel('How many visits',{exact:true}).fill('10');
  await quick.getByRole('checkbox',{name:/The customer agreed to WhatsApp messages/}).check();
  await quick.getByRole('button',{name:'Preview dates',exact:true}).click();
  const conflict=quick.getByRole('checkbox',{name:/^Fri,? 11 Jan(?: 2030)? ·/});
  await expect(conflict).not.toBeChecked();
  await expect(quick.getByRole('listitem')).toHaveCount(10);
  await shot(page,'repeat-preview');
  await quick.getByRole('button',{name:'Save visits',exact:true}).click();
  await expect(quick.getByRole('status')).toContainText('9 visits added.');
  await quick.getByRole('link',{name:'Open booking',exact:true}).click();
  await page.getByRole('button',{name:'More',exact:true}).click();
  await page.getByRole('dialog',{name:'More booking actions'}).getByRole('button',{name:'Cancel booking',exact:true}).click();
  const cancel=page.getByRole('dialog',{name:'Who is cancelling?'});
  await cancel.getByRole('checkbox',{name:'This and all later visits',exact:true}).check();
  await cancel.getByRole('button',{name:'We need to cancel',exact:true}).click();
  await expect(page.getByText('Cancelled',{exact:true}).first()).toBeVisible();
  const list=await result(await owner.call('GET','/merchants/me/bookings?period=all'));
  expect(list.items.filter(item=>item.customer_name==='Synthetic Repeat').map(item=>item.booking_status))
    .toEqual(Array(9).fill('CANCELLED'));
  expect(list.items.find(item=>item.customer_name==='Synthetic Conflict').booking_status).toBe('CONFIRMED');
  await page.getByRole('button',{name:'More',exact:true}).click();
  await page.getByRole('dialog',{name:'More booking actions'}).getByRole('button',{name:'Send message',exact:true}).click();
  await expect(page.getByRole('textbox',{name:'Message',exact:true})).toHaveValue(/Also cancelled:/);
  await shot(page,'repeat-cancellation-draft');
});

test('Stage 2 a ten-session plan is joined, paid, used and adjusted', async ({page}) => {
  const owner = await createOwner(page.request, {advance:'25'});
  const offer = await result(await owner.call('POST','/merchants/me/plan-offers',{
    name:'Synthetic Ten Sessions', kind:'SESSIONS', price:'1500', sessions:10, valid_days:90,
    service_ids:[owner.service.id],
  }),201);
  await page.goto(STORE+'/'+owner.merchant.slug+'/plans/'+offer.id);
  await page.getByLabel('Full name',{exact:true}).fill('Synthetic Plan Buyer');
  await page.getByLabel('Mobile number',{exact:true}).fill('9000000005');
  await page.getByLabel('Start date',{exact:true}).fill(DAY);
  await page.getByRole('button',{name:'Join',exact:true}).click();
  await expect(page.getByRole('button',{name:"I've paid",exact:true})).toBeVisible();
  await shot(page,'plan-join-payment');
  await page.getByRole('button',{name:"I've paid",exact:true}).click();
  await expect(page.getByText(/will check your payment/)).toBeVisible();
  await page.getByRole('link',{name:'Save your private plan page',exact:true}).click();
  await page.waitForURL(url => /^\/plan\/[A-Za-z0-9_-]{43}$/.test(url.pathname));
  await expect(page.getByRole('heading',{name:'Synthetic Ten Sessions',exact:true})).toBeVisible();
  const privatePage = page.url();
  await page.goto(DASH+'/dashboard');
  const attention = page.getByRole('region',{name:'Needs you'});
  const decision=page.waitForResponse(r=>r.url().endsWith('/decision') && r.request().method()==='POST');
  await attention.getByRole('button',{name:'Received',exact:true}).click();
  await page.getByRole('dialog').getByRole('button',{name:'Continue',exact:true}).click();
  expect(await result(await decision)).toEqual({status:'ACTIVE',can_prepare_message:true});
  const message=page.getByRole('dialog',{name:/Message/});
  await expect(message.getByRole('textbox',{name:'Message'})).toHaveValue(/is active/);
  await expect(message.getByRole('link',{name:'Open WhatsApp'})).toBeVisible();
  await page.goto(privatePage);
  await expect(page.getByText(/10 sessions left/)).toBeVisible();
  await shot(page,'active-private-plan');
  await page.getByRole('link',{name:'Synthetic service',exact:true}).click();
  await page.getByLabel('Booking date',{exact:true}).fill(DAY);
  await page.getByRole('button',{name:'10:00 AM',exact:true}).click();
  await expect(page.getByText('Included in your plan',{exact:true})).toBeVisible();
  const created=page.waitForResponse(r=>r.url()===API+'/plans/book' && r.request().method()==='POST');
  await page.getByRole('button',{name:'Confirm booking',exact:true}).click();
  const booking=await result(await created,201);
  await expect(page.getByText('Booking confirmed!',{exact:true})).toBeVisible();
  await clock(page.request,'2030-01-07T05:00:00Z');
  await page.clock.setFixedTime(new Date('2030-01-07T05:00:00Z'));
  await owner.login();
  const id=await bookingId(owner,booking.booking_reference);
  await page.goto(DASH+'/dashboard/bookings/'+id);
  await page.getByRole('button',{name:'Done',exact:true}).click();
  const finish=page.getByRole('dialog',{name:'Finish visit'});
  const finished=page.waitForResponse(r=>r.url()===API+'/merchants/me/bookings/'+id+'/finish' && r.request().method()==='POST');
  await finish.getByRole('button',{name:'Save',exact:true}).click();
  await result(await finished);
  await expect(finish).toHaveCount(0);
  const ownerBooking=await result(await owner.call('GET','/merchants/me/bookings/'+id));
  expect(ownerBooking.booking_status).toBe('COMPLETED');
  expect(ownerBooking.source).toBe('PLAN');
  await page.goto(privatePage);
  await expect(page.getByText(/9 sessions left/)).toBeVisible();
  expect(Boolean(ownerBooking.client_plan_id)).toBe(true);
  await page.goto(DASH+'/dashboard/plans/'+ownerBooking.client_plan_id);
  await page.getByRole('main').getByRole('button',{name:'More',exact:true}).click();
  const actions = page.getByRole('dialog',{name:'More plan actions'});
  await shot(page,'plan-more-actions');
  await actions.getByRole('button',{name:'Add or take back a session',exact:true}).click();
  const adjust=page.getByRole('dialog',{name:'Adjust sessions'});
  await adjust.getByRole('combobox',{name:/^Change\b/}).selectOption({label:'Take back one session'});
  await adjust.getByLabel('Reason',{exact:true}).fill('Synthetic adjustment');
  await shot(page,'plan-adjust-session');
  await adjust.getByRole('button',{name:'Save',exact:true}).click();
  await expect(page.getByText(/8 sessions left/)).toBeVisible();
  await page.goto(privatePage);
  await expect(page.getByText(/8 sessions left/)).toBeVisible();
});

test('Stage 2 one room prevents two staff from booking the same time', async ({page}) => {
  const owner = await createOwner(page.request);
  const first = await result(await owner.call('POST','/staff',{name:'Synthetic First Staff'}),201);
  const second = await result(await owner.call('POST','/staff',{name:'Synthetic Second Staff'}),201);
  await result(await owner.call('PATCH','/services/'+owner.service.id,{staff_member_ids:[first.id,second.id]}));
  await result(await owner.call('PATCH','/merchant/me',{station_limit:1,show_staff_to_customers:true}));
  await book(owner,{staff_member_id:first.id,customer_name:'Synthetic First Room',start_time:'14:00'});
  await page.goto(STORE+'/'+owner.merchant.slug+'/services/'+owner.service.id+'?date='+DAY);
  await expect(page.getByRole('button',{name:'3:00 PM',exact:true})).toBeVisible();
  await expect(page.getByRole('button',{name:'2:00 PM',exact:true})).toHaveCount(0);
  await page.clock.setFixedTime(new Date('2030-01-01T00:00:00Z'));
  await page.goto(DASH+'/dashboard');
  await page.getByRole('button',{name:'Quick add',exact:true}).first().click();
  const quick=page.getByRole('dialog',{name:'Quick add'});
  await quick.getByLabel('Phone or name').fill('9000000006');
  await quick.getByLabel('Name',{exact:true}).fill('Synthetic Second Room');
  await quick.getByRole('button',{name:'Synthetic service',exact:true}).click();
  await quick.getByRole('button',{name:'Other time',exact:true}).click();
  await quick.getByLabel('Date',{exact:true}).fill(DAY);
  await fillTime(quick,'start','14:00');
  await quick.getByRole('button',{name:'Add booking',exact:true}).click();
  await expect(quick.getByRole('alert')).toContainText('All 1 places are taken at this time.');
  await shot(page,'one-room-conflict');
  const bookings=await result(await owner.call('GET','/merchants/me/bookings?period=all'));
  expect(bookings.items.map(row=>row.customer_name)).toEqual(['Synthetic First Room']);
});

test('Stage 2 clinic drafts use neutral words and no private notes are requested', async ({page}) => {
  const owner=await createOwner(page.request,{vertical:'BEAUTY_CLINIC'});
  await book(owner,{booking_date:'2030-01-02',customer_name:'Synthetic Clinic Client',whatsapp_consent:true});
  const follow=await book(owner,{customer_name:'Synthetic Clinic Client',whatsapp_consent:true});
  const followId=await bookingId(owner,follow.booking_reference);
  await page.goto(STORE+'/'+owner.merchant.slug+'/services/'+owner.service.id+'?date=2030-01-08');
  await page.getByRole('button',{name:'10:00 AM',exact:true}).click();
  await expect(page.getByLabel(/note/i)).toHaveCount(0);
  const item=await result(await owner.call('GET','/merchants/me/bookings/'+followId));
  await page.goto(DASH+'/dashboard/clients/'+item.customer_id);
  await expect(page.getByRole('heading',{name:'Synthetic Clinic Client',exact:true})).toBeVisible();
  await page.getByRole('button',{name:'Add person',exact:true}).click();
  await expect(page.getByLabel('Note',{exact:true})).toHaveCount(0);
  await shot(page,'clinic-person-no-note');
  await clock(page.request,'2030-01-06T04:00:00Z');
  await owner.login();
  await page.goto(DASH+'/dashboard/follow-up?tab=reminders');
  await page.getByRole('listitem').filter({has:page.getByRole('heading',{name:'Synthetic Clinic Client',exact:true})})
    .getByRole('button',{name:'Send',exact:true}).click();
  const draft=page.getByRole('textbox',{name:'Message',exact:true});
  await expect(draft).toHaveValue(/visit/i);
  expect(await draft.inputValue()).not.toContain('Synthetic service');
  await shot(page,'clinic-neutral-draft');
});

test('Stage 2 a new owner completes all eight setup steps', async ({page,context}) => {
  const id=randomUUID().slice(0,8);
  const email='synthetic-'+id+'@example.com';
  const password=randomUUID()+randomUUID();
  await page.goto(DASH+'/signup');
  await page.getByLabel('Email address').fill(email);
  await page.getByLabel('Password',{exact:true}).fill(password);
  await page.getByRole('button',{name:'Create account',exact:true}).click();
  await expect(page.getByRole('heading',{name:/Step 2 of 4/})).toBeVisible();
  await page.getByLabel('Business type',{exact:true}).selectOption('SALON');
  await page.getByLabel('Business name',{exact:true}).fill('Synthetic Setup '+id);
  await page.getByLabel('Owner name',{exact:true}).fill('Synthetic Owner');
  await page.getByLabel('Business WhatsApp number (customers message this number)').fill('9000000001');
  await page.getByLabel('City',{exact:true}).fill('Chennai');
  await page.getByLabel('Booking link name').fill('synthetic-'+id);
  await page.getByRole('button',{name:'Save business details',exact:true}).click();
  await page.getByLabel('First service name').fill('Synthetic First Service');
  await page.getByLabel('Do you personally provide services?').selectOption('yes');
  await page.getByLabel('Price (₹)',{exact:true}).fill('100');
  await page.getByRole('button',{name:'Save first service',exact:true}).click();
  await page.getByRole('button',{name:'Finish setup',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Setup saved',exact:true})).toBeVisible();
  const merchant=await result(await page.request.get(API+'/auth/me',{headers:{Origin:DASH}}));
  const nonce=await result(await page.request.get(API+'/auth/csrf',{headers:{Origin:DASH}}));
  const owner=await ownerSession(page.request,merchant,email,password,nonce.csrf_token);
  await verifyAlertPhone(owner);
  await page.goto(DASH+'/dashboard/setup');
  const payment=page.getByRole('listitem').filter({has:page.getByRole('heading',{name:'5. Payment',exact:true})});
  await expect(payment.getByText('Done',{exact:true})).toBeVisible();
  await page.getByRole('button',{name:"I'm starting new",exact:true}).click();
  await expect(page.getByRole('button',{name:"I'm starting new",exact:true})).toHaveCount(0);
  await page.getByRole('link',{name:'Open Common questions',exact:true}).click();
  for(const [index, question] of ['Where is it?','When do I arrive?','How do I pay?'].entries()){
    await page.getByRole('button',{name:'Add question',exact:true}).click();
    await page.getByLabel('Question',{exact:true}).nth(index).fill(question);
    await page.getByLabel('Answer',{exact:true}).nth(index).fill('Synthetic answer '+(index+1));
  }
  await page.getByRole('button',{name:'Save',exact:true}).click();
  await expect(page.getByRole('status').filter({hasText:'Questions saved.'})).toBeVisible();
  await page.goto(DASH+'/dashboard/setup');
  await context.grantPermissions(['clipboard-read','clipboard-write'],{origin:DASH});
  await page.getByRole('button',{name:'Copy link',exact:true}).click();
  await expect(page.getByText('Link copied: Done',{exact:true})).toBeVisible();
  await page.getByRole('button',{name:"I've added typein to my phone",exact:true}).click();
  await expect(page.getByText('typein added to the phone: Done',{exact:true})).toBeVisible();
  const popup=page.waitForEvent('popup');
  await page.getByRole('button',{name:'Test booking',exact:true}).click();
  const store=await popup;
  await providerRoutes(store);
  await expect(store).toHaveURL(STORE+'/'+merchant.slug);
  await store.goto(STORE+'/'+merchant.slug+'/services/'+owner.service.id+'?date='+DAY);
  await store.getByRole('button',{name:'10:00 AM',exact:true}).click();
  await store.getByLabel('Full name',{exact:true}).fill('Synthetic Setup Guest');
  await store.getByLabel('Mobile number',{exact:true}).fill('9000000004');
  await store.getByRole('button',{name:'Confirm booking',exact:true}).click();
  await expect(store.getByText('Booking confirmed!',{exact:true})).toBeVisible();
  await store.close();
  await page.getByRole('button',{name:'Check for a new booking',exact:true}).click();
  await expect(page.getByText('8 of 8',{exact:true})).toBeVisible();
  await shot(page,'setup-complete');
  await page.getByRole('button',{name:'Cancel this test booking',exact:true}).click();
  await page.getByRole('dialog').getByRole('button',{name:'Continue',exact:true}).click();
  await expect(page.getByRole('status').filter({hasText:'Test booking cancelled.'})).toBeVisible();
  await expect(page.getByText('8 of 8',{exact:true})).toBeVisible();
});

test('Stage 2 owner day and Quick add keep controls reachable with long text', async ({page}) => {
  const owner=await createOwner(page.request);
  await result(await owner.call('PATCH','/services/'+owner.service.id,{price:'100000'}));
  const longName='Synthetic Customer With a Very Long Name for a Booking Who Is Bringing Another Person to the Appointment';
  await book(owner,{customer_name:longName});
  await page.setViewportSize({width:page.viewportSize().width<500?360:1280,height:850});
  await page.goto(DASH+'/dashboard');
  await page.getByRole('button',{name:/^Tomorrow/}).waitFor();
  await clock(page.request,'2030-01-06T00:00:00Z');
  await page.clock.setFixedTime(new Date('2030-01-06T00:00:00Z'));
  await owner.login();
  await page.reload();
  await page.getByRole('button',{name:/^Tomorrow/}).click();
  const card=page.getByRole('listitem').filter({has:page.getByRole('heading',{name:longName,exact:true})});
  await expect(card).toContainText(/₹1,00,000/);
  expect(await card.getByRole('link',{name:/^(Call|Chat)$/}).count()).toBe(2);
  await page.addStyleTag({content:'html { font-size: 200% !important; }'});
  await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth))
    .toBeLessThanOrEqual(page.viewportSize().width);
  await shot(page,'today-large-text',true);
  await page.getByRole('button',{name:'Quick add',exact:true}).first().click();
  const quick=page.getByRole('dialog',{name:'Quick add'});
  const field=quick.getByLabel('Phone or name',{exact:true});
  await field.focus();
  await expect(field).toBeFocused();
  await page.setViewportSize({width:page.viewportSize().width,height:460});
  const submit=quick.getByRole('button',{name:'Add booking',exact:true});
  await submit.scrollIntoViewIfNeeded();
  await expect(submit).toBeInViewport();
  await quick.getByRole('button',{name:'Close',exact:true}).click();
  await expect(page.getByRole('button',{name:'Quick add',exact:true}).first()).toBeFocused();
});

test('Stage 2 owner navigation, calendars, plans, follow-up and share fit the screen', async ({page}) => {
  const owner = await createOwner(page.request,{vertical:'YOGA_DANCE',mode:'BATCH'});
  await page.clock.setFixedTime(new Date('2030-01-01T00:00:00Z'));
  const pages = [
    ['more','More','more-menu'], ['bookings','Classes','bookings-calendar'],
    ['plans','Plans','plan-offers'], ['follow-up','Follow up','follow-up'],
    ['schedules','Class timetable','class-timetable'], ['share','Share your booking page','share'],
  ];
  for(const [route,heading,screenshot] of pages) {
    await page.goto(DASH+'/dashboard/'+route);
    await expect(page.getByRole('heading',{name:heading,exact:true})).toBeVisible();
    if (route==='schedules') {
      await expect(page.getByRole('button',{name:'Add a weekly class',exact:true})).toBeEnabled();
      await expect(page.getByRole('link',{name:/Open class/}).first()).toBeVisible();
    }
    if (route==='follow-up') await expect(page.getByText('No messages to send.',{exact:true})).toBeVisible();
    if (route==='bookings') await expect(page.getByRole('region',{name:'Selected day'}).getByText(/^No classes on/)).toBeVisible();
    if (route==='share') await expect(page.getByRole('heading',{name:'Update for your WhatsApp group',exact:true})).toBeVisible();
    await shot(page,screenshot);
    if (route==='bookings') {
      const calendar = page.getByRole('region',{name:'Booking calendar'});
      await calendar.getByRole('button',{name:'Open month'}).click();
      await calendar.getByRole('button',{name:/Monday, 7 January 2030, /}).click();
      const selected = page.getByRole('region',{name:'Selected day'});
      const classLink = selected.getByRole('link',{name:/Synthetic service/});
      await expect(classLink).toHaveAttribute('href','/dashboard/classes/'+owner.batches[0].id+'/'+DAY);
      await expect(classLink).toContainText('0 of 2 seats');
      if (page.viewportSize().width >= 1024) {
        expect((await selected.boundingBox()).x).toBeGreaterThan((await calendar.boundingBox()).x);
      }
      await shot(page,'bookings-month-class',true);
      await classLink.click();
      await expect(page).toHaveURL(DASH+'/dashboard/classes/'+owner.batches[0].id+'/'+DAY);
    }
    if (route==='plans') {
      await page.getByRole('button',{name:'Add plan',exact:true}).click();
      const editor=page.getByRole('dialog',{name:'Add plan',exact:true});
      await expect(editor.getByRole('combobox',{name:/^Months\b/})).toBeVisible();
      await shot(page,'plan-offer-monthly');
      await editor.getByRole('combobox',{name:/^Type\b/}).selectOption({label:'Sessions'});
      await expect(editor.getByLabel('Number of sessions',{exact:true})).toBeVisible();
      await shot(page,'plan-offer-sessions');
      const save = editor.getByRole('button',{name:'Save',exact:true});
      await save.scrollIntoViewIfNeeded();
      await expect(save).toBeInViewport();
      await shot(page,'plan-offer-save');
      await editor.getByRole('button',{name:'Close',exact:true}).click();
    }
  }
});


test('Stage 2 old links to hidden and inactive plans lead back to the store', async ({page}) => {
  const owner = await createOwner(page.request);
  const fields = {
    kind:'SESSIONS', price:'250', sessions:2, valid_days:30, service_ids:[owner.service.id],
  };
  const normal = await result(await owner.call('POST','/merchants/me/plan-offers',{
    ...fields,name:'Synthetic listed offer',show_on_store:true,is_active:true,
  }),201);
  await page.goto(STORE+'/'+owner.merchant.slug+'/plans/'+normal.id);
  await expect(page.getByRole('heading',{name:'Synthetic listed offer'})).toBeVisible();
  await page.getByLabel('Full name',{exact:true}).fill('Synthetic offline plan buyer');
  await page.getByLabel('Mobile number',{exact:true}).fill('9000000005');
  await page.getByRole('button',{name:'Join',exact:true}).click();
  await expect(page.getByRole('status')).toContainText(
    'Request sent. '+owner.merchant.business_name+' will contact you about the payment.',
  );
  const clientPage=await page.getByRole('link',{name:'Save your private plan page',exact:true}).getAttribute('href');
  const owned=(await result(await owner.call('GET','/merchants/me/plans')))
    .find(plan=>plan.person==='Synthetic offline plan buyer');
  expect(owned.status).toBe('REQUESTED');
  await result(await owner.call('POST','/merchants/me/plans/'+owned.id+'/decision',{action:'ACTIVATE'}));
  for (const state of [{show_on_store:false,is_active:true},{show_on_store:true,is_active:false}]) {
    await result(await owner.call('PUT','/merchants/me/plan-offers/'+normal.id,
      {...fields,...state,name:'Synthetic hidden offer'}));
    await page.goto(STORE+'/'+owner.merchant.slug+'/plans/'+normal.id);
    await expect(page.getByRole('heading',{name:'This plan is not available now.'})).toBeVisible();
    await expect(page.getByRole('link',{name:'Back to the store'})).toHaveAttribute('href','/'+owner.merchant.slug);
    await expect(page.getByText('Synthetic hidden offer')).toHaveCount(0);
  }
  await shot(page,'retired-plan');
  await page.goto(STORE+clientPage);
  await expect(page.getByRole('heading',{name:'Synthetic listed offer',exact:true})).toBeVisible();
  await expect(page.getByText(/^Active · 2 sessions left$/)).toBeVisible();
});



test('Stage 2 groups class days on the store and owner timetable', async ({page}) => {
  const owner = await createOwner(page.request,{vertical:'YOGA_DANCE',mode:'BATCH',capacity:4});
  const first = owner.batches[0];
  for (const weekday of [3,5]) await result(await owner.call('POST',
    '/services/'+owner.service.id+'/batch-schedules',{
      day_of_week:weekday,start_time:'10:00',end_time:'11:00',
      max_capacity:weekday===5?3:4,staff_member_id:first.staff_member_id,
    }),201);
  const offer=await result(await owner.call('POST','/merchants/me/plan-offers',{
    kind:'MONTHLY',name:'Synthetic Saturday-and-Weekday Practice with a Longer Name',
    price:'100000',months:1,show_on_store:true,is_active:true,service_ids:[owner.service.id],
  }),201);
  await page.goto(STORE+'/'+owner.merchant.slug+'/plans/'+offer.id);
  const group=page.getByRole('checkbox',{name:/Mon, Wed, Fri.*10:00 AM.*3 seats left/});
  await expect(group).toBeEnabled();
  await expect(page.getByText('₹1,00,000',{exact:false})).toBeVisible();
  await group.check();
  const friday=page.getByRole('checkbox',{name:'Fri · 10:00 AM',exact:true});
  await expect(friday).toBeChecked();
  await friday.uncheck();
  await expect(friday).not.toBeChecked();
  await shot(page,'rc2-group-join');
  if(page.viewportSize().width<500){
    await page.addStyleTag({content:'html { font-size: 200%; }'});
    await page.setViewportSize({width:390,height:510});
    const phone=page.getByRole('textbox',{name:'Mobile number',exact:true});
    await phone.focus();
    await expect(phone).toBeFocused();
    await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
    await page.screenshot({path:resolve('..','work','stage-2-screens','rc2-group-join-large-text-short-viewport.png'),scale:'css'});
  }
  await owner.login();
  await page.goto(DASH+'/dashboard/schedules');
  await expect(page.getByRole('heading',{name:'Class timetable'})).toBeVisible();
  await expect(page.getByText(/Mon, Wed, Fri.*10:00 AM/)).toHaveCount(1);
  await shot(page,'rc2-group-timetable');
  await page.getByText('Individual days',{exact:true}).click();
  await expect(page.getByRole('button',{name:'Edit schedule',exact:true})).toHaveCount(3);
  await shot(page,'rc2-group-timetable-days');
  await page.getByRole('button',{name:'Edit group',exact:true}).click();
  const sheet=page.getByRole('dialog',{name:'Edit group',exact:true});
  await expect(sheet.getByLabel('Day',{exact:true})).toHaveCount(0);
  await expect(sheet.getByText('Leave blank to keep each day’s capacity.')).toBeVisible();
  await shot(page,'rc2-edit-group');
});
