// Fixed public package install; do not inherit provider credentials or npm config.
const { spawnSync } = require('node:child_process');
const path = require('node:path');
const fs = require('node:fs');
const names = ['PATH', 'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'COMSPEC', 'PATHEXT', 'LOCALAPPDATA', 'USERPROFILE'];
const env = Object.fromEntries(names.filter(name => process.env[name]).map(name => [name, process.env[name]]));
const work = path.resolve(__dirname, '../work');
fs.mkdirSync(work, { recursive: true });
const userConfig = path.join(work, 'npm-user-config.disabled');
const globalConfig = path.join(work, 'npm-global-config.disabled');
fs.writeFileSync(userConfig, '');
fs.writeFileSync(globalConfig, '');
const result = spawnSync('npm.cmd', ['install', '--ignore-scripts', '--no-audit', '--no-fund',
  '--registry=https://registry.npmjs.org', `--userconfig="${userConfig}"`,
  `--globalconfig="${globalConfig}"`, '--cache=../work/npm-cache'],
  { cwd: __dirname, env, stdio: 'inherit', shell: true });
process.exit(result.status ?? 1);
