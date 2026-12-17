// Intentional failures test the reporter; no browser, application, DB or provider.
import { test, expect } from '@playwright/test';

async function statusStep(phase, status, route) {
  await test.step('safe-status', async step => {
    step.annotations.push({ type: 'typein-phase', description: phase },
      { type: 'typein-route', description: route },
      { type: 'typein-status', description: String(status) },
      { type: 'typein-expected-status', description: '200' });
    expect(status).toBe(200);
  });
}
test.beforeEach(async ({}, info) => {
  if (info.title.startsWith('setup-primary')) await statusStep('setup', 500, 'onboarding.first-service');
});
test.afterEach(async ({}, info) => {
  await statusStep('cleanup', info.title.includes('cleanup-fails') ? 503 : 200, 'control.idle');
});
test('setup-primary cleanup-passes', async () => {});
test('setup-primary cleanup-fails', async () => {});
test('test-primary cleanup-fails', async () => { await statusStep('test', 409, 'onboarding.finish'); });
test('fresh-success', async () => { await statusStep('test', 200, 'onboarding.finish'); });
