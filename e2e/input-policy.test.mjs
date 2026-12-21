import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { canonicalTime, displayTime } from '../dashboard/src/lib/time.ts';
import { canonicalTime as storeCanonical, displayTime as storeDisplay } from '../storefront/src/lib/time.ts';
import { wholeRupeeDraft } from '../dashboard/src/lib/money.ts';
import { rupees } from '../storefront/src/lib/api.ts';

test('whole customer money display remains exact for legacy fractional values', () => {
  assert.equal(rupees('300.00'), '₹300');
  assert.equal(rupees('299.68'), '₹299.68');
});

test('money input drafts remove only zero decimals; legacy fractional money stays exact', () => {
  for (const [input, expected] of [['500.00','500'],['0.00','0'],['100.00','100'],['299.68','299.68'],['300','300']]) assert.equal(wholeRupeeDraft(input),expected);
});

test('12-hour input preserves canonical noon midnight and evening across frontends', () => {
  for (const [h, m, p, expected] of [['12','00','AM','00:00'],['12','00','PM','12:00'],['8','30','PM','20:30'],['1','05','AM','01:05'],['','00','AM',''],['13','00','PM',''],['1','60','AM',''],['1','0','PM','']]) {
    assert.equal(canonicalTime(h,m,p), expected);
    assert.equal(storeCanonical(h,m,p), expected);
  }
  for (const [value, expected] of [['00:00','12:00 AM'], ['12:00:00','12:00 PM'], ['20:00','8:00 PM']]) {
    assert.equal(displayTime(value), expected); assert.equal(storeDisplay(value), expected);
  }
});

test('touched source uses Unicode punctuation without introduced codepage corruption', () => {
  for (const file of ['dashboard/src/pages/OnboardingPage.tsx','dashboard/src/components/ScheduleExceptions.tsx', 'storefront/src/components/booking-form.tsx','dashboard/src/pages/BillingPage.tsx']) {
    const text=fs.readFileSync(new URL('../'+file,import.meta.url),'utf8');
    for (const bad of ['\u00e2\u20ac','\u00e2\u201a','\u00c2\u00b7','\ufffd']) assert.equal(text.includes(bad),false,file);
  }
});
