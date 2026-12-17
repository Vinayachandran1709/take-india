import { test } from 'node:test';
import assert from 'node:assert/strict';
import { ownerRequest } from './recover-session.mjs';

test('parallel expired owner requests share exactly one refresh and adopt returned CSRF', async () => {
  const owner = { csrf: 'synthetic-old' }, sent = [];
  let recovered = false, refreshes = 0, nonces = 0;
  const response = (status, csrf_token) => ({ status: () => status, json: async () => ({ csrf_token }) });
  const request = {
    fetch: async (_url, options) => { sent.push(options.headers['X-CSRF-Token']); return response(recovered ? 200 : 401); },
    get: async () => { nonces++; return response(200, 'synthetic-current'); },
    post: async () => { refreshes++; recovered = true; return response(200, 'synthetic-rotated'); },
  };
  const call = ownerRequest(request, owner, 'http://127.0.0.1:3999/api/v1', 'http://127.0.0.1:3517');
  const result = await Promise.all([call('GET', '/owned'), call('GET', '/owned')]);
  assert.deepEqual(result.map(row => row.status()), [200, 200]);
  assert.equal(refreshes, 1); assert.equal(nonces, 1);
  assert.deepEqual(sent, ['synthetic-old', 'synthetic-old', 'synthetic-rotated', 'synthetic-rotated']);
});
test('invalid refresh fails closed without a request loop or implicit login', async () => {
  let attempts = 0;
  const request = { fetch: async () => { attempts++; return { status: () => 401 }; },
    get: async () => ({ status: () => 401 }), post: () => assert.fail('No refresh after rejected session') };
  const call = ownerRequest(request, { csrf: 'synthetic' }, 'http://127.0.0.1:3999/api/v1', 'http://127.0.0.1:3517');
  assert.equal((await call('GET', '/owned')).status(), 401); assert.equal(attempts, 1);
});
