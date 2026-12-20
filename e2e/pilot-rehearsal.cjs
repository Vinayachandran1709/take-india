// Rehearse committed Alembic offline SQL on a brand-new, policy-bound local PG18 only.
const fs = require('node:fs');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const {root, env} = require('./runtime.cjs');
const guard = require('./local-target.cjs');
const io = {cwd:root, env, encoding:'utf8', stdio:['pipe','pipe','pipe'], windowsHide:true};
let stage = 'target';
try {
  guard.rejectInheritedConfiguration();
  const output = execFileSync(process.execPath,['e2e/standing-local.cjs','prepare','full'],io);
  const data = JSON.parse(output.split('STANDING_LOCAL_READY=')[1]);
  process.env.TYPEIN_E2E_RUN_ID = data.run_id;
  process.env.TYPEIN_E2E_TARGET = 'full';
  const target = guard.verifyApproval({mode:'full'});
  if (data.container_id !== target.container_id || target.container_id === require('./standing-local.cjs').CANDIDATE) throw Error();
  console.log('Fresh PG18 verified', target.run_id, target.code_sha, target.revision);
  const execute = input => {
    guard.inspectContainer(target.container_id,'full');
    if (guard.codeSha() !== target.code_sha) throw Error();
    return execFileSync('docker',['exec','-i',target.container_id,'psql','-X','-U',target.user,'-d',target.database,'-v','ON_ERROR_STOP=1','-tA'],{...io,input});
  };
  const fixture = 'e2e/pilot-compatibility.sql';
  let seeded = false;
  for(const [direction, expected] of [['downgrade','9e72b1a430c6'],['upgrade',guard.revision],
                                     ['downgrade','9e72b1a430c6'],['upgrade',guard.revision]]) {
    stage = direction;
    const file = 'docs/migrations/pilot_'+direction+'.sql';
    const input = fs.readFileSync(path.join(root,file),'utf8');
    if (input !== execFileSync('git',['show','HEAD:'+file],io) || guard.codeSha() !== target.code_sha) throw Error();
    guard.inspectContainer(target.container_id,'full');
    const result = execFileSync('docker',['exec','-i',target.container_id,'psql','-X','-U',target.user,'-d',target.database,'-v','ON_ERROR_STOP=1','-tA'],{...io,input:input+'\nSELECT version_num FROM alembic_version;\n'});
    if(!result.trim().endsWith('COMMIT\n'+expected)) throw Error();
    if(!seeded){
      const sql = fs.readFileSync(path.join(root,fixture),'utf8').replaceAll('\r\n','\n');
      if(sql !== execFileSync('git',['show','HEAD:'+fixture],io).replaceAll('\r\n','\n')) throw Error();
      execute(sql);
      seeded = true;
    }
    const snapshot = direction==='upgrade' ?
      "AND b.customer_display_name='Guest' AND b.service_title='Haircut' AND b.service_category='Hair' AND b.duration_minutes=60 AND b.staff_requested IS NULL" : '';
    if(execute(`SELECT count(*) FROM bookings b JOIN merchants m ON m.id=b.merchant_id
       JOIN operating_hours o ON o.merchant_id=m.id JOIN booking_management_links l ON l.booking_id=b.id
       JOIN billing_payments p ON p.merchant_id=m.id JOIN customers c ON c.id=b.customer_id
       WHERE b.booking_reference='LEGACY-TEST' AND b.total_amount=700 AND b.amount_paid=100
       AND b.booking_status='CONFIRMED' AND m.trial_ends_at='2030-02-01T00:00:00Z'
       AND o.day_of_week=6 AND o.is_closed AND p.amount_paise=149900 AND c.full_name='Guest'
       AND l.token_hash=repeat('a',64) ${snapshot};`).trim()!=='1') throw Error();
    console.log(direction,expected,'legacy preservation PASS');
  }
  // A successful preservation check leaves our synthetic legacy merchant on this target.
  const final = guard.verifyApproval({mode:'full', requireEmpty:false});
  if(final.container_id !== target.container_id || execute("SELECT count(*) FROM merchants;").trim() !== '1') throw Error();
  console.log("HEAD + synthetic row verified");
} catch(error) {
  const reason = String(error.stderr ?? error.message).match(/STANDING_LOCAL=REFUSED stage=[\w-]+|ERROR: [\w\s".]+/);
  console.error('REHEARSAL=FAIL',stage,reason?.[0]?.slice(0,100) ?? 'details withheld');
  process.exitCode=1;
}
