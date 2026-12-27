import { mkdir } from 'node:fs/promises';
import { chromium } from '@playwright/test';
import { resolve } from 'node:path';
import { randomUUID } from 'node:crypto';

import { test, expect } from '../acceptance/fixtures.mjs';
import { fillTime } from '../time-input.mjs';
import { API, DASH, DAY, STORE, bookingId, book, claim, clock, createOwner, providerRoutes, result, verifyAlertPhone } from './helpers.mjs';

async function shot(page, filename, wide=false) {
  if (page.viewportSize().width >= 500 && !wide) return;
  const widths = page.viewportSize().width < 500 ? (wide ? [360,390] : [390]) : [1280];
  const folder = resolve('..','work','stage-2-screens');
  await mkdir(folder, { recursive:true });
  for (const width of widths) {
    await page.setViewportSize({width,height:850});
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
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
  await quick.getByRole('button',{name:'10:00 AM',exact:true}).click();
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
      await expect(page.getByRole('heading',{name:'Owner PIN',exact:true})).toBeVisible();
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
  await shot(page,'client-profile');
  await page.goto(DASH + '/dashboard/classes/'+owner.batches[0].id+'/'+DAY);
  await expect(page.getByRole('link',{name:'Synthetic Student 1',exact:true})).toBeVisible();
  await shot(page,'class-roster',true);
  await clock(page.request,'2030-01-07T05:01:00Z');
  await owner.login();
  await page.reload();
  await page.getByRole('button',{name:'Mark the rest present',exact:true}).click();
  await page.getByRole('dialog').getByRole('button',{name:'Continue',exact:true}).click();
  await expect(page.getByText(/20 of 20 came/)).toBeVisible();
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
  await quick.getByRole('button',{name:'11:00 AM',exact:true}).click();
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
  const conflict=quick.getByRole('checkbox',{name:/2030-01-11/});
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
