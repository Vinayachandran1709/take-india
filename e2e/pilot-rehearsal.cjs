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
  for(const [direction, expected] of [['downgrade','9e72b1a430c6'],['upgrade',guard.revision]]) {
    stage = direction;
    const file = 'docs/migrations/pilot_'+direction+'.sql';
    const input = fs.readFileSync(path.join(root,file),'utf8');
    if (input !== execFileSync('git',['show','HEAD:'+file],io) || guard.codeSha() !== target.code_sha) throw Error();
    guard.inspectContainer(target.container_id,'full');
    const result = execFileSync('docker',['exec','-i',target.container_id,'psql','-X','-U',target.user,'-d',target.database,'-v','ON_ERROR_STOP=1','-tA'],{...io,input:input+'\nSELECT version_num FROM alembic_version;\n'});
    if(!result.trim().endsWith('COMMIT\n'+expected)) throw Error();
    console.log(direction,expected,'PASS');
  }
  guard.verifyApproval({mode:'full'});
} catch(error) {
  const reason = String(error.stderr ?? error.message).match(/STANDING_LOCAL=REFUSED stage=[\w-]+|ERROR: [\w\s".]+/);
  console.error('REHEARSAL=FAIL',stage,reason?.[0]?.slice(0,100) ?? 'details withheld');
  process.exitCode=1;
}
