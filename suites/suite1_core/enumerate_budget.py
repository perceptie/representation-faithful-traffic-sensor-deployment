"""Small-budget, independent exact certificate. Input and output plans remain in process memory."""
import ctypes as ct
from concurrent.futures import ProcessPoolExecutor,wait,FIRST_COMPLETED
from itertools import combinations
import json
import os
from pathlib import Path
from random import Random
import time
import traceback

import numpy as np
import pulp
from pace_opt import solvers
from pace_opt.abstract_graph import Graph,hub_graph
from pace_opt.native_traversal import packed
from pace_opt.pp_kernel import kernelize
import production
from production import CAP,CTX,case_inputs,Case,evaluate,replay,save,seed_plan,utc
from assemble import data,load
from combine import combine

CALL=ct.CFUNCTYPE(ct.c_int,ct.POINTER(ct.c_int),ct.c_int,ct.c_void_p)
lib=ct.CDLL(str(Path(__file__).resolve().with_name('separators.so')))
lib.enumerate_separators.argtypes=[ct.c_int,ct.c_int,*([ct.c_void_p]*4),ct.c_int,ct.c_int,ct.c_int,CALL,ct.c_void_p]

def families(graph,queries,costs,budget):
    reduced=kernelize(graph,queries,costs,'max_cov')
    assert not reduced.forced and not reduced.infeasible
    cuts={i:[()] for i in reduced.covered}
    caches={}
    c=np.asarray(costs,dtype=np.int32)
    for f in reduced.fragments:
        g=f.graph; key=id(g)
        if key not in caches:
            assert all(len(labels)<=1 for labels in g.labels)
            owners=np.asarray([row[0] if row else -1 for row in g.labels],dtype=np.int32)
            # Directed path existence s->t is identical to t->s in the reverse graph.
            off,arcs=packed(g.rev)
            caches[key]=(off,arcs,owners)
        off,arcs,owners=caches[key]
        found=[]
        @CALL
        def add(ids,n,_):
            found.append(tuple(ids[i] for i in range(n)));return 0
        rc=lib.enumerate_separators(len(g.adj),len(c),off.buffer_info()[0],arcs.buffer_info()[0],owners.ctypes.data,
              c.ctypes.data,f.t,f.s,budget,add,None)
        if rc:raise RuntimeError('separator storage limit')
        useful=set()
        for S in sorted(found,key=lambda x:(len(x),x)):
            if any(sub in useful for k in range(len(S)) for sub in combinations(S,k)):continue
            useful.add(S)
        cuts[f.qid]=sorted(useful)
    assert set(cuts)==set(range(len(queries)))
    return cuts

def optimize(g,qs,costs,budget,limit,state):
    start=time.monotonic()
    plan=seed_plan(g,qs,costs,'max_cov',budget)['selected_plan']
    best=sum(qs[i][2] for i in solvers._coverage(g,qs,plan))
    base=dict(status='time_limit',objective=best,bound=sum(w for _,_,w in qs),selected_plan=plan)
    state(base)
    sets=families(g,qs,costs,budget)
    model=pulp.LpProblem('All_Affordable_Separators',pulp.LpMaximize)
    x={}; indicator={};y=[]
    for i,alternatives in sorted(sets.items()):
        yi=pulp.LpVariable(f'y{i}',cat='Binary');y.append(yi)
        terms=[]
        for S in alternatives:
            if S not in indicator:
                for a in S:
                    if a not in x:x[a]=pulp.LpVariable(f'x{a}',cat='Binary')
                if not S:indicator[S]=1
                elif len(S)==1:indicator[S]=x[S[0]]
                else:
                    z=pulp.LpVariable(f'cut{len(indicator)}',cat='Binary')
                    for a in S:model+=z<=x[a]
                    indicator[S]=z
            terms.append(indicator[S])
        model+=yi<=pulp.lpSum(terms)
    model+=pulp.lpSum(q[2]*v for q,v in zip(qs,y))
    model+=pulp.lpSum(costs[a]*v for a,v in x.items())<=budget
    exact,feasible,_=solvers._cbc(model,limit-(time.monotonic()-start),1)
    if not feasible:return base
    plan=[a for a,v in x.items() if (v.value() or 0)>.5]
    result=replay(g,qs,costs,plan)
    value=sum(q[2] for q,v in zip(qs,y) if (v.value() or 0)>.5)
    assert result['cost']<=budget and result['coverage']>=value
    if exact:
        assert result['coverage']==value and value>=best
        return dict(status='optimal',objective=value,bound=value,selected_plan=plan,total_cuts=sum(map(len,sets.values())))
    if result['coverage']>best:base.update(objective=result['coverage'],selected_plan=plan)
    return base

