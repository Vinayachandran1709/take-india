// No traces, request dumps, headers, tokens or raw failure payloads in artifacts.
const fs = require('node:fs');
const path = require('node:path');
class SafeReporter {
  constructor(options = {}) { this.mode = options.mode === 'full' ? 'full' : 'mocked'; }
  results = [];
  lastSteps = new Map();
  onStepBegin(test, result, step) {
    if (step.location) this.lastSteps.set(test.id, { file: path.basename(step.location.file), line: step.location.line });
  }
  onTestEnd(test, result) {
    const row = { test: test.titlePath().slice(1).join(' / '), status: result.status,
      expectedStatus: test.expectedStatus, durationMs: result.duration };
    this.results.push(row);
    console.log(`${result.status.toUpperCase()}: ${row.test}`);
    if (result.error) {
      console.log(`Last assertion/action location: ${JSON.stringify(this.lastSteps.get(test.id) ?? {})}`);
      if (this.mode === 'full') { console.log('Full local assertion/request failed; private details withheld.'); return; }
      const safe = String(result.error.message ?? 'Assertion failed')
        .replace(/\/manage\/[^\s"'<>]+/g, '/manage/[redacted]')
        .replace(/[A-Za-z0-9_-]{43,}/g, '[redacted]');
      console.log(safe.slice(0, 1800));
    }
  }
  onEnd(result) {
    const folder = path.resolve(__dirname, `../work/browser-${this.mode}`);
    fs.mkdirSync(folder, { recursive: true });
    const report = { mode: this.mode === 'full' ? 'real local API/PostgreSQL; external providers doubled; no real delivery/payment proof' : 'mocked-browser; no database or provider proof', status: result.status, results: this.results };
    if (this.mode === 'full') {
      const approved = JSON.parse(fs.readFileSync(path.resolve(__dirname, '../work/full-local-approval.json'), 'utf8'));
      report.evidence = { code_sha: approved.code_sha, schema_sha256: approved.schema_sha256, container_id: approved.container_id };
    }
    fs.writeFileSync(path.join(folder, 'results.json'), JSON.stringify(report, null, 2));
    const escape = value => value.replace(/[&<>"']/g, letter => `&#${letter.charCodeAt(0)};`);
    fs.writeFileSync(path.join(folder, 'results.html'), `<!doctype html><title>${this.mode === 'full' ? 'Full local' : 'Mocked'} browser results</title><h1>${result.status}</h1><p>${report.mode}</p><ul>${this.results.map(row => `<li>${escape(row.status)}: ${escape(row.test)}</li>`).join('')}</ul>`);
    console.log(`BROWSER_${this.mode.toUpperCase()}=${result.status.toUpperCase()} tests=${this.results.length}`);
  }
}
module.exports = SafeReporter;
