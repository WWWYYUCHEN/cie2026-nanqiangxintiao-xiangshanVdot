"""Prepare a NEW scratch-only flat source Git context from the pinned canonical archive."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import tarfile
import zlib
from repro_common import ROOT,CANONICAL,need,sha,save,git,member_snapshot,source_context,now


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archive',type=Path,required=True)
    p.add_argument('--xs',type=Path,required=True)
    p.add_argument('--receipt',type=Path,required=True)
    p.add_argument('--execute',action='store_true')
    p.add_argument('--host-index-control',action='store_true',help='Windows-only representation control; never eligible for native execution')
    a=p.parse_args();archive=a.archive.resolve();xs=a.xs.resolve();receipt=a.receipt.resolve()
    need(sha(archive)==CANONICAL,'CANONICAL_ARCHIVE_HASH_MISMATCH')
    index_path=ROOT/'locks/SELECTED-SOURCE-MEMBERS.json';index=json.loads(index_path.read_bytes())
    pins=index['original125_pins'];postimages=index['postimages']
    need(len(pins)==125 and len(postimages)==17,'SOURCE_PINS_OR_POSTIMAGES_CHANGED')
    owner=ROOT.parent if ROOT.name=='vdot-r4' else ROOT
    need(not xs.exists() and not xs.is_relative_to(owner),'NEW_EXTERNAL_XS_ROOT_REQUIRED')
    need(not receipt.exists() and not receipt.is_relative_to(xs),'NEW_EXTERNAL_RECEIPT_REQUIRED')
    report=dict(schema='vdot-r4-scratch-source-git/1',start_utc8=now(),canonical_archive_sha256=CANONICAL,
        member_index_sha256=sha(index_path),original_repository_placements=125,selected_postimages=17,
        strategy='FLAT_SOURCE_COMMIT_WITH_ORIGINAL_125_PINS_AND_17_POSTIMAGES_RETAINED',
        native_filesystem_eligible=False,formal_source_C=None,
        boundaries=['New flat Git metadata; not historical empty HEAD byte equivalence',
            'Original .gitmodules bytes remain; flat index has no gitlinks. submodule status is empty and original125 pins remain separately locked.',
            'difftest resources enumerate every canonical leaf under difftest; this exact flat list is recorded, not silently called historical nested Git enumeration.'])
    if not a.execute:
        print(json.dumps(dict(report,status='PLAN_NO_SOURCE_OR_GIT_WRITES',files=sum(r['type']!='directory' for r in index['files'])),sort_keys=True));return
    host_control=a.host_index_control
    need(platform.system()=='Linux' or (os.name=='nt' and host_control),'LINUX_OR_EXPLICIT_WINDOWS_INDEX_CONTROL_REQUIRED')
    need(not(host_control and platform.system()=='Linux'),'WINDOWS_INDEX_CONTROL_ONLY')
    expected={r['path']:r for r in index['files']};seen=set();xs.mkdir(parents=True)
    with tarfile.open(archive,'r|gz') as source:
        for m in source:
            name=m.name.rstrip('/');path=PurePosixPath(name)
            need(not path.is_absolute() and '..' not in path.parts and '.git' not in path.parts,'UNSAFE_OR_GIT_CONTROL_MEMBER')
            need(name in expected and name not in seen,'UNEXPECTED_OR_DUPLICATE_SOURCE_MEMBER:'+name);seen.add(name)
            row=expected[name];dest=xs/name
            need(dest.resolve().is_relative_to(xs),'SOURCE_PATH_ESCAPE')
            if m.isdir():
                need(row['type']=='directory','SOURCE_MEMBER_TYPE_CHANGED');dest.mkdir(parents=True,exist_ok=True)
            elif m.isfile():
                need(row['type']=='file','SOURCE_MEMBER_TYPE_CHANGED');dest.parent.mkdir(parents=True,exist_ok=True)
                h=hashlib.sha256()
                with source.extractfile(m) as f,dest.open('xb') as out:
                    for b in iter(lambda:f.read(1048576),b''):h.update(b);out.write(b)
                need(h.hexdigest()==row['sha256'] and m.size==row['bytes'],'SOURCE_MEMBER_HASH_CHANGED:'+name)
                if not host_control:dest.chmod(int(row['mode'],8)&0o777)
            else:
                need(m.issym() and row['type']=='symlink','SOURCE_MEMBER_TYPE_CHANGED')
                target=row.get('link_target',row.get('target'));need(m.linkname==target,'SOURCE_LINK_TARGET_CHANGED')
                need(not PurePosixPath(target).is_absolute() and (dest.parent/target).resolve().is_relative_to(xs),'SOURCE_LINK_ESCAPE')
                dest.parent.mkdir(parents=True,exist_ok=True)
                if host_control:dest.write_text(target,encoding='utf-8',newline='')
                else:dest.symlink_to(target)
    need(seen==set(expected),'SOURCE_MEMBERS_MISSING')
    member_snapshot(xs,index,windows_links=host_control)
    git(xs,'init','--template=')
    git(xs,'config','--local','core.filemode','false' if host_control else 'true')
    git(xs,'config','--local','core.symlinks','false' if host_control else 'true')
    regular=[r for r in index['files'] if r['type']=='file']
    names=[]
    for row in regular:
        s=(xs/row['path']).as_posix();need('\n' not in s and '\r' not in s,'UNSUPPORTED_GIT_INPUT_PATH')
        names.append('"'+s.replace('\\','\\\\').replace('"','\\"')+'"\n')
    oids=git(xs,'hash-object','-w','--no-filters','--stdin-paths',data=''.join(names).encode()).decode().splitlines()
    need(len(oids)==len(regular),'GIT_OBJECT_COUNT_MISMATCH')
    file_oids={r['path']:oid for r,oid in zip(regular,oids)}
    rows=[]
    for row in index['files']:
        if row['type']=='directory':continue
        need('\n' not in row['path'] and '\t' not in row['path'],'UNSUPPORTED_GIT_INDEX_PATH')
        if row['type']=='symlink':
            data=row.get('link_target',row.get('target')).encode();blob=b'blob '+str(len(data)).encode()+b'\0'+data
            oid=hashlib.sha1(blob).hexdigest();obj=xs/'.git/objects'/oid[:2]/oid[2:]
            obj.parent.mkdir(exist_ok=True)
            if not obj.exists():obj.write_bytes(zlib.compress(blob))
        else:oid=file_oids[row['path']]
        mode='120000' if row['type']=='symlink' else row['mode']
        rows.append(mode+' '+oid+'\t'+row['path']+'\n')
    git(xs,'update-index','--index-info',data=''.join(rows).encode())
    tree=git(xs,'write-tree').decode().strip()
    stamp=dict(GIT_AUTHOR_NAME='VDOT scratch source replay',GIT_AUTHOR_EMAIL='scratch-source@invalid.local',
        GIT_COMMITTER_NAME='VDOT scratch source replay',GIT_COMMITTER_EMAIL='scratch-source@invalid.local',
        GIT_AUTHOR_DATE='2026-11-29T00:00:00Z',GIT_COMMITTER_DATE='2026-11-29T00:00:00Z')
    head=git(xs,'-c','commit.gpgsign=false','commit-tree',tree,data=b'Prepare canonical selected source as a new flat scratch Git context\n',env=stamp).decode().strip()
    git(xs,'update-ref','refs/heads/scratch-selected-source',head,'0'*40);git(xs,'symbolic-ref','HEAD','refs/heads/scratch-selected-source')
    report.update(xs_realpath=str(xs),HEAD=head,tree=tree,native_filesystem_eligible=not host_control,
        windows_symlink_index_representation=host_control,end_utc8=now())
    report['checks']=source_context(xs,report,index)
    report['difftest_expected_resource_list']=[r['path'][9:] for r in index['files'] if r['type']!='directory' and r['path'].startswith('difftest/')]
    report.update(status='SCRATCH_SOURCE_GIT_PREPARED',source_bytes_unchanged=True,production_Git_touched=False)
    save(receipt,report)
    print(json.dumps(dict(status=report['status'],HEAD=head,tree=tree,native_filesystem_eligible=not host_control,
        difftest_files=report['checks']['difftest_resource_files'],original_repository_pins=125,postimages=17,formal_source_C=None),sort_keys=True))


if __name__=='__main__':
    try:main()
    except Exception as e:print(json.dumps(dict(status='HOLD',reason=str(e))));raise SystemExit(2)
