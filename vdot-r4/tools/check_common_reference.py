"""Check explicit common reference bytes/layout/source code; never load or execute a DSO."""
import argparse
import json
from pathlib import Path
import os
from repro_common import ROOT,REFERENCE,need,sha,save,now


def check(source,product,binding_path):
    source=Path(source).resolve(strict=True);product=Path(product).resolve(strict=True)
    binding=json.loads(Path(binding_path).read_bytes());mode=binding['mode']
    need(mode in ('historical-build02','new-source-build-only'),'REFERENCE_BINDING_MODE_REQUIRED')
    need(source.is_dir() and product.is_file(),'EXPLICIT_REFERENCE_INPUTS_REQUIRED')
    expected=binding['sha256'];need(len(expected)==64 and sha(product)==expected,'COMMON_REFERENCE_SHA_MISMATCH')
    if mode=='historical-build02':need(expected==REFERENCE,'HISTORICAL_BUILD02_REFERENCE_MUST_REMAIN_8FBE')
    else:
        need(binding.get('source_compile_receipt_sha256') and binding.get('source_compile_success') is True,'NEW_REFERENCE_COMPILE_RECEIPT_REQUIRED')
    kind=binding.get('layout_kind','source-build-default')
    if kind=='historical-sibling-obj':
        need(mode=='historical-build02' and source.name=='NEMU','HISTORICAL_OWNER_LAYOUT_ONLY')
        layout=source.parent/'obj/riscv64-nemu-interpreter-so'
        exitfile=source.parent/'build.exit'
        need(exitfile.is_file() and exitfile.read_text().split()[-1]=='0','HISTORICAL_REFERENCE_BUILD_EXIT_REQUIRED')
        need(binding.get('build_exit_sha256')==sha(exitfile),'HISTORICAL_REFERENCE_BUILD_EXIT_CHANGED')
    else:
        need(kind=='source-build-default','REFERENCE_LAYOUT_KIND_UNRECOGNIZED')
        layout=source/'build/riscv64-nemu-interpreter-so'
    need(layout.is_file() and layout.resolve(strict=True)==product,'QUALIFIED_REFERENCE_LAYOUT_REQUIRED_NO_LINK_CREATED')
    code=ROOT/'locks/COMMON-NEMU-CODE-MEMBERS.json';index=json.loads(code.read_bytes())
    need(binding['source_code_index_sha256']==sha(code),'COMMON_NEMU_CODE_BINDING_INDEX_CHANGED')
    for row in index['files']:
        path=source/row['path'];need(path.resolve().is_relative_to(source),'REFERENCE_SOURCE_PATH_ESCAPE')
        if row['type']=='file':need(path.is_file() and not path.is_symlink() and sha(path)==row['sha256'],'REFERENCE_SOURCE_CODE_CHANGED:'+row['path'])
        else:need(path.is_symlink() and os.readlink(path)==row['target'],'REFERENCE_SOURCE_LINK_CHANGED:'+row['path'])
    return dict(schema='vdot-r4-common-reference-startup-identity/1',at_utc8=now(),mode=mode,
        source_realpath=str(source),product_realpath=str(product),owner_layout_realpath=str(layout.resolve()),sha256=expected,
        source_code_index_sha256=sha(code),source_code_members=len(index['files']),binding_sha256=sha(binding_path),
        historical_build02_common_reference_sha256=REFERENCE,original_A_B_run_binding_changed=False,
        new_reference_full_core_integration_qualified=False if mode=='new-source-build-only' else None,
        layout_kind=kind,required_runtime_reference_args=['--diff',str(product)],
        implicit_source_build_lookup_qualified=kind=='source-build-default',reference_loaded=False,reference_executed=False,links_created=False)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,required=True);p.add_argument('--so',type=Path,required=True)
    p.add_argument('--binding',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();need(not a.output.exists(),'NEW_REFERENCE_RECEIPT_REQUIRED')
    result=check(a.source,a.so,a.binding);save(a.output,result)
    print(json.dumps(dict(status='COMMON_REFERENCE_BYTES_LAYOUT_AND_CODE_VERIFIED',mode=result['mode'],sha256=result['sha256'],code_members=result['source_code_members'],native_runs=0),sort_keys=True))


if __name__=='__main__':
    try:main()
    except Exception as e:print(json.dumps(dict(status='HOLD',reason=str(e))));raise SystemExit(2)
