import hashlib
import itertools
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path
from statistics import median

import pulp
from pace_opt.abstract_graph import Graph,hub_graph
from production_evidence import digest,replay
from production_matrix import matrix
from split_benchmark import kernels
from production import CAP,evaluate,save
from statistics_v4 import CITIES,METHODS,stats,summaries
from combine import combine,combine_enumeration

NAMES=dict(mincost='exp1_mincost_v4',equal='exp2_maxcov_equal_v4',gravity='exp2_maxcov_gravity_v4',radius='exp3_radius_v4')
def load(p):return json.loads(Path(p).read_bytes())
def data():
    parts={s:[] for s in NAMES}
    for f in Path('cases').glob('*.json'):
        r=load(f); parts[r['stage']].append(r)
    for s,rows in parts.items():
        mat=matrix({'mincost':'exp1','equal':'exp2','gravity':'exp2','radius':'exp3'}[s])
        expected={c.key:i for i,c in enumerate(mat) if c.part in ('1','2','3a')}
        assert len(rows)==len(expected) and {r['case_id'] for r in rows}==set(expected)
        rows.sort(key=lambda r:expected[r['case_id']])
    return parts

def check_weighted_toy():
    # Overlapping OD paths, separated ports on a shared site, and unequal demands.
    g=Graph.create(9,[(0,3),(3,6),(1,4),(4,7),(0,5),(5,7),(1,8),(8,6)],[(3,4),(5,),(8,)],3)
    h=hub_graph(g)
    qs=[(0,6,123),(1,7,8),(0,7,46),(1,6,1000)]
    costs=[2,1,1]
    checks=0
    for budget in (0,1,2,3):
        for name,target in (('PACE-Opt',g),('Hub-Opt',h)):
            z=max(replay(target,qs,costs,S)['coverage'] for i in range(4)
                  for S in itertools.combinations(range(3),i) if sum(costs[a] for a in S)<=budget)
            r,_=evaluate(name,g,h,qs,costs,'max_cov',budget)
            assert r['status']=='optimal' and z==r['objective']
            checks+=1
    return checks

