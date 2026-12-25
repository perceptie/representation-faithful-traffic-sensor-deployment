"""Path pricing on each OD envelope of the zero-length-star quotient; certify on raw Q."""
import time
import os
import pickle
import math
from collections import defaultdict
import numpy as np
import pulp
from hub import case
from graph import Graph
from inputs import WORK,write,digest
from run import read_cache,inputs,baseline,queries,audit,model
from certify import read
from pace_opt.solvers import _cbc
from optimization import binary_master
from fractions import Fraction

def compress(rowset,c):
    # Equal columns and columns dominated on this restricted master are interchangeable.
    ix=defaultdict(int)
    for i,row in enumerate(rowset):
        bit=1<<i
        for a in row:ix[a]|=bit
    groups={}
    for a,m in ix.items():
        if m not in groups or (c[a],a)<(c[groups[m]],groups[m]):groups[m]=a
    inv=defaultdict(list);cols=set()
    for mask,a in sorted(groups.items(),key=lambda kv:(c[kv[1]],-kv[0].bit_count(),kv[1])):
        bits=[];v=mask
        while v:
            k=v&-v;bits.append(k.bit_length()-1);v-=k
        if any(w&mask==mask for w in inv[min(bits,key=lambda i:len(inv[i]))]):continue
        cols.add(a)
        for i in bits:inv[i].append(mask)
    return cols, {frozenset(row&cols) for row in rowset}
def split(rows):
    parent={}
    def root(u):
        while parent.setdefault(u,u)!=u:
            parent[u]=parent[parent[u]];u=parent[u]
        return u
    for row in rows:
        it=iter(row);a=root(next(it))
        for b in it:
            b=root(b)
            if a!=b:parent[b]=a
    sub=defaultdict(list)
    for r in rows:sub[root(next(iter(r)))].append(r)
    return list(sub.values())
def optimize(rows,c,integer,limit):
    seed=time.monotonic()
    cap=lambda:limit-time.monotonic()+seed
    cols,reduced=compress(rows,c)
    parts=split(reduced)
    x={};bound=0
    for piece in sorted(parts,key=len,reverse=True):
        if cap()<=.01:return None,None
        prob=pulp.LpProblem("path_master",pulp.LpMinimize)
        active=sorted(set().union(*piece))
        vs={a:pulp.LpVariable(f"x{a}",lowBound=0,upBound=1,cat=pulp.LpBinary if integer else pulp.LpContinuous) for a in active}
        prob+=pulp.lpSum(c[a]*vs[a] for a in vs)
        for row in piece:prob+=pulp.lpSum(vs[a] for a in row)>=1
        ex,has,inf=_cbc(prob,cap(),1,mip=integer)
        if not ex:return None,None
        x.update({a:vs[a].value() or 0. for a in vs})
        bound+=pulp.value(prob.objective)
    return x,bound

