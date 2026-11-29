from legacy_contract import *

def validate_sidecar_A(arc,meta,require_context=True):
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
    need(seen=={'matched-A-s1'} and len(meta['receipts'])==1,'actual one historical A receipt')
    return dict(context_original_sha256=CONTEXT,observe_plan_original_sha256=PLAN,receipts=1,B_timing_receipts_consumed=0,
        original_plan_jobs=sorted(jobs),context_counter_review_still_placeholder=ctx['compact_runtime']['counter_review']['sha256']=='PARENT_BOUND_ACTUAL_SHA256',
        authorization_reused=False,formal33_accepted=False)
