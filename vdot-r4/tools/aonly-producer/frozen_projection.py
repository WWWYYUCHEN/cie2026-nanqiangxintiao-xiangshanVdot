"""Unchanged source functions, extracted with source/SHA bindings."""
import hashlib,inspect,json,re,struct,zipfile
from pathlib import Path,PurePosixPath
MODES = {
    'A': '725f58b1c30605e1859be97a335dc928ad67f396fe6e341be79517afc0ec50db',
    'B': '0ae07f076e9c803adba6c492f4179d3c0af7f86f0e932be50d876a633d9ea29f',
}
REF = '8fbe0316531428e1457e4d80f5270d3cfcdec63dedfb42c933fb9038ca746191'
LIBRARY_SHA = '1a505971eee5c4b4f26d1b31d40115203c84399f67f2d3691c47e3309c7c24bf'
HOME_PATH = re.compile(rb'/home/wyc(?=/|["\s]|$)')
HOST_PATH = re.compile(rb'D:(?:\\{1,2}|/)Vdot(?=\\|/|["\s]|$)', re.I)
TOKENS = re.compile(rb'(?:github_pat_|gh[pousr]_)[A-Za-z0-9_]{30,}|BEGIN (?:OPENSSH|RSA|EC) PRIVATE KEY')

def require(condition, message):
    if not condition:
        raise ValueError(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def json_bytes(value):
    return (json.dumps(value, indent=2, ensure_ascii=False) + '\n').encode('utf-8')

def safe_name(name, originals=False):
    require(isinstance(name, str) and '\\' not in name and ':' not in name and '\0' not in name, 'Unsafe capsule path')
    if originals and name.startswith('originals/'):
        name = name[len('originals/'):]
    path = PurePosixPath(name)
    require(not path.is_absolute() and path.parts and '..' not in path.parts and path.as_posix() == name, 'Noncanonical capsule path')
    return path

def project_text(data):
    require(not TOKENS.search(data), 'Credential marker in a text capture')
    return HOST_PATH.sub(b'<HOST_WORKSPACE>', HOME_PATH.sub(b'<CAPTURE_HOME>', data))

def project_elf(raw):
    require(raw[:6] == b'\x7fELF\x02\x01', 'Expected an ELF64 little-endian timing fixture')
    # Preserve byte offsets and program bytes when neutralizing a debug path component.
    out = raw.replace(b'.remote-stage', b'fixture-local').replace(b'/home/wyc', b'/emu-data')
    out = HOST_PATH.sub(lambda match: b'R:' + match[0][2:-4] + b'Kits', out)
    require(len(out) == len(raw), 'ELF projection altered size')
    first = struct.unpack_from('<Q', raw, 32)[0]
    stride, count = struct.unpack_from('<HH', raw, 54)
    end = first + stride * count
    require(raw[:64] == out[:64] and raw[first:end] == out[first:end], 'ELF header changed')
    for offset in range(first, end, stride):
        if struct.unpack_from('<I', raw, offset)[0] == 1:
            start = struct.unpack_from('<Q', raw, offset + 8)[0]
            size = struct.unpack_from('<Q', raw, offset + 32)[0]
            require(raw[start:start + size] == out[start:start + size], 'ELF loadable bytes changed')
    require(not HOME_PATH.search(out) and not HOST_PATH.search(out), 'Unreviewed debug path in the ELF')
    return out

def store(zip_file, name, data, original=None):
    safe_name(name)
    require(name not in zip_file.namelist(), 'Duplicate public ZIP member')
    info = zipfile.ZipInfo(name, date_time=(2026, 11, 28, 0, 0, 0))
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    info.compress_type = zipfile.ZIP_DEFLATED
    zip_file.writestr(info, data)
    record = {'path': name, 'bytes': len(data), 'sha256': sha(data)}
    if original is not None:
        record.update(original_sha256=sha(original), original_bytes=len(original),
                      projection='unchanged' if data == original else 'privacy projection; not original bytes')
    return record

def public_replay_plan(meta, launch, fixture, identity, root, output, emu, reference, nice, gdb, new_epoch=None):
    """Rebase one recorded capture command without executing it or changing its workload."""
    require(identity in meta['runs'], 'Unknown qualified PLAN/job identity')
    run = meta['runs'][identity]
    require(identity == run['plan_sha256'] + '/' + run['job'], 'Mixed replay identity')
    role = launch['configuration']
    require(role in ('A', 'B') and launch['seed'] == 1 and launch['phase'] == 'observe' and
            launch['fixture']['sha256'] == run['fixture_sha256'] and
            launch['context']['sha256'] == run['context_sha256'], 'Replay launch/fixture/context mismatch')
    require(meta['products'] == MODES and meta['reference_sha256'] == REF, 'Unsupported historical product epoch')
    for path in (root, output, emu, reference, nice, gdb):
        require(re.fullmatch(r'[A-Za-z0-9_./:-]+', str(path)) is not None and '..' not in PurePosixPath(str(path)).parts,
                'Replay paths must be simple absolute local paths without whitespace')
    root, output = str(root).rstrip('/'), str(output).rstrip('/')
    require(output != root and not output.startswith(root + '/'), 'Replay output must be separate from evidence kit')
    argv = list(launch['actual_argv'])
    require(bool(argv), 'Missing actual argv')
    original_command = launch['command']
    require(original_command.count('--args') == 1 and original_command[original_command.index('--args') + 1:] == argv,
            'GDB --args differs from original actual argv')
    original_env = launch['capture_environment']
    require(set(original_env) == {'VDOT_CAPTURE_ADDR', 'VDOT_CAPTURE_SIZE', 'VDOT_CAPTURE_FILE'} and
            int(original_env['VDOT_CAPTURE_ADDR'], 0) == fixture['capture_base'] and
            int(original_env['VDOT_CAPTURE_SIZE'], 0) == fixture['capture_size'], 'Capture region mismatch')
    for flag, filename in (('-F', 'flash-boot.bin'), ('-i', 'thin.bin'), ('--diff', None)):
        require(argv.count(flag) == 1 and argv.index(flag) + 1 < len(argv), 'Ambiguous original workload argv')
        old = argv[argv.index(flag) + 1]
        new = str(reference) if filename is None else root + '/fixtures/' + run['fixture_sha256'] + '/' + filename
        argv[argv.index(flag) + 1] = new
    argv[0] = str(emu)
    require(argv.count('-s') == 1 and argv[argv.index('-s') + 1] == '1', 'Changed original seed')
    command = list(original_command[:original_command.index('--args') + 1])
    require(len(command) >= 5 and command[1:3] == ['-n', '15'] and
            PurePosixPath(command[0]).name == 'nice' and PurePosixPath(command[3]).name == 'gdb',
            'Unsupported recorded capture driver')
    command[0], command[3] = str(nice), str(gdb)
    sources = [i for i, value in enumerate(command) if value.startswith('source ')]
    loaders = [i for i, value in enumerate(command) if value.startswith('set environment LD_DEBUG_OUTPUT ')]
    require(len(sources) == len(loaders) == 1, 'Ambiguous recorded capture hook or loader')
    command[sources[0]] = 'source ' + root + '/tools/capture_dut.py'
    command[loaders[0]] = 'set environment LD_DEBUG_OUTPUT ' + output + '/loader'
    command += argv
    if new_epoch is not None:
        require(set(new_epoch) == {'emu_sha256', 'reference_sha256'} and all(
            re.fullmatch('[0-9a-f]{64}', value) for value in new_epoch.values()), 'Actual new product SHA required')
    runtime = new_epoch or dict(emu_sha256=MODES[role], reference_sha256=REF)
    return dict(schema='vdot-public-timing-capture-replay-plan-v1', source_identity=identity, configuration=role,
        fixture_sha256=run['fixture_sha256'], source_emu_sha256=MODES[role], source_reference_sha256=REF,
        runtime_products=runtime, epoch='explicit_new_product_epoch' if new_epoch is not None else 'historical_build02',
        command=command, actual_argv=argv,
        environment_overrides={**original_env, 'VDOT_CAPTURE_FILE': output + '/observed.raw'},
        output_directory=output, output_log=output + '/run.log', output_exit=output + '/run.exit',
        good_trap=fixture['good_trap'], bad_trap=fixture['bad_trap'], capture_bytes=fixture['capture_size'],
        original_counter_and_workload_arguments_preserved=True, historical_performance_identity_rebound=False,
        runtime_executed=False, raw_semantic_or_performance_acceptance_issued=False,
        scheduling='Owner must reserve the same serial resource slot and record a fresh run; this tool never starts a target.')

def public_replay_tool():
    """Self-contained public reader/command projector; no private workspace imports."""
    source = '"""Verify an extracted evidence kit and print a replay plan. Never start a DUT."""\n'
    source += 'import argparse,hashlib,json,re,shlex,sys\nfrom pathlib import Path,PurePosixPath\nsys.dont_write_bytecode=True\n'
    source += 'MODES=' + repr(MODES) + '\nREF=' + repr(REF) + '\n'
    source += '\n'.join(inspect.getsource(f) for f in (require, sha, public_replay_plan))
    source += '''
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--manifest-sha256',required=True)
    p.add_argument('--identity',required=True,help='full original PLAN SHA/job')
    p.add_argument('--output',type=Path,required=True,help='fresh future output outside the evidence kit')
    p.add_argument('--emu',type=Path,required=True)
    p.add_argument('--reference',type=Path,required=True)
    p.add_argument('--nice',type=Path,default=Path('/usr/bin/nice'))
    p.add_argument('--gdb',type=Path,default=Path('/usr/bin/gdb'))
    p.add_argument('--new-epoch',action='store_true',help='Explicitly record rebuilt products; never inherit historical timing acceptance')
    a=p.parse_args();root=a.root.resolve(strict=True);output=a.output.resolve()
    raw=(root/'MANIFEST.json').read_bytes()
    require(sha(raw)==a.manifest_sha256.lower(),'Trusted manifest SHA mismatch')
    meta=json.loads(raw)
    require(meta['schema']=='vdot-timing-public-captures-v3' and a.identity in meta['runs'],'Wrong public scope')
    run=meta['runs'][a.identity];fixture_hash=run['fixture_sha256']
    rows=run['members']+meta['fixtures'][fixture_hash]['members']
    rows += [x for x in meta['assembly'] if x['path']=='tools/capture_dut.py']
    require(any(x['path']=='tools/capture_dut.py' for x in rows),'Missing capture hook')
    for row in rows:
        name=PurePosixPath(row['path'])
        require(not name.is_absolute() and '..' not in name.parts and str(name)==row['path'],'Unsafe public member')
        path=(root/row['path']).resolve(strict=True)
        require(path.is_relative_to(root),'Public member escaped kit')
        data=path.read_bytes()
        require(len(data)==row['bytes'] and sha(data)==row['sha256'],'Changed public member: '+row['path'])
    launch=json.loads((root/'captured'/a.identity/'launch.json').read_bytes())
    fixture=json.loads((root/'fixtures'/fixture_hash/'fixture.json').read_bytes())
    emu=a.emu.resolve(strict=True);reference=a.reference.resolve(strict=True)
    products=dict(emu_sha256=sha(emu.read_bytes()),reference_sha256=sha(reference.read_bytes()))
    require(a.new_epoch or products['emu_sha256']==MODES[launch['configuration']],'Historical emu SHA required, or explicitly select --new-epoch')
    require(a.new_epoch or products['reference_sha256']==REF,'Historical common reference SHA required, or explicitly select --new-epoch')
    require(not output.exists() and output.parent.is_dir(),'Fresh output under an existing directory required')
    result=public_replay_plan(meta,launch,fixture,a.identity,str(root),str(output),str(emu),str(reference),
        str(a.nice.resolve(strict=True)),str(a.gdb.resolve(strict=True)),products if a.new_epoch else None)
    result.update(public_members_rechecked=len(rows),manifest_sha256=sha(raw),output_directory_created=False)
    result['shell_command']=shlex.join(result['command'])
    print(json.dumps(result,indent=2))

if __name__=='__main__':main()
'''
    return source.encode('utf-8')
