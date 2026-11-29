#!/usr/bin/env python3
"""A-only 266/519 exporter from ORIGINALS-A + public v3 bytes. Stdlib, offline.

Reconstructs owner-selected raw samples and unchanged A numerical policy.
It cannot sign semantic, terminal_v3, staged-stopping or native qualification.
"""
import argparse,csv,io,json,math,statistics as st,sys
from pathlib import Path
from A_common import *
from frozen_raw_reader import ELF,raw_counter
import frozen_A_numeric as numeric
from aonly_release_contract import namespace,A_grid_flags,independent_A_shape

sys.dont_write_bytecode=True
SCOPE='A_ONLY_VFEX0_266_V1'

def TSV(path,rows):
    fields=list(dict.fromkeys(k for r in rows for k in r)) if rows else ['config_id','configuration','state']
    s=io.StringIO();w=csv.DictWriter(s,fieldnames=fields,delimiter='\t',lineterminator='\n');w.writeheader()
    for r in rows:w.writerow({k:json.dumps(v,ensure_ascii=False,separators=(',',':')) if isinstance(v,(list,dict)) else '' if v is None else v for k,v in r.items()})
    with Path(path).open('xb') as f:f.write(s.getvalue().encode('utf-8-sig'))

def no_paths(v):
    if isinstance(v,dict):return {k:no_paths(x) for k,x in v.items() if k!='path'}
    if isinstance(v,list):return [no_paths(x) for x in v]
    return v

