"""Restore the eleven byte-identical A/B generated helpers into a NEW output root."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--output',type=Path,required=True)
a=p.parse_args()
target=a.output.resolve()
assert not target.exists() and target.parent.is_dir() and not target.is_relative_to(ROOT),'Use a new external output root'
provenance=json.loads((ROOT/'runtime-inputs/COMMON-HELPER-PROVENANCE.json').read_bytes())
assert provenance['actual_A_B_all_11_byte_identical']
for member in provenance['files']:
    source=ROOT/'runtime-inputs/common'/member['path']
    assert hashlib.sha256(source.read_bytes()).hexdigest()==member['sha256']
target.mkdir()
for member in provenance['files']:
    destination=target/member['path'];destination.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(ROOT/'runtime-inputs/common'/member['path'],destination)
print(json.dumps(dict(status='ELEVEN_EXACT_COMMON_HELPERS_RESTORED',files=11,
    source_builds_started=0,binary_programs_executed=0,A_B_provenance_bound=True),sort_keys=True))