def verify(parts):
    pins={p['case_id']:p for p in load('reproduce/reference.json')['cases']}
    composite=load('reproduce/prior_composite.json')
    hist=composite['equal']; counter=Counter()
    minref={(r['spec']['city'],r['spec']['regime'],r['spec']['cost'],r['spec']['seed']):r for r in parts['mincost']}
    for stage,rows in parts.items():
        ismax=stage in ('equal','gravity')
        for r in rows:
            pin=pins[r['case_id']]; counter['fingerprinted_rows']+=1
            assert all(r[k]==pin[v] for k,v in [('costs_sha256','costs'),('od_sha256','od'),('graphml_sha256','graph')])
            assert set(r['runs'])==set(METHODS if stage=='mincost' else METHODS[:2])
            for name,v in r['runs'].items():
                assert v['wall_s']<=CAP and v['status'] in ('time_limit','heuristic','optimal')
                ev=v.get('physical_replay'); value=v.get('objective')
                assert ev and value is not None
                counter['physical_plan_replays']+=1
                assert re.fullmatch('[0-9a-f]{64}',ev['plan_sha256'])
                own=v.get('hub_replay',ev)
                if ismax:
                    assert own['coverage']==value and ev['coverage']>=own['coverage'] and own['cost']==ev['cost']<=r['budget']['value']
                else: assert own['cost']==ev['cost']==value and own['covered']==ev['covered']==25
                if name=='Hub-Opt': counter['additional_hub_model_replays']+=1
                if stage=='mincost' and name in METHODS[2:]:
                    expected=composite['deterministic_replays'][r['case_id']][name]
                    assert ev==expected,(r['case_id'],name,ev,expected)
                    counter['deterministic_v2_v3_method_replay_matches']+=1
                bound=v.get('bound')
                if v['status']=='optimal': assert value==bound
                if stage!='gravity':
                    old=pin['validation']['Q' if name=='Hub-Opt' else 'P']
                    lb,ub=(value,bound) if ismax else (bound,value)
                    assert lb is None or old['upper'] is None or lb<=old['upper']
                    assert ub is None or old['lower'] is None or ub>=old['lower']
                    counter['historical_interval_checks']+=1
                    counter['historical_point_optimum_checks']+=int(old['lower']==old['upper'] and old['lower'] is not None)
            if ismax:
                c=r['spec']; minrow=minref[c['city'],c['regime'],c['cost'],c['seed']]
                if minrow['runs']['PACE-Opt']['status']=='optimal':
                    zp=minrow['runs']['PACE-Opt']['objective']
                    assert max(1,round(c['ratio']*zp))==r['budget']['value'] and zp==r['budget']['z_P_ref']
                    counter['budget_revalidated_from_fresh_physical_certificates']+=1
                if stage=='equal':
                    old=hist[r['case_id']]
                    assert r['budget']['value']==old['budget']
                    for field,name in [('Phi_P','PACE-Opt'),('Phi_Q','Hub-Opt')]:
                        v=r['runs'][name]; z=old[field]
                        if z is not None:
                            assert v['objective']<=z<=v['bound']
                            counter['published_composite_maxcov_optima_checked']+=1
                if stage=='gravity':
                    d=r['physical_od_distances_m']; med=median(d)
                    assert r['median_distance_m']==med
                    assert r['w_q']==[min(1000,max(1,round(100*(x/med)**-1.5))) for x in d]
                else: assert r['w_q']==[1]*25
                assert digest(r['w_q'])==r['weights_sha256'] and len(r['w_q'])==25 and sum(r['w_q'])==r['total_weight']
                if r['jointly_certified']:
                    loss=r['runs']['PACE-Opt']['objective']-r['hub_physical_coverage']
                    assert r['coverage_loss']==loss>=0
                    pct=100*loss/r['runs']['PACE-Opt']['objective'] if r['runs']['PACE-Opt']['objective'] else None
                    assert r['coverage_loss_pct']==pct
            else:
                rec=r['recourse']
                if rec['status']=='optimal':
                    p,q=(r['runs'][n]['objective'] for n in METHODS[:2])
                    assert rec['delta_greedy']+rec['delta_synergy']+rec['delta_subst']==q-p
                    assert rec['hub_only_necessary_count']==rec['necessary_hub_count']-rec['necessary_physical_count']
                    for k,target in [('greedy_replay',q-rec['delta_greedy']),('subset_replay',rec['v_P'])]:
                        assert rec[k]['covered']==25 and rec[k]['cost']==target
                        counter['physical_plan_replays']+=1; counter['recourse_plan_replays']+=1
    for e,w in zip(parts['equal'],parts['gravity'],strict=True):
        for k in ('case_id','spec','budget','od_sha256','costs_sha256','graphml_sha256'):assert e[k]==w[k]
    v=composite['composite_cost']
    p=next(r for r in parts['mincost'] if r['case_id']==v['case'])['runs']['PACE-Opt']
    assert p['bound']<=v['value']<=p['objective']
    for row in load('network_morphology.json')['rows']:
        for rad,level in row['intersection_consolidation'].items():
            k=row['city']+'_'+rad
            assert level['clusters']==composite['consolidation_clusters'][k]
            counter['v3_consolidation_counts_matched']+=1
    counter['weighted_toy_exhaustive_checks']=check_weighted_toy()
    return dict(**counter,matched_equal_gravity_pairs=80,replay_errors=0,bound_conflicts=0,
        historically_joint_equal=sum(x['Phi_P'] is not None and x['Phi_Q'] is not None for x in hist.values()),
        historic_unresolved_equal=[k for k,v in hist.items() if v['Phi_P'] is None or v['Phi_Q'] is None],
        gravity_historical_reference='First weighted run; no matching prior weighted optimum.',
        cbc_binary_sha256=hashlib.sha256(Path(pulp.PULP_CBC_CMD().path).read_bytes()).hexdigest(),
        port_split_binary_sha256=hashlib.sha256(Path(kernels.__file__).with_name('native.so').read_bytes()).hexdigest())

