#!/usr/bin/env python3
"""Resumable fixed-commit/public-asset/archived-evidence consumer. No builds."""
import argparse,gzip,json,shutil,stat,subprocess,sys,zipfile
from pathlib import Path
from cold_common import *
from aonly_release_contract import require_A_navigation
from fetch_public_assets import consume as fetch_public,verify_receipt

STEPS=('assets','checkout','payload','cache','offline','stage2','stage32','navigation','closeout')
HERE=Path(__file__).resolve().parent

def template():
    return dict(schema='vdot-github-cold-closeout-aonly-v1',performance_roles=['A'],functional_roles=['A','B'],stage32_roles=['A','B'],scope='public-final',
        repository=dict(name=REPOSITORY,team_base=BASE,commit=None,tree=None,
                        acquisition=dict(kind='git',local_fixture=None,bundle_asset=None)),
        release=dict(id=None,tag='vdot-r4',draft=False,expected_commit=None),assets=[],fixture_asset_sources={},
        checks=dict(stage2_asset='phase2-formal',stage32_certificate='stage32-certificate',stage32_supplement='stage32-counter-nemu',
            primary_timing_asset=None,stage32_originals_asset=None,final_A_timing_asset=None,functional_asset='public-functional-complete',
            navigation=dict(repository_path='vdot-r4/judge-navigation',index_lock_sha256=None,IDs=['E193','E204','E169'],verify_all_ids=True,
                            fixture_directory=None,fixture_asset_sources={})),
        certificate_carriers={},
        final_navigation_transition=dict(toolkit_manifest_sha256=None,final_draft_request=None,final_public_request=None,
            instruction='Use tools05 on the same final ZIP/BUNDLE/owner33/review and actual download receipts before freezing the navigation; cold consumption uses that frozen index.'),
        instruction='Seal complete Release metadata externally. A full-history bundle may be an extra Release carrier; avoid embedding its own SHA into its commit.')

def describe_plan(s,work):
    work=Path(work)
    return dict(status='COLD_CLOSEOUT_PLAN_ONLY',scope=s['scope'],commit=s['repository']['commit'],tree=s['repository']['tree'],release=s['release'],
        acquisition=s['repository']['acquisition']['kind'],work=str(work),steps=list(STEPS),
        paths=dict(downloads=str(work/'downloads'),checkout=str(work/'repo'),hash_cache=str(work/'cache'),state=str(work/'STATE.json'),
                   attempts=str(work/'attempts'),final_receipt=str(work/'CLOSEOUT.json')),
        resumable_command='cold_closeout.py run --request REQUEST.json --request-sha256 ACTUAL_SHA --work "NEW EXTERNAL WORK" --resume --through PHASE',
        asset_bytes=sum(x['bytes'] for x in s['assets']),
        scope_boundary='metadata, source restoration and archived phase2/3.2 replay; no new Euler3.3 or Noether native qualification',
        network_requests=0,builds=0,native_runs=0,GitHub_writes=0)

