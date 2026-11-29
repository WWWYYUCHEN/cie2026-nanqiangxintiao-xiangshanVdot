"""Export/consumer identity gates for explicitly reviewed N128 only.

Reuses the original same-N warmup validator. No numerical policy, collector,
registration writer, automatic escalation or independent signoff is added.
"""
import hashlib,json,re
from pathlib import Path

REGISTRY_SHA='64e52e0b32b8bb53b58f8307691d7485b60198b032e6c8cc15830be504e32ae0'
PROTOCOL='MATCHED_SAME_N_ROLE_WARMUP_REPEAT2'
def need(ok,why):
    if not ok:raise ValueError(why)
def registry():
    raw=(Path(__file__).resolve().parent/'REVIEWED-N128.json').read_bytes()
    need(hashlib.sha256(raw).hexdigest()==REGISTRY_SHA,'REVIEWED_N128_REGISTRY_SHA')
    return json.loads(raw)['plans']

def validate_followup_protocol(f):
    if max(f['lengths'])<=2:return
    need(f.get('repeated_samples')==2,'two frozen followup samples')
    for k,r in enumerate(f['records']):
        if r['phase']!=1:continue
        need(k>0 and r['sample_index'] in (0,1),'two measured sample indices')
        previous=f['records'][k-1]
        need(previous['phase']==0 and all(previous[key]==r[key] for key in ('config_id','candidate','role','N','sample_index','input_address','step_address','setup_address','sentinel_address')),'both samples retain immediately adjacent same-N same-role warmups')

def _loop_registration(state,plan_sha):
    reg=registry();need(plan_sha in reg,'N128_PLAN_NOT_EXPLICITLY_REVIEWED');p=reg[plan_sha]
    entries=[r for r in state['plans'] if r['plan']['sha256']==plan_sha]
    need(len(entries)==1,'N128_PLAN_NOT_REGISTERED_IN_SOURCE_STATE');r=entries[0]
    need(r['lengths']==[128] and r['context']['sha256']==p['context_sha256'] and
        r.get('manual_N32_special_review',{}).get('sha256')==p['manual_review_sha256'] and
        r.get('automatic_N16_N32_rules_changed') is False,'N128_REVIEWED_REGISTRATION_BINDING')
    return p

def _loop_run_proof(identity,receipt,fixture,receipt_sha,*,state=None):
    plan_sha,job=identity.split('/',1);plans=registry()
    need(plan_sha in plans and job in plans[plan_sha]['jobs'],'N128_UNREGISTERED_PLAN_JOB')
    p=registration(state,plan_sha) if state is not None else plans[plan_sha];j=p['jobs'][job]
    need(receipt['configuration']=='A' and receipt['seed']==1 and receipt.get('synthetic') is False and
        receipt.get('negative') is False and receipt.get('producer')=='whole-core-difftest' and
        receipt['context']['sha256']==p['context_sha256'] and receipt['fixture']['sha256']==j['fixture_sha256'],
        'N128_ACTUAL_RECEIPT_PLAN_CONTEXT_FIXTURE')
    need(fixture['lengths']==[128] and fixture['repeated_samples']==2 and fixture['names']==j['names'] and
        fixture['files']['thin.elf']['sha256']==j['ELF_sha256'],'N128_EXACT_FROZEN_PROTOCOL_ELF_CANDIDATES')
    validate_followup_protocol(fixture)
    measured=[r for r in fixture['records'] if r['phase']==1]
    expected={(i,s,k,c) for i,names in j['names'].items() for s in (0,1) for k,c in [('rvv',x) for x in names]+[('custom','*'),('empty','*')]}
    actual={(r['config_id'],r['sample_index'],r['role'],r['candidate'] if r['role']=='rvv' else '*') for r in measured}
    need(len(measured)==len(expected) and actual==expected and all(r['N']==128 for r in fixture['records']),
         'N128_FULL_TWO_SAMPLE_CANDIDATE_SUT_EMPTY_GRID')
    need(re.fullmatch('[0-9a-f]{64}',receipt_sha),'N128_ORIGINAL_RECEIPT_SHA')
    return dict(schema='vdot-reviewed-N128-export-proof-v1',plan_sha256=plan_sha,job=job,context_sha256=p['context_sha256'],
        cohort_sha256=p['cohort_sha256'],manual_review_sha256=p['manual_review_sha256'],fixture_sha256=j['fixture_sha256'],
        ELF_sha256=j['ELF_sha256'],receipt_original_sha256=receipt_sha,protocol=PROTOCOL,
        no_automatic_escalation=True,formal_acceptance_issued=False)

