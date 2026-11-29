"""Single-role build-only wrapper. Plan by default; owner lease/policy required for native execution."""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import platform
import shlex
import shutil
import signal
import subprocess
import time
from repro_common import ROOT,need,sha,save,git,source_context,member_snapshot,now
from check_common_reference import check as reference_check
from slot_contract import OwnerLocks,lock_contract,pulse,tool_input_identity,completion_gate
from reviewer_scope import gate as execution_gate,apply_process_budget


def profile():return json.loads((ROOT/'locks/BUILD-PROFILE.json').read_bytes())


def reject_ambient(env):
    p=profile();denied=[k for k in env if k in p['denied_environment_keys'] or any(k.startswith(x) for x in p['denied_environment_prefixes'])]
    need(not denied,'AMBIENT_FEATURE_SETTINGS_REJECTED:'+','.join(sorted(denied)))


def helper_hashes(out):
    ledger=json.loads((ROOT/'runtime-inputs/COMMON-HELPER-PROVENANCE.json').read_bytes())
    rows=[]
    for x in ledger['files']:
        path=out/x['path'];actual=sha(path) if path.is_file() else None
        rows.append(dict(path=x['path'],expected_sha256=x['sha256'],sha256=actual,same_as_original=actual==x['sha256'],
            ABI_collateral=x['path'].startswith('generated-src/')))
    return rows


def tree_bytes(root):
    return sum(p.stat().st_size for p in root.rglob('*') if p.is_file() and not p.is_symlink())


def memory_available():
    for line in Path('/proc/meminfo').read_text().splitlines():
        if line.startswith('MemAvailable:'):return int(line.split()[1])*1024
    raise ValueError('MEMAVAILABLE_UNAVAILABLE')


def run_stage(name,argv,env,out,evidence,policy,lease,gate=None):
    """Independent engine tested on host child processes; production calls require Linux GNU time."""
    save(evidence/(name+'.argv.json'),argv);save(evidence/(name+'.env.json'),env)
    start=now();clock=time.monotonic();status=dict(stage=name,start_utc8=start,state='STARTED',exit=None,guard_abort=None)
    command=[lease['gnu_time'],'-v','-o',str(evidence/(name+'.time')),*argv] if lease.get('gnu_time') else argv
    proc=None
    try:
        with (evidence/(name+'.stdout')).open('wb') as stdout,(evidence/(name+'.stderr')).open('wb') as stderr:
            proc=subprocess.Popen(command,env=env,cwd=lease['source_root'],stdout=stdout,stderr=stderr,
                start_new_session=os.name=='posix')
            while proc.poll() is None:
                if gate:gate(proc)
                if policy:
                    free=shutil.disk_usage(out).free;mem=memory_available();mill_out=Path(lease['source_root'])/'out'
                    size=tree_bytes(out)+tree_bytes(evidence)+(tree_bytes(mill_out) if mill_out.exists() else 0)
                    pulse(evidence/'PULSE.json','RUNNING_BUILD_STAGE',stage=name,held_locks=2,native_started=True)
                    sample=dict(at_utc8=now(),free_bytes=free,MemAvailable_bytes=mem,new_output_bytes=size,elapsed_s=time.monotonic()-clock)
                    with (evidence/(name+'.resources.jsonl')).open('a',encoding='utf-8') as f:f.write(json.dumps(sample)+'\n')
                    for ok,reason in ((free>=policy['min_free_bytes'],'DISK_RESERVE'),(mem>=policy['min_MemAvailable_bytes'],'MEMORY_RESERVE'),
                        (size<=policy['max_new_output_bytes'],'OUTPUT_LIMIT'),(sample['elapsed_s']<=policy['stage_wall_seconds'],'STAGE_WALL_LIMIT')):
                        need(ok,'RESOURCE_GUARD_'+reason)
                time.sleep(policy.get('sample_seconds',2) if policy else .02)
            status['exit']=proc.returncode;status['state']='SUCCEEDED' if proc.returncode==0 else 'FAILED'
            need(proc.returncode==0,'STAGE_FAILED:'+name+':'+str(proc.returncode))
    except BaseException as e:
        status.update(state='FAILED_PRESERVED',guard_abort=str(e))
        if proc and proc.poll() is None:
            if os.name=='posix':os.killpg(proc.pid,signal.SIGTERM)
            else:proc.terminate()
            try:proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                if os.name=='posix':os.killpg(proc.pid,signal.SIGKILL)
                else:proc.kill()
                proc.wait()
        if proc:status['exit']=proc.returncode
        raise
    finally:
        status.update(end_utc8=now(),elapsed_s=time.monotonic()-clock)
        save(evidence/(name+'.exit.json'),status)
    return status


