"""Unchanged A-only numerical functions. No production imports or writes."""
import statistics
import statistics as st

def need(ok,msg):
    if not ok:raise ValueError(msg)

def index_rows(rows,names):
    cells={};pairs={}
    for r in rows:
        need(r['config_id'] in names,'unexpected ID')
        # Shared SUT and empty rows retain their actual record/receipt origin;
        # they are joined later, rather than fabricated as candidate samples.
        name=r['candidate'] if r['role']=='rvv' else '*'
        if r['role']=='rvv' and name not in names[r['config_id']]:continue
        key=(r['config_id'],name,r['configuration'],r['seed'],r['sample_index'],r['role'],r['N'],r['phase'])
        need(key not in cells,'duplicate sample/attempt; no minimum retry selection');cells[key]=r
        pkey=key[:2]+key[3:]
        pairs.setdefault(pkey,{})[r['configuration']]=r['ELF_sha256']
    paired=0
    for pair in pairs.values():
        if set(pair)=={'A','B'}:need(pair['A']==pair['B'],'A/B same-coordinate ELF byte mismatch');paired+=1
    return cells,paired

def metric(values,n,quantum):
    median=st.median(values);mad=st.median(abs(x-median) for x in values)
    return dict(actual_N=n,samples=len(values),median_net_per_step=median,MAD=mad,
        observed_repeat_envelope=[min(values)-2*quantum/n,max(values)+2*quantum/n],
        envelope_kind='empirical_min_max_expanded_by_two_counter_quanta_per_N; NOT a probabilistic confidence interval')

def group_decision(variants,names,n,quantum,strict_reasons,direction_gate=True):
    """Pairwise order and empirical ratio envelope, never a minimum sample."""
    fatal=[r for r in strict_reasons if 'nonpositive_or_weak_net' in r];chosen={};groups={}
    for v,x in variants.items():
        cc=x['candidates'];q=quantum[v];paired={name:{(r['seed'],r['sample_index']):r for r in c['raw']} for name,c in cc.items()}
        def dominates(a,b):
            diffs=[(paired[b][key]['RVV_net']-ra['RVV_net'])/n for key,ra in paired[a].items()]
            return min(diffs)>2*q/n and st.median(diffs)>.05*abs(cc[a]['median_net_per_step'])
        group=[name for name in names if not any(other!=name and dominates(other,name) for other in names)]
        rank=x['candidate_order_by_actual_median'];best=rank[0];need(best in group,'minimum median is not pairwise dominated')
        chosen[v]=best;groups[v]=group
        x.update(fastest_measured_group=group,within_group_order='UNRESOLVED' if len(group)>1 else 'UNIQUE_IN_OBSERVED_SAMPLES',minimum_actual_paired_net_median_candidate=best)
        bounds=[];ratios={}
        for name in group:
            rr=list(paired[name].values())
            if any(r['SUT_net']<=8*q or r['RVV_net']<=8*q for r in rr):continue
            ratios[name]=[r['RVV_net']/r['SUT_net'] for r in rr]
            bounds += [((r['RVV_net']-2*q)/(r['SUT_net']+2*q),(r['RVV_net']+2*q)/(r['SUT_net']-2*q)) for r in rr]
        if len(ratios)!=len(group):continue
        lo=min(b[0] for b in bounds);hi=max(b[1] for b in bounds)
        if lo<=1<=hi and direction_gate:fatal.append(v+':paired_direction_not_resolved')
        if not direction_gate:
            x['ratio_direction_observation']=('EMPIRICAL_ENVELOPE_CROSSES_ONE' if lo<=1<=hi else 'ABOVE_ONE_IN_OBSERVED_ENVELOPE' if lo>1 else 'BELOW_ONE_IN_OBSERVED_ENVELOPE')
            x['direction_significance_required']=False
            x['report_warnings']=[v+':paired_direction_not_resolved'] if lo<=1<=hi else []
        x['group_empirical_ratio_envelope']=[lo,hi]
        x['positive_ratio_if_formally_qualified']=dict(value=cc[best]['median_net_per_step']/x['SUT']['median_net_per_step'],empirical_envelope=[lo,hi],actual_N=n,
            point_rule='minimum actual median paired RVV_net/N candidate divided by median paired SUT_net/N; NOT minimum sample',
            representative_candidate=best,fastest_group=group,internal_order_unresolved=len(group)>1,
            paired_sample_ratios=ratios[best],paired_sample_ratio_median=st.median(ratios[best]),ratio_of_paired_net_medians=cc[best]['median_net_per_step']/x['SUT']['median_net_per_step'])
    return sorted(set(fatal)),chosen,groups

