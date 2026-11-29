"""Consume pinned release assets into an external cache. Never build or publish."""
import argparse
import hashlib
import http.client
import json
from pathlib import Path
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]


def need(ok, why):
    if not ok:
        raise ValueError(why)


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1048576), b''):
            h.update(block)
    return h.hexdigest()


class TransferIncomplete(RuntimeError):
    """The HTTP request ended before all requested asset bytes arrived."""


def download_binary(open_asset, asset, final, partial):
    """Resume an interrupted transfer and verify the pinned bytes before renaming."""
    need(not partial.is_symlink() and (not partial.exists() or partial.is_file()), 'UNSAFE_PARTIAL_FILE')
    size = asset['bytes']
    need(size > 0, 'INVALID_PINNED_ASSET_LENGTH')
    initial = partial.stat().st_size if partial.exists() else 0
    need(initial <= size, 'OVERSIZED_PARTIAL_FILE')
    if initial == size:
        need(sha(partial) == asset['sha256'], 'COMPLETED_PARTIAL_HASH_MISMATCH')
        need(not final.exists(), 'CACHE_DESTINATION_APPEARED')
        partial.rename(final)
        return 'RECOVERED_COMPLETED_PARTIAL', 0
    result, received = '', 0
    for attempt in range(1, 9):
        offset = partial.stat().st_size if partial.exists() else 0
        try:
            with open_asset(offset) as response:
                need(response.headers.get('Content-Encoding', 'identity') == 'identity', 'ENCODED_ASSET_RESPONSE')
                if response.status == 206:
                    need(response.headers.get('Content-Range') == f'bytes {offset}-{size - 1}/{size}',
                         'CONTENT_RANGE_MISMATCH')
                    mode = 'ab' if offset else 'wb'
                    result = 'RESUMED_206' if offset else 'FETCHED_206'
                else:
                    need(response.status == 200, 'UNEXPECTED_DOWNLOAD_STATUS')
                    mode = 'wb'
                    result = 'RESTARTED_RANGE_IGNORED_200' if offset else 'FETCHED_200'
                    offset = 0
                length = response.headers.get('Content-Length')
                need(length is not None and int(length) == size - offset, 'DOWNLOAD_LENGTH_HEADER_MISMATCH')
                position = offset
                with partial.open(mode) as output:
                    while position < size:
                        block = response.read1(min(1048576, size - position))
                        if not block:
                            raise TransferIncomplete('TRANSFER_ENDED_EARLY')
                        output.write(block)
                        received += len(block)
                        position += len(block)
            break
        except urllib.error.HTTPError as error:
            if error.code not in {408, 429, 500, 502, 503, 504} or attempt == 8:
                raise
            error.close()
        except (TransferIncomplete, urllib.error.URLError, TimeoutError, ConnectionError, http.client.IncompleteRead):
            if attempt == 8:
                raise TransferIncomplete('TRANSFER_INCOMPLETE_RETRY_SAME_COMMAND') from None
        time.sleep(min(2 ** (attempt - 1), 10))
    need(partial.stat().st_size == size, 'TRANSFER_INCOMPLETE_RETRY_SAME_COMMAND')
    digest = sha(partial)
    if digest != asset['sha256']:
        rejected = partial.with_name(partial.name + '.rejected-' + digest[:12])
        need(not rejected.exists(), 'REJECTED_PARTIAL_ALREADY_EXISTS')
        partial.rename(rejected)
        raise ValueError('DOWNLOAD_HASH_MISMATCH_REJECTED_BYTES_PRESERVED')
    need(not final.exists(), 'CACHE_DESTINATION_APPEARED')
    partial.rename(final)
    return result, received


