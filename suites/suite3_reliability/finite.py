"""Independent enumeration on four labeled vertices and fixed anonymous mechanisms."""
from collections import Counter
from functools import lru_cache
from fractions import Fraction
from itertools import product
from math import inf
import json
from pathlib import Path
from time import monotonic

from reliability import Problem, Weights, compact, optimized_cut

A, B = 2, 5
PAIRS = [(i,j) for i in range(4) for j in range(4) if i != j]
OWN = ((), (0,), (0,), (1,))
PLANS = [set(), {0}, {1}, {0,1}]


def adjacency(n, edges):
    rows = [[] for _ in range(n)]
    for u,v in edges:
        rows[u].append(v)
    return tuple(tuple(row) for row in rows)


def graph_data(mask, domain, hub=False, merge=False):
    edges = {(u,v) for i,(u,v) in enumerate(PAIRS)
             if mask>>i&1 and domain>>u&1 and domain>>v&1}
    if merge and domain&6 == 6:
        edges = {(1 if u==2 else u,1 if v==2 else v) for u,v in edges}
    n, owners = 4, OWN
    if hub:
        groups = ((1,2),(3,))
        for j,group in enumerate(groups):
            for v in group:
                if domain>>v&1:
                    edges.update(((v,4+j),(4+j,v)))
        n, owners = 6, OWN+((0,), (1,))
    return Problem.build(adjacency(n,sorted(edges)), owners)


def enumerate_from(g,s):
    """DFS over vertex-simple paths, independently accumulating site multiplicities."""
    result = [set() for _ in g.owners]
    def walk(u,visited,na,nb):
        na += 0 in g.owners[u]
        nb += 1 in g.owners[u]
        result[u].add((na,nb))
        for v in g.adjacency[u]:
            if v not in visited:
                walk(v,visited|{v},na,nb)
    walk(s,{s},0,0)
    return result


def distance(signatures, plan, distinct):
    return min((sum((min(1,n) if distinct else n)*w for a,n,w in ((0,i,A),(1,j,B)) if a in plan)
                for i,j in signatures),default=inf)


def reachable(g,s,forbidden=()):
    seen={s}
    fringe=[s]
    while fringe:
        for v in g.adjacency[fringe.pop()]:
            if v not in seen and v not in forbidden:
                seen.add(v)
                fringe.append(v)
    return seen


@lru_cache(None)
def domain_data(mask, domain):
    p,q,m = (graph_data(mask, domain, **opts) for opts in ({},{"hub":True},{"merge":True}))
    safe = domain&6 != 6 or (2 in reachable(p,1,{3}) and 1 in reachable(p,2,{3}))
    oracle = {name:[enumerate_from(g,s) for s in range(4)] for name,g in (("P",p),("Q",q),("M",m))}
    return p,q,m,safe,oracle


def check_finite():
    counts, local = Counter(), Counter()
    confusion = {str(m):Counter() for m in (False,True)}
    for mask in range(4096):
        p,q,_,safe,oracle = domain_data(mask,15)
        equal={False: True,True: True}
        closures = [reachable(p,s) for s in range(4)]
        for plan in PLANS:
            left,right=Weights(p,plan,(A,B)),Weights(q,plan,(A,B))
            for s,t in PAIRS:
                survive=not any(a in plan for a in OWN[s]+OWN[t])
                for distinct in (False,True):
                    lx=distance(oracle["P"][s][t], plan, distinct)
                    rx=distance(oracle["Q"][s][t], plan, distinct)
                    for val,oracle_solver in ((lx,left),(rx,right)):
                        computed, _ = oracle_solver.search(s,t,distinct)
                        counts["separator_checks"]+=1
                        counts["separator_mismatches"]+=int(val!=computed)
                    counts["surviving_checks" if survive else "selected_endpoint_checks"]+=1
                    if survive and lx!=rx:
                        equal[distinct]=False
                    if t not in closures[s] or not survive:
                        continue
                    nodes = [v for v in closures[s] if t in closures[v]]
                    domain=sum(1<<v for v in nodes)
                    submask=sum(1<<i for i,(u,v) in enumerate(PAIRS) if mask>>i&1 and u in nodes and v in nodes)
                    _,_,_,qualified,loc=domain_data(submask,domain)
                    if qualified:
                        reference=distance(loc["P"][s][t],plan,distinct)
                        explicit=distance(loc["Q"][s][t],plan,distinct)
                        ms=1 if domain&6==6 and s==2 else s
                        mt=1 if domain&6==6 and t==2 else t
                        merged=distance(loc["M"][ms][mt],plan,distinct)
                        prefix="site" if distinct else "port"
                        local[prefix+"_safe_OD_checks"]+=1
                        local[prefix+"_explicit_failures"]+=int(reference!=explicit)
                        local[prefix+"_merge_failures"]+=int(reference!=merged)
        for model in equal:
            confusion[str(model)][f"safe={int(safe)},equal={int(equal[model])}"]+=1
    return dict(graphs=4096,weights=[A,B],selections=4,ordered_pairs_excluding_diagonal=12,
                counts=dict(counts),global_confusion=confusion,envelope=local)


