const { test } = require('node:test');
const assert = require('node:assert/strict');
const Reporter = require('./safe-reporter.cjs');
const fs = require('node:fs');

const secret = 'synthetic-private-token-must-never-appear';
test('browser diagnostics allow only static categories and routes', () => {
  const { browserDiagnosis } = require('./safe-diagnostics.cjs');
  const output = JSON.stringify(browserDiagnosis({ kind: secret, category: secret, route: secret,
    url: secret, message: secret, headers: { authorization: secret } }));
  assert.equal(output.includes(secret), false);
  assert.deepEqual(JSON.parse(output), { kind: 'browser-error', category: 'error', route: 'other' });
});
const testCase = (id = 'one') => ({ id, location: { file: 'C:/repo/e2e/full/journeys.spec.mjs', line: 16 },
  titlePath: () => ['', 'desktop-chrome', `${secret}?token=${secret}`], expectedStatus: 'passed' });
const attempt = (retry = 0) => ({ retry, status: 'failed', duration: 10,
  error: { name: 'Error', message: secret }, errors: [{ name: 'Error', message: secret }] });
const step = (phase, { fail = false, status = 500, route = 'onboarding.first-service', line = 70, parent } = {}) => ({
  title: `${secret} ${phase}`, category: 'test.step', parent,
  location: { file: 'C:/repo/e2e/full/helpers.mjs', line },
  annotations: [{ type: 'typein-phase', description: phase },
    { type: 'typein-route', description: route }, { type: 'typein-status', description: String(status) },
    { type: 'typein-expected-status', description: '200' }],
  error: fail ? { name: 'Error', message: secret, stack: secret } : undefined,
});
function capture(body) {
  const output = [], original = console.log;
  console.log = (...args) => output.push(args.join(' '));
  try { return { value: body(), output }; } finally { console.log = original; }
}

test('original failed step survives later successful and failing cleanup', () => {
  for (const cleanupFails of [false, true]) {
    const reporter = new Reporter({ mode: 'full' }), entry = testCase(), result = attempt();
    const captured = capture(() => {
      reporter.onTestBegin(entry, result);
      reporter.onStepEnd(entry, result, step('setup', { fail: true }));
      reporter.onStepEnd(entry, result, step('cleanup', { fail: cleanupFails, route: 'control.idle', status: 503, line: 110 }));
      reporter.onTestEnd(entry, result);
      return reporter.results[0];
    });
    const row = captured.value;
    assert.equal(row.diagnostics.firstFailure.phase, 'setup');
    assert.equal(row.diagnostics.firstFailure.source.line, 70);
    assert.equal(row.diagnostics.firstFailure.route, 'onboarding.first-service');
    assert.equal(row.diagnostics.firstFailure.httpStatus, 500);
    assert.equal(row.diagnostics.cleanupFailures.length, cleanupFails ? 1 : 0);
    if (cleanupFails) assert.equal(row.diagnostics.cleanupFailures[0].httpStatus, 503);
    assert.ok(!JSON.stringify(captured).includes(secret), 'Private values must not be emitted');
  }
});

test('attempt state is isolated and nested failures do not duplicate parent errors', () => {
  const reporter = new Reporter({ mode: 'full' }), entry = testCase(), first = attempt(), second = attempt(1);
  capture(() => {
    reporter.onTestBegin(entry, first);
    const parent = step('test', { fail: true }), child = step('test', { fail: true, parent, line: 71 });
    reporter.onStepEnd(entry, first, child); reporter.onStepEnd(entry, first, parent);
    reporter.onStepEnd(entry, first, step('cleanup', { fail: true })); reporter.onTestEnd(entry, first);
    reporter.onTestBegin(entry, second); second.status = 'passed'; second.error = undefined; second.errors = [];
    reporter.onTestEnd(entry, second);
    const other = testCase('two'), third = attempt();
    reporter.onTestBegin(other, third);
    reporter.onStepEnd(other, third, step('cleanup', { fail: true, route: 'control.idle' }));
    reporter.onTestEnd(other, third);
  });
  assert.equal(reporter.results[0].diagnostics.firstFailure.source.line, 71);
  assert.equal(reporter.results[0].diagnostics.recordedFailures, 2);
  assert.equal(reporter.results[1].diagnostics.firstFailure, null);
  assert.deepEqual(reporter.results[1].diagnostics.cleanupFailures, []);
  assert.equal(reporter.results[2].diagnostics.firstFailure, null);
  assert.equal(reporter.results[2].diagnostics.cleanupFailures.length, 1);
});

