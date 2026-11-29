#!/usr/bin/env python3
"""Replay the signed arithmetic image on a newly built XiangShan A or B emu."""

import argparse
import csv
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import stat
import sys
from types import SimpleNamespace

from check_common_reference import check as check_reference
from repro_common import ROOT, now, need, sha


PACKET_MANIFEST = 'dbf810bb72260dc876e2e45163c67c27ac06e8b575d7c4839672ca3ad7f7cd9d'
IMAGE = 'r3full-0822-arithmetic'
BUILD_OK = 'NEW_SOURCE_SINGLE_ROLE_BUILD_COMPLETED_RUNTIME_NOT_QUALIFIED'


def read_json(path):
    return json.loads(path.read_bytes())


def write_json(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2, sort_keys=True)
        stream.write('\n')


def load_packet(packet):
    """Authenticate the runner and every fixture before importing any packet code."""
    manifest = packet / 'MANIFEST.sha256'
    need(sha(manifest) == PACKET_MANIFEST, 'wrong signed verification packet')
    for row in manifest.read_text(encoding='utf-8').splitlines():
        digest, name = row.split('  ', 1)
        member = packet / name
        need(member.is_file() and member.resolve() == member and member.is_relative_to(packet),
             f'missing or redirected packet member: {name}')
        need(sha(member) == digest, f'changed packet member: {name}')
    spec = importlib.util.spec_from_file_location('signed_replay', packet / 'replay_id.py')
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    inputs = runner.verify()
    engine_path = packet / 'engine/campaign.py'
    spec = importlib.util.spec_from_file_location('signed_campaign', engine_path)
    engine = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(engine)
    descriptor = next(item for item in inputs['fixtures'] if item['label'] == IMAGE)
    need(descriptor['cases'] == 828 and not descriptor['negative_control'], 'wrong arithmetic image')
    return engine, inputs, descriptor


def stage_exit(receipt, stage):
    row = read_json(receipt)
    need(row['stage'] == stage and row['exit'] == 0 and row['state'] == 'SUCCEEDED',
         f'{stage} did not complete successfully')


