"""Explicit independent-machine scope; the default scheduled VM keeps its N8 gate."""
import hashlib,json,os,platform
from pathlib import Path
from repro_common import need,sha
from slot_contract import completion_gate,lock_contract

def machine_identity():return hashlib.sha256((platform.system()+'|'+platform.node()).encode()).hexdigest()

def apply_process_budget(scope,lease):
    if scope=='scheduled-vm':return
    cpus=lease.get('cpu_affinity')
    need(isinstance(cpus,list) and 0<len(cpus)<=2 and set(cpus)<=os.sched_getaffinity(0),'REVIEWER_OWNER_ONE_OR_TWO_CPUS_REQUIRED')
    os.sched_setaffinity(0,cpus)
    if os.nice(0)<10:os.nice(10-os.nice(0))

def gate(scope,lease,write_paths):
    need(lease.get('execution_scope','scheduled-vm')==scope,'LEASE_EXECUTION_SCOPE_MISMATCH')
    if scope=='scheduled-vm':return completion_gate(lease)
    need(scope=='independent-reviewer','UNKNOWN_EXECUTION_SCOPE')
    root=Path(lease['independent_work_root']).resolve(strict=True);row=lease.get('independent_authorization',{})
    need(row.get('path') and row.get('sha256'),'EXPLICIT_INDEPENDENT_AUTHORIZATION_REQUIRED')
    auth=Path(row['path']).resolve(strict=True)
    need(auth.is_relative_to(root) and auth.is_file() and sha(auth)==row['sha256'],'INDEPENDENT_AUTHORIZATION_CHANGED')
    data=json.loads(auth.read_bytes());s=root.stat()
    need(data.get('exclusive_independent_machine_authorized') is True,'EXCLUSIVE_INDEPENDENT_MACHINE_NOT_CONFIRMED')
    need(data.get('shared_or_scheduled_VM') is False,'SHARED_VM_REQUIRES_SCHEDULED_N8_SCOPE')
    need(data['machine_identity_sha256']==machine_identity(),'INDEPENDENT_MACHINE_IDENTITY_MISMATCH')
    need(Path(data['work_root']).resolve()==root and data['device']==s.st_dev and data['inode']==s.st_ino,'INDEPENDENT_ROOT_IDENTITY_MISMATCH')
    if os.name=='posix':need(data['uid']==os.getuid() and s.st_uid==os.getuid(),'INDEPENDENT_WORK_ROOT_NOT_OWNED')
    for path in write_paths:
        path=Path(path).resolve();need(path.is_relative_to(root) and path!=root,'INDEPENDENT_WRITES_MUST_STAY_IN_WORK_ROOT')
    paths=lock_contract(lease['serialization_locks']);lockroot=root/'.reviewer-locks'
    need(all(p.parent==lockroot for p in paths),'INDEPENDENT_LOCKS_MUST_BELONG_TO_WORK_ROOT')
    if os.name=='posix':need(all(p.stat().st_uid==os.getuid() for p in paths),'INDEPENDENT_LOCKS_NOT_OWNED')
    return dict(scope=scope,work_root=str(root),authorization_sha256=row['sha256'],historical_N8_required=False,
        own_existing_locks_only=True,shared_VM_scope_authorized=False)
