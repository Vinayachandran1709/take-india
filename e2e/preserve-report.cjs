// Archive only the runner's already-sanitized review artifacts, never overwrite.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const { root } = require('./runtime.cjs');
const hash = value => crypto.createHash('sha256').update(value).digest('hex');
function preserveFullReport(mode = 'full') {
  if (!['full', 'acceptance'].includes(mode)) throw new Error('Unknown artifact mode');
  const folder = path.join(root, `work/browser-${mode}`), json = path.join(folder, 'results.json');
  if (!fs.existsSync(json)) return null;
  const bytes = fs.readFileSync(json), report = JSON.parse(bytes);
  if (!/^[a-f0-9]{40}$/.test(report.evidence?.code_sha ?? '')) throw new Error('Report identity unavailable');
  const archive = path.join(root, `work/browser-${mode}-history`, report.evidence.code_sha, hash(bytes));
  fs.mkdirSync(archive, { recursive: true });
  for (const name of ['results.json', 'results.html', 'public-desktop-chrome.png', 'public-mobile-chrome.png']) {
    const source = path.join(folder, name), destination = path.join(archive, name);
    if (!fs.existsSync(source)) continue;
    const content = fs.readFileSync(source);
    if (fs.existsSync(destination)) {
      if (hash(fs.readFileSync(destination)) !== hash(content)) throw new Error('Archived report changed');
    } else fs.writeFileSync(destination, content, { flag: 'wx' });
  }
  return path.relative(root, archive);
}
if (require.main === module) {
  try { console.log(`PRESERVED_REPORT=${preserveFullReport() ?? 'none'}`); }
  catch { console.error('PRESERVE_REPORT=REFUSED artifact identity'); process.exitCode = 1; }
}
module.exports = { preserveFullReport };
