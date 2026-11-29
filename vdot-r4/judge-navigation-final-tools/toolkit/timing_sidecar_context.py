#!/usr/bin/env python3
"""Attach exact VM context, real observe PLAN and historical runtime originals.

Writes a fresh ZIP only. Never executes ELF, native tools, VM or runtime context.
"""
import argparse,json,sys,tarfile,zipfile
from pathlib import Path,PurePosixPath
from final_common import *
import legacy_contract as L

SOURCE_SHA='78199d96d153b84199196422a29cb6f8c4c5da4273012cf7ae021e54f5b5b579'
SID=L.PINNED_LABEL
PREFIX='sidecars/'+SID

class MemoryArc:
    def __init__(self,manifest,payloads,original_zip):self.manifest,self.payloads,self.original_zip=manifest,payloads,original_zip
    def read(self,path):
        row=next(x for x in self.manifest['members'] if x['path']==path)
        b=self.payloads[path] if path in self.payloads else self.original_zip.read(path)
        need(sha(b)==row['sha256'] and len(b)==row['bytes'],'sidecar member identity');return b

def plan(a):
    tz=checked_zip(a.timing,a.timing_sha256);cz=checked_zip(a.calibration,a.calibration_sha256)
    tm=json.loads(tz.read('MANIFEST.json'));cm=json.loads(cz.read('MANIFEST.json'))
    need(tm['schema']=='vdot-timing-public-captures-v3','timing manifest v3 required')
    need(a.calibration_sha256==SOURCE_SHA,'exact audited historical projection source required')
    need(not any(s.get('id')==SID for s in tm.get('navigation_sidecars',[])),
         'historical sidecar already present; use the original unextended campaign ZIP for v2 assembly')
    pin(a.context,a.context_sha256);pin(a.observe_plan,a.observe_plan_sha256);pin(a.originals_tar,a.originals_sha256)
    need(a.originals_sha256==L.CAPSULE and cm['calibration_original_archive_sha256']==L.CAPSULE,'exact source capsule')
    original_context=a.context.read_bytes();original_plan=a.observe_plan.read_bytes()
    L.validate_context_plan(json.loads(original_context),json.loads(original_plan),a.context_sha256,a.observe_plan_sha256)
    sources={}
    for name,row in cm['files'].items():
        if not name.startswith('calibration/'):continue
        raw=cz.read(name);need(sha(raw)==row['sha256'] and len(raw)==row['bytes'],'audited source member SHA')
        sources[name]=(L.project(raw) if name.endswith('.json') else raw,row['original_sha256'],row['original_bytes'])
    need(len(sources)==6,'exact existing fixture/ELF and A/B receipt/raw source')
    fx=json.loads(sources['calibration/fixture.json'][0])
    need(sources['calibration/fixture.json'][1]==L.FIXTURE,'real observed fixture')
    # The host fixture directory remains read-only. Its bytes must still be
    # identical to the originally compiled inputs, never a guessed VM path.
    pin(a.observe_plan.parent/'fixture.json',L.FIXTURE)
    for name in ('thin.bin','flash-boot.bin'):
        p=a.observe_plan.parent/name;pin(p,fx['files'][name]['sha256']);raw=p.read_bytes();sources['calibration/'+name]=(raw,sha(raw),len(raw))
    runtime={}
    with tarfile.open(a.originals_tar,'r:*') as t:
        for m in t.getmembers():
            if m.isdir():continue
            need(m.isfile() and m.size<16*1024*1024,'historical tar regular bounded members')
            path=PurePosixPath(m.name);need(not path.is_absolute() and '..' not in path.parts,'safe original tar member')
            parts=path.parts;need(len(parts)==3 and parts[1] in L.RECEIPTS,'known actual historical run owner')
            name=parts[-1];need(name in ('receipt.json','observed.raw','run.log','launch.json','process-result.json','run.exit') or name.startswith('loader.'),'known historical runtime member')
            key='calibration/'+parts[1]+'/'+name;raw=t.extractfile(m).read();public=raw if name.endswith('.raw') else L.project(raw)
            if key in sources:
                need(sources[key][1]==sha(raw) and sources[key][0]==public,'source projection versus exact original tar')
            else:sources[key]=(public,sha(raw),len(raw))
            runtime.setdefault(parts[1],{})[name]=key
    need(set(runtime)==set(L.RECEIPTS) and all({'launch.json','process-result.json','run.log','run.exit','receipt.json','observed.raw'}<=set(v) for v in runtime.values()),'both complete retained runtime frames')
    sources['context/'+L.CONTEXT+'.json']=(L.project(original_context),L.CONTEXT,len(original_context))
    sources['plans/'+L.PLAN+'/PLAN.json']=(L.project(original_plan),L.PLAN,len(original_plan))
    collection=a.context.parent/'ORIGINAL-CONTEXTS.json';collection_sha=None
    if collection.is_file():
        collected=json.loads(collection.read_bytes());collection_sha=file_sha(collection)
        match=[r for r in collected['contexts'] if r['sha256']==L.CONTEXT]
        need(collected['status']=='EXACT_VM_LEGACY_CONTEXTS_DOWNLOADED' and len(match)==1
             and match[0]['bytes']==len(original_context) and match[0]['observe_plan_sha256']==L.PLAN,'actual context download collection identity')
    provenance=dict(schema='vdot-historical-context-plan-provenance-v1',original_context_sha256=L.CONTEXT,original_context_bytes=len(original_context),
        original_observe_plan_sha256=L.PLAN,original_observe_plan_bytes=len(original_plan),context_download_collection_sha256=collection_sha,
        original_capsule_sha256=L.CAPSULE,receipt_original_sha256=L.RECEIPTS,
        association='actual context compact_runtime.plans.observe -> ADAPTIVE-PLAN -> jobs -> fixture -> receipts',
        plain_PLAN_is_not_the_bound_observe_PLAN=True,
        original_placeholders_preserved=True,new_runtime_authorization=False,formal33_accepted=False,
        scheduler_states_not_in_original_tar=True)
    sources['CONTEXT-PLAN-PROVENANCE.json']=(jb(provenance),None,None)
    existing={}
    for group in [tm.get('assembly',[])]+[r['members'] for r in tm['runs'].values()]+[f['members'] for f in tm['fixtures'].values()]:
        for r in group:existing.setdefault((r['sha256'],r['bytes']),r)
    payloads={};members={}
    for name,(b,original_sha,original_bytes) in sources.items():
        if (sha(b),len(b)) in existing:
            row=existing[(sha(b),len(b))];need(tz.read(row['path'])==b,'existing sidecar alias bytes')
            members[name]=dict(row,sidecar_alias_of_existing=True)
        else:
            path=PREFIX+'/'+name;payloads[path]=b;members[name]=describe(path,b,original_sha,original_bytes)
    receipts=[]
    for job in sorted(L.RECEIPTS):
        role='A' if job=='matched-A-s1' else 'B';r=runtime[job]
        receipts.append(dict(identity=L.PLAN+'/'+job,job=job,configuration=role,
            receipt=members[r['receipt.json']],raw=members[r['observed.raw']],fixture=members['calibration/fixture.json'],ELF=members['calibration/thin.elf'],
            context=members['context/'+L.CONTEXT+'.json'],observe_plan=members['plans/'+L.PLAN+'/PLAN.json'],
            context_original_sha256=L.CONTEXT,observe_plan_original_sha256=L.PLAN,original_receipt_sha256=L.RECEIPTS[job],
            runtime_evidence=dict(launch=members[r['launch.json']],process=members[r['process-result.json']],log=members[r['run.log']],exit=members[r['run.exit']],
                loaders=[members[key] for name,key in r.items() if name.startswith('loader.')]),
            namespace='actual historical observe PLAN/job; excluded from registered campaign counts'))
    sidecar=dict(schema='vdot-navigation-historical-sidecar-v2',id=SID,context_bound=True,
        source_projection_asset_sha256=SOURCE_SHA,original_capsule_sha256=L.CAPSULE,context=members['context/'+L.CONTEXT+'.json'],
        observe_plan=members['plans/'+L.PLAN+'/PLAN.json'],provenance=members['CONTEXT-PLAN-PROVENANCE.json'],
        members=list(members.values()),receipts=receipts,campaign_runs_added=0,registered_denominator_changed=False,
        execution_performed=False,original_context_placeholders_preserved=True)
    L.validate_sidecar(MemoryArc(sidecar,payloads,tz),sidecar)
    path=PREFIX+'/MANIFEST.json';raw=jb(sidecar);payloads[path]=raw
    return tz,tm,payloads,sidecar,describe(path,raw)

