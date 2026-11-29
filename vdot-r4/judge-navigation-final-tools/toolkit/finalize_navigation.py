#!/usr/bin/env python3
"""Prepare a NEW navigation projection from one actual final timing ZIP.

Consumes final owner/review/BUNDLE and retained download receipts. Never fetches,
publishes, modifies inputs or runs a target. Missing/partial inputs remain BLOCKED.
"""
import argparse,copy,csv,gzip,io,json,re,shutil,struct,sys,zipfile
from urllib.parse import quote,urlsplit,unquote
from pathlib import Path
from final_common import *
import navigate_id as N
import legacy_contract as L
import aonly_contract as AC

HERE=Path(__file__).resolve().parent
class Blocked(ValueError):pass
def require(v,reason):
    if not v:raise Blocked(reason)
def template():
    return dict(schema='vdot-final-navigation-aonly-request-v1',publication_stage='draft',
        repository='WWWYYUCHEN/cie2026-nanqiangxintiao-xiangshanVdot',
        performance_scope=AC.SCOPE,performance_roles=AC.ROLES,
        base_navigation=dict(path='base-navigation',lock_sha256=None),
        timing=None,materials_bundle=None,owner33=None,independent33=None,aonly_owner_alignment=None,download_receipt=None,
        assets={},certificate_download_bindings={},repository_download_receipt=None,prior_generation=None,
        instruction='Every file pointer is path/SHA/bytes, relative to --input-root. One final ZIP only. Nulls never imply approval.')
def parse_table(path):return list(csv.DictReader(io.StringIO(path.read_text(encoding='utf-8-sig')),delimiter='\t'))
def base_index(root,spec):
    folder=resolve(root,spec['path']);pin(folder/'INDEX-LOCK.json',spec['lock_sha256'])
    lock=load(folder/'INDEX-LOCK.json');p=folder/lock['index_file'];pin(p,lock['index_sha256'])
    b=gzip.decompress(p.read_bytes());need(sha(b)==lock['expanded_index_sha256'],'base expanded SHA')
    index=json.loads(b);need(len(index['entities'])==266,'base all266');return folder,index,lock
def final_scope(meta):
    AC.final_scope(meta)

def formal_materials(bundle,owner,review,owner_sha,*,review_sha=None,input_alignment=None):
    AC.formal_materials(bundle,owner,review,owner_sha,review_sha=review_sha,input_alignment=input_alignment)

def download_record(value,stage):
    require(value.get('status')=='COMPLETE_RELEASE_INDEPENDENT_DOWNLOAD_VERIFIED','actual complete retained download receipt required')
    require(isinstance(value.get('assets'),list) and value.get('release_id') and value.get('tag'),'download release identity missing')
    if stage=='public':
        require(value.get('draft') is False and re.fullmatch('[0-9a-f]{40}',value.get('tag_commit') or ''),'public receipt must have draft=false and actual tag commit')
    else:require(value.get('draft') is True,'draft preparation requires an actual draft receipt; use public mode for published bytes')
    rows={x['name']:x for x in value['assets']};require(len(rows)==len(value['assets']),'duplicate download names')
    return rows

def archive_rows(arc):
    """Actual registered runs plus explicitly declared historical sidecars."""
    result=[]
    for identity,run in arc.meta['runs'].items():
        need(identity==run['plan_sha256']+'/'+run['job'],'qualified PLAN/job identity')
        members={r['path'].split('/')[-1]:r for r in run['members']}
        fixture=next(r for r in arc.meta['fixtures'][run['fixture_sha256']]['members'] if r['path'].endswith('/fixture.json'))
        elf=next(r for r in arc.meta['fixtures'][run['fixture_sha256']]['members'] if r['path'].endswith('/thin.elf'))
        result.append(dict(identity=identity,receipt=members['receipt.json'],raw=members['observed.raw'],fixture=fixture,ELF=elf,
            family=run['family'],job=run['job'],original_capsule_sha256=run['original_capsule_sha256'],registered_run=True))
    for side in arc.meta.get('navigation_sidecars',[]):
        d=side['manifest'];b=arc.read(d['path']);need(sha(b)==d['sha256'],'sidecar manifest SHA')
        meta=json.loads(b);need(meta['schema']=='vdot-navigation-historical-sidecar-v2' and meta['registered_denominator_changed'] is False,'context-bound historical sidecar v2 required')
        for r in AC.historical_A_sidecar(arc,meta,L):
            for k in ('receipt','raw','fixture','ELF'):arc.read(r[k]['path'])
            result.append(dict(r,family='historical-sidecar',registered_run=False,
                original_capsule_sha256=meta['original_capsule_sha256']))
    return result

