"""Offline verification of a fixed payload commit and the minimal eight public assets."""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tarfile
import zipfile

CANONICAL='4a56971a8fe96534ddbf4579f55fdb12f0b8aa88348042579fbd880a0f04f977'
now=lambda:dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).isoformat(timespec='milliseconds')


def need(ok,why):
    if not ok:raise ValueError(why)


def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as stream:
        for b in iter(lambda:stream.read(1048576),b''):h.update(b)
    return h.hexdigest()


def unzip(source,target):
    need(not target.exists(),'NEW_UNPACK_ROOT_REQUIRED')
    with zipfile.ZipFile(source) as archive:
        seen=set()
        for m in archive.infolist():
            need(m.filename not in seen,'DUPLICATE_ZIP_MEMBER');seen.add(m.filename)
            p=target/m.filename
            need(p.resolve().is_relative_to(target.resolve()) and '\\' not in m.filename,'UNSAFE_ZIP_PATH')
            need(not stat.S_ISLNK(m.external_attr>>16),'ZIP_SYMLINK_NOT_SUPPORTED')
        need(archive.testzip() is None,'ZIP_CRC_FAILURE')
        archive.extractall(target)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo',type=Path,required=True)
    p.add_argument('--expected-commit',required=True)
    p.add_argument('--cache',type=Path,required=True)
    p.add_argument('--work',type=Path,required=True)
    p.add_argument('--reconstruct-source',action='store_true')
    p.add_argument('--verify-functional-originals',action='store_true',
                   help='Replay all archived A/B writebacks, CSR fields and B port observations')
    a=p.parse_args();start=now();repo=a.repo.resolve();cache=a.cache.resolve();work=a.work.resolve()
    need(repo.is_dir() and cache.is_dir(),'REPO_AND_OFFLINE_CACHE_REQUIRED')
    need(not work.exists() and not work.is_relative_to(repo) and not work.is_relative_to(cache),'NEW_EXTERNAL_WORK_REQUIRED')
    env=dict(os.environ,GIT_ALLOW_PROTOCOL='file',GIT_TERMINAL_PROMPT='0',GIT_NO_LAZY_FETCH='1',GIT_OPTIONAL_LOCKS='0')
    prep=repo/'vdot-r4'

    def run(argv):
        r=subprocess.run([str(x) for x in argv],env=env,capture_output=True,timeout=180)
        need(r.returncode==0,'CHECK_FAILED:'+str(argv[0])+'\n'+r.stderr.decode(errors='replace')[:1800]+'\n'+r.stdout.decode(errors='replace')[:1800])
        return r.stdout

    def py(tool,*args):return json.loads(run([sys.executable,'-E','-B',tool,*args]))

    guard=py(prep/'tools/verify_public_checkout.py','--expected-commit',a.expected_commit)
    index=json.loads((prep/'assets/INDEX.json').read_bytes())['assets'];byid={x['id']:x for x in index}
    minimum=json.loads((prep/'PUBLICATION.json').read_bytes())['minimum_asset_ids']
    need(len(minimum)==8,'EXPECTED_EIGHT_MINIMUM_ASSETS')
    checked=[]
    for row in index:
        path=cache/row['cache_name']
        if row['id'] not in minimum and not path.exists():continue
        need(path.is_file() and not path.is_symlink() and path.stat().st_size==row['bytes'] and sha(path)==row['sha256'],
             'ASSET_SIZE_OR_HASH_CHANGED:'+row['id'])
        checked.append(row['id'])
    need(set(minimum)<=set(checked),'MINIMUM_ASSET_MISSING')
    functional_id='public-functional-complete'
    need(not a.verify_functional_originals or functional_id in checked,'FUNCTIONAL_ORIGINALS_ASSET_MISSING')
    work.mkdir(parents=True)
    hdl={}
    for role in ('A','B'):
        observed={};manifest=None
        with tarfile.open(cache/byid['public-HDL-'+role]['cache_name'],'r|gz') as archive:
            for m in archive:
                if m.isdir():continue
                need(m.isfile(),'HDL_NON_REGULAR_MEMBER')
                if m.name=='HDL-MANIFEST.json':
                    need(manifest is None,'DUPLICATE_HDL_MANIFEST');manifest=json.load(archive.extractfile(m));continue
                need(m.name not in observed,'DUPLICATE_HDL_MEMBER')
                h=hashlib.sha256()
                with archive.extractfile(m) as f:
                    for b in iter(lambda:f.read(1048576),b''):h.update(b)
                observed[m.name]=dict(bytes=m.size,sha256=h.hexdigest())
        need(manifest is not None and manifest['role']==role,'HDL_MANIFEST_MISSING')
        expected={x['path']:dict(bytes=x['bytes'],sha256=x['sha256']) for x in manifest['members']}
        need(observed==expected and len(observed)==1666 and manifest['original_manifest_entries']==1671,'HDL_MEMBERS_MISMATCH')
        hdl[role]=len(observed)
    packets={}
    for identifier in ('public-verification8','public-cross84-proof','public-legal-triples-proof','public-nemu-actual-proof','public-nemu-source-only'):
        dest=work/identifier;unzip(cache/byid[identifier]['cache_name'],dest);packets[identifier]=dest
    fixtures=py(packets['public-verification8']/'replay_id.py','verify')
    plans={role:py(packets['public-verification8']/'replay_id.py','plan','--role',role,'--id','v128-el64-e8-mf8-ow-vv') for role in ('A','B')}
    cross=py(prep/'tools/verify_cross84.py','--packet',packets['public-cross84-proof'])
    legal=py(packets['public-legal-triples-proof']/'verify_legal_packet.py')
    nemu=py(prep/'tools/verify_nemu_proof.py','--packet',packets['public-nemu-actual-proof'])
    source_only=packets['public-nemu-source-only'];packet_manifest=json.loads((source_only/'PACKAGE-MANIFEST.json').read_bytes())['files']
    for name,row in packet_manifest.items():
        path=source_only/name
        need(path.resolve().is_relative_to(source_only) and path.is_file() and path.stat().st_size==row['bytes'] and sha(path)==row['sha256'],'NEMU_SOURCE_PACKET_CHANGED')
    nemu_source={}
    for role in ('cli','ref'):
        ledger=json.loads((source_only/(role+'-MEMBERS.json')).read_bytes())
        observed=[]
        with tarfile.open(source_only/(role+'-source.tar.gz'),'r|gz') as archive:
            for m in archive:
                if m.isfile():
                    h=hashlib.sha256();head=b''
                    with archive.extractfile(m) as f:
                        for b in iter(lambda:f.read(1048576),b''):
                            if not head:head=b[:8]
                            h.update(b)
                    need(not head.startswith((b'\x7fELF',b'!<arch>\n',b'MZ')),'NEMU_PREBUILT_INPUT')
                    observed.append(dict(path=m.name,type='file',bytes=m.size,sha256=h.hexdigest()))
                elif m.isdir():observed.append(dict(path=m.name,type='directory'))
                else:
                    need(m.issym(),'UNSUPPORTED_NEMU_MEMBER')
                    observed.append(dict(path=m.name,type='symlink',target=m.linkname))
        need(observed==ledger['members'],'NEMU_ROLE_MEMBERS_CHANGED')
        nemu_source[role]=dict(regular=sum(x['type']=='file' for x in observed),symlinks=sum(x['type']=='symlink' for x in observed))
    functional=None
    if a.verify_functional_originals:
        dest=work/functional_id
        unzip(cache/byid[functional_id]['cache_name'],dest)
        packet=dest/'public-functional-complete-v1'
        functional=py(packet/'verify_release.py','--self-test')
        matrix=functional['architecture']; ports=functional['B_entity']
        need(matrix['status']=='PASS_PUBLIC_ARCHITECTURAL_RAW_REPLAY'
             and matrix['legal_IDs']==266 and matrix['legal_triples_AB']==1596
             and matrix['cumulative_records_AB']==4124 and matrix['oracle_recomputed_records_AB']==4124
             and matrix['expected_BAD_controls']==2 and matrix['named_mechanism_cells_per_role']==48,
             'FUNCTIONAL_ORIGINALS_SCOPE_MISMATCH')
        need(ports['status']=='PASS_PUBLIC_B_RAW_REPLAY' and ports['probes']==7
             and ports['same_edge_distinct_address_owned_writes']==6,'FUNCTIONAL_ORIGINALS_PORT_MISMATCH')
        (work/'FUNCTIONAL-ORIGINALS.json').write_text(json.dumps(functional,indent=2)+'\n',encoding='utf-8',newline='\n')
    rebuilt=None
    if a.reconstruct_source:
        source=work/'source-compact';unzip(cache/byid['public-source-compact']['cache_name'],source)
        lock=json.loads((source/'SOURCE-REPLAY.json').read_bytes());objects=work/'original125.git'
        py(prep/'tools/verify_original125_capsule.py','--capsule',source/'original125-objects.tar.gz',
           '--expected-sha256',lock['capsule_sha256'],'--expected-index-sha256',lock['object_index_sha256'],'--output',objects)
        target=work/'canonical-selected-source.tar.gz'
        py(prep/'tools/rebuild_canonical_selected_source.py','--objects',objects,'--packet',source/'packet',
           '--expected-members',source/'selected-source-members.json','--expected-members-sha256',lock['selected_member_index_sha256'],'--output',target)
        rebuilt=sha(target);need(rebuilt==CANONICAL,'CANONICAL_SOURCE_MISMATCH')
    need(not run(['git','--no-optional-locks','-C',repo,'status','--porcelain=v1','--untracked-files=all']).strip(),'CHECKOUT_CHANGED')
    report=dict(schema='vdot-r4-offline-public-consumer/1',start_utc8=start,end_utc8=now(),status='PASS_FIXED_PAYLOAD_AND_MINIMUM_PUBLIC_ASSETS',
        payload_commit=a.expected_commit,minimum_assets_verified=8,total_assets_verified=len(checked),
        generated_HDL_members_verified=hdl,verification_fixtures=fixtures['fixtures'],
        per_ID_plan_case_rows={r:len(v['selected_case_ids']) for r,v in plans.items()},
        cross_arithmetic_fields=cross['independently_checked_arithmetic_fields'],legal_triple_rows=legal['total'],
        NEMU_new_rows=nemu['new_rows'],NEMU_historical_rows=nemu['historical_rows'],NEMU_CSR14_fields=nemu['CSR14_fields'],
        NEMU_source_members_verified=nemu_source,canonical_source_reconstructed_sha256=rebuilt,
        functional_originals_verified=bool(functional),
        final_submission_manifest_owned_by_main=True,final_submission_verified=False,network_requests=0,native_runs=0,builds=0)
    (work/'RESULT.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps(report,sort_keys=True))


if __name__=='__main__':
    try:main()
    except Exception as e:
        print(json.dumps(dict(status='HOLD',reason=str(e))));raise SystemExit(2)
