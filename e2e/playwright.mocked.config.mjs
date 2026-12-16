import { defineConfig, devices } from '@playwright/test';

export default defineConfig({
  testDir: './mocked', forbidOnly: true, retries: 0, workers: 1, timeout: 20000,
  reporter: [['./safe-reporter.cjs']], outputDir: '../work/browser-mocked',
  use: { channel: 'chrome', trace: 'off', video: 'off', screenshot: 'off',
    serviceWorkers: 'block', baseURL: 'http://127.0.0.1:3300' },
  projects: [{ name: 'desktop-chrome', use: devices['Desktop Chrome'] },
    { name: 'mobile-chrome', use: { ...devices['Pixel 7'], defaultBrowserType: 'chromium' } }],
  webServer: [
    { command: 'node mock-api.mjs', url: 'http://127.0.0.1:3999/health', reuseExistingServer: false, stdout: 'ignore', stderr: 'pipe' },
    { command: 'node start.mjs storefront', url: 'http://127.0.0.1:3300', reuseExistingServer: false, stdout: 'ignore', stderr: 'pipe' },
    { command: 'node start.mjs dashboard', url: 'http://127.0.0.1:3517', reuseExistingServer: false, stdout: 'ignore', stderr: 'pipe' },
  ],
});
