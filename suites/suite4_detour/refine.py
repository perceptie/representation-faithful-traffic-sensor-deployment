"""Supplementary finite solve with LP cut generation and a capped integer feasibility master."""
from collections import defaultdict
from itertools import chain
import math
import sys
import time
import os
import json
import pickle
import numpy as np
import pulp
from inputs import WORK,digest,write
from run import model,inputs,queries,baseline,audit,read_cache
from pace_opt.solvers import _cbc
from optimization import binary_master

def refine(city,work,rep,theta):
    name=f"{city}_{work}_{rep}_{theta}"
    g=model(city,rep);p=model(city,"P")
    inp=inputs(city)[0][work];c=inp["costs"];n=len(c)
    qs=queries(g,inp["qs"],baseline(city,work),theta);pq=queries(p,inp["qs"],baseline(city,work),theta)
    prior=read_cache(name+"_state")
    rows=set(prior[1]);start=time.monotonic();end=start+180
    remaining=lambda:end-time.monotonic()
    if not (WORK/"cache"/f"{city}_{work}_{rep}_inf_topological.pkl").exists():raise RuntimeError("missing feasible seed")
    best=set(read_cache(f"{city}_{work}_{rep}_inf_topological"))
    orig=json.loads((WORK/"cells"/(name+".json")).read_text());lb=orig["solve"]["lower_bound"]
    def cost(sol):return sum(c[a] for a in sol)
    def witnesses(sol,num=1):
        b=g.mask(sol);out=set()
        for s,t,L in qs:
            ban=b.copy()
            for i in range(num):
                path=g.witness(s,t,L,ban,g.zero,1)
                if not len(path):break
                row=frozenset(g.hits(path,s,t));assert row
                out.add(row)
                for a in row:
                    for v in g.groups[a]:ban[v]=1
        return out
    assert not witnesses(best)
    for a in sorted(best,key=lambda a:(-c[a],a)):
        fresh=witnesses(best-{a},2)
        if fresh:rows.update(fresh)
        else:best.remove(a)
    print("warm",len(rows),lb,cost(best),flush=True)
    baseplan=set(read_cache(f"{city}_{work}_{rep}_150_state")[0])
    local=baseplan|best|set(prior[0])
    for i in range(20):
        if remaining()<145:break
        projected={frozenset(row&local) for row in rows}
        exact,trial=binary_master(projected,c,remaining)
        if trial is None:break
        fresh=witnesses(trial,3)
        if not fresh:
            if cost(trial)<cost(best):best=set(trial)
            break
        rows.update(fresh)
    print("restricted",len(rows),lb,cost(best),flush=True)
    # Reduce equivalent/dominated columns for each master, preserving all raw cuts.
    def master(integer):
        incidence={}
        for i,r in enumerate(rows):
            for a in r:incidence[a]=incidence.get(a,0)|(1<<i)
        eq={}
        for a,bits in incidence.items():
            if bits not in eq or (c[a],a not in best,a)<(c[eq[bits]],eq[bits] not in best,eq[bits]):eq[bits]=a
        kept={};inv=defaultdict(list)
        for mask,a in sorted(eq.items(),key=lambda kv:(c[kv[1]],-kv[0].bit_count(),kv[1] not in best,kv[1])):
            bits=[];tmp=mask
            while tmp:
                bit=tmp&-tmp;bits.append(bit.bit_length()-1);tmp-=bit
            if any(v&mask==mask for v in inv[min(bits,key=lambda i:len(inv[i]))]):continue
            kept[a]=mask
            for i in bits:inv[i].append(mask)
        reduced=sorted({frozenset(r.intersection(kept)) for r in rows},key=len)
        prob=pulp.LpProblem("bounded_detour",pulp.LpMinimize)
        x={a:pulp.LpVariable(f"x{a}",lowBound=0,upBound=1,cat=pulp.LpBinary if integer else pulp.LpContinuous) for a in kept}
        obj=pulp.lpSum(c[a]*x[a] for a in kept)
        prob+=obj
        if integer:prob+=obj<=cost(best)-1
        for r in reduced:prob+=pulp.lpSum(x[a] for a in r)>=1
        ex,has,unsat=_cbc(prob,remaining(),1,mip=integer)
        if unsat:return None,None,True
        if not ex:return None,None,False
        return {a:x[a].value() or 0. for a in kept},pulp.value(obj),False
    rounds=0
    for i in range(40):
        if remaining()<65 or lb>=cost(best):break
        x,obj,unsat=master(False)
        if x is None:break
        # All LP rows are valid cuts; no numerical LP value is used as an exact integer bound.
        fresh=set()
        for cutoff in (.01,.3,.55,.8,.999):
            tryset={a for a,v in x.items() if v>=cutoff}
            for row in witnesses(tryset,2):
                if sum(x.get(a,0) for a in row)<.99999:fresh.add(row)
        if not fresh-rows:break
        rows.update(fresh)
    print("lp",len(rows),lb,cost(best),flush=True)
    while remaining()>.1 and lb<cost(best):
        x,obj,unsat=master(True);rounds+=1
        if unsat:
            lb=cost(best);break
        if x is None:break
        trial={a for a,v in x.items() if v>.5}
        lb=max(lb,cost(trial))
        fresh=witnesses(trial,3)
        if not fresh:best=trial;break
        assert fresh-rows
        rows.update(fresh)
        print("mip",rounds,lb,cost(best),len(rows),flush=True)
    assert not any(audit(g,qs,best)) and not any(audit(p,pq,best))
    r=dict(status="optimal" if lb==cost(best) else "time_limit",objective=cost(best),lower_bound=lb,
           optimal=lb if lb==cost(best) else None,seconds=time.monotonic()-start,cap_s=180,integer_master_rounds=rounds,cuts=len(rows),engine="restricted incumbent and strengthened CBC feasibility master")
    res=dict(orig,first_pass=orig["solve"],solve=r,physical_leaks=0,independent_model_replay_leaks=0,plan_sha256=digest(sorted(best)),plan_size=len(best))
    write(WORK/"certified"/(name+".json"),res)
    with (WORK/"cache"/(name+"_refined.pkl")).open("wb") as f:pickle.dump((best,rows),f)
    print(r,flush=True)

if __name__=="__main__":
    os.environ["PACE_CBC_TMPDIR"]=str(WORK/"tmp")
    refine("Manhattan","Prox","Q",200)

