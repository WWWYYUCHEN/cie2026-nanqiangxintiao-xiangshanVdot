"""Plan by default. Main may release a sequential A/archive/check-space/B build after N8."""
import argparse,datetime as dt,hashlib,json,os,platform,shutil,subprocess,sys,tarfile,time
from pathlib import Path
from repro_common import ROOT,CANONICAL,REFERENCE,need,sha,save,now
from slot_contract import completion_gate,lock_contract,pulse
from queue_reference import select_reference,check_plan_reference,check_product,queue_identity

def build_argv(request,role):
    values=dict(request['inputs'],role=role,
        output=str(Path(request['work'])/('build-'+role)),evidence=str(Path(request['work'])/('evidence-'+role)))
    argv=[sys.executable,'-E','-B',str(ROOT/'tools/controlled_build.py')]
    for k,v in values.items():argv.extend(['--'+k.replace('_','-'),str(v)])
    return argv

def build_plan(request,role):
    q=subprocess.run(build_argv(request,role),capture_output=True,timeout=240)
    need(q.returncode==0,'ROLE_PLAN_FAILED:'+role+':'+q.stdout.decode(errors='replace')[-3000:]+q.stderr.decode(errors='replace')[-1000:])
    return json.loads(q.stdout)

def archive_role(root,target,ev,min_free,pulse_path):
    """Scheduled-only archive, then independently stream-verify every member. Never remove output."""
    need(not target.exists(),'NEW_ROLE_ARCHIVE_REQUIRED')
    rows=[];start=time.monotonic();last=start
    with tarfile.open(target,'w:gz',compresslevel=1) as t:
        for p in sorted(root.rglob('*')):
            if p.is_dir():continue
            need(p.is_file() and not p.is_symlink(),'ONLY_REGULAR_ROLE_OUTPUTS_ARCHIVABLE')
            row=dict(path=p.relative_to(root).as_posix(),bytes=p.stat().st_size,sha256=sha(p));rows.append(row)
            need(shutil.disk_usage(target.parent).free>=min_free+row['bytes']+1048576,'DISK_RESERVE_BEFORE_NEXT_ARCHIVE_MEMBER')
            t.add(p,arcname=row['path'],recursive=False)
            if time.monotonic()-last>2:
                pulse(pulse_path,'ARCHIVING_ROLE',held_locks=0,native_started=True,files=len(rows));last=time.monotonic()
    expected={r['path']:r for r in rows};seen=set()
    with tarfile.open(target,'r|gz') as t:
        for m in t:
            need(m.isfile() and m.name in expected and m.name not in seen,'ARCHIVE_MEMBER_SET_CHANGED')
            seen.add(m.name);h=hashlib.sha256()
            with t.extractfile(m) as f:
                for b in iter(lambda:f.read(1048576),b''):h.update(b)
            need(m.size==expected[m.name]['bytes'] and h.hexdigest()==expected[m.name]['sha256'],'ARCHIVE_MEMBER_SHA_CHANGED')
    need(seen==set(expected),'ARCHIVE_MEMBER_MISSING')
    ledger=ev/'ARCHIVE-MEMBERS.json';save(ledger,rows)
    result=dict(path=str(target),bytes=target.stat().st_size,sha256=sha(target),files=len(rows),
        members_sha256=sha(ledger),every_member_verified=True,free_bytes_after_archive=shutil.disk_usage(target.parent).free,
        elapsed_s=time.monotonic()-start,outputs_deleted=False,publication_privacy_review='PENDING_NEW_GENERATED_OUTPUT_REVIEW')
    save(ev/'ARCHIVE.json',result);return result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--request',type=Path,required=True)
    p.add_argument('--execute',action='store_true');p.add_argument('--resume',action='store_true');a=p.parse_args()
    request=json.loads(a.request.read_bytes());need(request['schema']=='vdot-r4-native-ab-queue/1','WRONG_QUEUE_SCHEMA')
    need(request['source_canonical_sha256']==CANONICAL,'FROZEN_SOURCE_CHANGED')
    reference=select_reference(request)
    need(request['roles']==['A','B'],'EXACT_SEQUENTIAL_A_THEN_B_REQUIRED')
    oldstate=Path(request['work'])/'queue-evidence/STATE.json'
    previous=json.loads(oldstate.read_bytes()) if a.resume and oldstate.is_file() else {}
    plans={role:(json.loads((Path(request['work'])/('evidence-'+role)/'PLAN.json').read_bytes())
        if role in previous.get('completed_roles',[]) else build_plan(request,role)) for role in request['roles']}
    for plan in plans.values():check_plan_reference(plan,reference)
    need(plans['A']['effective_profile_sha256']==plans['B']['effective_profile_sha256'],'AB_COMMON_INPUT_IDENTITY_DIFFERS')
    base=dict(at_utc8=now(),roles=['A','B'],common_effective_profile_sha256=plans['A']['effective_profile_sha256'],
        source_canonical_sha256=CANONICAL,common_reference_sha256=reference['sha256'],common_reference_mode=reference['mode'],
        common_reference_contract=reference,historical_reference_sha256=REFERENCE,historical_performance_identity_rebound=False,
        commands={role:build_argv(request,role) for role in request['roles']},
        expected_archives={role:str(Path(request['archive_directory'])/('native-'+role+'-products.tar.gz')) for role in request['roles']},
        native_started=False,locks_acquired=False,job_submitted=False,automatic_cleanup=False,DUT_runs=0,
        free_bytes=shutil.disk_usage(Path(request['work'])).free,role_start_free_bytes=request['role_start_free_bytes'],
        shared_lock_order=['build','core'],N8_permit_required_before_opening_locks=True,
        B_space_rechecked_after_A_archive=True,archive_sizes_not_preclaimed=True)
    if not a.execute:print(json.dumps(dict(base,status='QUEUE_PLAN_ONLY_NOT_SUBMITTED'),sort_keys=True));return
    need(platform.system()=='Linux','LINUX_QUEUE_EXECUTION_REQUIRED')
    need(request.get('authorized_for_native_ab') is True,'MAIN_NATIVE_AB_RELEASE_REQUIRED')
    completion_gate(request);lock_contract(request['serialization_locks'])
    expiry=dt.datetime.fromisoformat(request['expires_utc']);need(expiry.tzinfo and expiry>dt.datetime.now(dt.timezone.utc),'QUEUE_RELEASE_EXPIRED')
    cpus=request.get('cpu_affinity');need(isinstance(cpus,list) and 0<len(cpus)<=2 and set(cpus)<=os.sched_getaffinity(0),'MAIN_ALLOWED_ONE_OR_TWO_CPUS_REQUIRED')
    os.sched_setaffinity(0,cpus)
    if os.nice(0)<10:os.nice(10-os.nice(0))
    work=Path(request['work']);ev=work/'queue-evidence';statepath=ev/'STATE.json';archives=Path(request['archive_directory'])
    need(work.is_dir(),'OWNED_EXISTING_WORK_REQUIRED')
    identity=queue_identity(request,base['common_effective_profile_sha256'],reference)
    if statepath.exists():
        need(a.resume,'EXISTING_QUEUE_REQUIRES_EXPLICIT_RESUME');state=json.loads(statepath.read_bytes())
        need(state['queue_input_identity_sha256']==identity,'RESUME_INPUTS_CHANGED')
    else:
        need(not ev.exists(),'NEW_QUEUE_EVIDENCE_REQUIRED');ev.mkdir();archives.mkdir(parents=True,exist_ok=True)
        state=dict(base,status='RELEASED_BY_MAIN',queue_input_identity_sha256=identity,completed_roles=[],archives={})
    save(ev/'REQUEST.private.json',request);save(ev/'RESOURCE-POLICY.json',request['resource_policy'])
    try:
        for role in request['roles']:
            need(select_reference(request)==reference,'COMMON_REFERENCE_CHANGED_DURING_QUEUE')
            if role in state['completed_roles']:
                old=state['archives'][role];need(Path(old['path']).is_file() and sha(old['path'])==old['sha256'],'RESUME_ARCHIVE_BYTES_CHANGED');continue
            completion_gate(request);need(dt.datetime.now(dt.timezone.utc)<expiry,'QUEUE_RELEASE_EXPIRED_BEFORE_ROLE')
            free=shutil.disk_usage(work).free
            if free<request['role_start_free_bytes']:
                state.update(status='BLOCKED_DISK_BEFORE_'+role,free_bytes=free,next_role=role,
                    required_free_bytes=request['role_start_free_bytes'],next_action='Main may export and verify archives, then choose a fresh larger work volume or explicitly release only its own accepted scratch. No automatic deletion.')
                save(statepath,state);pulse(ev/'PULSE.json',state['status'],held_locks=0,native_started=bool(state['completed_roles']))
                print(json.dumps(state));raise SystemExit(3)
            lease=dict(role=role,source_root=request['inputs']['source'],output=str(work/('build-'+role)),evidence=str(work/('evidence-'+role)),
                effective_profile_sha256=base['common_effective_profile_sha256'],authorized_for_native_build=True,
                expires_utc=request['expires_utc'],serialization_locks=request['serialization_locks'],
                freeze_queue_id=request['freeze_queue_id'],n8_completion=request['n8_completion'],
                start_min_free_bytes=request['role_start_free_bytes'],start_min_MemAvailable_bytes=request['start_min_MemAvailable_bytes'])
            leasepath=ev/('LEASE-'+role+'.private.json');save(leasepath,lease)
            argv=build_argv(request,role)+['--owner-lease',str(leasepath),'--resource-policy',str(ev/'RESOURCE-POLICY.json'),'--execute']
            save(ev/(role+'.argv.json'),argv)
            with (ev/(role+'.stdout')).open('xb') as out,(ev/(role+'.stderr')).open('xb') as err:
                child=subprocess.Popen(argv,stdout=out,stderr=err)
                while child.poll() is None:
                    rp=work/('evidence-'+role)/'PULSE.json';observed=json.loads(rp.read_bytes()) if rp.is_file() else {}
                    pulse(ev/'PULSE.json','WAITING_OR_RUNNING_ROLE_'+role,child_pid=child.pid,
                        native_started=observed.get('native_started',False) or state.get('native_started',False),see_role_pulse=str(rp))
                    time.sleep(5)
            save(ev/(role+'.exit.json'),dict(exit=child.returncode,end_utc8=now()))
            need(child.returncode==0,'ROLE_FAILED_PRESERVED:'+role)
            state['native_started']=True
            roleev=work/('evidence-'+role);product=json.loads((roleev/'PRODUCTS.json').read_bytes())
            need(select_reference(request)==reference,'COMMON_REFERENCE_CHANGED_AFTER_ROLE')
            check_product(role,product,reference,base['common_effective_profile_sha256'])
            final_build=json.loads((roleev/'RESULT.json').read_bytes());check_plan_reference(final_build,reference)
            need(final_build.get('status')=='NEW_SOURCE_SINGLE_ROLE_BUILD_COMPLETED_RUNTIME_NOT_QUALIFIED'
                 and final_build.get('native_build_executed') is True,'ROLE_NATIVE_BUILD_RECEIPT_REQUIRED')
            archived=archive_role(work/('build-'+role),archives/('native-'+role+'-products.tar.gz'),roleev,request['resource_policy']['min_free_bytes'],ev/'PULSE.json')
            state['completed_roles'].append(role);state['archives'][role]=archived
            state.update(status='ROLE_'+role+'_ARCHIVED_VERIFIED',free_bytes=shutil.disk_usage(work).free,locks_acquired=True)
            save(statepath,state)
        state.update(status='AB_NEW_BUILDS_ARCHIVED_RUNTIME_ACCEPTANCE_PENDING',end_utc8=now());save(statepath,state)
        pulse(ev/'PULSE.json',state['status'],native_started=True,held_locks=0);print(json.dumps(state))
    except SystemExit:raise
    except BaseException as e:
        state.update(status='FAILED_PRESERVED',error=str(e),end_utc8=now());save(statepath,state)
        pulse(ev/'PULSE.json','FAILED_PRESERVED',held_locks=0);raise

if __name__=='__main__':
    try:main()
    except Exception as e:print(json.dumps(dict(status='QUEUE_BLOCKED_OR_FAILED',reason=str(e),automatic_cleanup=False)));raise SystemExit(2)
