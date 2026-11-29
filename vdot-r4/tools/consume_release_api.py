"""Fetch public pinned assets through official GitHub API redirects, without Git transport or credentials."""
import argparse,json,re,subprocess,urllib.error,urllib.parse,urllib.request
from pathlib import Path

from consume_release import download_binary, sha

ROOT=Path(__file__).resolve().parents[1]
REPO='WWWYYUCHEN/cie2026-nanqiangxintiao-xiangshanVdot'
ALLOWED={'api.github.com','codeload.github.com','uploads.github.com','release-assets.githubusercontent.com','objects.githubusercontent.com','github.com'}


def need(ok,reason):
    if not ok:raise ValueError(reason)


class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        parsed=urllib.parse.urlsplit(newurl);old=urllib.parse.urlsplit(req.full_url)
        local=old.hostname=='127.0.0.1' and parsed.hostname=='127.0.0.1'
        need(local or (parsed.scheme=='https' and parsed.hostname in ALLOWED),'UNEXPECTED_REDIRECT_HOST')
        result=super().redirect_request(req,fp,code,msg,headers,newurl)
        if parsed.hostname!=old.hostname:result.remove_header('Authorization')
        return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['plan','fetch']);p.add_argument('--tag',required=True)
    p.add_argument('--expected-commit',required=True);p.add_argument('--expected-release-commit',required=True)
    p.add_argument('--groups',nargs='+',default=['source','rtl','verification','nemu','cross','legal'])
    p.add_argument('--cache',type=Path,required=True)
    p.add_argument('--api-root',default='https://api.github.com');p.add_argument('--allow-local-rehearsal',action='store_true')
    a=p.parse_args();base=urllib.parse.urlsplit(a.api_root)
    need(a.api_root=='https://api.github.com' or (a.allow_local_rehearsal and base.scheme=='http' and base.hostname=='127.0.0.1' and not base.username and not base.query),'OFFICIAL_API_OR_EXPLICIT_LOOPBACK_ONLY')
    head=subprocess.run(['git','--no-optional-locks','-C',str(ROOT),'rev-parse','HEAD'],capture_output=True,check=True).stdout.decode().strip()
    need(head==a.expected_commit,'WRONG_FIXED_CHECKOUT')
    groups=json.loads((ROOT/'assets/CONSUMPTION.json').read_bytes())['groups'];need(all(x in groups for x in a.groups),'UNKNOWN_GROUP')
    selected={x for group in a.groups for x in groups[group]}
    rows=[r for r in json.loads((ROOT/'assets/INDEX.json').read_bytes())['assets'] if r['id'] in selected]
    need({x['id'] for x in rows}==selected,'GROUP_CATALOG_MISMATCH')
    opener=urllib.request.build_opener(Redirect())
    headers={'User-Agent':'VDOT-public-official-API-consumer','X-GitHub-Api-Version':'2022-11-28'}
    def get(path):
        req=urllib.request.Request(a.api_root+'/repos/'+REPO+path,headers=dict(headers,Accept='application/vnd.github+json'),method='GET')
        with opener.open(req,timeout=25) as response:return json.load(response)
    tag=urllib.parse.quote(a.tag,safe='');release=get('/releases/tags/'+tag)
    need(not release['draft'],'PUBLIC_RELEASE_REQUIRED')
    ref=get('/git/ref/tags/'+tag)['object']
    for _ in range(8):
        if ref['type']=='commit':break
        need(ref['type']=='tag','TAG_NOT_COMMIT_OR_ANNOTATED_TAG');ref=get('/git/tags/'+ref['sha'])['object']
    need(ref['type']=='commit' and ref['sha']==a.expected_release_commit,'RELEASE_TAG_COMMIT_MISMATCH')
    available={r['name']:r for r in release['assets']}
    need(len(available)==len(release['assets']),'DUPLICATE_RELEASE_ASSET_NAMES')
    assets=[];cache=a.cache.resolve();need(not cache.is_relative_to(ROOT.parent),'EXTERNAL_CACHE_REQUIRED')
    if a.action=='fetch':cache.mkdir(parents=True,exist_ok=True)
    for row in rows:
        name = row['cache_name']
        need(re.fullmatch(r'[0-9a-f]{64}\.(zip|tar\.gz|json|bin|docx|pdf|pptx)', name) and
             name.startswith(row['sha256'] + '.'), 'UNSAFE_CACHE_NAME')
        published_name = row.get('release_asset_name', name)
        need(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', published_name), 'UNSAFE_RELEASE_ASSET_NAME')
        need(published_name in available, 'PINNED_ASSET_ABSENT:' + row['id'])
        remote = available[published_name]
        need(row.get('github_asset_id', remote['id']) == remote['id'], 'RELEASE_ASSET_ID_MISMATCH')
        need(remote['size']==row['bytes'],'REMOTE_ASSET_LENGTH_MISMATCH')
        result=dict(id=row['id'],github_asset_id=remote['id'],bytes=row['bytes'],sha256=row['sha256'])
        if a.action=='fetch':
            final=cache/name;partial=cache/(name+'.part')
            if final.exists():need(final.is_file() and not final.is_symlink() and final.stat().st_size==row['bytes'] and sha(final)==row['sha256'],'EXISTING_CACHE_MISMATCH');result['status']='VERIFIED_EXISTING'
            else:
                def open_asset(offset):
                    asset_headers = dict(headers, Accept='application/octet-stream')
                    asset_headers['Accept-Encoding'] = 'identity'
                    if offset:
                        asset_headers['Range'] = f'bytes={offset}-'
                    request = urllib.request.Request(a.api_root + '/repos/' + REPO + '/releases/assets/'
                                                     + str(remote['id']), headers=asset_headers, method='GET')
                    return opener.open(request, timeout=30)

                method, received = download_binary(open_asset, row, final, partial)
                result.update(status='FETCHED_HASH_VERIFIED', download_method=method, received_bytes=received)
        assets.append(result)
    print(json.dumps(dict(status='OFFICIAL_PUBLIC_API_PINNED_ASSETS_'+a.action.upper(),checkout=head,release_id=release['id'],
        release_commit=ref['sha'],assets=assets,credentials_used=False,GitHub_writes=0,native_runs=0,signed_redirect_URLs_logged=False),sort_keys=True))


if __name__=='__main__':
    try:main()
    except urllib.error.HTTPError as e:print(json.dumps(dict(status='HOLD',http_status=e.code,error='API_OR_ASSET_HTTP_ERROR_URL_AND_HEADERS_SUPPRESSED')));raise SystemExit(2)
    except Exception as e:print(json.dumps(dict(status='HOLD',reason=str(e))));raise SystemExit(2)
