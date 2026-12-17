import { test } from 'node:test';
import assert from 'node:assert/strict';
import { restrictRequests } from './full/helpers.mjs';
test('full API client only admits fixed loopback ports and refuses redirects', async () => {
  const calls = [];
  const request = { fetch: async (url, options) => calls.push({ url, options }), get(url, options) { return this.fetch(url, options); } };
  restrictRequests(request);
  await request.get('http://127.0.0.1:3999/api/v1/auth/me');
  assert.equal(calls[0].options.maxRedirects, 0);
  for (const url of ['https://example.com', 'http://localhost:3999', 'http://127.0.0.1:54329', 'http://user:pass@127.0.0.1:3999']) assert.throws(() => request.get(url));
  assert.equal(calls.length, 1);
});
