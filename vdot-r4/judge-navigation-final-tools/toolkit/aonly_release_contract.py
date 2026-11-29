"""Release metadata gates: A-only latency; preserve A+B functional/stage3.2."""
import hashlib
import json
import re
from pathlib import Path,PurePosixPath

A_CERT='r4-independent-A-only-stage33-certificate-v1'
POOL_SHA='3353ab29bfd3e523c3fe6f33121aff28600f7c029d0a5043eb237459f1611634'


def need(ok,why):
    if not ok:raise ValueError(why)


def namespace():
    d=json.loads((Path(__file__).resolve().parent/'AONLY-NAMESPACE.json').read_bytes())
    raw=(json.dumps({i:d['names'][i] for i in sorted(d['IDs'])},indent=2,ensure_ascii=False)+'\n').encode()
    need(hashlib.sha256(raw).hexdigest()==POOL_SHA and len(d['IDs'])==266 and sum(map(len,d['names'].values()))==519,
        'EXACT_266_A_ID_519_CANDIDATE_NAMESPACE_REQUIRED')
    return d


def independent_A_shape(review):
    need(review.get('schema')==A_CERT and review.get('configuration')=='A','ACTUAL_A_CERTIFICATE_SCHEMA')
    need(review['required_IDs']==266 and review['required_RVV_candidates']==519 and
        review['scope_B_performance_cancelled'] is True and review['B_timing_required'] is False and
        review['B_numerical_receipts_consumed']==0 and review['prior_B_evidence_preserved'] is True,
        'A_ONLY_TIMING_SCOPE_AND_PRESERVED_B_EVIDENCE_REQUIRED')
    n=review['accepted_numeric_IDs'];remaining=review['remaining_IDs']
    need(type(n) is int and type(remaining) is int and 0<=n<=266 and n+remaining==266,'A_CERTIFICATE_COUNTS')
    need(isinstance(review['A_source_identity_gaps'],list),'A_SOURCE_IDENTITY_GAPS_LIST')
    return dict(schema=A_CERT,status=review['status'],configuration='A',numeric_IDs=n,remaining_IDs=remaining,
        accepted=review['full_A_266_accepted'],identity_gaps=len(review['A_source_identity_gaps']),
        owner_sha_binding='ABSENT_BY_ACTUAL_SCHEMA_NOT_INVENTED',
        source_state_sha256=review['source_state']['sha256'],snapshot_sha256=review['snapshot']['sha256'],
        raw_replay_sha256=review['raw_replay']['sha256'],stage32_binding_sha256=review['stage32_A_functional_binding']['sha256'],
        reference_sha256=review['reference_sha256'],A_emu_sha256=review['A_emu_sha256'],B_timing_required=False,
        whole_Goal_accepted=False,independently_signed_latency_only=True)


def require_A_certificate(review,require):
    s=independent_A_shape(review)
    require(s['status']=='PASS_A_ALL266_LATENCY' and s['accepted'] is True and s['numeric_IDs']==266 and
        s['remaining_IDs']==0 and s['identity_gaps']==0,'ACTUAL_A_ONLY_INDEPENDENT_CERTIFICATE_HOLD_OR_INCOMPLETE')
    return s


def require_owner_alignment(binding,owner_sha,review_sha,require):
    # The actual A cert intentionally reads declared registration and raw, not
    # owner numerical decisions. Never invent owner_receipt in that certificate.
    require(binding is not None,'A_ONLY_OWNER_INDEPENDENT_INPUT_ALIGNMENT_PENDING')
    require(binding.get('actual_terminal_A_accepted') is True and
        isinstance(binding.get('terminal_A_original_sha256'),str) and re.fullmatch('[0-9a-f]{64}',binding['terminal_A_original_sha256']),
        'ACTUAL_A_TERMINAL_QUALIFICATION_BINDING_PENDING')
    require(binding.get('schema')=='vdot-release-aonly-input-alignment-v1' and binding.get('configuration')=='A' and
        binding.get('owner_sha256')==owner_sha and binding.get('independent_sha256')==review_sha and
        binding.get('required_IDs')==266 and binding.get('required_candidates')==519 and
        binding.get('independent_acceptance_preserved') is True and binding.get('same_original_inputs_verified') is True and
        isinstance(binding.get('original_source_set_sha256'),str) and re.fullmatch('[0-9a-f]{64}',binding['original_source_set_sha256']),
        'A_ONLY_OWNER_INDEPENDENT_EXACT_INPUT_BINDING_REQUIRED')


