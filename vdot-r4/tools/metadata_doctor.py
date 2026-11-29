"""Static tool-file qualification for a plan. Never invoke Java/compiler/Mill/Verilator/firtool."""
import argparse,base64,hashlib,json,os,platform,shutil,zipfile
from pathlib import Path
from repro_common import ROOT,need,sha,save,now
from native_doctor import assignments


def recover_mill(source,target,lock,recipe=None):
    need(not target.exists(),'NEW_CANONICAL_MILL_COPY_REQUIRED')
    wanted=lock['canonical_sha256'];size=lock['canonical_bytes']
    rawsha=sha(source);data=Path(source).read_bytes()
    if rawsha==wanted:return Path(source),dict(method='EXISTING_EXACT_PINNED_MILL',source_sha256=rawsha)
    if recipe:
        from rehydrate_mill import reconstruct
        result=reconstruct(source,recipe,target)
        need(sha(target)==wanted,'MILL_RECIPE_MUST_RECOVER_CANONICAL_PIN')
        return Path(target),result
    start=data.find(b'PK\x03\x04',0,8192);need(start>=0,'MILL_ZIP_PAYLOAD_ABSENT')
    matched=None
    for trim in (0,1,2):
        chunk=data[start:len(data)-trim] if trim else data[start:]
        if hashlib.sha256(chunk).hexdigest()==lock['ZIP_payload_sha256']:matched=chunk;break
    need(matched is not None,'EXISTING_MILL_PAYLOAD_DIFFERS_FROM_PINNED_BYTES')
    canonical=base64.b64decode(lock['launcher_prefix_base64'])+matched
    need(len(canonical)==size and hashlib.sha256(canonical).hexdigest()==wanted,'CANONICAL_MILL_RECONSTRUCTION_MISMATCH')
    target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(canonical);target.chmod(0o755)
    return target,dict(method='OWN_COPY_CANONICAL_LAUNCHER_PLUS_EXACT_EXISTING_ZIP_PAYLOAD',source_sha256=rawsha,
        source_bytes=len(data),canonical_sha256=wanted,canonical_bytes=size,source_modified=False)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('inventory','tool-paths','mill-copy','output'):p.add_argument('--'+n,type=Path,required=True)
    p.add_argument('--mill-recipe',type=Path)
    p.add_argument('--mill-source',type=Path,help='Explicit read-only canonical source already recovered in owned scratch')
    a=p.parse_args();need(not a.output.exists(),'NEW_STATIC_DOCTOR_RECEIPT_REQUIRED')
    inventory=json.loads(a.inventory.read_bytes());paths=json.loads(a.tool_paths.read_bytes())['files']
    mapping={'python':'python3','git':'git','java':'java','javac':'javac','make':'make','clang':'clang-14','clangxx':'clang++-14',
        'gcc':'gcc-11','gxx':'g++-11','ar':'ar','ld':'ld','perl':'perl','autoconf':'autoconf','flex':'flex','bison':'bison','verilator':'verilator'}
    tools={}
    for key,name in mapping.items():
        row=inventory['tools'][name];need(row['present'],'MISSING_EXISTING_TOOL:'+name)
        path=Path(row['path']);need(path.is_file() and sha(path)==row['sha256'],'INVENTORIED_TOOL_CHANGED:'+name)
        tools[key]=dict(path=str(path),realpath=str(path.resolve()),sha256=sha(path),present=True,qualified=False,
            qualification='STATIC_FILE_ONLY_NO_VERSION_OR_FLAGS_INVOCATION',historical_sha256='UNKNOWN',byte_match=None)
    clock=Path('/usr/bin/time');need(clock.is_file(),'GNU_TIME_FILE_REQUIRED')
    tools['time']=dict(path=str(clock),realpath=str(clock.resolve()),sha256=sha(clock),present=True,qualified=False,qualification='STATIC_FILE_ONLY')
    known='7f52d2a3782d09736895f66e7eb0e5cc4b3b1b18aa1ad0d04fca4cd6e42cd2ee'
    exact=next((x for x in paths if x.get('sha256')==known),None);need(exact is not None,'EXACT_FIRTOOL_1_62_1_PIN_REQUIRED')
    fir=Path(exact['path']);need(sha(fir)==known,'EXACT_FIRTOOL_CHANGED')
    tools['firtool']=dict(path=str(fir),realpath=str(fir.resolve()),sha256=known,present=True,qualified=False,
        exact_version_from_pinned_bytes='1.62.1',version_source='Known byte-identical firtool1.62.1 artifact, not PATH/directory version guessing',
        historical_sha256=known,byte_match=True)
    mill_lock=json.loads((ROOT/'locks/MILL-CANONICAL-CONTAINER.json').read_bytes())
    source=a.mill_source or next((Path(x['path']) for x in paths if 'sha256' in x and x['path'].endswith('/0.12.3')),None)
    need(source is not None,'EXISTING_MILL_CONTAINER_REQUIRED')
    mill,normalization=recover_mill(source,a.mill_copy,mill_lock,a.mill_recipe)
    need(sha(mill)==mill_lock['canonical_sha256'],'MILL_EXACT_CANONICAL_BYTES_REQUIRED')
    mk=next((Path(x['path']) for x in paths if x.get('path','').endswith('/include/verilated.mk')),None)
    need(mk is not None and mk.is_file(),'EXISTING_VERILATED_MK_REQUIRED')
    header=mk.parent/'verilated_config.h';headertext=header.read_text() if header.is_file() else ''
    headers={name:dict(present=Path('/usr/include/'+name).is_file(),path='/usr/include/'+name) for name in ('sqlite3.h','zlib.h','zstd.h')}
    libs={name:dict(present=(Path('/usr/lib/x86_64-linux-gnu')/name).is_file(),path=str(Path('/usr/lib/x86_64-linux-gnu')/name)) for name in ('libsqlite3.so','libz.so','libzstd.so')}
    jdk=Path(tools['java']['realpath']).parents[1]/'release'
    result=dict(schema='vdot-r4-static-plan-tool-receipt/1',at_utc8=now(),status='STATIC_TOOL_INPUTS_READY_FOR_PLAN_NATIVE_QUALIFICATION_PENDING',
        metadata_only=True,qualified_for_metadata_plan=all(x['present'] for x in headers.values()) and all(x['present'] for x in libs.values()),
        qualified_for_new_profile=False,native_version_or_flags_probes_executed=False,tools=tools,
        mill=dict(path=str(mill),sha256=sha(mill),present=True,byte_match=True,normalization=normalization),
        verilator_root=str(mk.parent.parent),verilated_mk=dict(path=str(mk),sha256=sha(mk),current_assignments=assignments(mk)),
        Verilator_header_sha256=sha(header) if header.is_file() else None,Verilator_header_version_metadata=headertext[:4000],
        JDK_release_metadata=jdk.read_text()[:7000] if jdk.is_file() else None,
        installed_package_metadata=inventory['installed_package_metadata'],headers=headers,libraries=libs,
        actual_versions_and_CXX_flags_require_owner_locked_execution_doctor=True,
        Verilator_executed=False,Mill_executed=False,compiler_executed=False,DUT_executed=False,old_tool_files_modified=False)
    save(a.output,result)
    print(json.dumps(dict(status=result['status'],qualified_for_metadata_plan=result['qualified_for_metadata_plan'],native_qualified=False,
        firtool_exact='1.62.1',firtool_sha256=known,Mill_canonical_sha256=sha(mill),old_tools_modified=False),sort_keys=True))


if __name__=='__main__':
    try:main()
    except Exception as e:print(json.dumps(dict(status='HOLD_STATIC_INPUTS',reason=str(e))));raise SystemExit(2)
