#!/usr/bin/env python3
"""Light metadata intake only. No native validation or latency recomputation."""
import argparse,hashlib,json,sys
from pathlib import Path,PurePosixPath
sys.path.insert(0,str(Path(__file__).resolve().parent/'toolkit'))
from final_common import pin,load,need,put,file_sha,resolve,local
from final_schema_contract import independent33_shape,require_independent33
from aonly_release_contract import A_CERT

def scan(root,s):
    observations={};blocked=[]
    def read(role):
        d=s.get(role)
        if not d:blocked.append(dict(code='MISSING_ACTUAL_INPUT',role=role));return None,None
        path=resolve(root,d['path']);pin(path,d['sha256'],d.get('bytes'));return path,load(path)
    def hold(code,**extra):blocked.append(dict(code=code,**extra))
    owner_path,owner=read('owner33');review_path,review=read('independent33');bundle_path,bundle=read('materials_bundle')
    owner_sha=file_sha(owner_path) if owner_path else None
    if owner:
        if owner.get('schema')=='r4-A-only-266-numeric-v1':
            need(owner['configuration']=='A' and owner['hardware']=='VFEX0' and owner['IDs']==266 and owner['required_candidates']==519
                and owner['B_required'] is False and owner['B_performance_cancelled'] is True and owner['synthetic'] is False,'actual A-only owner scope')
            observations['owner33']=dict(schema=owner['schema'],sha256=owner_sha,configuration='A',IDs=266,candidates=519,
                numeric_ready_IDs=owner['numeric_ready_IDs'],unresolved_IDs=owner['unresolved_IDs'],formal33_A=owner['formal33_A'],
                source_kind='actual A-only numeric owner; not automatically terminal qualification')
            if not(owner['numeric_ready_IDs']==266 and owner['unresolved_IDs']==0):
                hold('ACTUAL_A_ONLY_TERMINAL_OWNER_PENDING',actual_numeric_IDs=owner['numeric_ready_IDs'])
        else:
            need(owner['schema']=='r4-adaptive-519-matrix-v2' and owner['producer']=='whole-core-difftest' and owner['synthetic'] is False,'actual owner schema/producer')
            observations['owner33']=dict(schema=owner['schema'],sha256=owner_sha,legacy_joint_AB_numeric_IDs=owner['numeric_ready_IDs'],
                A_only_numeric_count_not_inferred=True,status=owner['status'])
            hold('A_ONLY_OWNER_RECEIPT_REQUIRED_OLD_AB_OWNER_IS_HISTORICAL')
    if review and owner:
        shape=independent33_shape(review,owner_sha);observations['independent33']=shape
        if review.get('schema')!=A_CERT:hold('A_ONLY_REVIEW_REQUIRED_OLD_AB_REVIEW_IS_HISTORICAL')
        alignment_path,alignment=read('aonly_owner_alignment') if review.get('schema')==A_CERT else (None,None)
        try:require_independent33(review,owner_sha,lambda ok,msg:need(ok,msg),aonly_alignment=alignment,review_sha=file_sha(review_path))
        except ValueError as e:hold('INDEPENDENT33_NOT_ACCEPTED',reason=str(e))
    if bundle and owner:
        need(bundle['schema'] in ('vdot-r4-materials-bundle-v3','vdot-r4-materials-bundle-aonly-v1') and bundle['source_owner']['sha256']==owner_sha,'actual BUNDLE/owner identity')
        if bundle.get('timingConfiguration')!='A' and bundle.get('performance_roles')!=['A']:hold('EXPLICIT_A_ONLY_BUNDLE_SCOPE_PENDING')
        observations['materials_bundle']=dict(schema=bundle['schema'],status=bundle['status'],formal33=bundle['formal33'])
        if not(bundle['formal33'] is True and bundle['status']=='FORMAL_READY'):hold('FORMAL_BUNDLE_PENDING')
    collector_path,collector=read('native_collector')
    if collector:
        need(collector['status']=='HOST_NATIVE_ARCHIVES_AND_REPLAY_VERIFIED','actual native collector status')
        roles=collector['roles'];need(isinstance(roles,list),'actual collector roles is list, not role-keyed map')
        byrole={r['role']:r for r in roles};need(len(byrole)==len(roles),'duplicate native role')
        need(collector['source_canonical_sha256']=='4a56971a8fe96534ddbf4579f55fdb12f0b8aa88348042579fbd880a0f04f977','native source epoch')
        refs={r['reference_sha256'] for r in roles};need(len(refs)==1,'native A/B must share one newly compiled reference')
        need(all(r['rows']==828 and r['IDs']==266 and r['RTL_members']>0 for r in roles),'native collector scoped replay grid')
        observations['native_collector']=dict(status=collector['status'],job=collector['job'],exit=collector['exit'],
            completed_roles=collector['completed_roles'],selected_roles=collector['selected_roles'],roles=list(byrole),reference_sha256=next(iter(refs)),
            reference_compile_sha256=collector['reference_compile_sha256'],same_as_historical_timing_reference_required=False)
        if not(collector['exit']==0 and set(collector['completed_roles'])==set(collector['selected_roles'])==set(byrole)=={'A','B'}):hold('NATIVE_B_OR_BOTH_ROLE_COLLECTION_PENDING')
        for role,r in byrole.items():
            for field in ('archive_sha256','archive_verification_sha256','replay_sha256','raw_sha256','emu_sha256','reference_sha256'):
                need(isinstance(r[field],str) and len(r[field])==64,'native collector field '+field)
    report_path,report=read('report_index')
    if report:
        # DELIVERY08 uses flat Word/PDF SHA keys; REVIEW-DELIVERY uses outputs[].
        if (report.get('status')=='PASS_CURRENT_DOCX_BOUND_NATIVE_PDF_DELIVERY' or report.get('schema')=='vdot-renderable-review-style-inputs-v1') and 'artifacts' in report:
            outputs=[];need({r['stage'] for r in report['artifacts']}=={2,3},'both stage2 and stage3 renderable inputs retained')
            for artifact in report['artifacts']:
                for kind in ('DOCX','PDF'):
                    source=Path(artifact[kind]);path=local(source) if source.is_absolute() else resolve(root,artifact[kind]);need(path.is_relative_to(root.resolve()),'report input outside frozen root')
                    pin(path,artifact[kind+'_sha256']);outputs.append(dict(stage=artifact['stage'],kind=kind,sha256=file_sha(path)))
            adopted=report.get('formal_A_performance_numbers_adopted',0)>0;edition=report.get('edition') or 'current DOCX/PDF renderable inputs'
            need(report.get('B_performance_numbers_adopted',0)==0,'no B performance adoption')
            observations['report_style_inputs']=dict(renderable=True,formal33_adopted=False,
                source='actual DOCX-bound native PDF delivery; renderability is not performance signoff')
        elif all(k in report for k in ('Word','PDF','Word_sha256','PDF_sha256','formal_stage33_accepted')):
            base=resolve(root,s['report_root']);outputs=[]
            for key in ('Word','PDF'):
                path=resolve(base,report[key]);pin(path,report[key+'_sha256']);outputs.append(dict(kind=key,sha256=file_sha(path)))
            adopted=report['formal_stage33_accepted'];edition=report['edition']
        elif 'outputs' in report:
            base=resolve(root,s['report_root']);outputs=[]
            for row in report['outputs']:
                path=resolve(base,row['path']);pin(path,row['sha256'],row['bytes']);outputs.append(dict(path=row['path'],sha256=file_sha(path)))
            adopted=report.get('formal_Goal_completed') is True;edition=report['edition']
        else:raise ValueError('actual report index schema unsupported; do not infer final document acceptance')
        observations['report_index']=dict(edition=edition,status=report['status'],outputs=outputs,formal33_adopted=adopted)
        if not adopted:hold('FINAL_REPORT33_ADOPTION_AND_NATIVE_PAGE_QA_PENDING')
        if not s.get('report_owner_adoption_receipt'):hold('FINAL_REPORT_SAME_OWNER_SHA_ADOPTION_RECEIPT_MISSING')
    ppt_path,ppt=read('ppt_index')
    if ppt:
        need(ppt['schema']=='VDOT_PPT_R4_SELECTED_ONLY','actual PPT index schema');base=resolve(root,s['ppt_root'])
        selected=ppt['selected'];need({r['edition'] for r in selected}=={'selection','finals'} and len(selected)==2,'actual two selected decks')
        decks=[]
        for row in selected:
            path=resolve(base,row['relativePath']);pin(path,row['sha256']);decks.append(dict(edition=row['edition'],sha256=file_sha(path),slides=row['slides']))
        perf=ppt['performance33'];gate=ppt['acceptance']['formalCoreTiming33']
        observations['ppt_index']=dict(schema=ppt['schema'],status=ppt['status'],decks=decks,competitionFinalSelected=ppt['competitionFinalSelected'],
            qualifiedDataEnabled=perf['qualifiedDataEnabled'],performance_owner_sha256=perf.get('ownerReceiptSha256'),formal_timing_status=gate['status'])
        if not(ppt['competitionFinalSelected'] is True and perf['qualifiedDataEnabled'] is True and perf.get('ownerReceiptSha256')==owner_sha):
            hold('FINAL_BOTH_PPT33_ADOPTION_AND_NATIVE_PAGE_QA_PENDING')
    return dict(schema='vdot-actual-release-schema-inspection-v1',status='ACTUAL_SCHEMAS_PARSED_FINAL_EVIDENCE_BLOCKED' if blocked else 'ACTUAL_SCHEMA_FIELDS_READY_MAIN_SIGNOFF_STILL_REQUIRED',
        observed=observations,blocked=blocked,final_release_accepted=False,new_semantic_signoff=False,
        numeric_recompute_executed=False,native_validation_executed=False,VM_operations=0,network_requests=0,GitHub_writes=0)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--input-root',type=Path,required=True);p.add_argument('--request',type=Path,required=True)
    p.add_argument('--request-sha256',required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    pin(a.request,a.request_sha256);s=load(a.request);need(s['schema']=='vdot-release-schema-inspection-request-v1','request schema')
    result=scan(local(a.input_root),s);result['request_sha256']=a.request_sha256;put(a.out,result);print(json.dumps(result,ensure_ascii=False,indent=2))
    return 3 if result['blocked'] else 0
if __name__=='__main__':
    try:raise SystemExit(main())
    except (ValueError,KeyError,OSError) as e:print(json.dumps(dict(status='REJECTED_ACTUAL_SCHEMA_OR_IDENTITY',reason=str(e))));raise SystemExit(2)
