"""Write a checked explicit reference binding after source compilation or from preserved historical inputs."""
import argparse,json
from pathlib import Path
from repro_common import ROOT,REFERENCE,need,sha,save,now
from check_common_reference import check


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,required=True);p.add_argument('--so',type=Path,required=True)
    p.add_argument('--mode',choices=['new-source-build-only','historical-build02'],required=True)
    p.add_argument('--compile-receipt',type=Path);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--layout-kind',choices=['source-build-default','historical-sibling-obj'],default='source-build-default')
    a=p.parse_args();need(not a.output.exists(),'NEW_BINDING_REQUIRED')
    digest=sha(a.so)
    binding=dict(schema='vdot-r4-explicit-common-reference-binding/1',at_utc8=now(),mode=a.mode,sha256=digest,
        source_code_index_sha256=sha(ROOT/'locks/COMMON-NEMU-CODE-MEMBERS.json'),source_compile_success=False,
        source_compile_receipt_sha256=None,historical_AB_reference_sha256=REFERENCE,new_core_integration_qualified=False)
    if a.mode=='new-source-build-only':
        need(a.compile_receipt and a.compile_receipt.is_file(),'SOURCE_COMPILE_EXIT_RECEIPT_REQUIRED')
        r=json.loads(a.compile_receipt.read_bytes());need(r.get('exit')==0,'SOURCE_COMPILE_DID_NOT_SUCCEED')
        binding.update(source_compile_success=True,source_compile_receipt_sha256=sha(a.compile_receipt))
    else:need(digest==REFERENCE,'HISTORICAL_REFERENCE_SHA_MISMATCH')
    binding['layout_kind']=a.layout_kind
    if a.layout_kind=='historical-sibling-obj':
        need(a.mode=='historical-build02','EXTERNAL_LAYOUT_FOR_PRESERVED_HISTORICAL_REFERENCE_ONLY')
        binding['build_exit_sha256']=sha(a.source.parent/'build.exit')
    # Validate through a temporary owned receipt; never modify or create source/build links.
    temp=a.output.with_name(a.output.name+'.checking');need(not temp.exists(),'BINDING_CHECK_RECEIPT_EXISTS')
    save(temp,binding)
    result=check(a.source,a.so,temp)
    temp.rename(a.output)
    save(a.output.with_name(a.output.name+'.identity.json'),result)
    print(json.dumps(dict(status='EXPLICIT_REFERENCE_BOUND_NO_EXECUTION',mode=a.mode,sha256=digest,reference_loaded=False),sort_keys=True))


if __name__=='__main__':
    try:main()
    except Exception as e:print(json.dumps(dict(status='HOLD',reason=str(e))));raise SystemExit(2)
