#!/usr/bin/env python3
"""Recompute context-bound archived N8 samples with two pinned scalar models.

Stdlib host reader only. No SSH, ELF execution, compiler, GDB or native NEMU.
"""
import argparse,copy,json,re,struct,sys,zipfile
from pathlib import Path
from types import SimpleNamespace
from final_common import *
import legacy_contract as L
import navigate_id as N
import _aux_reader as A

SUPPLEMENT='0e5a01a485e9a7fccfc879186c246bcf7ef55bef22b6a615a0ea8f00e41cfeae'

def get_sidecar(arc):
    found=[s for s in arc.meta.get('navigation_sidecars',[]) if s['id']==L.PINNED_LABEL]
    need(len(found)==1,'one historical sidecar required')
    row=found[0]['manifest'];raw=arc.read(row['path']);need(sha(raw)==row['sha256'],'sidecar root hash')
    meta=json.loads(raw);need(meta['schema']=='vdot-navigation-historical-sidecar-v2','context-bound sidecar v2 required')
    return meta

def model_store(arc,meta,supplement,supplement_sha,external=()):
    need(supplement_sha==SUPPLEMENT,'exact already published auxiliary source asset required')
    z=checked_zip(supplement,supplement_sha);source=json.loads(z.read(A.PREFIX+'MANIFEST.json'));objects={}
    for row in source['members']:
        b=z.read(row['path']);need(len(b)==row['bytes'] and sha(b)==row['sha256'],'published auxiliary source SHA')
        if row['path'].startswith(A.PREFIX+'objects/'):objects[row['sha256']]=b
    names=['models/oracle.py','models/validation_oracle.py','models/adapter.py','models/compact_parse.py','models/finish.py',
           'source/catalog.json','source/image.elf','source/LIBRARY.json']
    entries={k:copy.deepcopy(source['entries'][k]) for k in names}
    def add(name,descriptor):
        b=arc.read(descriptor['path']);objects[sha(b)]=b
        entries[name]=dict(original_sha256=L.original(descriptor),original_bytes=descriptor.get('original_bytes',len(b)),
            public_sha256=sha(b),public_bytes=len(b),projection='unchanged' if sha(b)==L.original(descriptor) else 'public path projection')
    add('historical/context.json',meta['context']);add('historical/PLAN.json',meta['observe_plan'])
    for row in meta['receipts']:
        folder='historical/'+row['job'];add(folder+'/receipt.json',row['receipt']);add(folder+'/observed.raw',row['raw'])
        add('historical/fixture.json',row['fixture']);add('historical/thin.elf',row['ELF'])
        e=row['runtime_evidence']
        for key,name in [('launch','launch.json'),('process','process-result.json'),('log','run.log'),('exit','run.exit')]:add(folder+'/'+name,e[key])
        for loader in e['loaders']:add(folder+'/'+loader['path'].rsplit('/',1)[1],loader)
    required={v['public_sha256'] for v in entries.values()}-set(objects)
    for row in arc.index.values():
        if row['sha256'] in required:
            b=arc.read(row['path']);objects[sha(b)]=b;required.remove(sha(b))
    for path,digest in external:
        ez=checked_zip(path,digest)
        for item in ez.infolist():
            # The known external dependency is a small scalar Python oracle,
            # already shipped in the signed functional asset. No native or
            # large raw payload needs to be extracted or executed.
            if item.is_dir() or item.file_size>512*1024:continue
            if not item.filename.endswith('.py') and item.filename.rsplit('/',1)[-1] not in required:continue
            b=ez.read(item.filename);value=sha(b)
            if value in required:objects[value]=b;required.remove(value)
    need(not required,'frozen source objects unavailable: '+','.join(sorted(required)))
    store=A.Store(dict(source,entries=entries),objects)
    for name in entries:store.get(name)
    return store