def rebuild_timing(index,arc,selection,strict=True):
    AC.selection(selection,strict=strict)
    if strict:final_scope(arc.meta)
    # No sidecar changes the registered scope. All final entity raw pointers,
    # including historical adopted windows, must resolve inside this one ZIP.
    entities=index['entities'];links=index['links'];lookup={};details={};elfcache={}
    def link(row):
        data=arc.read(row['path']);key=sha(('timing\0'+row['path']).encode())[:24]
        links[key]=dict(asset='timing',member=row['path'],bytes=len(data),sha256=sha(data),
            original_sha256=row.get('original_sha256',row['sha256']),original_bytes=row.get('original_bytes',len(data)))
        return key
    for e in entities.values():
        e['latency']['actual_raw_windows']=[]
        e['latency'].pop('adopted_historical_calibration_attached',None)
    for r in archive_rows(arc):
        raw=arc.read(r['raw']['path']);receipt=json.loads(arc.read(r['receipt']['path']));fixture=json.loads(arc.read(r['fixture']['path']))
        need(receipt.get('synthetic') is False and receipt.get('producer')=='whole-core-difftest','actual timing producer')
        role=receipt['configuration'];need(role=='A','B timing is outside final A-only intake');need(receipt['reference']['sha256']==arc.meta['reference_sha256'] and receipt['emu']['sha256']==arc.meta['products'][role],'same actual final reference/products')
        need(receipt['raw']['sha256']==sha(raw),'actual raw receipt binding')
        need(receipt['fixture']['sha256']==r['fixture'].get('original_sha256',r['fixture']['sha256']),'original fixture binding')
        lk=(role,sha(raw))
        if lk in lookup and lookup[lk]['identity']!=r['identity']:
            old=lookup[lk]
            need(old['receipt'].get('original_sha256',old['receipt']['sha256'])==r['receipt'].get('original_sha256',r['receipt']['sha256'])
                 and old['fixture'].get('original_sha256',old['fixture']['sha256'])==r['fixture'].get('original_sha256',r['fixture']['sha256']),
                 'ambiguous same raw/role lineage')
            continue  # byte-identical already registered historical capture
        lookup[lk]=r;details[r['identity']]=(raw,receipt,fixture)
        for x in receipt['rows']:
            need(x['config_id'] in entities,'unknown ID in actual final receipt')
            q=struct.unpack_from('<16Q',raw,x['record_offset']+512);mask=(1<<64)-1
            need(((q[1]-q[0])&mask)==x['cycles'] and ((q[3]-q[2])&mask)==x['retired'],'actual final counters')
            entities[x['config_id']]['latency']['actual_raw_windows'].append(dict(identity=r['identity'],role=role,candidate=x['candidate'],kind=x['role'],
                N=x['N'],phase=x['phase'],sample_index=x['sample_index'],raw=link(r['raw']),receipt=link(r['receipt']),fixture=link(r['fixture']),ELF=link(r['ELF']),
                offset=x['record_offset'],gross_cycles=x['cycles'],actual_instret=x['retired'],original_ELF_sha256=x['ELF_sha256'],
                fixture_original_sha256=receipt['fixture']['sha256'],registered_run=r['registered_run']))
            if not r['registered_run']:
                window=entities[x['config_id']]['latency']['actual_raw_windows'][-1]
                window['historical_context_binding']=dict(context=link(r['context']),observe_plan=link(r['observe_plan']),
                    context_original_sha256=L.CONTEXT,observe_plan_original_sha256=L.PLAN,
                    runtime_evidence={k:([link(d) for d in v] if isinstance(v,list) else link(v)) for k,v in r['runtime_evidence'].items()},
                    authorization_reused=False)
    missing=[];sample_counts={k:0 for k in entities};pairs={}
    for s in selection['samples']:
        key=(s['configuration'],s['raw_artifact'].removeprefix('sha-'))
        if key not in lookup:missing.append(dict(config_id=s['config_id'],role=key[0],raw_sha256=key[1]));continue
        r=lookup[key];raw,receipt,fx=details[r['identity']];offset=int(s['raw_offset']);empty=int(s['empty_raw_offset'])
        rec=next(x for x in fx['records'] if x['offset']==offset);er=next(x for x in fx['records'] if x['offset']==empty)
        need(rec['config_id']==er['config_id']==s['config_id'] and er['role']=='empty','same-ID empty match')
        need(rec['N']==er['N']==int(s['N']) and rec['phase']==er['phase']==1 and rec.get('sample_index',0)==er.get('sample_index',0)==int(s['sample_index']),'actual adopted N/phase/sample')
        q=N.raw_counter(raw,offset);e=N.raw_counter(raw,empty)
        need([q[k] for k in ('N','actual_entries','setup_entries','candidate_index','role_code','phase','vl','vtype','vstart','vcsr','done','record_id')]
             == [rec['N'],rec['N'],rec['setup_expected'],rec['candidate_index'],0 if rec['role']=='rvv' else 1,
                 1,rec['post_vl'],rec['post_vtype'],0,5,1,rec['id']], 'adopted raw counts/CSR/completion')
        need(e['N']==e['actual_entries']==rec['N'] and e['role_code']==2 and e['phase']==1 and e['done']==1,'actual empty counts/completion')
        for field,value in [('raw_cycles',q['cycles']),('empty_cycles',e['cycles']),('net_cycles',q['cycles']-e['cycles']),('actual_instret',q['instret']),('setup_count',q['setup_entries'])]:
            need(int(s[field])==value,'material/actual final RAM '+field)
        need(s['empty_raw_artifact']==s['raw_artifact'] and q['instret']==int(s['expected_instret'])==rec['expected_instret_delta_no_offset'],'actual empty and retired bound')
        expected_role='rvv' if s['variant']=='RVV' else 'custom';need(rec['role']==expected_role,'candidate role')
        if expected_role=='rvv':need(rec['candidate']==s['candidate'],'actual RVV candidate')
        identity=r['ELF'].get('original_sha256',r['ELF']['sha256']);need(identity==s['ELF_sha256'],'adopted original ELF')
        if identity not in elfcache:elfcache[identity]=N.ELF(arc.read(r['ELF']['path']))
        elf=elfcache[identity];body,_=elf.at(rec['step_address'],4*rec['step_words']);setup,_=elf.at(rec['setup_address'],4*rec['setup_words'])
        need(sha(body)==s['body_sha256'] and sha(setup)==s['setup_sha256'],'actual final helper body/setup')
        coord=(s['config_id'],s['candidate'],s['variant'],s['N'],s['sample_index'])
        pair=pairs.setdefault(coord,{});need(s['configuration'] not in pair,'duplicate adopted coordinate');pair[s['configuration']]=identity
        sample_counts[s['config_id']]+=1
    if strict:require(not missing,'adopted raw missing from single final ZIP; attach historical sidecar before freeze: '+json.dumps(missing[:2]))
    for pair in pairs.values():need(set(pair)=={'A'},'exactly one A observation at adopted coordinate')
    for ident,e in entities.items():
        m=[x for x in selection['matrix'] if x['config_id']==ident]
        if strict:
            require(len(m)==1 and {x['configuration'] for x in m}=={'A'} and all(x['actual_N'] for x in m),'all266 A-only matrix adopted rows')
            required=set(json.loads(m[0]['required_candidates']));actual={s['candidate'] for s in selection['samples'] if s['config_id']==ident and s['variant']=='RVV'}
            require(required==actual,'final adopted candidate pool differs from frozen requirements')
        e['latency'].update(status='FINAL_OWNER_AND_INDEPENDENT33_BOUND' if strict else 'ACTUAL_COMPONENT_INSPECTION_ONLY',
            matrix=m,performance_scope=AC.SCOPE,performance_roles=AC.ROLES,adopted_sample_rows=sample_counts[ident],adopted_raw_missing_from_snapshot=sum(x['config_id']==ident for x in missing),
            adopted_samples=[{k:v for k,v in s.items() if k!='source_owner'} for s in selection['samples'] if s['config_id']==ident],
            performance_tool='judge_id.py',registered_capture_reader='tools/navigate_id.py',
            registered_capture_reader_scope='registered PLAN/job only; historical sidecar is consumed by the entity index reader',
            material_selection_file='TIMING-SELECTION.final.json',
            raw_window_rows=len(e['latency']['actual_raw_windows']),formal33=strict,publication_acceptance_issued_by_generator=False)
    # Old calibration and old partial timing links are removed when no longer
    # referenced. No independent calibration release asset is needed.
    def refs(v):
        if isinstance(v,str):return {v} if v in links else set()
        if isinstance(v,dict):return set().union(*(refs(x) for x in v.values())) if v else set()
        if isinstance(v,list):return set().union(*(refs(x) for x in v)) if v else set()
        return set()
    used=refs(entities);index['links']={k:v for k,v in links.items() if k in used}
    used_assets={x['asset'] for x in index['links'].values()}
    index['asset_registry']={k:v for k,v in index['asset_registry'].items() if k in used_assets}
    return dict(registered_runs=len(arc.meta['runs']),historical_sidecar_receipts=sum(not r['registered_run'] for r in archive_rows(arc)),
                historical_context_original_sha256=L.CONTEXT if arc.meta.get('navigation_sidecars') else None,
                historical_observe_plan_original_sha256=L.PLAN if arc.meta.get('navigation_sidecars') else None,
                adopted_rows_checked=sum(sample_counts.values()),missing_adopted_rows=missing,one_timing_asset=True,
                separate_calibration_asset_needed='received32-calibration' in used_assets)

