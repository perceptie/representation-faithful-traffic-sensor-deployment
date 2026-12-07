"""Exhaustive finite certificates on anonymous, deliberately constructed graphs."""
import itertools
import random
from collections import Counter
from fractions import Fraction
import numpy as np
from graph import Graph,INF
from replay import MISS,reliability

def toy(n,edges,groups):
    adj=[{} for _ in range(n)]
    labels=[[] for _ in range(n)]
    for u,v,w in edges:
        adj[u][v]=min(adj[u].get(v,INF),w)
    for a,vs in enumerate(groups):
        for v in vs:labels[v].append(a)
    return Graph(([list(row.items()) for row in adj],labels,groups,list(range(n))),"P")

def paths(g,s,t):
    def visit(v,seen,length):
        if v==t:
            yield seen,length
            return
        for w,l in g.adj[v]:
            if w not in seen:
                yield from visit(w,(*seen,w),length+l)
    return list(visit(s,(s,),0))

def example(spacing,hub=False,quotient=False,approach=55):
    # Terminals 0,1; site A owns 2; site B owns 3,4.
    edges=[(0,2,50),(2,1,50),(0,3,approach),(3,4,spacing),(4,3,spacing),(4,1,approach)]
    groups=[[2],[3,4]]
    if quotient:
        return toy(4,[(min(u,3),min(v,3),w) for u,v,w in edges if min(u,3)!=min(v,3)],[[2],[3]])
    if hub:
        for a,vs in enumerate(groups):
            h=5+a
            for v in vs:edges.extend(((v,h,0),(h,v,0)))
        return toy(7,edges,[[2,5],[3,4,6]])
    return toy(5,edges,groups)

def evaluate(g,L):
    routes=paths(g,0,1)
    passes={}
    for mask in range(4):
        plan={a for a in range(2) if mask>>a&1}
        b=g.mask(plan)
        allowed=[l for vs,l in routes if all(not b[v] for v in vs)]
        escaped=bool(allowed and min(allowed)<=L)
        assert escaped==bool(len(g.witness(0,1,L,b,g.zero,1)))
        passes[mask]=not escaped
    return passes

def theorem():
    theta=(100,115,130,150,200,INF)
    cases=[]; zero_checks=0
    for L in theta:
        raw=evaluate(example(20),L);q=evaluate(example(20,hub=True),L)
        reduced=evaluate(example(20,quotient=True),L)
        assert q==reduced
        z=evaluate(example(0),L)
        assert z==evaluate(example(0,quotient=True),L)
        zero_checks+=len(z)
        def vector(f):return [i for i in range(4) if f[i]]
        cases.append(dict(L=None if L==INF else L,P_feasible_masks=vector(raw),Q_feasible_masks=vector(q),
                          zero_SCC_feasible_masks=vector(z)))
    assert 1 in cases[1]["P_feasible_masks"] and 1 not in cases[1]["Q_feasible_masks"]
    sequence=[]
    for M in (1,2,10,100,10000):
        costs=[0,1,M,1+M]
        ratios=[]
        for row in cases:
            z=[min(costs[mask] for mask in row[k]) for k in ("P_feasible_masks","Q_feasible_masks")]
            ratios.append(str(Fraction(z[1],z[0])))
        assert ratios[:3]==["1",str(M+1),"1"]
        sequence.append(dict(M=M,ratios=ratios))
    matrix_example=[]
    for L in (115,130,150):
        fits=[evaluate(example(25,hub=h,approach=60),L) for h in (False,True)]
        opts=[min([0,1,10,11][m] for m in range(4) if f[m]) for f in fits]
        matrix_example.append(dict(L=L,zP=opts[0],zQ=opts[1],ratio=str(Fraction(opts[1],opts[0]))))
    assert [row["ratio"] for row in matrix_example]==["1","11","1"]
    return dict(vertices=["s","t","A","B1","B2"],private_SCC_arcs=[["B1","B2",20],["B2","B1",20]],
                other_arcs=[["s","A",50],["A","t",50],["s","B1",55],["B2","t",55]],
                shortest_physical=100,positive_SCC_after_select_A=dict(P_distance=130,quotient_distance=110,L=115),
                zero_SCC_replay_plan_threshold_comparisons=zero_checks,enumerated=cases,
                cost_family="c(A)=1, c(B)=M for any positive integer M. For L in [100,115,130], the successive ratios are [1,M+1,1].",
                nonmonotone_on_prespecified_grid=dict(approach=60,spacing=25,M=10,enumerated=matrix_example),
                ratios_for_sample_costs=sequence,at_115="zP=1; zQ=1+M",
                minimality_scope="For disjoint footprints, distinct unowned terminals, and strictly positive finite optima in a one-OD deletion audit: a nontrivial private site SCC needs two ports; a finite ratio above one needs another selectable site and thus a third port. Five original vertices attain these bounds. No minimum over different modelling conventions is asserted.")

def check_random():
    rng=random.Random(20261130)
    checks=Counter()
    for j in range(28):
        n=rng.randrange(5,9)
        edges=[(i,i+1,rng.randrange(0,8)) for i in range(n-1)]
        edges+= [(u,v,rng.randrange(0,14)) for u in range(n) for v in range(n) if u!=v and rng.random()<.19]
        groups=[[],[],[]]
        for v in range(1,n-1):groups[rng.randrange(3)].append(v)
        g=toy(n,edges,groups); ps=paths(g,0,n-1); d=min(l for vs,l in ps)
        for theta in (115,150,None):
            L=INF if theta is None else d*theta//100
            admiss=[vs for vs,l in ps if l<=L]
            for mask in range(8):
                sel={a for a in range(3) if mask>>a&1}
                b=g.mask(sel)
                hit=[Counter(a for v in vs for a in g.labels[v] if a in sel) for vs in admiss]
                assert bool(len(g.witness(0,n-1,L,b,g.zero,1)))==any(not c for c in hit)
                checks["binary_deletion"]+=1
                for tau,ws in ((2,[1]*3),(9,[3,5,7])):
                    weights=np.asarray(ws)
                    portfail=any(sum(k*ws[a] for a,k in h.items())<tau for h in hit)
                    assert bool(len(g.witness(0,n-1,L,g.zero,g.mask(sel,weights,tau),tau)))==portfail
                    checks["independent_port_separation"]+=1
                    if portfail:continue
                    a=reliability(g,[(0,n-1,L)],sel,ws,tau,[3,5,7])
                    sitefail=any(sum(ws[k] for k in h)<tau for h in hit)
                    assert a["site_leaks"]==int(sitefail)
                    probs=[max(product(MISS[[3,5,7][k]]**(1 if distinct else count) for k,count in h.items()) for h in hit) for distinct in (False,True)]
                    assert probs==list(map(Fraction,(a["port_worst_escape"],a["site_worst_escape"])))
                    checks["independent_certified_plan_site_and_probability_replay"]+=1
    return dict(checks)

def product(values):
    p=Fraction(1)
    for v in values:p*=v
    return p

if __name__=="__main__":
    from inputs import WORK,write
    write(WORK/"cache/finite.json",dict(theorem_6=theorem(),exhaustive_random=check_random()))

