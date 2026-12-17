const { test } = require('node:test');
const assert = require('node:assert/strict');
const { checkManifest, checkContainer, checkDatabase, checkEmpty, checkEngine } = require('./local-target.cjs');
const id = 'a'.repeat(64), sha = 'b'.repeat(40), hash = 'c'.repeat(64);
const manifest = { scope: 'FULL_LOCAL_SYNTHETIC_WRITES_ONLY', container_id: id, code_sha: sha,
  schema_sha256: hash, revision: '9e72b1a430c6', database: 'typein_mvp_e2e', port: 54329 };
const container = { id, name: '/typein-mvp-e2e', image: 'postgres:18', running: true,
  labels: { 'typein.disposable': 'mvp-e2e' }, ports: { '5432/tcp': [{ HostIp: '127.0.0.1', HostPort: '54329' }] } };
const database = { database: 'typein_mvp_e2e', user: 'typein_e2e', version: '180001', revision: ['9e72b1a430c6'], merchants: 0, waitlist: 0 };
test('exact authorized code/schema/container/target identities pass pure guards', () => {
  assert.equal(checkManifest(manifest, sha, hash), manifest);
  assert.equal(checkContainer(container, id), container);
  assert.equal(checkDatabase(database), database);
});
test('missing stale or broadened authorization is rejected before fixtures', () => {
  for (const changes of [{ scope: 'production' }, { code_sha: 'd'.repeat(40) }, { schema_sha256: 'd'.repeat(64) }, { port: 5432 }, { container_id: 'named-production' }, { database: 'staging' }]) assert.throws(() => checkManifest({ ...manifest, ...changes }, sha, hash));
  assert.throws(() => checkManifest(null, sha, hash));
});
test('remote binding wrong image/container or public port is rejected', () => {
  for (const changes of [{ name: '/production' }, { image: 'postgres:16' }, { running: false }, { labels: {} }, { id: 'e'.repeat(64) },
    { ports: { '5432/tcp': [{ HostIp: '0.0.0.0', HostPort: '54329' }] } }, { ports: { '5432/tcp': [{ HostIp: '127.0.0.1', HostPort: '5432' }] } }]) assert.throws(() => checkContainer({ ...container, ...changes }, id));
});
test('wrong unknown multiple schema or nonempty shared/waitlist target is rejected', () => {
  for (const changes of [{ database: 'production' }, { user: 'postgres' }, { revision: [] }, { revision: ['9e72b1a430c6', 'other'] }, { version: '160005' }, { merchants: 1 }, { waitlist: 1 }]) assert.throws(() => checkDatabase({ ...database, ...changes }));
  assert.equal(checkDatabase({ ...database, merchants: 6 }, false).merchants, 6);
});
test('owner schema application preflight requires a fresh exact local database', () => {
  const fresh = { database: 'typein_mvp_e2e', user: 'typein_e2e', version: '180001', objects: 0, types: 0 };
  assert.equal(checkEmpty(fresh), fresh);
  for (const changes of [{ database: 'production' }, { objects: 1 }, { types: 1 }, { version: '160001' }]) assert.throws(() => checkEmpty({ ...fresh, ...changes }));
});
test('remote Docker engines are refused even if their port label says loopback', () => {
  assert.equal(checkEngine('npipe:////./pipe/dockerDesktopLinuxEngine'), 'npipe:////./pipe/dockerDesktopLinuxEngine');
  assert.equal(checkEngine('unix:///var/run/docker.sock'), 'unix:///var/run/docker.sock');
  for (const endpoint of ['ssh://remote.example', 'tcp://127.0.0.1:2375', 'https://remote.example']) assert.throws(() => checkEngine(endpoint));
});
