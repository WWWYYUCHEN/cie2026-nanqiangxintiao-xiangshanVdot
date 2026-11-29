"""Materialize a NEW bounded source scratch from read-only canonical-matching members, then create Git metadata."""
import argparse,datetime as dt,hashlib,json,os,shutil,stat,zlib
from pathlib import Path
from repro_common import ROOT,CANONICAL,need,sha,save,git,member_snapshot,source_context,now
from slot_contract import pulse


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--from-source',type=Path,required=True);p.add_argument('--xs',type=Path,required=True)
    p.add_argument('--receipt',type=Path,required=True);p.add_argument('--pulse',type=Path,required=True)
    a=p.parse_args();original=a.from_source.resolve();xs=a.xs.resolve();indexpath=ROOT/'locks/SELECTED-SOURCE-MEMBERS.json'
    index=json.loads(indexpath.read_bytes());need(not xs.exists() and not a.receipt.exists(),'NEW_SOURCE_SCRATCH_AND_RECEIPT_REQUIRED')
    need(not xs.is_relative_to(original) and not original.is_relative_to(xs),'ORIGINAL_SOURCE_MUST_BE_DISJOINT')
    need(sum(x.get('bytes',0) for x in index['files'])==196095328,'CANONICAL_MEMBER_INDEX_CHANGED')
    need(shutil.disk_usage(xs.parent).free>=5*1024**3,'LIGHT_PREFLIGHT_REQUIRES5GiB_FREE_NO_COPY_STARTED')
    xs.mkdir();restored=[];copied=0
    for n,row in enumerate(index['files']):
        name=row['path'];src=original/name;dest=xs/name
        need(dest.resolve().is_relative_to(xs),'SOURCE_COPY_ESCAPE')
        if row['type']=='directory':dest.mkdir(parents=True,exist_ok=True);continue
        dest.parent.mkdir(parents=True,exist_ok=True)
        if row['type']=='symlink':
            target=row['target'];actual=os.readlink(src) if src.is_symlink() else src.read_text(encoding='utf-8') if src.is_file() else None
            need(actual==target,'LIVE_SOURCE_LINK_MEMBER_CHANGED:'+name)
            need((dest.parent/target).resolve().is_relative_to(xs),'CANONICAL_LINK_ESCAPE')
            dest.symlink_to(target)
            if not src.is_symlink():restored.append(name)
        else:
            need(src.is_file() and not src.is_symlink() and sha(src)==row['sha256'],'LIVE_SOURCE_FILE_CHANGED:'+name)
            shutil.copyfile(src,dest);need(sha(dest)==row['sha256'],'COPIED_SOURCE_CHANGED:'+name);dest.chmod(int(row['mode'],8)&0o777)
            copied+=row['bytes']
        if n%200==0:
            pulse(a.pulse,'COPYING_CANONICAL_MEMBERS',copied_regular_bytes=copied,source_files_modified=False)
            need(shutil.disk_usage(xs).free>=5*1024**3,'LIGHT_PREFLIGHT_DISK_RESERVE')
    member_snapshot(xs,index)
    git(xs,'init','--template=');git(xs,'config','--local','core.filemode','true');git(xs,'config','--local','core.symlinks','true')
    regular=[r for r in index['files'] if r['type']=='file']
    names=['"'+(xs/r['path']).as_posix().replace('"','\\"')+'"\n' for r in regular]
    oids=git(xs,'hash-object','-w','--no-filters','--stdin-paths',data=''.join(names).encode()).decode().splitlines()
    need(len(oids)==len(regular),'SOURCE_OBJECT_COUNT_CHANGED');mapping=dict(zip((r['path'] for r in regular),oids));rows=[]
    for r in index['files']:
        if r['type']=='directory':continue
        if r['type']=='symlink':
            data=r['target'].encode();blob=b'blob '+str(len(data)).encode()+b'\0'+data;oid=hashlib.sha1(blob).hexdigest()
            dest=xs/'.git/objects'/oid[:2]/oid[2:];dest.parent.mkdir(exist_ok=True)
            if not dest.exists():dest.write_bytes(zlib.compress(blob))
        else:oid=mapping[r['path']]
        rows.append(('120000' if r['type']=='symlink' else r['mode'])+' '+oid+'\t'+r['path']+'\n')
    git(xs,'update-index','--index-info',data=''.join(rows).encode());tree=git(xs,'write-tree').decode().strip()
    env=dict(GIT_AUTHOR_NAME='VDOT scratch source replay',GIT_AUTHOR_EMAIL='scratch-source@invalid.local',GIT_COMMITTER_NAME='VDOT scratch source replay',
        GIT_COMMITTER_EMAIL='scratch-source@invalid.local',GIT_AUTHOR_DATE='2026-11-29T00:00:00Z',GIT_COMMITTER_DATE='2026-11-29T00:00:00Z')
    head=git(xs,'commit-tree',tree,env=env,data=b'Prepare canonical selected source as a new flat scratch Git context\n').decode().strip()
    git(xs,'update-ref','refs/heads/scratch-selected-source',head,'0'*40);git(xs,'symbolic-ref','HEAD','refs/heads/scratch-selected-source')
    record=dict(schema='vdot-r4-scratch-source-git/1',at_utc8=now(),xs_realpath=str(xs),HEAD=head,tree=tree,native_filesystem_eligible=True,
        member_index_sha256=sha(indexpath),canonical_archive_sha256=CANONICAL,canonical_archive_not_rehashed_on_VM=True,
        source_materialization='Exact canonical member hashes/modes/links copied from read-only selected live source; no old Git pointer touched',
        restored_canonical_symlink_types=len(restored),regular_source_bytes=copied,original_repository_pins=125,postimages=17,formal_source_C=None)
    record['checks']=source_context(xs,record,index,require_native=True);save(a.receipt,record)
    pulse(a.pulse,'LINUX_SOURCE_GIT_CONTEXT_READY',source_HEAD=head,difftest_resources=record['checks']['difftest_resource_files'],native_started=False)
    print(json.dumps(dict(status='LINUX_CANONICAL_MEMBER_SCRATCH_AND_GIT_PASS',HEAD=head,tree=tree,difftest_resources=record['checks']['difftest_resource_files'],native_builds=0),sort_keys=True))


if __name__=='__main__':
    try:main()
    except Exception as e:print(json.dumps(dict(status='HOLD_SOURCE_MEMBER_COPY',reason=str(e))));raise SystemExit(2)
