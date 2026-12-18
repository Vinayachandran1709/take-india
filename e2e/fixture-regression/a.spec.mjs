import { test, expect } from './fake.mjs';
test('first file receives scenario isolation and outbound guard', async ({ page }) => {
  expect(page.flags).toEqual({ scenarios: 1, guarded: true });
});
