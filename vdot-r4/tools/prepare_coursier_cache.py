"""Seed only locked Maven inputs, reusing existing matching files; optional explicit upstream GET."""
import argparse
import json
import os
from pathlib import Path
import shutil
import urllib.request
from repro_common import ROOT,need,sha,save,now


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--native-cache',type=Path,required=True)
    p.add_argument('--coursier-cache',type=Path,required=True)
    p.add_argument('--reuse-cache',type=Path,action='append',default=[])
    p.add_argument('--fetch-missing',action='store_true')
    a=p.parse_args();native=a.native_cache.resolve();target=a.coursier_cache.resolve()
    need(not target.exists() and not target.is_relative_to(ROOT),'NEW_OWNED_COURSIER_CACHE_REQUIRED')
    rows=[r for r in json.loads((ROOT/'locks/NATIVE-GET.json').read_bytes())['files'] if r['path'].startswith('maven/')]
    target.mkdir(parents=True);native.mkdir(parents=True,exist_ok=True)
    results=[];net=0
    for row in rows:
        rel=row['path'][6:];dest=native/row['path'];dest.parent.mkdir(parents=True,exist_ok=True)
        if not dest.exists():
            existing=next((root/host/rel for root in a.reuse_cache for host in ('https/repo.maven.apache.org/maven2','https/repo1.maven.org/maven2')
                if (root/host/rel).is_file() and sha(root/host/rel)==row['sha256']),None)
            if existing:
                try:os.link(existing,dest);method='HARDLINK_EXISTING_LOCKED'
                except OSError:shutil.copyfile(existing,dest);method='COPY_EXISTING_LOCKED'
            else:
                need(a.fetch_missing,'MISSING_LOCKED_INPUT_EXPLICIT_GET_REQUIRED:'+row['path'])
                temp=dest.with_name(dest.name+'.part');need(not temp.exists(),'PARTIAL_INPUT_EXISTS_INSPECT_BEFORE_RETRY')
                with urllib.request.urlopen(urllib.request.Request(row['url'],headers={'User-Agent':'VDOT-locked-build-inputs'}),timeout=30) as response,temp.open('xb') as f:
                    size=0
                    while b:=response.read(1048576):
                        size+=len(b);need(size<=row['bytes'],'UPSTREAM_SIZE_EXCEEDS_LOCK');f.write(b)
                need(temp.stat().st_size==row['bytes'] and sha(temp)==row['sha256'],'UPSTREAM_INPUT_MISMATCH')
                temp.rename(dest);method='LOCKED_UPSTREAM_GET';net+=1
        else:method='EXISTING_NATIVE_CACHE'
        need(dest.is_file() and dest.stat().st_size==row['bytes'] and sha(dest)==row['sha256'],'EXISTING_INPUT_MISMATCH:'+row['path'])
        cs=target/'https/repo.maven.apache.org/maven2'/rel;cs.parent.mkdir(parents=True,exist_ok=True)
        try:os.link(dest,cs);seed='HARDLINK'
        except OSError:shutil.copyfile(dest,cs);seed='COPY'
        results.append(dict(path=row['path'],bytes=row['bytes'],sha256=row['sha256'],acquisition=method,seed=seed))
    receipt=dict(schema='vdot-r4-owned-coursier-cache-seed/1',at_utc8=now(),status='LOCKED_MAVEN_INPUTS_SEEDED',files=results,
        network_GETs=net,tool_archives_required=False,installed_tools_rebuilt=False,global_user_cache_modified=False,
        full_Linux_bootstrap_qualified=False)
    save(target/'CACHE-SEED.json',receipt)
    print(json.dumps(dict(status=receipt['status'],files=len(results),network_GETs=net,optional_tool_archives_required=False,builds=0),sort_keys=True))


if __name__=='__main__':
    try:main()
    except Exception as e:print(json.dumps(dict(status='HOLD',reason=str(e))));raise SystemExit(2)
