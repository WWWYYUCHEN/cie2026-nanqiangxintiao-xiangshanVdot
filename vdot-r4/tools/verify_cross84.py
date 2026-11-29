"""Verify the published cross-slice RAM/14CSR projection. Never execute guest code."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import struct

CSRS = ('completed_case', 'post_vstart', 'post_vl', 'post_vtype', 'post_vcsr', 'mcause', 'mepc',
        'mtval', 'mstatus', 'trap_vstart', 'pre_vl', 'pre_vtype', 'pre_vcsr', 'pre_vstart')
EMU = {'A': '725f58b1c30605e1859be97a335dc928ad67f396fe6e341be79517afc0ec50db',
       'B': '0ae07f076e9c803adba6c492f4179d3c0af7f86f0e932be50d876a633d9ea29f'}
REF = '8fbe0316531428e1457e4d80f5270d3cfcdec63dedfb42c933fb9038ca746191'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--packet', type=Path, required=True)
    root = p.parse_args().packet.resolve()
    manifest = json.loads((root / 'PACKAGE-MANIFEST.json').read_bytes())
    for name, row in manifest['files'].items():
        path = root / name
        assert path.resolve().is_relative_to(root) and path.is_file()
        raw = path.read_bytes()
        assert len(raw) == row['bytes'] and hashlib.sha256(raw).hexdigest() == row['sha256']
    evidence = json.loads((root / 'CROSS84.json').read_bytes())
    runs = {(x['role'], x['fixture']): x for x in evidence['runs']}
    assert len(runs) == 14
    signature = {}
    for key, item in runs.items():
        assert item['emu_sha256'] == EMU[key[0]] and item['reference_sha256'] == REF and item['actual_reference_loaded']
        raw = (root / item['raw_path']).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == item['raw_sha256'] and len(raw) == 3328
        signature[key] = raw
    counts = {'A': 0, 'B': 0}
    whole_changed = {'A': 0, 'B': 0}
    case_rows = {}
    observed = set()
    with (root / 'PER-CASE.public.tsv').open(encoding='utf-8', newline='') as stream:
        for row in csv.DictReader(stream, delimiter='\t'):
            role = row['configuration']
            key = (role, row['fixture'])
            offset = int(row['raw_offset'])
            case = int(row['case_id'])
            assert offset == case * 256 and (key, case) not in observed
            observed.add((key, case))
            case_rows[(key, case)] = row
            raw = signature[key]
            assert row['raw_sha256'] == runs[key]['raw_sha256'] and row['raw_path'] == runs[key]['raw_path']
            expected = bytes.fromhex(row['expected_vd'])
            actual = raw[offset:offset+len(expected)]
            assert actual == expected == bytes.fromhex(row['actual_vd'])
            values = struct.unpack_from('<14Q', raw, offset+128)
            assert all(value == int(row[name], 16) for name, value in zip(CSRS, values, strict=True))
            assert row['expectation'] == 'legal' and row['predicate'] == 'PASS_ARCHITECTURAL_RAM_CSR14'
            counts[role] += 1
            whole_changed[role] += actual != bytes.fromhex(row['old_vd'])
    arithmetic_changed = set()
    active_cases = set()
    physical_bases = {}
    fields_checked = 0
    with (root / 'ACTUAL-ARITHMETIC-FIELDS.tsv').open(encoding='utf-8', newline='') as stream:
        for row in csv.DictReader(stream, delimiter='\t'):
            key = (row['configuration'], row['fixture'])
            case = int(row['case_id']); group = int(row['group'])
            position = int(row['raw_offset']); low = int(row['bit_low']); high = int(row['bit_high'])
            assert 0 <= low <= high < 128 and low % 8 == 0 and (high-low+1) % 8 == 0
            relative = position-case*256
            assert relative >= 0 and relative % 16 == low//8
            base_register = int(row['destination_register'])-relative//16
            assert physical_bases.setdefault((key,case),base_register) == base_register
            assert row['raw_sha256'] == runs[key]['raw_sha256']
            mask = (1 << (high-low+1)) - 1
            width = (high-low+1)//8
            old_vector = bytes.fromhex(case_rows[(key,case)]['old_vd'])
            assert relative+width <= len(old_vector)
            actual_field = int.from_bytes(signature[key][position:position+width], 'little') & mask
            old_field = int.from_bytes(old_vector[relative:relative+width],'little') & mask
            assert actual_field == int(row['actual_field'],16) and old_field == int(row['old_field'],16)
            active = row['active_by_frozen_input'] == 'True'
            differs = active and actual_field != old_field
            assert differs == (row['arithmetic_changed'] == 'True')
            if active: active_cases.add((key,case))
            if differs: arithmetic_changed.add((key,case))
            fields_checked += 1
    changed = {role:sum(key[0] == role for key,case in arithmetic_changed) for role in ('A','B')}
    zero = {role:sum(key[0] == role for key,case in active_cases-arithmetic_changed) for role in ('A','B')}
    assert counts == {'A':84,'B':84} and changed == {'A':74,'B':74} and zero == {'A':10,'B':10}
    print(json.dumps(dict(status='CROSS84_EACH_RAW_VD_AND1176_CSR_FIELDS_PASS', rows=counts, changed=changed,
        independently_checked_arithmetic_fields=fields_checked, whole_destination_changed=whole_changed,
        active_zero_delta_each=10, physical_events_credited=False, final_acceptance=False, new_native_runs=0), sort_keys=True))


if __name__ == '__main__':
    main()
