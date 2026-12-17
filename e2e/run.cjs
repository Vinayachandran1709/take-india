const { spawnSync } = require('node:child_process');
const { env } = require('./runtime.cjs');
const mode = process.argv[2];
if (process.argv.length !== 3 || !['mocked', 'full', 'diagnose', 'acceptance'].includes(mode)) {
  console.error('BROWSER_CHECK=REFUSED Use explicit mocked or authorized full/diagnose mode.');
  process.exit(1);
}
if (mode !== 'mocked') {
  try {
    const targetMode = mode === 'acceptance' ? 'full' : mode;
    process.env.TYPEIN_E2E_TARGET = targetMode;
    require('./local-target.cjs').verifyApproval({ mode: targetMode });
    require('./preserve-report.cjs').preserveFullReport(mode === 'acceptance' ? 'acceptance' : 'full');
    env.TYPEIN_E2E_TARGET = targetMode;
    if (process.env.TYPEIN_E2E_RUN_ID) env.TYPEIN_E2E_RUN_ID = process.env.TYPEIN_E2E_RUN_ID;
    const fs = require('node:fs');
    const python = process.env.TYPEIN_E2E_PYTHON;
    if (!python || !fs.statSync(python).isFile()) throw new Error('Set TYPEIN_E2E_PYTHON to the installed Python executable');
    env.TYPEIN_E2E_PYTHON = python;
    env.TYPEIN_FULL_NONCE = require('node:crypto').randomBytes(32).toString('hex');
  } catch (error) { console.error(error.message.startsWith('FULL_LOCAL=') ? error.message : 'FULL_LOCAL=REFUSED target/Python prerequisite'); process.exit(1); }
}
const result = spawnSync(process.execPath, ['node_modules/@playwright/test/cli.js', 'test',
  `--config=playwright.${mode}.config.mjs`], { cwd: __dirname, env, stdio: 'inherit' });
process.exit(result.status ?? 1);
