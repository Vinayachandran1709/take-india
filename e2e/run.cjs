const { spawnSync } = require('node:child_process');
const { env } = require('./runtime.cjs');
if (process.argv.length !== 3 || process.argv[2] !== 'mocked') {
  console.error('BROWSER_CHECK=REFUSED Use the explicit mocked mode. Full DB mode is not prepared/authorized yet.');
  process.exit(1);
}
const result = spawnSync(process.execPath, ['node_modules/@playwright/test/cli.js', 'test',
  '--config=playwright.mocked.config.mjs'], { cwd: __dirname, env, stdio: 'inherit' });
process.exit(result.status ?? 1);
