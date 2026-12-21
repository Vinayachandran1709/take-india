// Fresh, exact policy/code/schema-bound local PG18 only. Preserve this target and all evidence.
const fs=require('node:fs'),path=require('node:path');
const {execFileSync,spawnSync}=require('node:child_process');
const {root,env}=require('./runtime.cjs'),guard=require('./local-target.cjs');
const io={cwd:root,env,encoding:'utf8',stdio:['pipe','pipe','pipe'],windowsHide:true};
let stage='fresh-target';
try {
 guard.rejectInheritedConfiguration();
 const prepared=execFileSync(process.execPath,['e2e/standing-local.cjs','prepare','full'],io);
 const manifest=JSON.parse(prepared.split('STANDING_LOCAL_READY=')[1]);
 process.env.TYPEIN_E2E_RUN_ID=manifest.run_id;process.env.TYPEIN_E2E_TARGET='full';
 const target=guard.verifyApproval({mode:'full'});
 const args=['exec','-i',target.container_id,'psql','-X','-U',target.user,'-d',target.database,'-v','ON_ERROR_STOP=1','-tA'];
 function query(sql, expectedFailure=false){
  guard.inspectContainer(target.container_id,'full');
  if(guard.codeSha()!==target.code_sha)throw Error();
  const result=spawnSync('docker',args,{...io,input:sql});
  if(expectedFailure ? result.status===0 : result.status!==0)throw Error();
  return result.stdout;
 }
 function source(file){
  const value=fs.readFileSync(path.join(root,file),'utf8');
  if(value.replaceAll('\r\n','\n')!==execFileSync('git',['show','HEAD:'+file],io).replaceAll('\r\n','\n'))throw Error();
  return value;
 }
 stage='wrong-start-refused';query(source('docs/migrations/final_inputs_upgrade.sql'),true);
 if(query('SELECT version_num FROM alembic_version;').trim()!==guard.revision)throw Error();
 stage='clean-downgrade';query(source('docs/migrations/final_inputs_downgrade.sql'));
 if(query('SELECT version_num FROM alembic_version;').trim()!=='10ac00000005')throw Error();
 stage='legacy-fixture';query(source('e2e/pilot-compatibility.sql')+`
 UPDATE merchants SET razorpay_subscription_id='sub_legacy_rehearsal';
 UPDATE services SET price=299.68;
 INSERT INTO services(id,merchant_id,title,category,booking_mode,price,advance_token_amount,is_active,max_capacity)
 SELECT gen_random_uuid(),id,'Rehearsal class','Classes','BATCH',100,0,true,3 FROM merchants;
 INSERT INTO batch_schedules(id,merchant_id,service_id,day_of_week,start_time,end_time,max_capacity,is_active)
 SELECT gen_random_uuid(),merchant_id,id,1,'10:00','11:00',3,false FROM services WHERE title='Rehearsal class';`);
 stage='upgrade-backfill';query(source('docs/migrations/final_inputs_upgrade.sql'));
 const verify=`SELECT (SELECT bool_and(customer_cancellations_allowed AND show_staff_to_customers
 AND subscription_legacy_eligible AND subscription_plan_id IS NULL AND subscription_amount_paise IS NULL) FROM merchants)
 AND EXISTS(SELECT FROM services WHERE price=299.68)
 AND EXISTS(SELECT FROM bookings WHERE total_amount=700 AND amount_paid=100)
 AND EXISTS(SELECT FROM billing_payments WHERE amount_paise=149900);`;
 if(query(verify).trim()!=='t')throw Error();
 stage='inactive-recreate';query(`INSERT INTO batch_schedules(id,merchant_id,service_id,day_of_week,start_time,end_time,max_capacity,is_active)
 SELECT gen_random_uuid(),merchant_id,service_id,day_of_week,start_time,end_time,max_capacity,true FROM batch_schedules;
 DO $$ BEGIN
   BEGIN
     INSERT INTO batch_schedules(id,merchant_id,service_id,day_of_week,start_time,end_time,max_capacity,is_active)
     SELECT gen_random_uuid(),merchant_id,service_id,day_of_week,start_time,end_time,max_capacity,true FROM batch_schedules WHERE is_active;
     RAISE EXCEPTION 'Active identity guard missing';
   EXCEPTION WHEN unique_violation THEN NULL;
   END;
 END $$;`);
 stage='preserving-downgrade-refusal';query(source('docs/migrations/final_inputs_downgrade.sql'),true);
 if(query('SELECT version_num FROM alembic_version;').trim()!==guard.revision||query('SELECT count(*) FROM batch_schedules;').trim()!=='2'||query(verify).trim()!=='t')throw Error();
 guard.verifyApproval({mode:'full',requireEmpty:false});
 fs.writeFileSync(path.join(root,'work/final-inputs-rehearsal.json'),JSON.stringify({status:'passed',stage,code_sha:target.code_sha,schema_sha256:target.schema_sha256,run_id:target.run_id,container_id:target.container_id,revision:guard.revision,checks:['clean downgrade','legacy backfill','history and fractional money preserved','inactive recreate','active duplicate rejected','unsafe downgrade refused atomically'],target_preserved:true},null,2));
 console.log('FINAL_INPUTS_REHEARSAL=PASS run='+target.run_id+' code='+target.code_sha);
}catch{console.error('FINAL_INPUTS_REHEARSAL=FAILED stage='+stage+'; details withheld');process.exitCode=1;}
