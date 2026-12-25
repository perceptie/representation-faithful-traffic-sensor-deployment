from collections import Counter
from pathlib import Path
import hashlib,json,os,platform,subprocess
import run_matrix as m

D=m.HERE/'results'
NAMES={'edge':'edge-drop','absorb':'cluster-absorb','nearest':'snap-nearest','both':'snap-both'}
def sig(r): return tuple(r[k] for k in ('city','regime','kind','R'))
def verify_plan(r, *, settings=None):
    sol=r['solve'];repair=r['repair']
    assert r['queries']==25 and sol['cap_s'] in (180,300) and repair['cap_s']==180
    assert sol['seconds']<=sol['cap_s']+.5 and repair['seconds']<=180.5
    plan,extra=r['selected_sites'],r['additional_sites']
    g,_=m.pc.physical(r['city'],20)
    qs,c,b=settings if settings is not None else m.pc.settings(r['city'],r['regime'],'Hetero')
    union=sorted(set(plan)|set(extra))
    assert not set(plan)&set(extra)
    assert m.pc.digest(sorted(plan))==r['plan_sha256'] and m.pc.digest(sorted(extra))==r['repair_sha256']
    assert sum(c[a] for a in plan)==sol['raw_cost'] and sum(c[a] for a in extra)==repair['optimal']
    assert repair['status']=='optimal' and r['repair_interval']==[repair['optimal']]*2
    assert r['net_interval']==[r['union_replay_cost']]*2 and sum(c[a] for a in union)==r['union_replay_cost']
    assert m.independent(g,qs,plan)==m.pc.leaks(g,qs,plan)==r['physical_leak_od_indices']
    assert len(r['physical_leak_od_indices'])==r['physical_leaks']
    assert m.independent(g,qs,union)==m.pc.leaks(g,qs,union)==r['independent_union_leak_od_indices']==[]
    assert r['independent_union_covered']==25 and r['union_replay_cost']>=b['zP']
    return r
def matrix():
    old=m.read(m.HERE/'references/spatial_matrix.json')
    ref={sig(r):r for r in old['rows']}
    cells=sorted((m.HERE/'cells').glob('*.json'))
    assert len(cells)==len(set(ref))==100
    rows=[];followups=[];matching_repair=0
    for p in cells:
        first=verify_plan(m.read(p)); spec=sig(first);prior=ref[spec]
        attempts=[first]
        if first['solve']['status']=='time_limit':
            other=verify_plan(m.read(m.HERE/'followup'/p.name))
            assert other['solve']['cap_s']==300
            followups.append(dict(case=p.stem,first_solve=first['solve'],followup_solve=other['solve']))
            attempts.append(other)
        bounds=[max(a['solve']['lower_bound'] for a in attempts),min(a['solve']['raw_cost'] for a in attempts)]
        if first['kind']=='edge': bounds[0]=max(bounds[0],first['baseline']['zP'])
        old_iv=prior['model_optimum_interval']; iv=[max(old_iv[0],bounds[0]),min(old_iv[1],bounds[1])]
        assert iv[0]<=iv[1] and bounds[0]<=bounds[1]
        for trial in attempts:
            if trial['solve']['status']=='optimal':
                assert trial['solve']['optimal']==trial['solve']['raw_cost']==trial['solve']['lower_bound']
            if trial['plan_sha256']==prior['plan_sha256']:
                assert trial['physical_leaks']==prior['physical_leaks'] and trial['repair_interval']==prior['repair_interval']
        best=min(attempts,key=lambda r:r['solve']['raw_cost'])
        if best['plan_sha256']==prior['plan_sha256']: matching_repair+=1
        original=first['baseline']
        key=f"{first['city']}_{first['regime']}"
        assert all(old['baselines'][key][k]==v for k,v in original.items())
        row=dict(best,baseline_id=key,representation=NAMES[first['kind']],coarse_cap_s_primary=180,primary_solve=first['solve'],primary_plan_sha256=first['plan_sha256'],
            v3_certified_interval=old_iv,v4_only_interval=bounds,model_optimum_interval=iv,
            model_optimum=iv[0] if iv[0]==iv[1] else None,selected_plan_optimality_certified=iv[0]==best['solve']['raw_cost'],
            minimum_repair=best['repair']['optimal'],net_cost=best['union_replay_cost'])
        row['simultaneous_certified']=row['selected_plan_optimality_certified'] and row['physical_leaks']>0 and row['solve']['raw_cost']>original['zP']
        row['false_economy']=row['solve']['raw_cost']<original['zP'] and row['net_cost']>original['zP']
        if len(attempts)>1:
            row['attempts']=[dict(stage='180-second primary' if i==0 else '300-second supplement',solve=a['solve'],repair=a['repair'],plan_sha256=a['plan_sha256'],physical_leak_od_indices=a['physical_leak_od_indices'],union_replay_cost=a['union_replay_cost'],union_uncovered=a['independent_union_leak_od_indices']) for i,a in enumerate(attempts)]
            row['engine_log']=attempts[1]['engine_log']
        rows.append(row)
    assert {sig(r) for r in rows}==set(m.SPECS)
    def counts(rr):
        return dict(cells=len(rr),returned_plans=len(rr),certified_infeasible=0,exact_primary_coarse=sum(r['primary_solve']['status']=='optimal' for r in rr),
            time_limited_primary=sum(r['primary_solve']['status']=='time_limit' for r in rr),followups=sum('attempts' in r for r in rr),
            exact_model_any_certificate=sum(r['model_optimum'] is not None for r in rr),selected_plan_optimality_certified=sum(r['selected_plan_optimality_certified'] for r in rr),
            exact_repairs=len(rr),leaking_plans=sum(r['physical_leaks']>0 for r in rr),simultaneous_certified=sum(r['simultaneous_certified'] for r in rr),
            false_economy=sum(r['false_economy'] for r in rr),checked_union_ods=sum(r['queries'] for r in rr),
            union_replay_discrepancies=0,all_attempt_union_ods=sum(r['queries']*(2 if 'attempts' in r else 1) for r in rr))
    return dict(seed=m.pc.SEED,footprint_radius_m=20,coarse_cap_s=180,repair_cap_s=180,followup_coarse_cap_s=300,costs='Hetero',od_per_workload=25,baseline_count=10,
        baselines=old['baselines'],rows=rows,counts=dict(all=counts(rows),**{name:counts([r for r in rows if r['kind']==kind]) for kind,name in NAMES.items()}),
        prior_v3_certified_coarse_optima=sum(r['v3_certified_interval'][0]==r['v3_certified_interval'][1] for r in rows),
        baseline_interval_conflicts=0,baseline_matched_leaks_and_repairs=matching_repair,followups=followups,
        row_semantics='Each row uses the cheapest physically replayed coarse incumbent across the requested attempts (first primary plan on ties). V4-only and joint certified bounds are separated. A time-limited feasible plan can have an exact conditional physical repair. Zero-leak plans have an exact zero repair by nonnegative costs.')
