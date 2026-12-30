const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const read = file => readFileSync(path.join(__dirname, '..', file), 'utf8');

test('both front ends give the credit to the same creator', () => {
  const values = ['storefront/src/lib/referral.ts', 'dashboard/src/lib/referral.ts']
    .map(file => /REFERRAL_CREDIT[^=]*= ["'](first|last)["']/.exec(read(file))?.[1]);
  assert.equal(values[0], values[1]);
  assert.equal(values[0], 'first');
});

test('the code leaves the address before the marketing tag runs', () => {
  const layout = read('storefront/src/app/layout.tsx');
  assert.ok(layout.indexOf('<ReferralTag />') > 0 && layout.indexOf('<ReferralTag />') < layout.indexOf('<MarketingTag />'));
  // React moves <script async src> to the top of the page, before the code is taken out.
  assert.doesNotMatch(read('storefront/src/components/marketing-tag.tsx'), /<script[^>]*\ssrc=/);
});
