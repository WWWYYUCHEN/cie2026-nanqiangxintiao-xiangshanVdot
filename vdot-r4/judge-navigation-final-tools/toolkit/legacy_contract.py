"""Strict original/projection identity contract for one recorded N8 epoch.

This is a read-only evidence contract, not an execution authorization.
"""
import json,re
from final_common import need,sha,file_sha,describe

CONTEXT='2434aafa6325135735ea3d4002bfb5c0dc9c1f91003e3f8ccb93f129676e36f0'
PLAN='2b840597202570311e8651744b02bece24d7e2f59f19a93f54157e9e7cea20f6'
CONTEXT_PUBLIC='6382f7cc402f54371813154ef6f39955df3bead19414a27a44705291f575bddf'
PLAN_PUBLIC='e3aa33e01b7cc45935efbef74dd3423da54032418299eeb643c1fb9cc06b264d'
FIXTURE='53eb77b689195ad8d235dc16785613b2471286d60a465994e9db0773d3d62fe2'
CAPSULE='492aaec4a6f08cb352c8f2668ee644ce44e3fa80fd7863e77c833c269bbce77e'
REF='8fbe0316531428e1457e4d80f5270d3cfcdec63dedfb42c933fb9038ca746191'
PRODUCTS={'A':'725f58b1c30605e1859be97a335dc928ad67f396fe6e341be79517afc0ec50db',
          'B':'0ae07f076e9c803adba6c492f4179d3c0af7f86f0e932be50d876a633d9ea29f'}
LIBRARY='1a505971eee5c4b4f26d1b31d40115203c84399f67f2d3691c47e3309c7c24bf'
SOURCE_ELF='8eb5b114e4636060b81a98afd8f4aa733e5dd0e27ed97e10d6556186a549f623'
CATALOG='f80815ac718a41afb794a65e6b925806f527219a52aa67f80ba0c741e5260762'
GATE='dbeb25186adb8d24a818bef641b0171799f0317f464d5a2db0683122458e62ac'
RECEIPTS={'matched-A-s1':'a02cedea739e0c93b57c0831c13036e0090073c21c4e57ba7d13daa9e43e2792',
          'matched-B-s1':'599aa1bca7ae998ca29a5341dcbd313b17bda986d230d9bb4b33b16cb0f1c433'}
PINNED_LABEL='historical-calibration-closed18-N8-v1'

def project(raw):
    raw=re.sub(rb'D:(?:\\{1,2}|/)Vdot(?=\\|/|["\s]|$)',b'<HOST_WORKSPACE>',raw,flags=re.I)
    raw=re.sub(rb'/home/[^/"\s]+(?=/|["\s]|$)',b'<CAPTURE_HOME>',raw)
    return raw
def original(desc):return desc.get('original_sha256',desc['sha256'])

def validate_context_plan(context,plan,context_sha,plan_sha):
    need(context_sha==CONTEXT,'exact historical context original SHA')
    need(plan_sha==PLAN,'exact historical observe ADAPTIVE-PLAN original SHA')
    need(context['schema']=='r4-native-AB-runtime-context-v1' and context['synthetic'] is False,'actual historical context')
    need('observe' in context['authorized_phases'] and 'observe' in context['compact_runtime']['authorized_phases'],'recorded observe phase')
    need(context['compact_runtime']['plans']['observe']['sha256']==PLAN,'context/observe PLAN identity')
    need(plan['schema']=='r4-compact-plan-v1' and plan['phase']=='observe' and plan['library_sha256']==LIBRARY,'actual historical observe PLAN')
    need(plan['adaptive_followup'] is True and plan['original_runplan']['sha256']=='fa8a2e27ee7e13232f728f4ae21838de7669f3693d933e682c12807dfdb353b6','true followup origin retained')
    jobs={x['id']:x for x in plan['jobs']};need(set(jobs)==set(RECEIPTS) and len(plan['jobs'])==2,'historical exact A/B job set')
    for job,p in jobs.items():
        role='A' if job=='matched-A-s1' else 'B'
        need(p['configuration']==role and p['seed']==1 and p['fixture']['sha256']==FIXTURE,'historical job role/seed/fixture')
    need(context['reference']['sha256']==REF and context['functional_gate']['sha256']==GATE,'context reference/functional epoch')
    need(context['source_ELF_sha256']==SOURCE_ELF and context['catalog_sha256']==CATALOG
         and context['compact_runtime']['library']['sha256']==LIBRARY,'context source/catalog/library epoch')
    for role,product in PRODUCTS.items():need(context['products'][role]['emu']['sha256']==product,'context actual emulator epoch')
    return jobs