class Run:
    def __init__(self,s,request_sha,work,resume,allow_public_read):
        self.s,self.request_sha,self.work=s,request_sha,local(work);self.allow_public_read=allow_public_read
        self.assets={r['id']:r for r in s['assets']};self.repo=self.work/'repo';self.cache=self.work/'cache';self.downloads=self.work/'downloads'
        for source in [s['repository']['acquisition'].get('local_fixture')]+list(s.get('fixture_asset_sources',{}).values()):
            if source:
                p=local(source);need(not self.work.is_relative_to(p) and not p.is_relative_to(self.work),'WORK_MUST_BE_ISOLATED_FROM_INPUTS')
        identity=dict(schema='vdot-cold-work-identity-v1',request_sha256=request_sha,driver_sha256=sha(HERE/'cold_closeout.py'),scope=s['scope'])
        if self.work.exists():
            need(resume,'NEW_WORK_OR_EXPLICIT_RESUME_REQUIRED');need(load(self.work/'RUN-IDENTITY.json')==identity,'WORK_REQUEST_OR_DRIVER_CHANGED')
            self.state=load(self.work/'STATE.json')
        else:
            self.work.mkdir(parents=True);put(self.work/'RUN-IDENTITY.json',identity)
            self.state=dict(schema='vdot-cold-checkpoints-v1',request_sha256=request_sha,created=now(),completed={});put(self.work/'STATE.json',self.state)
    def artifact(self,identifier):
        need(identifier in self.assets,'ASSET_ID_MISSING:'+str(identifier));r=self.assets[identifier];p=self.downloads/r['name'];pin(p,r['sha256'],r['bytes']);return p
    def outputs(self,paths):return [dict(path=Path(p).relative_to(self.work).as_posix(),**desc(p)) for p in paths]
    def command(self,argv,label,timeout=900,offline=True):
        def external(x):
            value=str(x)
            if value.startswith('\\\\?\\UNC\\'):return '\\\\'+value[8:]
            return value[4:] if value.startswith('\\\\?\\') else value
        # Git clone rejects Win32 extended destination syntax. Python needs it
        # for archive members beyond MAX_PATH; keep it for Python children.
        argv=[external(x) for x in argv] if str(argv[0])=='git' else [str(x) for x in argv]
        start=now();p=subprocess.run(argv,capture_output=True,env=environment(offline),timeout=timeout)
        put(self.attempt/(label+'.command.json'),dict(argv=argv,started=start,finished=now(),exit_code=p.returncode,
            stdout=p.stdout.decode('utf8',errors='replace'),stderr=p.stderr.decode('utf8',errors='replace')))
        need(p.returncode==0,'CHILD_FAILED:'+label+':exit='+str(p.returncode));return p.stdout
    def py(self,script,args,label,timeout=900):
        result=self.command([sys.executable,'-E','-B',script,*args],label,timeout)
        return json.loads(result)
    def git(self,*args,label='git',offline=True):return self.command(['git','--no-optional-locks','--no-replace-objects',*args],label,offline=offline)
    def phase(self,name):
        if name in self.state['completed']:
            saved=self.state['completed'][name];pin(rel(self.work,saved['receipt']),saved['receipt_sha256']);receipt=load(rel(self.work,saved['receipt']))
            for r in receipt['outputs']:pin(rel(self.work,r['path']),r['sha256'],r['bytes'])
            print(json.dumps(dict(step=name,status='REVERIFIED_CHECKPOINT_SKIPPED',at=now())),flush=True);return
        folder=self.work/'attempts'/name;folder.mkdir(parents=True,exist_ok=True)
        n=1
        while (folder/('attempt-%05d'%n)).exists():n+=1
        self.attempt=folder/('attempt-%05d'%n);self.attempt.mkdir();start=now()
        print(json.dumps(dict(step=name,status='STARTED_HOST_ONLY',at=start)),flush=True)
        try:summary,paths=getattr(self,'do_'+name)()
        except Exception as e:
            put(self.attempt/'FAILED.json',dict(step=name,started=start,finished=now(),request_sha256=self.request_sha,reason=str(e),
                prior_attempts_preserved=True,VM_operations=0,new_native_runs=0,GitHub_writes=0));raise
        receipt=dict(step=name,status='HOST_CHAIN_COMPONENT_PASS',started=start,finished=now(),request_sha256=self.request_sha,
                     summary=summary,outputs=self.outputs(paths),native_runs=0,builds=0,GitHub_writes=0)
        p=self.attempt/'RECEIPT.json';put(p,receipt);self.state['completed'][name]=dict(receipt=p.relative_to(self.work).as_posix(),receipt_sha256=sha(p))
        self.state['updated']=now();replace_json(self.work/'STATE.json',self.state)
        print(json.dumps(dict(step=name,status='SEALED_CHECKPOINT',at=now())),flush=True)
    def do_assets(self):
        if self.s['scope']=='host-rehearsal':
            self.downloads.mkdir(exist_ok=True)
            for identifier,row in self.assets.items():
                source=local(self.s['fixture_asset_sources'][identifier]);pin(source,row['sha256'],row['bytes']);dest=self.downloads/row['name']
                if dest.exists():pin(dest,row['sha256'],row['bytes'])
                else:shutil.copyfile(source,dest)
            receipt=dict(status='HOST_RETAINED_BYTES_INGESTED_NOT_NEW_GITHUB_DOWNLOAD',repository=REPOSITORY,
                candidate_commit=self.s['repository']['commit'],source_release_context=self.s['release'],request_sha256=self.request_sha,
                assets=[dict(id=r['github_asset_id'],name=r['name'],bytes=r['bytes'],sha256=r['sha256']) for r in self.assets.values()],
                fresh_GitHub_download=False)
            path=self.downloads/'HOST-INGEST.json'
            if path.exists():need(load(path)==receipt,'HOST_INGEST_IDENTITY_CHANGED')
            else:put(path,receipt)
        else:
            need(self.allow_public_read,'PUBLIC_READ_OPT_IN_REQUIRED')
            fetch_public(self.s,self.request_sha,self.downloads,resume=self.downloads.exists());path=self.downloads/'DOWNLOAD-SHA256-RECEIPT.json'
        return dict(assets=len(self.assets),bytes=sum(r['bytes'] for r in self.assets.values()),fresh_download=self.s['scope']=='public-final'),[path]+[self.artifact(k) for k in self.assets]
    def do_checkout(self):
        need(not self.repo.exists(),'FAILED_CHECKOUT_PRESERVED_USE_A_NEW_WORK_ROOT')
        ac=self.s['repository']['acquisition'];kind=ac['kind']
        if kind=='local-clone':
            need(self.s['scope']=='host-rehearsal','LOCAL_FIXTURE_CANNOT_BECOME_PUBLIC_DOWNLOAD');source=str(local(ac['local_fixture']));offline=True
        elif kind=='bundle':source=str(self.artifact(ac['bundle_asset']));offline=True
        else:
            need(kind=='git' and self.s['scope']=='public-final' and self.allow_public_read,'PUBLIC_GIT_READ_REQUIRED')
            source='https://github.com/'+REPOSITORY+'.git';offline=False
        args=['-c','core.autocrlf=false','clone','--no-checkout','--template=']
        if kind=='local-clone':args+=['--no-local']
        args+=[source,self.repo];self.git(*args,label='clone',offline=offline)
        self.git('-C',self.repo,'checkout','--detach',self.s['repository']['commit'],label='checkout')
        self.git('-C',self.repo,'fsck','--full','--strict',label='fsck')
        need(not (self.repo/'.git/objects/info/alternates').exists(),'ISOLATED_OBJECT_STORE_REQUIRED')
        head=self.git('-C',self.repo,'rev-parse','HEAD',label='head').decode().strip()
        tree=self.git('-C',self.repo,'rev-parse','HEAD^{tree}',label='tree').decode().strip()
        need(head==self.s['repository']['commit'] and tree==self.s['repository']['tree'],'FIXED_COMMIT_OR_TREE_CHANGED')
        self.git('-C',self.repo,'merge-base','--is-ancestor',BASE,head,label='ancestry')
        result=dict(commit=head,tree=tree,team_base=BASE,acquisition=kind,shared_object_alternate=False,
                    genuine_remote_checkout=kind=='git',bundle_bytes_hash_checked=kind=='bundle')
        p=self.attempt/'CHECKOUT.json';put(p,result);return result,[p]
    def do_payload(self):
        result=self.py(self.repo/'vdot-r4/tools/verify_public_checkout.py',['--expected-commit',self.s['repository']['commit']],'fixed-payload')
        need(result['commit']==self.s['repository']['commit'],'PAYLOAD_COMMIT')
        p=self.attempt/'PAYLOAD.json';put(p,result)
        return result,[p,self.repo/'vdot-r4/MANIFEST.sha256',self.repo/'vdot-r4/assets/INDEX.json',self.repo/'vdot-r4/PUBLICATION.json']
    def do_cache(self):
        self.cache.mkdir(exist_ok=True);rows=load(self.repo/'vdot-r4/assets/INDEX.json')['assets'];copied=[]
        for row in rows:
            need(row['id'] in self.assets,'FIXED_CATALOG_ASSET_ABSENT_FROM_SEALED_RELEASE:'+row['id'])
            source=self.assets[row['id']]
            need(source['sha256']==row['sha256'] and source['bytes']==row['bytes'] and source['name']==row.get('release_asset_name',row['cache_name']),'FIXED_CATALOG_RELEASE_IDENTITY')
            if row.get('github_asset_id') is not None:need(row['github_asset_id']==source['github_asset_id'],'FIXED_CATALOG_REMOTE_ASSET_ID')
            name=row['cache_name'];need(name.startswith(row['sha256']+'.') and '/' not in name and '\\' not in name,'HASH_CACHE_NAME')
            dest=self.cache/name
            if dest.exists():pin(dest,row['sha256'],row['bytes'])
            else:shutil.copyfile(self.artifact(row['id']),dest)
            copied.append(dest)
        result=self.py(self.repo/'vdot-r4/tools/verify_public_checkout.py',['--expected-commit',self.s['repository']['commit'],'--asset-cache',self.cache],'fixed-catalog-assets')
        p=self.attempt/'CACHE.json';put(p,result);return dict(assets=len(rows)),[p]+copied
    def do_offline(self):
        # The unchanged owner verifier invokes both Python IO and Git init.
        # Use a short, unique normal Win32 scratch so both APIs accept it.
        target=self.work/('o'+self.attempt.name.rsplit('-',1)[1])
        if sys.platform=='win32':
            row=self.assets[self.s['checks']['functional_asset']]
            with zipfile.ZipFile(self.artifact(row['id'])) as z:longest=max(map(len,z.namelist()))
            need(len(plain(target))+len('/public-functional-complete/')+longest<260,
                 'WINDOWS_OFFLINE_PATH_BUDGET_USE_A_SHORTER_NEW_WORK_ROOT')
        result=self.py(self.repo/'vdot-r4/tools/offline_verify.py',
            ['--repo',plain(self.repo),'--expected-commit',self.s['repository']['commit'],'--cache',plain(self.cache),'--work',plain(target),
             '--reconstruct-source','--verify-functional-originals'],'offline-source-and-raw',900)
        need(result['canonical_source_reconstructed_sha256']=='4a56971a8fe96534ddbf4579f55fdb12f0b8aa88348042579fbd880a0f04f977','SOURCE_CLOSURE_IDENTITY')
        return result,[target/'RESULT.json',target/'canonical-selected-source.tar.gz',target/'FUNCTIONAL-ORIGINALS.json']
    def unpack(self,source,target):
        need(not target.exists(),'FRESH_ARCHIVE_EXTRACTION_REQUIRED')
        with zipfile.ZipFile(source) as z:
            need(len(z.namelist())==len(set(z.namelist())),'DUPLICATE_ARCHIVE_NAMES')
            for item in z.infolist():
                rel(target,item.filename.rstrip('/'));need(not stat.S_ISLNK(item.external_attr>>16),'ARCHIVE_SYMLINK_REJECTED')
            need(sum(x.file_size for x in z.infolist())<1024**3,'ARCHIVE_EXPANSION_BUDGET')
            z.extractall(target)
    def do_stage2(self):
        archive=self.artifact(self.s['checks']['stage2_asset']);target=self.attempt/'unpacked';self.unpack(archive,target)
        result=self.py(target/'stage2-public-01/tools/verify_public.py',[],'stage2-existing-public-verifier')
        p=self.attempt/'STAGE2.json';put(p,result)
        return result,[p,target/'stage2-public-01/ARTIFACT-MANIFEST.json']
    def do_stage32(self):
        c=self.s['checks'];cert=self.artifact(c['stage32_certificate']);supp=self.artifact(c['stage32_supplement'])
        func=self.artifact(c['functional_asset']);primary=self.artifact(c['primary_timing_asset'])
        args=['--certificate',cert,sha(cert),'--supplement',supp,sha(supp),'--asset',func,sha(func),
              '--asset',primary,sha(primary),'--primary-zip',primary,sha(primary)]
        result=self.py(self.repo/'vdot-r4/tools/verify_stage32_payload.py',args,'stage32-existing-archive-replay')
        certificate=self.repo/'vdot-r4/evidence/STAGE32-INDEPENDENT-CERTIFICATE.json'
        eq=load(self.repo/'vdot-r4/evidence/STAGE32-EQUIVALENCE.json');binding=eq['independent_certificate_public_projection']
        pin(certificate,binding['sha256'],binding['bytes']);independent=load(certificate)
        need(independent['stage32_accepted'] is True and independent['ordered_counter_boundary_accepted'] is True and
             independent['no_latency_or_speedup_acceptance_in_this_certificate'] is True,'SCOPED_INDEPENDENT32_CERTIFICATE')
        p=self.attempt/'STAGE32.json';put(p,result)
        return dict(status=result['status'],primary126=result['primary126'],independent_certificate_sha256=sha(certificate),
                    new_semantic_signoff_issued=False,formal33_accepted_by_consumer=False),[p,certificate]
    def do_navigation(self):
        n=self.s['checks']['navigation'];fixture=n.get('fixture_directory')
        if fixture:
            need(self.s['scope']=='host-rehearsal','PREVIEW_FIXTURE_FORBIDDEN_IN_FINAL')
            nav=self.attempt/'fixture-navigation';shutil.copytree(local(fixture),nav)
        else:nav=rel(self.repo,n['repository_path'])
        pin(nav/'INDEX-LOCK.json',n['index_lock_sha256']);lock=load(nav/'INDEX-LOCK.json');pin(nav/lock['index_file'],lock['index_sha256'])
        expanded=gzip.decompress((nav/lock['index_file']).read_bytes());need(hashlib.sha256(expanded).hexdigest()==lock['expanded_index_sha256'],'EXPANDED_NAVIGATION_INDEX')
        index=json.loads(expanded)
        if not fixture:
            require_A_navigation(index)
            final_A=self.s['checks']['final_A_timing_asset']
            need(final_A in self.assets and index['asset_registry']['timing']['sha256']==self.assets[final_A]['sha256'],'FINAL_A_TIMING_ASSET_INDEX_IDENTITY')
        assets=self.attempt/'fixed-name-assets';assets.mkdir()
        for identifier,row in index['asset_registry'].items():
            if fixture:source=local(n['fixture_asset_sources'][identifier])
            else:
                matches=[x for x in self.assets.values() if x['sha256']==row['sha256'] and x['bytes']==row['bytes']]
                need(len(matches)==1,'NAVIGATION_ASSET_NOT_SAME_RELEASE_BYTES:'+identifier);source=self.downloads/matches[0]['name']
            pin(source,row['sha256'],row['bytes']);shutil.copyfile(source,rel(assets,row['name']))
        reports=[]
        if n.get('verify_all_ids',True):
            all_ids=self.py(nav/'judge_id.py',['verify','--assets',assets,'--all-ids'],'all266-indexed-evidence')
            need(all_ids['IDs']==266,'ALL266_NAVIGATION_ARCHIVED_REPLAY_REQUIRED')
            reports.append(dict(ID='ALL266',result=all_ids))
        for ident in n['IDs']:
            result=self.py(nav/'judge_id.py',['verify','--assets',assets,'--id',ident],'indexed-evidence-'+ident)
            reports.append(dict(ID=ident,result=result))
        binding=None
        if not fixture:
            # A frozen draft index cannot embed its own future commit SHA.
            # Bind its exact bytes to actual public transport in a NEW sidecar.
            publication=index.get('publication',{})
            need(publication.get('release_id')==self.s['release']['id'] and publication.get('tag')==self.s['release']['tag'],
                 'FROZEN_NAVIGATION_RELEASE_IDENTITY')
            need(index['counts'].get('timing_pending')==0 and all(e['latency'].get('formal33') is True for e in index['entities'].values()),
                 'NAVIGATION_FINAL_EVIDENCE_PENDING')
            actual=load(self.downloads/'DOWNLOAD-SHA256-RECEIPT.json');verify_receipt(self.s,actual,self.downloads,self.request_sha)
            provenance=[e['latency']['formal_provenance'] for e in index['entities'].values()]
            expected={role:{x[field] for x in provenance} for role,field in [('owner33','owner33_sha256'),('independent33','independent33_sha256'),('materials_bundle','bundle_sha256'),('aonly_owner_alignment','aonly_owner_alignment_sha256')]}
            expected['independent32']={load(self.repo/'vdot-r4/evidence/STAGE32-EQUIVALENCE.json')['independent_certificate_original_sha256']}
            carriers=[]
            for role,digests in expected.items():
                need(len(digests)==1,'FROZEN_CERTIFICATE_EPOCH_NOT_UNIQUE')
                row=self.s['certificate_carriers'].get(role);need(row and row['original_sha256'] in digests,'ACTUAL_CERTIFICATE_CARRIER_REQUIRED:'+role)
                if row['source']=='repository':
                    path=rel(self.repo,row['path']);pin(path,row['sha256'],row['bytes'])
                    blob=self.git('-C',self.repo,'show',self.s['repository']['commit']+':'+row['path'],label='committed-certificate-'+role)
                    need(hashlib.sha256(blob).hexdigest()==row['sha256'],'COMMITTED_CERTIFICATE_BYTES')
                else:
                    need(row['source']=='asset','CERTIFICATE_CARRIER_SOURCE')
                    with zipfile.ZipFile(self.artifact(row['asset'])) as z:blob=z.read(row['member'])
                    need(len(blob)==row['bytes'] and hashlib.sha256(blob).hexdigest()==row['sha256'],'CERTIFICATE_ASSET_MEMBER_BYTES')
                carriers.append(dict(role=role,**row))
            binding=dict(schema='vdot-frozen-navigation-public-download-binding-v1',frozen_index_sha256=lock['index_sha256'],
                fixed_commit=self.s['repository']['commit'],release_id=self.s['release']['id'],tag=self.s['release']['tag'],
                actual_download_receipt_sha256=sha(self.downloads/'DOWNLOAD-SHA256-RECEIPT.json'),certificate_carriers=carriers,
                derived_after_freeze=True,published_commit_modified=False,new_numerical_acceptance=False)
            put(self.attempt/'PUBLIC-NAVIGATION-BINDING.json',binding)
        result=dict(status='INDEXED_MEMBER_AND_RAW_REPLAY_CHAIN_PASS',fixture_only=bool(fixture),index_sha256=lock['index_sha256'],IDs=reports,
                    new_Euler33_numerical_acceptance=False,new_native_validation=False)
        p=self.attempt/'NAVIGATION.json';put(p,result)
        return result,[p,nav/'INDEX-LOCK.json',nav/lock['index_file']]+([self.attempt/'PUBLIC-NAVIGATION-BINDING.json'] if binding else [])
    def do_closeout(self):
        need(self.s['scope']=='public-final','HOST_REHEARSAL_CANNOT_CLOSE_FINAL')
        self.py(self.repo/'vdot-r4/tools/verify_public_checkout.py',['--expected-commit',self.s['repository']['commit'],'--require-final'],'main-owned-final-manifest')
        verify_receipt(self.s,load(self.downloads/'DOWNLOAD-SHA256-RECEIPT.json'),self.downloads,self.request_sha)
        result=dict(status='FIXED_PUBLIC_TRANSPORT_SOURCE_AND_ARCHIVED_REPLAY_CHAIN_VERIFIED',commit=self.s['repository']['commit'],tree=self.s['repository']['tree'],
            release=self.s['release'],at=now(),semantics_and_native_signoffs_owned_by_main=True,new_Euler33_acceptance=False,new_Noether_native_acceptance=False,
            native_runs=0,builds=0,GitHub_writes=0)
        p=self.work/'CLOSEOUT.json';put(p,result);return result,[p]

