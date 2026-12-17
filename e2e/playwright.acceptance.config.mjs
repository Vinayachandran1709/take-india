import { defineConfig } from '@playwright/test';
import baseline from './playwright.full.config.mjs';

// Same full-local target guards and real servers; additions remain separate from baseline38.
export default defineConfig({ ...baseline, testDir: './acceptance', timeout: 90000,
  reporter: [['./safe-reporter.cjs', { mode: 'acceptance' }]], outputDir: '../work/browser-acceptance' });
