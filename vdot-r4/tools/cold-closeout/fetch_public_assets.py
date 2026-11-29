#!/usr/bin/env python3
"""Consume a sealed metadata-only plan with the original asset verifier.

No write API or credential code is imported. Default action only prints a plan.
"""
import argparse,contextlib,importlib.util,io,json,sys,types,urllib.parse,urllib.request
from pathlib import Path
from cold_common import *
HERE=Path(__file__).resolve().parent

def verify_receipt(s,receipt,directory,request_sha,rehearsal=False):
    expected='HOST_LOOPBACK_ASSET_TRANSFER_VERIFIED_NOT_GITHUB' if rehearsal else 'COMPLETE_RELEASE_INDEPENDENT_DOWNLOAD_VERIFIED'
    need(receipt['status']==expected and receipt['release_id']==s['release']['id'] and receipt['tag']==s['release']['tag']
         and receipt['tag_commit']==s['repository']['commit'] and receipt['draft'] is False,'DOWNLOAD_RECEIPT_IDENTITY')
    need(receipt.get('cold_request_sha256')==request_sha and receipt.get('host_rehearsal',False)==rehearsal,'DOWNLOAD_REQUEST_OR_ROUTE_CHANGED')
    received={x['name']:x for x in receipt['assets']};need(len(received)==len(s['assets']),'DOWNLOAD_SET_CHANGED')
    for row in s['assets']:
        r=received[row['name']];need(r['id']==row['github_asset_id'] and r['bytes']==row['bytes'] and r['sha256']==row['sha256'],'DOWNLOAD_MEMBER_IDENTITY')
        pin(Path(directory)/row['name'],row['sha256'],row['bytes'])

def consume(s,request_sha,output,resume=False,api_root='https://api.github.com',host_rehearsal=False):
    parsed=urllib.parse.urlsplit(api_root)
    need((not host_rehearsal and s['scope']=='public-final' and api_root=='https://api.github.com') or
         (host_rehearsal and s['scope']=='host-rehearsal' and parsed.scheme=='http' and parsed.hostname=='127.0.0.1'
          and not parsed.username and not parsed.password and not parsed.path and not parsed.query),'PUBLIC_API_OR_EXPLICIT_HOST_LOOPBACK_REQUIRED')
    output=local(output);receipt_path=output/'DOWNLOAD-SHA256-RECEIPT.json'
    if receipt_path.exists():
        need(resume,'COMPLETED_RECEIPT_REQUIRES_RESUME');receipt=load(receipt_path)
        verify_receipt(s,receipt,output,request_sha,host_rehearsal)
        return dict(status='SEALED_DOWNLOAD_RECEIPT_AND_FILES_REVERIFIED',fresh_HTTP_download=False,host_rehearsal=host_rehearsal,assets=len(s['assets']))
    vendor=HERE/'vendor/check_github_assets.py';record=load(HERE/'VENDOR-SOURCE.json');pin(vendor,record['sha256'],record['bytes'])
    helper=types.ModuleType('github_delivery');helper.API=api_root;helper.ROOT='/repos/'+REPOSITORY;helper.TAG=s['release']['tag']
    helper.need=need;helper.file_sha=sha
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,request,fp,code,msg,headers,newurl):return None
    helper.NoRedirect=NoRedirect
    def forbidden():raise ValueError('DRAFT_CREDENTIAL_AND_WRITE_DRIVER_NOT_PRESENT')
    helper.GitHub=forbidden
    def entries(_):
        for row in s['assets']:yield dict(row),None
    helper.assets_from_file=entries
    def remote_asset(entry,r):
        need(r['id']==entry['github_asset_id'] and r['state']=='uploaded' and r['name']==entry['name']
             and r['size']==entry['bytes'] and r.get('digest')=='sha256:'+entry['sha256'],'REMOTE_ASSET_METADATA_CHANGED:'+entry['name'])
    helper.verify_asset=remote_asset
    oldhelper=sys.modules.get('github_delivery');sys.modules['github_delivery']=helper
    oldargv=sys.argv[:]
    try:
        spec=importlib.util.spec_from_file_location('frozen_readonly_asset_checker',vendor);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
        get=mod.read_public
        def read_public(opener,path):
            result=get(opener,path)
            if path.startswith('/releases/tags/'):
                need(result['id']==s['release']['id'] and result['tag_name']==s['release']['tag'],'EXACT_RELEASE_ID_AND_TAG_REQUIRED')
            return result
        mod.read_public=read_public
        sys.argv=[str(vendor),'--assets','METADATA_ONLY_SEALED_REQUEST','--output',str(output),'--expected-commit',s['repository']['commit']]+(['--resume'] if resume else [])
        with contextlib.redirect_stdout(io.StringIO()):mod.main()
    finally:
        sys.argv=oldargv
        if oldhelper is None:sys.modules.pop('github_delivery',None)
        else:sys.modules['github_delivery']=oldhelper
    receipt=load(receipt_path)
    receipt.update(repository=REPOSITORY,cold_request_sha256=request_sha,host_rehearsal=host_rehearsal,
                   original_checker_sha256=record['sha256'],credentials_used=False,GitHub_writes=0)
    if host_rehearsal:receipt['status']='HOST_LOOPBACK_ASSET_TRANSFER_VERIFIED_NOT_GITHUB'
    replace_json(receipt_path,receipt);verify_receipt(s,receipt,output,request_sha,host_rehearsal)
    return dict(status=receipt['status'],assets=len(s['assets']),release_id=receipt['release_id'],tag_commit=receipt['tag_commit'],
                host_rehearsal=host_rehearsal,credentials_used=False,GitHub_writes=0)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['plan','fetch'])
    p.add_argument('--request',type=Path,required=True);p.add_argument('--request-sha256',required=True);p.add_argument('--output',type=Path)
    p.add_argument('--resume',action='store_true');p.add_argument('--allow-public-read',action='store_true')
    p.add_argument('--host-loopback-api');a=p.parse_args();s=read_request(a.request,a.request_sha256)
    if a.action=='plan':
        result=dict(status='METADATA_ONLY_FETCH_PLAN',repository=REPOSITORY,commit=s['repository']['commit'],release=s['release'],assets=s['assets'],
                    bytes=sum(x['bytes'] for x in s['assets']),network_requests=0,GitHub_writes=0)
    else:
        need(a.output is not None,'OUTPUT_REQUIRED')
        need(a.host_loopback_api or a.allow_public_read,'EXPLICIT_PUBLIC_READ_OR_HOST_LOOPBACK_REQUIRED')
        result=consume(s,a.request_sha256,a.output,a.resume,a.host_loopback_api or 'https://api.github.com',bool(a.host_loopback_api))
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':
    try:main()
    except Exception as e:
        # No response headers, credentials or signed redirect addresses are logged.
        print(json.dumps(dict(status='HOLD',reason=str(e),GitHub_writes=0)));raise SystemExit(2)
