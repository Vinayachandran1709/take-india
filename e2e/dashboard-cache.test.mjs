import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { clearDashboardQueries, setQueryTenant, queryGeneration, invalidateDashboardQueries,
  readDashboardQuery, fetchDashboardQuery, subscribeDashboardQueries } from '../dashboard/src/lib/dashboard-cache.ts';

beforeEach(() => { clearDashboardQueries(); setQueryTenant('synthetic-a'); });

test('cache never crosses tenant/logout boundaries, including late in-flight results', async () => {
  let complete;
  const pending = fetchDashboardQuery('synthetic-a', 'bookings', () => new Promise(resolve => { complete = resolve; }));
  setQueryTenant('synthetic-b'); complete(['private-a']); await pending;
  assert.equal(readDashboardQuery('synthetic-b', 'bookings'), undefined);
  assert.equal(readDashboardQuery('synthetic-a', 'bookings'), undefined);
  await fetchDashboardQuery('synthetic-b', 'bookings', async () => ['private-b']);
  clearDashboardQueries(); setQueryTenant('synthetic-b');
  assert.equal(readDashboardQuery('synthetic-b', 'bookings'), undefined);
});

test('concurrent reads deduplicate; query keys remain isolated; data expires and memory is bounded', async () => {
  let calls = 0;
  await Promise.all([1, 2].map(() => fetchDashboardQuery('synthetic-a', 'today', async () => { calls++; return ['today']; })));
  assert.equal(calls, 1);
  assert.deepEqual(readDashboardQuery('synthetic-a', 'today'), ['today']);
  assert.equal(readDashboardQuery('synthetic-a', 'tomorrow'), undefined);
  assert.equal(readDashboardQuery('synthetic-a', 'today', Date.now() + 60_001), undefined);
  for (let i = 0; i < 33; i++) await fetchDashboardQuery('synthetic-a', `query-${i}`, async () => i);
  assert.equal(readDashboardQuery('synthetic-a', 'query-0'), undefined);
  assert.equal(readDashboardQuery('synthetic-a', 'query-32'), 32);
});

test('mutation invalidation refetches listeners and rejects stale pre-mutation results', async () => {
  let complete, notices = 0;
  const unsubscribe = subscribeDashboardQueries(() => notices++);
  const stamp = queryGeneration();
  const pending = fetchDashboardQuery('synthetic-a', 'bookings', () => new Promise(resolve => { complete = resolve; }));
  invalidateDashboardQueries();
  await fetchDashboardQuery('synthetic-a', 'bookings', async () => ['new']);
  complete(['old']); await pending;
  assert.notEqual(queryGeneration(), stamp);
  assert.deepEqual(readDashboardQuery('synthetic-a', 'bookings'), ['new']);
  assert.equal(notices, 1); unsubscribe();
});
