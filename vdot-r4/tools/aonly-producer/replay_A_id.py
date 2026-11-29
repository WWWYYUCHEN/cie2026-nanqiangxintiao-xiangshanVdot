#!/usr/bin/env python3
"""Locate and recompute one original A ID from the same public index and ZIP."""
import argparse,json,sys
from pathlib import Path
from A_common import *
from export_A_materials import Replayer

sys.dont_write_bytecode=True

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--originals-A',type=Path,required=True);p.add_argument('--originals-A-sha256',required=True)
    p.add_argument('--timing',type=Path);p.add_argument('--id',required=True);a=p.parse_args()
    r=Replayer(a.originals_A,a.originals_A_sha256,a.timing);v=r.ID(a.id)
    rows=v.pop('rows');v.update(schema='vdot-A-one-ID-original-replay-v1',status='REAL_A_ORIGINAL_SAMPLES_RECOMPUTED_NOT_FORMAL' if v['numeric_ready'] else 'HOLD_NO_OWNER_ADOPTED_LENGTH',
        samples=[dict(role=x['role'],candidate=x['candidate'],N=x['N'],phase=x['phase'],seed=x['seed'],sample_index=x['sample_index'],cycles=x['cycles'],
            actual_instret=x['retired'],setup_count=x['setup_entries'],identity=x['identity'],receipt_original_sha256=x['receipt']['sha256'],
            raw_sha256=x['raw_sha256'],raw_member=x['raw_member'],raw_offset=x['record_offset'],ELF_member=x['ELF_member'],ELF_original_sha256=x['ELF_sha256']) for x in rows],
        timing_sha256=r.index['timing']['sha256'],owner_original_sha256=r.index['owner_sha256'],independent_original_sha256=r.index['independent_sha256'],
        formal33=False,new_DUT_runs=0,VM_operations=0)
    print(json.dumps(v,ensure_ascii=False,indent=2));return 0 if v['numeric_ready'] else 3

if __name__=='__main__':
    try:raise SystemExit(main())
    except (ValueError,KeyError,OSError,TypeError) as e:
        print(json.dumps(dict(status='A_ID_REPLAY_REJECTED',reason=str(e),formal33=False)),file=sys.stderr);raise SystemExit(2)
