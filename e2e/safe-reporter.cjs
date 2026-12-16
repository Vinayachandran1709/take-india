// No traces, request dumps, headers, tokens or raw failure payloads in artifacts.
const fs = require('node:fs');
const path = require('node:path');
class SafeReporter {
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
      const safe = String(result.error.message ?? 'Assertion failed')
        .replace(/\/manage\/[^\s"'<>]+/g, '/manage/[redacted]')
        .replace(/[A-Za-z0-9_-]{43,}/g, '[redacted]');
      console.log(safe.slice(0, 1800));
    }
  }
  onEnd(result) {
    const folder = path.resolve(__dirname, '../work/browser-mocked');
    fs.mkdirSync(folder, { recursive: true });
    const report = { mode: 'mocked-browser; no database or provider proof', status: result.status, results: this.results };
    fs.writeFileSync(path.join(folder, 'results.json'), JSON.stringify(report, null, 2));
    const escape = value => value.replace(/[&<>"']/g, letter => `&#${letter.charCodeAt(0)};`);
    fs.writeFileSync(path.join(folder, 'results.html'), `<!doctype html><title>Mocked browser results</title><h1>${result.status}</h1><p>${report.mode}</p><ul>${this.results.map(row => `<li>${escape(row.status)}: ${escape(row.test)}</li>`).join('')}</ul>`);
    console.log(`BROWSER_MOCKED=${result.status.toUpperCase()} tests=${this.results.length}`);
  }
}
module.exports = SafeReporter;