def replay(arc,meta,store,selection=None):
    association=L.validate_sidecar(arc,meta)
    def code(key,namespace):
        scope=dict(namespace,__name__='pinned_historical_'+key.replace('/','_'));exec(compile(store.get(key),key,'exec'),scope);return scope
    O=SimpleNamespace(**code('models/oracle.py',{}));V=SimpleNamespace(**code('models/validation_oracle.py',{}))
    scope=code('models/adapter.py',{'O':O,'V':V});catalog=store.read(store.path('source/catalog.json'))
    need(len(catalog)==1075 and len({e['config_id'] for e in catalog})==266,'actual catalog closure')
    source=A.Image(store.path('source/image.elf'));binary=source.binary();need(sha(binary)==store.manifest['source_image_bin_sha256'],'source ELF/BIN identity')
    def fixture(path):
        f=store.read(path);need(f['schema']=='r4-compact-view-v1' and f['library']['sha256']==L.LIBRARY,'historical compact/library epoch')
        im=A.Image(store.pointer(f['files']['thin.elf']));need(sha(im.binary())==f['files']['thin.bin']['sha256'],'actual historical ELF/BIN')
        need(im.raw(0x8000000c,len(binary)-12)==binary[12:],'original algorithm base bytes unchanged')
        return f,None,im,catalog
    scope.update(need=need,struct=struct,read=store.read,fixture=fixture,sha_bytes=sha,MAGIC=0x523452554e54494d,re=re)
    exec(compile(store.get('models/compact_parse.py'),'models/compact_parse.py','exec'),scope)
    exec(compile(store.get('models/finish.py'),'models/finish.py','exec'),scope)
    reports=[];allrows=[];lineages={};warmups=0
    context=store.read(store.path('historical/context.json'))
    for binding in meta['receipts']:
        folder='historical/'+binding['job'];receipt=store.read(store.path(folder+'/receipt.json'));role=receipt['configuration']
        fxp=store.path('historical/fixture.json');f,_,im,_=fixture(fxp);raw=store.get(folder+'/observed.raw')
        launch=store.read(store.path(folder+'/launch.json'));process=store.read(store.path(folder+'/process-result.json'))
        argv=launch['actual_argv']
        need(context['products'][role]['emu']==receipt['emu'] and context['reference']==receipt['reference'],'exact context/receipt product pointer')
        need(argv.count('-C')==1 and argv[argv.index('-C')+1]==str(context['cycle_limit']) and argv.count('-s')==1 and argv[argv.index('-s')+1]=='1','context cycle limit and seed')
        for flag,name in [('-i','thin.bin'),('-F','flash-boot.bin')]:need(argv.count(flag)==1 and argv[argv.index(flag)+1].rsplit('/',1)[1]==name,'actual input argv')
        scope['finish'](context,role,f,A.Virtual(store,folder),argv,process)
        parsed=scope['parse'](fxp,raw,True,0,False);need(parsed['rows']==receipt['rows'],'all96 actual normalized rows equal archived receipt')
        ordered=f['records']
        for i,r in enumerate(ordered):
            if r['phase']!=1:continue
            need(i>0,'measured row has preceding warmup');prior=ordered[i-1]
            need(prior['phase']==0 and all(prior[k]==r[k] for k in ('config_id','candidate_index','role','N','sample_index','setup_expected','input_sha256','step_address','setup_address')),
                 'immediate same-N/role/candidate/input/setup warmup')
            warmups+=1
        rows=[dict(r,configuration=role) for r in parsed['rows']];allrows+=rows
        lineages[(role,sha(raw))]=(f,raw,im,rows)
        reports.append(dict(job=binding['job'],configuration=role,context_original_sha256=L.CONTEXT,observe_plan_original_sha256=L.PLAN,
            raw_sha256=sha(raw),ELF_original_sha256=f['files']['thin.elf']['sha256'],rows=len(rows),measured_rows=sum(r['phase']==1 for r in rows),
            parse_status=parsed['status'],successful_child_GOOD_capture_and_exact_reference_loader=True))
    paired={}
    for r in allrows:
        coord=tuple(r[k] for k in ('config_id','candidate','role','N','phase','sample_index'));paired.setdefault(coord,{})[r['configuration']]=r['ELF_sha256']
    need(len(allrows)==96 and len(paired)==48 and all(set(v)=={'A','B'} and v['A']==v['B'] for v in paired.values()),'all actual A/B same-ELF coordinates')
    adopted=[]
    if selection:
        for sample in selection['samples']:
            key=(sample['configuration'],sample['raw_artifact'].removeprefix('sha-'))
            if key not in lineages:continue
            f,raw,im,rows=lineages[key];offset=int(sample['raw_offset']);empty=int(sample['empty_raw_offset'])
            row=next(r for r in rows if r['record_offset']==offset);control=next(r for r in rows if r['record_offset']==empty)
            need(row['config_id']==control['config_id']==sample['config_id'] and row['N']==control['N']==int(sample['N'])
                 and row['sample_index']==control['sample_index']==int(sample['sample_index']) and row['phase']==control['phase']==1
                 and control['role']=='empty','actual adopted historical sample and matching empty')
            # The owner's VDOT selection uses the display candidate SUT;
            # its physical record is the custom role of the original fixture.
            # One canonical widen/empty window is shared by the candidate pool.
            need((sample['variant']=='RVV' and row['role']=='rvv' and row['candidate']==sample['candidate'])
                 or (sample['variant']=='VDOT' and row['role']=='custom' and sample['candidate']=='SUT'),
                 'adopted actual candidate and variant identity')
            need(sample['empty_raw_artifact']==sample['raw_artifact'],'adopted same raw empty')
            for k,value in [('raw_cycles',row['cycles']),('empty_cycles',control['cycles']),('net_cycles',row['cycles']-control['cycles']),
                            ('actual_instret',row['retired']),('expected_instret',row['expected_retired']),('setup_count',row['setup_entries'])]:
                need(int(sample[k])==value,'adopted historical '+k)
            rec=next(r for r in f['records'] if r['offset']==offset)
            need(sha(im.raw(rec['step_address'],4*rec['step_words']))==sample['body_sha256'] and
                 sha(im.raw(rec['setup_address'],4*rec['setup_words']) if rec['setup_words'] else b'')==sample['setup_sha256'],'adopted actual helper identity')
            need(sample['ELF_sha256']==f['files']['thin.elf']['sha256'],'adopted original ELF identity')
            adopted.append(dict(config_id=sample['config_id'],configuration=sample['configuration'],candidate=sample['candidate'],N=row['N'],sample_index=row['sample_index'],
                raw_sha256=key[1],raw_offset=offset,empty_raw_offset=empty,raw_cycles=row['cycles'],empty_cycles=control['cycles'],net_cycles=row['cycles']-control['cycles'],
                actual_instret=row['retired'],setup_entries=row['setup_entries'],context_original_sha256=L.CONTEXT,observe_plan_original_sha256=L.PLAN))
    return dict(schema='vdot-context-bound-historical-offline-replay-v2',status='ACTUAL_CONTEXT_PLAN_RUNTIME_AND_DUAL_ORACLE_REPLAY_PASS',
        association=association,actual_records=96,measured_records=48,warmup_records=48,matched_immediate_warmups=warmups,
        same_ELF_AB_coordinates=48,IDs=3,N=8,runs=reports,adopted_rows_recomputed=len(adopted),adopted=adopted,
        code_source_asset_sha256=SUPPLEMENT,scope='historical physical raw/CSR/counters/dual scalar oracles and adopted arithmetic; no new timing qualification',
        original_context_placeholders_preserved=True,new_authorization_issued=False,formal33_accepted=False,
        VM_operations=0,new_DUT_runs=0,new_NEMU_runs=0,new_builds=0)