def descriptor_for(value,original_sha,public_sha,public_bytes):
    if isinstance(value,dict):
        if value.get('original_sha256')==original_sha and (value.get('sha256')==public_sha or value.get('public_sha256')==public_sha):
            if value.get('bytes',value.get('public_bytes'))==public_bytes:return True
        return any(descriptor_for(v,original_sha,public_sha,public_bytes) for v in value.values())
    return isinstance(value,list) and any(descriptor_for(v,original_sha,public_sha,public_bytes) for v in value)
def without_path_fields(v):
    if isinstance(v,dict):return {k:without_path_fields(x) for k,x in v.items() if k!='path'}
    if isinstance(v,list):return [without_path_fields(x) for x in v]
    return v
def certificate_ledger(spec,inputs,assets,paths,root,repository_receipt=None):
    ledger=[];pending=[];repo_sources={}
    for role in ('owner33','independent33','materials_bundle','aonly_owner_alignment'):
        p=inputs[role];record=dict(role=role,verified_original_input_sha256=file_sha(p),verified_original_bytes=p.stat().st_size,
            download_status='LOCAL_INPUT_VERIFIED_NO_DOWNLOAD_CARRIER_ASSERTED')
        binding=spec.get('certificate_download_bindings',{}).get(role)
        if binding and binding.get('source')=='repository':
            require(repository_receipt is not None,'actual repository download receipt missing')
            matches=[x for x in repository_receipt['files'] if x['path']==binding['repository_path']]
            require(len(matches)==1,'certificate repository path must have one actual file receipt')
            row=matches[0];actual=resolve(root,row['downloaded_path']);pin(actual,row['sha256'],row['bytes'])
            if row['sha256']!=record['verified_original_input_sha256']:
                require(row.get('original_sha256')==record['verified_original_input_sha256'],'repository projected certificate original identity')
                require(without_path_fields(load(actual))==without_path_fields(load(p)),
                        'repository file is not the complete certificate with only path projection; an overview is not its original')
            repo_sources[role]=actual
            record.update(download_status='ACTUAL_DOWNLOADED_REPOSITORY_FILE_VERIFIED',repository_commit=repository_receipt['commit'],
                repository_path=row['path'],downloaded_member_sha256=row['sha256'],downloaded_member_bytes=row['bytes'])
        elif binding:
            aid=binding['asset'];require(aid in assets,'certificate carrier not in actual asset/download set')
            with zipfile.ZipFile(paths[aid]) as z:
                b=z.read(binding['member']);public_sha=sha(b)
                if public_sha!=record['verified_original_input_sha256']:
                    require(binding.get('manifest_member'),'projected certificate needs carrier manifest mapping')
                    m=json.loads(z.read(binding['manifest_member']))
                    require(descriptor_for(m,record['verified_original_input_sha256'],public_sha,len(b)),'downloaded original/public certificate descriptor mismatch')
            record.update(download_status='ACTUAL_DOWNLOADED_CARRIER_MEMBER_VERIFIED',carrier_asset=assets[aid]['name'],carrier_asset_sha256=assets[aid]['sha256'],
                downloaded_member=binding['member'],downloaded_member_sha256=public_sha,downloaded_member_bytes=len(b))
        else:pending.append(role)
        ledger.append(record)
    return ledger,pending,repo_sources

