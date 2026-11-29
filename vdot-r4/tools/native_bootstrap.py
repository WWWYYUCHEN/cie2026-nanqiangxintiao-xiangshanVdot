"""Fetch locked build inputs or explicitly rebuild Verilator in a new Linux prefix.

No system package installation, whole-core build, VM startup or remote write.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import shlex
import subprocess
import sys
import tarfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]


def need(ok, why):
    if not ok:
        raise ValueError(why)


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as source:
        for data in iter(lambda: source.read(1048576), b''):
            h.update(data)
    return h.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['plan', 'fetch', 'verify-cache', 'doctor', 'apt-download', 'build-verilator'])
    parser.add_argument('--prefix', type=Path)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--ids', nargs='+', help='Optional explicit subset of pinned file IDs, useful for acquisition preflight')
    parser.add_argument('--maven-only', action='store_true', help='Reuse installed tools; fetch/verify locked Maven inputs without optional tool archives')
    parser.add_argument('--doctor-output', type=Path)
    parser.add_argument('--verilator-root', type=Path)
    parser.add_argument('--mill-assembly', type=Path)
    parser.add_argument('--firtool', type=Path)
    args = parser.parse_args()
    lock = json.loads((ROOT / 'locks/NATIVE-GET.json').read_bytes())
    if args.maven_only:
        lock=dict(lock,files=[r for r in lock['files'] if r['path'].startswith('maven/')])
    if args.ids:
        selected = [row for row in lock['files'] if row['id'] in args.ids]
        need({row['id'] for row in selected} == set(args.ids), 'UNKNOWN_PINNED_INPUT_ID')
        lock = dict(lock, files=selected)
    if args.action == 'plan':
        print(json.dumps(dict(status='PINNED_NATIVE_GET_PLAN', files=len(lock['files']),
            bytes=sum(x['bytes'] for x in lock['files']), complete_native_environment=False,
            next=['fetch and verify fixed files', 'Linux doctor', 'explicit apt-download if needed',
                  'explicit single-job Verilator build', 'owner-native NEMU/DUT acceptance'],
            commands_are_not_execution=True), sort_keys=True))
        return
    if args.action == 'doctor':
        need(args.doctor_output and args.verilator_root and args.mill_assembly and args.firtool,
             'ACTUAL_DOCTOR_REQUIRES_OUTPUT_VERILATOR_ROOT_MILL_ASSEMBLY_FIRTOOL')
        raise SystemExit(subprocess.call([sys.executable,'-E','-B',str(ROOT/'tools/native_doctor.py'),
            '--output',str(args.doctor_output),'--verilator-root',str(args.verilator_root),
            '--mill-assembly',str(args.mill_assembly),'--firtool',str(args.firtool)]))
    need(args.prefix is not None, 'EXTERNAL_PREFIX_REQUIRED')
    prefix = args.prefix.resolve()
    need(not prefix.is_relative_to(ROOT.parent), 'PREFIX_MUST_BE_OUTSIDE_CHECKOUT')
    if args.action in ('fetch', 'verify-cache'):
        if args.action == 'fetch':
            prefix.mkdir(parents=True, exist_ok=True)
        checked = []
        for row in lock['files']:
            path = prefix / row['path']
            need(path.resolve().is_relative_to(prefix), 'UNSAFE_INPUT_PATH')
            if args.action == 'fetch' and not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                partial = path.with_name(path.name + '.part')
                need(not partial.exists(), 'INCOMPLETE_INPUT_EXISTS_INSPECT_BEFORE_RETRY')
                request = urllib.request.Request(row['url'], headers={'User-Agent': 'VDOT-native-pinned-get'}, method='GET')
                with urllib.request.urlopen(request, timeout=30) as response, partial.open('xb') as output:
                    size = 0
                    for block in iter(lambda: response.read(1048576), b''):
                        size += len(block)
                        need(size <= row['bytes'], 'NATIVE_INPUT_TOO_LARGE')
                        output.write(block)
                need(size == row['bytes'] and sha(partial) == row['sha256'], 'NATIVE_GET_HASH_MISMATCH')
                partial.rename(path)
            need(path.is_file() and not path.is_symlink() and path.stat().st_size == row['bytes'] and sha(path) == row['sha256'], 'NATIVE_INPUT_CHANGED:' + row['path'])
            checked.append(row['path'])
        print(json.dumps(dict(status='PINNED_BUILD_INPUT_BYTES_VERIFIED', files=len(checked),
                              installed_packages=0, native_builds=0, complete_native_environment=False), sort_keys=True))
        return
    need(args.execute and platform.system() == 'Linux' and platform.machine() in ('x86_64', 'AMD64'),
         'EXPLICIT_EXECUTE_AND_LINUX_X86_64_REQUIRED')
    need(not prefix.exists(), 'FRESH_TOOL_OUTPUT_PREFIX_REQUIRED')
    prefix.mkdir(parents=True)
    if args.action == 'apt-download':
        need(shutil.which('apt-get'), 'APT_GET_REQUIRED')
        commands = []
        for row in json.loads((ROOT / 'locks/UBUNTU-PACKAGE-VERSIONS.json').read_bytes())['observed_versions']:
            package, version, architecture = row.split('\t')
            identifier = package if ':' in package else package + ':' + architecture
            command = ['apt-get', 'download', identifier + '=' + version]
            result = subprocess.run(command, cwd=prefix, capture_output=True)
            commands.append(dict(package=package, version=version, architecture=architecture, exit=result.returncode))
            if result.returncode:
                (prefix / 'APT-ATTEMPT.private.json').write_text(json.dumps(commands, indent=2) + '\n')
                raise ValueError('PINNED_UBUNTU_PACKAGE_UNAVAILABLE:' + package)
        manifest = [dict(name=p.name, bytes=p.stat().st_size, sha256=sha(p)) for p in prefix.glob('*.deb')]
        (prefix / 'APT-DOWNLOADED.private.json').write_text(json.dumps(dict(packages=commands, files=manifest), indent=2) + '\n')
        print(json.dumps(dict(status='OBSERVED_VERSION_DEBS_DOWNLOADED_NOT_INSTALLED', files=len(manifest), complete_dependency_closure=False)))
        return
    need(all(shutil.which(x) for x in ('autoconf', 'make', 'clang-14', 'clang++-14', 'perl', 'flex', 'bison')), 'VERILATOR_BUILD_PREREQUISITES_MISSING')
    # The caller first fetches the locked input cache to a sibling directory.
    source_row = next(row for row in lock['files'] if row['id'] == 'verilator-source')
    cache = prefix.parent / 'native-cache'
    archive_path = cache / source_row['path']
    need(archive_path.is_file() and sha(archive_path) == source_row['sha256'], 'FETCH_NATIVE_CACHE_SIBLING_FIRST')
    with tarfile.open(archive_path, 'r:gz') as archive:
        for item in archive.getmembers():
            target = (prefix / item.name).resolve()
            need(target.is_relative_to(prefix) and not item.name.startswith('/'), 'SOURCE_ARCHIVE_ESCAPE')
            if item.issym() or item.islnk():
                need((target.parent / item.linkname).resolve().is_relative_to(prefix), 'SOURCE_LINK_ESCAPE')
        archive.extractall(prefix)
    source = next(p for p in prefix.iterdir() if p.is_dir() and p.name.startswith('verilator-'))
    destination = prefix / 'installed'
    from repro_common import save,now
    for n in ('home','tmp'):(prefix/n).mkdir()
    bindir=prefix/'tool-bin';bindir.mkdir()
    for name,selected in (('clang',shutil.which('clang-14')),('clang++',shutil.which('clang++-14'))):
        shim=bindir/name;shim.write_text('#!/bin/sh\nexec '+shlex.quote(selected)+' "$@"\n',encoding='utf-8');shim.chmod(0o755)
    build_env = dict(PATH=str(bindir)+os.pathsep+os.environ.get('PATH','/usr/bin:/bin'),HOME=str(prefix/'home'),TMPDIR=str(prefix/'tmp'),
        LC_ALL='C',LANG='C',CC='clang',CXX='clang++',CCACHE_DISABLE='1')
    save(prefix/'NEW-VERILATOR-CONFIGURE.json',dict(at_utc8=now(),env=build_env,
        original_configure_argv='UNKNOWN',new_configuration_is_not_historical_binary_equivalence=True))
    for step,command in enumerate((['autoconf'], ['./configure', '--prefix=' + str(destination)], ['make', '-j1'], ['make', '-j1', 'install'])):
        with (prefix/('step-'+str(step)+'.stdout')).open('wb') as out,(prefix/('step-'+str(step)+'.stderr')).open('wb') as err:
            result=subprocess.run(command,cwd=source,env=build_env,stdout=out,stderr=err)
        save(prefix/('step-'+str(step)+'.exit.json'),dict(argv=command,exit=result.returncode,at_utc8=now()))
        need(result.returncode==0,'NEW_VERILATOR_STAGE_FAILED_PRESERVED:'+str(step))
    mk=destination/'share/verilator/include/verilated.mk'
    save(prefix/'NEW-VERILATOR-INSTALLED.json',dict(at_utc8=now(),verilated_mk_sha256=sha(mk) if mk.is_file() else None,
        final_doctor_required=True,baseline_flags_comparison='locks/ORIGINAL-TOOL-OBSERVATIONS.json'))
    print(json.dumps(dict(status='PINNED_VERILATOR_TOOL_SOURCE_BUILT_IN_OWN_PREFIX', target_version='5.052',
                          whole_core_builds=0, historical_binary_equivalence_claimed=False, final_acceptance=False)))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print(json.dumps(dict(status='HOLD', reason=str(error))))
        raise SystemExit(2)
