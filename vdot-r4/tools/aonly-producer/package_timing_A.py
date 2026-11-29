#!/usr/bin/env python3
"""Produce A-only timing v3 and ORIGINALS-A index from pinned real originals.

No collector, emulator, owner ledger, semantic-signoff or VM operation exists.
Original A/B PLAN/context metadata is retained without requiring B measurements.
"""
import argparse,copy,io,json,re,struct,sys,tarfile,zipfile
from pathlib import Path,PurePosixPath
from A_common import *
import frozen_projection as F

sys.dont_write_bytecode=True
ATTEMPT=re.compile('attempt-[0-9]{5}')
JOB=re.compile('[A-Za-z0-9][A-Za-z0-9_.-]*-A(?:-s[0-9]+)?')
OUTPUT=re.compile('(?:receipt.json|launch.json|process-result.json|run.log|run.exit|observed.raw|loader.[0-9]+)')

class Producer:
    def __init__(self,inputs,s):
        self.I,self.s=inputs,s;self.state=inputs.json(s['source_state']);self.owner=inputs.json(s['owner']);self.review=inputs.json(s['independent'])
        need(self.state['schema']=='r4-A-only-performance-state-v1' and self.state['active_configuration']=='A','ACTUAL_A_STATE')
        need(self.owner['schema']=='r4-A-only-266-numeric-v1' and self.owner['configuration']=='A' and self.owner['synthetic'] is False,'ACTUAL_A_OWNER')
        need(self.state['current_A_report']['sha256']==s['owner']['sha256'],'STATE_OWNER_SHA')
        self.base=Archive(inputs.path(s['base_timing']),s['base_timing']['sha256']) if s.get('base_timing') else None
        self.plans={};self.runs={};self.capsules=[];self.duplicates=[];self.historical={}
        self.contexts={};self.fixtures={}
        self.load_registry()
    def add_context(self,raw,original,plan):
        c=json.loads(raw)
        need(c.get('synthetic') is False and c['compact_runtime']['plans']['observe']['sha256']==plan and
             c['reference']['sha256']==F.REF and c['products']['A']['emu']['sha256']==F.MODES['A'],'CONTEXT_A_PLAN_PRODUCT_REFERENCE')
        self.contexts[original]=dict(raw=raw,plan=plan,original_sha256=original,value=c)
    def load_registry(self):
        for p in self.state['plans']:
            raw=self.I.read(p['plan']);plan=json.loads(raw);h=p['plan']['sha256']
            need(plan['schema']=='r4-compact-plan-v1' and plan['phase']=='observe' and __import__('reviewed_n128').authorized_library(h,plan['library_sha256'],F.LIBRARY_SHA),'FROZEN_PLAN_LIBRARY')
            aa=[j for j in plan['jobs'] if j['configuration']=='A'];need(aa and len({j['id'] for j in aa})==len(aa),'UNIQUE_REGISTERED_A_JOBS')
            jobs={j['id']:j for j in aa}
            if 128 in p['lengths']:
                from reviewed_n128 import registration
                registration(self.state,h)
            self.plans[h]=dict(raw=raw,original_sha256=h,value=plan,jobs=jobs,lengths=p['lengths'],historical=False)
            self.add_context(self.I.read(p['context']),p['context']['sha256'],h)
        if not self.base:return
        # Only metadata is read here, including true original AB declarations.
        # No B raw/receipt payload is consumed by the A producer.
        unregistered={s['receipt']['sha256'] for s in self.state['sources'] if not s.get('plan_sha256')}
        for run in self.base.meta['runs'].values():
            if not JOB.fullmatch(run['job']):continue
            row=next(r for r in run['members'] if r['path'].endswith('/receipt.json'))
            h=run['plan_sha256']
            if self.base.original(row) not in unregistered or h in self.plans:continue
            source=next(p for p in self.base.meta['plans'] if p['sha256']==h)
            raw=self.base.read(source['public_member']['path']);plan=json.loads(raw)
            need(self.base.original(source['public_member'])==h,'HISTORICAL_REGISTERED_PLAN_ORIGINAL_SHA')
            self.plans[h]=dict(raw=raw,original_sha256=h,value=plan,jobs={j['id']:j for j in plan['jobs'] if j['configuration']=='A'},
                lengths=next(s['lengths'] for s in self.state['sources'] if s['receipt']['sha256']==self.base.original(row)),historical=True)
        for row in list(self.base.rows.values()):
            if '/contexts/' in row['path']:
                c=self.base.read(row['path']);v=json.loads(c);h=v['compact_runtime']['plans']['observe']['sha256']
                if h in self.plans:self.add_context(c,self.base.original(row),h)
        for identity,run in self.base.meta['runs'].items():
            if not JOB.fullmatch(run['job']):continue
            row=next(r for r in run['members'] if r['path'].endswith('/receipt.json'))
            self.historical[self.base.original(row)]=dict(identity=identity,run=run)
        for side in self.base.meta.get('navigation_sidecars',[]):
            d=json.loads(self.base.read(side['manifest']['path']))
            for r in d['receipts']:
                if r['configuration']!='A':continue
                h=r['identity'].split('/')[0];pr=d['observe_plan'];raw=self.base.read(pr['path']);plan=json.loads(raw)
                need(self.base.original(pr)==h,'HISTORICAL_ACTUAL_PLAN_SHA')
                if h not in self.plans:self.plans[h]=dict(raw=raw,original_sha256=h,value=plan,jobs={j['id']:j for j in plan['jobs'] if j['configuration']=='A'},lengths=[8],historical=True)
                cd=d['context'];self.add_context(self.base.read(cd['path']),self.base.original(cd),h)
                self.historical[self.base.original(r['receipt'])]=dict(identity=r['identity'],side=r,manifest=d)
    def fixture(self,pointer):
        h=pointer['sha256']
        if h in self.fixtures:return self.fixtures[h]
        path=self.I.path(pointer);raw=self.I.read(pointer);f=json.loads(raw)
        self.fixtures[h]=dict(path=path,raw=raw,value=f)
        return self.fixtures[h]
    def ingest(self,identity,files,fixture,origin,scheduler):
        h,job=identity.split('/',1);need(h in self.plans and job in self.plans[h]['jobs'] and JOB.fullmatch(job),'REGISTERED_A_PLAN_JOB:'+identity)
        expected=self.plans[h]['jobs'][job];need(set(files)>={'receipt.json','launch.json','process-result.json','run.log','run.exit','observed.raw'},'CLOSED_A_CAPTURE_FILES')
        r=json.loads(files['receipt.json']);p=json.loads(files['process-result.json']);launch=json.loads(files['launch.json'])
        need(r['schema']=='r4-compact-raw-v1' and r['configuration']=='A' and r['producer']=='whole-core-difftest' and
            r['synthetic'] is False and r['negative'] is False and r['phase']=='observe' and r['seed']==expected['seed']==1,'ACTUAL_A_RECEIPT')
        need(r['emu']['sha256']==F.MODES['A'] and r['reference']['sha256']==F.REF and
            r['fixture']['sha256']==expected['fixture']['sha256']==sha(fixture['raw']),'A_PRODUCT_REFERENCE_FIXTURE')
        ctx=r['context']['sha256'];need(ctx in self.contexts and self.contexts[ctx]['plan']==h,'RECEIPT_ACTUAL_CONTEXT_PLAN')
        for key,name in [('raw','observed.raw'),('launch','launch.json'),('process','process-result.json'),('run_log','run.log')]:
            need(sha(files[name])==r[key]['sha256'],'ORIGINAL_CAPTURE_FILE_SHA:'+name)
        need(files['run.exit'].strip()==b'0' and p['exit_code']==0 and not p['timed_out'] and not p.get('interrupted') and not p.get('launch_error'),'ORIGINAL_PROCESS_EXIT0')
        need(launch['configuration']=='A' and launch['seed']==1 and launch['context']==r['context'] and launch['fixture']==r['fixture'] and
            launch['command'].count('--args')==1 and launch['command'][launch['command'].index('--args')+1:]==launch['actual_argv'],'ACTUAL_A_LAUNCH')
        f=fixture['value'];env=launch['capture_environment']
        if 128 in f['lengths']:
            from reviewed_n128 import run_proof
            run_proof(identity,r,f,sha(files['receipt.json']),state=self.state,elf=(fixture['path'].parent/f['files']['thin.elf']['path']).read_bytes())
        need(len(files['observed.raw'])==f['capture_size']==int(env['VDOT_CAPTURE_SIZE']) and
            int(env['VDOT_CAPTURE_ADDR'],0)==f['capture_base'],'ORIGINAL_CAPTURE_RANGE')
        need(r['loaders'],'ACTUAL_LOADER_ORIGINALS')
        for row in r['loaders']:
            name=PurePosixPath(row['path'].replace('\\','/')).name
            need(name in files and sha(files[name])==row['sha256'],'LOADER_ORIGINAL_SHA')
        fingerprint={n:sha(b) for n,b in files.items()}
        if identity in self.runs:
            old=self.runs[identity];need(old['fingerprint']==fingerprint,'CONFLICTING_A_RETRY_OR_MIXED_PLAN_JOB')
            old['origins'].append(origin);self.duplicates.append(dict(identity=identity,receipt_sha256=sha(files['receipt.json']),kind='identical original re-observed'))
            if scheduler.get('scheduler_closed_claim'):old['scheduler']=scheduler
            return
        self.runs[identity]=dict(identity=identity,files=files,fingerprint=fingerprint,fixture=fixture,receipt=r,origins=[origin],scheduler=scheduler)
    def from_state(self):
        for source in self.state['sources']:
            rp=self.I.path(source['receipt']);raw=self.I.read(source['receipt']);r=json.loads(raw)
            plan=source.get('plan_sha256');job=source['job_id']
            if not plan:
                match=self.historical.get(source['receipt']['sha256']);need(match,'EXPLICIT_HISTORICAL_IDENTITY_REQUIRED')
                plan,actual_job=match['identity'].split('/',1);need(actual_job==job,'HISTORICAL_ORIGINAL_JOB')
            files={'receipt.json':raw,'observed.raw':self.I.read(source['raw'])}
            for key,name in [('launch','launch.json'),('process','process-result.json'),('run_log','run.log')]:
                p=rp.parent/name;files[name]=p.read_bytes();need(sha(files[name])==r[key]['sha256'],'STATE_CLOSED_RUNTIME_SHA')
            for row in r['loaders']:
                name=PurePosixPath(row['path'].replace('\\','/')).name;files[name]=(rp.parent/name).read_bytes()
            files['run.exit']=(rp.parent/'run.exit').read_bytes()
            self.I.read(source['arithmetic_proof']) # byte identity only; no B numerical decisions read
            fx=self.fixture(source['fixture'])
            origin=dict(kind='sealed_A_state',source_state_sha256=self.s['source_state']['sha256'],arithmetic_proof_sha256=source['arithmetic_proof']['sha256'],
                receipt_sha256=source['receipt']['sha256'],group_key=source['group_key'],lengths=source['lengths'],original_capsule_sha256=None)
            self.ingest(plan+'/'+job,files,fx,origin,dict(status='sealed_original_A_state_runtime_closed',scheduler_closed_claim=False,
                prior_arithmetic_proof_reused=True,source_state_sha256=self.s['source_state']['sha256']))
    def from_static_delivery(self,pointer,mr,m):
        """Only the unique, byte-pinned Beauvoir r02 closure; no schema alias."""
        from reviewed_n128 import registry
        h=m['plan']['sha256'];p=registry().get(h,{})
        need(p.get('protocol')=='full_static_semantic_chain_common_count_tag_128_v1' and
            sha(mr)==p['delivery_sha256'] and m['job_id']==p['actual_VM_job'] and
            m['context']['sha256']==p['context_sha256'] and m['method']['sha256']==p['method_sha256'] and
            m['compile']['sha256']==p['compile_sha256'],'EXACT_STATIC_DELIVERY_IDENTITY')
        need('status: succeeded' in m['VM_status_before_capture'] and 'exit_code: 0' in m['VM_status_before_capture'] and
            len(m['jobs'])==1 and m['jobs'][0]['job'] in p['jobs'],'ACTUAL_R02_TERMINAL_ONE_CHILD')
        archive=self.I.read(m['archive']);need(sha(archive)==p['archive_sha256'],'ACTUAL_STATIC_ARCHIVE_SHA')
        members={}
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            for item in tar:
                name=F.safe_name(item.name).as_posix()
                need(item.isdir() or item.isfile(),'STATIC_ARCHIVE_REGULAR_ONLY')
                if item.isfile():
                    need(name not in members,'STATIC_ARCHIVE_DUPLICATE');members[name]=tar.extractfile(item).read()
        scheduler={};states={}
        for row in m['scheduler_files']:
            name=F.safe_name(row['path'],originals=True).as_posix();data=members[name]
            need(sha(data)==row['sha256'] and len(data)==row['bytes'],'STATIC_ORIGINAL_SCHEDULER_SHA')
            scheduler[name]=data;states[name]=json.loads(data)
        job=m['jobs'][0];j=job['job'];folder=PurePosixPath(F.safe_name(job['receipt'],originals=True)).parent
        need(folder.name==j and job['configuration']=='A' and job['plan_sha256']==h and
            job['original_plan_ordinal']==job['role_A_ordinal']==1,'STATIC_ORIGINAL_ORDINAL')
        files={PurePosixPath(n).name:b for n,b in members.items() if str(PurePosixPath(n).parent)==str(folder)}
        need(sha(files['receipt.json'])==job['sha256']==p['jobs'][j]['receipt_sha256'] and
            sha(files['observed.raw'])==p['jobs'][j]['raw_sha256'],'STATIC_EXACT_ACTUAL_RECEIPT_RAW')
        r=json.loads(files['receipt.json']);start=states[str(folder.parent/'START.json')];finish=states[str(folder.parent/'FINISH.json')]
        original=dict(path=str(PurePosixPath(r['raw']['path']).parent/'receipt.json'),sha256=job['sha256'])
        need(start['plan']['sha256']==finish['plan']['sha256']==h and start['context']==finish['context']==r['context'] and
            start['status']=='RUNNING' and start['receipts']==[] and finish['status']=='ACTUAL_RAW_OBSERVATIONS_REVIEW_PENDING' and
            finish['receipts']==[original],'STATIC_ORIGINAL_START_FINISH')
        progress_name=F.safe_name(job['progress']['path'],originals=True).as_posix();progress=states[progress_name]
        need(progress['configuration']=='A' and progress['timing_accepted'] is False and progress['receipts']==[original] and
            progress['status']=='ACTUAL_RAW_FOLLOWUP_COMPLETED_PENDING_INDEPENDENT_INTAKE','STATIC_ACTUAL_PROGRESS')
        expected=self.plans[h]['jobs'][j];fx=self.fixture(expected['fixture'])
        check=dict(status='actual_unique_r02_START_FINISH_progress_bound',scheduler_closed_claim=True,actual_VM_job=p['actual_VM_job'],
            original_plan_ordinal=1,role_A_ordinal=1,START_original_sha256=sha(scheduler[str(folder.parent/'START.json')]),
            FINISH_original_sha256=sha(scheduler[str(folder.parent/'FINISH.json')]),progress_original_sha256=sha(scheduler[progress_name]))
        self.ingest(h+'/'+j,files,fx,dict(kind='actual_static_r02_delivery',source_manifest_sha256=sha(mr),original_capsule_sha256=sha(archive)),check)
        self.capsules.append(dict(raw=mr,manifest_sha256=sha(mr),original_capsule_sha256=sha(archive),scheduler_raw=scheduler,checks=[dict(identity=h+'/'+j,**check)]))

    def from_capsules(self):
        seen=set()
        for pointer in self.s['originals']:
            need(pointer['sha256'] not in seen,'DUPLICATE_ORIGINALS_INPUT');seen.add(pointer['sha256'])
            mr=self.I.read(pointer);m=json.loads(mr);root=self.I.path(pointer).parent
            if m.get('schema')=='r4-static-N128-originals-delivery-v1':
                self.from_static_delivery(pointer,mr,m);continue
            need(m['schema']=='frozen-timing-role-A-originals-batch-v1' and m['configuration']=='A' and m['paired'] is False and
                m['B_performance_collected'] is False and m['timing_accepted'] is False,'EXPLICIT_REAL_UNPAIRED_A_ORIGINALS')
            descriptors=m['jobs'];need(descriptors and len({d['job'] for d in descriptors})==len(descriptors),'UNIQUE_A_ORIGINALS_JOBS')
            if 'paired_jobs' in m:need(m.get('paired_jobs_field_is_compatibility_alias_only') is True and m['paired_jobs']==descriptors,'ALIAS_IS_NOT_B_EVIDENCE')
            h=m['plan_sha256'];need(h in self.plans,'ORIGINALS_PLAN_NOT_REGISTERED')
            plan=self.plans[h]['value'];aa=[j for j in plan['jobs'] if j['configuration']=='A']
            need(m['original_A_PLAN_order']==[j['id'] for j in aa],'EXACT_ORIGINAL_A_ORDER')
            ap=root/PurePosixPath(m['archive'].replace('\\','/')).name;archive=ap.read_bytes()
            need(sha(archive)==m['sha256'] and len(archive)==m['bytes'],'ORIGINAL_CAPSULE_SHA_OR_SIZE')
            scheduler={F.safe_name(x['path'],originals=True).as_posix():x for x in m['scheduler_files']};states={};grouped={};names=set();total=0
            with tarfile.open(fileobj=io.BytesIO(archive),mode='r:gz') as t:
                for member in t:
                    name=F.safe_name(member.name.rstrip('/')).as_posix()
                    if member.isdir():continue
                    need(member.isfile() and name not in names,'UNSAFE_OR_DUPLICATE_TAR_MEMBER');names.add(name);total+=member.size
                    need(total<=64*1024**2,'CAPSULE_EXPANSION_BUDGET');b=t.extractfile(member).read()
                    if name in scheduler:
                        d=scheduler[name];need(sha(b)==d['sha256'] and len(b)==d['bytes'],'SCHEDULER_ORIGINAL_SHA');states[name]=b;continue
                    parts=PurePosixPath(name).parts
                    need(len(parts)==3 and ATTEMPT.fullmatch(parts[0]) and JOB.fullmatch(parts[1]) and OUTPUT.fullmatch(parts[2]),'NON_A_OR_UNEXPECTED_CAPSULE_FILE')
                    item=grouped.setdefault(parts[1],dict(attempt=parts[0],files={}))
                    need(item['attempt']==parts[0] and parts[2] not in item['files'],'DUPLICATE_A_ATTEMPT');item['files'][parts[2]]=b
            need(set(states)==set(scheduler) and set(grouped)=={d['job'] for d in descriptors},'EXACT_A_CAPSULE_CLOSURE')
            checks=[]
            for d in descriptors:
                job=d['job'];g=grouped[job];attempt=g['attempt'];files=g['files'];r=json.loads(files['receipt.json'])
                need(d['configuration']=='A' and d['plan_sha256']==h and sha(files['receipt.json'])==d['sha256'],'CAPSULE_A_RECEIPT_PLAN_SHA')
                ai=d['role_A_ordinal']-1;oi=d['original_plan_ordinal']-1
                need(0<=ai<len(aa) and aa[ai]['id']==job and 0<=oi<len(plan['jobs']) and plan['jobs'][oi]==aa[ai],'ORIGINAL_AND_ROLE_ORDINALS')
                start=json.loads(states[attempt+'/START.json']);finish=json.loads(states[attempt+'/FINISH.json'])
                need(start['status']=='RUNNING' and start['receipts']==[] and finish['status']=='ACTUAL_RAW_OBSERVATIONS_REVIEW_PENDING' and
                    len(finish['receipts'])==1 and finish['receipts'][0]['sha256']==d['sha256'],'ORIGINAL_A_START_FINISH')
                for x in (start,finish):need(x['plan']['sha256']==h and x['context']==r['context'] and x['phase']=='observe','SCHEDULER_A_IDENTITY')
                progress=F.safe_name(d['progress']['path'],originals=True).as_posix();pb=states[progress];p=json.loads(pb)
                need(sha(pb)==d['progress']['sha256'] and p['configuration']=='A' and p['timing_accepted'] is False and
                    len(p['receipts'])==ai+1 and p['receipts'][-1]['sha256']==d['sha256'],'REAL_A_PROGRESS_PREFIX')
                for ordinal,row in enumerate(p['receipts']):
                    need(PurePosixPath(row['path'].replace('\\','/')).parent.name==aa[ordinal]['id'],'ORIGINAL_A_PROGRESS_JOB_ORDER')
                    known=self.runs.get(h+'/'+aa[ordinal]['id'])
                    if known:need(sha(known['files']['receipt.json'])==row['sha256'],'PROGRESS_LOCAL_ORIGINAL_RECEIPT_SHA')
                fx=self.fixture(aa[ai]['fixture'])
                origin=dict(kind='real_role_A_capsule',source_manifest_sha256=pointer['sha256'],original_capsule_sha256=m['sha256'])
                sc=dict(status='original_A_START_FINISH_role_progress_bound',scheduler_closed_claim=True,role_A_ordinal=ai+1,original_plan_ordinal=oi+1,
                    progress_original_sha256=sha(pb),START_original_sha256=sha(states[attempt+'/START.json']),FINISH_original_sha256=sha(states[attempt+'/FINISH.json']))
                self.ingest(h+'/'+job,files,fx,origin,sc);checks.append(dict(identity=h+'/'+job,**sc))
            self.capsules.append(dict(raw=mr,manifest_sha256=pointer['sha256'],original_capsule_sha256=m['sha256'],scheduler_raw=states,checks=checks))
    def write(self,out):
        self.from_state();self.from_capsules();out=Path(out);need(not out.exists(),'FRESH_OUTPUT_REQUIRED');out.mkdir(parents=True)
        archive=out/'A-timing-evidence.zip';fixtures={};runs={};plans=[];assembly=[];capsules=[]
        with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            def store(name,b,original=None):return F.store(z,name,b,original)
            def fixture(item):
                h=sha(item['raw'])
                if h in fixtures:return h
                f=item['value'];members=[store('fixtures/'+h+'/fixture.json',scrub(item['raw']),item['raw'])]
                for name,d in sorted(f['files'].items()):
                    need(Path(name).name==name,'FIXTURE_MEMBER_NAME')
                    p=item['path'].parent/name
                    b=p.read_bytes() if p.exists() else self.I.read(d);need(sha(b)==d['sha256'],'FIXTURE_FILE_ORIGINAL_SHA')
                    public=F.project_elf(b) if name.endswith('.elf') else b
                    members.append(store('fixtures/'+h+'/'+name,public,b))
                fixtures[h]=dict(config_ids=f.get('selected_IDs',f.get('IDs')),actual_lengths=f.get('lengths'),members=members);return h
            for key,item in self.runs.items():
                h,job=key.split('/',1);members=[]
                for name,b in sorted(item['files'].items()):members.append(store('captured/'+key+'/'+name,b if name=='observed.raw' else scrub(b),b))
                origins=item['origins'];caps=next((d['original_capsule_sha256'] for d in origins if d.get('original_capsule_sha256')),None)
                runs[key]=dict(identity=key,job=job,configuration='A',plan_sha256=h,context_sha256=item['receipt']['context']['sha256'],
                    original_capsule_sha256=caps,family='historical-A' if self.plans[h]['historical'] else 'A-plan-'+h[:12],
                    fixture_sha256=fixture(item['fixture']),scheduler=item['scheduler'],source_origins=origins,members=members)
            for h,p in self.plans.items():
                row=dict(family='historical-A' if p['historical'] else 'A-plan-'+h[:12],sha256=h,expected_jobs=len(p['jobs']),jobs=list(p['jobs']),
                    fixture_sha256_by_job={j:d['fixture']['sha256'] for j,d in p['jobs'].items()},identities=[h+'/'+j for j in p['jobs']],
                    original_AB_plan_metadata_preserved=True,original_plan_jobs=len(p['value']['jobs']),
                    public_member=store('plans/'+h+'/PLAN.json',scrub(p['raw']),p['raw']))
                # Some reused PLAN/context bytes were previously public-projected;
                # restore their true original descriptor identities explicitly.
                row['public_member']['original_sha256']=h
                contexts=[]
                for ch,c in self.contexts.items():
                    if c['plan']!=h:continue
                    d=store('plans/'+h+'/contexts/'+ch+'.json',scrub(c['raw']),c['raw']);d['original_sha256']=ch;contexts.append(d)
                if contexts:row['context_public_member']=contexts[0];assembly+=contexts[1:]
                plans.append(row)
            for cap in self.capsules:
                root='capsules/'+cap['original_capsule_sha256']+'/'+cap['manifest_sha256'];members=[store(root+'/ORIGINALS-A.json',scrub(cap['raw']),cap['raw'])]
                for name,b in sorted(cap['scheduler_raw'].items()):members.append(store(root+'/scheduler/'+name,scrub(b),b))
                capsules.append(dict(original_capsule_sha256=cap['original_capsule_sha256'],source_manifest_sha256=cap['manifest_sha256'],members=members,scheduler_checks=cap['checks']))
            for row in self.s['assembly']:
                b=self.I.read(row);assembly.append(store(canonical(row['public']),scrub(b),b))
            hook=self.I.read(self.s['capture_hook']);assembly.append(store('tools/capture_dut.py',hook,hook))
            assembly.append(store('tools/replay_timing_capture.py',F.public_replay_tool()))
            for role,key in [('owner-A','owner'),('independent-A','independent'),('source-state-A','source_state'),('stage32-AB-certificate','stage32_certificate')]:
                b=self.I.read(self.s[key]);assembly.append(store('evidence/'+role+'.json',scrub(b),b))
            # The public exporter can verify the review's actual original A
            # receipt set offline, without internal VM or reviewer directories.
            proof=self.I.json(self.review['snapshot'])
            b=self.I.read(self.review['snapshot']);assembly.append(store('evidence/independent-sources-manifest.json',scrub(b),b))
            validated=next(r for r in proof['outputs'] if PurePosixPath(r['path'].replace('\\','/')).name=='VALIDATED-RECEIPTS.json')
            b=self.I.read(validated);assembly.append(store('evidence/independent-validated-receipts.json',scrub(b),b))
            for role,pointer in [('independent-raw-replay-manifest',self.review['raw_replay']),('independent-declared-stages',self.review['source_state'])]:
                b=self.I.read(pointer);assembly.append(store('evidence/'+role+'.json',scrub(b),b))
            if self.s.get('terminal_qualification'):
                b=self.I.read(self.s['terminal_qualification']);assembly.append(store('evidence/terminal-A.json',scrub(b),b))
                terminal=json.loads(b)
                for field in ('request','terminal_protocol_audit'):
                    pointer=terminal.get(field)
                    need(isinstance(pointer,dict) and pointer.get('sha256'),'ACTUAL_TERMINAL_POINTER_REQUIRED:'+field)
                    data=self.I.read(pointer);assembly.append(store('evidence/terminal-A-'+field+'.json',scrub(data),data))
            ns=(Path(__file__).resolve().parent/'AONLY-NAMESPACE.json').read_bytes()
            need(sha(ns)==self.s['namespace_sha256'],'FIXED_ALL266_519_NAMESPACE')
            assembly.append(store('evidence/AONLY-NAMESPACE.json',ns,ns))
            expected={i for p in plans for i in p['identities']};need(set(runs)<=expected,'NO_UNREGISTERED_A_TIMING')
            pending=sorted(expected-set(runs));cancelled=[h+'/'+j['id'] for h,p in self.plans.items() for j in p['value']['jobs'] if j['configuration']=='B']
            meta=dict(schema='vdot-timing-public-captures-v3',performance_scope='A_ONLY_VFEX0_266_V1',performance_roles=['A'],products_required=['A'],
                identity_key='plan_sha256/job',scope='intermediate' if pending else 'registered campaign',expected_runs=len(expected),observed_runs=len(runs),pending_jobs=pending,
                plans=plans,runs=runs,fixtures=fixtures,capsules=capsules,assembly=assembly,identical_retransmissions=self.duplicates,products=F.MODES,reference_sha256=F.REF,
                cancelled_B_timing_identities=cancelled,B_numerical_receipts_consumed=0,B_measurements_required=False,
                full_core_timing_acceptance_issued=False,originals_A_index='ORIGINALS-A.json',stage32_AB_carrier_replaced=False,VM_operations=0)
            mb=enc(meta);store('MANIFEST.json',mb)
        original_index=dict(schema='vdot-A-originals-index-v1',performance_roles=['A'],identity_key='plan_sha256/job',configuration='A',paired=False,
            source_state_sha256=self.s['source_state']['sha256'],owner_sha256=self.s['owner']['sha256'],independent_sha256=self.s['independent']['sha256'],
            timing=dict(path=archive.name,**desc(archive),manifest_sha256=sha(mb)),jobs=[dict(identity=k,configuration='A',plan_sha256=r['plan_sha256'],job=r['job'],
                fixture_sha256=r['fixture_sha256'],members=r['members'],source_origins=r['source_origins'],scheduler=r['scheduler']) for k,r in runs.items()],
            expected_A_runs=len(expected),observed_A_runs=len(runs),pending_A_jobs=pending,real_source_capsules=len(capsules),B_timing_required=False,
            numerical_acceptance_issued=False,formal33_A=False,stage32_AB_carrier_replaced=False)
        put(out/'ORIGINALS-A.json',original_index)
        # Full public member byte verification; raw/bin are exact originals.
        check=Archive(archive,sha(archive.read_bytes()));count=0
        for name,row in check.rows.items():
            b=check.read(name);count+=1
            if name.endswith(('.raw','.bin')):need(sha(b)==row['original_sha256'],'RAW_OR_LOAD_IMAGE_PROJECTED')
        put(out/'PACK-RECEIPT.json',dict(schema='vdot-A-evidence-pack-receipt-v1',status='REAL_A_ORIGINALS_AND_PUBLIC_INDEX_BYTES_PASS',
            timing=desc(archive),index=desc(out/'ORIGINALS-A.json'),members_checked=count,observed_A_runs=len(runs),expected_A_runs=len(expected),pending_A_runs=len(pending),
            actual_original_capsules=len(capsules),same_byte_duplicates=len(self.duplicates),performance_accepted=False,VM_operations=0,GitHub_writes=0))
        return original_index

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--input-root',type=Path,required=True);p.add_argument('--request',type=Path,required=True)
    p.add_argument('--request-sha256',required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    I,s=read_request(a.input_root,a.request,a.request_sha256);v=Producer(I,s).write(a.out)
    print(json.dumps(dict(status='REAL_A_ORIGINALS_AND_PUBLIC_INDEX_BYTES_PASS',observed_A_runs=v['observed_A_runs'],expected_A_runs=v['expected_A_runs'],
        pending_A_runs=len(v['pending_A_jobs']),timing=v['timing'],formal33_A=False,VM_operations=0),indent=2));return 0

if __name__=='__main__':
    try:raise SystemExit(main())
    except (ValueError,KeyError,OSError,TypeError,tarfile.TarError,zipfile.BadZipFile) as e:
        print(json.dumps(dict(status='A_EVIDENCE_PRODUCER_REJECTED',reason=str(e),formal33_A=False)),file=sys.stderr);raise SystemExit(2)
