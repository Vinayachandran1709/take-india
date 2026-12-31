// Rehearse the two Release 3 SQL files on one fresh, guarded disposable PostgreSQL target.
const fs = require('node:fs');
const path = require('node:path');
const { execFileSync, spawnSync } = require('node:child_process');
const { root, env } = require('./runtime.cjs');
const guard = require('./local-target.cjs');
const io = { cwd: root, env, encoding: 'utf8', stdio: ['pipe', 'pipe', 'pipe'], windowsHide: true };
// Release 3 stays its own step, whatever came after it.
const previous = '10ac00000008', release = '10ac00000009';
let stage = 'prepare';
try {
  guard.rejectInheritedConfiguration();
  const python = process.env.TYPEIN_E2E_PYTHON;
  if (!python || !fs.statSync(python).isFile()) throw Error();
  const run = JSON.parse(execFileSync(process.execPath,
    ['e2e/standing-local.cjs', 'prepare', 'full'], io).split('STANDING_LOCAL_READY=')[1]);
  process.env.TYPEIN_E2E_RUN_ID = run.run_id;
  process.env.TYPEIN_E2E_TARGET = 'full';
  const target = guard.verifyApproval({ mode: 'full' });
  if (target.container_id !== run.container_id ||
      target.container_id === require('./standing-local.cjs').CANDIDATE) throw Error();
  const file = place => fs.readFileSync(path.join(root, `docs/migrations/release_3_${place}.sql`), 'utf8');
  const print = what => execFileSync(python, ['scripts/release_sql.py', '--print', what, '3'], io).replaceAll('\r\n', '\n');
  // The founder runs these exact files, so rehearse the files and not a new copy.
  const staging = file('staging'), production = file('production'), downgrade = print('downgrade');
  if (staging !== print('staging') || production !== print('production')) throw Error();
  const runSql = (input, expectedError) => {
    guard.inspectContainer(target.container_id, 'full');
    if (guard.codeSha() !== target.code_sha) throw Error();
    const result = spawnSync('docker', [
      'exec', '-i', target.container_id, 'psql', '-X', '-U', target.user, '-d',
      target.database, '-v', 'ON_ERROR_STOP=1', '-tAq',
    ], { ...io, input });
    if (expectedError ? result.status === 0 || !result.stderr.includes(expectedError)
      : result.status !== 0) throw Error();
    return result.stdout.trim();
  };
  const current = () => runSql('SELECT version_num FROM alembic_version;');
  const expectVersion = value => { if (current() !== value) throw Error(); };
  // Every column and constraint, to prove that a refused file changes nothing.
  const shape = () => runSql([
    "SELECT md5(string_agg(x, '|' ORDER BY x)) FROM (",
    "SELECT table_name||column_name||data_type||is_nullable||coalesce(column_default,'') AS x",
    "FROM information_schema.columns WHERE table_schema='public'",
    "UNION ALL SELECT conrelid::regclass::text||conname||pg_get_constraintdef(oid) FROM pg_constraint",
    "WHERE connamespace='public'::regnamespace) s;"].join('\n'));
  const rows = () => runSql([
    "SELECT (SELECT md5(string_agg((to_jsonb(m) - ARRAY['is_demo_store','manual_access_until','referral_code',",
    "'referral_captured_at','referral_note'])::text, '|' ORDER BY id)) FROM merchants m)",
    "|| (SELECT md5(string_agg((to_jsonb(b) - 'customer_request_id')::text, '|' ORDER BY id)) FROM bookings b)",
    "|| (SELECT count(*) FROM customers) || '/' || (SELECT count(*) FROM billing_payments);"].join('\n'));
  const refused = (sql, reason) => {
    const before = [shape(), rows(), current()].join();
    runSql(sql, reason);
    if ([shape(), rows(), current()].join() !== before) throw Error();
  };

  stage = 'back-to-release-3';
  runSql(execFileSync(python, ['scripts/release_sql.py', '--print', 'downgrade', '4'], io));
  expectVersion(release);

  stage = 'empty-round-trip';
  const full = shape();
  runSql(downgrade);
  expectVersion(previous);
  const old = shape();
  runSql(production);
  expectVersion(release);
  if (shape() !== full) throw Error();
  runSql(downgrade);
  if (shape() !== old) throw Error();

  stage = 'fixtures';
  runSql(fs.readFileSync(path.join(root, 'e2e/pilot-compatibility.sql'), 'utf8'));
  const data = rows();

  stage = 'production-looks-like-staging';
  refused(staging, 'Wrong database: this file is for staging');
  runSql("UPDATE merchants SET slug='stage-one-test';");
  refused(production, 'Wrong database: this file is for production');

  stage = 'staging-file';
  const stagingData = rows();
  runSql(staging);
  expectVersion(release);
  if (shape() !== full || rows() !== stagingData) throw Error();
  refused(staging, 'Unexpected migration version');
  runSql(downgrade);
  runSql("UPDATE merchants SET slug='legacy-pilot';");
  if (rows() !== data) throw Error();

  stage = 'busy-table';
  // Another session keeps the merchants table. The file gives up and changes nothing.
  const holder = require('node:child_process').spawn('docker', ['exec', '-i', target.container_id, 'psql', '-X',
    '-U', target.user, '-d', target.database, '-c', 'BEGIN; LOCK TABLE merchants; SELECT pg_sleep(14);'],
  { cwd: root, env, stdio: 'ignore', windowsHide: true });
  execFileSync(process.execPath, ['-e', 'setTimeout(()=>{},1500)'], io);
  runSql(production.replace("lock_timeout = '10s'", "lock_timeout = '1s'"), 'lock timeout');
  holder.kill();
  runSql("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE query LIKE '%pg_sleep(14)%' AND pid<>pg_backend_pid();");
  expectVersion(previous);
  if (rows() !== data) throw Error();

  stage = 'production-file';
  runSql(production);
  expectVersion(release);
  if (rows() !== data) throw Error();
  refused(production, 'Unexpected migration version');
  if (runSql("SELECT bool_and(NOT is_demo_store AND manual_access_until IS NULL AND referral_code IS NULL) FROM merchants;") !== 't') throw Error();

  stage = 'data-preserving-downgrade';
  for (const [change, undo] of [
    ["UPDATE merchants SET manual_access_until='2030-02-01';", 'UPDATE merchants SET manual_access_until=NULL;'],
    ["UPDATE merchants SET referral_code='A', referral_captured_at=now();", 'UPDATE merchants SET referral_code=NULL, referral_captured_at=NULL;'],
    ['UPDATE bookings SET customer_request_id=gen_random_uuid();', 'UPDATE bookings SET customer_request_id=NULL;'],
  ]) { runSql(change); refused(downgrade, 'Preserve Release 3 data'); runSql(undo); }
  runSql(downgrade);
  expectVersion(previous);
  if (shape() !== old || rows() !== data) throw Error();
  runSql(production);
  runSql(fs.readFileSync(path.join(root, 'docs/migrations/release_4_production.sql'), 'utf8'));
  guard.verifyApproval({ mode: 'full', requireEmpty: false });
  console.log('RELEASE_3_SCHEMA_REHEARSAL=PASS run=' + target.run_id + ' code=' + target.code_sha);
} catch {
  console.error('RELEASE_3_SCHEMA_REHEARSAL=FAILED stage=' + stage + '; details withheld');
  process.exitCode = 1;
}
