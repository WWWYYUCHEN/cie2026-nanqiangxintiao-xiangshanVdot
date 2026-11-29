"""Observe actual Linux tool versions, bytes, development prerequisites and effective CXX flags."""
import argparse
import json
import os
from pathlib import Path
import platform
import re
import shlex
import shutil
import subprocess
from repro_common import ROOT,need,sha,save,now


def probe(name,candidates,args,expected=None,override=None):
    selected=str(override) if override else next((shutil.which(n) for n in candidates if shutil.which(n)),None)
    result=dict(name=name,present=bool(selected),qualified=False,historical_sha256='UNKNOWN',byte_match=None)
    if not selected:return result
    path=Path(selected).resolve()
    result.update(path=str(Path(selected).absolute()),realpath=str(path),sha256=sha(path))
    env={k:v for k,v in os.environ.items() if k in ('PATH','SystemRoot','WINDIR')};env.update(LC_ALL='C',LANG='C')
    try:
        invocation=str(Path(selected).absolute())
        p=subprocess.run([invocation,*args],capture_output=True,env=env,timeout=15)
        text=(p.stdout+p.stderr).decode(errors='replace')
        result.update(argv=[invocation,*args],exit=p.returncode,version_output=text[:5000],version_output_sha256=__import__('hashlib').sha256((p.stdout+p.stderr)).hexdigest())
        patterns={'java':r'version "([0-9.]+)','javac':r'javac ([0-9.]+)',
            'clang':r'clang version ([0-9.]+)','clangxx':r'clang version ([0-9.]+)',
            'make':r'GNU Make ([0-9.]+)','time':r'(GNU [Tt]ime[^\n]*)','git':r'git version ([0-9.]+)',
            'gcc':r'([0-9]+\.[0-9]+\.[0-9]+)','gxx':r'([0-9]+\.[0-9]+\.[0-9]+)',
            'verilator':r'Verilator ([0-9.]+)','firtool':r'(?:CIRCT\s+)?firtool(?:\s+version)?\s*[-:]?\s*v?([0-9]+(?:\.[0-9]+){1,3})\b',
            'python':r'Python ([0-9.]+)','perl':r'(v[0-9.]+)','autoconf':r'autoconf \(GNU Autoconf\) ([0-9.]+)',
            'flex':r'flex ([0-9.]+)','bison':r'bison \(GNU Bison\) ([0-9.]+)',
            'ar':r'GNU ar[^\n]*','ld':r'GNU (?:ld|gold)[^\n]*'}
        match=re.search(patterns.get(name,r'(.+)'),text,re.I)
        version=next((x for x in match.groups() if x),match.group()) if match else None
        result['actual_version']=version
        if expected:
            result.update(historical_full_version=expected,major_match=bool(version and version.split('.')[0]==expected.split('.')[0]),
                full_version_match=version==expected)
        else:result.update(historical_full_version='UNKNOWN',major_match=None,full_version_match=None)
        result['qualified']=p.returncode==0 and match is not None and (not expected or result['full_version_match'])
    except Exception as e:result.update(error_type=type(e).__name__)
    return result


