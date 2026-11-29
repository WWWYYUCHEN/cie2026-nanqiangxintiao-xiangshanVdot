"""Bind one completed public-source reference build to a fresh A/B request. No build or scheduling."""
import argparse,json
from pathlib import Path
from repro_common import need,save,sha
from queue_reference import select_reference

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('request','reference-build-evidence','output'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();need(not a.output.exists(),'NEW_AB_REFERENCE_REQUEST_REQUIRED')
    request=json.loads(a.request.read_bytes());ev=a.reference_build_evidence.resolve(strict=True)
    result=json.loads((ev/'RESULT.json').read_bytes());product=json.loads((ev/'PRODUCT.json').read_bytes())
    work=Path(request['work']);need(not (work/'queue-evidence').exists(),'FRESH_QUEUE_EVIDENCE_REQUIRED_FOR_NEW_REFERENCE')
    need(not any((work/name).exists() for name in ('build-A','build-B','evidence-A','evidence-B')),'NEW_REFERENCE_MUST_BE_BOUND_BEFORE_AB_BUILD')
    request['common_reference_mode']='new-source-build-only';request['common_reference_sha256']=product['sha256']
    request['reference_build_evidence']=str(ev);request['reference_compile_receipt']=str(ev/'compile.exit.json')
    request['inputs'].update(reference_source=result['source_root'],reference_so=product['path'],reference_binding=str(ev/'REFERENCE-BINDING.json'))
    contract=select_reference(request)
    # A new reference never inherits an old queue release/authorization.
    request.update(authorized_for_native_ab=False,freeze_queue_id=None,expires_utc=None,n8_completion=dict(path=None,sha256=None),cpu_affinity=None)
    save(a.output,request)
    print(json.dumps(dict(status='NEW_AB_REQUEST_BOUND_TO_ACTUAL_REFERENCE_BUILD_NOT_SUBMITTED',output=str(a.output),
        common_reference_contract=contract,new_request_sha256=sha(a.output),native_started=False,job_submitted=False,release_granted=False),sort_keys=True))

if __name__=='__main__':
    try:main()
    except Exception as e:print(json.dumps(dict(status='AB_REFERENCE_BIND_HOLD',reason=str(e))));raise SystemExit(2)
