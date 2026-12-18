import { defineConfig } from '@playwright/test';
export default defineConfig({ testDir: './fixture-regression', forbidOnly: true, retries: 0, workers: 1,
  reporter: 'json', outputDir: '../work/fixture-regression', timeout: 5000 });