def grid_A(rows, ident, names, n):
    selected = [r for r in rows if r['config_id'] == ident and r['N'] == n]
    need(all(r['configuration'] == 'A' for r in selected), 'A-only input configuration')
    cells, _ = index_rows(selected, {ident: names})
    measured = {key: r for key, r in cells.items() if r['phase'] == 1}
    expected = {(ident, name, 'A', 1, sample, role, n, 1)
        for name, role in [(x, 'rvv') for x in names] + [('*', 'custom'), ('*', 'empty')]
        for sample in (0, 1)}
    need(not set(measured) - expected, 'unexpected A sample/candidate/role/length')
    if expected - set(measured):
        return None
    triples = {}
    for name in names:
        for sample in (0, 1):
            rr = [measured[(ident, name if role == 'rvv' else '*', 'A', 1, sample, role, n, 1)]
                  for role in ('rvv', 'custom', 'empty')]
            need(len({r['input_sha256'] for r in rr}) == len({r['scalar'] for r in rr}) ==
                 len({r['ELF_sha256'] for r in rr}) == 1, 'same actual A input/scalar/ELF role triple')
            need(len({r['sentinel_address'] for r in rr}) == 1, 'same actual A destination sentinel')
            need(all(r['retired_matches'] and r['retired'] == r['expected_retired'] and
                     r['cycles'] > 0 and r['actual_entries'] == n for r in rr), 'true A counts and cycles')
            triples[(name, sample)] = rr
    return triples

def assess_A(rows, ident, names, n):
    try:
        triples = grid_A(rows, ident, names, n)
    except ValueError as error:
        return dict(status='REJECT', actual_N=n, numeric_pass=False, reasons=[str(error)])
    if triples is None:
        return dict(status='HOLD', actual_N=n, numeric_pass=False, reasons=['missing required actual A samples'])
    strict = []; candidates = {}
    sut_windows = [triples[(names[0], k)][1]['cycles'] - triples[(names[0], k)][2]['cycles'] for k in (0, 1)]
    sm = metric([x / n for x in sut_windows], n, 1)
    if min(sut_windows) <= 8:
        strict.append('A:SUT_nonpositive_or_weak_net')
    if sm['MAD'] > .1 * abs(sm['median_net_per_step']):
        strict.append('A:SUT_repeat_unstable')
    for name in names:
        raw = []
        for k in (0, 1):
            rr = triples[(name, k)]; a, b, z = [r['cycles'] for r in rr]
            if a - z <= 8:
                strict.append('A:' + name + ':RVV_nonpositive_or_weak_net')
            raw.append(dict(seed=1, sample_index=k, N=n, RVV_gross=a, SUT_gross=b, empty_gross=z,
                RVV_net=a-z, SUT_net=b-z, setup_entries=rr[0]['setup_entries'],
                setup_placement=rr[0]['setup_placement'],
                lineage=[dict(role=r['role'], receipt=r['receipt'], record_id=r['record_id'],
                    record_offset=r['record_offset'], ELF_sha256=r['ELF_sha256']) for r in rr]))
        c = metric([r['RVV_net'] / n for r in raw], n, 1)
        c.update(raw=raw, setup_included_in_ranking=True)
        if c['MAD'] > .1 * abs(c['median_net_per_step']):
            strict.append('A:' + name + ':RVV_repeat_unstable')
        candidates[name] = c
    rank = sorted(names, key=lambda name: (candidates[name]['median_net_per_step'], name))
    variants = {'A': dict(actual_N=n, candidates=candidates, SUT=sm, candidate_order_by_actual_median=rank)}
    fatal, winners, groups = group_decision(variants, names, n, {'A': 1}, strict, direction_gate=False)
    passed = not fatal
    if not passed:
        variants['A'].pop('positive_ratio_if_formally_qualified', None)
    return dict(status='PASS' if passed else 'WEAK', actual_N=n, numeric_pass=passed,
        reasons=fatal, nonblocking_warnings=sorted(set(strict) - set(fatal)), variant=variants['A'],
        minimum_median_candidate=winners['A'] if passed else None,
        fastest_group=groups['A'] if passed else None, formal33_A=False)

