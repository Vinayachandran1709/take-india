// Fixed commands with a credential-free environment; no deployment or DB operations.
const { spawnSync } = require('node:child_process');
const path = require('node:path');
const { env, root } = require('./runtime.cjs');
for (const [folder, arguments_] of [
  ['dashboard', ['node_modules/oxlint/bin/oxlint']],
  ['dashboard', ['node_modules/typescript/bin/tsc', '-b']],
  ['dashboard', ['--input-type=module', '-e', "import {build} from './node_modules/vite/dist/node/index.js'; await build({envDir:false});"]],
  ['storefront', ['node_modules/eslint/bin/eslint.js', '.']],
  ['storefront', ['node_modules/next/dist/bin/next', 'build', '--webpack']],
]) {
  const result = spawnSync(process.execPath, arguments_, { cwd: path.join(root, folder), env, stdio: 'inherit' });
  if (result.status !== 0) process.exit(result.status ?? 1);
}
