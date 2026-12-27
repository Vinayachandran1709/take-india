import { mkdir } from 'node:fs/promises';
import { resolve } from 'node:path';
import { randomUUID } from 'node:crypto';

import { test, expect } from '../acceptance/fixtures.mjs';
import { DASH, DAY, STORE, bookingId, book, claim, clock, createOwner, result, verifyAlertPhone } from './helpers.mjs';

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
  await shot(page,'returning-ready');
  await quick.getByRole('button',{name:'Add booking',exact:true}).click();
  await expect(quick.getByRole('status')).toContainText('Booked.');
  info.annotations.push({type:'typein-metric',description:JSON.stringify({key:'quick-add', taps:4, seconds:(Date.now()-started)/1000})});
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
  await quick.getByRole('button',{name:'Close',exact:true}).click();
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
