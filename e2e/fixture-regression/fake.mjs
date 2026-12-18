import { test as acceptance, expect } from '../acceptance/fixtures.mjs';

// Exercise the actual automatic fixture across two files, without a browser, socket or DB.
export const test = acceptance.extend({ page: async ({}, use) => {
  const flags = { scenarios: 0, guarded: false };
  const page = { flags, on() {}, url: () => 'http://127.0.0.1:3517/dashboard',
    route: async () => { flags.guarded = true; }, request: { fetch: async url => {
      if (url.endsWith('/scenario')) flags.scenarios++;
      return { status: () => 200, url: () => url, json: async () => url.endsWith('/diagnostics') ? [] : {} };
    } } };
  await use(page);
} });
export { expect };