def validate_sidecar(arc,meta,require_context=True):
    need(meta['id']==PINNED_LABEL and meta['registered_denominator_changed'] is False and meta['campaign_runs_added']==0,'sidecar scope not a campaign extension')
    need(meta['original_capsule_sha256']==CAPSULE,'historical source archive identity')
    if not require_context:return None
    need(meta.get('context_bound') is True and 'context' in meta and 'observe_plan' in meta,'historical sidecar context/real observe PLAN missing')
    cd,pd=meta['context'],meta['observe_plan'];cb=arc.read(cd['path']);pb=arc.read(pd['path'])
    need(sha(cb)==cd['sha256']==CONTEXT_PUBLIC and sha(pb)==pd['sha256']==PLAN_PUBLIC,
         'exact context and ADAPTIVE-PLAN public projections')
    ctx=json.loads(cb);plan=json.loads(pb)
    jobs=validate_context_plan(ctx,plan,original(cd),original(pd))
    seen=set()
    for r in meta['receipts']:
        rec=json.loads(arc.read(r['receipt']['path']));job=r.get('job') or r['identity'].rsplit('/',1)[1];seen.add(job)
        need(job in jobs and original(r['receipt'])==RECEIPTS[job] and r['original_receipt_sha256']==RECEIPTS[job],'exact historical receipt original')
        need(r['identity']==PLAN+'/'+job and r['context']==cd and r['observe_plan']==pd
             and r['context_original_sha256']==CONTEXT and r['observe_plan_original_sha256']==PLAN,
             'receipt exact PLAN/job and root context descriptors')
        role=jobs[job]['configuration']
        need(rec['context']['sha256']==CONTEXT and rec['configuration']==r['configuration']==role,'receipt/context/role binding')
        need(rec['fixture']['sha256']==FIXTURE==original(r['fixture']) and rec['reference']['sha256']==REF,'receipt fixture/reference binding')
        need(rec['emu']['sha256']==PRODUCTS[role] and rec['gate_sha256']==GATE and rec['phase']=='observe' and rec['seed']==1,'receipt product/phase/seed/gate')
        need(rec['producer']=='whole-core-difftest' and rec['synthetic'] is False and not rec['negative'],'actual calibration producer')
        raw=arc.read(r['raw']['path']);need(sha(raw)==rec['raw']['sha256']==original(r['raw']),'raw original binding')
        fixture=json.loads(arc.read(r['fixture']['path']));need(fixture['library']['sha256']==LIBRARY,'fixture frozen library')
        need(fixture['files']['thin.elf']['sha256']==original(r['ELF']),'fixture ELF original binding')
        evidence=r['runtime_evidence'];launch=json.loads(arc.read(evidence['launch']['path']));process=json.loads(arc.read(evidence['process']['path']))
        need(launch['context']['sha256']==CONTEXT and launch['fixture']['sha256']==FIXTURE and launch['configuration']==role
             and launch['phase']=='observe' and launch['seed']==1,'launch historical context/phase/role')
        need(launch['actual_argv'][0]==rec['emu']['path'] and launch['actual_argv'][-1]==rec['reference']['path']
             and launch['command'][launch['command'].index('--args')+1:]==launch['actual_argv'],'actual launch argv')
        need(process['exit_code']==0 and process['timed_out'] is False and not process.get('interrupted') and not process.get('launch_error'), 'actual process successful exit')
        need(arc.read(evidence['exit']['path']).strip()==b'0','actual run.exit zero')
        need(len(raw)==fixture['capture_size'] and int(launch['capture_environment']['VDOT_CAPTURE_SIZE'])==len(raw)
             and int(launch['capture_environment']['VDOT_CAPTURE_ADDR'],0)==fixture['capture_base'],'actual capture region')
        for key,pointer in [('launch',rec['launch']),('process',rec['process']),('log',rec['run_log'])]:
            need(original(evidence[key])==pointer['sha256'],'runtime receipt original pointer '+key)
        need({original(x) for x in evidence['loaders']}=={x['sha256'] for x in rec['loaders']},'all recorded loader originals')
        for key in ('launch','process','log','exit'):
            arc.read(evidence[key]['path'])
        for row in evidence['loaders']:arc.read(row['path'])
    need(seen==set(jobs) and len(meta['receipts'])==2,'actual two historical receipts')
    return dict(context_original_sha256=CONTEXT,observe_plan_original_sha256=PLAN,receipts=2,
        original_plan_jobs=sorted(jobs),context_counter_review_still_placeholder=ctx['compact_runtime']['counter_review']['sha256']=='PARENT_BOUND_ACTUAL_SHA256',
        authorization_reused=False,formal33_accepted=False)