def normalize_A_tables(matrix,samples):
    """Read actual TSV scalars without changing the numerical policy."""
    def integer(value):
        if type(value) is int:return value
        need(isinstance(value,str) and re.fullmatch('[0-9]+',value),'EXPECTED_DECIMAL_TABLE_INTEGER')
        return int(value)
    rows=[];points=[]
    for source in matrix:
        row=dict(source);value=row['required_candidates']
        row['required_candidates']=json.loads(value) if isinstance(value,str) else value
        need(isinstance(row['required_candidates'],list),'TABLE_CANDIDATE_LIST_REQUIRED')
        row['actual_N']=None if row['actual_N'] in (None,'') else integer(row['actual_N']);rows.append(row)
    for source in samples:
        row=dict(source)
        for key in ('N','adopted_actual_N','seed','sample_index'):row[key]=integer(row[key])
        points.append(row)
    return rows,points


def A_grid_flags(matrix,samples):
    matrix,samples=normalize_A_tables(matrix,samples)
    contract=namespace();legal=set(contract['IDs']);rows={};seen={};complete=True
    for m in matrix:
        key=(m['config_id'],m['configuration'])
        if key in rows:complete=False
        rows[key]=m
    shape=len(matrix)==len(rows)==266 and {i for i,r in rows}==legal and all(r=='A' for i,r in rows)
    pools=shape and all(tuple(rows[i,'A']['required_candidates'])==tuple(contract['names'][i]) for i in legal)
    if not shape:return dict(timing_roles=['A'],timing_grid_complete=False,candidate_pool_complete=False,
        paired_grid_complete=False,legacy_AB_paired_flag_not_reinterpreted=True)
    for s in samples:
        ident=s['config_id'];variant=s['variant'];candidate=s['candidate'];n=s['N'];seed=s['seed'];sample=s['sample_index']
        if s['configuration']!='A' or ident not in legal or variant not in ('RVV','VDOT'):
            complete=False;continue
        if (variant=='RVV' and candidate not in contract['names'][ident]) or (variant=='VDOT' and candidate!='SUT'):
            complete=False;continue
        if n!=rows[ident,'A']['actual_N'] or n!=s['adopted_actual_N'] or sample not in (0,1) or seed!=1:complete=False
        if n==128:
            try:
                from reviewed_n128 import adopted_sample
                adopted_sample(ident,n,s)
            except (ValueError,KeyError,TypeError):complete=False
        key=(ident,variant,candidate,n,seed,sample)
        if key in seen:complete=False
        seen[key]=s['ELF_sha256']
    for ident in legal:
        m=rows[ident,'A'];n=m['actual_N'];required={('RVV',x) for x in contract['names'][ident]}|{('VDOT','SUT')}
        observed={(key[1],key[2]) for key in seen if key[0]==ident}
        if observed!=required:pools=False
        hashes=set()
        if n not in (2,8,16,32,128):complete=False
        for variant,candidate in required:
            for sample in (0,1):
                key=(ident,variant,candidate,n,1,sample)
                if key not in seen:complete=False
                else:hashes.add(seen[key])
        if len(hashes)!=1:complete=False
    return dict(timing_roles=['A'],timing_grid_complete=bool(shape and pools and complete),candidate_pool_complete=bool(pools),
        paired_grid_complete=False,legacy_AB_paired_flag_not_reinterpreted=True)


