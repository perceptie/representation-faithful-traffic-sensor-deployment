from collections import defaultdict
from hashlib import sha256
from itertools import combinations
from math import comb
from statistics import mean,median

import numpy as np
from production_statistics import bootstrap,holm,signed_rank

METHODS=('PACE-Opt','Hub-Opt','Port-Split','PACE-Greedy','OD-Freq','Degree')
CITIES=('Winterswijk','Manhattan','Amsterdam','Utrecht','Rotterdam')

def cluster(vals):
    nonzero=[v for v in vals.values() if v!=0]
    pos=sum(v>0 for v in nonzero)
    n=len(nonzero)
    return dict(city_aggregates=vals,networks=len(vals),positive=pos,negative=n-pos,zero=len(vals)-n,
                p=min(1,2*sum(comb(n,i) for i in range(min(pos,n-pos)+1))/2**n))

def stats(data):
    groups=defaultdict(list)
    def add(family,label,city,d):
        groups[(family,label)].append((city,d))
    for r in data['mincost']:
        city=r['spec']['city']
        for a,b in combinations(METHODS,2):
            x,y=r['runs'][a],r['runs'][b]
            ok=all(z.get('physical_replay') and (k not in METHODS[:2] or z['status']=='optimal')
                   for z,k in ((x,a),(y,b)))
            add('mincost_pairwise',b+' minus '+a,city,y['objective']-x['objective'] if ok else None)
        rec=r['recourse']
        for k in ('delta_greedy','delta_synergy','delta_subst','hub_only_necessary_count'):
            add('mincost_recourse',k,city,rec.get(k))
    for stage in ('equal','gravity'):
        for r in data[stage]:
            c=r['spec']['city']; p,q=(r['runs'][n] for n in METHODS[:2])
            joint=r['jointly_certified']; actual=r['hub_physical_coverage']
            for k,v in [('optimal physical demand minus hub deployment',r['coverage_loss']),
                        ('optimal physical minus modeled hub demand',p['objective']-q['objective'] if joint else None),
                        ('physical minus modeled demand of same hub plan',actual-q['objective'] if joint else None),
                        ('percent physical-optimal demand lost',r['coverage_loss_pct'])]:
                add(stage+'_maxcov',k,c,v)
    er={r['case_id']:r for r in data['equal']}
    for r in data['gravity']:
        e=er[r['case_id']]
        d=None if r['coverage_loss_pct'] is None or e['coverage_loss_pct'] is None else r['coverage_loss_pct']-e['coverage_loss_pct']
        add('paired_weight_sensitivity','gravity minus equal deployment-loss percentage points',r['spec']['city'],d)
    ref={(r['spec']['city'],r['spec']['regime'],r['spec']['seed']):r for r in data['radius'] if r['spec']['radius']==20}
    for r in data['radius']:
        c=r['spec']; rr=c['radius']; city=c['city']; p,q=(r['runs'][n] for n in METHODS[:2])
        premium=q['objective']-p['objective'] if r['jointly_certified'] else None
        add('radius_premium',f'r={rr}: hub minus physical cost',city,premium)
        if rr==20: continue
        base=ref[city,c['regime'],c['seed']]
        for name in METHODS[:2]:
            a,b=r['runs'][name],base['runs'][name]
            add('radius_change',f'{name}: r={rr} minus r=20 cost',city,
                a['objective']-b['objective'] if a['status']==b['status']=='optimal' else None)
        if base['jointly_certified'] and premium is not None:
            delta=premium-(base['runs']['Hub-Opt']['objective']-base['runs']['PACE-Opt']['objective'])
        else: delta=None
        add('radius_change',f'premium: r={rr} minus r=20',city,delta)
    tests=[]
    for (family,label),rows in sorted(groups.items()):
        values=[v for _,v in rows if v is not None]
        by=defaultdict(list)
        for c,v in rows:
            if v is not None: by[c].append(v)
        seed=20261130+int.from_bytes(sha256((family+'|'+label).encode()).digest()[:4],'big')
        res=dict(family=family,contrast=label,scheduled=len(rows),eligible=len(values),seed=seed)
        if values:
            res.update(signed_rank(values),**bootstrap(values,seed),median_difference=median(values),
                city_median_sign_test=cluster({c:median(v) for c,v in by.items()}),
                city_mean_sign_test=cluster({c:mean(v) for c,v in by.items()}))
        tests.append(res)
    for family in sorted({r['family'] for r in tests}):
        group=[r for r in tests if r['family']==family]
        holm(group)
        for member in ('city_median_sign_test','city_mean_sign_test'):
            holm([r[member] for r in group if member in r])
    return dict(bootstrap_replicates=10000,confidence_level=.95,bootstrap_unit='paired instance, with replacement',
        bootstrap_intervals='percentile [.025,.975] for the median difference and Kerby matched-pairs rank-biserial correlation; instance resampling does not model within-city dependence',
        zero_rule='Wilcoxon discards zero differences, assigns tied absolute differences midranks; all-zero p=1 and r_rb=0.',
        wilcoxon='two-sided conditional exact for at most 50 nonzero pairs; otherwise tie-corrected normal with continuity correction',
        holm='Within each named family, separately for instance Wilcoxon and each cluster sign analysis.',
        cluster='Two-sided exact binomial sign test across five city medians (primary) and five city means (sensitivity); ties excluded. With five nonzero concordant cities the smallest two-sided p is .0625.',
        selection='Cost/value comparisons require individual optimality for exact methods and raw feasible replay for heuristics. A percentage is undefined when the physical optimum is zero. Missing observations are counted.',
        tests=tests)

