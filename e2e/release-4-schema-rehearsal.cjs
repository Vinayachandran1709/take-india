// Rehearse the three Release 4 SQL files on one fresh, guarded disposable PostgreSQL target.
const fs = require('node:fs');
const path = require('node:path');
const { execFileSync, spawn, spawnSync } = require('node:child_process');
const { root, env } = require('./runtime.cjs');
const guard = require('./local-target.cjs');
const io = { cwd: root, env, encoding: 'utf8', stdio: ['pipe', 'pipe', 'pipe'], windowsHide: true };
const previous = '10ac00000009';
const added = ['customer_messages', 'whatsapp_connections', 'instagram_comments', 'instagram_auto_dms',
  'instagram_logins', 'instagram_connections'];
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
  // The founder runs these exact files, so rehearse the files and not a new copy.
  const file = place => fs.readFileSync(path.join(root, `docs/migrations/release_4_${place}.sql`), 'utf8').replaceAll('\r\n', '\n');
  const print = what => execFileSync(python, ['scripts/release_sql.py', '--print', what], io).replaceAll('\r\n', '\n');
  const staging = file('staging'), production = file('production'), rollback = file('production_rollback');
  if (staging !== print('staging') || production !== print('production') || rollback !== print('rollback')) throw Error();
  // The full container id is fixed, so the target and the code are checked again at every stage.
  const begin = name => {
    stage = name;
    guard.inspectContainer(target.container_id, 'full');
    if (guard.codeSha() !== target.code_sha) throw Error();
  };
  const runSql = (input, expectedError) => {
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
  // Every column, index and constraint, to prove that a refused file changes nothing.
  const SHAPE = ["(SELECT md5(string_agg(x, '|' ORDER BY x)) FROM (",
    "SELECT table_name||column_name||data_type||is_nullable||coalesce(column_default,'') AS x",
    "FROM information_schema.columns WHERE table_schema='public'",
    "UNION ALL SELECT indexdef FROM pg_indexes WHERE schemaname='public'",
    "UNION ALL SELECT conrelid::regclass::text||conname||pg_get_constraintdef(oid) FROM pg_constraint",
    "WHERE connamespace='public'::regnamespace) s)"].join('\n');
  const ROWS = ["concat((SELECT md5(string_agg(to_jsonb(m)::text, '|' ORDER BY id)) FROM merchants m),",
    "(SELECT md5(string_agg(to_jsonb(b)::text, '|' ORDER BY id)) FROM bookings b),",
    "(SELECT count(*) FROM customers), '/', (SELECT count(*) FROM customer_message_tasks),",
    "'/', (SELECT count(*) FROM billing_payments))"].join('\n');
  const shape = () => runSql(`SELECT ${SHAPE};`);
  const rows = () => runSql(`SELECT ${ROWS};`);
  const everything = () => runSql(`SELECT ${SHAPE}, ${ROWS}, (SELECT version_num FROM alembic_version);`);
  const refused = (sql, reason) => {
    const before = everything();
    runSql(sql, reason);
    if (everything() !== before) throw Error();
  };

  begin('empty-round-trip');
  const full = shape();
  runSql(rollback);
  expectVersion(previous);
  const old = shape();
  if (old === full) throw Error();
  runSql(production);
  expectVersion(guard.revision);
  if (shape() !== full) throw Error();
  runSql(rollback);
  if (shape() !== old) throw Error();

  begin('fixtures');
  runSql(fs.readFileSync(path.join(root, 'e2e/pilot-compatibility.sql'), 'utf8'));
  runSql(`INSERT INTO customer_message_tasks (id, merchant_id, booking_id, kind)
    SELECT gen_random_uuid(), merchant_id, id, 'CONFIRMED' FROM bookings LIMIT 1;`);
  const data = rows();

  begin('wrong-database');
  refused(staging, 'Wrong database: this file is for staging');
  runSql("UPDATE merchants SET slug='stage-one-test';");
  refused(production, 'Wrong database: this file is for production');

  begin('staging-file');
  const stagingData = rows();
  runSql(staging);
  expectVersion(guard.revision);
  if (shape() !== full || rows() !== stagingData) throw Error();
  refused(staging, 'Unexpected migration version');
  refused(rollback, 'Wrong database: this file is for production');
  runSql("UPDATE merchants SET slug='legacy-pilot';");
  runSql(rollback);
  if (rows() !== data) throw Error();

  begin('busy-table');
  // Another session keeps the tasks table. The file gives up and changes nothing.
  const holder = spawn('docker', ['exec', '-i', target.container_id, 'psql', '-X', '-U', target.user,
    '-d', target.database, '-c', 'BEGIN; LOCK TABLE customer_message_tasks; SELECT pg_sleep(14);'],
  { cwd: root, env, stdio: 'ignore', windowsHide: true });
  execFileSync(process.execPath, ['-e', 'setTimeout(()=>{},1500)'], io);
  runSql(production.replace("lock_timeout = '10s'", "lock_timeout = '1s'"), 'lock timeout');
  holder.kill();
  runSql("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE query LIKE '%pg_sleep(14)%' AND pid<>pg_backend_pid();");
  expectVersion(previous);
  if (shape() !== old || rows() !== data) throw Error();

  begin('production-file');
  runSql(production);
  expectVersion(guard.revision);
  if (shape() !== full || rows() !== data) throw Error();
  refused(production, 'Unexpected migration version');
  if (runSql('SELECT ' + added.map(name => `(SELECT count(*) FROM ${name})`).join('+') + ';') !== '0') throw Error();

  begin('data-preserving-rollback');
  const owner = '(SELECT id FROM merchants ORDER BY id LIMIT 1)';
  for (const [change, undo] of [
    [`INSERT INTO instagram_logins VALUES (repeat('a',64), ${owner}, now());`, 'DELETE FROM instagram_logins;'],
    [`INSERT INTO instagram_auto_dms (id, merchant_id, words, dm_text, active_since)
      VALUES (gen_random_uuid(), ${owner}, '["BOOK"]', 'Hi {link}', now());`, 'DELETE FROM instagram_auto_dms;'],
    [`INSERT INTO instagram_connections (id, merchant_id, account_id, token_encrypted)
      VALUES (gen_random_uuid(), ${owner}, '1', 'x');`, 'DELETE FROM instagram_connections;'],
    [`INSERT INTO instagram_comments (id, merchant_id, comment_id, person_hash, status, commented_at, created_at)
      VALUES (gen_random_uuid(), ${owner}, '1', 'x', 'SENT', now(), now());`, 'DELETE FROM instagram_comments;'],
    [`INSERT INTO whatsapp_connections (id, merchant_id, account_id, phone_number_id, token_encrypted)
      VALUES (gen_random_uuid(), ${owner}, '1', '2', 'x');`, 'DELETE FROM whatsapp_connections;'],
    [`INSERT INTO customer_messages (id, merchant_id, customer_id, booking_id, unique_key, kind, created_at)
      SELECT gen_random_uuid(), merchant_id, customer_id, id, 'k', 'CONFIRMED', now() FROM bookings LIMIT 1;`,
    'DELETE FROM customer_messages;'],
    ["UPDATE customer_message_tasks SET status='SENT';", "UPDATE customer_message_tasks SET status='PENDING';"],
  ]) {
    const before = runSql(`${change} SELECT ${SHAPE}, ${ROWS};`);
    runSql(rollback, 'Preserve Release 4 data');
    if (runSql(`SELECT ${SHAPE}, ${ROWS}; ${undo}`) !== before) throw Error();
  }
  runSql(rollback);
  expectVersion(previous);
  if (shape() !== old || rows() !== data) throw Error();
  runSql(production);
  guard.verifyApproval({ mode: 'full', requireEmpty: false });
  console.log('RELEASE_4_SCHEMA_REHEARSAL=PASS run=' + target.run_id + ' code=' + target.code_sha);
} catch {
  console.error('RELEASE_4_SCHEMA_REHEARSAL=FAILED stage=' + stage + '; details withheld');
  process.exitCode = 1;
}