def child(conn,tmp,name,g,h,qs,costs,mode,budget,extra):
    os.setsid();os.environ['PACE_CBC_TMPDIR']=tmp
    try:
        start=time.monotonic();conn.send(('ready',start))
        out=optimize(h if name=='Hub-Opt' else g,qs,costs,budget,CAP,lambda d:conn.send(('state',d)))
        conn.send(('done',time.monotonic()-start,out))
    except BaseException:conn.send(('error',traceback.format_exc()))
    finally:conn.close()

def oracle():
    rng=Random(198761)
    for i in range(36):
        sites=[(4,5),(6,),(7,),(8,9),(10,),(11,)];n=12
        edges={(a,b) for a in range(n) for b in range(n) if a!=b and rng.random()<.18}
        edges.update([(0,4),(4,8),(8,2),(1,5),(5,9),(9,3),(1,6),(6,2),(0,7),(7,3)])
        g=Graph.create(n,edges,sites);h=hub_graph(g)
        costs=[rng.randrange(1,4) for _ in sites];b=i%7
        qs=[(0,2,13),(1,3,85),(0,3,37),(1,2,9)]
        selections=[S for k in range(7) for S in combinations(range(6),k) if sum(costs[a] for a in S)<=b]
        for name,model in [('PACE-Opt',g),('Hub-Opt',h)]:
            gold=max(replay(model,qs,costs,S)['coverage'] for S in selections)
            r,_=evaluate(name,g,h,qs,costs,'max_cov',b)
            assert r['objective']==r['bound']==gold

def run(job):
    stage,row,name=job
    c=Case(**row['spec']);g,h,_,qs,costs,_=case_inputs(c)
    qs=[(s,t,w) for (s,t,_),w in zip(qs,row['w_q'],strict=True)]
    result,_=evaluate(name,g,h,qs,costs,'max_cov',row['budget']['value'])
    result['solver']='complete affordable per-OD separator families, followed by exact union MILP'
    save(Path('enumerated')/(stage+'_'+c.key+'_'+name+'.json'),result)
    return stage,c.key,name,result['status'],result['objective'],result['bound']

def main():
    production.run_child=child
    oracle()
    parts=data();combine(parts)
    jobs=[(s,r,n) for s in ('equal','gravity') for r in parts[s] for n in ('PACE-Opt','Hub-Opt') if r['runs'][n]['status']!='optimal']
    Path('enumerated').mkdir(exist_ok=True)
    host=load('host_load.json')
    record=host['budget_enumeration']=dict(solves=len(jobs),independent_wall_cap_s=CAP,workers=min(20,len(jobs)),
                                           exhaustive_graph_models_checked=72,samples=[])
    def sample(done):
        record['samples'].append(dict(utc=utc(),load1=os.getloadavg()[0],completed=done))
        save(Path('host_load.json'),host)
    sample(0)
    if jobs:
        with ProcessPoolExecutor(min(20,len(jobs)),mp_context=CTX) as pool:
            fs={pool.submit(run,j) for j in jobs};next_t=time.monotonic()+60
            while fs:
                done,fs=wait(fs,timeout=max(0,next_t-time.monotonic()),return_when=FIRST_COMPLETED)
                for f in done:print(*f.result(),flush=True)
                if time.monotonic()>=next_t:sample(len(jobs)-len(fs));next_t+=60
    record['finished_utc']=utc();sample(len(jobs))
if __name__=='__main__':main()
