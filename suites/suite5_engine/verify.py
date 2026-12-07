from itertools import combinations
from math import isclose,isfinite
from random import Random
from time import monotonic
import numpy as np
from pace_opt.abstract_graph import Graph,weighted_path
from pace_opt.pp_kernel import Fragment
from production_evidence import replay,closure
from engine import optimize
from common import OUT,write
from native import Paths,distinct
from quotient import private_quotient


def plans(n):
    return (set(a) for i in range(n+1) for a in combinations(range(n),i))


def main():
    rng=Random(20261130)
    checks=oracle_checks=full=0
    for i in range(20):
        n=9
        g=Graph.create(n,[(u,v) for u in range(n) for v in range(n)
                          if u!=v and rng.random()<.21],[(2,3,4),(5,6),(7,),(8,)])
        qs=[(0,1,1),(1,0,1)]
        q,ix,_=private_quotient(g)
        c=[rng.randrange(1,5) for _ in g.site_ports]
        z=None
        for S in plans(len(c)):
            b={v for a in S for v in g.site_ports[a]}
            qb={ix[v] for v in b}
            for u in range(n):
                if u in b: continue
                seen=closure(g,u,b)
                seen2=closure(q,ix[u],qb)
                if any((v in seen)!=(ix[v] in seen2) for v in range(n) if v not in b):
                    raise AssertionError('PSCC survivors')
                checks+=1
            ev=replay(g,qs,c,S)
            if ev['covered']==len(qs): z=ev['cost'] if z is None else min(z,ev['cost'])
        fs=[Fragment(g,s,t,w,j) for j,(s,t,w) in enumerate(qs)]
        p=Paths(g,fs)
        x=np.array([rng.choice([.1,.25,.5,.6,.95]) for _ in c])
        weights=[sum(x[a] for a in group) for group in g.labels]
        for f,row,repeat,dist,hit in p.run(x):
            walk=weighted_path(g,f.s,f.t,weights)
            assert (walk is None)==(not isfinite(dist))
            if walk: assert isclose(dist,sum(weights[v]+1e-5*bool(g.labels[v]) for v in walk[1:]))
            assert hit==(isfinite(dist) and sum(x[a] for a in row)<1-1e-4)
            exact=any(sum(x[a] for a in S)<1-1e-4 and f.t in closure(g,f.s,{v for a in range(len(c)) if a not in S for v in g.site_ports[a]}) for S in plans(len(c)))
            outcome,support,_=distinct(p,f,x,monotonic()+2)
            if (outcome=='violated')!=exact or outcome=='unknown': raise AssertionError('distinct oracle')
            oracle_checks+=1
        if z is not None:
            r=optimize(g,qs,c,4,lambda state:None)
            assert r['status']=='optimal' and r['objective']==z and r['replay']['covered']==len(qs)
            full+=1
    # Negative cumulative shortest path with a repeat; the other path costs
    # .8 distinctly but 1.6 cumulatively. The fallback must find it.
    g=Graph.create(9,[(0,2),(2,3),(3,4),(4,1),(0,5),(5,6),(6,1)],[(2,3),(4,),(5,6)])
    f=Fragment(g,0,1,1,0)
    p=Paths(g,[f])
    x=np.array([.2,.85,.8])
    row=p.run(x)[0]
    assert row[2] and not row[4]
    out,win,_=distinct(p,f,x,monotonic()+2)
    assert out=='violated' and win=={2}
    # A strict cutoff beneath an integer covering optimum must be certified infeasible.
    from master import solve
    tri={frozenset((0,1)):None,frozenset((0,2)):None,frozenset((1,2)):None}
    status,_,dual,_=solve(tri,[1,1,1],set(),False,None,monotonic()+5)
    assert status=='optimal' and dual==1.5
    status,*_=solve(tri,[1,1,1],set(),True,2,monotonic()+5)
    assert status=='infeasible',status
    write(OUT/'verification.json',dict(seed=20261130,graphs=20,quotient_survivor_source_checks=checks,
          exhaustive_oracle_checks=oracle_checks,exhaustive_optimum_checks=full,
          dedicated_revisit_miss=True,strict_cutoff_test=True,rational_dual_test=True))
    print('verification passed',checks,oracle_checks,full)

if __name__=='__main__': main()
