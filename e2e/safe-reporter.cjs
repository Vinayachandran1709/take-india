// Supported step-end lifecycle preserves the first failure, independently of cleanup.
const fs = require('node:fs');
const path = require('node:path');
const { diagnosis, testIdentity, numeric, serverDiagnosis, browserDiagnosis, safeMetric } = require('./safe-diagnostics.cjs');
class SafeReporter {
  constructor(options = {}) { this.mode = ['full', 'diagnose', 'acceptance'].includes(options.mode) ? options.mode : 'mocked'; }
  results = [];
  attempts = new WeakMap();
  globalErrors = 0;
  onTestBegin(_test, result) {
    this.attempts.set(result, { firstFailure: null, cleanupFailures: [], failedSteps: [] });
  }
  onStepEnd(test, result, step) {
    if (!step.error) return;
    if (!this.attempts.has(result)) this.onTestBegin(test, result);
    const state = this.attempts.get(result);
    // A parent propagates its descendant's exception. Retain the original leaf.
    if (state.failedSteps.some(child => {
      for (let cursor = child.parent; cursor; cursor = cursor.parent) if (cursor === step) return true;
      return false;
    })) return;
    state.failedSteps.push(step);
  }
  onTestEnd(test, result) {
    const state = this.attempts.get(result) ?? { firstFailure: null, cleanupFailures: [], failedSteps: [] };
    // Parent annotations arrive at their own step-end event, after failed leaves.
    // Resolve the retained leaf's safe metadata only once every step has ended.
    for (const step of state.failedSteps) {
      // A completed successful expect/test.step may have caught an internal polling failure.
      let handled = false;
      for (let parent = step.parent; parent; parent = parent.parent) {
        if (['expect', 'test.step'].includes(parent.category) && !parent.error) handled = true;
      }
      if (handled || (result.status === 'passed' && !result.error && !result.errors?.length)) continue;
      const safe = diagnosis(step);
      if (safe.phase === 'cleanup') state.cleanupFailures.push(safe);
      else state.firstFailure ??= safe;
    }
    if (!state.firstFailure && !state.cleanupFailures.length && result.error) state.firstFailure = diagnosis(undefined, result.error);
    const row = { test: testIdentity(test), status: ['passed', 'failed', 'timedOut', 'skipped', 'interrupted'].includes(result.status) ? result.status : 'failed',
      expectedStatus: ['passed', 'failed', 'skipped'].includes(test.expectedStatus) ? test.expectedStatus : 'passed',
      durationMs: numeric(result.duration), attempt: numeric(result.retry), diagnostics: {
        firstFailure: state.firstFailure, cleanupFailures: state.cleanupFailures,
        recordedFailures: state.failedSteps.length,
        resultErrorCount: Array.isArray(result.errors) ? result.errors.length : Number(Boolean(result.error)),
        metrics: (result.annotations ?? []).filter(item => item.type === 'typein-metric').slice(0, 10).flatMap(item => {
          try { return [safeMetric(JSON.parse(item.description))]; } catch { return []; }
        }),
        browserFailures: (result.annotations ?? []).filter(item => item.type === 'typein-browser-diagnostic').slice(0, 20).flatMap(item => {
          try { return [browserDiagnosis(JSON.parse(item.description))]; } catch { return []; }
        }),
        serverFailures: (result.annotations ?? []).filter(item => item.type === 'typein-server-diagnostic').slice(0, 20).flatMap(item => {
          try { return [serverDiagnosis(JSON.parse(item.description))]; } catch { return []; }
        }),
      } };
    this.results.push(row);
    console.log(`${row.status.toUpperCase()}: ${row.test}`);
    if (row.diagnostics.firstFailure || row.diagnostics.cleanupFailures.length) console.log(JSON.stringify(row.diagnostics));
    this.attempts.delete(result);
  }
  onError() { this.globalErrors++; console.log('BROWSER_RUNNER_ERROR=private details withheld'); }
  onEnd(result) {
    const folder = path.resolve(__dirname, `../work/browser-${this.mode}`);
    fs.mkdirSync(folder, { recursive: true });
    const report = { mode: this.mode !== 'mocked' ? `${this.mode === 'diagnose' ? 'focused diagnostic; ' : ''}real local API/PostgreSQL; external providers doubled; no real delivery/payment proof` : 'mocked-browser; no database or provider proof',
      status: result.status === 'passed' && this.globalErrors === 0 ? 'passed' : 'failed', globalErrors: this.globalErrors, results: this.results };
    if (this.mode !== 'mocked') {
      const approved = JSON.parse(fs.readFileSync(require('./local-target.cjs').approvalPath(this.mode === 'acceptance' ? 'full' : this.mode), 'utf8'));
      report.evidence = { code_sha: approved.code_sha, schema_sha256: approved.schema_sha256, container_id: approved.container_id };
      if (approved.run_id) report.evidence.run_id = approved.run_id;
      if (approved.policy_sha256) report.evidence.policy_sha256 = approved.policy_sha256;
    }
    fs.writeFileSync(path.join(folder, 'results.json'), JSON.stringify(report, null, 2));
    const escape = value => String(value).replace(/[&<>"']/g, letter => `&#${letter.charCodeAt(0)};`);
    fs.writeFileSync(path.join(folder, 'results.html'), `<!doctype html><title>${this.mode === 'full' ? 'Full local' : 'Mocked'} browser results</title><h1>${report.status}</h1><p>${report.mode}</p><ul>${this.results.map(row => `<li>${escape(row.status)}: ${escape(row.test)}<pre>${escape(JSON.stringify(row.diagnostics))}</pre></li>`).join('')}</ul>`);
    console.log(`BROWSER_${this.mode.toUpperCase()}=${report.status.toUpperCase()} tests=${this.results.length}`);
  }
}
module.exports = SafeReporter;