def main():
    p=argparse.ArgumentParser(description=__doc__);q=p.add_subparsers(dest='action',required=True)
    q.add_parser('template')
    for name in ('plan','run'):
        a=q.add_parser(name);a.add_argument('--request',type=Path,required=True);a.add_argument('--request-sha256',required=True);a.add_argument('--work',type=Path,required=True)
        if name=='run':a.add_argument('--resume',action='store_true');a.add_argument('--allow-public-read',action='store_true');a.add_argument('--through',choices=STEPS,default='stage32')
    a=p.parse_args()
    if a.action=='template':print(json.dumps(template(),indent=2));return
    s=read_request(a.request,a.request_sha256)
    if a.action=='plan':print(json.dumps(describe_plan(s,a.work),ensure_ascii=False,indent=2));return
    run=Run(s,a.request_sha256,a.work,a.resume,a.allow_public_read)
    for step in STEPS[:STEPS.index(a.through)+1]:run.phase(step)
    print(json.dumps(dict(status='COLD_CHAIN_THROUGH_'+a.through.upper(),scope=s['scope'],completed=list(run.state['completed']),
        final_closed='closeout' in run.state['completed'],native_runs=0,builds=0,GitHub_writes=0)))
if __name__=='__main__':
    try:main()
    except Exception as e:print(json.dumps(dict(status='BLOCKED_COLD_CHAIN',reason=str(e),native_runs=0,GitHub_writes=0)));raise SystemExit(2)
