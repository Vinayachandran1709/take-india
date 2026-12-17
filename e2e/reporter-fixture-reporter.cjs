const fs = require('node:fs');
const path = require('node:path');
const Reporter = require('./safe-reporter.cjs');
module.exports = class extends Reporter {
  onEnd(result) {
    const folder = path.resolve(__dirname, '../work/reporter-regression');
    fs.mkdirSync(folder, { recursive: true });
    fs.writeFileSync(path.join(folder, 'results.json'), JSON.stringify({ status: result.status, results: this.results }));
  }
};
