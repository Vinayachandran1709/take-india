// Narrow standing authority for disposable local MVP tests. Never rewrites old approvals.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const { execFileSync } = require('node:child_process');
const { root, env } = require('./runtime.cjs');
const POLICY = 'C:/Github_folder/take-india/docs/LOCAL_AUTOMATION_AUTHORIZATION.md';
const POLICY_HASH = 'da6e35048a12c7036fc16870641a60c051aa67448d885a93d5b4db151d948ff5';
const FULL_SCHEMA_HASH = '847c09c1b6f43c605bb16ac286a19c658214ee319bc5a70163c725935bb7a6a8';
const CANDIDATE = 'fece3b2c2eee03c5e41b11b39a95cd0666c9de906cb358cbf503f8a3c12cf453';
const PROTECTED = new Set(['4a532f97fe444c7655051a491438742245fa3eb624608a362876a1d64c78a351',
  '7b4ad356d245a121dfb4192736a3ccd49567f00bfcf279f5ca2b56c612a088f4']);
const scope = 'STANDING_DISPOSABLE_LOCAL_MVP_ONLY';
const hash = data => crypto.createHash('sha256').update(data).digest('hex');
function refuse() { throw new Error('FULL_LOCAL=REFUSED standing-local safety/provenance'); }
function authorityHash(text) {
  // Coordination has frozen the reviewed policy. Any byte change invalidates the seal.
  return hash(text);
}
function policy() {
  if (authorityHash(fs.readFileSync(POLICY, 'utf8')) !== POLICY_HASH) refuse();
  return POLICY_HASH;
}
function manifestPath(id = process.env.TYPEIN_E2E_RUN_ID) {
  if (!/^[a-f0-9]{32}$/.test(id ?? '')) refuse();
  return path.join(root, 'work/local-runs', id, 'authorization.json');
}
function profile(value) {
  if (value.container_id === CANDIDATE) return {
    name: '/typein-mvp-e2e-full', label: 'mvp-e2e-full', port: 54331, mode: 'full', standing: true,
  };
  if (!/^[a-f0-9]{32}$/.test(value.run_id ?? '') || !Number.isInteger(value.port) ||
      value.port < 54340 || value.port > 54439) refuse();
  return { name: `/typein-mvp-e2e-auto-${value.run_id.slice(0, 12)}`,
    label: 'mvp-e2e-auto', port: value.port, mode: value.target_mode, standing: true, run_id: value.run_id };
}
function check(value, sha, schema, mode, requireReady = true) {
  if (!value || value.scope !== scope || value.policy_sha256 !== POLICY_HASH ||
      value.source_thread_id !== '01a27a62-4fdf-7b82-b4f2-56dd1b0716b7' ||
      value.source_message_id !== '01a2852e-7f55-7d03-aeda-24e4106aa093' ||
      !/^[a-f0-9]{32}$/.test(value.run_id ?? '') || !/^[a-f0-9]{64}$/.test(value.container_id ?? '') ||
      PROTECTED.has(value.container_id) || !/^[a-f0-9]{40}$/.test(sha ?? '') || value.code_sha !== sha || value.schema_sha256 !== schema ||
      schema !== FULL_SCHEMA_HASH || !['full', 'diagnose'].includes(mode) || value.target_mode !== mode ||
      value.database !== 'typein_mvp_e2e' || value.user !== 'typein_e2e' || value.revision !== '10ac00000005' ||
      (requireReady && value.stage !== 'initialized')) refuse();
  const selected = profile(value);
  if (value.port !== selected.port || value.container_name !== selected.name || value.label !== selected.label ||
      mode !== selected.mode) refuse();
  return value;
}
function read(mode, requireReady = true) {
  policy();
  const file = manifestPath();
  if (fs.realpathSync(file) !== file) refuse();
  const value = JSON.parse(fs.readFileSync(file, 'utf8'));
  const guard = require('./local-target.cjs');
  check(value, guard.codeSha(), guard.schemaHash(), mode, requireReady);
  if (value.run_id !== process.env.TYPEIN_E2E_RUN_ID) refuse();
  return value;
}
function runDocker(args, input) {
  return execFileSync('docker', args, { cwd: root, env, input, encoding: 'utf8', timeout: 60000,
    stdio: [input === undefined ? 'ignore' : 'pipe', 'pipe', 'pipe'], windowsHide: true });
}
function assertMetadata(data, value) {
  require('./local-target.cjs').checkContainer(data, value.container_id, value.target_mode);
}
function state(id) {
  const query = "BEGIN READ ONLY; SELECT json_build_object('database',current_database(),'user',current_user,'version',current_setting('server_version_num'),'objects',(SELECT count(*) FROM pg_class WHERE relnamespace='public'::regnamespace),'types',(SELECT count(*) FROM pg_type WHERE typnamespace='public'::regnamespace)); ROLLBACK;";
  const output = runDocker(['exec', id, 'psql', '-X', '-U', 'typein_e2e', '-d', 'typein_mvp_e2e', '-v', 'ON_ERROR_STOP=1', '-tA', '-c', query]);
  return JSON.parse(output.split(/\r?\n/).find(line => line.startsWith('{')));
}
async function freePort() {
  const net = require('node:net');
  for (let port = 54340; port <= 54439; port++) {
    const free = await new Promise(resolve => {
      const server = net.createServer();
      server.once('error', () => resolve(false));
      server.listen(port, '127.0.0.1', () => server.close(() => resolve(true)));
    });
    if (free) return port;
  }
  refuse();
}
let prepareStage = 'policy';
async function prepare(mode, suppliedId) {
  policy();
  const guard = require('./local-target.cjs');
  guard.rejectInheritedConfiguration();
  if (!['full', 'diagnose'].includes(mode)) refuse();
  prepareStage = 'clean-code-schema';
  const code = guard.codeSha(), schema = guard.schemaHash();
  if (schema !== FULL_SCHEMA_HASH) refuse();
  const runId = crypto.randomBytes(16).toString('hex');
  const value = { scope, policy_sha256: POLICY_HASH,
    source_thread_id: '01a27a62-4fdf-7b82-b4f2-56dd1b0716b7', source_message_id: '01a2852e-7f55-7d03-aeda-24e4106aa093',
    run_id: runId, target_mode: mode, container_id: suppliedId, database: 'typein_mvp_e2e', user: 'typein_e2e',
    code_sha: code, schema_sha256: schema, revision: '10ac00000005', stage: 'preparing' };
  // Only the exact owner-created full candidate can be adopted. All other targets are created here.
  if (suppliedId) {
    if (suppliedId !== CANDIDATE || mode !== 'full') refuse();
    Object.assign(value, { container_name: '/typein-mvp-e2e-full', label: 'mvp-e2e-full', port: 54331 });
  } else {
    prepareStage = 'container-create';
    value.port = await freePort();
    value.container_name = `/typein-mvp-e2e-auto-${runId.slice(0, 12)}`;
    value.label = 'mvp-e2e-auto';
    // Verify local engine before creating any resource. Never pull/run another image/provider.
    guard.checkEngine(JSON.parse(runDocker(['context', 'inspect', '--format', '{{json .Endpoints.docker.Host}}'])));
    value.container_id = runDocker(['run', '--name', value.container_name.slice(1),
      '--label', `typein.disposable=${value.label}`, '--label', `typein.run=${runId}`,
      '-p', `127.0.0.1:${value.port}:5432`, '-e', 'POSTGRES_HOST_AUTH_METHOD=trust',
      '-e', 'POSTGRES_USER=typein_e2e', '-e', 'POSTGRES_DB=typein_mvp_e2e', '-d', 'postgres:18']).trim();
  }
  check(value, code, schema, mode, false);
  prepareStage = 'manifest';
  const file = manifestPath(runId);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, JSON.stringify(value, null, 2), { flag: 'wx' });
  process.env.TYPEIN_E2E_RUN_ID = runId;
  prepareStage = 'container-metadata';
  assertMetadata(guard.inspectContainer(value.container_id, mode), value);
  // Only readiness polling is repeated, never a test, write, reset or failed assertion.
  let ready = false;
  prepareStage = 'readiness';
  for (let attempt = 0; attempt < 30; attempt++) {
    // The image's temporary initialization server accepts Unix sockets before DB setup ends.
    // Wait for its final loopback TCP listener, not that temporary server.
    try { runDocker(['exec', value.container_id, 'pg_isready', '-h', '127.0.0.1', '-U', value.user, '-d', value.database]); ready = true; break; }
    catch { await new Promise(resolve => setTimeout(resolve, 300)); }
  }
  if (!ready) refuse();
  prepareStage = 'schema-state';
  const initial = state(value.container_id);
  if (initial.objects === 0 && initial.types === 0) {
    prepareStage = 'schema-initialize';
    guard.checkEmpty(initial);
    const sql = fs.readFileSync(path.join(root, 'docs/migrations/pilot_disposable_full_schema.sql'));
    if (hash(sql) !== FULL_SCHEMA_HASH) refuse();
    const output = runDocker(['exec', '-i', value.container_id, 'psql', '-X', '-U', value.user,
      '-d', value.database, '-v', 'ON_ERROR_STOP=1'], sql);
    if (!/COMMIT\s*$/.test(output)) refuse();
    console.log('STANDING_LOCAL_SCHEMA=COMMIT fresh verified local target only');
  }
  prepareStage = 'schema-verify';
  guard.inspectDatabase(value.container_id, true);
  value.stage = 'initialized';
  fs.writeFileSync(file, JSON.stringify(value, null, 2));
  console.log(`STANDING_LOCAL_READY=${JSON.stringify({ run_id: runId, container_id: value.container_id,
    mode, port: value.port, code_sha: code, schema_sha256: schema })}`);
}
// Export before starting CLI work: target guards consult this module during preparation.
module.exports = { check, profile, manifestPath, read, scope, policy, authorityHash, CANDIDATE, FULL_SCHEMA_HASH };
if (require.main === module) {
  const [operation, mode, id] = process.argv.slice(2);
  if (operation !== 'prepare' || process.argv.length > 5) { console.error('STANDING_LOCAL=REFUSED command'); process.exitCode = 1; }
  else prepare(mode, id).catch(() => { console.error(`STANDING_LOCAL=REFUSED stage=${prepareStage}; details withheld; no reset/retry`); process.exitCode = 1; });
}
