"""Optional regeneration of the Amsterdam path packings.

Compile the S5 library and install highspy 1.16.1 before running. This is
a search aid. The checker reconstructs the original graphs and verifies
the supplied prices and paths without any optimisation software.
"""
import argparse
import json
import math
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import highspy as hs
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
os.environ["PACE_BASE"]=str(ROOT)
sys.path[:0]=[str(ROOT/"suites"/"suite2_spatial"),str(ROOT/"suites"/"suite5_engine"),str(ROOT)]

from native import Paths
from generate_spatial_bound import exact

from shared_modules.quotient.probe_common import road, physical, clusters
from shared_modules.spatial.spectrum import construct
from pace_opt.abstract_graph import Graph, hub_graph
from pace_opt.workloads import costs_for, sample_grid


def generate(H,real,q,costs,mapped=None):
    cost=np.array(costs,dtype=float)
    n=len(cost)
    paths=Paths(H,[SimpleNamespace(s=s,t=t,qid=i) for i,(s,t,w) in enumerate(q)])
    rng=np.random.default_rng(20261213)

    def fresh():
        lp=hs.Highs()
        for k,v in [("output_flag",False),("threads",1),("solver","simplex"),("presolve","off"),
                    ("primal_feasibility_tolerance",1e-8),("dual_feasibility_tolerance",1e-8)]:
            lp.setOptionValue(k,v)
        lp.addCols(n,cost,np.zeros(n),np.full(n,hs.kHighsInf),0,[],[],[])
        return lp

    lp=fresh()
    rows=[]; which=[]; known=set()

    def add(new):
        indices=[]; first=[]
        for support,idx in new:
            if support in known: continue
            assert support
            known.add(support); rows.append(support); which.append(idx)
            first.append(len(indices)); indices.extend(sorted(support))
        if not first:return 0
        l=len(first)
        assert lp.addRows(l,np.ones(l),np.full(l,hs.kHighsInf),len(indices),first,indices,np.ones(len(indices)))==hs.HighsStatus.kOk
        return l


    def separate(x):
        # Add valid rows even if some other violated rows have not been located.
        out=[]
        for f,row,rep,val,hit in paths.run(x,eps=1e-7):
            if hit:out.append((row,f.qid))
        # Penalties diversify paths. Only the original weights enter the test.
        for tries in range(3):
            penalty=rng.random(n)*(.001 if tries==0 else .02)
            if tries:
                for row,i in out:
                    ii=np.fromiter(row,dtype=int)
                    penalty[ii]+=.02 if tries==1 else .002
            for f,row,rep,val,hit in paths.run(x+penalty,eps=0,physical=x):
                if hit:out.append((row,f.qid))
        return add(out)

    for i in range(200):
        assert lp.run()==hs.HighsStatus.kOk
        x=np.clip(np.asarray(lp.getSolution().col_value),0,1)
        if not separate(x):break
    else:raise RuntimeError("No candidate after 200 rounds")
    print("objective",lp.getObjectiveValue(),"cuts",len(rows),flush=True)
    y=np.asarray(lp.getSolution().row_dual)
    use=np.flatnonzero(y>1e-9)
    supports=[rows[i] for i in use]
    weights=exact(supports,y[use],costs)
    den=math.lcm(*(v.denominator for v in weights))
    records=[]
    for i,w in zip(use,weights):
        j=which[i]
        s,t,_=(mapped if mapped is not None else q)[j]
        records.append([j,int(w*den),walk(real,s,t,rows[i],mapped is not None)])
    print("dual",sum(weights),len(records),flush=True)
    return dict(denominator=den,paths=records)


def walk(H,s,t,r,exempt):
    stack=[s];prev={s:None}
    assert exempt or set(H.labels[s])<=r
    for u in stack:
        if t in prev:break
        for v in H.adj[u]:
            if v not in prev and ((exempt and v==t) or r.issuperset(H.labels[v])):
                prev[v]=u
                stack.append(v)
    path=[]
    while t is not None:
        path.append(t);t=prev[t]
    return list(reversed(path))


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new path (must not exist)")
    args = parser.parse_args()
    if not __debug__: parser.error("Keep assertions enabled")
    g,sites=physical("Amsterdam",20)
    qs=sample_grid(g,"Prox",25,20261130)
    c=costs_for(g,"Hetero",20261130)
    Q=hub_graph(g)
    # Search on the single-site quotient and expand each route on Q.
    def convert(v):
        if v<g.nroad:return v
        a,=g.labels[v]
        return g.nroad+a
    quotient=Graph.create(g.nroad+len(c),((convert(u),convert(v)) for u,v in g.edges()),[(i+g.nroad,) for i in range(len(c))],g.nroad)
    roadnet=road("Amsterdam")
    mp=clusters(roadnet.nodes,20)
    C,meta=construct(roadnet,sites,"absorb",20,mp)
    # Represent multiple labels on a cluster by a chain. Enter the
    # source after the chain and leave the destination before its chain.
    groups=[[] for a in c]
    N=len(C.adj)
    edges=[(2*u+1,2*v) for u,v in C.edges()]
    count=2*N
    for v,L in enumerate(C.labels):
        prev=v*2
        for a in L:
            nxt=count;count+=1;groups[a].append(nxt);edges.append((prev,nxt));prev=nxt
        edges.append((prev,2*v+1))
    clone=Graph.create(count,edges,groups,2*N)
    qs1=[(mp[s],mp[t],w) for s,t,w in qs]
    qs2=[(2*s+1,2*t,w) for s,t,w in qs1]
    result = {}
    for k,model,real,q,m in [("P",g,g,qs,None), ("Q",quotient,Q,qs,None), ("C",clone,C,qs2,qs1)]:
        print(k,flush=True)
        data=generate(model,real,q,c,m)
        result[k]=data
    with args.output.open("x", encoding="utf-8") as out:
        print(json.dumps(result, separators=(",",":")),file=out)