def run_sequence(stages,env,out,evidence,policy,lease,after=None,gate=None):
    result=[]
    for name,argv in stages:
        result.append(run_stage(name,argv,env,out,evidence,policy,lease,gate))
        if after:after(name)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--role',choices=['A','B'],required=True)
    for n in ('source','source-context','tools','native-cache','coursier-cache','reference-source','reference-so','reference-binding','output','evidence'):
        p.add_argument('--'+n,type=Path,required=True)
    p.add_argument('--owner-lease',type=Path);p.add_argument('--resource-policy',type=Path)
    p.add_argument('--execute',action='store_true')
    p.add_argument('--cache-map',type=Path)
    p.add_argument('--execution-scope',choices=['scheduled-vm','independent-reviewer'],default='scheduled-vm')
    a=p.parse_args();reject_ambient(os.environ)
    xs=a.source.resolve();out=a.output.resolve();ev=a.evidence.resolve();pinned=profile()
    need(not out.exists() and not ev.exists() and not out.is_relative_to(xs) and not ev.is_relative_to(xs),'NEW_EXTERNAL_OUTPUT_AND_EVIDENCE_REQUIRED')
    need(not out.is_relative_to(ev) and not ev.is_relative_to(out),'DISJOINT_OUTPUT_AND_EVIDENCE_REQUIRED')
    need(not any(c.isspace() for c in str(xs)+str(out)+str(ev)),'MAKE_PATHS_WITHOUT_WHITESPACE_REQUIRED')
    index=json.loads((ROOT/'locks/SELECTED-SOURCE-MEMBERS.json').read_bytes())
    context=json.loads(a.source_context.read_bytes());source=source_context(xs,context,index,require_native=a.execute)
    ref=reference_check(a.reference_source,a.reference_so,a.reference_binding)
    tools=json.loads(a.tools.read_bytes());need(tools['qualified_for_new_profile'] or tools.get('qualified_for_metadata_plan'),'STATIC_OR_FULL_TOOL_QUALIFICATION_REQUIRED')
    for row in tools['tools'].values():need((row.get('qualified') or tools.get('metadata_only')) and Path(row['path']).resolve()==Path(row['realpath']).resolve() and sha(row['path'])==row['sha256'],'TOOL_BYTES_OR_INVOCATION_CHANGED')
    need(sha(tools['mill']['path'])==tools['mill']['sha256'],'MILL_BYTES_CHANGED')
    mk=Path(tools['verilated_mk']['path']);need(sha(mk)==tools['verilated_mk']['sha256'],'VERILATED_MK_CHANGED')
    cache=a.native_cache.resolve();coursier=a.coursier_cache.resolve();native=json.loads((ROOT/'locks/NATIVE-GET.json').read_bytes())
    cachemap=json.loads(a.cache_map.read_bytes()) if a.cache_map else None
    mapped={r['path']:r for r in cachemap['files']} if cachemap else {}
    for row in native['files']:
        if not row['path'].startswith('maven/'):continue
        path=Path(mapped[row['path']]['source']) if cachemap else cache/row['path']
        need(path.is_file() and path.stat().st_size==row['bytes'] and sha(path)==row['sha256'],'LOCKED_INPUT_CHANGED:'+row['path'])
        if not cachemap:
            c=coursier/'https/repo.maven.apache.org/maven2'/row['path'][6:]
            need(c.is_file() and sha(c)==row['sha256'],'SEEDED_COURSIER_INPUT_REQUIRED:'+row['path'])
    expected_cache={'https/repo.maven.apache.org/maven2/'+r['path'][6:]:r['sha256'] for r in native['files'] if r['path'].startswith('maven/')}
    def resolution_snapshot():
        rows={}
        for path in coursier.rglob('*'):
            if path.is_file() and path.suffix in ('.jar','.pom'):
                key=path.relative_to(coursier).as_posix();h=sha(path)
                need(key in expected_cache and expected_cache[key]==h,'UNLOCKED_RESOLUTION_INPUT:'+key);rows[key]=h
        return rows
    resolution_before=resolution_snapshot() if not cachemap else dict(expected_cache)
    values=dict(XS=str(xs),OUT=str(out),CONFIG=pinned['roles'][a.role])
    stages=[(name,[x.format(**values) for x in pinned[name]]) for name in ('elaboration','compile')]
    stages=[(n,[tools['tools']['make']['realpath'],*argv[1:]]) for n,argv in stages]
    stamp=dict(profile_sha256=sha(ROOT/'locks/BUILD-PROFILE.json'),source_HEAD=source['HEAD'],source_tree=source['tree'],
        reference_binding_sha256=sha(a.reference_binding),reference_mode=ref['mode'],reference_sha256=ref['sha256'],
        tool_input_identity_sha256=tool_input_identity(tools),native_lock_sha256=sha(ROOT/'locks/NATIVE-GET.json'))
    effective=hashlib.sha256(json.dumps(stamp,sort_keys=True).encode()).hexdigest()
    result=dict(execution_scope=a.execution_scope,tool_receipt_sha256=sha(a.tools),metadata_plan_only=bool(tools.get('metadata_only')),schema='vdot-r4-single-role-build-receipt/2',at_utc8=now(),role=a.role,profile=stamp,effective_profile_sha256=effective,
        source=source,common_reference=ref,stages=stages,source_files_bytes=sum(r.get('bytes',0) for r in index['files']),
        free_bytes=shutil.disk_usage(out.parent).free,observed_role_output_GiB=2.3,
        fixed_old_products_preserved=True,source_only_public_path_does_not_require_historical_binaries=True,
        peak_output_known=False,automatic_cleanup=False,new_DUT_runs=0,reference_executed=False)
    if not a.execute:
        print(json.dumps(dict(result,status='PLAN_ONLY_NO_BUILD',owner_scheduling_required=True),sort_keys=True));return
    need(platform.system()=='Linux' and platform.machine() in ('x86_64','AMD64'),'LINUX_X86_64_EXECUTION_REQUIRED')
    need(a.owner_lease and a.resource_policy,'OWNER_SLOT_LEASE_AND_RESOURCE_POLICY_REQUIRED')
    lease=json.loads(a.owner_lease.read_bytes());policy=json.loads(a.resource_policy.read_bytes())
    need(lease.get('authorized_for_native_build') is True,'OWNER_SLOT_NOT_GRANTED')
    for k,v in dict(role=a.role,source_root=str(xs),output=str(out),evidence=str(ev),effective_profile_sha256=effective).items():need(lease[k]==v,'OWNER_SLOT_INPUT_MISMATCH:'+k)
    expiry=dt.datetime.fromisoformat(lease['expires_utc']);need(expiry.tzinfo is not None and expiry>dt.datetime.now(dt.timezone.utc),'OWNER_SLOT_EXPIRED')
    for k in ('min_free_bytes','min_MemAvailable_bytes','max_new_output_bytes','stage_wall_seconds'):need(isinstance(policy[k],int) and policy[k]>0,'EXPLICIT_RESOURCE_LIMIT_REQUIRED:'+k)
    need(shutil.disk_usage(out.parent).free>=policy['min_free_bytes'] and memory_available()>=policy['min_MemAvailable_bytes'],'RESOURCE_START_GATE_FAILED')
    scope_paths=[xs,out,ev,cache,coursier]
    execution_gate(a.execution_scope,lease,scope_paths)
    apply_process_budget(a.execution_scope,lease)
    lock_contract(lease['serialization_locks'])
    ev.mkdir(parents=True);save(ev/'PLAN.json',result);save(ev/'OWNER-LEASE.private.json',lease);save(ev/'RESOURCE-POLICY.json',policy)
    with OwnerLocks(lease['serialization_locks'],ev,expiry,policy):
        execution_gate(a.execution_scope,lease,scope_paths)
        need(shutil.disk_usage(out.parent).free>=lease.get('start_min_free_bytes',policy['min_free_bytes'])
             and memory_available()>=lease.get('start_min_MemAvailable_bytes',policy['min_MemAvailable_bytes']),
             'RESOURCE_GATE_AFTER_BOTH_LOCKS_NO_NATIVE_STARTED')
        if tools.get('metadata_only'):
            argv=[tools['tools']['python']['path'],'-E','-B',str(ROOT/'tools/native_doctor.py'),'--output',str(ev/'TOOLS.EXECUTION.json'),
                '--verilator-root',tools['verilator_root'],'--mill-assembly',tools['mill']['path']]
            for name,row in tools['tools'].items():argv.extend(['--'+name,row['path']])
            pulse(ev/'PULSE.json','BOTH_LOCKS_HELD_FULL_DOCTOR',held_locks=2,native_started=True)
            with (ev/'doctor.stdout').open('wb') as stdout,(ev/'doctor.stderr').open('wb') as stderr:
                probe=subprocess.run(argv,stdout=stdout,stderr=stderr,timeout=120)
            need(probe.returncode==0,'OWNER_LOCKED_ACTUAL_DOCTOR_NOT_QUALIFIED')
            actual=json.loads((ev/'TOOLS.EXECUTION.json').read_bytes())
            need(actual['qualified_for_new_profile'] and tool_input_identity(actual)==tool_input_identity(tools),'EXECUTION_TOOL_INPUT_IDENTITY_CHANGED')
            tools=actual
        if cachemap:
            pulse(ev/'PULSE.json','BOTH_LOCKS_HELD_PRIVATE_CACHE_COPY',held_locks=2)
            for row in native['files']:
                if not row['path'].startswith('maven/'):continue
                target=cache/row['path'];target.parent.mkdir(parents=True,exist_ok=True)
                if not target.exists():shutil.copyfile(mapped[row['path']]['source'],target)
                need(sha(target)==row['sha256'],'PRIVATE_CACHE_COPY_MISMATCH')
                local=coursier/'https/repo.maven.apache.org/maven2'/row['path'][6:];local.parent.mkdir(parents=True,exist_ok=True)
                if not local.exists():
                    try:os.link(target,local)
                    except OSError:shutil.copyfile(target,local)
                need(sha(local)==row['sha256'],'PRIVATE_COURSIER_INPUT_CHANGED')
                need(shutil.disk_usage(ev).free>=policy['min_free_bytes'],'DISK_RESERVE_DURING_CACHE_COPY')
            resolution_before=resolution_snapshot()
        before=member_snapshot(xs,index);save(ev/'source-before.json',before)
        env=dict(pinned['constant_environment']);home=ev/'home';tmp=ev/'tmp';shims=ev/'bin'
        for d in (home,tmp,shims):d.mkdir()
        mapping={'clang':'clang','clang++':'clangxx','cc':'clang','c++':'clangxx','clang-14':'clang','clang++-14':'clangxx'}
        for name,key in mapping.items():
            row=tools['tools'][key];path=row['path'];real=row['realpath']
            script=shims/name
            code='#!'+tools['tools']['python']['realpath']+'\nimport fcntl,json,os,sys,time\nfrom pathlib import Path\n'
            code+='invocation='+repr(path)+'\nreal='+repr(real)+'\nlog='+repr(str(ev/'MODEL-COMPILER-ARGV.jsonl'))+'\n'
            code+='assert str(Path(invocation).resolve())==real,"compiler invocation retargeted"\n'
            code+='with open(log,"a",encoding="utf-8") as f:\n fcntl.flock(f,fcntl.LOCK_EX)\n f.write(json.dumps({"time_ns":time.time_ns(),"invocation":invocation,"real":real,"argv":sys.argv[1:],"cwd":os.getcwd(),"pid":os.getpid()})+"\\n")\n'
            code+='os.execv(invocation,[invocation]+sys.argv[1:])\n'
            script.write_text(code,encoding='utf-8');script.chmod(0o755)
        mill=shims/'mill';mill.write_text('#!/bin/sh\nexec '+shlex.quote(tools['tools']['java']['realpath'])+' -DMILL_CLASSPATH='+shlex.quote(tools['mill']['path'])+' -Djna.nosys=true -cp '+shlex.quote(tools['mill']['path'])+' mill.runner.client.MillClientMain "$@"\n',encoding='utf-8');mill.chmod(0o755)
        directories=[str(Path(x['realpath']).parent) for x in tools['tools'].values()]
        env.update(PATH=os.pathsep.join(dict.fromkeys([str(shims),*directories,'/usr/bin','/bin'])),HOME=str(home),TMPDIR=str(tmp),
            JAVA_HOME=str(Path(tools['tools']['javac']['realpath']).parents[1]),
            NOOP_HOME=str(xs),NEMU_HOME=ref['source_realpath'],VERILATOR_ROOT=tools['verilator_root'],
            CHISEL_FIRTOOL_PATH=str(Path(tools['tools']['firtool']['realpath']).parent),
            COURSIER_CACHE=str(coursier),COURSIER_REPOSITORIES='https://repo.maven.apache.org/maven2',MILL_WORKSPACE_ROOT=str(xs),
            CC=str(shims/'clang'),CXX=str(shims/'clang++'),LINK=str(shims/'clang++'),AR=tools['tools']['ar']['realpath'])
        lease=dict(lease,gnu_time=tools['tools']['time']['realpath'])
        status='FAILED_PRESERVED_NO_FALLBACK';error=None
        try:
            run=subprocess.run([tools['tools']['python']['realpath'],'-E','-B',str(ROOT/'tools/restore_common_helpers.py'),'--output',str(out)],env=env,capture_output=True)
            need(run.returncode==0,'HELPER_RESTORE_FAILED');save(ev/'helpers-restored.json',helper_hashes(out))
            def after(stage):
                resolved=resolution_snapshot();save(ev/(stage+'.resolution-inputs.json'),resolved)
                need(resolved==resolution_before,'RESOLUTION_INPUTS_CHANGED_DURING_'+stage.upper())
                helpers=helper_hashes(out);save(ev/(stage+'.helpers.json'),dict(input_kind='original11 restored before elaboration; hashes observed again after stage',files=helpers))
                need(all(x['same_as_original'] for x in helpers),'HELPER_ABI_BYTES_CHANGED_AFTER_'+stage.upper())
                save(ev/(stage+'.source-after.json'),member_snapshot(xs,index))
                if stage=='compile':
                    log=ev/'MODEL-COMPILER-ARGV.jsonl';need(log.is_file(),'MODEL_COMPILER_ARGV_NOT_CAPTURED')
                    events=[json.loads(s) for s in log.read_text(encoding='utf-8').splitlines()]
                    compiled=[x for x in events if '-c' in x['argv']]
                    need(bool(compiled),'NO_ACTUAL_MODEL_COMPILE_COMMAND')
                    need(all(x['real']==tools['tools']['clangxx']['realpath'] or x['real']==tools['tools']['clang']['realpath'] for x in compiled),'MODEL_COMPILER_IDENTITY_CHANGED')
                    need(not any(arg.startswith('-fprofile') for x in compiled for arg in x['argv']),'PGO_COMPILER_FLAGS_NOT_ALLOWED')
                    macros=sorted({arg for x in compiled for arg in x['argv'] if arg.startswith('-DREF_HOME=')})
                    need(macros and all(ref['source_realpath'] in x for x in macros),'COMPILED_REF_HOME_DOES_NOT_MATCH_BOUND_SOURCE')
                    save(ev/'MODEL-EFFECTIVE-FLAGS.json',dict(compilation_commands=len(compiled),real_compilers=sorted({x['real'] for x in compiled}),
                        optimization_flags=sorted({arg for x in compiled for arg in x['argv'] if arg.startswith('-O')}),
                        language_flags=sorted({arg for x in compiled for arg in x['argv'] if arg.startswith(('-std=','--std='))}),
                        REF_HOME_macros=macros,baseline_CFG_compiler_text_not_used_as_identity=True))
            def gate(proc):
                need(dt.datetime.now(dt.timezone.utc)<expiry,'OWNER_SLOT_EXPIRED_DURING_BUILD')
            run_sequence(stages,env,out,ev,policy,lease,after,gate)
            rtl=[dict(path=x.relative_to(out).as_posix(),bytes=x.stat().st_size,sha256=sha(x)) for x in sorted((out/'rtl').rglob('*')) if x.is_file()]
            save(ev/'GENERATED-RTL.json',rtl);need(bool(rtl) and (out/'emu').is_file(),'EXPECTED_RTL_OR_EMU_ABSENT')
            save(ev/'PRODUCTS.json',dict(role=a.role,emu_sha256=sha(out/'emu'),emu_bytes=(out/'emu').stat().st_size,
                rtl_files=len(rtl),effective_profile_sha256=effective,new_product_not_historical_qualification=True,reference_sha256=ref['sha256']))
            source_context(xs,context,index,require_native=True)
            status='NEW_SOURCE_SINGLE_ROLE_BUILD_COMPLETED_RUNTIME_NOT_QUALIFIED'
        except BaseException as e:error=str(e);raise
        finally:
            try:
                save(ev/'source-final.json',member_snapshot(xs,index))
                final_tools={n:sha(row['realpath']) for n,row in tools['tools'].items()};save(ev/'tool-final.json',final_tools)
                need(all(final_tools[n]==row['sha256'] and Path(row['path']).resolve()==Path(row['realpath']).resolve() for n,row in tools['tools'].items()),'TOOL_BYTES_OR_INVOCATION_CHANGED_DURING_BUILD')
                reference_check(a.reference_source,a.reference_so,a.reference_binding)
            except Exception as e:
                error=(error or '')+'; final_snapshot:'+str(e);status='FAILED_INPUT_DRIFT_PRESERVED'
            save(ev/'RESULT.json',dict(result,status=status,error=error,end_utc8=now(),native_build_executed=True,new_DUT_runs=0))
        need(status=='NEW_SOURCE_SINGLE_ROLE_BUILD_COMPLETED_RUNTIME_NOT_QUALIFIED','FINAL_INPUT_CHECK_FAILED')

    print(json.dumps(dict(status=status,role=a.role,effective_profile_sha256=effective,new_DUT_runs=0),sort_keys=True))


if __name__=='__main__':
    try:main()
    except Exception as e:print(json.dumps(dict(status='HOLD_OR_FAILED_PRESERVED',reason=str(e))));raise SystemExit(2)