def _loop_adopted_sample(ident,n,row):
    need(n in (2,8,16,32,128),'UNSUPPORTED_ACTUAL_N')
    if n!=128:return True
    q=row.get('reviewed_N128');q=json.loads(q) if isinstance(q,str) else q
    need(isinstance(q,dict) and q.get('schema')=='vdot-reviewed-N128-export-proof-v1','N128_REVIEWED_EXPORT_PROOF_REQUIRED')
    plans=registry();h=q.get('plan_sha256');job=q.get('job')
    need(h in plans and job in plans[h]['jobs'],'N128_UNREGISTERED_PLAN_JOB')
    p=plans[h];j=p['jobs'][job]
    need(ident in j['names'] and row.get('identity')==h+'/'+job,'N128_ID_FULL_PLAN_JOB_IDENTITY')
    need(row.get('configuration')=='A' and int(row['N'])==128 and int(row['adopted_actual_N'])==128 and
        row.get('protocol')==q.get('protocol')==PROTOCOL and q.get('no_automatic_escalation') is True and
        q.get('formal_acceptance_issued') is False,'N128_EXACT_ADOPTED_PROTOCOL')
    for k in ('context_sha256','cohort_sha256','manual_review_sha256'):need(q.get(k)==p[k],'N128_REVIEWED_SOURCE_SHA:'+k)
    need(q.get('fixture_sha256')==j['fixture_sha256'] and q.get('ELF_sha256')==row.get('ELF_sha256')==j['ELF_sha256'],
        'N128_REVIEWED_FIXTURE_ELF')
    need(q.get('receipt_original_sha256')==row.get('receipt_original_sha256') and
        isinstance(q.get('receipt_original_sha256'),str) and re.fullmatch('[0-9a-f]{64}',q['receipt_original_sha256']),
        'N128_BOUND_ORIGINAL_RECEIPT_SHA')
    return True

# A separately registered static semantic chain is not a looped N128 retry.
import struct
STATIC_IDENT='v128-el64-e8-mf4-ac-vs'
STATIC_PROTOCOL='full_static_semantic_chain_common_count_tag_128_v1'
def _static_sha(value):return hashlib.sha256(value).hexdigest()

def _validate_static_fixture(f,elf,compile):
    need(f.get('explicit_measurement_protocol')==f['timer_contract'].get('explicit_protocol')==STATIC_PROTOCOL and f['lengths']==[128] and f['unroll_factor']==128,'EXPLICIT_STATIC_128_PROTOCOL')
    need(f['repeated_samples']==2 and len(f['records'])==16 and f['names']=={STATIC_IDENT:['widen','precompute']},'EXACT_STATIC_ONE_ID_CANDIDATES')
    for key,body in compile['helpers'].items():
        b,_=elf.at(body['address'],body['bytes']);need(_static_sha(b)==body['emitted_sha256'],'EXACT_STATIC_HELPER_ELF_SHA:'+key)
        unit=4*body['semantic_unit_words'];need(len(b)==unit*128+8 and b[-8:]==struct.pack('<II',0x080d0d13,0x00008067),'COMMON_128_COUNT_TAG_RETURN')
        need(b[:-8]==b[:unit]*128 and _static_sha(b[:unit])==body['semantic_unit_sha256'],'EXACT_128_SEMANTIC_COPIES')
    for k,r in enumerate(f['records']):
        key=r['candidate'] if r['role']=='rvv' else r['role'];h=compile['helpers'][key]
        need(r['config_id']==STATIC_IDENT and r['N']==r['macro_steps_per_call']==128 and r['step_address']==h['address'] and r['step_words']*4==h['bytes'],'STATIC_ROW_WORD_COUNT_AND_WORK')
        need(r['setup_expected']==(1 if key=='precompute' else 0),'EXACT_INSIDE_SETUP_COUNT')
        if r['phase']==1:
            need(k>0 and f['records'][k-1]['phase']==0 and all(f['records'][k-1][x]==r[x] for x in ('config_id','candidate','role','N','sample_index','input_address','step_address','setup_address','sentinel_address')),'IMMEDIATE_IDENTICAL_STATIC_WARMUP')
    return True

