// Rehearse the Stage 2 delta on one fresh, guarded disposable PostgreSQL target.
const fs = require('node:fs');
const path = require('node:path');
const { execFileSync, spawnSync } = require('node:child_process');
const { root, env } = require('./runtime.cjs');
const guard = require('./local-target.cjs');
const io = { cwd: root, env, encoding: 'utf8', stdio: ['pipe', 'pipe', 'pipe'], windowsHide: true };
const previous = '10ac00000007';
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
  const sql = (direction, from, to) => execFileSync(python, ['-c',
    "import sys, subprocess; from scripts.verify_release_gates import guarded_sql; " +
    "d, src, dst = sys.argv[1:]; " +
    "raw = subprocess.check_output([sys.executable, '-m', 'alembic', d, src+':'+dst, '--sql'], " +
    "cwd='backend', text=True, encoding='utf-8'); print(guarded_sql(raw, src, dst), end='')",
    direction, from, to], {
    ...io, env: { ...env, PYTHONDONTWRITEBYTECODE: '1', PYTHONUTF8: '1',
      TAKE_INDIA_ENV_FILE: path.join(root, 'work', '__disabled_env_file__'),
      PYTHONPATH: path.join(root, 'work', 'python-deps') },
  });
  const upgrade = sql('upgrade', previous, guard.revision);
  const downgrade = sql('downgrade', guard.revision, previous);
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
  stage = 'wrong-head';
  runSql(upgrade, 'Unexpected migration version');
  if (current() !== guard.revision) throw Error();
  stage = 'empty-round-trip';
  runSql(downgrade);
  if (current() !== previous) throw Error();
  runSql(upgrade);
  if (current() !== guard.revision) throw Error();
  runSql(downgrade);

  stage = 'stage-one-fixtures';
  const fixtureFile = 'e2e/pilot-compatibility.sql';
  const fixture = fs.readFileSync(path.join(root, fixtureFile), 'utf8').replaceAll('\r\n', '\n');
  if (fixture !== execFileSync('git', ['show', 'HEAD:' + fixtureFile], io).replaceAll('\r\n', '\n')) throw Error();
  runSql(fixture + "\n" + [
    "UPDATE bookings SET customer_display_name='  Child  ', whatsapp_consent_at='2030-01-14T00:00:00Z',",
    "  payment_received_at='2030-01-14T20:00:00Z' WHERE booking_reference='LEGACY-TEST';",
    "INSERT INTO bookings (id, booking_reference, merchant_id, service_id, customer_id, booking_date,",
    "  start_time, end_time, custom_field_responses, total_amount, amount_to_pay, amount_paid,",
    "  payment_status, booking_status, advance_status, customer_display_name, captcha_token_hash)",
    "SELECT gen_random_uuid(), 'LEGACY-SECOND', merchant_id, service_id, customer_id, booking_date+1,",
    "  start_time, end_time, '{}', 700, 0, 700, 'ADVANCE_PAID', 'CONFIRMED', 'PAY_AT_VENUE',",
    "  'child', repeat('b',64) FROM bookings WHERE booking_reference='LEGACY-TEST';",
  ].join('\n'));

  stage = 'backfill';
  runSql(upgrade);
  if (current() !== guard.revision || runSql([
    "SELECT (SELECT count(*)=2 AND count(*) FILTER (WHERE name='Guest')=1",
    " AND count(*) FILTER (WHERE name='Child')=1 FROM people)",
    "AND (SELECT count(DISTINCT person_id)=1 AND count(person_id)=2 FROM bookings)",
    "AND (SELECT source='OWNER' FROM bookings WHERE booking_reference='LEGACY-TEST')",
    "AND (SELECT source='STORE' FROM bookings WHERE booking_reference='LEGACY-SECOND')",
    "AND (SELECT messages_ok_version='stage-1-a' AND messages_ok_at='2030-01-14T00:00:00Z' FROM customers)",
    "AND (SELECT count(*)=2 FROM money_entries WHERE received_on='2030-01-15'",
    "  AND method='UPI' AND kind='ADVANCE' AND amount=100 OR method='OTHER' AND kind='VISIT' AND amount=700)",
    "AND (SELECT count(*)=1 FROM booking_management_links);",
  ].join('\n')) !== 't') throw Error();

  stage = 'old-column-insert';
  runSql([
    "INSERT INTO bookings (id, booking_reference, merchant_id, service_id, customer_id, booking_date,",
    "  start_time, end_time, custom_field_responses, total_amount, amount_to_pay, amount_paid,",
    "  payment_status, booking_status, advance_status)",
    "SELECT gen_random_uuid(), 'LEGACY-INSERT', merchant_id, service_id, customer_id, booking_date+2,",
    "  start_time, end_time, '{}', 0, 0, 0, 'PENDING', 'CONFIRMED', 'PAY_AT_VENUE'",
    "  FROM bookings WHERE booking_reference='LEGACY-TEST';",
  ].join('\n'));
  if (runSql("SELECT person_id IS NULL AND seats=1 FROM bookings WHERE booking_reference='LEGACY-INSERT';") !== 't') {
    throw Error();
  }

  stage = 'data-preserving-downgrade';
  runSql(downgrade, 'Preserve Stage 2 data');
  if (current() !== guard.revision || runSql("SELECT count(*) FROM bookings;") !== '3') throw Error();
  guard.verifyApproval({ mode: 'full', requireEmpty: false });
  console.log('STAGE_2_SCHEMA_REHEARSAL=PASS run=' + target.run_id + ' code=' + target.code_sha);
} catch {
  console.error('STAGE_2_SCHEMA_REHEARSAL=FAILED stage=' + stage + '; details withheld');
  process.exitCode = 1;
}