def attach(a):
    tz,tm,payloads,sidecar,descriptor=plan(a)
    need(not a.out.exists() and a.out.resolve()!=a.timing.resolve(),'fresh output ZIP required')
    before={k:tm[k] for k in ('scope','expected_runs','observed_runs','pending_jobs')}
    for row in sidecar['members']:
        if not row.get('sidecar_alias_of_existing'):tm['assembly'].append({k:v for k,v in row.items() if k!='sidecar_alias_of_existing'})
    tm['assembly'].append(descriptor);tm.setdefault('navigation_sidecars',[]).append(dict(id=SID,manifest=descriptor))
    with zipfile.ZipFile(a.out,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as out:
        for n in tz.namelist():
            if n!='MANIFEST.json':write_member(out,n,tz.read(n))
        for n,b in payloads.items():write_member(out,n,b)
        write_member(out,'MANIFEST.json',jb(tm))
    with zipfile.ZipFile(a.out) as out:
        for n in tz.namelist():
            if n!='MANIFEST.json':need(out.read(n)==tz.read(n),'old public member modified')
        reread=json.loads(out.read('MANIFEST.json'));need(all(reread[k]==v for k,v in before.items()),'campaign scope/counts changed')
    return dict(status='NEW_ZIP_WITH_CONTEXT_BOUND_HISTORICAL_SIDECAR',bytes=a.out.stat().st_size,sha256=file_sha(a.out),
        context_original_sha256=L.CONTEXT,observe_plan_original_sha256=L.PLAN,context=sidecar['context'],observe_plan=sidecar['observe_plan'],
        added_members=len(payloads),old_members_unchanged=True,campaign_scope=tm['scope'],observed_runs=tm['observed_runs'],expected_runs=tm['expected_runs'],
        submission_eligible=False,formal33_accepted=False,VM_operations=0,new_DUT_runs=0)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for flag in ('timing','calibration','context','observe-plan','originals-tar'):p.add_argument('--'+flag,type=Path,required=True)
    p.add_argument('--timing-sha256',required=True);p.add_argument('--calibration-sha256',default=SOURCE_SHA)
    p.add_argument('--context-sha256',default=L.CONTEXT);p.add_argument('--observe-plan-sha256',default=L.PLAN);p.add_argument('--originals-sha256',default=L.CAPSULE)
    p.add_argument('--out',type=Path);p.add_argument('--plan',action='store_true');a=p.parse_args()
    try:
        if a.plan:
            tz,tm,files,sidecar,descriptor=plan(a);result=dict(status='CONTEXT_BOUND_SIDECAR_PLAN_ONLY',payload_members=len(files),sidecar=sidecar,new_DUT_runs=0)
        else:
            need(a.out is not None,'--out required');a.out=local(a.out);result=attach(a)
    except (ValueError,KeyError,OSError,tarfile.TarError,zipfile.BadZipFile) as e:
        print(json.dumps(dict(status='REJECTED_CONTEXT_PLAN_SIDECAR',reason=str(e),new_DUT_runs=0),ensure_ascii=False));return 2
    print(json.dumps(result,ensure_ascii=False,indent=2));return 0
if __name__=='__main__':raise SystemExit(main())
