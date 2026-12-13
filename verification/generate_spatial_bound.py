"""Optional search for the Rotterdam spatial certificate.

Run after compiling the Suite 5 C library. This uses highspy 1.16.1 and
NumPy to propose paths and an integer plan. The published instance needs
only one forced site beyond the LP to produce a matching plan. Selecting
that site is a heuristic. The dual bound below uses the *unforced* model.
An independent check uses only the original graphs, the path vertex lists,
the selected sites and integer arithmetic. Alternative simplex bases can
produce different evidence or require further search.
"""
import argparse
from collections import defaultdict
from fractions import Fraction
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
from public_case import build, m
from native import Paths
from check_spatial_bound import CASE, verify

def exact(supports,approx,costs):
    cols=defaultdict(list)
    for t,r in enumerate(supports):
        for k in r:cols[k].append(t)
    base={}
    close=[(v,costs[k]) for k,v in cols.items() if abs(sum(approx[i] for i in v)-costs[k]) < 1.e-5]
    for terms,rhs in sorted(close,key=lambda r:len(r[0])):
        line={i:Fraction(1) for i in terms}
        rhs=Fraction(int(rhs))
        while line:
            k=min(line)
            p=line.pop(k)
            if k not in base:
                base[k]=({i:b/p for i,b in line.items()},rhs/p)
                break
            vec,b=base[k];rhs-=b*p
            for j,w in vec.items():
                val=line.get(j,0)-p*w
                if val:line[j]=val
                else:line.pop(j,None)
        else:
            assert rhs==0
        if len(base)==len(supports):break
    assert len(base)==len(supports)
    y=[None]*len(base)
    for i in reversed(range(len(base))):
        line,b=base[i]
        y[i]=b-sum(w*y[j] for j,w in line.items())
    assert min(y)>0
    for a,ind in cols.items():
        assert sum(y[i] for i in ind)<=costs[a]
    return y


def walk(H,s,t,r):
    stack=[s];prev={s:None}
    assert set(H.labels[s])<=r
    for u in stack:
        if t in prev:break
        for v in H.adj[u]:
            if v not in prev and r.issuperset(H.labels[v]):
                prev[v]=u
                stack.append(v)
    path=[]
    while t is not None:
        path.append(t);t=prev[t]
    return list(reversed(path))

def generate():
    ref,I=build(CASE)
    P,qs,costs,base,H,mapping,geom=I
    q=[(mapping[s],mapping[t],w) for s,t,w in qs]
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


    def separate(x,root=False):
        # Add valid rows even if some other violated rows have not been located.
        out=[]
        for f,row,rep,val,hit in paths.run(x,eps=1e-7):
            if hit:out.append((row,f.qid))
        if root or (out and len(out)<7):
            for tries in range(3 if root else 1):
                penalty=rng.random(n)*(.001 if tries==0 else .02)
                if tries or not root:
                    for row,i in out:
                        ii=np.fromiter(row,dtype=int)
                        penalty[ii]+=.02 if tries==1 else .002
                for f,row,rep,val,hit in paths.run(x+penalty,eps=0,physical=x):
                    if hit:out.append((row,f.qid))
        return add(out)

    for i in range(200):
        assert lp.run()==hs.HighsStatus.kOk
        x=np.clip(np.asarray(lp.getSolution().col_value),0,1)
        if not separate(x,root=True):break
    else:raise RuntimeError("No candidate after 200 rounds")
    forced=int(np.argmax(np.minimum(x,1-x)*np.sqrt(cost)))
    source=list(zip(rows,which))
    lp.changeColBounds(forced,1.,1.)
    for i in range(200):
        assert lp.run()==hs.HighsStatus.kOk
        choice=np.clip(np.asarray(lp.getSolution().col_value),0,1)
        if not separate(choice):break
    else:raise RuntimeError("No feasible trial after 200 rounds")
    assert np.max(np.abs(choice-np.rint(choice)))<1e-6
    plan=np.flatnonzero(choice>.5).tolist()
    assert not m.independent(H,q,plan) and not m.independent(P,qs,plan)

    # Rebuild the unrestricted root, then reconstruct a rational solution
    # on the active columns. The proposed active set has no role in the check.
    lp=fresh()
    rows=[]; which=[]; known=set()
    add(source)
    assert lp.run()==hs.HighsStatus.kOk
    y=np.asarray(lp.getSolution().row_dual)
    use=np.flatnonzero(y>1e-9)
    supports=[rows[i] for i in use]
    weights=exact(supports,y[use],costs)
    den=math.lcm(*(v.denominator for v in weights))
    records=[]
    for i,w in zip(use,weights):
        j=which[i]
        s,t,_=q[j]
        records.append([j,int(w*den),walk(H,s,t,rows[i])])
    return dict(case=CASE,seed=m.pc.SEED,graphml_sha256=m.sha(ROOT/"data"/"cities"/"Rotterdam.graph.graphml"),
                costs_sha256=base["costs_sha256"],cohort_sha256=base["cohort_sha256"],
                selected_sites=plan,cost=sum(costs[a] for a in plan),denominator=den,paths=records)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path,help="new certificate path (must not exist)")
    args=parser.parse_args()
    if not __debug__:parser.error("Keep assertions enabled")
    result=generate()
    print(json.dumps(verify(result),indent=2))
    with args.output.open("x",encoding="utf-8") as f:
        print(json.dumps(result,separators=(",",":")),file=f)
