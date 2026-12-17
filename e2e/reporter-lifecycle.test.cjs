const { test } = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const { env, root } = require('./runtime.cjs');

test('real Playwright step lifecycle preserves setup/test failure through cleanup without DB fixtures', () => {
  const run = spawnSync(process.execPath, ['node_modules/@playwright/test/cli.js', 'test',
    '--config=playwright.reporter.config.mjs'], { cwd: __dirname, env, encoding: 'utf8', timeout: 30000 });
  // Three deliberately failing fixture cases must fail. This is not MVP acceptance.
  assert.equal(run.status, 1, 'Expected intentional synthetic fixture failures');
  const report = JSON.parse(fs.readFileSync(path.join(root, 'work/reporter-regression/results.json'), 'utf8'));
  assert.equal(report.results.length, 4);
  assert.deepEqual(report.results.map(row => row.status), ['failed', 'failed', 'failed', 'passed']);
  assert.deepEqual(report.results.map(row => row.diagnostics.firstFailure?.phase ?? null), ['setup', 'setup', 'test', null]);
  assert.deepEqual(report.results.map(row => row.diagnostics.cleanupFailures.length), [0, 1, 1, 0]);
  assert.equal(report.results[0].diagnostics.firstFailure.httpStatus, 500);
  assert.equal(report.results[1].diagnostics.cleanupFailures[0].httpStatus, 503);
  assert.equal(report.results[2].diagnostics.firstFailure.httpStatus, 409);
});
