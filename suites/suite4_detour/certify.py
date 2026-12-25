"""Close any remaining first-pass gaps with an independently replayed witness or unrestricted certificate."""
import json
import pickle
from datetime import datetime,timezone
from time import monotonic
from inputs import BASE, WORK, SPATIAL_CASES, SPATIAL_MATRIX, write, digest, spatial_row
from run import inputs,model,queries,baseline,audit,key,read_cache
from graph import INF
from optimization import solve

def read(f):return json.loads(f.read_text())

def finish(row):
    city=row["city"];work=row["workload"].split("-")[0];kind=row["representation"]
    theta=None if row["theta"]=="inf" else round(float(row["theta"])*100)
    name=key(city,work,kind,theta)
    if row["solve"]["status"]=="optimal":return row
    assert theta is None
    p=model(city,"P");g=model(city,kind);inp=inputs(city)[0][work];c=inp["costs"]
    qs=queries(g,inp["qs"],baseline(city,work),None);pq=queries(p,inp["qs"],baseline(city,work),None)
    initial=row["solve"].copy()
    top=WORK/"cache"/(name+"_topological.json")
    if top.exists() and read(top)["solve"]["status"]=="optimal":
        proof=read(top);sol=set(read_cache(name+"_topological"));row.update(proof)
    elif kind in SPATIAL_CASES:
        peer, source_hash = spatial_row(city, work, kind)
        assert digest(inp["qs"]) == row["OD_sha256"] == peer["baseline"]["cohort_sha256"]
        assert digest(c) == row["costs_sha256"] == peer["baseline"]["costs_sha256"]
        sol=set(peer["selected_sites"])
        opt=sum(c[a] for a in sol)
        assert opt==initial["lower_bound"]==peer["solve"]["raw_cost"]
        row["solve"]=dict(status="optimal",objective=opt,lower_bound=opt,optimal=opt,
                          cap_s=180,seconds=initial["seconds"],certificate="first-pass integer master lower bound meets independently replayed Suite 2 witness cost",
                          witness_source=str(SPATIAL_MATRIX.relative_to(BASE)),witness_source_sha256=source_hash)
    else:raise ValueError(("missing unrestricted certificate",name))
    assert not any(audit(g,qs,sol))
    flags=audit(p,pq,sol)
    assert sum(c[a] for a in sol)==row["solve"]["objective"]
    if kind in ("P","Q"):assert not any(flags)
    row.update(plan_sha256=digest(sorted(sol)),plan_size=len(sol),first_pass=initial,
               physical_leaks=sum(flags),independent_model_replay_leaks=0)
    if kind in SPATIAL_CASES:
        rq=[q for b,q in zip(flags,pq) if b]
        if rq:
            rr,extra,_=solve(p,rq,c,[1]*len(c),1,base=sol)
        else:rr,extra=dict(status="optimal",lower_bound=0,objective=0,optimal=0,seconds=0,certificate="zero physical leaks and positive costs"),set()
        assert rr["status"]=="optimal" and not any(audit(p,pq,sol|extra))
        row.update(repair=rr,repair_sha256=digest(sorted(extra)),net_cost=sum(c[a] for a in sol|extra),repaired_physical_leaks=0)
    return row

if __name__=="__main__":
    import os
    os.environ["PACE_CBC_TMPDIR"]=str(WORK/"tmp")
    (WORK/"certified").mkdir(exist_ok=True)
    for f in sorted((WORK/"cells").glob("*_inf.json")):
        row=read(f)
        if row["solve"]["status"]!="optimal" and not (WORK/"certified"/f.name).exists():
            write(WORK/"certified"/f.name,finish(row))

