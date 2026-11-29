"""Build only the selected reference from public source, using an explicit owner slot; plan is default."""
import argparse,datetime as dt,json,os,platform,shlex,shutil,subprocess,tarfile
from pathlib import Path,PurePosixPath
from repro_common import ROOT,need,sha,save,now
from controlled_build import run_sequence,memory_available,reject_ambient
from check_common_reference import check
from slot_contract import OwnerLocks,lock_contract,completion_gate
from reviewer_scope import gate as execution_gate,apply_process_budget


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('packet','tools','output','evidence'):p.add_argument('--'+n,type=Path,required=True)
    p.add_argument('--owner-lease',type=Path);p.add_argument('--resource-policy',type=Path);p.add_argument('--execute',action='store_true')
    p.add_argument('--execution-scope',choices=['scheduled-vm','independent-reviewer'],default='scheduled-vm')
    a=p.parse_args();reject_ambient(os.environ);out=a.output.resolve();ev=a.evidence.resolve();src=out/'NEMU'
    need(not out.exists() and not ev.exists() and not out.is_relative_to(ev) and not ev.is_relative_to(out),'NEW_DISJOINT_REFERENCE_OUTPUTS_REQUIRED')
    archive=a.packet/'ref-source.tar.gz';ledger=json.loads((a.packet/'ref-MEMBERS.json').read_bytes())
    need(sha(archive)=='7e33cbf18e2cf55c484b2a142f5008f002727abca5a0637127a72143feccd866','SELECTED_PUBLIC_REFERENCE_SOURCE_HASH_CHANGED')
    tools=json.loads(a.tools.read_bytes());make=tools['tools']['make']['realpath']
    stages=[('configure',[make,'-C',str(src),'-j1','--trace','git_commit=','CCACHE=','codex_r3_defconfig']),
        ('softfloat',[make,'-C',str(src),'-j1','--trace','git_commit=','CCACHE=','BUILD_DIR='+str(src/'build'),'resource/softfloat/build/softfloat.a']),
        ('compile',[make,'-C',str(src),'-j1','--trace','git_commit=','CCACHE=','BUILD_DIR='+str(src/'build'),'app'])]
    plan=dict(execution_scope=a.execution_scope,schema='vdot-r4-source-only-reference-build/1',at_utc8=now(),role='reference',source_root=str(src),output=str(out),evidence=str(ev),
        source_archive_sha256=sha(archive),tools_sha256=sha(a.tools),stages=stages,
        source_regular_bytes=sum(x.get('bytes',0) for x in ledger['members']),tool_qualification=tools['qualified_for_new_profile'],
        historical_SO_download_required=False,public_source_code_binding_sha256=sha(ROOT/'locks/COMMON-NEMU-CODE-MEMBERS.json'),
        full_core_integration_qualified=False,new_DUT_runs=0)
    if not a.execute:print(json.dumps(dict(plan,status='REFERENCE_SOURCE_PLAN_ONLY'),sort_keys=True));return
    need(platform.system()=='Linux' and tools['qualified_for_new_profile'],'LINUX_TOOL_QUALIFICATION_REQUIRED')
    need(a.owner_lease and a.resource_policy,'OWNER_SLOT_AND_RESOURCE_POLICY_REQUIRED')
    lease=json.loads(a.owner_lease.read_bytes());policy=json.loads(a.resource_policy.read_bytes())
    need(lease.get('authorized_for_native_build') is True,'OWNER_SLOT_NOT_GRANTED')
    for k in ('role','source_root','output','evidence'):need(lease[k]==plan[k],'OWNER_REFERENCE_SLOT_MISMATCH:'+k)
    need(lease['source_archive_sha256']==plan['source_archive_sha256'] and lease['tools_sha256']==plan['tools_sha256'],'OWNER_REFERENCE_INPUTS_CHANGED')
    expiry=dt.datetime.fromisoformat(lease['expires_utc']);need(expiry.tzinfo and expiry>dt.datetime.now(dt.timezone.utc),'OWNER_SLOT_EXPIRED')
    for k in ('min_free_bytes','min_MemAvailable_bytes','max_new_output_bytes','stage_wall_seconds'):need(isinstance(policy[k],int) and policy[k]>0,'EXPLICIT_RESOURCE_POLICY_REQUIRED:'+k)
    need(shutil.disk_usage(out.parent).free>=policy['min_free_bytes'] and memory_available()>=policy['min_MemAvailable_bytes'],'REFERENCE_RESOURCE_START_GATE_FAILED')
    execution_gate(a.execution_scope,lease,[src,out,ev])
    apply_process_budget(a.execution_scope,lease)
    lock_contract(lease['serialization_locks'])
    out.mkdir();ev.mkdir();save(ev/'PLAN.json',plan);save(ev/'RESOURCE-POLICY.json',policy);save(ev/'OWNER-LEASE.private.json',lease)
    with OwnerLocks(lease['serialization_locks'],ev,expiry,policy):
        execution_gate(a.execution_scope,lease,[src,out,ev])
        expected={x['path']:x for x in ledger['members']};seen=set();status='FAILED_PRESERVED';error=None
        try:
            with tarfile.open(archive,'r|gz') as t:
                for m in t:
                    name=m.name.rstrip('/');path=PurePosixPath(name);dest=src/name
                    need(name in expected and name not in seen and not path.is_absolute() and '..' not in path.parts and '.git' not in path.parts,'UNSAFE_REFERENCE_SOURCE_MEMBER')
                    seen.add(name);need(dest.resolve().is_relative_to(src),'REFERENCE_SOURCE_ESCAPE')
                    if m.isdir():dest.mkdir(parents=True,exist_ok=True)
                    elif m.isfile():
                        row=expected[name];dest.parent.mkdir(parents=True,exist_ok=True)
                        with t.extractfile(m) as f,dest.open('xb') as w:shutil.copyfileobj(f,w,1048576)
                        need(sha(dest)==row['sha256'],'REFERENCE_SOURCE_MEMBER_CHANGED');dest.chmod(m.mode&0o777)
                    else:
                        need(m.issym() and m.linkname==expected[name]['target'] and not PurePosixPath(m.linkname).is_absolute()
                             and (dest.parent/m.linkname).resolve().is_relative_to(src),'REFERENCE_SOURCE_LINK_ESCAPE')
                        dest.parent.mkdir(parents=True,exist_ok=True);dest.symlink_to(m.linkname)
            need(seen==set(expected),'REFERENCE_SOURCE_MEMBERS_MISSING')
            for name in ('home','tmp','bin'):(ev/name).mkdir()
            mapping={'gcc':'gcc','g++':'gxx','cc':'gcc','c++':'gxx','ar':'ar','ld':'ld'}
            for alias,key in mapping.items():
                row=tools['tools'][key];need(sha(row['realpath'])==row['sha256'],'REFERENCE_TOOL_CHANGED')
                shim=ev/'bin'/alias;shim.write_text('#!/bin/sh\nexec '+shlex.quote(row['path'])+' "$@"\n',encoding='utf-8');shim.chmod(0o755)
            env=dict(PATH=os.pathsep.join(dict.fromkeys([str(ev/'bin'),*[str(Path(x['realpath']).parent) for x in tools['tools'].values()],'/usr/bin','/bin'])),
                HOME=str(ev/'home'),TMPDIR=str(ev/'tmp'),LC_ALL='C',LANG='C',TZ='UTC',NEMU_HOME=str(src),CCACHE_DISABLE='1',OMP_NUM_THREADS='1')
            lease=dict(lease,gnu_time=tools['tools']['time']['realpath'])
            def gate(proc):need(dt.datetime.now(dt.timezone.utc)<expiry,'OWNER_SLOT_EXPIRED_DURING_REFERENCE_BUILD')
            run_sequence(stages,env,out,ev,policy,lease,gate=gate)
            so=src/'build/riscv64-nemu-interpreter-so';need(so.is_file(),'REFERENCE_PRODUCT_ABSENT')
            binding=dict(schema='vdot-r4-explicit-common-reference-binding/1',at_utc8=now(),mode='new-source-build-only',sha256=sha(so),
                source_code_index_sha256=sha(ROOT/'locks/COMMON-NEMU-CODE-MEMBERS.json'),source_compile_success=True,
                source_compile_receipt_sha256=sha(ev/'compile.exit.json'),new_core_integration_qualified=False)
            save(ev/'REFERENCE-BINDING.json',binding);identity=check(src,so,ev/'REFERENCE-BINDING.json');save(ev/'REFERENCE-IDENTITY.json',identity)
            save(ev/'PRODUCT.json',dict(path=str(so),sha256=sha(so),bytes=so.stat().st_size,mode='NEW_SOURCE_REFERENCE_BUILD_ONLY'))
            status='SOURCE_REFERENCE_COMPILED_RUNTIME_NOT_QUALIFIED'
        except BaseException as e:error=str(e);raise
        finally:
            save(ev/'RESULT.json',dict(plan,status=status,error=error,end_utc8=now(),native_reference_build_started=True,new_DUT_runs=0))
    print(json.dumps(dict(status=status,sha256=sha(so),full_core_integration_qualified=False),sort_keys=True))


if __name__=='__main__':
    try:main()
    except Exception as e:print(json.dumps(dict(status='HOLD_OR_FAILED_PRESERVED',reason=str(e))));raise SystemExit(2)
