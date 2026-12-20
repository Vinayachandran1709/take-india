const { test } = require('node:test');
const assert = require('node:assert/strict');
const { problems } = require('../dashboard/check_release.cjs');
const storefront = require('../storefront/check_release.cjs');
test('release builds require the reviewed production or staging API origin', () => {
  assert.deepEqual(problems('dashboard', { VITE_API_URL: 'https://api.typein.co/api/v1' }), []);
  assert.deepEqual(problems('dashboard', { VERCEL_ENV: 'preview', VITE_API_URL: 'https://typein-v1-api-staging.up.railway.app/api/v1' }), []);
  for (const url of [undefined, 'http://localhost:8000/api/v1', 'https://unreviewed.example/api/v1']) assert.deepEqual(problems('dashboard', { VITE_API_URL: url }), ['VITE_API_URL']);
});
test('storefront needs its public challenge key and forbids backend secrets', () => {
  const env = { NEXT_PUBLIC_WAITLIST_API_URL: 'https://waitlist.example/api/v1', NEXT_PUBLIC_API_URL: 'https://api.typein.co/api/v1', NEXT_PUBLIC_TURNSTILE_SITE_KEY: 'public-synthetic-site-key' };
  assert.deepEqual(problems('storefront', env), []);
  assert.deepEqual(problems('storefront', { ...env, NEXT_PUBLIC_RAZORPAY_KEY_SECRET: 'must-not-print' }), ['NEXT_PUBLIC_RAZORPAY_KEY_SECRET']);
  assert.deepEqual(problems('storefront', { ...env, NEXT_PUBLIC_TURNSTILE_SITE_KEY: '' }), ['NEXT_PUBLIC_TURNSTILE_SITE_KEY']);
  assert.deepEqual(storefront.problems('storefront', env), []);
  assert.deepEqual(storefront.problems('storefront', { ...env, NEXT_PUBLIC_WAITLIST_API_URL: env.NEXT_PUBLIC_API_URL }), ['NEXT_PUBLIC_WAITLIST_API_URL']);
  assert.deepEqual(storefront.problems('storefront', { ...env, NEXT_PUBLIC_TURNSTILE_SITE_KEY: '' }), ['NEXT_PUBLIC_TURNSTILE_SITE_KEY']);
  assert.deepEqual(storefront.problems('storefront', { ...env, NEXT_PUBLIC_RAZORPAY_KEY_SECRET: 'must-not-print' }), ['NEXT_PUBLIC_RAZORPAY_KEY_SECRET']);
});
