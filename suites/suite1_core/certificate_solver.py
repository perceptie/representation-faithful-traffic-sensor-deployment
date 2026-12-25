"""Exact bounded-budget path cuts. Dominance is rebuilt on each relaxation, never on the raw graph."""
from collections import defaultdict
from time import monotonic

import numpy as np
import pulp
from pace_opt import solvers
from production import seed_plan
from split_benchmark.kernels import Kernel

def undominated(paths,costs,affordable):
    incidence=defaultdict(int)
    for i,S in enumerate(paths):
        bit=1<<i
        for a in S: incidence[a]|=bit
    unique={}
    for a in sorted(incidence,key=lambda x:(costs[x],x)):
        if a in affordable: unique.setdefault(incidence[a],a)
    # An equal-or-cheaper superset of the path incidences can replace an item.
    # Process larger supports first within each cost class.
    kept=[]; bybit=defaultdict(list)
    for mask,a in sorted(unique.items(),key=lambda p:(costs[p[1]],-p[0].bit_count(),p[1])):
        bits=[]; m=mask
        while m:
            bit=m&-m; bits.append(bit); m^=bit
        bucket=min((bybit[b] for b in bits),key=len)
        if any(mask & ~other==0 for other in bucket): continue
        kept.append(a)
        for b in bits: bybit[b].append(mask)
    return set(kept)

def enumeration(family,costs,budget,ceiling=650):
    """All inclusion-minimal covers of one finite path family, or None to use ordinary path rows."""
    calls=0; candidates=set()
    def visit(rows,selected,left):
        nonlocal calls
        calls+=1
        if calls>5500 or len(candidates)>ceiling: raise OverflowError
        if not rows:
            candidates.add(frozenset(selected)); return
        options=min((tuple(a for a in support if costs[a]<=left) for support in rows),key=len)
        for a in options:
            visit([row for row in rows if a not in row],(*selected,a),left-costs[a])
    try:visit(family,(),budget)
    except OverflowError:return None
    keep=[]
    for S in sorted(candidates,key=lambda s:(len(s),tuple(sorted(s)))):
        if not any(T<=S for T in keep):keep.append(S)
    return keep

def relaxation(family,costs,weights,budget,deadline):
    paths=[S for rows in family for S in rows]
    kept=undominated(paths,costs,{i for i,c in enumerate(costs) if c<=budget})
    m=pulp.LpProblem('Dominance_reduced_path_master',pulp.LpMaximize)
    x={a:pulp.LpVariable(f'x{a}',cat='Binary') for a in sorted(kept)}
    y=[pulp.LpVariable(f'y{i}',cat='Binary') for i in range(len(weights))]
    m+=pulp.lpSum(w*v for w,v in zip(weights,y))
    m+=pulp.lpSum(costs[a]*v for a,v in x.items())<=budget
    union_variables={}
    for i,rows in enumerate(family):
        reduced=[]
        for S in sorted({S&kept for S in rows},key=lambda s:(len(s),tuple(sorted(s)))):
            if not any(U<=S for U in reduced): reduced.append(S)
        alternatives=enumeration(reduced,costs,budget)
        if alternatives is None:
            for S in reduced: m+=y[i]<=pulp.lpSum(x[a] for a in S)
        else:
            indicators=[]
            for S in alternatives:
                if len(S)==1: indicators.append(x[next(iter(S))]); continue
                if S not in union_variables:
                    h=pulp.LpVariable(f'group{len(union_variables)}',cat='Binary')
                    for a in S:m+=h<=x[a]
                    union_variables[S]=h
                indicators.append(union_variables[S])
            m+=y[i]<=pulp.lpSum(indicators)
    exact,has,_=solvers._cbc(m,deadline-monotonic(),1)
    if not has:return None, None
    selected={a for a,v in x.items() if (v.value() or 0)>.5}
    value=sum(w for w,v in zip(weights,y) if (v.value() or 0)>.5)
    assert sum(costs[a] for a in selected)<=budget
    return selected,value if exact else None

def solve(g,qs,costs,budget,limit,progress):
    start=monotonic(); deadline=start+limit
    best_plan=seed_plan(g,qs,costs,'max_cov',budget)['selected_plan']
    weights=[q[2] for q in qs]
    best=sum(weights[i] for i in solvers._coverage(g,qs,best_plan))
    bound=sum(weights)
    kernel=Kernel(g)
    base=np.ones(kernel.n,dtype=np.float64)
    labels=np.array([group[0] if group else -1 for group in g.labels])
    # Separate on the actual physical or hub graph. Discard unaffordable sites only in the master.
    rng=np.random.default_rng(20261206)
    family=[set() for _ in qs]
    iterations=0
    def info():
        return dict(objective=best,bound=bound,selected_plan=sorted(best_plan),iterations=iterations,
            total_cuts=sum(map(len,family)),status='optimal' if best==bound else 'time_limit')
    def add(i,support):
        supp=frozenset(a for a in support if costs[a]<=budget)
        if not any(old<=supp for old in family[i]):
            family[i]={old for old in family[i] if not supp<old}; family[i].add(supp)
    def separate(i,plan,reps):
        nonlocal base
        s,t,_=qs[i]
        blocked=np.zeros(kernel.n,dtype=bool)
        for a in plan:blocked[list(g.site_ports[a])]=True
        for j in range(reps):
            per=np.ones(len(costs)) if j==0 else rng.uniform(.05,2,size=len(costs))
            length=base.copy()*.001
            labelled=labels>=0
            length[labelled]+=per[labels[labelled]]
            length[blocked]=np.inf
            for _ in range(budget+1):
                S,_=kernel.shortest(length,s,t)
                if S is None:break
                add(i,S)
                if not S:break
                for a in S:length[list(g.site_ports[a])]=np.inf
    progress(info())
    for i in range(len(qs)): separate(i,(),3)
    while monotonic()<deadline and best<bound:
        iterations+=1
        plan,upper=relaxation(family,costs,weights,budget,deadline)
        if plan is None: break
        hits=solvers._coverage(g,qs,plan)
        value=sum(weights[i] for i in hits)
        if value>best:best,best_plan=value,plan
        if upper is not None:bound=min(bound,upper)
        assert best<=bound
        progress(info())
        if best==bound or upper is None: break
        for i in range(len(qs)):
            if i not in hits and all(not plan.isdisjoint(S) for S in family[i]):
                separate(i,plan,2)
    return info()
