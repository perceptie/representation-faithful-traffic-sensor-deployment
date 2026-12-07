from collections import Counter, defaultdict
from math import ceil
from fractions import Fraction
from time import monotonic

import numpy as np
from pace_opt.solvers import _bundle, _lift_support, solve_pace_greedy
from production_evidence import replay
from master import solve
from native import Paths, distinct
from primal import PortSplit
from root_budget import budget_root
from quotient import prepare


def optimize(graph, queries, costs, limit, checkpoint):
    if any(c!=int(c) or c<=0 for c in costs): raise ValueError('positive integer costs required')
    start=monotonic()
    end=start+limit
    c=np.array(costs,dtype=float)
    stats=dict(status='time_limit', wall_s=0., master_s=0., lp_s=0., dijkstra_s=0.,
               lp_calls=0, integer_calls=0, root=[], fallback={}, rounding=[], cut_count=0,
               initial=None, rounded=None, lp_bound=None, bound=0, certificate=None)
    plan=set(range(len(costs)))
    evidence=replay(graph,queries,costs,plan)
    if evidence['covered']!=len(queries): raise ValueError('all-site physical infeasibility')
    best=evidence['cost']
    rows={}
    def emit(phase):
        stats.update(wall_s=monotonic()-start, phase=phase, objective=best, selected_plan=sorted(plan),
                     replay=evidence, cut_count=len(rows))
        checkpoint(stats)
    def candidate(proposed):
        nonlocal plan,best,evidence
        price=sum(costs[a] for a in proposed)
        if price<best:
            check=replay(graph,queries,costs,proposed)
            if check['covered']!=len(queries) or check['cost']!=price:
                raise AssertionError('physical incumbent mismatch')
            best,plan,evidence=price,set(proposed),check
        return price
    def complete(proof):
        if stats['bound']>best: raise AssertionError('invalid bound')
        stats.update(status='optimal',certificate=proof,bound=best)
        emit('finished')
        return stats
    def add(row):
        if not row: raise ValueError('empty separation row')
        rows[frozenset(row)]=None
    stats.update(split=None, split_s=0., rounding_s=0., initial_flows=None, kernel_s=0.)
    emit('greedy')
    tic=monotonic()
    greedy=solve_pace_greedy(graph,queries,costs)
    if not greedy['feasible']: raise AssertionError('greedy infeasible')
    stats['greedy']=candidate(set(greedy['selected_plan']))
    stats['greedy_s']=monotonic()-tic
    low_cut=stats['greedy']<=12 and len(queries)>=25
    stats['path']='low_cut' if low_cut else 'standard'
    stats['initial']=best
    emit('kernel')
    kernel_start=monotonic()
    kernel,stats['pscc']=prepare(graph,queries,costs)
    stats['kernel_s']=monotonic()-kernel_start
    forced=kernel.forced
    const=sum(costs[a] for a in forced)
    fragments=kernel.fragments
    groups=defaultdict(list)
    for f in fragments: groups[id(f.graph)].append(f)
    pricers=[Paths(fs[0].graph,fs) for fs in groups.values()]
    split=None
    if not low_cut:
        emit('initial_split')
        tic=monotonic()
        split=PortSplit(graph,queries,costs)
        raw,flows=split.repair(c,())
        stats['split']=candidate(raw)
        stats.update(initial=best,split_s=monotonic()-tic,initial_flows=flows)
    emit('packing')
    # Pool disjoint path supports across ODs as well as within each OD.
    bundle_lb=0
    for f in fragments:
        packed=list(_bundle(f,set(),True,True,True,costs,3))
        for row in packed: add(row)
        bundle_lb=max(bundle_lb,sum(min(costs[a] for a in row) for row in packed))
    occupied=set()
    disjoint=0
    for row in sorted(rows,key=lambda r:(len(r),tuple(sorted(r)))):
        if occupied.isdisjoint(row):
            occupied.update(row)
            disjoint+=min(costs[a] for a in row)
    l0=const+max(disjoint,bundle_lb)
    stats.update(packing_bound=l0,bound=l0)
    if l0==best: return complete('packing')
    if l0>best: raise AssertionError('packing exceeds physical upper bound')
    lp_start=monotonic()
    lp_end=min(end,lp_start+(2. if low_cut else .15*limit))
    max_rounds=4 if low_cut else (5 if best<=12 else 25)
    emit('root_lp')
    def price(snapshot):
        previous=None
        stalled=0
        last_x=None
        fallback=Counter()
        def add_witness(f,row):
            lifted=_lift_support(f,set(row),costs,domain_mask=f.domain_mask)
            add(lifted)
        for i in range(1,max_rounds+1):
            if monotonic()>=lp_end:
                stats['gate']='time'
                break
            stats['lp_calls']+=1
            snapshot(None)
            proof={}
            status,values,dual,seconds=solve(rows,costs,forced,False,None,lp_end,proof)
            if status!='optimal':
                stats['gate']='time'
                break
            x=last_x=np.zeros(len(costs))
            for a,v in values.items(): x[a]=v
            objective=const+sum(costs[a]*v for a,v in values.items())
            stats['lp_bound']=max(stats['lp_bound'] or 0,float(dual))
            stats['bound']=max(stats['bound'],ceil(dual))
            record=dict(round=i,objective=objective,dual_numerator=dual.numerator,
                        dual_denominator=dual.denominator,dual_check=proof,solve_s=seconds)
            stats['root'].append(record)
            if stats['bound']>best: raise AssertionError('LP dual exceeds feasible upper bound')
            if stats['bound']==best:
                stats['gate']='closed'
                snapshot(values)
                return
            snapshot(values)
            before=len(rows)
            negative=[]
            tic=monotonic()
            for paths in pricers:
                for f,row,repeat,dist,hit in paths.run(x):
                    if hit: add_witness(f,row)
                    elif repeat: negative.append((paths,f))
            elapsed=monotonic()-tic
            stats['dijkstra_s']+=elapsed
            record.update(separation_and_lifting_s=elapsed, cumulative_cuts=len(rows)-before,
                          repeated_negative=len(negative))
            fractional=any(1e-6<v<1-1e-6 for v in values.values())
            if len(rows)==before and fractional and negative:
                fallback_end=min(lp_end,monotonic()+.6)
                for j,(paths,f) in enumerate(negative):
                    if monotonic()>=fallback_end:
                        fallback['budget_skipped']+=len(negative)-j
                        break
                    outcome,row,count=distinct(paths,f,x,fallback_end)
                    fallback[outcome]+=1
                    fallback['states']+=count
                    if row is not None: add_witness(f,row)
            stats['fallback']=dict(fallback)
            record['new_cuts']=len(rows)-before
            stalled=stalled+1 if previous is not None and objective-previous<1e-3 else 0
            previous=objective
            snapshot(None)
            if len(rows)==before: stats['gate']='no_new_rows'
            elif best<=10 and i==1 and (float(dual)-l0)>=.95*(best-l0): stats['gate']='low_gap'
            elif stalled>=2: stats['gate']='two_plateaus'
            elif i==max_rounds: stats['gate']='round_cap'
            else: continue
            break
        snapshot(None)

    # Retain only fully received valid rows and dual certificates at the watchdog.
    lp_keys=('lp_calls','lp_bound','bound','root','dijkstra_s','fallback','gate')
    last_values=budget_root(price,rows,stats,lp_keys,lp_end,low_cut)
    last_x=None
    if last_values is not None:
        last_x=np.zeros(len(costs))
        for a,v in last_values.items(): last_x[a]=v
    stats['lp_s']=monotonic()-lp_start
    if stats['bound']==best: return complete('root_dual')
    stats['rounding_gate']='no_lp_solution' if last_x is None else 'adaptive'
    if last_x is not None:
        emit('rounding')
        # Forced variables are absent from the reduced LP but equal one.
        last_x[list(forced)]=1.
        tic=monotonic()
        cache={}
        residual=c*(1-np.minimum(.99,last_x))
        if split is None: split=PortSplit(graph,queries,costs)
        for index,theta in enumerate((.5,.3,.1,.2,.4,.6,.7,.8),start=1):
            seed=frozenset(np.flatnonzero(last_x>=theta).tolist())
            if seed not in cache:
                repaired,flows=split.repair(residual,seed)
                cache[seed]=(candidate(repaired),flows)
            cost,flows=cache[seed]
            stats['rounding'].append(dict(threshold=theta,cost=cost,flow_calls=flows))
            stats.update(rounded=best,rounding_s=monotonic()-tic)
            emit('rounding')
            if best==stats['bound']:
                stats['rounding_gate']='closed'
                return complete('lp_rounding')
            if len(queries)<=25 and best-stats['bound']<=2:
                stats['rounding_gate']='small_gap'
                break
            if index==2 and len(queries)<50 and best-stats['bound']<3:
                stats['rounding_gate']='two_pass_gap'
                break
        else:
            stats['rounding_gate']='full_and_repair'
            repaired,flows=split.repair(c*(1-.95*last_x),())
            stats['rounding'].append(dict(method='reduced_cost',cost=candidate(repaired),flow_calls=flows))
        stats.update(rounded=best,rounding_s=monotonic()-tic)
        if stats['bound']==best: return complete('lp_rounding')
    while monotonic()<end:
        if stats['bound']>best: raise AssertionError('lower bound exceeds replay')
        if monotonic()>=end-.20: break
        stats['integer_calls']+=1
        emit('integer_master')
        status,values,lower,seconds=solve(rows,costs,forced,True,best,end-.20)
        stats['master_s']+=seconds
        if status=='infeasible': return complete('strict_cutoff_infeasible')
        if status!='optimal': break
        stats['bound']=max(stats['bound'],lower)
        chosen=forced|{a for a,v in values.items() if v>.5}
        emit('integer_separation')
        before=len(rows)
        for f in fragments:
            for row in _bundle(f,chosen,True,True,True,costs,3): add(row)
        if len(rows)==before:
            candidate(chosen)
            if lower!=best: raise AssertionError('integer optimum mismatch')
            return complete('replayed_integer_optimum')
        emit('integer_separation')
    emit('finished')
    return stats
