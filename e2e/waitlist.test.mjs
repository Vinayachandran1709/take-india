import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { waitlistEndpoint } from '../storefront/src/lib/api.ts';
const require = createRequire(import.meta.url);
const build = require('../storefront/check_release.cjs');
const booking = 'https://api.typein.co/api/v1';

test('client and build guard accept only a distinct credential-free waitlist base', () => {
  for (const [input, expected] of [
    ['https://waitlist.example', 'https://waitlist.example/api/v1/waitlist'],
    [' https://waitlist.example/api/v1/ ', 'https://waitlist.example/api/v1/waitlist'],
    ['http://127.0.0.1:3997/api/v1', 'http://127.0.0.1:3997/api/v1/waitlist'],
    [undefined, null], ['', null], ['not-a-url', null], ['http://waitlist.example', null],
    ['https://user:password@waitlist.example', null], ['https://waitlist.example/?key=private', null],
    ['https://waitlist.example/#private', null], ['https://waitlist.example/other', null],
    ['https://waitlist.example/api/v1/waitlist', null], ['javascript:alert(1)', null],
    [booking, null], ['https://api.typein.co', null],
    ['https://typein-v1-api-staging.up.railway.app/api/v1', null],
  ]) {
    assert.equal(waitlistEndpoint(input, booking), expected);
    assert.equal(build.waitlistEndpoint(input, booking), expected);
  }
});

test('release build requires the separate public setting and never falls back to V1', () => {
  const env = { NEXT_PUBLIC_API_URL: booking, NEXT_PUBLIC_TURNSTILE_SITE_KEY: 'synthetic' };
  assert.deepEqual(build.problems('storefront', env), ['NEXT_PUBLIC_WAITLIST_API_URL']);
  assert.deepEqual(build.problems('storefront', { ...env, NEXT_PUBLIC_WAITLIST_API_URL: booking }), ['NEXT_PUBLIC_WAITLIST_API_URL']);
  assert.deepEqual(build.problems('storefront', { ...env, NEXT_PUBLIC_WAITLIST_API_URL: 'https://waitlist.example/api/v1' }), []);
  assert.deepEqual(build.problems('storefront', { ...env, VERCEL_ENV: 'preview',
    NEXT_PUBLIC_API_URL: 'https://typein-v1-api-staging.up.railway.app/api/v1',
    NEXT_PUBLIC_WAITLIST_API_URL: 'https://waitlist.example' }), []);
});