def qualify_products(args):
    receipt = args.evidence / 'RESULT.json'
    products = args.evidence / 'PRODUCTS.json'
    result, product = read_json(receipt), read_json(products)
    need(result['schema'] == 'vdot-r4-single-role-build-receipt/2'
         and result['status'] == BUILD_OK and result['native_build_executed'] is True,
         'successful native build receipt required')
    need(result['role'] == product['role'] == args.role, 'build role mismatch')
    profile_path = ROOT / 'locks/BUILD-PROFILE.json'
    profile = read_json(profile_path)
    fingerprint = hashlib.sha256(json.dumps(result['profile'], sort_keys=True).encode()).hexdigest()
    need(result['profile']['profile_sha256'] == sha(profile_path)
         and fingerprint == result['effective_profile_sha256'] == product['effective_profile_sha256'],
         'build profile mismatch')
    need(result['source']['HEAD'] == result['profile']['source_HEAD']
         and result['source']['tree'] == result['profile']['source_tree']
         and result['source']['dirty'] is False, 'clean source provenance required')
    commands = dict(result['stages'])
    need(f"CONFIG={profile['roles'][args.role]}" in commands['elaboration'],
         'role differs from the actual elaboration command')
    stage_build_dirs = [[arg for arg in commands[name] if arg.startswith('BUILD_DIR=')]
                        for name in ('elaboration', 'compile')]
    need(len(stage_build_dirs[0]) == 1 and stage_build_dirs[0] == stage_build_dirs[1],
         'elaboration and compile build directories differ')
    source_after = read_json(args.evidence / 'source-final.json')
    sources = read_json(ROOT / 'locks/SELECTED-SOURCE-MEMBERS.json')['files']
    signed_members = {}
    for row in sources:
        if row['type'] == 'file':
            signed_members[row['path']] = {key: row[key] for key in ('type', 'sha256', 'bytes')}
        elif row['type'] == 'symlink':
            signed_members[row['path']] = {'type': 'symlink', 'target': row.get('link_target', row.get('target'))}
    need(source_after == signed_members, 'build source differs from the signed source inventory')
    for name in ('elaboration', 'compile'):
        stage_exit(args.evidence / f'{name}.exit.json', name)
        need(read_json(args.evidence / f'{name}.source-after.json') == source_after,
             f'source changed after {name}')
    emu = args.build / 'emu'
    need(emu.is_file() and not emu.is_symlink() and emu.stat().st_size == product['emu_bytes']
         and sha(emu) == product['emu_sha256'], 'emu differs from the new build product')

    ref = check_reference(args.reference_source, args.reference, args.reference_binding)
    need(ref['sha256'] == result['common_reference']['sha256'] == product['reference_sha256']
         and ref['sha256'] == result['profile']['reference_sha256']
         and ref['mode'] == result['profile']['reference_mode']
         and ref['binding_sha256'] == result['profile']['reference_binding_sha256'],
         'runtime reference differs from the reference bound to the build')
    binding = read_json(args.reference_binding)
    if ref['mode'] == 'new-source-build-only':
        stage_exit(args.reference_compile, 'compile')
        need(sha(args.reference_compile) == binding['source_compile_receipt_sha256'],
             'reference compile receipt differs from the binding')
    else:
        need(args.reference_compile.read_text(encoding='utf-8').split()[-1] == '0'
             and sha(args.reference_compile) == binding.get('build_exit_sha256'),
             'historical reference build exit differs from the binding')
    return {
        'emu': {'path': str(emu), 'sha256': product['emu_sha256']},
        'reference': {'path': str(args.reference), 'sha256': ref['sha256']},
        'build_result': {'path': str(receipt), 'sha256': sha(receipt)},
        'products_receipt': {'path': str(products), 'sha256': sha(products)},
        'reference_compile_receipt': {'path': str(args.reference_compile), 'sha256': sha(args.reference_compile)},
        'reference_mode': ref['mode'],
        'effective_profile_sha256': fingerprint,
    }


def select(rows, config_id, profile):
    return [row for row in rows if row['configuration_id'] == config_id
            and (profile == 'all' or profile == row['profile'])]


