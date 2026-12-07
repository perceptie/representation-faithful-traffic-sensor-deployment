"""Small exact residual multicut problems supply primal witnesses and globally valid path rows."""
from concurrent.futures import ProcessPoolExecutor,as_completed
from time import monotonic
import pickle
import os
from inputs import WORK,write,digest
from run import read_cache
from hub import case
from optimization import binary_master
from certify import read

def local(job):
    removed,seconds=job
    start=monotonic()
    timeout=lambda:seconds-monotonic()+start
    locked=PLAN-set(removed)
    b=g.mask(locked);active=[q for q in qs if len(g.witness(*q,b,g.zero,1))]
    if not active:return locked,set()
    rows={r for r in SEEDS if r.isdisjoint(locked)}
    added=set();lb=0
    while timeout()>0:
        exact,trial=binary_master(rows,c,timeout) if rows else (True,set())
        if not exact or trial is None:break
        lb=sum(c[a] for a in trial)
        if lb>=sum(c[a] for a in removed):break
        mask=g.mask(locked|trial)
        new=set()
        for s,t,L in active:
            dead=mask.copy()
            for _ in range(3):
                seq=g.witness(s,t,L,dead,g.zero,1)
                if not len(seq):break
                r=frozenset(g.hits(seq,s,t))
                assert r and locked.isdisjoint(r)
                new.add(r)
                for a in r:
                    for v in g.groups[a]:dead[v]=1
        if not new:return locked|trial,added
        assert new-rows
        rows.update(new);added.update(new)
    return PLAN,added

def main():
    global PLAN,SEEDS,g,qs,c
    import multiprocessing as mp
    g,qs,env,c=case()
    name="Manhattan_Prox_Q_200"
    PLAN,SEEDS=read_cache(name+"_pricing") if (WORK/"cache"/(name+"_pricing.pkl")).exists() else read_cache(name+"_refined")
    PLAN=set(PLAN);SEEDS=set(SEEDS)
    envs=[{a for v in nodes for a in g.labels[v]} for ds,dt,nodes in env]
    start=monotonic()
    for passid in range(4):
        if monotonic()-start>148:break
        initial=sum(c[a] for a in PLAN)
        groups=[frozenset(PLAN&r) for r in envs]
        candidates=set(groups)
        if passid:
            for x in groups:
                for y in groups:
                    if x&y:candidates.add(x|y)
        todo=sorted((s for s in candidates if 1<=len(s)<=18),key=lambda s:(-sum(c[a] for a in s),sorted(s)))[:38]
        best=PLAN
        with ProcessPoolExecutor(6,mp_context=mp.get_context("fork")) as pool:
            fs=[pool.submit(local,(s,min(10,150-max(0,monotonic()-start)))) for s in todo]
            allplans=[]
            for f in as_completed(fs):
                pp,rows=f.result();SEEDS.update(rows)
                if sum(c[a] for a in pp)<initial:allplans.append(pp)
        for pp in sorted(allplans,key=lambda p:sum(c[a] for a in p)):
            # Compatible substitutions can be combined; recheck all raw quotient routes.
            trial=(best-(PLAN-pp))|(pp-PLAN)
            if sum(c[a] for a in trial)>=sum(c[a] for a in best):continue
            b=g.mask(trial)
            if not any(len(g.witness(*q,b,g.zero,1)) for q in qs):best=trial
        PLAN=best
        print("pass",passid,initial,sum(c[a] for a in PLAN),len(SEEDS),flush=True)
        with (WORK/"cache"/(name+"_neighborhood.pkl")).open("wb") as f:pickle.dump((PLAN,SEEDS),f)
        if initial==sum(c[a] for a in PLAN) and passid>=1:break
    print("elapsed",monotonic()-start,flush=True)
if __name__=="__main__":
    os.environ["PACE_CBC_TMPDIR"]=str(WORK/"tmp")
    main()

