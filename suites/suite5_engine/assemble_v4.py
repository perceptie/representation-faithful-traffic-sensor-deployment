"""Validate both matrices and compute paired timing and interval comparisons."""
from collections import Counter, defaultdict
from fractions import Fraction
from math import ceil
from statistics import median
import numpy as np
from common import OUT,HERE,CASES,read,write
from production_statistics import signed_rank,bootstrap,holm

METHODS_A=['V'+str(i) for i in range(6)]
METHODS_B=['Naive-Benders','V4','V5']
def capped(r,cap): return r['wall_s'] if r['certified'] else float(cap)
def regimes(r):
    s=r['spec']
    return ('Grid' if s['grid_n'] is not None else 'Urban')+' '+s['regime']
def summary(rows,methods,cap):
    return {m:dict(certified=sum(r['runs'][m]['certified'] for r in rows),
                zero_ip=sum(r['runs'][m]['zero_ip_closure'] for r in rows),
                median_capped_time_s=median(capped(r['runs'][m],cap) for r in rows),
                median_interval_width=median(r['runs'][m]['objective']-r['runs'][m]['bound'] for r in rows),
                median_phase_s={k:median(r['runs'][m]['phase_seconds'][k] for r in rows)
                                for k in rows[0]['runs'][m]['phase_seconds']})
            for m in methods}

def analyze_pairs(rows,baseline,cap,seed,metric):
    pairs=[]
    for r in rows:
        v,b=r['runs']['V5'],r['runs'][baseline]
        if metric=='jointly_certified' and not (v['certified'] and b['certified']): continue
        vt,bt=(capped(v,cap),capped(b,cap)) if metric=='capped_time_to_proof' else (v['wall_s'],b['wall_s'])
        pairs.append(dict(id=r['id'],baseline_s=bt,v5_s=vt,speedup=bt/vt,delta_s=bt-vt,
                          baseline_certified=b['certified'],v5_certified=v['certified']))
    delta=[r['delta_s'] for r in pairs]
    ratios=np.array([r['speedup'] for r in pairs])
    analysis=signed_rank(delta)
    ci=bootstrap(delta,seed)
    samples=np.random.default_rng(seed+1).choice(ratios,(10000,len(ratios)),replace=True)
    return dict(analysis,baseline=baseline,metric=metric,bootstrap_replicates=10000,difference_effect_seed=seed,
                ratio_seed=seed+1,median_delta_s=median(delta),median_speedup=float(np.median(ratios)),
                geometric_mean_speedup=float(np.exp(np.log(ratios).mean())),
                median_speedup_ci95=np.quantile(np.median(samples,axis=1),[.025,.975]).tolist(),
                geometric_mean_speedup_ci95=np.quantile(np.exp(np.log(samples).mean(axis=1)),[.025,.975]).tolist(),
                wins=sum(d>0 for d in delta),ties=delta.count(0),losses=sum(d<0 for d in delta),pairs=pairs,**ci)

def crossover(rows):
    d=[]
    for row in rows:
        r=row['runs']
        v,b=r['V5'],r['V4']
        width=lambda x:x['objective']-x['bound']
        d.append(dict(id=row['id'],v2_interval=[b['bound'],b['objective']],v2_native_interval=[b['native_bound'],b['objective']],
                      v4_interval=[v['bound'],v['objective']],width_reduction=width(b)-width(v),
                      lower_change=v['bound']-b['bound'],upper_reduction=b['objective']-v['objective'],
                      v4_capped_speedup=capped(b,240)/capped(v,240),jointly_certified=v['certified'] and b['certified'],
                      v4_subset=b['bound']<=v['bound'] and v['objective']<=b['objective'],
                      v2_subset=v['bound']<=b['bound'] and b['objective']<=v['objective']))
    both=[r['v4_capped_speedup'] for r in d if r['jointly_certified']]
    return dict(cases=len(rows),methods=summary(rows,METHODS_B,240),jointly_certified=len(both),
                median_joint_v4_speedup=median(both) if both else None,
                median_capped_v4_speedup=median(r['v4_capped_speedup'] for r in d),
                narrower=sum(r['width_reduction']>0 for r in d),equal_width=sum(r['width_reduction']==0 for r in d),
                wider=sum(r['width_reduction']<0 for r in d),strict_containment_v4_in_v2=sum(r['v4_subset'] and not r['v2_subset'] for r in d),
                median_width_reduction=median(r['width_reduction'] for r in d),pairs=d)

