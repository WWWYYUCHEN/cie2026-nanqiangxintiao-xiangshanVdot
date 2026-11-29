"""Host intake of a scheduled native product archive; read bytes only, never execute a member."""
import argparse,hashlib,json,tarfile
from pathlib import Path,PurePosixPath
from repro_common import need,sha,save,now

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('archive','archive-receipt','members','output'):p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args();need(not a.output.exists(),'NEW_HOST_INTAKE_RECEIPT_REQUIRED')
    receipt=json.loads(a.archive_receipt.read_bytes());rows=json.loads(a.members.read_bytes())
    need(a.archive.stat().st_size==receipt['bytes'] and sha(a.archive)==receipt['sha256'],'EXPORTED_ARCHIVE_BYTES_CHANGED')
    need(sha(a.members)==receipt['members_sha256'],'EXPORTED_MEMBER_LEDGER_CHANGED')
    expected={r['path']:r for r in rows};need(len(expected)==len(rows),'DUPLICATE_LEDGER_MEMBER');seen=set()
    with tarfile.open(a.archive,'r|gz') as t:
        for m in t:
            n=PurePosixPath(m.name);need(m.isfile() and not n.is_absolute() and '..' not in n.parts and m.name in expected and m.name not in seen,'UNSAFE_OR_UNEXPECTED_ARCHIVE_MEMBER')
            seen.add(m.name);h=hashlib.sha256()
            with t.extractfile(m) as f:
                for b in iter(lambda:f.read(1048576),b''):h.update(b)
            need(m.size==expected[m.name]['bytes'] and h.hexdigest()==expected[m.name]['sha256'],'EXPORTED_MEMBER_CHANGED:'+m.name)
    need(seen==set(expected),'EXPORTED_MEMBER_MISSING')
    result=dict(at_utc8=now(),status='HOST_EXPORTED_ARCHIVE_AND_EVERY_MEMBER_VERIFIED',archive_sha256=receipt['sha256'],archive_bytes=receipt['bytes'],
        members_sha256=receipt['members_sha256'],files=len(rows),native_members_executed=False,automatic_cleanup=False,source_outputs_may_be_released_only_by_owner=True)
    save(a.output,result);print(json.dumps(result))

if __name__=='__main__':
    try:main()
    except Exception as e:print(json.dumps(dict(status='HOST_INTAKE_HOLD',reason=str(e))));raise SystemExit(2)
