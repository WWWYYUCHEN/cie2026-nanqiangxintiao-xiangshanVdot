"""Read-only Maven lock mapping; do not copy cache, fetch, invoke Mill or acquire locks."""
import argparse,json
from pathlib import Path
from repro_common import ROOT,sha,save,need

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--maven-root',type=Path,action='append',required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args();need(not a.output.exists(),'NEW_CACHE_MAP_REQUIRED')
    rows=[];missing=[]
    for row in json.loads((ROOT/'locks/NATIVE-GET.json').read_bytes())['files']:
        if not row['path'].startswith('maven/'):continue
        found=None
        for root in a.maven_root:
            path=root/row['path'][6:]
            if path.is_file() and path.stat().st_size==row['bytes'] and sha(path)==row['sha256']:found=path;break
        if found:rows.append(dict(path=row['path'],source=str(found.resolve()),sha256=row['sha256'],bytes=row['bytes']))
        else:missing.append(row)
    save(a.output,dict(files=rows,missing=missing,complete=not missing,private_copy_deferred_until_owner_locks=True))
    print(json.dumps(dict(status='LOCKED_CACHE_MAP_READY' if not missing else 'BLOCKED_MISSING_LOCKED_INPUTS',verified=len(rows),missing=len(missing),native_jobs=0)))
    if missing:raise SystemExit(2)

if __name__=='__main__':main()
