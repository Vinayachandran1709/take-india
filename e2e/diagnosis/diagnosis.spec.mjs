import { test, expect } from '@playwright/test';
import { control, createOwner } from '../full/helpers.mjs';

test('focused onboarding through persisted first service', async ({ request }) => {
  await test.step('phase:setup', async step => {
    step.annotations.push({ type: 'typein-phase', description: 'setup' });
    await control(request, 'scenario', {});
  });
  const owner = await createOwner(request);
  expect(Boolean(owner.service?.id)).toBe(true);
});

test.afterEach(async ({ request }, testInfo) => {
  await test.step('phase:cleanup', async step => {
    step.annotations.push({ type: 'typein-phase', description: 'cleanup' });
    await control(request, 'idle', {});
    for (const value of await control(request, 'diagnostics')) {
      testInfo.annotations.push({ type: 'typein-server-diagnostic', description: JSON.stringify(value) });
    }
  });
});
