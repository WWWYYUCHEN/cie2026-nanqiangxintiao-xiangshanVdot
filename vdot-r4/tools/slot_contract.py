"""Two existing owner locks, ordered build->core. Never create/truncate a lock or control other jobs."""
import datetime as dt,json,os,stat,time
from pathlib import Path
from repro_common import need,save,now


def lock_contract(rows):
    need(len(rows)==2 and [r['role'] for r in rows]==['build','core'],'EXACT_BUILD_THEN_CORE_LOCK_PAIR_REQUIRED')
    paths=[Path(r['path']).resolve(strict=True) for r in rows]
    need(paths[0]!=paths[1],'DISTINCT_EXISTING_LOCKS_REQUIRED')
    for p,row in zip(paths,rows):
        s=p.stat();need(stat.S_ISREG(s.st_mode),'REGULAR_EXISTING_LOCK_FILE_REQUIRED')
        need(s.st_dev==row['device'] and s.st_ino==row['inode'],'OWNER_LOCK_INODE_CHANGED')
    return paths


def pulse(path,state,**extra):
    import shutil
    root=Path(path).parent;free=shutil.disk_usage(root).free
    previous=json.loads(Path(path).read_bytes()) if Path(path).is_file() else {}
    data=dict(at_utc8=now(),pid=os.getpid(),state=state,free_bytes=free,native_started=previous.get('native_started',False))
    data.update(extra)
    temp=Path(path).with_name(Path(path).name+'.tmp');save(temp,data);temp.replace(path)


def completion_gate(lease):
    """Check the main-owned N8 release permit before opening either production lock."""
    from repro_common import sha
    row=lease.get('n8_completion',{})
    need(row.get('path') and row.get('sha256'),'MAIN_N8_COMPLETION_PERMIT_REQUIRED_BEFORE_LOCKS')
    path=Path(row['path']);need(path.is_file() and sha(path)==row['sha256'],'N8_COMPLETION_PERMIT_BYTES_CHANGED')
    receipt=json.loads(path.read_bytes())
    need(receipt.get('task')=='N8' and receipt.get('status')=='COMPLETED' and receipt.get('authorized_next')=='native-ab',
        'MAIN_N8_NATIVE_AB_RELEASE_NOT_GRANTED')
    need(isinstance(receipt.get('expected'),int) and receipt['expected']>0 and receipt.get('completed')==receipt['expected'],
        'N8_RECORDS_INCOMPLETE')
    need(receipt.get('freeze_queue_id') and receipt['freeze_queue_id']==lease.get('freeze_queue_id'),'N8_FREEZE_QUEUE_ID_MISMATCH')
    need(receipt.get('evidence_manifest_sha256') and len(receipt['evidence_manifest_sha256'])==64,'N8_FROZEN_EVIDENCE_HASH_REQUIRED')
    return dict(path=str(path),sha256=row['sha256'],main_owned_attestation=True,independent_timing_acceptance_claimed=False)


class OwnerLocks:
    def __init__(self,rows,evidence,expiry,policy):
        self.rows=rows;self.paths=lock_contract(rows);self.evidence=Path(evidence);self.expiry=expiry;self.policy=policy;self.handles=[]
    def acquire(self):
        import fcntl,shutil
        try:
            for n,(path,row) in enumerate(zip(self.paths,self.rows)):
                handle=path.open('rb');self.handles.append(handle)
                s=os.fstat(handle.fileno());need((s.st_dev,s.st_ino)==(row['device'],row['inode']),'LOCK_REPLACED_BEFORE_OPEN')
                while True:
                    need(dt.datetime.now(dt.timezone.utc)<self.expiry,'OWNER_SLOT_EXPIRED_IN_QUEUE')
                    need(shutil.disk_usage(self.evidence).free>=self.policy['min_free_bytes'],'DISK_RESERVE_IN_QUEUE')
                    pulse(self.evidence/'PULSE.json','WAITING_EXISTING_LOCK',waiting_role=row['role'],held_locks=n,lock_files_created=False)
                    try:fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB);break
                    except BlockingIOError:time.sleep(self.policy.get('lock_poll_seconds',5))
                current=path.stat();need((current.st_dev,current.st_ino)==(row['device'],row['inode']),'LOCK_PATH_REPLACED_IN_QUEUE')
            pulse(self.evidence/'PULSE.json','BOTH_EXISTING_LOCKS_HELD',held_locks=2,lock_files_created=False)
        except BaseException:
            self.release();raise
    def __enter__(self):self.acquire();return self
    def __exit__(self,kind,value,trace):
        self.release()
        save(self.evidence/'QUEUE-EXIT.json',dict(at_utc8=now(),status='FAILED_PRESERVED' if kind else 'OWNER_LOCKS_RELEASED',
            error=str(value) if value else None,lock_files_created=False,old_jobs_touched=False))
        pulse(self.evidence/'PULSE.json','FAILED_PRESERVED' if kind else 'FINISHED_LOCKS_RELEASED',held_locks=0)
        return False
    def release(self):
        import fcntl
        for handle in reversed(self.handles):
            try:fcntl.flock(handle,fcntl.LOCK_UN)
            finally:handle.close()
        self.handles=[]


def tool_input_identity(tools):
    import hashlib
    obj=dict(tools={k:{field:r[field] for field in ('path','realpath','sha256')} for k,r in tools['tools'].items()},
        mill={k:tools['mill'][k] for k in ('path','sha256')},verilator_root=tools['verilator_root'],
        verilated_mk={k:tools['verilated_mk'][k] for k in ('path','sha256')})
    return hashlib.sha256(json.dumps(obj,sort_keys=True).encode()).hexdigest()
