"""Independent small witnesses for threshold quantifiers, envelope order and recourse."""
from fractions import Fraction as F
from itertools import combinations
from math import inf
import json
from pathlib import Path
from time import monotonic

from finite import adjacency, graph_data, PAIRS, PLANS
from reliability import Problem, Weights, compact, optimized_cut


def explicit(graph):
    edges=[(u,v) for u,row in enumerate(graph.adjacency) for v in row]
    owners=list(graph.owners)
    for a in sorted({a for row in owners for a in row}):
        h=len(owners)
        vertices=[u for u,row in enumerate(graph.owners) if a in row]
        owners.append((a,))
        edges.extend((u,v) for p in vertices for u,v in ((h,p),(p,h)))
    return Problem.build(adjacency(len(owners),edges),tuple(owners))


def measure(graph,plan,weights,pair,distinct):
    return Weights(graph,plan,weights).search(*pair,distinct,need_cut=False)[0]


def checks():
    diagonals=0
    for mask in range(4096):
        phys,hub=graph_data(mask,15),graph_data(mask,15,hub=True)
        for selected in PLANS:
            mp,mq=Weights(phys,selected,(2,5)),Weights(hub,selected,(2,5))
            for s in range(4):
                if any(a in selected for a in phys.owners[s]):
                    continue
                for distinct in (False,True):
                    assert mp.search(s,s,distinct)[0]==mq.search(s,s,distinct)[0]==0
                    diagonals+=1
    # Both ports connected only via site B. tau exceeds every finite physical simple-path charge.
    edges=[(u,3) for u in (0,1,2)]+[(3,v) for v in (0,1,2)]
    mask=sum(1<<PAIRS.index(e) for e in edges)
    p,q=graph_data(mask,15),graph_data(mask,15,hub=True)
    equal_tests,unequal_distances=0,0
    for plan in PLANS:
        for pair in PAIRS:
            if any(a in plan for u in pair for a in p.owners[u]):
                continue
            for distinct in (False,True):
                physical=measure(p,plan,(2,5),pair,distinct)
                hub=measure(q,plan,(2,5),pair,distinct)
                assert physical<10 and hub<10
                equal_tests+=1
                unequal_distances+=physical!=hub
    # The explicit transfer includes three owner occurrences. The merged block includes just one.
    mask=sum(1<<PAIRS.index(e) for e in ((0,1),(1,2),(2,1),(2,3)))
    merge={}
    for tag,kwargs in (("P",{}),("Q",{"hub":True}),("M",{"merge":True})):
        graph=graph_data(mask,15,**kwargs)
        merge[tag]=[measure(graph,{0},(2,5),(0,3),distinct) for distinct in (False,True)]
    assert merge=={"P":[4,2],"Q":[4,2],"M":[2,2]}
    # Strictly positive physical/hub optimum gap for 95% with heterogeneous rates.
    owners=((),(0,),(1,),(),(2,),(2,))
    g=Problem.build(adjacency(6,[(0,1),(1,2),(2,3),(0,4),(5,2)]),owners)
    h=explicit(g)
    c,w=[1,1,1],[3,7,5]
    rec={}
    for kind,distinct in (("port",False),("site",True)):
        psol,_=optimized_cut(g,[(0,3)],c,w,9,distinct)
        qsol,plan=optimized_cut(h,[(0,3)],c,w,9,distinct)
        sub,_=optimized_cut(g,[(0,3)],c,w,9,distinct,allowed=plan)
        greedy=set(plan)
        for a in sorted(plan):
            if measure(g,greedy-{a},w,(0,3),distinct)>=9:
                greedy.remove(a)
        z,v,zq=psol["objective"],sub["objective"],qsol["objective"]
        rec[kind]={"P":z,"Q":zq,"greedy":len(greedy),"subset":v,
                   "delta":[zq-len(greedy),len(greedy)-v,v-z]}
        assert (z,zq,rec[kind]["delta"])==(2,3,[1,0,0])
    # Correct probability and additive potentials do not require integral x in the original log units.
    # Fractional test on rational weights checks an independently constructed truncated potential.
    potchecks=0
    for g in (g,h):
        for x in ((F(1,3),F(1,2),F(2,3)), (F(0),F(1),F(0))):
            weights=[F(v)*u for u,v in zip(x,(2,3,5))]
            for t in range(len(g.owners)):
                for tau in (F(1), F(7,3), F(4)):
                    dist=[measure(g,{0,1,2},weights,(0,v),False) for v in range(len(g.owners))]
                    d=[min(tau,dist[v]) for v in range(len(g.owners))]
                    assert d[0]==0 and all(d[v]-d[u]<=sum(weights[a] for a in g.owners[v])
                              for u,row in enumerate(g.adjacency) for v in row)
                    assert (dist[t]>=tau)==(d[t]>=tau)
                    potchecks+=1
    return dict(surviving_diagonal_checks=diagonals,single_threshold_equal_tests=equal_tests,unequal_distances=unequal_distances,
                merge_witness=merge,heterogeneous_p95_recourse=rec,fractional_potential_tests=potchecks)


if __name__=="__main__":
    out=checks()
    Path("edge_checks.json").write_text(json.dumps(out,indent=2)+"\n")

