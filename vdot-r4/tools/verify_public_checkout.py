"""Verify the fixed submission, inherited team files and published assets."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
BASE = '05013386aac1e2b90977c32cfe28e792698746a9'
PREFIX = 'vdot-r4/'


def git(*parts):
    return subprocess.run(['git', '--no-optional-locks', '--no-replace-objects', '-C', str(ROOT), *parts], capture_output=True, check=True).stdout


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as source:
        for data in iter(lambda: source.read(1048576), b''):
            h.update(data)
    return h.hexdigest()


def tree(ref):
    result = {}
    for row in git('ls-tree', '--full-tree', '-r', '-z', ref).split(b'\0'):
        if row:
            meta, path = row.split(b'\t', 1)
            result[path] = meta
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--expected-commit', required=True)
    p.add_argument('--asset-cache', type=Path)
    p.add_argument('--local-assets-map', type=Path)
    p.add_argument('--require-final', action='store_true')
    a = p.parse_args()
    assert git('rev-parse', 'HEAD').decode().strip() == a.expected_commit, 'WRONG_FIXED_COMMIT'
    git('merge-base', '--is-ancestor', BASE, a.expected_commit)
    original, current = tree(BASE), tree(a.expected_commit)
    assert len(original) == 46 and all(current.get(k) == v for k, v in original.items() if k != b'README.md'), 'TEAM_ORIGINAL_CHANGED'
    old_readme = git('show', BASE + ':README.md')
    new_readme = git('show', a.expected_commit + ':README.md')
    if new_readme != old_readme:
        assert new_readme.endswith(b'\n## ' + '历史交付说明'.encode('utf-8') + b'\n\n' + old_readme), 'HISTORICAL_README_CHANGED'
        assert current[b'README.md'].split()[:2] == original[b'README.md'].split()[:2], 'README_MODE_CHANGED'
    extra = set(current) - set(original)
    assert all(path.startswith(PREFIX.encode()) for path in extra), 'OUTSIDE_PUBLIC_NAMESPACE'
    assert not git('status', '--porcelain=v1', '--untracked-files=all').strip(), 'WORKTREE_NOT_CLEAN'
    entries = {}
    for line in (ROOT / 'MANIFEST.sha256').read_text(encoding='utf-8').splitlines():
        digest, name = line.split('  ', 1)
        path = ROOT / name
        assert path.resolve().is_relative_to(ROOT) and not path.is_symlink() and sha(path) == digest
        entries[name] = digest
    assert {p.relative_to(ROOT).as_posix() for p in ROOT.rglob('*') if p.is_file()} == set(entries) | {'MANIFEST.sha256'}
    index = json.loads((ROOT / 'assets/INDEX.json').read_bytes())['assets']
    local = json.loads(a.local_assets_map.read_bytes()) if a.local_assets_map else None
    verified = []
    for row in index:
        if not (a.asset_cache or local):
            continue
        path = Path(local[row['id']]) if local else a.asset_cache / row['cache_name']
        assert path.is_file() and not path.is_symlink() and path.stat().st_size == row['bytes'] and sha(path) == row['sha256'], 'ASSET_CHANGED:' + row['id']
        verified.append(row['id'])
    publication = json.loads((ROOT / 'PUBLICATION.json').read_bytes())
    if a.require_final:
        assert publication['final_accepted'], 'FINAL_ACCEPTANCE_NOT_BOUND'
    print(json.dumps(dict(status='PUBLIC_FIXED_CHECKOUT_AND_INHERITED_CONTENT_VERIFIED', commit=a.expected_commit,
        files=len(entries), assets_verified=verified, final_gate='RECORDED_PASS' if publication['final_accepted'] else 'HOLD', native_builds=0, GitHub_writes=0), sort_keys=True))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print(json.dumps(dict(status='HOLD', reason=str(error))))
        raise SystemExit(2)