def fetch(asset, cache, base_url, allow_local=False):
    """Resume downloads only after validating Content-Range; hashes bind completion."""
    name = asset['cache_name']
    need(re.fullmatch(r'[0-9a-f]{64}\.(?:zip|tar\.gz|json|bin|docx|pdf|pptx)', name) and
         name.startswith(asset['sha256'] + '.'), 'UNSAFE_CACHE_NAME')
    published_name = asset.get('release_asset_name', name)
    need(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', published_name), 'UNSAFE_RELEASE_ASSET_NAME')
    final = cache / name
    partial = cache / (name + '.part')
    if final.exists():
        need(final.is_file() and not final.is_symlink() and final.stat().st_size == asset['bytes']
             and sha(final) == asset['sha256'], 'EXISTING_CACHE_FILE_MISMATCH:' + asset['id'])
        return dict(id=asset['id'], result='VERIFIED_EXISTING', received_bytes=0)
    parsed = urllib.parse.urlsplit(base_url)
    need(not parsed.username and not parsed.password and not parsed.query and not parsed.fragment, 'UNSAFE_BASE_URL')
    local = parsed.scheme == 'http' and parsed.hostname == '127.0.0.1'
    need((local and allow_local) or (parsed.scheme == 'https' and parsed.hostname == 'github.com'
         and parsed.path.startswith('/WWWYYUCHEN/cie2026-nanqiangxintiao-xiangshanVdot/releases/download/')),
         'EXPECTED_TEAM_RELEASE_URL_OR_EXPLICIT_LOOPBACK_REQUIRED')
    def open_asset(offset):
        headers = {'User-Agent': 'VDOT-pinned-release-consumer', 'Accept': 'application/octet-stream',
                   'Accept-Encoding': 'identity'}
        if offset:
            headers['Range'] = f'bytes={offset}-'
        request = urllib.request.Request(base_url.rstrip('/') + '/' + urllib.parse.quote(published_name),
                                         headers=headers, method='GET')
        return urllib.request.urlopen(request, timeout=20)

    result, received = download_binary(open_asset, asset, final, partial)
    return dict(id=asset['id'], result=result, received_bytes=received, bytes=asset['bytes'], sha256=asset['sha256'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['plan', 'fetch', 'verify-cache'])
    parser.add_argument('--expected-commit', required=True)
    parser.add_argument('--groups', nargs='+', default=['source', 'rtl', 'verification', 'nemu', 'cross', 'legal'])
    parser.add_argument('--cache', type=Path)
    parser.add_argument('--base-url')
    parser.add_argument('--allow-local-rehearsal', action='store_true')
    args = parser.parse_args()
    head = subprocess.run(['git', '--no-optional-locks', '-C', str(ROOT), 'rev-parse', 'HEAD'],
                          capture_output=True, check=True, text=True).stdout.strip()
    need(head == args.expected_commit, 'WRONG_CHECKOUT_COMMIT')
    catalog = json.loads((ROOT / 'assets/INDEX.json').read_bytes())['assets']
    groups = json.loads((ROOT / 'assets/CONSUMPTION.json').read_bytes())['groups']
    need(all(group in groups for group in args.groups), 'UNKNOWN_ASSET_GROUP')
    selected = {identifier for group in args.groups for identifier in groups[group]}
    assets = [asset for asset in catalog if asset['id'] in selected]
    need({asset['id'] for asset in assets} == selected, 'GROUP_CONTAINS_UNREGISTERED_ASSET')
    if args.action == 'plan':
        print(json.dumps(dict(status='PINNED_CONSUMPTION_PLAN', checkout=head, groups=args.groups,
              assets=assets, total_bytes=sum(asset['bytes'] for asset in assets), builds=0, native_runs=0,
              environment_binary_closure_complete=False, publication_ready=False), sort_keys=True))
        return
    need(args.cache is not None, 'EXTERNAL_CACHE_REQUIRED')
    cache = args.cache.resolve()
    need(not cache.is_relative_to(ROOT.parent), 'CACHE_MUST_BE_OUTSIDE_CHECKOUT')
    cache.mkdir(parents=True, exist_ok=True)
    results = []
    for asset in assets:
        if args.action == 'fetch':
            need(args.base_url, 'EXPLICIT_RELEASE_BASE_URL_REQUIRED_NO_URL_INVENTED')
            results.append(fetch(asset, cache, args.base_url, args.allow_local_rehearsal))
        else:
            path = cache / asset['cache_name']
            need(path.is_file() and not path.is_symlink() and path.stat().st_size == asset['bytes']
                 and sha(path) == asset['sha256'], 'CACHE_MISMATCH:' + asset['id'])
            results.append(dict(id=asset['id'], status='VERIFIED'))
    print(json.dumps(dict(status='PINNED_EXTERNAL_CACHE_VERIFIED', checkout=head, assets=results,
                          builds=0, native_runs=0,
                          fresh_public_HTTP_asset_IDs=[x['id'] for x in results if args.action == 'fetch'
                              and not args.allow_local_rehearsal and x.get('received_bytes', 0) > 0],
                          GitHub_writes=0), sort_keys=True))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print(json.dumps(dict(status='HOLD', reason=str(error))))
        raise SystemExit(2)