def main():
    load=read(OUT/'host_load.json')
    env=load['environment']
    batch=env['batch_id']
    assert load['samples'][-1]['completed']==279
    rows=read(HERE/'inputs.json')['rows']
    obtained=set()
    collisions=defaultdict(list)
    groups=defaultdict(list)
    for r in rows:
        is_a=r['spec']['part']=='4'
        methods=METHODS_A if is_a else METHODS_B
        cap=180 if is_a else 240
        runs={}
        for m in methods:
            path=CASES/(r['id']+'__'+m+'.json')
            t=read(path)
            obtained.add(path.name)
            assert (t['batch_id'],t['case_id'],t['method'],t['cap_s'])==(batch,r['id'],m,cap)
            v=t['result']
            ev=v['independent_raw_replay']
            assert ev['covered']==ev['queries']==r['spec']['queries'] and ev['cost']==v['objective']
            assert 0<=v['native_bound']<=v['bound']<=v['objective'] and 0<v['wall_s']<=cap
            assert abs(sum(v['phase_seconds'].values())-v['wall_s'])<1e-5 and v['independent_replay_s']>=0
            assert v['status'] in ('optimal','time_limit') and v['certified']==(v['status']=='optimal')
            if v['certified']: assert v['bound']==v['objective'] and v['certificate']
            assert v['zero_ip_closure']==(v['certified'] and v['integer_calls']==0)
            if v['root_rational_dual']:
                dual=Fraction(**v['root_rational_dual'])
                assert ceil(dual)<=v['bound']
            assert len(t['cpu'])==1 and t['cpu'][0] in env['worker_cpus']
            lower=Fraction(v['bound'])
            assert lower.denominator==1
            runs[m]=dict(v,replay_valid=True,final_lower_bound_rational=dict(numerator=lower.numerator,denominator=lower.denominator),
                         started_utc=t['started_utc'],finished_utc=t['finished_utc'],cpu=t['cpu'][0])
        intervals=[(v['bound'],v['objective']) for v in runs.values()]+list(r['reference_intervals'].values())
        intersection=[max(i[0] for i in intervals),min(i[1] for i in intervals)]
        assert intersection[0]<=intersection[1],(r['id'],intervals)
        s=r['spec']
        identity=(r['topology'].get('graphml_sha256'),s['grid_n'],s['avg_ports'],s['seed'] if s['grid_n'] else None,r['od_sha256'],r['costs_sha256'])
        collisions[identity].append(intersection)
        groups['A' if is_a else 'B'].append(dict(r,runs=runs,cap_s=cap,crosscheck_intersection=intersection))
    assert all(max(x[0] for x in items)<=min(x[1] for x in items) for items in collisions.values())
    assert {f.name for f in CASES.glob('*.json')}==obtained and len(obtained)==279
    for k,filename,methods,cap in [('A','ablation_v4_30',METHODS_A,180),('B','scaling_v4_33',METHODS_B,240)]:
        group=groups[k]
        assert len(group)==(30 if k=='A' else 33)
        write(OUT/(filename+'.json'),dict(batch_id=batch,cap_s=cap,cases=len(group),completed=len(group)*len(methods),
              replay_passed=len(group)*len(methods),bound_conflicts=0,suite1_overlap_cases=sum('suite1' in r['reference_intervals'] for r in group),
              prior_verified_optimum_cases=sum(any(a==b for a,b in r['reference_intervals'].values()) for r in group),
              summary=summary(group,methods,cap),rows=group))
    comparisons=[]
    for i,metric in enumerate(('capped_time_to_proof','jointly_certified','observed_wall_time')):
        subset=[analyze_pairs(groups['A'],m,180,2026120600+i*100+j*10,metric) for j,m in enumerate(('V0','V4'))]
        holm(subset)
        comparisons.extend(subset)
    strata={k:crossover([r for r in groups['B'] if regimes(r)==k]) for k in ('Urban Esc','Urban Prox','Grid Esc','Grid Prox')}
    assert [v['cases'] for v in strata.values()]==[15,9,6,3]
    closure=Counter((r['archived_v3_zero_ip'],r['runs']['V5']['zero_ip_closure']) for r in groups['A'])
    write(OUT/'stats_engine_v4.json',dict(batch_id=batch,definition='Speedup = baseline / V5. Positive paired difference or Kerby rank-biserial favors V5.',
          primary='Capped time to solver proof. An unproved run scores the full cap. Two two-sided conditional Wilcoxon tests, Holm within metric.',
          sensitivity='Jointly certified and observed wall comparisons are secondary. Each bootstrap resamples complete instance pairs; networks and overlapping cohorts are fixed.',
          ci='Two-sided 95% percentile intervals; deterministic NumPy PCG64, 10000 resamples per estimand.',
          comparisons=comparisons,frontier=strata,frontier_all=crossover(groups['B']),
          adaptive_schedule={label:dict(
              exits=dict(Counter(r['runs']['V5'].get('rounding_gate') or 'closed_before_rounding' for r in group)),
              thresholds_executed=dict(sorted(Counter(sum('threshold' in step for step in r['runs']['V5']['rounding']) for r in group).items())),
              residual_repairs=sum(any(step.get('method')=='reduced_cost' for step in r['runs']['V5']['rounding']) for r in group)
          ) for label,group in groups.items()},
          ablation_zero_ip_transitions=[dict(archived_v3=a,fresh_v4=b,count=closure[a,b]) for a in (False,True) for b in (False,True)]))

if __name__=='__main__': main()

