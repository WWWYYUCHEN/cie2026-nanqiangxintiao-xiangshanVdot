"""Verify archived NEMU representative RAM with the original scalar/CSR rules. No native execution."""
import argparse
import ast
from collections import Counter
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import struct


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--packet', type=Path, required=True)
    args = parser.parse_args()
    root = args.packet.resolve()
    manifest = json.loads((root/'MANIFEST.json').read_bytes())
    for name, row in manifest.items():
        p = root/name
        assert p.resolve().is_relative_to(root) and p.is_file() and not p.is_symlink()
        assert p.stat().st_size == row['bytes'] and sha(p) == row['sha256'], name
    assert {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()} == set(manifest)|{'MANIFEST.json'}
    proof = json.loads((root/'PROOF.json').read_bytes())
    scalar = load('nemu_proof_standard_scalar', root/'standard_scalar.py')
    rows = []
    counts = Counter()
    csr_fields = 0
    tval_signatures = []
    csr_names = ('completed_case', 'post_vstart', 'post_vl', 'post_vtype', 'post_vcsr',
                 'mcause', 'mepc', 'mtval', 'mstatus', 'trap_vstart', 'pre_vl', 'pre_vtype', 'pre_vcsr', 'pre_vstart')
    for run in proof['runs']:
        generation, engine, label = run['generation'], run['engine'], run['fixture']
        assert run['binary_sha256'] == proof['products'][generation][engine]
        raw = (root/run['raw']).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == run['raw_sha256']
        fixture = root/'fixtures'/label
        if label == 'tval18-setup02':
            cases = json.loads((fixture/'cases.json').read_bytes())
            assert len(cases) == 18
            for case in cases:
                values = struct.unpack_from('<8Q', raw, case['record_offset'])
                assert values[:4] == (case['id'], 2, int(case['pc'], 16), case['word'])
                assert values[4]&0x600 == 0
                assert values[5:] == (case['word'], int(case['pc'], 16), case['id'])
                rows.append(dict(generation=generation, engine=engine, fixture=label,
                    case=case['name'], case_id=case['id'], mtval=hex(values[3]), mcause=2))
            tval_signatures.append(run['raw_sha256'])
        else:
            with (fixture/'cases.tsv').open(encoding='ascii', newline='') as f:
                cases = list(csv.DictReader(f, delimiter='\t'))
            if label != 'standard240':
                oracle = load('nemu_proof_oracle_'+label, fixture/'oracle.py')
                oracle.check_table(fixture/'cases.tsv')
                # Execute only the two original pure checking functions. The native capture entry is never imported.
                source = ast.parse((fixture/'verify_signature.py').read_text())
                functions = [n for n in source.body if isinstance(n, ast.FunctionDef) and n.name in ('match_bytes', 'compare_csrs')]
                assert len(functions) == 2
                checks = dict(CSR_FIELDS=csr_names, U64_MAX=(1<<64)-1)
                exec(compile(ast.Module(body=functions, type_ignores=[]), '<original-pure-CSR-checks>', 'exec'), checks)
                symbols = {}
                for line in (fixture/'image.nm').read_text(encoding='ascii').splitlines():
                    parts = line.split()
                    if len(parts) == 3:
                        symbols[parts[2]] = int(parts[0], 16)
            for case in cases:
                offset = int(case['id'])*256
                width = len(bytes.fromhex(case['expected_vd']))
                value = raw[offset:offset+width]
                csr = struct.unpack_from('<14Q', raw, offset+128)
                if label == 'standard240':
                    expected = scalar.calc(scalar.OPS[case['operation']][2], int(case['a_bits']), int(case['b_bits']),
                        int(case['destination_eew']), int(case['vl']), None if case['mask']=='unmasked' else int(case['mask'], 0),
                        bytes.fromhex(case['left']), bytes.fromhex(case['right']), bytes.fromhex(case['old_vd']))
                    assert expected.hex() == case['expected_vd'] and value == expected
                    assert csr == (int(case['id']), 0, int(case['vl']), int(case['vtype'], 0), 5, *([0]*9))
                else:
                    assert checks['match_bytes'](case, value)
                    checks['compare_csrs'](case, dict(zip(csr_names, csr)), symbols)
                rows.append(dict(generation=generation, engine=engine, fixture=label, case_id=case['id'],
                    config_id=case.get('configuration_id'), case=case['case'], actual_vd=value.hex(), CSR14=list(csr)))
                csr_fields += 14
        counts[generation] += len(cases)
        assert len(cases) == run['cases']
    assert rows == json.loads((root/'PER-CASE.json').read_bytes())
    assert counts == {'new':2426, 'historical':36} and csr_fields == 33460
    assert len(tval_signatures)==4 and len(set(tval_signatures))==1
    print(json.dumps(dict(status='ARCHIVED_NEMU_2462_RECORDS_AND_ORIGINAL_ORACLES_PASS',
        new_rows=2426, historical_rows=36, CSR14_fields=33460, tval_u64_fields_per_record=8,
        runs=len(proof['runs']), production_ref_sha256=proof['products']['historical']['ref'],
        new_ref_sha256=proof['products']['new']['ref'], new_native_runs=0, new_core_runs=0,
        original_process_receipts_verified_in_host_intake=True,
        note='This portable packet rechecks RAM, scalar/CSR rules and identities; full process/build originals remain separately hash-bound.'), sort_keys=True))


if __name__ == '__main__':
    main()