def verify(a):
    arc=N.Archive(a.timing,a.timing_sha256);meta=get_sidecar(arc);store=model_store(arc,meta,a.supplement,a.supplement_sha256,a.asset)
    selection=None
    if a.selection:
        pin(a.selection,a.selection_sha256);selection=load(a.selection)
    result=replay(arc,meta,store,selection)
    result['timing_zip_sha256']=a.timing_sha256
    result['context_public_sha256']=meta['context']['sha256'];result['observe_plan_public_sha256']=meta['observe_plan']['sha256']
    result['external_assets']=[dict(sha256=digest,filename=Path(path).name) for path,digest in a.asset]
    return result
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--timing',type=Path,required=True);p.add_argument('--timing-sha256',required=True)
    p.add_argument('--supplement',type=Path,required=True);p.add_argument('--supplement-sha256',default=SUPPLEMENT)
    p.add_argument('--selection',type=Path);p.add_argument('--selection-sha256')
    p.add_argument('--asset',nargs=2,action='append',default=[],metavar=('ZIP','SHA256'),
                   help='additional locked source-object ZIP, read only')
    a=p.parse_args()
    try:result=verify(a)
    except (ValueError,KeyError,OSError,StopIteration,AssertionError,struct.error,zipfile.BadZipFile) as e:
        print(json.dumps(dict(status='REJECTED_HISTORICAL_REPLAY',reason=str(e),new_DUT_runs=0),ensure_ascii=False));return 2
    print(json.dumps(result,ensure_ascii=False,indent=2));return 0
if __name__=='__main__':raise SystemExit(main())
