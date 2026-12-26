import { test as base, expect } from '@playwright/test';
import { control, providerRoutes, DASH } from '../full/helpers.mjs';

const routeName = page => {
  const path = new URL(page.url()).pathname;
  if (path === '/dashboard') return 'agenda';
  for (const name of ['bookings', 'customers', 'services', 'schedules', 'settings', 'billing', 'questions']) if (path === `/dashboard/${name}`) return name;
  return ['/login', '/signup', '/forgot-password', '/reset-password'].includes(path) ? 'auth' : 'public';
};
export const test = base.extend({
  localScenario: [async ({ page }, use, testInfo) => {
    // Automatic fixtures execute for every test, including files importing this cached module.
    await control(page.request, 'scenario', {});
    await providerRoutes(page);
    await use();
    await control(page.request, 'idle', {});
    const diagnostics = await control(page.request, 'diagnostics');
    for (const row of diagnostics) testInfo.annotations.push({ type: 'typein-server-diagnostic', description: JSON.stringify(row) });
    expect(diagnostics.length, 'unhandled server errors').toBe(0);
  }, { auto: true }],
  browserDiagnostics: [async ({ page }, use, testInfo) => {
    const failures = [];
    page.on('pageerror', error => failures.push({ kind: 'pageerror', category: error.name, route: routeName(page) }));
    page.on('console', message => {
      // Browser network-status noise is covered by explicit HTTP assertions, never log its URLs.
      if (message.type() === 'error' && !/^Failed to load resource:/.test(message.text())) failures.push({ kind: 'console-error', category: 'error', route: routeName(page) });
    });
    await use();
    for (const row of failures.slice(0, 20)) testInfo.annotations.push({ type: 'typein-browser-diagnostic', description: JSON.stringify(row) });
    expect(failures.length, 'unhandled browser errors').toBe(0);
  }, { auto: true }],
});
export async function signIn(page, owner, navigate = true) {
  if (navigate) await page.goto(`${DASH}/login`);
  await page.getByLabel('Email address').fill(owner.email);
  await page.getByLabel('Password', { exact: true }).fill(owner.password);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page.getByRole('navigation', { name: 'Dashboard', exact: true })).toBeVisible();
}
export { expect };