def generate(a):
    pin(a.request,a.request_sha256);spec=load(a.request);AC.tag(spec);require(spec.get('schema')=='vdot-final-navigation-aonly-request-v1','request schema')
    needed=('timing','materials_bundle','owner33','independent33','aonly_owner_alignment','download_receipt')
    missing=[k for k in needed if not spec.get(k)]
    require(not missing,'missing actual final inputs: '+', '.join(missing))
    root=local(a.input_root);base,index,baselock=base_index(root,spec['base_navigation'])
    paths={k:read_spec(root,spec[k]) for k in needed}
    arc=N.Archive(paths['timing'],spec['timing']['sha256']);final_scope(arc.meta)
    require(arc.meta['reference_sha256']==index['received_stage32']['same_reference_sha256'],
            'final timing reference differs from accepted stage3.2 epoch; separate qualification required')
    bundle=load(paths['materials_bundle']);owner=load(paths['owner33']);review=load(paths['independent33'])
    formal_materials(bundle,owner,review,spec['owner33']['sha256'],review_sha=spec['independent33']['sha256'],input_alignment=load(paths['aonly_owner_alignment']))
    mroot=paths['materials_bundle'].parent
    for name,row in bundle['files'].items():pin(resolve(mroot,name),row['sha256'])
    feed=load(mroot/'MATERIALS-FEED.json');AC.feed(feed)
    require(feed['formal33'] is True and feed['acceptance']['sealed'] is True and feed['acceptance']['full_matrix'] is True and feed['acceptance']['status']=='PASS','sealed final material feed')
    require(feed['owner']['sha256']==spec['owner33']['sha256'],'feed same owner')
    matrices=parse_table(mroot/'MATRIX-266-A.tsv');samples=parse_table(mroot/'SAMPLES.tsv')
    require(len(matrices)==266 and {r['config_id'] for r in matrices}==set(index['entities']),'same final all266 namespace')
    selection=dict(schema=AC.SELECTION,performance_scope=AC.SCOPE,performance_roles=AC.ROLES,source_bundle_sha256=spec['materials_bundle']['sha256'],source_bundle_status=bundle['status'],
        source_owner_sha256=spec['owner33']['sha256'],formal33=True,IDs=list(index['entities']),
        source_tables={n:bundle['files'][n]['sha256'] for n in ('MATRIX-266-A.tsv','SAMPLES.tsv')},
        matrix=[{k:v for k,v in x.items() if k!='source_owner'} for x in matrices],samples=samples)
    stat=rebuild_timing(index,arc,selection,strict=True)
    require(not stat['separate_calibration_asset_needed'],'all timing lineage must live in the single final timing ZIP')
    stage=spec.get('publication_stage','draft');require(stage in ('draft','public'),'publication_stage draft/public required')
    download=load(paths['download_receipt']);download_rows=download_record(download,stage)
    if stage=='public':
        require(spec.get('prior_generation'),'public transition requires the actual previous draft FINAL-INTAKE receipt')
        prior=load(read_spec(root,spec['prior_generation']))
        require(prior.get('status')=='FINAL_EVIDENCE_IDENTITY_BOUND_DRAFT','actual generated final-draft intake required')
        for key,role in [('final_timing_sha256','timing'),('final_bundle_sha256','materials_bundle'),('owner33_sha256','owner33'),('independent33_sha256','independent33'),('aonly_owner_alignment_sha256','aonly_owner_alignment')]:
            require(prior[key]==spec[role]['sha256'],'draft/public immutable final input changed: '+role)
        require(prior['publication']['release_id']==download['release_id'] and prior['publication']['tag']==download['tag'],
                'draft/public release identity changed')
    newassets={};assetpaths={}
    for aid,old in index['asset_registry'].items():
        pointer=spec['timing'] if aid=='timing' else spec.get('assets',{}).get(aid)
        require(pointer is not None,'local actual asset pointer missing: '+aid)
        path=read_spec(root,pointer);name=pointer.get('name',old['name'])
        require(name in download_rows,'asset absent from actual download receipt: '+name)
        row=download_rows[name];require(row['sha256']==pointer['sha256'] and row['bytes']==path.stat().st_size and row.get('id'),'actual download identity/bytes: '+name)
        public_url=None
        if stage=='public':
            repository=spec.get('repository','');require(re.fullmatch('[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repository),'canonical repository identity required')
            if download.get('repository'):require(download['repository']==repository,'download repository mismatch')
            public_url='https://github.com/'+repository+'/releases/download/'+quote(download['tag'],safe='')+'/'+quote(name,safe='')
        newassets[aid]=dict(id=aid,name=name,bytes=row['bytes'],sha256=row['sha256'],asset_id=row['id'],release_id=download['release_id'],
            draft=download['draft'],download_status='actual retained '+stage+' download and local bytes verified',public_url=public_url,
            url_scope='canonical tag link derived from public receipt; no network probe by generator' if public_url else 'draft has no final public URL claim')
        assetpaths[aid]=path
    # Additional signed-certificate carriers may be outside the entity payload
    # set; they are still pinned to this same download receipt.
    for aid,pointer in spec.get('assets',{}).items():
        if aid in newassets:continue
        path=read_spec(root,pointer);name=pointer['name'];require(name in download_rows,'extra carrier download missing')
        r=download_rows[name];require(r['sha256']==pointer['sha256'] and r['bytes']==path.stat().st_size,'extra carrier identity')
        newassets[aid]=dict(id=aid,name=name,sha256=r['sha256'],bytes=r['bytes'],asset_id=r['id'],release_id=download['release_id'],draft=download['draft'])
        assetpaths[aid]=path
    repository_receipt=None
    if spec.get('repository_download_receipt'):
        repository_receipt=load(read_spec(root,spec['repository_download_receipt']))
        require(repository_receipt.get('status')=='ACTUAL_REPOSITORY_FILES_INDEPENDENTLY_DOWNLOADED_VERIFIED'
                and re.fullmatch('[0-9a-f]{40}',repository_receipt.get('commit') or '')
                and repository_receipt.get('repository')==spec.get('repository'),'actual repository files receipt identity')
        if stage=='public':require(repository_receipt['commit']==download['tag_commit'],'public certificate repository must match actual tag commit')
    ledger,unbound,repo_sources=certificate_ledger(spec,paths,newassets,assetpaths,root,repository_receipt)
    if stage=='public':require(not unbound,'public certificate download carriers still missing: '+', '.join(unbound))
    certificate_links={}
    for row in ledger:
        if row['download_status']!='ACTUAL_DOWNLOADED_CARRIER_MEMBER_VERIFIED':continue
        aid=spec['certificate_download_bindings'][row['role']]['asset'];member=row['downloaded_member']
        key=sha((aid+'\0'+member).encode())[:24]
        index['links'][key]=dict(asset=aid,member=member,bytes=row['downloaded_member_bytes'],sha256=row['downloaded_member_sha256'],
            original_sha256=row['verified_original_input_sha256'],original_bytes=row['verified_original_bytes'])
        certificate_links[row['role']]=key
    for entity in index['entities'].values():
        entity['latency']['formal_provenance']=dict(owner33_sha256=spec['owner33']['sha256'],independent33_sha256=spec['independent33']['sha256'],
            bundle_sha256=spec['materials_bundle']['sha256'],aonly_owner_alignment_sha256=spec['aonly_owner_alignment']['sha256'],downloaded_certificate_links=certificate_links,
            repository_certificate_refs=[dict(repo_relative_path='evidence/final/'+role+'.json',sha256=file_sha(p),original_sha256=spec[role]['sha256']) for role,p in repo_sources.items()],
            download_ledger='CERTIFICATE-DOWNLOAD-SHAS.json')
    # The result is always a NEW derived projection. A public receipt may point
    # to an already frozen commit; do not rewrite that commit to contain itself.
    output=local(a.out);require(not output.exists(),'fresh output directory required')
    require(not output.is_relative_to(base) and not base.is_relative_to(output),'output must be isolated from the base')
    index['asset_registry']=newassets;index['status']='FINAL_EVIDENCE_IDENTITY_BOUND_'+stage.upper()
    index['performance_scope']=AC.SCOPE;index['performance_roles']=AC.ROLES
    index['material_snapshot']=dict(original_bundle_sha256=spec['materials_bundle']['sha256'],owner_sha256=spec['owner33']['sha256'],status='FORMAL_READY',formal33=True)
    index['counts'].pop('numeric_preview_IDs',None)
    index['counts'].update(timing_captures=arc.meta['observed_runs'],timing_expected=arc.meta['expected_runs'],timing_pending=0,numeric_final_IDs=266,adopted_material_raw_missing=0)
    index['still_missing']=['public download transition and signed-input download carriers'] if stage=='draft' else []
    index['publication']=dict(stage=stage,release_id=download['release_id'],tag=download['tag'],draft=download['draft'],tag_commit=download.get('tag_commit'),
        source_receipt_sha256=spec['download_receipt']['sha256'],certificate_carriers_pending=unbound,
        derived_projection_of_received_evidence=True,published_tree_not_modified=True)
    output.mkdir(parents=True)
    # Copy non-timing repository sidecars, preserving exact signed bytes. This
    # leaves previously frozen base/index/receipts untouched.
    for p in base.rglob('*'):
        if p.is_file() and p.relative_to(base).parts[0]=='evidence':
            dest=output/p.relative_to(base);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest)
    for role,p in repo_sources.items():
        dest=output/'evidence/final'/(role+'.json');dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest)
    for name in ('judge_id.py','navigate_id.py'):
        dest=output/name if name=='judge_id.py' else output/'tools'/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(HERE/name,dest)
    for name in ('legacy_contract.py','verify_historical_sidecar.py','_aux_reader.py','final_common.py','aonly_contract.py','legacy_sidecar_A_export.py','AONLY-CONTRACT.json','aonly_release_contract.py','AONLY-NAMESPACE.json'):
        shutil.copyfile(HERE/name,output/'tools'/name)
    raw=jb(index);compressed=gzip.compress(raw,mtime=0);(output/'ENTITY-INDEX.json.gz').write_bytes(compressed)
    put(output/'INDEX-LOCK.json',dict(schema='vdot-entity-index-lock-v3',index_file='ENTITY-INDEX.json.gz',index_sha256=sha(compressed),expanded_index_sha256=sha(raw),
        source_final_timing_sha256=spec['timing']['sha256'],material_selection_sha256=sha(jb(selection))))
    put(output/'TIMING-SELECTION.final.json',selection);put(output/'CERTIFICATE-DOWNLOAD-SHAS.json',dict(inputs=ledger,carrier_missing=unbound,
        no_local_input_mislabeled_as_downloaded=True))
    intake=dict(status=index['status'],base_index_sha256=baselock['index_sha256'],request_sha256=a.request_sha256,
        final_timing_sha256=spec['timing']['sha256'],final_bundle_sha256=spec['materials_bundle']['sha256'],owner33_sha256=spec['owner33']['sha256'],independent33_sha256=spec['independent33']['sha256'],aonly_owner_alignment_sha256=spec['aonly_owner_alignment']['sha256'],
        download_receipt_sha256=spec['download_receipt']['sha256'],prior_generation_sha256=spec.get('prior_generation',{}).get('sha256') if spec.get('prior_generation') else None,
        timing=stat,publication=index['publication'],certificate_downloads_pending=unbound,
        generator_issued_semantic_acceptance=False,VM_operations=0,new_DUT_runs=0,new_builds=0,network_operations=0)
    (output/'.gitattributes').write_text('* -text\n',encoding='utf-8')
    for name,rows in [('LINKS.tsv',[dict(link_key=k,asset_name=newassets[v['asset']]['name'],**v) for k,v in index['links'].items()]),
                      ('IDS.tsv',[dict(ID=v['design_ID'],config_id=k,stage32=v['stage32']['independent_review'],stage33='BOUND_TO_ACTUAL_OWNER_AND_REVIEW',adopted_samples=v['latency']['adopted_sample_rows']) for k,v in index['entities'].items()])]:
        s=io.StringIO();w=csv.DictWriter(s,fieldnames=list(rows[0]),delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(rows);(output/name).write_text(s.getvalue(),encoding='utf-8')
    (output/'README.md').write_text('Final received-evidence navigation projection.\n\nUse judge_id.py where --id E193. Read FINAL-INTAKE.json and CERTIFICATE-DOWNLOAD-SHAS.json for exact source and download scope. This generator never publishes or rewrites the referenced commit.\n',encoding='utf-8')
    intake['output_files']={p.relative_to(output).as_posix():dict(bytes=p.stat().st_size,sha256=file_sha(p)) for p in sorted(output.rglob('*')) if p.is_file()}
    put(output/'FINAL-INTAKE.json',intake)  # completeness marker is written last
    return dict(status=index['status'],final_timing_sha256=spec['timing']['sha256'],one_timing_asset=True,separate_calibration_asset=False,
        certificate_carriers_pending=unbound,derived_only=True,publication_performed=False,new_DUT_runs=0)

def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='action',required=True)
    q=s.add_parser('template');q.add_argument('--out',type=Path)
    q=s.add_parser('generate');q.add_argument('--input-root',type=Path,required=True);q.add_argument('--request',type=Path,required=True);q.add_argument('--request-sha256',required=True);q.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    try:
        if a.action=='template':result=template();put(a.out,result) if a.out else None
        else:result=generate(a)
    except Blocked as e:print(json.dumps(dict(status='BLOCKED_ACTUAL_FINAL_INPUTS',reason=str(e),submission_asset_generated=False,new_DUT_runs=0),ensure_ascii=False));return 3
    except (ValueError,KeyError,OSError,StopIteration,struct.error,zipfile.BadZipFile) as e:print(json.dumps(dict(status='REJECTED_INPUT_IDENTITY',reason=str(e),new_DUT_runs=0),ensure_ascii=False));return 2
    print(json.dumps(result,ensure_ascii=False,indent=2));return 0
if __name__=='__main__':raise SystemExit(main())