def run(args, engine, inputs, descriptor, selected, evidence):
    import fcntl

    need(platform.system() == 'Linux' and platform.machine() == 'x86_64', 'Linux x86-64 replay required')
    need(os.access(evidence['emu']['path'], os.X_OK), 'new emu is not executable')
    need(not args.output.exists() and args.output.parent.is_dir(), 'fresh output under an existing scratch directory required')
    protected = (ROOT, args.packet, args.build, args.evidence, args.reference_source)
    need(not any(args.output.is_relative_to(path) for path in protected), 'replay output must be separate from inputs')
    need(not any(char.isspace() for char in str(args.output) + str(args.packet)),
         'GDB capture paths must not contain whitespace')
    lock = args.core_lock.stat()
    need(stat.S_ISREG(lock.st_mode), 'existing regular core lock required')
    with args.core_lock.open('rb') as handle:
        opened = os.fstat(handle.fileno())
        need((lock.st_dev, lock.st_ino) == (opened.st_dev, opened.st_ino), 'core lock was replaced')
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        engine.HERE = args.output.parent
        engine.owned_directory(args.output)
        write_json(args.output / 'input-binding.json', evidence)
        run_args = SimpleNamespace(
            role=args.role, output=args.output, inputs=args.packet / 'inputs.json',
            fixed_root=args.packet / 'fixtures/fixed43',
            standard_fixture=args.packet / 'fixtures/standard240', core_lock=args.core_lock,
            oracle=args.packet / 'helpers/oracle.py', checker=args.packet / 'helpers/verify_signature.py',
            capture=args.packet / 'helpers/capture_dut.py', trace_window=None,
            cycle_limit=args.cycle_limit, wall_seconds=args.wall_seconds,
        )
        oracle, checker, _ = engine.tools(run_args, inputs)
        # run_one preserves these build exit records with the captured RAM and loader logs.
        # Their native JSON/exit formats are checked above before taking the lock.
        products = dict(evidence, build_exit={'path': str(args.evidence / 'compile.exit.json')},
                        reference_build_exit=evidence['reference_compile_receipt'])
        audit = engine.run_one(descriptor, run_args, products, inputs, oracle, checker)
        need(audit['status'] == 'ACTUAL_RAM_CSR_CHECKED' and audit['rows'] == descriptor['cases'],
             'complete RAM/CSR comparison required')
        results = args.output / IMAGE / 'results.tsv'
        requested = select(engine.table(results), args.config_id, args.profile)
        need([row['id'] for row in selected] == [row['id'] for row in requested], 'requested records are missing')
        requested_file = args.output / 'requested-ID.tsv'
        with requested_file.open('x', encoding='utf-8', newline='') as stream:
            out = csv.DictWriter(stream, fieldnames=list(requested[0]), delimiter='\t')
            out.writeheader()
            out.writerows(requested)
        receipt = {
            'schema': 'vdot-r4-rebuilt-runtime-replay/1', 'status': 'REBUILT_EMU_ARITHMETIC_IMAGE_PASSED',
            'time': now(), 'role': args.role, 'config_id': args.config_id, 'profile': args.profile,
            'rows': audit['rows'], 'requested_rows': len(requested), 'full_functional_gate': False,
            'products': evidence, 'capture_audit': engine.artifact(args.output / IMAGE / 'audit.json'),
            'requested_results': engine.artifact(requested_file), 'image_sha256': descriptor['files']['image.bin'],
        }
        write_json(args.output / 'REPLAY.json', receipt)
        return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('plan', 'run'))
    parser.add_argument('--role', required=True, choices=('A', 'B'))
    parser.add_argument('--config-id', required=True)
    parser.add_argument('--profile', choices=('positive', 'negative', 'boundary', 'all'), default='all')
    for name in ('packet', 'build', 'evidence', 'reference-source', 'reference',
                 'reference-binding', 'reference-compile'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--core-lock', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--cycle-limit', type=int, default=2000000)
    parser.add_argument('--wall-seconds', type=int, default=2400)
    args = parser.parse_args()
    for name in ('packet', 'build', 'evidence', 'reference_source', 'reference',
                 'reference_binding', 'reference_compile'):
        setattr(args, name, getattr(args, name).resolve(strict=True))
    need(args.cycle_limit > 0 and 0 < args.wall_seconds <= 5400, 'invalid execution bounds')
    engine, inputs, descriptor = load_packet(args.packet)
    need(args.config_id in {row['config_id'] for row in inputs['matrix']}, 'unknown signed configuration ID')
    selected = select(engine.table(args.packet / 'fixtures/fixed43' / IMAGE / 'cases.tsv'), args.config_id, args.profile)
    need(selected, 'no selected records in the signed image')
    evidence = qualify_products(args)
    if args.action == 'plan':
        return {'status': 'REBUILT_EMU_REPLAY_PLAN', 'role': args.role, 'products': evidence,
                'image': IMAGE, 'image_rows': descriptor['cases'], 'selected_ids': [row['id'] for row in selected]}
    need(args.output and args.core_lock, 'run requires an explicit output directory and existing core lock')
    args.output = args.output.resolve()
    args.core_lock = args.core_lock.resolve(strict=True)
    return run(args, engine, inputs, descriptor, selected, evidence)


if __name__ == '__main__':
    sys.dont_write_bytecode = True
    try:
        print(json.dumps(main(), sort_keys=True))
    except (OSError, ValueError, KeyError, IndexError, StopIteration) as error:
        print(json.dumps({'status': 'REPLAY_FAILED', 'reason': str(error)}, sort_keys=True), file=sys.stderr)
        raise SystemExit(2)
