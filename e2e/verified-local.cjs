// Each test lane provisions a separate empty, SHA-pinned container. No user DB argument.
const {spawnSync} = require('node:child_process');
const fs = require('node:fs');
const {env,root}=require('./runtime.cjs');
const mode=process.argv[2];
const python=process.env.TYPEIN_E2E_PYTHON;
function refuse(reason){console.error('LOCAL_REFUSED',reason);process.exit(1)}
if(!['full','acceptance','backend','seed'].includes(mode)||!python||!fs.existsSync(python))refuse('mode/python');
if(mode==='seed' && (process.argv.length!==3 || Object.keys(process.env).some(k=>/^(ENVIRONMENT|PG|TAKE_INDIA_)/i.test(k))))refuse('seed configuration');
require('./local-target.cjs').rejectInheritedConfiguration();
const launch=spawnSync(process.execPath,['e2e/standing-local.cjs','prepare','full'],{cwd:root,env,encoding:'utf8'});
if(launch.status!==0)refuse(launch.stderr.match(/stage=[\w-]+/)?.[0]??'target');
const m=JSON.parse(launch.stdout.split('STANDING_LOCAL_READY=')[1]);
Object.assign(env,{TYPEIN_E2E_RUN_ID:m.run_id,TYPEIN_E2E_TARGET:'full',TYPEIN_E2E_PYTHON:python,
  PYTHONDONTWRITEBYTECODE:'1',PYTHONPATH:root+'/work/python-deps',PYTHONUTF8:'1'});
console.log('Fresh local',mode,m.run_id,m.code_sha);
if(['full','acceptance'].includes(mode)){
  process.exit(spawnSync(process.execPath,['e2e/run.cjs',mode],{env,cwd:root,stdio:'inherit'}).status??1)
}
if(mode==='seed'){
  const result=spawnSync(python,['scripts/seed_pilot_sandbox.py'],{env,cwd:root,encoding:'utf8',timeout:120000});
  const summary=result.stdout?.match(/^PILOT_SANDBOX=[ A-Za-z0-9_=\-]+$/m);
  console.log(summary?.[0]??'PILOT_SANDBOX=FAILED');
  process.exit(result.status===0 && summary?.[0]?.startsWith('PILOT_SANDBOX=PASS ')?0:1);
}
const p=spawnSync(python,['../e2e/isolated-backend.py'],{cwd:root+'/backend',env,encoding:'utf8',maxBuffer:20000000,timeout:600000});
for(const line of (p.stdout??'').split(/\r?\n/)){
 const summary=line.match(/^(?:=+\s+)?(\d+ (?:passed|failed|errors?|skipped)(?:, \d+ (?:passed|failed|errors?|skipped|warnings?))* in [\d.]+s)(?: \([0-9:]+\))?(?:\s+=+)?$/);
 const failure=line.match(/^(?:FAILED|ERROR) tests[\\/](test_\w+\.py::\w+)/);
 const where=line.match(/(?:^|[\\/])(\w+\.py:\d+): (\w+Error|assert)/);
 if(summary)console.log(summary[1]);
 if(failure)console.log(failure[1]);
 if(where)console.log(where[1],where[2],line.match(/assert [0-9]+ == [0-9]+/)?.[0]??'');
}
if(p.status!==0)console.error('LOCAL_BACKEND_FAILED',p.stderr?.match(/\b\w+Error\b/g)?.at(-1)??'see sanitized test locations');
process.exit(p.status??1);