class Replayer:
    def __init__(self,index,index_sha,timing=None):
        b=Path(index).read_bytes();need(sha(b)==index_sha,'ORIGINALS_A_INDEX_SHA');self.index=json.loads(b)
        need(self.index.get('schema')=='vdot-A-originals-index-v1' and self.index['performance_roles']==['A'] and
            self.index['configuration']=='A' and self.index['paired'] is False and self.index['B_timing_required'] is False,'ACTUAL_ORIGINALS_A_INDEX')
        rows=self.index['jobs'];need(len({r['identity'] for r in rows})==len(rows) and all(r['configuration']=='A' for r in rows),'UNIQUE_A_INDEX_IDENTITIES')
        self.zip=Archive(timing or Path(index).parent/self.index['timing']['path'],self.index['timing']['sha256'])
        self.meta=self.zip.meta;need(self.meta['performance_roles']==['A'] and self.meta['B_measurements_required'] is False and
            sha(self.zip.z.read('MANIFEST.json'))==self.index['timing']['manifest_sha256'],'A_MANIFEST_PIN')
        need({r['identity'] for r in rows}==set(self.meta['runs']) and all(r.get('configuration')=='A' for r in self.meta['runs'].values()),'A_INDEX_ZIP_EXACT_RUN_SET')
        self.owner=json.loads(self.zip.read('evidence/owner-A.json'));self.state=json.loads(self.zip.read('evidence/source-state-A.json'))
        self.review=json.loads(self.zip.read('evidence/independent-A.json'));self.contract=namespace();self.names=self.contract['names']
        catalog=(Path(__file__).resolve().parent/'CATALOG.json').read_bytes()
        need(sha(catalog)=='f80815ac718a41afb794a65e6b925806f527219a52aa67f80ba0c741e5260762','FROZEN_CATALOG_SHA')
        self.catalog=json.loads(catalog)
        need(self.owner['configuration']=='A' and self.owner['IDs']==266 and self.owner['required_candidates']==519 and
            self.owner['B_required'] is False and self.owner['B_performance_cancelled'] is True and self.owner['synthetic'] is False,'ACTUAL_OWNER_A_266_519')
        need(set(self.owner['ids'])==set(self.contract['IDs']),'EXACT_OWNER_ALL266_NAMESPACE')
        need(self.zip.original(self.zip.rows['evidence/owner-A.json'])==self.index['owner_sha256'] and
            self.zip.original(self.zip.rows['evidence/independent-A.json'])==self.index['independent_sha256'] and
            self.state['current_A_report']['sha256']==self.index['owner_sha256'],'PUBLIC_ORIGINAL_OWNER_REVIEW_BINDINGS')
        independent_A_shape(self.review)
        self.by_receipt={};self.cache={};self.decoded={};self.numeric={}
        for identity,r in self.meta['runs'].items():
            p=next(x for x in r['members'] if x['path'].endswith('/receipt.json'));h=self.zip.original(p)
            need(h not in self.by_receipt,'DUPLICATE_ORIGINAL_RECEIPT_IDENTITY');self.by_receipt[h]=identity
    def run(self,receipt_sha):
        if receipt_sha in self.decoded:return self.decoded[receipt_sha]
        need(receipt_sha in self.by_receipt,'MISSING_OWNER_ORIGINAL_A_RECEIPT:'+receipt_sha)
        identity=self.by_receipt[receipt_sha];run=self.meta['runs'][identity];root='captured/'+identity+'/'
        raw=self.zip.read(root+'observed.raw');r=json.loads(self.zip.read(root+'receipt.json'))
        fxroot='fixtures/'+run['fixture_sha256']+'/';f=json.loads(self.zip.read(fxroot+'fixture.json'));elf=ELF(self.zip.read(fxroot+'thin.elf'))
        need(r['configuration']=='A' and r['raw']['sha256']==sha(raw) and r['fixture']['sha256']==run['fixture_sha256'],'A_RUN_RAW_FIXTURE_BINDING')
        proof=None
        if 128 in f['lengths']:
            from reviewed_n128 import run_proof
            proof=run_proof(identity,r,f,receipt_sha,state=self.state,elf=elf)
        canonical_rows={x['offset']:x for x in f['records']};rr=[]
        for source in r['rows']:
            off=source['record_offset'];rec=canonical_rows[off];q=raw_counter(raw,off)
            c=self.catalog[rec['candidate_index']]
            need(c['config_id']==rec['config_id']==source['config_id'] and c['input_sha256']==rec['input_sha256']==source['input_sha256'],
                 'SAME_FROZEN_INPUT_AND_SCALAR_CATALOG')
            need(q['cycles']==source['cycles'] and q['instret']==source['retired']==rec['expected_instret_delta_no_offset'],'ORIGINAL_RAW_CYCLE_INSTRET')
            need([q[k] for k in ('N','actual_entries','setup_entries','candidate_index','role_code','phase','vl','vtype','vstart','vcsr','done','record_id')]==
                [rec['N'],rec['N'],rec['setup_expected'],rec['candidate_index'],0 if rec['role']=='rvv' else 1 if rec['role']=='custom' else 2,
                 rec['phase'],rec['post_vl'],rec['post_vtype'],0,5,1,rec['id']],'ORIGINAL_RAW_COUNT_CSR_SIGNATURE')
            expected,_=elf.at(rec['expected_address'],rec['expected_bytes']);vd=raw[off+128:off+128+rec['expected_bytes']]
            need(vd==expected and source['output_pass'] is True and source['output_vd']==vd.hex(),'ACTUAL_RAW_ENDPOINT_BYTES')
            body,_=elf.at(rec['step_address'],rec['step_words']*4);setup,_=elf.at(rec['setup_address'],rec['setup_words']*4)
            row={**source,'configuration':'A','seed':r['seed'],'receipt':dict(sha256=receipt_sha),
                'scalar':c['scalar'],'sentinel_address':rec['sentinel_address'],
                'setup_placement':'inside_after_begin_before_loop' if rec['setup_address'] else 'none',
                'ELF_sha256':self.zip.original(self.zip.rows[fxroot+'thin.elf']),
                'body_sha256':sha(body),'setup_sha256':sha(setup),'raw_sha256':sha(raw),
                'identity':identity,'raw_member':root+'observed.raw','receipt_member':root+'receipt.json','fixture_member':fxroot+'fixture.json',
                'ELF_member':fxroot+'thin.elf','endpoint_byte_check':True,'raw_counter_check':True}
            need(source['config_id']==rec['config_id'] and row['ELF_sha256']==source['ELF_sha256'],'RAW_CONFIG_AND_ORIGINAL_ELF')
            if proof is not None:row['reviewed_N128']=proof
            rr.append(row)
        self.cache[receipt_sha]=(run,r,f,elf,raw);self.decoded[receipt_sha]=rr;return rr
    def ID(self,ident):
        need(ident in self.names,'UNKNOWN_LEGAL_ID');entry=self.owner['ids'][ident];adopted=entry.get('adopted')
        if not adopted:return dict(config_id=ident,configuration='A',status=entry['status'],numeric_ready=False,actual_N=None,rows=[],decision=None)
        n=adopted['actual_N'];hashes={r['receipt']['sha256'] for c in adopted['variant']['candidates'].values() for x in c['raw'] for r in x['lineage']}
        rows=[r for h in sorted(hashes) for r in self.run(h) if r['config_id']==ident and r['N']==n]
        decision=numeric.assess_A(rows,ident,self.names[ident],n)
        need(decision['status']=='PASS' and decision['numeric_pass'] is True,'OWNER_ADOPTED_A_DATA_DOES_NOT_REPRODUCE:'+ident)
        need(no_paths(decision['variant'])==no_paths(adopted['variant']) and decision['minimum_median_candidate']==adopted['minimum_median_candidate'] and
             decision['fastest_group']==adopted['fastest_group'],'OWNER_NUMERIC_OR_LINEAGE_MISMATCH:'+ident)
        self.numeric[ident]=decision
        return dict(config_id=ident,configuration='A',status=entry['status'],numeric_ready=True,actual_N=n,rows=rows,decision=decision)
    def qualification(self,full_matrix):
        review=self.review;owner=self.owner;reasons=[]
        if self.meta['scope']!='registered campaign' or self.meta['pending_jobs']:
            reasons.append('REGISTERED_A_CAMPAIGN_NOT_CLOSED')
        # The real numeric producer intentionally writes formal33_A=false.
        # Never edit that sealed field: final qualification is a separate actual
        # terminal receipt plus independent certificate and exact raw input set.
        if not (owner['numeric_ready_IDs']==266 and owner['unresolved_IDs']==0):reasons.append('ACTUAL_NUMERIC_OWNER_NOT_ALL266_A')
        if not (review['status']=='PASS_A_ALL266_LATENCY' and review['full_A_266_accepted'] is True and review['accepted_numeric_IDs']==266 and
            review['remaining_IDs']==0 and not review['A_source_identity_gaps']):reasons.append('ACTUAL_INDEPENDENT_A_CERTIFICATE_HOLD')
        validated=json.loads(self.zip.read('evidence/independent-validated-receipts.json'))
        need(isinstance(validated,list) and all(r['configuration']=='A' for r in validated),'ACTUAL_INDEPENDENT_A_ORIGINAL_SOURCE_LIST')
        # The descriptor itself is transitively pinned by the true certificate.
        snapshot=json.loads(self.zip.read('evidence/independent-sources-manifest.json'))
        need(self.zip.original(self.zip.rows['evidence/independent-sources-manifest.json'])==review['snapshot']['sha256'],'INDEPENDENT_SNAPSHOT_ORIGINAL_SHA')
        vp=next(p for p in snapshot['outputs'] if p['path'].replace('\\','/').endswith('/VALIDATED-RECEIPTS.json'))
        need(vp['sha256']==self.zip.original(self.zip.rows['evidence/independent-validated-receipts.json']),'INDEPENDENT_VALIDATED_RECEIPTS_ORIGINAL_SHA')
        owner_set={r['receipt']['sha256'] for r in self.state['sources']};independent_set={r['receipt_sha256'] for r in validated}
        same=owner_set==independent_set
        if not same:reasons.append('OWNER_INDEPENDENT_ORIGINAL_A_INPUT_SETS_DIFFER')
        if not full_matrix:reasons.append('COMPLETE_ALL266_A_ALL519_SAMPLE_GRID_PENDING')
        # A numeric owner is deliberately not relabelled as terminal_v3. A real
        # final terminal receipt can be supplied in the same producer request.
        terminal=None;terminal_accepted=False;terminal_sha=None
        if 'evidence/terminal-A.json' in self.zip.rows:
            terminal=json.loads(self.zip.read('evidence/terminal-A.json'))
            terminal_accepted=(terminal.get('configuration')=='A' and terminal.get('synthetic') is False and terminal.get('timing_accepted') is True and
                terminal.get('numeric_ready_IDs')==266 and terminal.get('required_candidates')==519 and
                terminal.get('source_owner',{}).get('sha256')==self.index['owner_sha256'] and isinstance(terminal.get('terminal_protocol_audit'),dict) and isinstance(terminal.get('request'),dict))
            if terminal_accepted:
                for field in ('request','terminal_protocol_audit'):
                    terminal_accepted=terminal_accepted and self.zip.original(self.zip.rows['evidence/terminal-A-'+field+'.json'])==terminal[field]['sha256']
                terminal_sha=self.zip.original(self.zip.rows['evidence/terminal-A.json'])
            if not terminal_accepted:reasons.append('ACTUAL_A_TERMINAL_PROTOCOL_BINDING_NOT_ACCEPTED')
        else:reasons.append('ACTUAL_A_TERMINAL_V3_PROTOCOL_AND_STOPPING_RULE_RECEIPT_PENDING')
        stage32=json.loads(self.zip.read('evidence/stage32-AB-certificate.json'))
        need(stage32['stage32_accepted'] is True and stage32['independent_scope']['observed_candidate_AB_cells']==1038 and
            review['stage32_A_functional_binding']['sha256']==self.zip.original(self.zip.rows['evidence/stage32-AB-certificate.json']),'PRESERVED_REAL_STAGE32_AB_BINDING')
        source_set=sha(enc(sorted(owner_set)))
        alignment=dict(schema='vdot-release-aonly-input-alignment-v1',configuration='A',owner_sha256=self.index['owner_sha256'],
            independent_sha256=self.index['independent_sha256'],required_IDs=266,required_candidates=519,
            independent_acceptance_preserved=True,same_original_inputs_verified=same,original_source_set_sha256=source_set,
            terminal_A_original_sha256=terminal_sha,actual_terminal_A_accepted=bool(terminal_accepted),
            owner_original_receipts=len(owner_set),independent_original_receipts=len(independent_set),
            owner_only_original_receipts=sorted(owner_set-independent_set),independent_only_original_receipts=sorted(independent_set-owner_set),
            new_independent_numerical_signature_issued=False,final_latency_accepted=not reasons)
        return reasons,alignment

