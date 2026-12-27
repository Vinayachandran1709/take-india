// Rehearse the Stage 1 delta on one fresh, guarded disposable PostgreSQL target.
const fs = require('node:fs');
const path = require('node:path');
const { execFileSync, spawnSync } = require('node:child_process');
const { root, env } = require('./runtime.cjs');
const guard = require('./local-target.cjs');
const io = { cwd: root, env, encoding: 'utf8', stdio: ['pipe', 'pipe', 'pipe'], windowsHide: true };
const previous = '10ac00000006';
const stageOne = '10ac00000007';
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
  const upgrade = sql('upgrade', previous, stageOne);
  const downgrade = sql('downgrade', stageOne, previous);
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
  stage = 'prepare-stage-one';
  runSql(sql('downgrade', guard.revision, stageOne));
  stage = 'wrong-head';
  runSql(upgrade, 'Unexpected migration version');
  if (current() !== stageOne) throw Error();
  stage = 'clean-downgrade';
  runSql(downgrade);
  if (current() !== previous) throw Error();

  stage = 'old-fixtures';
  const fixtureFile = 'e2e/pilot-compatibility.sql';
  const fixture = fs.readFileSync(path.join(root, fixtureFile), 'utf8').replaceAll('\r\n', '\n');
  if (fixture !== execFileSync('git', ['show', 'HEAD:' + fixtureFile], io).replaceAll('\r\n', '\n')) {
    throw Error();
  }
  runSql(fixture + "\n" + [
    "INSERT INTO merchants (id,business_name,slug,business_type,owner_name,phone_number,email,",
    "  password_hash,timezone,is_active,retain_advance)",
    "VALUES (gen_random_uuid(),'Legacy keep','legacy-keep','SALON','Example','+919000000003',",
    "  'keep@example.invalid','disabled','Asia/Kolkata',true,true);",
    "INSERT INTO services (id,merchant_id,title,category,booking_mode,price,advance_token_amount,is_active,duration_minutes)",
    "SELECT gen_random_uuid(),id,mode,'Hair','APPOINTMENT',800,advance,true,60 FROM merchants",
    "CROSS JOIN (VALUES ('at venue',0),('in full',800)) AS modes(mode,advance) WHERE slug='legacy-pilot';",
    "UPDATE bookings SET retention_disclosed = true;",
  ].join('\n'));

  stage = 'upgrade-backfill';
  runSql(upgrade);
  if (current() !== stageOne || runSql([
    "SELECT (SELECT advance_rule = 'KEEP' FROM merchants WHERE slug='legacy-keep')",
    "AND (SELECT advance_rule = 'REFUND_UNTIL' FROM merchants WHERE slug='legacy-pilot')",
    "AND (SELECT payment_mode = 'NONE' FROM services WHERE title='at venue')",
    "AND (SELECT payment_mode = 'ADVANCE' FROM services WHERE title='Haircut')",
    "AND (SELECT payment_mode = 'FULL' FROM services WHERE title='in full')",
    "AND (SELECT advance_rule = 'KEEP' AND amount_paid=100 FROM bookings WHERE booking_reference='LEGACY-TEST');",
  ].join('\n')) !== 't') throw Error();

  stage = 'old-column-insert';
  runSql([
    "INSERT INTO services (id,merchant_id,title,category,booking_mode,price,advance_token_amount,is_active,duration_minutes)",
    "SELECT gen_random_uuid(), id, 'old insert', 'Hair', 'APPOINTMENT', 800, 0, true, 60",
    "FROM merchants WHERE slug='legacy-pilot';",
    "UPDATE bookings SET amount_paid=amount_paid WHERE booking_reference='LEGACY-TEST';",
  ].join('\n'));
  if (runSql("SELECT payment_mode IS NULL FROM services WHERE title='old insert';") !== 't') throw Error();

  stage = 'data-preserving-downgrade';
  runSql("UPDATE merchants SET upi_button_enabled=true WHERE slug='legacy-keep';");
  runSql(downgrade, 'Preserve Stage 1 data');
  if (current() !== stageOne) throw Error();
  runSql("UPDATE merchants SET upi_button_enabled=false WHERE slug='legacy-keep';");
  runSql("UPDATE customers SET offers_opt_in_at=now();");
  runSql(downgrade, 'Preserve Stage 1 data');
  if (current() !== stageOne) throw Error();
  runSql("UPDATE customers SET offers_opt_in_at=NULL;");
  runSql(downgrade);
  if (current() !== previous) throw Error();
  runSql(upgrade);
  runSql(sql('upgrade', stageOne, guard.revision));
  guard.verifyApproval({ mode: 'full', requireEmpty: false });
  console.log('STAGE_1_SCHEMA_REHEARSAL=PASS run=' + target.run_id + ' code=' + target.code_sha);
} catch {
  console.error('STAGE_1_SCHEMA_REHEARSAL=FAILED stage=' + stage + '; details withheld');
  process.exitCode = 1;
}
