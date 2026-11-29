"""Prepare a fresh reviewer-owned root and private lock pair; grants no native execution."""
import argparse,json,os
from pathlib import Path
from repro_common import need,save,now
from reviewer_scope import machine_identity

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--work',type=Path,required=True)
    p.add_argument('--prepare',action='store_true');a=p.parse_args();root=a.work.resolve()
    need(not root.exists(),'FRESH_INDEPENDENT_ROOT_REQUIRED')
    if not a.prepare:print(json.dumps(dict(status='REVIEWER_ROOT_PLAN_ONLY',work=str(root),native_jobs=0,locks_created=False)));return
    root.mkdir(parents=True);locks=root/'.reviewer-locks';locks.mkdir();rows=[]
    for role in ('build','core'):
        path=locks/(role+'.lock');path.open('xb').close();s=path.stat();rows.append(dict(role=role,path=str(path),device=s.st_dev,inode=s.st_ino))
    s=root.stat();auth=root/'INDEPENDENT-AUTHORIZATION.private.json'
    save(auth,dict(schema='vdot-independent-reviewer-authorization/1',at_utc8=now(),work_root=str(root),device=s.st_dev,inode=s.st_ino,
        uid=os.getuid() if os.name=='posix' else None,machine_identity_sha256=machine_identity(),
        exclusive_independent_machine_authorized=False,shared_or_scheduled_VM=None,
        notes='Owner explicitly authorizes only an exclusive independent review machine; shared VM uses scheduled-vm and N8. Bind exact edited file SHA in lease.'))
    save(root/'PRIVATE-LOCKS.json',rows)
    save(root/'RESOURCE-POLICY.json',dict(min_free_bytes=2*1024**3,min_MemAvailable_bytes=2*1024**3,max_new_output_bytes=4*1024**3,
        stage_wall_seconds=7200,sample_seconds=5,lock_poll_seconds=5))
    print(json.dumps(dict(status='FRESH_PRIVATE_REVIEWER_ROOT_PREPARED_NO_AUTHORIZATION',work=str(root),locks=rows,native_jobs=0)))

if __name__=='__main__':main()
