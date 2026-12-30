const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

const script = path.join(__dirname, 'deploy-vercel.ps1');

test('deploy-vercel.ps1 contains no deployment command', () => {
  assert.doesNotMatch(readFileSync(script, 'utf8'), /\b(npx|vercel@|--prod|env add)\b/i);
});

test('deploy-vercel.ps1 refuses and points to the release steps', { skip: process.platform !== 'win32' }, () => {
  const powershell = path.join(process.env.SystemRoot, 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe');
  for (const args of [[], ['-ApiUrl', 'https://api.example.test'], ['-Target', 'all', '-Preview']]) {
    const run = spawnSync(powershell, ['-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', script, ...args],
      { encoding: 'utf8' });
    assert.equal(run.status, 1);
    assert.match(run.stderr, /CLAUDE\.md/);
  }
});