def summary(parts,summary,checks,morph,inference):
    flat={s:v['all'] for s,v in summary.items()}
    out=['# Suite 1 · Five-network production results','',
         'All 370 cases ran on a single dedicated compute host. Each PACE-Opt and Hub-Opt solve had an independent 180 s wall-clock cap. Each CBC process used one solver thread.','',
         '| Matrix | Physical optimum | Hub optimum | Both optimal | Exact recourse |',
         '|---|---:|---:|---:|---:|']
    for stage,label in [('mincost','Min-Cost'),('equal','Equal-weight Max-Cov'),('gravity','Gravity-weighted Max-Cov'),('radius','Radius Min-Cost')]:
        z=flat[stage]; n=z['scheduled']
        out.append(f"| {label} | {z['physical_certified']}/{n} | {z['hub_certified']}/{n} | {z['joint']}/{n} | {z.get('recourse_certified','—')} |")
    primary=checks['primary_180s_certified_counts']
    out+=['',f"The first 180 s solves jointly certified {primary['mincost']['joint']}/90 Min-Cost, {primary['equal']['joint']}/80 equal-weight, {primary['gravity']['joint']}/80 gravity-weighted and {primary['radius']['joint']}/120 radius cases. "
        f"The {checks['supplemental_bounded_solves']} open Max-Cov models received a separate 180 s path-cut solve. Complete budget-limited separator enumeration was then run on {checks['enumeration_bounded_solves']} remaining models, certifying {checks['enumeration_direct_certificates']} directly. Each verification solve had its own 180 s cap. The table includes supplementary certificates. The affected JSON rows retain every timed attempt.",'',
        '## Min-Cost and radius sensitivity','',
        '| City | Hub cost premium, median / max | Premium, median / max (%) | Port-Split / optimal cost, median / max |',
        '|---|---:|---:|---:|']
    def fmt(v):return f'{v:.2f}'.rstrip('0').rstrip('.')
    def mm(d):return '—' if not d['n'] else f"{fmt(d['median'])} / {fmt(d['maximum'])}"
    for c in ('all',*CITIES):
        z=summary['mincost'][c]
        out.append(f"| {c.title() if c=='all' else c} | {mm(z['hub_premium'])} | {mm(z['hub_premium_pct'])} | {mm(z['Port-Split_cost_ratio'])} |")
    z=flat['mincost']
    out+=['',f"Hub cost exceeded physical cost on {z['hub_premium']['positive']}/{z['joint']} jointly certified instances. "
        f"Greedy pruning, additional subset synergy and global substitution saved respectively {mm(z['delta_greedy'])}, {mm(z['delta_synergy'])} and {mm(z['delta_subst'])} cost units (median / maximum). "
        f"The median / maximum count of hub-only necessary members was {mm(z['hub_only_necessary_count'])}.",'',
        '| Method | Cost / physical optimum, median / max |','|---|---:|']
    for m in METHODS[2:]: out.append(f"| {m} | {mm(z[m+'_cost_ratio'])} |")
    out+=['','| Footprint (m) | Joint / scheduled | Strict hub premium | Premium, median / max (%) |','|---:|---:|---:|---:|']
    for rr in (15,20,30,50):
        z=summary['radius']['r='+str(rr)]
        out.append(f"| {rr} | {z['joint']}/{z['scheduled']} | {z['hub_premium']['positive']} | {mm(z['hub_premium_pct'])} |")
    out+=['','## Deploying hub plans at equal budgets','',
        'Loss is the certified physical optimum minus the physical replay of the returned hub optimum. The percentage denominator is the physical optimum. Hub optima can tie, so the replay refers to the returned plan. Percentage summaries omit zero physical optima.','',
        '| Matrix | Positive loss / joint | Loss, median / max | Percent loss, median / max |','|---|---:|---:|---:|']
    for s in ('equal','gravity'):
        z=flat[s]
        out.append(f"| {s.title()} | {z['deployment_loss']['positive']}/{z['joint']} | {mm(z['deployment_loss'])} | {mm(z['deployment_loss_pct'])} |")
    out+=['','Gravity weights use the median of the 25 unblocked directed shortest road distances within each workload. Integer weights use nearest-even rounding of 100 times the distance ratio to the power −1.5, clamped to [1,1000].','',
        '| Gravity maximum | City, workload, seed and budget | Physical optimum | Hub model | Hub on physical roads | Lost demand | Lost (%) |','|---|---|---:|---:|---:|---:|---:|']
    for title,metric in [('Absolute','coverage_loss'),('Relative','coverage_loss_pct')]:
        xs=[r for r in parts['gravity'] if r[metric] is not None]
        v=max(r[metric] for r in xs)
        for r in xs:
            if r[metric]!=v: continue
            c=r['spec']; desc=f"{c['city']}, {c['regime']}-{c['cost']}, {c['seed']}, B={r['budget']['value']}"
            out.append(f"| {title} | {desc} | {r['runs']['PACE-Opt']['objective']} | {r['runs']['Hub-Opt']['objective']} | {r['hub_physical_coverage']} | {r['coverage_loss']} | {fmt(r['coverage_loss_pct'])} |")
    out+=['','## Road morphology','',
        '| City | Road vertices / directed arcs | One-way (%) | Global / private non-mutual sites (%) | Multiport sites (%) | Mean segment (m) | Nodes/km² | Vertex reduction at 15 / 50 m (%) |',
        '|---|---:|---:|---:|---:|---:|---:|---:|']
    for r in morph:
        proxy=r['parallel_divided_proxy']; levels=r['intersection_consolidation']
        out.append(f"| {r['city']} | {r['road_vertices']} / {r['directed_road_arcs']} | {fmt(100*r['one_way_arc_fraction'])} | {fmt(100*proxy['global_non_mutual_share'])} / {fmt(100*proxy['private_non_mutual_share'])} | {fmt(100*r['ports_per_site']['share_ge2'])} | {fmt(r['directed_segment_length_m']['mean'])} | {fmt(r['spatial_density']['vertices_per_km2'])} | {fmt(100*levels['15']['vertex_reduction_fraction'])} / {fmt(100*levels['50']['vertex_reduction_fraction'])} |")
    bycity={r['city']:r for r in morph}
    c,d=sorted(CITIES,key=lambda c:bycity[c]['one_way_arc_fraction'],reverse=True)[:2]
    out+=['',f"{c} and {d} have the largest one-way arc fractions ({fmt(100*bycity[c]['one_way_arc_fraction'])}% and {fmt(100*bycity[d]['one_way_arc_fraction'])}%). "
        f"Privately non-mutual footprints account for {fmt(100*bycity[c]['parallel_divided_proxy']['private_non_mutual_share'])}% and {fmt(100*bycity[d]['parallel_divided_proxy']['private_non_mutual_share'])}% of their sites, respectively. "
        f"The corresponding median hub price premiums are {fmt(summary['mincost'][c]['hub_premium_pct']['median'])}% and {fmt(summary['mincost'][d]['hub_premium_pct']['median'])}%. "
        'Global non-mutual reachability allows arbitrary road detours. Private reachability excludes other candidate sites and measures which co-located ports can lose mutual access under site selection. The association with hub premiums is descriptive across these five extracts.']
    out+=['','## Verification and inference','',
        f"Fresh raw-physical replays passed for {checks['physical_plan_replays']} primary method and recourse plans and {checks['supplemental_physical_replays']+checks['enumeration_physical_replays']} supplemental plans. The {checks['additional_hub_model_replays']+checks['supplemental_hub_replays']+checks['enumeration_hub_replays']} additional hub-graph replays also passed. "
        f"All 370 graph, OD and cost fingerprints matched. All 80 weighted cases matched the equal-weight case and budget. "
        f"The prior v2/v3 interval comparisons found {checks['bound_conflicts']} conflicts, including {checks['historical_point_optimum_checks']} comparisons against point optima. "
        f"Eight primary and 92 supplemental graph-model checks matched exhaustive site-set enumeration. Another 35 finite relaxation checks matched exhaustive purchase enumeration.",'',
        'stats_core_v4.json contains all 15 pairwise Min-Cost contrasts, recourse components, Max-Cov and radius contrasts. It records Wilcoxon signed-rank statistics, Holm-adjusted p-values, Kerby rank-biserial effects, seeded 10,000-draw paired percentile intervals and exact sign tests across five network medians and means. The smallest two-sided sign-test p-value with five nonzero city effects is 0.0625.','',
        'PACE uses the frozen exact path-cut solver. Its feasible start also considers Port-Split for Min-Cost and budget-feasible unions of endpoint or per-OD port cuts for Max-Cov. The start is constructed and evaluated within each 180 s solve. Historical costs supply the prescribed budgets and post-solve checks. Independently rerun 20 m radius cases may select different tied hub optima.']
    out+=['','| Paired contrast | Eligible | Median difference [95% bootstrap CI] | Rank-biserial r | Holm p | Five-city median sign p |',
          '|---|---:|---:|---:|---:|---:|']
    targets={('mincost_pairwise','Hub-Opt minus PACE-Opt'):'Min-Cost hub premium',
             ('equal_maxcov','optimal physical demand minus hub deployment'):'Equal-weight deployment loss',
             ('gravity_maxcov','optimal physical demand minus hub deployment'):'Gravity-weighted deployment loss'}
    for test in inference['tests']:
        key=(test['family'],test['contrast'])
        if key in targets:
            lo,hi=test['median_difference_ci95']
            out.append(f"| {targets[key]} | {test['eligible']} | {fmt(test['median_difference'])} [{fmt(lo)}, {fmt(hi)}] | {fmt(test['rank_biserial'])} | {test['p_holm']:.3g} | {test['city_median_sign_test']['p']:.3g} |")
    unresolved=[r for rs in parts.values() for r in rs if not r['jointly_certified'] or r.get('recourse',{}).get('status','optimal')!='optimal']
    old=checks['historic_unresolved_equal']
    newly=sum(r['jointly_certified'] and r['case_id'] in old for r in parts['equal'])
    out+=['',f"The published equal-weight cohort left {len(old)} of 80 cases open. This rerun jointly certified {newly} of those {len(old)}."]
    if unresolved:
        out+=['','### Cases with an open certificate','','Intervals are lower to upper. Max-Cov uses the feasible value as its lower bound.','',
            '| Matrix | City, regime, seed, radius, budget | Physical interval | Hub interval | Recourse |','|---|---|---:|---:|---|']
        for r in unresolved:
            c=r['spec']
            def interval(n):
                v=r['runs'][n]; ends=sorted((v['objective'],v['bound']));return f"[{ends[0]}, {ends[1]}]"
            out.append(f"| {r['stage']} | {c['city']} {c['regime']}-{c['cost']} {c['seed']} {c['radius']} m B={r.get('budget',{}).get('value','—')} | {interval('PACE-Opt')} | {interval('Hub-Opt')} | {r.get('recourse',{}).get('status','—')} |")
    return '\n'.join(out)+'\n'

def main():
    parts=data()
    initial=combine(parts)
    initial.update(combine_enumeration(parts))
    evidence=verify(parts)
    evidence.update(initial)
    summary_data=summaries(parts)
    infer=stats(parts)
    morph=load('network_morphology.json')['rows']
    assert len(morph)==len(CITIES)
    for s,n in NAMES.items():
        rs=parts[s]
        save(Path(n+'.json'),dict(matrix=s,scheduled=len(rs),cap_s=CAP,summary=summary_data[s],rows=rs))
    save(Path('stats_core_v4.json'),dict(verification=evidence,**infer))
    Path('summary_suite1_core.md').write_text(summary(parts,summary_data,evidence,morph,infer))
    files=[p for p in Path('reproduce').glob('*') if p.is_file()]
    files+=list(Path('.').glob('*.json'))+[Path('summary_suite1_core.md')]
    Path('SHA256SUMS').write_text(''.join(f'{hashlib.sha256(f.read_bytes()).hexdigest()}  {f}\n' for f in sorted(files)))
if __name__=='__main__': main()
