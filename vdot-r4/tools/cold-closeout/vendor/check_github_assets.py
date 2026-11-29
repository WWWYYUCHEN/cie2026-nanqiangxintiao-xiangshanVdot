"""Re-download the reviewed GitHub Release assets and verify their bytes."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import http.client
import json
from pathlib import Path
import time
import urllib.error
import urllib.parse
import urllib.request

from github_delivery import API, ROOT, TAG, GitHub, NoRedirect, assets_from_file, file_sha, need, verify_asset


STORAGE = {'release-assets.githubusercontent.com', 'objects.githubusercontent.com'}
REDIRECTS = {301, 302, 303, 307, 308}
TEMPORARY_HTTP = {408, 429, 500, 502, 503, 504}


class IncompleteTransfer(RuntimeError):
    """A retryable interruption while reading a Release asset."""


RETRYABLE_TRANSFER = (IncompleteTransfer, TimeoutError, ConnectionError, http.client.IncompleteRead)


def request(opener, url, accept, secret=None, byte_range=None):
    headers = {
        'User-Agent': 'VDOT-independent-release-verifier',
        'X-GitHub-Api-Version': '2022-11-28',
        'Accept': accept,
        'Cache-Control': 'no-cache',
        'Accept-Encoding': 'identity',
    }
    if byte_range is not None:
        start, end = byte_range
        headers['Range'] = f'bytes={start}-{end}'
    if secret:
        need(url.startswith(API + ROOT + '/'), 'Unexpected authorization endpoint')
        headers['Authorization'] = 'Bearer ' + secret
    try:
        return opener.open(urllib.request.Request(url, headers=headers), timeout=75)
    except urllib.error.HTTPError as exc:
        if exc.code in REDIRECTS:
            return exc
        if exc.code in TEMPORARY_HTTP:
            exc.close()
            raise IncompleteTransfer(f'GitHub download HTTP {exc.code}') from None
        raise RuntimeError(f'GitHub download HTTP {exc.code}') from None
    except urllib.error.URLError:
        raise IncompleteTransfer('GitHub download connection failed') from None


def read_public(opener, path):
    with request(opener, API + ROOT + path, 'application/vnd.github+json') as response:
        need(response.code == 200, 'Unexpected redirect from GitHub metadata endpoint')
        return json.load(response)


def binary_response(opener, asset_id, secret, byte_range=None):
    need(isinstance(asset_id, int) and asset_id > 0, 'Invalid Release asset ID')
    nonce = datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')
    url = API + ROOT + f'/releases/assets/{asset_id}?download=1&verify={nonce}'
    response = request(opener, url, 'application/octet-stream', secret, byte_range)
    if response.code not in REDIRECTS:
        return response, False
    with response:
        destination = response.headers.get('Location', '')
    location = urllib.parse.urlsplit(destination)
    need(location.scheme == 'https' and location.hostname in STORAGE and location.port is None
         and location.username is None, 'Release redirected outside the selected GitHub storage hosts')
    return request(opener, destination, 'application/octet-stream', byte_range=byte_range), True


def fetch(opener, directory, entry, asset, secret):
    response, redirect = binary_response(opener, asset['id'], secret)
    try:
        with response:
            digest = copy_verified(response, directory, entry)
    except RETRYABLE_TRANSFER:
        partial = (directory / entry['name']).with_suffix(Path(entry['name']).suffix + '.partial')
        need(partial.is_file() and not partial.is_symlink(), 'Expected the interrupted download partial')
        return resume_partial(opener, directory, entry, asset, secret)
    return {'name': entry['name'], 'id': asset['id'], 'bytes': entry['bytes'], 'sha256': digest,
            'storage_redirect': redirect}


def resume_partial(opener, directory, entry, asset, secret):
    target = directory / entry['name']
    partial = target.with_suffix(target.suffix + '.partial')
    total = entry['bytes']
    position = partial.stat().st_size
    initial_position = position
    need(0 <= position <= total, 'Existing partial file exceeds the reviewed asset length')
    redirected = False
    failed_without_progress = 0
    while position < total:
        start = position
        end = min(start + 1024 * 1024, total) - 1
        try:
            response, used_redirect = binary_response(opener, asset['id'], secret, (start, end))
            redirected = redirected or used_redirect
            with response:
                need(response.code == 206 and response.headers.get('Content-Encoding', 'identity') == 'identity'
                     and response.headers.get('Content-Range') == f'bytes {start}-{end}/{total}',
                     'Asset server did not return the requested byte range')
                need(int(response.headers.get('Content-Length', '-1')) == end - start + 1,
                     'Partial asset response length differs from the requested range')
                need(partial.stat().st_size == start, 'Partial file changed during resume')
                with partial.open('ab') as stream:
                    while position <= end:
                        data = response.read1(min(256 * 1024, end - position + 1))
                        if not data:
                            raise IncompleteTransfer('Asset range ended before the expected byte position')
                        stream.write(data)
                        position += len(data)
        except RETRYABLE_TRANSFER:
            failed_without_progress = 0 if position > start else failed_without_progress + 1
            if failed_without_progress >= 6:
                raise
            print(f'Retrying {entry["name"]} at byte {position} of {total}', flush=True)
            time.sleep(min(2 ** failed_without_progress, 15))
        else:
            failed_without_progress = 0
    digest = file_sha(partial)
    need(partial.stat().st_size == total and digest == entry['sha256'],
         f'Resumed download did not match {entry["name"]}')
    partial.rename(target)
    return {'name': entry['name'], 'id': asset['id'], 'bytes': total, 'sha256': digest,
            'storage_redirect': redirected, 'resumed_partial_bytes': initial_position}


def copy_verified(response, directory, entry):
    need(response.code == 200 and response.headers.get('Content-Encoding', 'identity') == 'identity',
         'Expected the complete identity-encoded Release asset')
    if response.headers.get('Content-Length'):
        need(int(response.headers['Content-Length']) == entry['bytes'], f'Length mismatch for {entry["name"]}')
    target = directory / entry['name']
    partial = target.with_suffix(target.suffix + '.partial')
    digest, total = hashlib.sha256(), 0
    with partial.open('xb') as output:
        while data := response.read(1024 * 1024):
            total += len(data)
            need(total <= entry['bytes'], f'Download too large for {entry["name"]}')
            digest.update(data)
            output.write(data)
    actual = digest.hexdigest()
    if total < entry['bytes']:
        raise IncompleteTransfer(f'Transfer stopped early for {entry["name"]}')
    need(actual == entry['sha256'], f'Download did not match {entry["name"]}')
    partial.rename(target)
    return actual


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assets', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--resume', action='store_true', help='Reuse and recheck sealed downloads in this output directory')
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--draft', action='store_true')
    mode.add_argument('--expected-commit')
    options = parser.parse_args()
    entries = {entry['name']: entry for entry, _ in assets_from_file(options.assets)}
    need(bool(entries), 'Select the reviewed asset plan')
    if options.draft:
        api = GitHub()
        release, secret = api.release(), api.secret
        need(release is not None and release['draft'], 'The selected draft is unavailable')
    else:
        opener = urllib.request.build_opener(NoRedirect())
        release = read_public(opener, '/releases/tags/' + TAG)
        tag_ref = read_public(opener, '/git/ref/tags/' + TAG)['object']
        need(not release['draft'] and release['tag_name'] == TAG and tag_ref['type'] == 'commit'
             and tag_ref['sha'] == options.expected_commit, 'Public Release or fixed tag identity mismatch')
        secret = None
    assets = {asset['name']: asset for asset in release['assets']}
    need(set(assets) == set(entries), 'Release contents differ from the reviewed asset plan')
    for name, entry in entries.items():
        verify_asset(entry, assets[name])
    options.output.mkdir(exist_ok=options.resume)
    need(not options.output.is_symlink(), 'Use a real output directory')
    receipt_path = options.output / 'DOWNLOAD-SHA256-RECEIPT.json'
    need(not receipt_path.exists(), 'This output directory already has a completed receipt')

    def get_one(name):
        entry, metadata = entries[name], assets[name]
        target = options.output / name
        partial = target.with_suffix(target.suffix + '.partial')
        if options.resume and target.exists():
            need(target.is_file() and not target.is_symlink() and target.stat().st_size == entry['bytes']
                 and file_sha(target) == entry['sha256'], f'Existing download is not sealed: {name}')
            return {'name': name, 'id': metadata['id'], 'bytes': entry['bytes'], 'sha256': entry['sha256'],
                    'storage_redirect': None, 'resumed_verified_file': True}
        if options.resume and partial.exists():
            need(partial.is_file() and not partial.is_symlink(), f'Unsafe partial download: {name}')
            return resume_partial(urllib.request.build_opener(NoRedirect()), options.output, entry, metadata, secret)
        return fetch(urllib.request.build_opener(NoRedirect()), options.output, entry, metadata, secret)

    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(get_one, sorted(entries)))
    receipt = {
        'status': 'COMPLETE_RELEASE_INDEPENDENT_DOWNLOAD_VERIFIED',
        'at': datetime.now(timezone.utc).isoformat(),
        'release_id': release['id'], 'tag': TAG, 'draft': options.draft,
        'tag_commit': options.expected_commit, 'assets': results,
    }
    with receipt_path.open('x', encoding='utf-8') as output:
        json.dump(receipt, output, indent=2)
        output.write('\n')
    print(json.dumps({'status': receipt['status'], 'assets': len(results), 'release_id': release['id']}))


if __name__ == '__main__':
    main()