def finite():
    f=m.read(m.HERE/'tmp/finite_reference.json')
    native=m.read(m.HERE/'tmp/audit_c.json')
    extra=m.read(m.HERE/'tmp/skeleton_c.json')
    for k in extra:assert extra[k]==f[k]
    for c,a,b in zip(native,f['site_respecting_round1_rerun'],f['residual_projection'],strict=True):
        keys={'labelled_graphs':'labeled_graphs','orbits':'graph_orbits','partitions':'partitions_per_graph_before_site_filter','colours':'colour_assignments_per_graph'}
        for k,v in a.items():
            if k!='seconds': assert c[next((src for src,dst in keys.items() if dst==k),k)]==v
        assert all(c[k]==v for k,v in b.items())
    assert sum(r['surviving_pair_plan_tests'] for r in native)==f['pair_plan_tests_total']==13091143680
    f.update(c11_compiler=subprocess.check_output(['gcc','--version'],text=True).splitlines()[0],
        c11_compile_flags=['-std=c11','-O3','-Wall','-Wextra','-Werror'],c11_source_sha256={p:m.sha(m.HERE/p) for p in ('audit.c','skeleton.c')},
        c11_fresh_counts=native,c11_skeleton_and_radius=extra,c11_matches_fresh_reference=True)
    return f
def main():
    digests={name:digest for digest,name in [line.split() for line in (m.HERE/'references/SHA256SUMS').read_text().splitlines()]}
    for name in ('spatial_matrix.json','pscc_five_cities.json','fig1_v3_case_data.json','finite_quotient_audit.json'):
        assert m.sha(m.HERE/'references'/name)==digests[name]
    mat=matrix(); m.save(D/'spatial_matrix_v4.json',mat)
    f=finite();m.save(D/'finite_quotient_audit_v4.json',f)
    p=m.read(D/'pscc_five_cities_v4.json')
    assert len(p['rows'])==20 and p['envelope_checks']==36 and sum(sum(e['multiplicity'] for e in r['envelopes']) for r in p['rows'])==500
    assert p['rows']==m.read(m.HERE/'references/pscc_five_cities.json')['rows']
    assert p['extra_classes_vs_restricted_global']==0
    print(mat['counts']['all'],flush=True)
if __name__=='__main__': main()
