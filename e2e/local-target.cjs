// No fixture imports or writes before exact owner authorization and target checks.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const { execFileSync } = require('node:child_process');
const { root, env } = require('./runtime.cjs');
const schema = path.join(root, 'docs/migrations/pilot_disposable_full_schema.sql');
const revision = '10ac00000010';
// Recovery never admits or modifies the preserved failed container/approval.
const profiles = Object.freeze({
  diagnose: { name: '/typein-mvp-e2e-diagnose', label: 'mvp-e2e-diagnose', port: 54330,
    scope: 'FULL_LOCAL_DIAGNOSE_SYNTHETIC_WRITES_ONLY' },
  full: { name: '/typein-mvp-e2e-full', label: 'mvp-e2e-full', port: 54331,
    scope: 'FULL_LOCAL_SYNTHETIC_WRITES_ONLY' },
});
function target(mode = process.env.TYPEIN_E2E_TARGET ?? 'full') {
  if (process.env.TYPEIN_E2E_RUN_ID) {
    const standing = require('./standing-local.cjs');
    return standing.profile(standing.read(mode, false));
  }
  if (!Object.hasOwn(profiles, mode)) refuse('explicit recovery target required');
  return { ...profiles[mode], mode };
}
function approvalPath(mode) {
  if (process.env.TYPEIN_E2E_RUN_ID) return require('./standing-local.cjs').manifestPath();
  return path.join(root, `work/full-local-${target(mode).mode}-approval.json`);
}