def _static_plan(identity):
    h,job=identity.split('/',1);plans=registry()
    need(h in plans and job in plans[h]['jobs'],'STATIC_EXACT_REGISTERED_PLAN_JOB')
    p=plans[h];need(p.get('protocol')==STATIC_PROTOCOL,'STATIC_PROTOCOL_REGISTRY_ENTRY')
    return h,job,p,p['jobs'][job]

def registration(state,plan_sha):
    plans=registry()
    if plan_sha not in plans or plans[plan_sha].get('protocol')!=STATIC_PROTOCOL:return _loop_registration(state,plan_sha)
    p=plans[plan_sha];entries=[r for r in state['plans'] if r['plan']['sha256']==plan_sha]
    need(len(entries)==1 and entries[0]['lengths']==[128] and entries[0]['context']['sha256']==p['context_sha256'],
         'STATIC_EXACT_SOURCE_STATE_REGISTRATION')
    r=entries[0]
    need(r.get('measurement_protocol')==STATIC_PROTOCOL and r.get('IDs')==[STATIC_IDENT] and
        r.get('actual_job')==p['actual_VM_job'] and r.get('ledger')==p['ledger'] and
        r.get('actual_emu_processes_allowed')==1 and r.get('no_automatic_retry') is True and
        r.get('old_failed_protocol_originals_preserved') is True,'STATIC_UNIQUE_R02_REGISTRATION')
    for field,key in [('method','method_sha256'),('compile','compile_sha256'),('new_library','library_sha256'),
                      ('actual_context_download','context_sha256'),('actual_job_record','actual_job_record_sha256')]:
        need(r.get(field,{}).get('sha256')==p[key],'STATIC_R02_REGISTERED_SOURCE:'+field)
    return p

def authorized_library(plan_sha,library_sha,original_library_sha):
    p=registry().get(plan_sha,{})
    expected=p['library_sha256'] if p.get('protocol')==STATIC_PROTOCOL else original_library_sha
    need(library_sha==expected,'EXACT_PLAN_SPECIFIC_LIBRARY_NO_GENERAL_OVERRIDE')
    return True