def require_A_navigation(index):
    contract=namespace();legal=set(contract['IDs'])
    need(index.get('performance_roles')==['A'],'FINAL_NAVIGATION_A_ONLY_PERFORMANCE_SCOPE_REQUIRED')
    entities=index['entities'];need(set(entities)==legal,'FINAL_NAVIGATION_EXACT_266_ID_NAMESPACE_REQUIRED')
    matrix=[];samples=[]
    for ident,e in entities.items():
        latency=e['latency'];need(latency.get('performance_roles')==['A'] and latency.get('formal33') is True,
            'FINAL_A_LATENCY_CERTIFICATE_PENDING:'+ident)
        matrix+=latency['matrix'];samples+=latency['adopted_samples']
        windows=latency.get('actual_raw_windows',[])
        need(windows and all(r.get('role')=='A' for r in windows),'MISSING_A_OR_UNEXPECTED_B_TIMING_WINDOW:'+ident)
        for row in windows:
            need(all(row.get(k) in index['links'] for k in ('raw','receipt','fixture','ELF')) and type(row.get('offset')) is int and row['offset']>=0,
                'PER_ID_ORIGINAL_RAW_RECEIPT_ELF_LOCATOR_REQUIRED:'+ident)
            for key in ('raw','receipt','fixture','ELF'):
                pointer=index['links'][row[key]];name=pointer.get('member','');p=PurePosixPath(name)
                need(pointer.get('asset') in index['asset_registry'] and name and not p.is_absolute() and
                    '..' not in p.parts and '\\' not in name and ':' not in name and
                    isinstance(pointer.get('sha256'),str) and re.fullmatch('[0-9a-f]{64}',pointer['sha256']) and
                    type(pointer.get('bytes')) is int and pointer['bytes']>0,'PER_ID_BOUND_ORIGINAL_MEMBER_REQUIRED:'+ident)
        need(latency.get('performance_tool')=='judge_id.py' and latency.get('registered_capture_reader') and
            latency.get('material_selection_file'),'PER_ID_REPLAY_ENTRY_REQUIRED:'+ident)
        records=e['whole_core_functional'].get('records',[])
        need(records and {r['role'] for r in records}=={'A','B'},'FUNCTIONAL_AB_RECORDS_MUST_BE_PRESERVED:'+ident)
        acceptance=e.get('stage32',{}).get('per_ID_acceptance',{})
        need(acceptance.get('config_id')==ident and acceptance.get('candidate_AB_complete')=='True' and
            acceptance.get('control_AB_complete')=='True','STAGE32_AB_EVIDENCE_MUST_BE_PRESERVED:'+ident)
    flags=A_grid_flags(matrix,samples);need(flags['timing_grid_complete'] and flags['candidate_pool_complete'],'A_266_ID_ALL_CANDIDATE_GRID_INCOMPLETE')
    need(index['counts'].get('timing_pending')==0,'A_TIMING_STILL_PENDING')
    return flags


def require_mixed_scope(request):
    need(request.get('performance_roles')==['A'],'PERFORMANCE_ROLES_MUST_BE_A_ONLY')
    need(request.get('functional_roles')==['A','B'],'FUNCTIONAL_A_AND_B_MUST_REMAIN')
    need(request.get('stage32_roles')==['A','B'],'STAGE32_A_AND_B_MUST_REMAIN')
    if request.get('scope')=='public-final':
        checks=request['checks'];old=checks.get('stage32_originals_asset')
        need(old and checks.get('primary_timing_asset')==old,'STAGE32_AB_ORIGINALS_CARRIER_EXPLICIT_ALIAS_REQUIRED')
        need(checks.get('final_A_timing_asset'),'FINAL_A_TIMING_ASSET_MUST_BE_EXPLICIT')