test('unknown phase route filename category status and raw errors never escape allowlists', () => {
  const reporter = new Reporter({ mode: 'full' }), entry = testCase(), result = attempt();
  const captured = capture(() => {
    reporter.onTestBegin(entry, result);
    const unsafe = step(secret, { fail: true, route: `https://${secret}/manage/private`, status: secret });
    unsafe.location = { file: `C:/${secret}/${secret}.py`, line: secret };
    unsafe.error.name = secret;
    reporter.onStepEnd(entry, result, unsafe); reporter.onTestEnd(entry, result);
    return reporter.results[0];
  });
  assert.ok(!JSON.stringify(captured).includes(secret), 'Unknown values must be discarded, not redacted after logging');
  assert.equal(captured.value.diagnostics.firstFailure.phase, 'test');
  assert.equal(captured.value.diagnostics.firstFailure.route, 'other');
  assert.equal(captured.value.diagnostics.firstFailure.httpStatus, null);
  assert.equal(captured.value.diagnostics.firstFailure.source, null);
});

test('JSON HTML console and server annotations contain only allowed diagnostics', () => {
  const reporter = new Reporter({ mode: 'mocked' }), entry = testCase(), result = attempt();
  const saved = [], mkdir = fs.mkdirSync, write = fs.writeFileSync;
  let captured;
  fs.mkdirSync = () => {};
  fs.writeFileSync = (file, content) => saved.push({ file, content });
  try {
    captured = capture(() => {
      reporter.onTestBegin(entry, result);
      reporter.onStepEnd(entry, result, step('setup', { fail: true }));
      result.annotations = [{ type: 'typein-server-diagnostic', description: JSON.stringify({
        route: 'onboarding.first-service', category: 'IntegrityError', sqlstate: '23503',
        source: { file: 'onboarding.py', line: 112 }, sql: secret, params: { secret },
      }) }, { type: 'typein-server-diagnostic', description: secret }];
      reporter.onTestEnd(entry, result); reporter.onEnd({ status: 'failed' });
    });
  } finally { fs.mkdirSync = mkdir; fs.writeFileSync = write; }
  assert.ok(!JSON.stringify({ saved, captured }).includes(secret), 'Persisted diagnostics must be allowlisted');
  const report = JSON.parse(saved.find(item => item.file.endsWith('results.json')).content);
  assert.equal(report.results[0].diagnostics.firstFailure.httpStatus, 500);
  assert.equal(report.results[0].diagnostics.serverFailures[0].sqlstate, '23503');
  assert.ok(saved.find(item => item.file.endsWith('results.html')).content.includes('firstFailure'));
});

test('handled poll failures do not replace a later original failure or stain a passed test', () => {
  const reporter = new Reporter({ mode: 'full' }), entry = testCase(), result = attempt();
  capture(() => {
    reporter.onTestBegin(entry, result);
    const completedPoll = { category: 'expect', annotations: [], error: undefined };
    reporter.onStepEnd(entry, result, step('test', { fail: true, parent: completedPoll, line: 1 }));
    reporter.onStepEnd(entry, result, step('test', { fail: true, line: 99 }));
    reporter.onTestEnd(entry, result);
    const passed = { retry: 0, status: 'passed', duration: 1, errors: [] };
    reporter.onTestBegin(entry, passed);
    reporter.onStepEnd(entry, passed, step('test', { fail: true, parent: completedPoll }));
    reporter.onTestEnd(entry, passed);
  });
  assert.equal(reporter.results[0].diagnostics.firstFailure.source.line, 99);
  assert.equal(reporter.results[1].diagnostics.firstFailure, null);
});


test('an internal failed leaf retains its enclosing safe source after cleanup', () => {
  const reporter = new Reporter({ mode: 'full' }), entry = testCase(), result = attempt();
  const captured = capture(() => {
    reporter.onTestBegin(entry, result);
    const parent = step('test', { fail: true, line: 144 });
    const leaf = step('test', { fail: true, parent });
    leaf.location = undefined;
    reporter.onStepEnd(entry, result, leaf);
    reporter.onStepEnd(entry, result, parent);
    reporter.onStepEnd(entry, result, step('cleanup', { fail: true, line: 999 }));
    reporter.onTestEnd(entry, result);
    return reporter.results[0];
  });
  assert.deepEqual(captured.value.diagnostics.firstFailure.source, { file: 'helpers.mjs', line: 144 });
  assert.equal(captured.value.diagnostics.cleanupFailures[0].source.line, 999);
  assert.equal(JSON.stringify(captured).includes(secret), false);
});
