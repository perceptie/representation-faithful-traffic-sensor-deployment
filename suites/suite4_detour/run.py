import itertools
import json
import os
import pickle
import platform
import sys
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
from functools import lru_cache
from time import monotonic,time
from datetime import datetime,timezone
from pathlib import Path
import numpy as np
import pulp
from inputs import WORK, BASE, CITIES, digest, write
from graph import INF,Graph,shortest
from optimization import solve

THETAS=(115,130,150,200,None)
KINDS=("P","Q","edge","absorb","snap")
def key(city,work,kind,theta):
    return f"{city}_{work}_{kind}_{theta or 'inf'}"
def utc():return datetime.now(timezone.utc).isoformat()
def read_cache(name):
    with (WORK/"cache"/(name+".pkl")).open("rb") as f:return pickle.load(f)
@lru_cache(maxsize=2)
def model(city,rep):return Graph(read_cache(f"{city}_{rep}"),rep)
@lru_cache(maxsize=1)
def inputs(city):return read_cache(city+"_inputs")
@lru_cache(maxsize=2)
def baseline(city,work):
    p=model(city,"P")
    data=inputs(city)[0][work]
    ds=[int(p.lower(t)[s]) for s,t,w in data["qs"]]
    assert all(0<d<INF for d in ds)
    assert ds==[shortest(p.adj,s,t,set()) for s,t,w in data["qs"]]
    return ds
def queries(g,od,ds,theta):
    return [(g.mapping[s],g.mapping[t],d*theta//100 if theta else INF) for (s,t,w),d in zip(od,ds)]
def audit(g,qs,plan):
    b=g.mask(plan)
    flags=[len(g.witness(s,t,L,b,g.zero,1))>0 for s,t,L in qs]
    independent=[d is not None for d in g.raw_distances(qs,plan)]
    assert flags==independent
    return flags
def chain(job):
    city,work,rep=job
    rel=rep in ("k2","p95")
    p=model(city,"P");g=model(city,"P" if rel else rep)
    data,weights,meta=inputs(city)
    inp=data[work]
    ds=baseline(city,work)
    c=([1]*len(weights)) if rel else inp["costs"]
    w=(weights if rep=="p95" else [1]*len(c))
    tau={"k2":2,"p95":9}.get(rep,1)
    seeds=(); past=[]
    for theta in (115,130,150,None) if rel else THETAS:
        name=key(city,work,rep,theta)
        out=WORK/"cells"/(name+".json")
        state=WORK/"cache"/(name+"_state.pkl")
        if out.exists() and state.exists():
            sol, seeds=read_cache(name+"_state")
            if sol is not None:past=[sol]
            continue
        pq=queries(p,inp["qs"],ds,theta); qs=queries(g,inp["qs"],ds,theta)
        row=dict(city=city,workload=work+("-Unit" if rel else "-Hetero"),theta="inf" if theta is None else f"{theta/100:.2f}",
                 OD_sha256=inp["OD_sha256"],costs_sha256=digest(c),representation=rep,
                 graphml_sha256=meta["graphml_sha256"],radius_m=20,seed=20261130,
                 baseline_distances_mm=ds,limits_mm=[None if L==INF else L for _,_,L in qs],queries=25)
        r,sol,seeds=solve(g,qs,c,w,tau,seeds=seeds,plans=past)
        row["solve"]=r
        if sol is not None:
            row["plan_sha256"]=digest(sorted(sol))
            row["plan_size"]=len(sol)
            past=[sol]
        if rel:
            row["score_sha256"]=digest(w)
            row["probability_weights_sha256"]=digest(weights)
            if r["status"]=="optimal":
                from replay import reliability
                row["audit"]=reliability(g,qs,sol,w,tau,weights)
        elif sol is not None:
            assert sum(c[a] for a in sol)==r["objective"] and not any(audit(g,qs,sol))
            leaks=audit(p,pq,sol)
            row.update(independent_model_replay_leaks=0,physical_leaks=sum(leaks))
            if rep in ("P","Q"):assert not any(leaks)
            if rep in ("absorb","snap","edge"):
                if any(leaks):
                    rq=[q for q,b in zip(pq,leaks) if b]
                    rr,extra,_=solve(p,rq,c,w,1,base=sol)
                    assert extra is not None and set(extra).isdisjoint(sol)
                else:
                    rr=dict(status="optimal",objective=0,lower_bound=0,optimal=0,seconds=0,certificate="zero physical leaks and positive costs")
                    extra=set()
                total=set(sol)|set(extra)
                assert not any(audit(p,pq,total))
                row.update(repair=rr,repair_sha256=digest(sorted(extra)),net_cost=sum(c[a] for a in total),
                           repaired_physical_leaks=0)
        else:
            flags=audit(g,qs,set(range(len(c))))
            assert r["status"]=="infeasible" and any(flags)
            row["all_sites_model_leaks"]=sum(flags)
        with state.open("wb") as f:pickle.dump((sol,seeds),f)
        write(out,row)
        print(name,r["status"],r["objective"],round(r["seconds"],2),flush=True)
    return job

def main():
    import argparse
    arg=argparse.ArgumentParser();arg.add_argument("--workers",type=int,default=20);arg.add_argument("--mode",choices=("core","rel","all"),default="all")
    args=arg.parse_args()
    assert 1<=args.workers<=20
    for n in ("cells","tmp"): (WORK/n).mkdir(exist_ok=True)
    os.environ["PACE_CBC_TMPDIR"]=str(WORK/"tmp")
    os.environ["TMPDIR"]=str(WORK/"tmp")
    core=list(itertools.product(("Rotterdam","Utrecht","Amsterdam","Manhattan","Winterswijk"),("Prox","Esc"),KINDS))
    rel=[(c,"Esc",k) for c,k in itertools.product(CITIES,("k2","p95"))]
    jobs=core if args.mode=="core" else rel if args.mode=="rel" else rel+core
    loadfile=WORK/("host_"+args.mode+".json")
    host=dict(start_utc=utc(),host=platform.node(),logical_cpu=os.cpu_count(),workers=args.workers,cap_s=180,cbc_threads=1,
              python=sys.version,pulp=pulp.__version__,thread_env={k:os.getenv(k) for k in ("OMP_NUM_THREADS","MKL_NUM_THREADS","OPENBLAS_NUM_THREADS","NUMEXPR_NUM_THREADS")},samples=[])
    with ProcessPoolExecutor(args.workers) as pool:
        futures={pool.submit(chain,job):job for job in jobs}
        while futures:
            host["samples"].append(dict(utc=utc(),load=os.getloadavg(),pending_or_running=len(futures),
                                        completed_cells=len(list((WORK/"cells").glob("*.json")))))
            write(loadfile,host)
            done,_=wait(futures,timeout=20,return_when=FIRST_COMPLETED)
            for f in done:
                job=futures.pop(f)
                try:f.result()
                except Exception:
                    import traceback
                    print("ERROR",job,traceback.format_exc(),flush=True)
    host["finish_utc"]=utc();write(loadfile,host)
if __name__=="__main__":main()

