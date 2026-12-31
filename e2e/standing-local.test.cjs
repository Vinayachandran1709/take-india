const { test } = require('node:test');
const assert = require('node:assert/strict');
const standing = require('./standing-local.cjs');
const guard = require('./local-target.cjs');
const sha = 'a'.repeat(40), runId = 'b'.repeat(32), containerId = 'c'.repeat(64);
const manifest = { scope: standing.scope, policy_sha256: standing.POLICY_HASH, source: standing.SOURCE,
  run_id: runId, target_mode: 'full', container_id: containerId,
  container_name: `/typein-mvp-e2e-auto-${runId.slice(0, 12)}`, label: 'mvp-e2e-auto', port: 54340,
  code_sha: sha, schema_sha256: standing.FULL_SCHEMA_HASH, revision: '10ac00000010',
  database: 'typein_mvp_e2e', user: 'typein_e2e', stage: 'initialized' };

test('standing provenance is exact; no stale code schema authority or protected target', () => {
  assert.equal(standing.check(manifest, sha, standing.FULL_SCHEMA_HASH, 'full'), manifest);
  for (const change of [{ code_sha: 'd'.repeat(40) }, { schema_sha256: 'e'.repeat(64) },
    { policy_sha256: 'f'.repeat(64) }, { source: 'invented' }, { stage: 'preparing' },
    { target_mode: 'diagnose' }, { port: 54329 }, { port: 54330 }, { port: 5432 },
    { container_id: '4a532f97fe444c7655051a491438742245fa3eb624608a362876a1d64c78a351' },
    { container_id: '7b4ad356d245a121dfb4192736a3ccd49567f00bfcf279f5ca2b56c612a088f4' },
    { container_name: '/production' }, { database: 'staging' }, { user: 'postgres' }]) {
    assert.throws(() => standing.check({ ...manifest, ...change }, sha, standing.FULL_SCHEMA_HASH, 'full'));
  }
});
test('only exact owner full candidate can use protected fixed full port', () => {
  const candidate = { ...manifest, container_id: standing.CANDIDATE,
    container_name: '/typein-mvp-e2e-full', label: 'mvp-e2e-full', port: 54331 };
  assert.equal(standing.check(candidate, sha, standing.FULL_SCHEMA_HASH, 'full'), candidate);
  assert.throws(() => standing.check({ ...candidate, container_id: containerId }, sha, standing.FULL_SCHEMA_HASH, 'full'));
});
test('standing targets reject host bind mounts privilege public ports and changed ownership', () => {
  const previous = process.env.TYPEIN_E2E_RUN_ID, originalRead = standing.read;
  process.env.TYPEIN_E2E_RUN_ID = runId; standing.read = () => manifest;
  const metadata = { id: containerId, name: manifest.container_name, image: 'postgres:18', running: true,
    labels: { 'typein.disposable': manifest.label, 'typein.run': runId },
    ports: { '5432/tcp': [{ HostIp: '127.0.0.1', HostPort: '54340' }] },
    privileged: false, network: 'bridge', mounts: [{ Type: 'volume', Destination: '/var/lib/postgresql' }] };
  try {
    assert.equal(guard.checkContainer(metadata, containerId, 'full'), metadata);
    for (const change of [{ privileged: true }, { network: 'host' },
      { mounts: [{ Type: 'bind', Destination: '/var/lib/postgresql' }] },
      { mounts: [{ Type: 'volume', Destination: '/etc' }] }, { labels: { 'typein.disposable': manifest.label } },
      { ports: { '5432/tcp': [{ HostIp: '0.0.0.0', HostPort: '54340' }] } }]) {
      assert.throws(() => guard.checkContainer({ ...metadata, ...change }, containerId, 'full'));
    }
  } finally { standing.read = originalRead; if (previous === undefined) delete process.env.TYPEIN_E2E_RUN_ID; else process.env.TYPEIN_E2E_RUN_ID = previous; }
});
test('manifest paths cannot escape task work and initialized schema still must be empty', () => {
  for (const id of ['../other', '/absolute', 'staging', 'x'.repeat(32)]) assert.throws(() => standing.manifestPath(id));
  const database = { database: 'typein_mvp_e2e', user: 'typein_e2e', revision: ['10ac00000010'], version: '180001', merchants: 1, waitlist: 0 };
  assert.throws(() => guard.checkDatabase(database));
});
test('every edit including a coordination appendix invalidates the frozen policy seal', () => {
  const authority = '# Authority\nOnly verified disposable local resources.\n';
  assert.notEqual(standing.authorityHash(authority), standing.authorityHash(authority + '\n## Observed messaging-tool limitation\nStatus only.'));
  assert.notEqual(standing.authorityHash(authority), standing.authorityHash(authority.replace('local', 'remote')));
});
test('the approval on file is the founder prompt that the runs were sealed to', () => {
  assert.equal(standing.policy(), standing.POLICY_HASH);
  assert.equal(standing.authorityHash('a\r\nb'), standing.authorityHash('a\nb'));
});
