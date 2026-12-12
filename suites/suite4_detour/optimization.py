"""Certificate-producing integer path-cut master for interception and per-port reliability."""
import os
from collections import Counter
from time import monotonic
from pathlib import Path
import numpy as np
import pulp
from inputs import WORK
from graph import INF
from shared_modules.spatial.fast_master import master as binary_master
from pace_opt.solvers import _cbc

CAP=180

def weighted_master(cuts,c,tau,remaining):
    model=pulp.LpProblem("detour_port_score",pulp.LpMinimize)
    ids=sorted({a for row in cuts for a,k in row})
    x={a:pulp.LpVariable(f"x{a}",cat=pulp.LpBinary) for a in ids}
    model+=pulp.lpSum(int(c[a])*x[a] for a in ids)
    for row in sorted(cuts):
        model+=pulp.lpSum(k*x[a] for a,k in row)>=tau
        scale=max(k for _,k in row)
        if 1<scale<tau:
            model+=pulp.lpSum(x[a] for a,k in row)>=(tau+scale-1)//scale
    exact,has,infeasible=_cbc(model,remaining(),1)
    assert not infeasible
    return exact, {a for a in ids if (x[a].value() or 0)>.5} if has else None

def endpoint_pool(g,qs,c,depth=3):
    """A feasible-plan heuristic. Search always certifies before using its result."""
    ends=set()
    for s,t,L in qs:
        for u,adj in ((s,g.adj),(t,g.back)):
            seen={u};front=[u]
            for i in range(depth+1):
                nxt=[]
                for v in front:
                    ends.update(g.labels[v])
                    for z,_ in adj[v]:
                        if z not in seen:
                            nxt.append(z);seen.add(z)
                front=nxt
    return ends

def solve(g,qs,c,weights,tau,base=(),seeds=(),plans=(),cap=CAP):
    start=monotonic(); deadline=start+cap
    remaining=lambda:deadline-monotonic()
    c=np.asarray(c,dtype=int); weights=np.asarray(weights,dtype=np.uint8)
    binary=tau==1; base=set(base); baseban=g.mask(base)
    cuts=set(seeds)
    best=None; lb=0; rounds=0; calls=0
    def price(plan,qs=qs,diversity=1,only_check=False):
        nonlocal calls
        ban=g.mask(base|plan) if binary else baseban
        charge=g.zero if binary else g.mask(plan,weights,tau)
        rows=set()
        for s,t,L in qs:
            local=ban.copy() if diversity>1 else ban
            for i in range(diversity):
                if remaining()<=0:raise TimeoutError
                seq=g.witness(s,t,L,local,charge,tau);calls+=1
                if not len(seq):break
                if only_check:return False
                hits=g.hits(seq,s,t)
                row=(frozenset(hits) if binary else tuple(sorted((a,min(tau,int(weights[a])*n)) for a,n in hits.items())))
                if binary and not row or not binary and sum(k for a,k in row)<tau:raise ValueError("uncuttable")
                rows.add(row)
                if diversity>1:
                    for a in hits:
                        for v in g.groups[a]:local[v]=1
        return True if only_check else rows
    def cost(p):return sum(int(c[a]) for a in p)
    def improve(cand):
        nonlocal best
        cand=set(cand)-base
        if best is None or cost(cand)<cost(best):
            if price(cand,only_check=True):best=cand
    def result(status,p=None):
        return dict(status=status,objective=cost(p) if p is not None else None,
                    lower_bound=lb if status!="infeasible" else None,optimal=cost(p) if status=="optimal" else None,
                    seconds=monotonic()-start,cap_s=cap,integer_master_rounds=rounds,separation_calls=calls,
                    cuts=len(cuts)),p,cuts
    try:
        allsites=set(range(len(c)))-base
        if not price(allsites,only_check=True):return result("infeasible")
        best=allsites
        if price(set(),only_check=True):return result("optimal",set())
        for p in plans:improve(p)
        pool=endpoint_pool(g,qs,c,3 if binary else 6)-base
        if price(pool,only_check=True):
            # Prune without allocating/checking every query after each removed label:
            # only ODs reached in the previous feasibility test can fail (all checked here).
            for a in sorted(pool,key=lambda a:(-int(c[a]),a)):
                sub=pool-{a}
                if price(sub,only_check=True):pool=sub
            improve(pool)
        if len(best)<250:
            for a in sorted(best):
                cuts.update(price(best-{a}))
        trial=set()
        while remaining()>0:
            fresh=price(trial,diversity=3 if binary else 2)
            if not fresh:
                improve(trial)
                if cost(best)==lb:return result("optimal",best)
            cuts.update(fresh)
            if not cuts:raise AssertionError("empty master")
            rounds+=1
            if binary:exact,candidate=binary_master(cuts,c,remaining)
            else:exact,candidate=weighted_master(cuts,c,tau,remaining)
            if candidate is None:break
            trial=candidate
            if exact:lb=max(lb,cost(trial))
            if lb==cost(best):return result("optimal",best)
            if not exact:break
    except TimeoutError:
        pass
    except ValueError as exc:
        if str(exc)!="uncuttable":raise
        return result("infeasible")
    return result("time_limit",best)

