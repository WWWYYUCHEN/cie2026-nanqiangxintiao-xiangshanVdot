"""Explicit A-only stage3.3 contract. Historical A/B functionality is separate."""
import json
from pathlib import Path

ROLES=['A']
SCOPE='A_ONLY_VFEX0_266_V1'
MATRIX='MATRIX-266-A.tsv'
SELECTION='vdot-review-navigation-selection-aonly-v1'
BUNDLE='vdot-r4-materials-bundle-aonly-v1'
REVIEW='vdot-r4-timing-independent-review-aonly-v1'


def need(ok,why):
    if not ok:raise ValueError(why)


def tag(value):
    need(value.get('performance_scope')==SCOPE and value.get('performance_roles')==ROLES,
        'explicit A-only performance scope/roles required')


def namespace():
    from aonly_release_contract import namespace as exact_namespace
    d=exact_namespace()
    need(d['performance_roles']==ROLES and len(d['IDs'])==266 and len(set(d['IDs']))==266,
        'pinned 266-ID A-only namespace')
    return d


def selection(value,strict=False):
    tag(value);need(value.get('schema')==SELECTION,'typed A-only selection required')
    rows=value['matrix'];samples=value['samples'];contract=namespace();legal=set(contract['IDs'])
    need(len(rows)==266 and {r['config_id'] for r in rows}==legal and
         len({(r['config_id'],r['configuration']) for r in rows})==266 and
         all(r['configuration']=='A' for r in rows),'exact one A timing row per legal ID; no B timing row')
    need(all(r['configuration']=='A' and r['config_id'] in legal for r in samples),'A-only legal sample namespace')
    need(not any(k in ('A_over_B','B_over_A','same_AB_ELF_required') for k in value),'A/B timing metric is outside A-only scope')
    for row in rows:
        ident=row['config_id'];required=row['required_candidates']
        if isinstance(required,str):required=json.loads(required)
        need(required==contract['names'][ident],'exact frozen candidate pool per ID')
        rr=[r for r in samples if r['config_id']==ident]
        adopted=row.get('actual_N')
        if not adopted:
            need(not strict and not rr,'missing adopted A-only ID remains HOLD');continue
        n=int(adopted);need(n in (2,8,16,32,128),'actual adopted N; explicit reviewed N128 only')
        if n==128:
            from reviewed_n128 import adopted_sample
            for sample in rr:adopted_sample(ident,n,sample)
        need(rr and {int(r['N']) for r in rr}=={n},'one adopted actual N per A-only ID')
        need(len({r['ELF_sha256'] for r in rr})==1,'same actual A ELF within candidate/SUT samples')
        coords={};seen=set()
        for r in rr:
            kind=r['variant'];name=r['candidate'] if kind=='RVV' else '*'
            need(kind in ('RVV','VDOT') and (kind!='RVV' or name in required),'known A-only SUT/RVV role')
            key=(int(r.get('seed',1)),int(r['sample_index']),kind,name)
            need(key not in seen,'duplicate A-only adopted coordinate');seen.add(key)
            coords.setdefault(key[:2],set()).add((kind,name))
        expected={('RVV',name) for name in required}|{('VDOT','*')}
        need(len(coords)>=2 and all(c==expected for c in coords.values()),'complete A-only candidates/SUT per distinct sample')
    if strict:
        from aonly_release_contract import A_grid_flags
        flags=A_grid_flags(rows,samples)
        need(flags['timing_grid_complete'] and flags['candidate_pool_complete'],
            'exact all266 A / all519 candidates / original two-sample metadata required')
    return value


def final_scope(meta):
    tag(meta);need(meta['schema']=='vdot-timing-public-captures-v3','actual timing v3 manifest')
    need(meta['scope']=='registered campaign' and not meta['pending_jobs'],'A-only timing still partial')
    planned={i for p in meta['plans'] for i in p['identities']}
    need(meta['expected_runs']==meta['observed_runs']==len(meta['runs']) and planned==set(meta['runs']),
        'exact registered A-only PLAN/job closure')
    for identity,run in meta['runs'].items():
        need(identity==run['plan_sha256']+'/'+run['job'],'full PLAN SHA/job identity')
        need(run.get('configuration')=='A','final registered timing run must explicitly be A')
    need(not (set(meta.get('cancelled_B_timing_identities',[]))&planned),'cancelled B jobs cannot enter A timing denominator')


def formal_materials(bundle,owner,review,owner_sha,*,review_sha=None,input_alignment=None):
    from aonly_release_contract import require_A_certificate,require_owner_alignment
    tag(bundle)
    need(owner.get('schema')=='r4-A-only-266-numeric-v1' and owner.get('configuration')=='A' and
        owner.get('hardware')=='VFEX0' and owner.get('synthetic') is False and
        owner.get('IDs')==266 and owner.get('required_candidates')==519 and
        owner.get('B_required') is False and owner.get('B_performance_cancelled') is True,
        'actual A-only owner scope required')
    need(owner.get('numeric_ready_IDs')==266 and owner.get('unresolved_IDs')==0,
        'actual all266 A numeric owner pending; sealed formal33_A is not relabelled')
    require_A_certificate(review,need)
    require_owner_alignment(input_alignment,owner_sha,review_sha,need)
    need(bundle.get('terminal_qualification_original_sha256')==input_alignment.get('terminal_A_original_sha256'),
        'formal BUNDLE must bind the distinct actual A terminal evidence')
    need(bundle.get('schema')==BUNDLE and bundle.get('status')=='FORMAL_READY' and
        bundle.get('formal33') is True and bundle['source_owner']['sha256']==owner_sha,
        'formal A-only BUNDLE must bind exact terminal owner')
    # terminal_v3 protocol/count/stop-rule qualification remains with the actual
    # owner request and independent raw review. This reader issues no signoff.


def feed(value):
    tag(value);need(value.get('formal33') is True and value.get('required_IDs')==266 and
        value.get('required_candidates')==519 and value.get('acceptance',{}).get('sealed') is True and
        value['acceptance'].get('full_matrix') is True and value['acceptance'].get('status')=='PASS',
        'sealed complete A-only material feed required')
    need(all(r.get('configuration')=='A' for r in value.get('rows',[])),'no B timing samples in final feed')
    need(all(r.get('metric')=='RVV_over_VDOT' and r.get('configuration')=='A' for r in value.get('chart_records',[])),
        'A-only charts cannot contain A/B or B timing series')


def historical_A_sidecar(arc,meta,L):
    """Reuse every original A check; B context metadata stays byte-identical."""
    from legacy_sidecar_A_export import validate_sidecar_A
    selected=dict(meta,receipts=[r for r in meta['receipts'] if r['configuration']=='A'])
    validate_sidecar_A(arc,selected)
    return selected['receipts']
