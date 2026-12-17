import { defineConfig, devices } from '@playwright/test';
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
// Parent and API startup require an empty target. Workers revalidate identity/schema.
require('./local-target.cjs').verifyApproval({ requireEmpty: false });
if (!process.env.TYPEIN_FULL_NONCE) throw new Error('FULL_LOCAL=REFUSED use the guarded runner');

export default defineConfig({
  testDir: './full', forbidOnly: true, retries: 0, workers: 1, timeout: 45000,
  reporter: [['./safe-reporter.cjs', { mode: 'full' }]], outputDir: '../work/browser-full',
  use: { channel: 'chrome', trace: 'off', video: 'off', screenshot: 'off', serviceWorkers: 'block', baseURL: 'http://127.0.0.1:3300' },
  projects: [{ name: 'desktop-chrome', use: devices['Desktop Chrome'] },
    { name: 'mobile-chrome', use: { ...devices['Pixel 7'], defaultBrowserType: 'chromium' } }],
  webServer: [
    { command: 'node start-full.mjs', url: 'http://127.0.0.1:3999/health', reuseExistingServer: false, stdout: 'ignore', stderr: 'pipe' },
    { command: 'node start.mjs storefront', url: 'http://127.0.0.1:3300', reuseExistingServer: false, stdout: 'ignore', stderr: 'pipe' },
    { command: 'node start.mjs dashboard', url: 'http://127.0.0.1:3517', reuseExistingServer: false, stdout: 'ignore', stderr: 'pipe' },
  ],
});
