"""Verify public formal3.2 certificate + actual counter/NEMU payload. No VM or writes."""
import argparse
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import zipfile


def need(ok,message):
    if not ok:raise ValueError(message)


def sha_file(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def trusted_module(asset,pin,member,name):
    need(sha_file(asset)==pin.lower(),'Public asset SHA mismatch')
    with zipfile.ZipFile(asset) as z:source=z.read(member)
    ns={'__name__':name};exec(compile(source,member,'exec'),ns)
    return SimpleNamespace(**ns)


def verify(certificate,supplement,assets,primary=None):
    cert,pin=certificate;payload,payload_pin=supplement
    c=trusted_module(cert,pin,'stage32-certificate-v1/tools/verify_stage32_link.py','public_certificate_check')
    a=trusted_module(payload,payload_pin,'counter-nemu-supplement-v1/tools/verify_auxiliary.py','public_auxiliary_check')
    cm,files=c.certificate_contents(cert);receipts=c.formal_receipts(cm,files)
    store,external=a.load(payload,payload_pin,assets);raw_result=a.run_replay(store)
    request=files['complete32.request.json'];eq=files['complete32.actual.json'];boundary=files['BOUNDARY-REVIEW-ACTUAL.json']
    actual_controls={row['sha256'] for row in boundary['observation_receipts']}
    need(actual_controls=={x['receipt_original_sha256'] for x in store.manifest['controls']} and len(actual_controls)==4,
         'Certificate/payload exact four receipt join differs')
    formal_nemu={key:ptr['sha256'] for key,ptr in request['standard_nemu_originals'].items()}
    payload_nemu={key:store.entries['nemu/'+filename]['original_sha256'] for key,filename in store.manifest['nemu_fields'].items()}
    need(formal_nemu==payload_nemu,'Certificate/payload actual NEMU carrier join differs')
    need(eq['reference']['sha256']==store.manifest['reference_sha256'] and
         {r:eq['emu'][r]['sha256'] for r in ('A','B')}==store.manifest['emu_sha256'],'Certificate/payload product epoch differs')
    joined=dict(status='PRIMARY126_HASHES_RETAINED_IN_CERTIFICATE_PUBLIC_RAW_ARCHIVE_OPTIONAL',receipt_count=len(receipts))
    if primary:
        p,h=primary;need(sha_file(p)==h.lower(),'Actual primary source archive SHA mismatch')
        meta,observed,details,manifest_sha=c.timing_contents(p,False);c.join_receipts(receipts,observed)
        joined=dict(status='ACTUAL_PRIMARY126_ARCHIVE_RECEIPTS_JOINED',name=Path(p).name,sha256=h.lower(),
            manifest_sha256=manifest_sha,receipts=len(observed),registered_runs=meta['expected_runs'],
            actual_runs=meta['observed_runs'],pending_runs=len(meta['pending_jobs']),
            complete_timing_asset=not meta['pending_jobs'] and meta['scope']=='registered campaign')
    return dict(status='PUBLIC_FORMAL32_COUNTER4_NEMU1075_CERTIFICATE_PAYLOAD_JOIN_AND_RECOMPUTE_PASS',
        certificate=dict(name=Path(cert).name,sha256=pin.lower()),supplement=dict(name=Path(payload).name,sha256=payload_pin.lower()),
        formal_original_files=cm['formal_original_files'],source_originals_marker_sha256=cm['source_originals_sha256'],
        counter_receipts_joined=4,NEMU_original_carriers_joined=len(formal_nemu),shared_reference_sha256=eq['reference']['sha256'],
        actual_raw_replay=raw_result,primary126=joined,external_assets_actually_hashed=external,
        formal_timing_acceptance=False,Zeno_semantic_acceptance_not_reissued=True,
        source_files_modified=False,VM_operations=0,DUT_runs=0)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--certificate',nargs=2,required=True,metavar=('ZIP','SHA256'))
    p.add_argument('--supplement',nargs=2,required=True,metavar=('ZIP','SHA256'))
    p.add_argument('--asset',nargs=2,action='append',default=[],metavar=('ZIP_OR_TAR','SHA256'))
    p.add_argument('--primary-zip',nargs=2,metavar=('ZIP','SHA256'))
    a=p.parse_args();print(json.dumps(verify(a.certificate,a.supplement,a.asset,a.primary_zip),indent=2))


if __name__=='__main__':main()
