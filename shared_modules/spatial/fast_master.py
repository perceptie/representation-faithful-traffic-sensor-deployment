"""Exact path-cut separation with cost/dominance reduction on each finite master."""
from time import monotonic
import pulp
from pace_opt.abstract_graph import blocked_ports, path, support
from pace_opt.solvers import _cbc


def master(rows, costs, remaining):
    # Equal residual incidence can be replaced by its least-cost column. A column
    # can also be exchanged for a no-dearer superset; recalculate after every cut.
    incidence={}
    for i,row in enumerate(rows):
        for a in row:
            incidence[a]=incidence.get(a,0)|(1<<i)
    by_pattern={}
    for a,mask in incidence.items():
        old=by_pattern.get(mask)
        if old is None or (costs[a],a)<(costs[old],old):
            by_pattern[mask]=a
    survivor=[]
    indexed=[[] for row in rows]
    for mask,a in sorted(by_pattern.items(),key=lambda item:(costs[item[1]],-item[0].bit_count(),item[1])):
        bits=[]
        v=mask
        while v:
            bit=v&-v
            bits.append(bit.bit_length()-1)
            v-=bit
        rare=min(bits,key=lambda i:len(indexed[i]))
        if any((m & mask)==mask for m in indexed[rare]):
            continue
        survivor.append(a)
        for i in bits:
            indexed[i].append(mask)
    keep=set(survivor)
    rows=sorted({frozenset(row & keep) for row in rows},key=lambda r:(len(r),tuple(sorted(r))))
    forced={next(iter(row)) for row in rows if len(row)==1}
    rows=[r for r in rows if forced.isdisjoint(r)]
    if not rows:
        return True,forced
    prob=pulp.LpProblem("restricted_paths",pulp.LpMinimize)
    x={a:pulp.LpVariable(f"a{a}",cat=pulp.LpBinary) for a in sorted(set.union(set(),*rows))}
    prob+=pulp.lpSum(costs[a]*var for a,var in x.items())
    small={}
    for row in rows:
        if any(other<=row for a in row for other in small.get(a,())):
            continue
        prob+=pulp.lpSum(x[a] for a in sorted(row))>=1
        small.setdefault(min(row),[]).append(row)
    exact,has,inf=_cbc(prob,remaining(),1)
    assert not inf
    if not has:
        return False,None
    return exact,forced|{a for a,var in x.items() if (var.value() or 0)>.5}


def runner(method,g,h,qs,costs,mode,budget,limit,callback,recourse):
    start=monotonic()
    remaining=lambda: limit-monotonic()+start
    rows=set()
    lb=0
    iterations=0
    # Obtain a small feasible upper bound using incident labels only, if possible.
    best=set(range(len(costs)))
    initial=set()
    for s,t,w in qs:
        ends=[]
        for adj,u in ((g.adj,s),(g.rev,t)):
            seen={u}
            stack=[u]
            frontier=set()
            while stack:
                for v in adj[stack.pop()]:
                    if v in seen:
                        continue
                    seen.add(v)
                    if g.labels[v]:
                        frontier.add(min(g.labels[v],key=lambda a:(costs[a],a)))
                    else:
                        stack.append(v)
            ends.append(frontier)
        initial.update(min(ends,key=lambda f:(sum(costs[a] for a in f-initial),tuple(sorted(f)))))
    initial_mask=blocked_ports(g,initial)
    if not any(path(g,s,t,blocked_mask=initial_mask) is not None for s,t,w in qs):
        best=initial
    def cost(plan):
        return sum(costs[a] for a in plan)
    def result(status):
        return dict(status=status,selected_plan=sorted(best),objective=cost(best),bound=lb,
                    optimal_value=cost(best) if status=="optimal" else None,
                    total_cuts=len(rows),iterations=iterations)
    callback(result("time_limit"))
    while remaining()>0:
        iterations+=1
        exact,trial=master(rows,costs,remaining) if rows else (True,set())
        if trial is None:
            break
        if exact:
            lb=max(lb,cost(trial))
        if lb==cost(best):
            return result("optimal")
        block=blocked_ports(g,trial)
        fresh=set()
        for s,t,w in qs:
            dead=block.copy()
            for k in range(3):
                walk=path(g,s,t,blocked_mask=dead,minhit=True)
                if walk is None:
                    break
                row=frozenset(support(g,walk))
                if not row:
                    return dict(status="infeasible",selected_plan=None,objective=None,bound=None,optimal_value=None)
                fresh.add(row)
                for a in row:
                    for p in g.site_ports[a]:
                        dead[p]=1
        if not fresh:
            if cost(trial)<cost(best):
                best=trial
            if exact or lb==cost(best):
                assert lb==cost(best)
                return result("optimal")
            break
        assert fresh.isdisjoint(rows)
        rows.update(fresh)
        callback(result("time_limit"))
    return result("time_limit")