def assignments(path):
    return {m.group(1):m.group(2).strip() for line in path.read_text(encoding='utf-8').splitlines()
        if (m:=re.match(r'^(CFG_[A-Z0-9_]+|CXX|LINK|AR|OBJCACHE)\s*[:?+]?=\s*(.*)$',line))}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    for n in ('java','javac','clang','clangxx','make','time','verilator','firtool','ar','ld','gcc','gxx','git','perl','python','autoconf','flex','bison'):
        p.add_argument('--'+n,type=Path)
    p.add_argument('--verilator-root',type=Path,required=True)
    p.add_argument('--mill-assembly',type=Path,required=True)
    p.add_argument('--owner-tool-qualification',type=Path,help='Optional explicit SHA/version decisions for new tools; does not imply historical equivalence')
    a=p.parse_args();need(not a.output.exists(),'NEW_DOCTOR_RECEIPT_REQUIRED')
    definitions=[('java',['java'],['-version'],'21.0.13.1'),('javac',['javac'],['-version'],'21.0.13.1'),
        ('clang',['clang-14','clang'],['--version'],'14.0.0'),('clangxx',['clang++-14','clang++'],['--version'],'14.0.0'),
        ('make',['make'],['--version'],'4.3'),('time',['/usr/bin/time','gtime'],['--version'],None),
        ('gcc',['gcc-11','gcc'],['--version'],'11.4.0'),('gxx',['g++-11','g++'],['--version'],'11.4.0'),
        ('git',['git'],['--version'],None),('ar',['ar'],['--version'],None),('ld',['ld'],['--version'],None),
        ('perl',['perl'],['-e','print $^V'],None),('python',['python3'],['--version'],None),
        ('autoconf',['autoconf'],['--version'],None),('flex',['flex'],['--version'],None),('bison',['bison'],['--version'],None),
        ('verilator',['verilator'],['--version'],'5.052'),('firtool',['firtool'],['--version'],'1.62.1')]
    tools={name:probe(name,candidates,args,version,getattr(a,name,None)) for name,candidates,args,version in definitions}
    mk=a.verilator_root.resolve()/'include/verilated.mk';cfg=assignments(mk) if mk.is_file() else {}
    historical=json.loads((ROOT/'locks/ORIGINAL-TOOL-OBSERVATIONS.json').read_bytes())
    for name,row in tools.items():
        baseline=historical['historical_tool_binary_SHA'].get(name,'UNKNOWN')
        row.update(historical_sha256=baseline,byte_match=(row.get('sha256')==baseline if baseline!='UNKNOWN' else None))
        if baseline!='UNKNOWN' and row['byte_match'] is False:row['qualified']=False
    decisions=json.loads(a.owner_tool_qualification.read_bytes()) if a.owner_tool_qualification else {}
    for name,decision in decisions.get('tools',{}).items():
        row=tools.get(name)
        need(row and decision.get('accepted_for_new_profile') is True and decision['sha256']==row.get('sha256')
             and decision['actual_version']==row.get('actual_version') and row.get('major_match') is not False,'OWNER_NEW_TOOL_QUALIFICATION_MISMATCH:'+name)
        row.update(qualified=True,owner_qualified_new_tool=True,historical_byte_equivalence_claimed=False)
    old=historical['verilated_mk_assignments']
    flags={k:dict(historical=v,current=cfg.get(k),same=cfg.get(k)==v) for k,v in old.items()}
    cxx=tools['clangxx'];development={};syntax=dict(executed=False,qualified=False)
    if platform.system()=='Linux' and cxx.get('qualified'):
        compiler=cxx['path'];env=dict(PATH=os.environ.get('PATH',''),LC_ALL='C',LANG='C')
        for name in ('libsqlite3.so','libz.so','libzstd.so'):
            out=subprocess.run([compiler,'-print-file-name='+name],capture_output=True,env=env,timeout=15)
            path=Path(out.stdout.decode().strip());present=out.returncode==0 and path.is_absolute() and path.is_file()
            development[name]=dict(present=present,path=str(path) if present else None,sha256=sha(path) if present else None)
        source=b'#include <sqlite3.h>\n#include <zlib.h>\n#include <zstd.h>\nint main(){return 0;}\n'
        active=shlex.split(cfg.get('CFG_CXXFLAGS_STD',''))+shlex.split(cfg.get('CFG_CXXFLAGS_NO_UNUSED',''))+['--std=c++17']
        argv=[compiler,*active,'-fsyntax-only','-x','c++','-']
        run=subprocess.run(argv,input=source,capture_output=True,env=env,timeout=30)
        syntax=dict(executed=True,argv=argv,qualified=run.returncode==0,exit=run.returncode,
            warnings=run.stderr.decode(errors='replace')[:7000],object_produced=False,
            active_profile=dict(VM_TIMING=0,VM_TRACE=0,VM_COVERAGE=0,OPT_FAST='-O3',OPT_SLOW='-O0'),
            limit='Header and syntax acceptance only; model compiler argv still captured in actual compile stage.')
    mill=a.mill_assembly.resolve();expected='86acc0b9869d09c8983ecfdbeb39682d47eb585e2b46d94148cc528fbb4b83b8'
    mill_ok=mill.is_file() and sha(mill)==expected
    needmk=mk.is_file() and cfg.get('CXX') in ('clang++','clang++-14') and cfg.get('LINK') in ('clang++','clang++-14')
    same_jdk=tools['java'].get('realpath') and tools['javac'].get('realpath') and Path(tools['java']['realpath']).parent==Path(tools['javac']['realpath']).parent
    qualified=platform.system()=='Linux' and platform.machine() in ('x86_64','AMD64') and all(t['qualified'] for t in tools.values()) and same_jdk and needmk and mill_ok and syntax['qualified'] and len(development)==3 and all(x['present'] for x in development.values())
    report=dict(schema='vdot-r4-native-tool-qualification/2',at_utc8=now(),status='TOOLS_QUALIFIED_FOR_NEW_PROFILE_NOT_NATIVE_REBUILD' if qualified else 'HOLD_TOOL_OR_DEVELOPMENT_PREREQUISITES',
        operating_system=platform.system(),machine=platform.machine(),tools=tools,
        mill=dict(path=str(mill),present=mill.is_file(),sha256=sha(mill) if mill.is_file() else None,expected_sha256=expected,byte_match=mill_ok),
        verilator_root=str(a.verilator_root.resolve()),verilated_mk=dict(path=str(mk),sha256=sha(mk) if mk.is_file() else None,
            current_assignments=cfg,comparison=flags,configuration_compiler_text_is_not_model_compiler=True),
        development=development,CXX_flag_and_header_probe=syntax,java_and_javac_same_home=bool(same_jdk),qualified_for_new_profile=qualified,
        historical_entire_toolchain_byte_identical=False,missing_historical_hashes_are_unknown=True,
        owner_new_tool_qualification_sha256=sha(a.owner_tool_qualification) if a.owner_tool_qualification else None,
        native_build_executed=False,worker_image_receipt=None)
    save(a.output,report);print(json.dumps(dict(status=report['status'],qualified_for_new_profile=qualified,
        tools_present=sum(bool(x['present']) for x in tools.values()),tools_qualified=sum(bool(x['qualified']) for x in tools.values()),
        native_builds=0),sort_keys=True))
    if not qualified:raise SystemExit(2)


if __name__=='__main__':
    try:main()
    except Exception as e:print(json.dumps(dict(status='HOLD',reason=str(e))));raise SystemExit(2)
