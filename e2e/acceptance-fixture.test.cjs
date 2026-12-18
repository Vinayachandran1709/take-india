const { test } = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const { env } = require('./runtime.cjs');

test('actual acceptance isolation and browser outbound guards run in every spec file', () => {
  const run = spawnSync(process.execPath, ['node_modules/@playwright/test/cli.js', 'test',
    '--config=playwright.fixture.config.mjs'], { cwd: __dirname, env, encoding: 'utf8', timeout: 30000 });
  // Capture fixture-only output; never emit assertion bodies or raw errors.
  assert.equal(run.status, 0, 'Every file must receive the safety fixture');
  const report = JSON.parse(run.stdout);
  assert.equal(report.stats.expected, 2);
  assert.equal(report.stats.unexpected, 0);
});
