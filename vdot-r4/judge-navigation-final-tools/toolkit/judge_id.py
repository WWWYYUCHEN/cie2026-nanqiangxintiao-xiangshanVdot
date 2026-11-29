#!/usr/bin/env python3
"""Offline entity navigation for all 266 signed configuration IDs. Python3.10+.

Shows archive members and hashes from a clean checkout. Optional local verify
and extract read already downloaded fixed-name assets; no network or native run.
"""
import argparse,csv,gzip,hashlib,html,io,json,os,re,struct,sys,zipfile
from pathlib import Path,PurePosixPath
from urllib.parse import quote

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
def need(ok,reason):
    if not ok:raise ValueError(reason)
def sha(b):return hashlib.sha256(b).hexdigest()
def file_sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):h.update(b)
    return h.hexdigest()
def local(p):
    v=str(Path(p).resolve())
    if os.name=='nt' and not v.startswith('\\\\?\\'):v='\\\\?\\UNC\\'+v[2:] if v.startswith('\\\\') else '\\\\?\\'+v
    return Path(v)
def read_index():
    lock=json.loads((HERE/'INDEX-LOCK.json').read_bytes());raw=(HERE/lock['index_file']).read_bytes()
    need(sha(raw)==lock['index_sha256'],'committed entity index SHA')
    expanded=gzip.decompress(raw);need(sha(expanded)==lock['expanded_index_sha256'],'expanded entity index SHA')
    index=json.loads(expanded);need(index['schema']=='vdot-review-entity-index-v3' and len(index['entities'])==266,'signed entity namespace')
    return index,lock
def resolve(index,ident):
    if ident in index['entities']:return index['entities'][ident]
    hits=[v for v in index['entities'].values() if v['design_ID']==ident]
    need(len(hits)==1,'unknown config ID/design ID');return hits[0]
def keys_for(value,index):
    keys=set()
    def scan(v):
        if isinstance(v,str) and v in index['links']:keys.add(v)
        elif isinstance(v,dict):
            for x in v.values():scan(x)
        elif isinstance(v,list):
            for x in v:scan(x)
    scan(value);return keys
class Assets:
    def __init__(self,index,folder):self.index=index;self.folder=local(folder);self.handles={};self.cache={}
    def get(self,key):
        if key in self.cache:return self.cache[key]
        row=self.index['links'][key];aid=row['asset'];a=self.index['asset_registry'][aid]
        if aid not in self.handles:
            p=self.folder/a['name'];need(p.is_file(),'MISSING_ASSET: '+a['name'])
            need(p.stat().st_size==a['bytes'] and file_sha(p)==a['sha256'],'asset SHA/size: '+a['name'])
            z=zipfile.ZipFile(p);need(len(z.namelist())==len(set(z.namelist())),'duplicate archive members')
            self.handles[aid]=z
        b=self.handles[aid].read(row['member']);need(len(b)==row['bytes'] and sha(b)==row['sha256'],'member SHA/size: '+row['member'])
        self.cache[key]=b;return b