def describe(vals):
    vals=[v for v in vals if v is not None]
    if not vals: return dict(n=0)
    return dict(n=len(vals),minimum=min(vals),median=median(vals),mean=mean(vals),maximum=max(vals),
                q1=float(np.quantile(vals,.25)),q3=float(np.quantile(vals,.75)),positive=sum(v>0 for v in vals))

def summaries(data):
    grouped={}
    for stage,rows in data.items():
        groups={'all':rows}
        groups.update({c:[r for r in rows if r['spec']['city']==c] for c in CITIES})
        if stage=='radius': groups.update({'r='+str(rad):[r for r in rows if r['spec']['radius']==rad] for rad in (15,20,30,50)})
        out={}
        for key,items in groups.items():
            joint=[r for r in items if r['jointly_certified']]
            def obj(r,n): return r['runs'][n]['objective']
            def p(r): return obj(r,'PACE-Opt')
            def q(r): return obj(r,'Hub-Opt')
            summary=dict(scheduled=len(items),joint=len(joint),physical_certified=sum(r['runs']['PACE-Opt']['status']=='optimal' for r in items),
                hub_certified=sum(r['runs']['Hub-Opt']['status']=='optimal' for r in items),
                physical_value=describe([p(r) for r in joint]),hub_value=describe([q(r) for r in joint]))
            if stage in ('mincost','radius'):
                summary.update(hub_premium=describe([q(r)-p(r) for r in joint]),
                    hub_premium_pct=describe([100*(q(r)-p(r))/p(r) for r in joint]),
                    recourse_certified=sum(r['recourse']['status']=='optimal' for r in items))
                for k in ('delta_greedy','delta_synergy','delta_subst','hub_only_necessary_count'):
                    summary[k]=describe([r['recourse'].get(k) for r in joint])
                if stage=='mincost':
                    for name in METHODS[2:]:
                        summary[name+'_cost_ratio']=describe([obj(r,name)/p(r) for r in joint if r['runs'][name].get('physical_replay')])
            else:
                summary['deployment_loss']=describe([r['coverage_loss'] for r in joint])
                summary['deployment_loss_pct']=describe([r['coverage_loss_pct'] for r in joint])
                summary['modeled_loss']=describe([p(r)-q(r) for r in joint])
            out[key]=summary
        grouped[stage]=out
    return grouped
