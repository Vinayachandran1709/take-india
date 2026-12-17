import { createRequire } from 'node:module';
import { spawnSync } from 'node:child_process';
const require = createRequire(import.meta.url);
const { env, root } = require('./runtime.cjs');
require('./local-target.cjs').verifyApproval();
if (!process.env.TYPEIN_FULL_NONCE || !process.env.TYPEIN_E2E_PYTHON) throw new Error('FULL_LOCAL=REFUSED guarded runner required');
const childEnv = { ...env, TYPEIN_FULL_NONCE: process.env.TYPEIN_FULL_NONCE,
  TYPEIN_E2E_TARGET: process.env.TYPEIN_E2E_TARGET,
  ...(process.env.TYPEIN_E2E_RUN_ID ? { TYPEIN_E2E_RUN_ID: process.env.TYPEIN_E2E_RUN_ID } : {}),
  PYTHONDONTWRITEBYTECODE: '1', PYTHONPATH: `${root}/work/python-deps` };
delete childEnv.NODE_OPTIONS;
const result = spawnSync(process.env.TYPEIN_E2E_PYTHON, ['-B', 'e2e/full-server.py'], { cwd: root, env: childEnv, stdio: 'inherit' });
process.exitCode = result.status ?? 1;