def verify_entity(entity,store):
    counters=dict(functional_records=0,pruned_records=0,standard_candidates=0,timing_windows=0)
    repo_refs=entity['stage32'].get('repository_evidence',[])+entity['latency'].get('formal_provenance',{}).get('repository_certificate_refs',[])
    for ref in repo_refs:
        p=HERE/ref['repo_relative_path'];need(p.is_file() and file_sha(p)==ref['sha256'],'repository independent/download evidence SHA')
    if entity['stage32'].get('per_ID_acceptance'):
        r=entity['stage32']['per_ID_acceptance']
        need(r['config_id']==entity['config_id'] and r['candidate_AB_complete']=='True' and r['control_AB_complete']=='True','independent per-ID acceptance')
    fields=('completed_case','post_vstart','post_vl','post_vtype','post_vcsr','mcause','mepc','mtval','mstatus','trap_vstart','pre_vl','pre_vtype','pre_vcsr','pre_vstart')
    for r in entity['whole_core_functional']['records']:
        raw=store.get(r['raw']);b=raw[r['offset']:r['offset']+256]
        need(sha(b)==r['record_sha256'],'functional slice identity')
        need(list(struct.unpack_from('<14Q',b,128))==[r['CSR14'][k] for k in fields],'functional CSR14')
        counters['functional_records']+=1
    for r in entity['pruned_NEMU']['records']:
        b=store.get(r['raw'])[r['offset']:r['offset']+256];need(sha(b)==r['record_sha256'],'pruned slice identity');counters['pruned_records']+=1
    for r in entity['standard_baseline']['rows']:
        b=store.get(r['raw'])[r['raw_offset']:r['raw_offset']+r['raw_record_bytes']]
        need(sha(b)==r['raw_record_sha256'],'standard1075 actual raw slice')
        need(b[r['vd_byte_offset']:r['vd_byte_offset']+len(r['expected_vd'])//2].hex()==r['expected_vd'],'standard actual endpoint')
        n,steps,setup,exception=struct.unpack_from('<4Q',b,512)
        need((n,steps,exception)==(2,2,0),'standard actual N2 counter');counters['standard_candidates']+=1
    for r in entity['latency']['actual_raw_windows']:
        b=store.get(r['raw']);x=struct.unpack_from('<16Q',b,r['offset']+512);mask=(1<<64)-1
        need(((x[1]-x[0])&mask)==r['gross_cycles'] and ((x[3]-x[2])&mask)==r['actual_instret'],'timing raw cycle/instret')
        counters['timing_windows']+=1
    return counters
def show(index,lock,entity):
    refs=keys_for(entity,index)
    return dict(schema='vdot-review-one-ID-v3',status=index['status'],index_sha256=lock['index_sha256'],
        entity=entity,links={k:index['links'][k] for k in sorted(refs)},
        assets={k:v for k,v in index['asset_registry'].items() if k in {index['links'][n]['asset'] for n in refs}},
        still_missing=index['still_missing'],formal_acceptance_issued=False,new_native_execution=False)
def extract_entity(index,entity,store,out):
    out=local(out);need(not out.exists(),'fresh output directory required');out.mkdir(parents=True)
    links=[]
    for key in sorted(keys_for(entity,index)):
        row=index['links'][key];p=PurePosixPath(row['member'])
        need(not p.is_absolute() and '..' not in p.parts and '\\' not in str(p) and ':' not in str(p),'unsafe archived member')
        target=out/'assets'/row['asset']/p
        target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(store.get(key))
        link=Path(os.path.relpath(target,out)).as_posix()
        links.append('<li><a href="'+quote(link,safe='/._-')+'">'+html.escape(row['asset']+' / '+row['member'])+'</a></li>')
    repo_refs=entity['stage32'].get('repository_evidence',[])+entity['latency'].get('formal_provenance',{}).get('repository_certificate_refs',[])
    for ref in repo_refs:
        src=HERE/ref['repo_relative_path'];need(file_sha(src)==ref['sha256'],'repository proof before export')
        target=out/'repository'/ref['repo_relative_path'];target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(src.read_bytes())
        link=Path(os.path.relpath(target,out)).as_posix()
        links.append('<li><a href="'+quote(link,safe='/._-')+'">'+html.escape(ref['repo_relative_path'])+'</a></li>')
    (out/'ENTITY.json').write_text(json.dumps(entity,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    scope='Actual final received-evidence identities are bound to the owner and independent review; publication scope is recorded separately.' if entity['latency'].get('formal33') else 'Actual archived entity navigation draft. Formal stage3.3 and final download identity remain separate.'
    page='<!doctype html><meta charset="utf-8"><title>'+html.escape(entity['config_id'])+'</title><h1>'+html.escape(entity['design_ID']+' / '+entity['config_id'])+'</h1><p>'+scope+'</p><p>'+html.escape(entity['design']['static_uop_route'])+'</p><ul>'+''.join(links)+'</ul>'
    (out/'index.html').write_text(page,encoding='utf-8')
    return dict(status='EXTRACTED_ACTUAL_ENTITY_MEMBERS_DRAFT',ID=entity['design_ID'],config_id=entity['config_id'],files=len(links),index=str(out/'index.html'),formal=False,new_DUT_runs=0)
def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='action',required=True)
    s.add_parser('list')
    for name in ('where','show','links','verify','extract'):
        q=s.add_parser(name)
        if name=='verify':
            g=q.add_mutually_exclusive_group(required=True);g.add_argument('--id');g.add_argument('--all-ids',action='store_true')
        else:q.add_argument('--id',required=True)
        if name in ('verify','extract'):q.add_argument('--assets',type=Path,required=True)
        if name=='extract':q.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    try:
        index,lock=read_index()
        if a.action=='list':result=dict(status=index['status'],IDs=[dict(ID=v['design_ID'],config_id=k,latency=v['latency']['status']) for k,v in index['entities'].items()],counts=index['counts'])
        else:
            entities=list(index['entities'].values()) if a.action=='verify' and a.all_ids else [resolve(index,a.id)]
            if a.action=='where':
                e=entities[0];refs=keys_for(e,index)
                result=dict(status=index['status'],ID=e['design_ID'],config_id=e['config_id'],
                    stage2_page=index['links'][e['design']['page']],whole_core_records=len(e['whole_core_functional']['records']),
                    historical_CLI_records=len(e['historical_CLI']['records']),pruned_NEMU_records=len(e['pruned_NEMU']['records']),
                    direct_standard_candidates=e['standard_baseline']['original_catalog_candidates'],
                    stage32=e['stage32']['status'],independent32=e['stage32']['independent_review'],
                    latency_status=e['latency']['status'],adopted_samples=e['latency']['adopted_sample_rows'],
                    actual_raw_windows=e['latency']['raw_window_rows'],stage33='BOUND_TO_ACTUAL_OWNER_AND_REVIEW' if e['latency'].get('formal33') else 'PENDING',
                    asset_names=[v['name'] for k,v in index['asset_registry'].items() if k in {index['links'][key]['asset'] for key in refs}],
                    next_commands=['judge_id.py links --id '+e['design_ID'],
                        'judge_id.py verify --assets ASSET_DIRECTORY --id '+e['design_ID'],
                        'judge_id.py extract --assets ASSET_DIRECTORY --id '+e['design_ID']+' --out NEW_DIRECTORY'],
                    new_native_execution=False)
            elif a.action=='show':result=show(index,lock,entities[0])
            elif a.action=='links':result=[dict(link_key=k,**index['links'][k]) for k in sorted(keys_for(entities[0],index))]
            else:
                store=Assets(index,a.assets);counts=[]
                for entity in entities:
                    for key in keys_for(entity,index):store.get(key)
                    counts.append(verify_entity(entity,store))
                if a.action=='extract':result=extract_entity(index,entities[0],store,a.out)
                else:result=dict(status='ACTUAL_INDEXED_MEMBERS_AND_RAW_JOINS_PASS_DRAFT',IDs=len(entities),members=len(store.cache),
                    counts={k:sum(x[k] for x in counts) for k in counts[0]},index_sha256=lock['index_sha256'],formal=False,
                    scope='byte identities, indexed CSR/endpoints/counters; full semantic/native qualification stays with owner receipts',new_DUT_runs=0,VM_operations=0)
    except (ValueError,OSError,KeyError,struct.error,zipfile.BadZipFile) as e:
        result=dict(status='REJECTED',reason=str(e),new_DUT_runs=0);print(json.dumps(result,ensure_ascii=False));return 3 if 'MISSING_ASSET:' in str(e) else 2
    print(json.dumps(result,ensure_ascii=False,indent=2));return 0
if __name__=='__main__':raise SystemExit(main())
