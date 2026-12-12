"""Independently solve costly unbounded instances using the frozen PACE kernel and replay in mm."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import os
import pickle
import json
from inputs import WORK,write,digest
from run import inputs,model,queries,baseline,audit,key
from pilot_full_cities import bounded
from pace_opt.abstract_graph import Graph
from shared_modules.spatial.spectrum import bypass,protect_endpoints

def verify(job):
    city,work,rep=job
    # Use only at infinity, where unweighted reachability is equivalent to an infinite length cap.
    name=key(city,work,rep,None)
    g=model(city,rep);p=model(city,"P")
    inp=inputs(city)[0][work];c=inp["costs"]
    qs=queries(g,inp["qs"],baseline(city,work),None)
    pq=queries(p,inp["qs"],baseline(city,work),None)
    plain=Graph.create(g.n,((u,v) for u,row in enumerate(g.adj) for v,w in row),g.groups)
    pairs=[(s,t,1) for s,t,L in qs]
    if rep=="absorb":plain,pairs=bypass(plain,pairs)
    if rep=="snap":plain,pairs=protect_endpoints(plain,pairs)
    r,sol=bounded("PACE-Opt",plain,plain,pairs,c,"min_cost",None,180)
    check=dict(status=r["status"],objective=r["objective"],lower_bound=r["bound"],seconds=r["wall_s"],
               optimal=r["optimal_value"],cap_s=180,engine="frozen topological PACE at infinity; millimetre and independent Python replay")
    assert sol is not None and not any(audit(g,qs,sol))
    flags=audit(p,pq,sol)
    if rep in ("Q","P"):assert not any(flags)
    with (WORK/"cache"/(name+"_topological.pkl")).open("wb") as f:pickle.dump(sol,f)
    write(WORK/"cache"/(name+"_topological.json"),dict(solve=check,plan_sha256=digest(sorted(sol)),plan_size=len(sol),
                                                       physical_leaks=sum(flags),independent_model_replay_leaks=0))
    return name,check["status"],check["objective"]

if __name__=="__main__":
    import sys
    args=[tuple(s.split(",")) for s in sys.argv[1:]]
    with ProcessPoolExecutor(min(4,len(args))) as pool:
        for row in pool.map(verify,args):print(row,flush=True)

