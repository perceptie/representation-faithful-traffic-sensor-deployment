"""Exhaustive simple-path and plan enumeration, independent of solver separation."""
from fractions import Fraction
from itertools import combinations,product
from math import inf
from time import perf_counter
import numpy as np
from pace_opt.abstract_graph import Graph,hub_graph
from audit import Replay,MISS
from engine import Kernel,solve,site_quotient
from compact import compact


def paths(g,s,t):
    stack=[(s,(s,))]
    while stack:
        u,p=stack.pop()
        if u==t:
            yield p
            continue
        stack.extend((v,p+(v,)) for v in g.adj[u] if v not in p)


def reference(g,qs,selected,w,distinct):
    result=[]
    for s,t in qs:
        v=inf;prob=Fraction(0)
        for p in paths(g,s,t):
            obs=[a for node in p for a in g.labels[node] if a in selected]
            if distinct: obs=set(obs)
            v=min(v,sum(w[a] for a in obs))
            current=Fraction(1)
            if all(x in MISS for x in w):
                for a in obs: current*=MISS[w[a]]
            prob=max(prob,current)
        result.append((v,prob))
    return result


def verify():
    start=perf_counter()
    integer=prob=frac=endtoend=0
    arcs=[(u,v) for u in range(3) for v in range(3) if u!=v]
    qs=[(s,t) for s in range(3) for t in range(3)]
    for code in range(64):
        g=Graph.create(3,[e for i,e in enumerate(arcs) if code>>i&1],[(0,1),(1,2)])
        k=Kernel(g,qs)
        for bits in range(4):
            selected={a for a in range(2) if bits>>a&1}
            a=Replay(g,qs,selected)
            for weights,tau in (([1,1],2),([3,7],9)):
                x=np.array([float(i in selected) for i in range(2)])
                for distinct in (False,True):
                    ref=reference(g,qs,selected,weights,distinct)
                    for i,(v,p) in enumerate(ref):
                        actual=a.minimum(a.queries[i],weights,distinct,inf)
                        assert actual==v
                        integer+=1
                    if distinct:
                        rows=k.exact_site_cuts(x,np.array(weights),tau,perf_counter()+60)
                    else:
                        rows=k.cuts(x,np.array(weights),tau)
                    assert bool(rows)==any(v<tau for v,_ in ref)
                    if weights[0]==3:
                        measured=a.worst_probability(weights)['site' if distinct else 'port']
                        assert Fraction(measured)==max(p for _,p in ref)
                        prob+=1
        for s,t in qs:
            f=Kernel(g,[(s,t)])
            for x in ((.25,.5),(.75,.125)):
                w=np.array([3,7])
                ref=min((sum(w[a]*x[a] for v in p for a in g.labels[v]) for p in paths(g,s,t)),default=inf)
                rows=f.cuts(np.array(x),w,ref if ref!=inf else 15)
                assert not rows
                if ref!=inf:
                    assert f.cuts(np.array(x),w,ref+.01)
                frac+=1
    # Fixed planted examples include a strict false-reliability gap, overlapping
    # ownership above, and certificate transfer through an explicit hub quotient.
    graphs=[Graph.create(5,[(0,1),(1,2),(2,3),(3,4)],[(1,2),(3,)]),
            Graph.create(6,[(0,1),(1,2),(2,5),(0,3),(3,4),(4,5)],[(1,2),(3,),(4,),(2,)]),
            Graph.create(7,[(i,i+1) for i in range(6)]+[(3,1)],[(1,2),(3,),(4,5)])]
    def optimum(g,qs,w,c,t,site):
        return min((sum(c[a] for a in selected) for bits in range(1<<len(c))
            for selected in [{a for a in range(len(c)) if bits>>a&1}]
            if all(v>=t for v,p in reference(g,qs,selected,w,site))),default=None)
    for g in graphs:
        qs=[(0,len(g.adj)-1)]
        c=list(range(1,len(g.site_ports)+1))
        for w,t in (([1]*len(c),2),([7,3,5,3][:len(c)],9)):
            for gg,site,quot in ((g,False,False),(g,True,False),(hub_graph(g),True,True)):
                goal=optimum(gg,qs,w,c,t,site)
                quot=quot and all(len(r)<=1 for r in g.labels)
                kg,kqs=site_quotient(g,qs) if quot else (gg,qs)
                k=Kernel(kg,kqs)
                r,sel,_=solve(k,c,w,t,perf_counter()+60,distinct=(site and not quot))
                assert r['objective']==goal and r['status']==('optimal' if goal is not None else 'infeasible'),(r,goal)
                if sel is not None: assert all(v>=t for v,p in reference(gg,qs,sel,w,site))
                if not site:
                    cr,cp=compact(k,c,w,t,perf_counter()+60)
                    assert cr['objective']==goal
                    if cp is not None: assert all(v>=t for v,p in reference(gg,qs,cp,w,False))
                endtoend+=1
    return dict(directed_graphs=64,all_selections=4,terminals_including_diagonal=9,
        score_distance_comparisons=integer,fractional_checks=frac,exact_probability_comparisons=prob,
        enumerated_optimum_comparisons=endtoend,compact_optimum_comparisons=6,discrepancies=0,wall_s=perf_counter()-start)