def export(replay,out,formal=False):
    out=Path(out);need(not out.exists(),'FRESH_OUTPUT_REQUIRED');out.mkdir(parents=True)
    matrix=[];samples=[];charts=[];rawrows=[];perID={};allrows=[];artifacts={};defense=[]
    for ident in replay.contract['IDs']:
        view=replay.ID(ident);n=view['actual_N'];v=view['decision']['variant'] if view['numeric_ready'] else None
        protocol='FROZEN_N2_COLD_REPEAT2' if n==2 else 'MATCHED_SAME_N_ROLE_WARMUP_REPEAT2' if n else None
        if n==128 and view['rows']:
            protocols={r['reviewed_N128']['protocol'] for r in view['rows']}
            need(len(protocols)==1,'ONE_ADOPTED_PROTOCOL_PER_ID_NO_LOOP_STATIC_MIX')
            protocol=next(iter(protocols))
        parts=ident.split('-');entry=dict(config_id=ident,configuration='A',VLEN=int(parts[0][1:]),ELEN=int(parts[1][2:]),SEW=int(parts[2][1:]),LMUL=parts[3],mode=parts[4],suffix=parts[5],
            actual_N=n,required_candidates=replay.names[ident],candidate_pool_id='frozen519-'+sha(enc(replay.names[ident]))[:12],
            protocol=protocol,
            representative_candidate=v['minimum_actual_paired_net_median_candidate'] if v else None,fastest_group=v['fastest_measured_group'] if v else [],
            RVV_over_VDOT=v['positive_ratio_if_formally_qualified']['value'] if v else None,
            empirical_ratio_envelope=v['group_empirical_ratio_envelope'] if v else None,statistical_CI=False,
            qualification_state='REAL_A_NUMERIC_REPRODUCED_FINAL_QUALIFICATION_PENDING' if v else view['status'])
        matrix.append(entry)
        if not v:
            perID[ident]=dict(matrix=entry,status=view['status'],adopted_samples=[],raw_links=[],performance_accepted=False);continue
        rows=view['rows'];allrows+=rows
        empty={(r['seed'],r['sample_index'],r['phase']):r for r in rows if r['role']=='empty'};selected=[]
        for r in rows:
            if r['phase']!=1 or r['role']=='empty':continue
            z=empty[(r['seed'],r['sample_index'],1)];variant='RVV' if r['role']=='rvv' else 'VDOT';candidate=r['candidate'] if variant=='RVV' else 'SUT'
            nets=([x['RVV_net'] for x in v['candidates'][candidate]['raw']] if variant=='RVV' else
                [x['SUT_net'] for x in v['candidates'][replay.names[ident][0]]['raw']])
            med=st.median(nets);mad=st.median(abs(x-med) for x in nets)
            rawkey='sha-'+r['raw_sha256'];artifacts[rawkey]=dict(key=rawkey,path=r['raw_member'],sha256=r['raw_sha256'],asset='timing')
            s=dict(config_id=ident,configuration='A',candidate=candidate,variant=variant,N=n,adopted_actual_N=n,seed=r['seed'],sample_index=r['sample_index'],
                raw_cycles=r['cycles'],empty_cycles=z['cycles'],net_cycles=r['cycles']-z['cycles'],cycles_per_macro=(r['cycles']-z['cycles'])/n,
                actual_instret=r['retired'],expected_instret=r['expected_retired'],setup_count=r['setup_entries'],macro_instructions=n,
                MAD=mad,MAD_per_macro=mad/n,sample_min_max=[min(nets),max(nets)],cycle_quantum=1,
                ELF_sha256=r['ELF_sha256'],body_sha256=r['body_sha256'],setup_sha256=r['setup_sha256'],protocol=entry['protocol'],
                candidate_pool_id=entry['candidate_pool_id'],representative_candidate=entry['representative_candidate'],fastest_group=entry['fastest_group'],
                raw_artifact=rawkey,raw_offset=r['record_offset'],empty_raw_artifact='sha-'+z['raw_sha256'],empty_raw_offset=z['record_offset'],
                receipt_original_sha256=r['receipt']['sha256'],identity=r['identity'],measurement_kind='dependency_chain',
                setup_policy='setup_charged_inside_window_when_applicable',endpoint_PASS=True,raw_count_CSR_signature_PASS=True,
                qualification_state='REAL_A_NUMERIC_REPRODUCED_FINAL_QUALIFICATION_PENDING')
            if n==128:s['reviewed_N128']=r['reviewed_N128']
            samples.append(s);selected.append(s)
            defense.append(dict(configId=ident,configuration='A',variant=variant,candidateId=candidate,iterations=n,sampleIndex=r['sample_index'],seed=r['seed'],
                guestWindowCycles=r['cycles'],emptyWindowCycles=z['cycles'],actualInstret=r['retired'],rawEvidenceSha256=r['raw_sha256'],rawOffset=r['record_offset'],
                emptyRawEvidenceSha256=z['raw_sha256'],emptyRawOffset=z['record_offset'],elfSha256=r['ELF_sha256'],artifactSha256=replay.meta['products']['A'],
                referenceSha256=replay.meta['reference_sha256'],measurementKind='dependency_chain',setupPolicy=s['setup_policy'],
                candidatePoolId=entry['candidate_pool_id'],numericOnly=True,finalPerformanceAdopted=False))
        charts.append(dict(metric='RVV_over_VDOT',configuration='A',config_id=ident,adopted_actual_N=n,representative_candidate=entry['representative_candidate'],
            fastest_group=entry['fastest_group'],point_ratio=entry['RVV_over_VDOT'],empirical_ratio_envelope=entry['empirical_ratio_envelope'],
            numerator='RVV_A',denominator='VDOT_A',statistical_CI=False,formal33=False,qualification_state=entry['qualification_state']))
        perID[ident]=dict(matrix=entry,status=entry['qualification_state'],adopted_samples=selected,
            raw_links=[dict(role='A',identity=r['identity'],raw=r['raw_member'],receipt=r['receipt_member'],fixture=r['fixture_member'],ELF=r['ELF_member'],
                offset=r['record_offset'],record_sha256=raw_counter(replay.cache[r['receipt']['sha256']][4],r['record_offset'])['record_sha256']) for r in rows],
            replay_entry='replay_A_id.py --originals-A ORIGINALS-A.json --originals-A-sha256 INDEX_SHA --id '+ident,performance_accepted=False)
    need(len(matrix)==266 and sum(len(r['required_candidates']) for r in matrix)==519 and all(r['configuration']=='A' for r in samples),'EXACT_A266_519_EXPORT_SCOPE')
    flags=A_grid_flags(matrix,samples);blocks,alignment=replay.qualification(flags['timing_grid_complete'])
    qualified=formal and not blocks
    if not formal:blocks=['FORMAL_EXPORT_NOT_REQUESTED']+blocks
    if qualified:
        for row in matrix+samples:row['qualification_state']='FORMAL_OWNER_AND_INDEPENDENT_A_ACCEPTED'
    for r in charts:r['formal33']=qualified
    for view in perID.values():view['performance_accepted']=qualified
    for entry in defense:entry.update(numericOnly=not qualified,finalPerformanceAdopted=False)
    for receipt in replay.by_receipt:
        for r in replay.run(receipt):
            rawrows.append(dict(config_id=r['config_id'],configuration='A',candidate=r['candidate'],role=r['role'],N=r['N'],phase=r['phase'],sample_index=r['sample_index'],seed=r['seed'],
                raw_cycles=r['cycles'],actual_instret=r['retired'],setup_count=r['setup_entries'],raw_sha256=r['raw_sha256'],raw_offset=r['record_offset'],
                receipt_sha256=receipt,identity=r['identity'],ELF_sha256=r['ELF_sha256']))
    owner=dict(path='evidence/owner-A.json',sha256=replay.index['owner_sha256'],public_sha256=replay.zip.rows['evidence/owner-A.json']['sha256'])
    acceptance=dict(status='PASS' if qualified else 'HOLD_REAL_A_INPUTS_PENDING',independent=qualified,sealed=qualified,full_matrix=qualified,
        candidate_pool_complete=flags['candidate_pool_complete'],timing_grid_complete=flags['timing_grid_complete'],paired_grid_complete=False,blocks=blocks)
    feed=dict(schema='vdot-r4-materials-timing-feed-aonly-v1',performance_scope=SCOPE,performance_roles=['A'],timingConfiguration='A',
        execution_level='ACTUAL_A_CORE_ORDERED_COUNTER',required_IDs=266,required_candidates=519,optional_candidates=556,
        matrix=matrix,rows=samples,chart_records=charts,artifacts=list(artifacts.values()),acceptance=acceptance,owner=owner,formal33=qualified,statistical_CI_available=False)
    put(out/'MATERIALS-FEED.json',feed);put(out/'MATRIX-266-A.json',dict(schema='vdot-r4-role-ID-matrix-aonly-v1',rows=matrix,formal33=qualified))
    put(out/'CHART-RECORDS.json',dict(schema='vdot-r4-comparison-records-aonly-v1',records=charts,formal33=qualified))
    put(out/'RAW-WINDOWS.json',dict(schema='vdot-r4-all-actual-A-windows-v1',rows=rawrows,formal33=False))
    put(out/'PER-ID-RAW-INDEX.json',dict(schema='vdot-A266-raw-replay-index-v1',performance_roles=['A'],entities=perID,
        timing_sha256=replay.index['timing']['sha256'],originals_A_index_sha256=sha(enc(replay.index)),formal33=qualified))
    put(out/'INPUT-ALIGNMENT.json',alignment)
    put(out/'TERMINAL-A-BINDING.json',dict(schema='vdot-A-terminal-evidence-binding-v1',
        source_owner_original_sha256=replay.index['owner_sha256'],source_numeric_owner_formal33_A_preserved=replay.owner.get('formal33_A'),
        terminal_qualification_original_sha256=alignment['terminal_A_original_sha256'],actual_terminal_A_accepted=alignment['actual_terminal_A_accepted'],
        terminal_public_member='evidence/terminal-A.json' if alignment['terminal_A_original_sha256'] else None,
        timing_asset_sha256=replay.index['timing']['sha256'],new_numerical_or_terminal_signature_issued=False))
    for name,rows in [('MATRIX-266-A',matrix),('SAMPLES',samples),('RAW-WINDOWS',rawrows),('COMPARISONS',charts)]:TSV(out/(name+'.tsv'),rows)
    # Formal numerical material is not document adoption. The presentation
    # owner must create and pin its own lock before enabling its intake.
    put(out/'DEFENSE-INTAKE.json',dict(schema='VDOT_PERFORMANCE33_INTAKE_V1',performance_roles=['A'],enabled=False,lockedReceipt=None,records=[],
        source_material_formal33=qualified,document_adoption_pending=True,display=dict(timingConfiguration='A',commonABOnly=False,performanceRoles=['A'])))
    put(out/'DEFENSE-CANDIDATE-NOT-ADOPTED.json',dict(schema='vdot-r4-defense-candidate-aonly-v1',formal33=False,source_material_formal33=qualified,records=defense,owner=owner))
    status=dict(schema='vdot-r4-materials-export-status-aonly-v1',status='FORMAL_READY' if qualified else 'HOLD_REAL_A_INPUTS_PENDING',formal33=qualified,matrix_rows=266,
        required_candidates=519,numeric_rows_reproduced=len(charts),source_owner_numeric_IDs=replay.owner['numeric_ready_IDs'],unresolved_IDs=replay.owner['unresolved_IDs'],
        actual_sample_rows=len(samples),actual_raw_window_rows=len(rawrows),B_timing_rows=0,B_comparison_rows=0,blocks=blocks,
        original_A_receipts=replay.index['observed_A_runs'],stage32_AB_preserved=True,new_VM_runs=0,independent_signoff_issued=False)
    put(out/'STATUS.json',status)
    put(out/'BUNDLE.json',dict(schema='vdot-r4-materials-bundle-aonly-v1',performance_scope=SCOPE,performance_roles=['A'],timingConfiguration='A',
        status=status['status'],formal33=qualified,files={p.name:dict(path=p.name,**desc(p)) for p in sorted(out.iterdir()) if p.is_file()},source_owner=owner,
        timing_asset_sha256=replay.index['timing']['sha256'],originals_A_sha256=sha(enc(replay.index)),
        terminal_qualification_original_sha256=alignment['terminal_A_original_sha256'],stage32_AB_carrier_replaced=False,new_VM_runs=0))
    return status

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--originals-A',type=Path,required=True);p.add_argument('--originals-A-sha256',required=True)
    p.add_argument('--timing',type=Path);p.add_argument('--out',type=Path,required=True);p.add_argument('--formal',action='store_true');a=p.parse_args()
    result=export(Replayer(a.originals_A,a.originals_A_sha256,a.timing),a.out,a.formal);print(json.dumps(result,indent=2));return 0 if result['formal33'] else 3

if __name__=='__main__':
    try:raise SystemExit(main())
    except (ValueError,KeyError,OSError,TypeError,ZeroDivisionError) as e:
        print(json.dumps(dict(status='A_MATERIALS_EXPORT_REJECTED',reason=str(e),formal33=False)),file=sys.stderr);raise SystemExit(2)