def mechanisms():
    # Four compulsory same-site visits, two unowned terminals, private directed cycle.
    cycle=adjacency(6,[(0,1),(1,2),(2,3),(3,4),(4,1),(4,5)])
    owners=((),(0,),(0,),(0,),(0,),())
    q_adj=adjacency(7,[(u,v) for u,adj in enumerate(cycle) for v in adj]+
                    [(a,b) for i in range(1,5) for a,b in ((6,i),(i,6))])
    values={name:[Weights(Problem.build(adj,own),{0},(2,)).search(0,5,d)[0] for d in (False,True)]
            for name,adj,own in (("P",cycle,owners),("Q",q_adj,owners+((0,),)) )}
    assert values=={"P":[8,2],"Q":[6,2]}
    # All four scenarios exhibit the counting effect on one fixed arbitrary graph.
    # q=(0.8,0.65,0.9); the inexpensive first site owns two positions on the sole chain.
    graph=Problem.build(adjacency(6,[(i,i+1) for i in range(5)]),((),(0,),(0,),(1,),(2,),()))
    costs=[1,2,4]
    result=[]
    for tag,w,tau in (("k1",[1]*3,1),("k2",[1]*3,2),("k3",[1]*3,3),
                       ("p90",[5,3,7],7),("p95",[5,3,7],9),("p99",[5,3,7],14)):
        item={"target":tag}
        for kind,distinct in (("port",False),("site",True)):
            answer,plan=optimized_cut(graph,[(0,5)],costs,w,tau,distinct)
            true=min((sum(costs[a] for a in P) for bits in product((0,1),repeat=3)
                for P in [{a for a,flag in enumerate(bits) if flag}]
                if sum(w[a]*(1 if distinct or a!=0 else 2) for a in P)>=tau),default=inf)
            assert answer["objective"]==true
            item[kind]=answer
            if kind=="port":
                item["leaked_OD"]=int(Weights(graph,plan,w).search(0,5,True)[0]<tau)
                if tag.startswith("p"):
                    item["site_escape_of_port_plan"]=str(Fraction(1,1)*__import__("math").prod(
                        [Fraction(1,5),Fraction(7,20),Fraction(1,10)][a] for a in plan))
        item["compact_port"]=compact(graph,[(0,5)],costs,w,tau)
        assert item["compact_port"]["objective"]==item["port"]["objective"]
        result.append(item)
    # Independent exact comparison of integer threshold encoding and rational probabilities.
    checks=0
    for ns in product(range(6),repeat=3):
        escape=Fraction(7,20)**ns[0]*Fraction(1,5)**ns[1]*Fraction(1,10)**ns[2]
        score=sum(x*y for x,y in zip(ns,(3,5,7)))
        for epsilon,tau in zip((Fraction(1,10),Fraction(1,20),Fraction(1,100)),(7,9,14)):
            assert (escape<=epsilon)==(score>=tau)
            checks+=1
    return dict(explicit_hub_counterexample=values,integer_encoding_checks=checks,synthetic=result)


if __name__=="__main__":
    start=monotonic()
    report=dict(finite=check_finite(),mechanisms=mechanisms())
    report["wall_s"]=monotonic()-start
    Path("finite.json").write_text(json.dumps(report,indent=2)+"\n")

