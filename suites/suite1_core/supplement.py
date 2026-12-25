"""Independent 180 s path-cut certifications for all open primary Max-Cov models."""
from concurrent.futures import ProcessPoolExecutor,wait,FIRST_COMPLETED
from itertools import combinations
import os
from pathlib import Path
from random import Random
import tempfile
import time
import traceback

from assemble import data,load
from certificate_solver import solve,relaxation
from pace_opt.abstract_graph import Graph,hub_graph
from production import CAP,CTX,case_inputs,Case,evaluate,replay,save,utc
import production

def child(conn,tmp,name,g,h,qs,costs,mode,budget,extra):
    os.setsid()
    os.environ['PACE_CBC_TMPDIR']=tmp
    try:
        start=time.monotonic(); conn.send(('ready',start))
        out=solve(h if name=='Hub-Opt' else g,qs,costs,budget,CAP,
                  lambda d:conn.send(('state',d)))
        conn.send(('done',time.monotonic()-start,out))
    except BaseException:conn.send(('error',traceback.format_exc()))
    finally:conn.close()

def oracle():
    rng=Random(20261206)
    for test in range(35):
        m=rng.randrange(3,10); prices=[rng.randrange(1,5) for _ in range(m)]
        families=[{frozenset(a for a in range(m) if rng.random()<.4) for _ in range(rng.randrange(1,7))} for j in range(6)]
        weights=[rng.randrange(1,200) for _ in families]; b=rng.randrange(1,8)
        def value(S):return sum(w for w,rs in zip(weights,families) if all(S&r for r in rs))
        gold=max(value(set(S)) for i in range(m+1) for S in combinations(range(m),i) if sum(prices[a] for a in S)<=b)
        chosen,bound=relaxation(families,prices,weights,b,time.monotonic()+20)
        assert gold==bound==value(chosen)
    for index in range(10):
        n=10; edges={(i,j) for i in range(n) for j in range(n) if i!=j and rng.random()<.28}
        edges.update([(0,4),(4,8),(8,2),(1,5),(5,9),(9,3),(1,6),(6,2),(0,7),(7,3)])
        g=Graph.create(n,edges,[(4,5),(6,7),(8,),(9,)])
        h=hub_graph(g)
        qs=[(0,2,103),(1,3,19),(0,3,87),(1,2,5)]
        costs=[2,3,1,2];b=1+index%5
        for name,target in [('PACE-Opt',g),('Hub-Opt',h)]:
            z=max(replay(target,qs,costs,S)['coverage'] for i in range(5) for S in combinations(range(4),i)
                  if sum(costs[a] for a in S)<=b)
            r,_=evaluate(name,g,h,qs,costs,'max_cov',b)
            assert r['status']=='optimal' and z==r['objective']

def run(job):
    stage,row,name=job
    c=Case(**row['spec'])
    g,h,_,qs,costs,_=case_inputs(c)
    qs=[(s,t,w) for (s,t,_),w in zip(qs,row['w_q'],strict=True)]
    result,_=evaluate(name,g,h,qs,costs,'max_cov',row['budget']['value'])
    result['solver']='dominance-reduced path-cut relaxation with bounded-budget alternative covers'
    save(Path('supplement')/(stage+'_'+c.key+'_'+name+'.json'),result)
    return stage,c.key,name,result['status'],result['objective'],result['bound']

def main():
    production.run_child=child
    oracle()
    parts=data()
    jobs=[(s,r,n) for s in ('equal','gravity') for r in parts[s] for n in ('PACE-Opt','Hub-Opt') if r['runs'][n]['status']!='optimal']
    Path('supplement').mkdir(exist_ok=True)
    host=load('host_load.json')
    host['supplemental_maxcov']=dict(solves=len(jobs),independent_wall_cap_s=CAP,workers=min(20,len(jobs)),random_exhaustive_master_tests=35,exhaustive_graph_model_tests=20,samples=[])
    record=host['supplemental_maxcov']
    def sample(done):
        record['samples'].append(dict(utc=utc(),load1=os.getloadavg()[0],completed=done))
        save(Path('host_load.json'),host)
    sample(0)
    if jobs:
        with ProcessPoolExecutor(min(20,len(jobs)),mp_context=CTX) as pool:
            fs={pool.submit(run,j) for j in jobs}
            next_t=time.monotonic()+60
            while fs:
                done,fs=wait(fs,timeout=max(0,next_t-time.monotonic()),return_when=FIRST_COMPLETED)
                for f in done: print(*f.result(),flush=True)
                if time.monotonic()>=next_t:
                    sample(len(jobs)-len(fs));next_t+=60
    record['finished_utc']=utc()
    sample(len(jobs))
if __name__=='__main__':main()