function refuse(reason) { throw new Error(`FULL_LOCAL=REFUSED ${reason}`); }
function schemaHash() { return crypto.createHash('sha256').update(fs.readFileSync(schema)).digest('hex'); }
function codeSha() {
  const options = { cwd: root, env, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'], windowsHide: true };
  if (execFileSync('git', ['status', '--porcelain'], options).trim()) refuse('uncommitted source changes');
  return execFileSync('git', ['rev-parse', 'HEAD'], options).trim();
}
function checkManifest(value, sha, hash, mode) {
  if (process.env.TYPEIN_E2E_RUN_ID) return require('./standing-local.cjs').check(value, sha, hash, mode ?? process.env.TYPEIN_E2E_TARGET);
  const selected = target(mode);
  if (!value || value.scope !== selected.scope || value.target_mode !== selected.mode || !/^[a-f0-9]{64}$/.test(value.container_id ?? '') ||
      value.code_sha !== sha || value.schema_sha256 !== hash || value.revision !== revision ||
      value.database !== 'typein_mvp_e2e' || value.port !== selected.port) refuse('owner authorization/schema/code identity');
  return value;
}
function checkContainer(data, id, mode) {
  const selected = target(mode);
  if (data.id !== id || data.name !== selected.name || data.image !== 'postgres:18' || data.running !== true ||
      data.labels?.['typein.disposable'] !== selected.label) refuse('dedicated container identity');
  const ports = data.ports?.['5432/tcp'];
  if (!Array.isArray(ports) || ports.length !== 1 || ports[0].HostIp !== '127.0.0.1' || ports[0].HostPort !== String(selected.port)) refuse('loopback database binding');
  if (selected.standing && (data.privileged !== false || !['bridge', 'default'].includes(data.network) ||
      !Array.isArray(data.mounts) || data.mounts.some(mount => mount.Type !== 'volume' ||
        !['/var/lib/postgresql', '/var/lib/postgresql/data'].includes(mount.Destination)) ||
      (selected.run_id && data.labels?.['typein.run'] !== selected.run_id))) refuse('isolated local container mount/network/ownership');
  return data;
}
function checkEngine(endpoint) {
  if (typeof endpoint !== 'string' || !/^(npipe:|unix:)/.test(endpoint)) refuse('local Docker engine required');
  return endpoint;
}
function inspectContainer(id, mode) {
  // Guaranteed metadata-only projection. Never retrieve Config.Env.
  const format = '{"id":{{json .Id}},"name":{{json .Name}},"image":{{json .Config.Image}},"labels":{{json .Config.Labels}},"ports":{{json .NetworkSettings.Ports}},"running":{{json .State.Running}},"privileged":{{json .HostConfig.Privileged}},"network":{{json .HostConfig.NetworkMode}},"mounts":{{json .Mounts}}}';
  try {
    const endpoint = JSON.parse(execFileSync('docker', ['context', 'inspect', '--format', '{{json .Endpoints.docker.Host}}'],
      { env, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'], timeout: 10000, windowsHide: true }));
    checkEngine(endpoint);
    return checkContainer(JSON.parse(execFileSync('docker', ['inspect', '--format', format, id],
    { env, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'], timeout: 10000 })), id, mode); }
  catch { refuse('container metadata check'); }
}
function checkEmpty(data) {
  if (data.database !== 'typein_mvp_e2e' || data.user !== 'typein_e2e' ||
      !(Number(data.version) >= 180000 && Number(data.version) < 190000) || data.objects !== 0 || data.types !== 0) refuse('fresh empty local database required');
  return data;
}
function inspectEmpty(id) {
  const sql = `BEGIN READ ONLY; SELECT json_build_object('database',current_database(),'user',current_user,'version',current_setting('server_version_num'),'objects',(SELECT count(*) FROM pg_class WHERE relnamespace='public'::regnamespace),'types',(SELECT count(*) FROM pg_type WHERE typnamespace='public'::regnamespace)); ROLLBACK;`;
  try {
    const output = execFileSync('docker', ['exec', id, 'psql', '-X', '-U', 'typein_e2e', '-d', 'typein_mvp_e2e', '-v', 'ON_ERROR_STOP=1', '-tA', '-c', sql], { env, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'], timeout: 10000, windowsHide: true });
    return checkEmpty(JSON.parse(output.split(/\r?\n/).find(line => line.startsWith('{'))));
  } catch { refuse('empty database preflight'); }
}
function checkDatabase(data, requireEmpty = true) {
  if (data.database !== 'typein_mvp_e2e' || data.user !== 'typein_e2e' || data.revision?.length !== 1 ||
      data.revision[0] !== revision || !(Number(data.version) >= 180000 && Number(data.version) < 190000) ||
      (requireEmpty && (data.merchants !== 0 || data.waitlist !== 0))) refuse('owner-initialized PostgreSQL18 schema/empty target');
  return data;
}
function inspectDatabase(id, requireEmpty) {
  const query = `BEGIN READ ONLY; SELECT json_build_object('database',current_database(),'user',current_user,'version',current_setting('server_version_num'),'revision',(SELECT json_agg(version_num ORDER BY version_num) FROM alembic_version),'merchants',(SELECT count(*) FROM merchants),'waitlist',(SELECT count(*) FROM waitlist_entries)); ROLLBACK;`;
  try {
    const output = execFileSync('docker', ['exec', id, 'psql', '-X', '-U', 'typein_e2e', '-d', 'typein_mvp_e2e', '-v', 'ON_ERROR_STOP=1', '-tA', '-c', query],
      { env, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'], timeout: 10000 });
    return checkDatabase(JSON.parse(output.split(/\r?\n/).find(line => line.startsWith('{'))), requireEmpty);
  } catch { refuse('read-only schema/identity check'); }
}
function rejectInheritedConfiguration() {
  if (Object.keys(process.env).some(name => /^(DATABASE_URL|DIRECT_DATABASE_URL|TEST_DATABASE_URL|JWT_SECRET_KEY|RAZORPAY_|WHATSAPP_|META_|INSTAGRAM_|RESEND_API_KEY|SENTRY_DSN|TURNSTILE_SECRET_KEY)/.test(name))) refuse('inherited provider/database configuration; use a clean CMD process');
}
function verifyApproval({ requireEmpty = true, mode } = {}) {
  rejectInheritedConfiguration();
  const approval = approvalPath(mode);
  if (!fs.existsSync(approval)) refuse('specific owner approval file missing');
  if (fs.realpathSync(approval) !== approval) refuse('approval path must be task-local');
  const value = checkManifest(JSON.parse(fs.readFileSync(approval, 'utf8')), codeSha(), schemaHash(), mode);
  inspectContainer(value.container_id, mode); inspectDatabase(value.container_id, requireEmpty);
  return value;
}
// Standing runtime verification re-enters these exports; initialize before CLI dispatch.
module.exports = { verifyApproval, checkManifest, checkContainer, checkDatabase, checkEmpty, checkEngine, schemaHash, revision, target, approvalPath,
  inspectContainer, inspectDatabase, rejectInheritedConfiguration, codeSha };
if (require.main === module) {
  try {
    const [operation, mode, id, suppliedHash] = process.argv.slice(2);
    const selected = target(mode), approval = approvalPath(mode);
    const acceptedHash = suppliedHash?.toLowerCase();
    if (operation === 'authorize' && process.argv.length === 6 && /^[a-f0-9]{64}$/.test(id ?? '') && acceptedHash === schemaHash()) {
      // OWNER-RUN ONLY: records exact local write authorization; no DB writes.
      rejectInheritedConfiguration(); inspectContainer(id, mode); inspectDatabase(id);
      fs.mkdirSync(path.dirname(approval), { recursive: true });
      fs.writeFileSync(approval, JSON.stringify({ scope: selected.scope, target_mode: mode, container_id: id, database: 'typein_mvp_e2e',
        port: selected.port, code_sha: codeSha(), schema_sha256: acceptedHash, revision }, null, 2));
      console.log('FULL_LOCAL_OWNER_AUTHORIZATION=RECORDED');
    } else if (operation === 'check-empty' && process.argv.length === 5 && /^[a-f0-9]{64}$/.test(id ?? '')) {
      rejectInheritedConfiguration(); inspectContainer(id, mode); inspectEmpty(id); console.log('FULL_LOCAL_EMPTY_TARGET=PASS');
    } else if (operation === 'verify' && process.argv.length === 4) { verifyApproval({ mode }); console.log('FULL_LOCAL_TARGET=PASS'); }
    else if (operation === 'runtime' && process.argv.length === 4) {
      verifyApproval({ mode }); console.log(JSON.stringify({ port: target(mode).port }));
    }
    else refuse('use documented owner authorization or verify command');
  } catch (error) { console.error(error.message.startsWith('FULL_LOCAL=') ? error.message : 'FULL_LOCAL=REFUSED safe target validation'); process.exitCode = 1; }
}