def run():
    g,qs,envs,c=case()
    graphs=[]
    for (s,t,L),(ds,dt,env) in zip(qs,envs):
        ix={v:i for i,v in enumerate(env)}
        adj=[[(ix[v],w) for v,w in g.adj[u] if v in ix and ds[u]+w+dt[v]<=L] for u in env]
        labels=[g.labels[u] for u in env]
        owners=sorted(a for row in labels for a in row)
        localid={a:i for i,a in enumerate(owners)}
        local=[(localid[r[0]],) if r else () for r in labels]
        groups=[()]*len(owners)
        for v,r in enumerate(local):
            if r:groups[r[0]]=(v,)
        z=Graph((adj,local,groups,range(len(adj))),"Q")
        graphs.append((z,ix[s],ix[t],L,np.array(owners),np.array([r[0] if r else -1 for r in local],dtype=int)))
    name="Manhattan_Prox_Q_200"
    old=read(WORK/"certified"/(name+".json"))
    best,rows=read_cache(name+"_refined");lb=old["solve"]["lower_bound"]
    rows=set(rows);begin=time.monotonic();end=begin+180
    def remain():return end-time.monotonic()
    def price(x,integer,div=3):
        vals=np.zeros(len(c))
        for a,v in x.items():vals[a]=v
        new=set()
        for z,s,t,L,ids,own in graphs:
            scores=vals[ids]
            mask=np.zeros(z.n,np.uint8)
            known=own>=0
            if integer:mask[known]=scores[own[known]]>.5
            charge=z.zero.copy()
            scale=24
            if not integer:charge[known]=np.floor(scale*scores[own[known]]+1e-7).astype(np.uint8)
            for _ in range(div):
                seq=None
                for limit in ((1,) if integer else (1,5,9,13,17,21,24)):
                    path=z.witness(s,t,L,mask,charge,limit)
                    if len(path):
                        seq=path;break
                if seq is None:break
                hit=own[seq];hit=hit[hit>=0]
                row=frozenset(int(a) for a in ids[hit])
                assert row
                if integer or sum(x.get(a,0) for a in row)<1-1e-6:new.add(row)
                for h in hit:mask[z.groups[h][0]]=1
        return new
    fp={};lp_rounds=0
    while remain()>125 and lp_rounds<60:
        x,obj=optimize(rows,c,False,remain())
        if x is None:break
        lp_rounds+=1
        new=price(x,False,4)-rows
        print("lp",lp_rounds,round(obj,3),len(new),flush=True)
        for a in x:fp[a]=max(fp.get(a,0),x[a])
        if not new:break
        rows.update(new)
    # Search a rich restricted set for a low-cost feasible incumbent, generating globally valid cuts.
    local=set(best)|set(a for a,v in fp.items() if v>.05)
    local.update(read_cache("Manhattan_Prox_Q_150_state")[0])
    for i in range(30):
        if remain()<96:break
        reduced={frozenset(row&local) for row in rows}
        assert all(reduced)
        x,obj=optimize(reduced,c,True,min(remaining:=remain(),max(2,remaining-94)))
        if x is None:break
        new=price(x,True,3)
        if not new:
            trial={a for a,v in x.items() if v>.5}
            if sum(c[a] for a in trial)<sum(c[a] for a in best):best=trial
            break
        rows.update(new)
    print("warm",lb,sum(c[a] for a in best),len(rows),flush=True)
    rounds=0
    while remain()>0 and lb<sum(c[a] for a in best):
        x,obj=optimize(rows,c,True,remain());rounds+=1
        if x is None:break
        trial={a for a,v in x.items() if v>.5}
        lb=max(lb,sum(c[a] for a in trial))
        if lb==sum(c[a] for a in best):break
        new=price(x,True,4)
        if not new:best=trial;break
        assert new-rows;rows.update(new)
        print("ip",rounds,lb,len(rows),flush=True)
    elapsed=time.monotonic()-begin
    audit_geometry=[]
    for k in ("P","Q"):
        raw=model("Manhattan",k)
        rawqs=queries(raw,inputs("Manhattan")[0]["Prox"]["qs"],baseline("Manhattan","Prox"),200)
        assert not any(audit(raw,rawqs,best))
    ub=sum(c[a] for a in best)
    result=dict(status="optimal" if lb==ub else "time_limit",optimal=lb if ub==lb else None,objective=ub,lower_bound=lb,seconds=elapsed,
                cap_s=180,cuts=len(rows),integer_master_rounds=rounds,LP_rounds=lp_rounds,engine="zero-length hub contraction, envelope-specific integer-layer fractional path pricing and decomposed master")
    old.update(previous_certificate_attempts=[old["solve"]],solve=result,plan_sha256=digest(sorted(best)),plan_size=len(best))
    write(WORK/"certified"/(name+".json"),old)
    with (WORK/"cache"/(name+"_pricing.pkl")).open("wb") as f:pickle.dump((best,rows),f)
    print(result,flush=True)

if __name__=="__main__":
    os.environ["PACE_CBC_TMPDIR"]=str(WORK/"tmp")
    run()