def run_proof(identity,receipt,fixture,receipt_sha,*,state=None,elf=None):
    h=identity.split('/',1)[0];p=registry().get(h,{})
    if p.get('protocol')!=STATIC_PROTOCOL:return _loop_run_proof(identity,receipt,fixture,receipt_sha,state=state)
    h,job,p,j=_static_plan(identity)
    need(state is not None,'STATIC_ACTUAL_SOURCE_REGISTRATION_REQUIRED');registration(state,h)
    need(receipt['configuration']=='A' and receipt['seed']==1 and receipt.get('synthetic') is False and receipt.get('negative') is False and
        receipt.get('producer')=='whole-core-difftest' and receipt['context']['sha256']==p['context_sha256'] and
        receipt['fixture']['sha256']==j['fixture_sha256'],'STATIC_ACTUAL_RECEIPT_IDENTITY')
    need('/runs/'+p['ledger']+'/' in receipt['raw']['path'].replace('\\','/') and
        receipt['emu']['sha256']==p['A_emu_sha256'] and receipt['reference']['sha256']==p['reference_sha256'] and
        receipt['gate_sha256']==p['functional_gate_sha256'],'STATIC_UNIQUE_R02_LEDGER_AND_EPOCH')
    need(receipt_sha==j['receipt_sha256'] and receipt['raw']['sha256']==j['raw_sha256'],'STATIC_EXACT_OBSERVED_RECEIPT_AND_RAW_SHA')
    need(fixture['files']['thin.elf']['sha256']==j['ELF_sha256'] and fixture['library']['sha256']==p['library_sha256'],
         'STATIC_EXACT_ELF_LIBRARY')
    need(elf is not None,'STATIC_ACTUAL_ELF_WORD_PROOF_REQUIRED')
    if isinstance(elf,bytes):
        from frozen_raw_reader import ELF
        elf=ELF(elf)
    need(hashlib.sha256(elf.data).hexdigest() in (j['ELF_sha256'],j['public_ELF_sha256']),'STATIC_ELF_EXACT_ORIGINAL_OR_PINNED_PUBLIC_SHA')
    need([{k:r[k] for k in ('address','filesz','memsz','flags','sha256')} for r in elf.loads]==j['PT_LOAD'],
         'STATIC_ALL_PT_LOAD_BYTES_UNCHANGED')
    _validate_static_fixture(fixture,elf,p['compile_words'])
    timer=p['timer_contract'];window,_=elf.at(timer['begin'],timer['end']-timer['begin'])
    need(hashlib.sha256(window).hexdigest()==timer['boundary_sha256'],'STATIC_EXACT_TIMER_BOUNDARY')
    need(re.fullmatch('[0-9a-f]{64}',receipt_sha),'STATIC_ORIGINAL_RECEIPT_SHA')
    return dict(schema='vdot-static-N128-export-proof-v1',plan_sha256=h,job=job,context_sha256=p['context_sha256'],
        method_sha256=p['method_sha256'],compile_sha256=p['compile_sha256'],library_sha256=p['library_sha256'],
        fixture_sha256=j['fixture_sha256'],ELF_sha256=j['ELF_sha256'],receipt_original_sha256=receipt_sha,
        protocol=STATIC_PROTOCOL,semantic_units_per_call=128,outer_calls=1,no_automatic_escalation=True,formal_acceptance_issued=False)

def adopted_sample(ident,n,row):
    q=row.get('reviewed_N128');q=json.loads(q) if isinstance(q,str) and q else q
    if not isinstance(q,dict) or q.get('schema')!='vdot-static-N128-export-proof-v1':return _loop_adopted_sample(ident,n,row)
    h,job,p,j=_static_plan(row.get('identity',''))
    need(ident==STATIC_IDENT and j['IDs']==[ident] and row.get('configuration')=='A' and n==int(row['N'])==int(row['adopted_actual_N'])==128,
         'STATIC_SINGLE_APPROVED_ID_AND_LENGTH')
    need(q.get('plan_sha256')==h and q.get('job')==job and row.get('protocol')==q.get('protocol')==STATIC_PROTOCOL and
        q.get('semantic_units_per_call')==128 and q.get('outer_calls')==1 and q.get('no_automatic_escalation') is True and
        q.get('formal_acceptance_issued') is False,'STATIC_EXACT_SAMPLE_PROTOCOL')
    for k in ('context_sha256','method_sha256','compile_sha256','library_sha256'):need(q.get(k)==p[k],'STATIC_BOUND_PROTOCOL_SOURCE:'+k)
    need(q.get('fixture_sha256')==j['fixture_sha256'] and q.get('ELF_sha256')==row.get('ELF_sha256')==j['ELF_sha256'],
         'STATIC_ADOPTED_FIXTURE_ELF')
    need(q.get('receipt_original_sha256')==row.get('receipt_original_sha256') and
        isinstance(q.get('receipt_original_sha256'),str) and re.fullmatch('[0-9a-f]{64}',q['receipt_original_sha256']),
        'STATIC_BOUND_ORIGINAL_RECEIPT')
    need(q['receipt_original_sha256']==j['receipt_sha256'],'STATIC_ADOPTED_ACTUAL_R02_RECEIPT')
    return True
