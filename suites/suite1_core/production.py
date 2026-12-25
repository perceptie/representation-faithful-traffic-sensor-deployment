"""Fresh V4 cases, with deterministic feasible PACE primal starts and process-group wall limits."""
import concurrent.futures as cf
import ctypes as ct
import json
import math
import multiprocessing as mp
import os
import platform
import signal
import socket
import subprocess
import sys
import tempfile
import time
import traceback
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import median

import networkx as nx
import numpy as np
import pulp
from pace_opt import native_traversal, solvers
from pace_opt.workloads import distances_from
from pilot_full_cities import HEURISTICS
from production_cases import case_inputs
from production_evidence import digest, replay
from production_matrix import Case
from split_benchmark.kernels import Kernel, L, lib, split_benchmark

ROOT=Path.cwd()
CAP=180
CTX=mp.get_context('fork')
STAGES={'1':'mincost','2':'equal','3a':'radius'}
THREADS=('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS')

def utc():
    return datetime.now(timezone.utc).isoformat()

def save(file,data):
    tmp=file.with_suffix('.part')
    tmp.write_text(json.dumps(data,indent=1,allow_nan=False)+'\n')
    tmp.replace(file)

def seed_plan(graph,qs,costs,mode,budget):
    baseline=HEURISTICS['PACE-Greedy'](graph,qs,costs,mode,budget)
    if mode=='min_cost':
        plan=set()
        split_benchmark(graph,qs,costs,after_replay=plan.update)
        if sum(costs[a] for a in plan)<baseline['cost']:
            return dict(selected_plan=sorted(plan))
        return baseline
    # Each candidate disconnects its associated OD by construction. The auxiliary
    # MILP chooses their union under the original budget and supplies only a primal start.
    groups=defaultdict(set)
    kernel=Kernel(graph)
    owners=[row[0] if row else -1 for row in graph.labels]
    assert all(len(row)<=1 for row in graph.labels)
    infinity=1+sum(costs[a] for a in owners if a>=0)
    caps=np.array([costs[a] if a>=0 else infinity for a in owners],dtype=np.int64)
    def append(qid,group):
        group=tuple(sorted(set(group)))
        if group and -1 not in group and sum(costs[a] for a in group)<=budget:
            groups[group].add(qid)
    for i,(s,t,_) in enumerate(qs):
        append(i,(owners[v] for v in graph.adj[s]))
        append(i,(owners[v] for v in graph.rev[t]))
        amount=L()
        n=lib.split_flow(kernel.n,kernel.off,kernel.adj,caps.ctypes.data,s,t,infinity,
                         kernel.walk.ctypes.data,ct.byref(amount))
        if n<0: raise MemoryError()
        if amount.value<infinity: append(i,(owners[v] for v in kernel.walk[:n]))
    if not groups: return baseline
    model=pulp.LpProblem('Primal_Feasible_Union',pulp.LpMaximize)
    x={a:pulp.LpVariable(f'x{a}',cat='Binary') for group in groups for a in group}
    bundles=defaultdict(list)
    for j,(group,idx) in enumerate(groups.items()):
        h=pulp.LpVariable(f'b{j}',cat='Binary')
        for a in group: model+=h<=x[a]
        for i in idx: bundles[i].append(h)
    y={i:pulp.LpVariable(f'y{i}',cat='Binary') for i in bundles}
    model+=pulp.lpSum(qs[i][2]*v for i,v in y.items())
    model+=pulp.lpSum(costs[a]*v for a,v in x.items())<=budget
    for i,v in y.items(): model+=v<=pulp.lpSum(bundles[i])
    _,feasible,_=solvers._cbc(model,1.5,1)
    if feasible:
        plan=[a for a,v in x.items() if (v.value() or 0)>.5]
        hits=solvers._coverage(graph,qs,plan)
        if sum(costs[a] for a in plan)<=budget and sum(qs[i][2] for i in hits)>baseline['coverage']:
            return dict(selected_plan=plan)
    return baseline

def run_child(conn,tmp,name,g,h,qs,costs,mode,budget,extra):
    os.setsid()
    os.environ['PACE_CBC_TMPDIR']=tmp
    try:
        start=time.monotonic()
        conn.send(('ready',start))
        def state(d):
            if 'selected_plan' in d:
                conn.send(('state',{k:d[k] for k in ('objective','bound','selected_plan','iterations','total_cuts') if k in d}))
        if name=='Recourse':
            hub,p=extra
            try:
                out=solvers.solve_recourse(g,h,qs,costs,hub,p,collect_certificates=False,time_limit=CAP,threads=1)
                out.pop('certificates')
                out['status']='optimal'
            except RuntimeError as e:
                if str(e)!='Physical subset optimum uncertified': raise
                out=dict(status='time_limit')
        elif name=='Port-Split':
            plan=set()
            ev=split_benchmark(g,qs,costs,after_replay=plan.update)
            out=dict(status='heuristic',selected_plan=sorted(plan),objective=ev['cost'],internal_replay=ev)
        elif name in HEURISTICS:
            a=HEURISTICS[name](g,qs,costs,mode,budget)
            out=dict(status='heuristic',selected_plan=a['selected_plan'],objective=a['cost'],internal_coverage=a['coverage'])
        else:
            solvers.solve_pace_greedy=seed_plan
            out=solvers.solve_pace_cut(h if name=='Hub-Opt' else g,qs,costs,mode,budget,
                                      time_limit=CAP,threads=1,on_progress=state)
        conn.send(('done',time.monotonic()-start,out))
    except BaseException:
        conn.send(('error',traceback.format_exc()))
    finally:
        conn.close()

def limited(name,g,h,qs,costs,mode,budget,extra=None):
    rx,tx=CTX.Pipe(False)
    if name in ('PACE-Opt','Hub-Opt'):
        state=dict(status='time_limit',bound=0 if mode=='min_cost' else sum(q[2] for q in qs),
                   objective=None if mode=='min_cost' else 0,selected_plan=None if mode=='min_cost' else [])
    else: state=dict(status='time_limit')
    finished=reported=False
    with tempfile.TemporaryDirectory(dir=ROOT/'scratch') as tmp:
        proc=CTX.Process(target=run_child,args=(tx,tmp,name,g,h,qs,costs,mode,budget,extra))
        proc.start(); tx.close()
        try:
            assert rx.poll(15)
            kind,start=rx.recv()
            assert kind=='ready'
            while (left:=CAP-(time.monotonic()-start))>0 and rx.poll(left):
                msg=rx.recv()
                if msg[0] in ('done','error'): reported=True
                if msg[0]=='error': raise RuntimeError(msg[1])
                if msg[0]=='state': state.update(msg[1])
                elif msg[0]=='done':
                    if msg[1]<=CAP:
                        state=msg[2]; finished=True
                    break
            elapsed=time.monotonic()-start
        finally:
            # A child reporting a result (even a late one) or an exception
            # exits by itself. Only a pending solve can still have CBC running.
            try:
                if not reported:
                    try: os.killpg(proc.pid,signal.SIGKILL)
                    except ProcessLookupError:
                        if proc.is_alive(): proc.kill()
            finally:
                proc.join()
                rx.close()
    state.update(wall_s=min(elapsed,CAP),watchdog_elapsed_s=elapsed,watchdog_triggered=not finished)
    return state

def evaluate(name,g,h,qs,costs,mode,budget,prior=None):
    result=limited(name,g,h,qs,costs,mode,budget)
    plan=result.pop('selected_plan',None)
    keep=('status','objective','bound','wall_s','watchdog_elapsed_s','watchdog_triggered','iterations','total_cuts')
    row={k:result[k] for k in keep if k in result}
    if plan is not None:
        ev=replay(g,qs,costs,plan)
        own=replay(h,qs,costs,plan) if name=='Hub-Opt' else ev
        if name=='Hub-Opt':
            row['hub_replay']=own
            assert ev['coverage']>=own['coverage']
        row['physical_replay']=ev
        if mode=='min_cost':
            assert ev['covered']==own['covered']==len(qs) and ev['cost']==row['objective']
        else:
            assert ev['cost']<=budget and own['coverage']==row['objective']
        if 'internal_replay' in result:
            assert all(result['internal_replay'][k]==v for k,v in ev.items())
            row.update({k:result['internal_replay'][k] for k in ('before_prune','flow_positive','flow_calls')})
        if 'internal_coverage' in result: assert result['internal_coverage']==ev['coverage']
    obj=row.get('objective'); bound=row.get('bound')
    if obj is not None and bound is not None:
        assert bound<=obj if mode=='min_cost' else obj<=bound
        if obj==bound and plan is not None: row['status']='optimal'
    if row['status']=='optimal': assert bound==obj and plan is not None
    if prior:
        lo,hi=prior['lower'],prior['upper']
        lb,ub=(bound,obj) if mode=='min_cost' else (obj,bound)
        assert not (lb is not None and hi is not None and lb>hi), (name,lb,hi)
        assert not (ub is not None and lo is not None and ub<lo), (name,ub,lo)
    return row, plan

def run(job):
    stage,pin=job
    c=Case(**pin['spec'])
    g,h,qmin,qmax,costs,topo=case_inputs(c)
    maxcov=stage in ('equal','gravity')
    qs=qmax if maxcov else qmin
    assert [digest(qs),digest(costs),topo['graphml_sha256']]==[pin[k] for k in ('od','costs','graph')]
    row=dict(stage=stage,case_id=c.key,spec=pin['spec'],od_sha256=pin['od'],costs_sha256=pin['costs'],
             graphml_sha256=pin['graph'],cap_s=CAP,started_utc=utc(),runs={})
    mode='max_cov' if maxcov else 'min_cost'
    budget=pin['budget']['value'] if maxcov else None
    if maxcov:
        row['budget']=pin['budget']
        if stage=='gravity':
            by_source={s:distances_from(g.distances,s) for s in sorted({s for s,t,_ in qs})}
            d=[by_source[s][t] for s,t,_ in qs]
            med=median(d)
            assert all(math.isfinite(v) and v>0 for v in d)
            weights=[max(1,min(1000,round(100*(v/med)**-1.5))) for v in d]
            row.update(physical_od_distances_m=d,median_distance_m=med)
        else: weights=[1]*len(qs)
        qs=[(s,t,w) for (s,t,_),w in zip(qs,weights)]
        row.update(w_q=weights,weights_sha256=digest(weights),weighted_queries_sha256=digest(qs),total_weight=sum(weights))
    methods=['PACE-Opt','Hub-Opt']
    if stage=='mincost': methods+=['Port-Split','PACE-Greedy','OD-Freq','Degree']
    hub_plan=None
    for name in methods:
        prior=None if stage=='gravity' else pin['validation']['Q' if name=='Hub-Opt' else 'P']
        result,plan=evaluate(name,g,h,qs,costs,mode,budget,prior)
        row['runs'][name]=result
        if name=='Hub-Opt': hub_plan=plan
    p,q=(row['runs'][n] for n in ('PACE-Opt','Hub-Opt'))
    joint=p['status']==q['status']=='optimal'
    row['jointly_certified']=joint
    if maxcov:
        observed=q.get('physical_replay',{}).get('coverage')
        row['hub_physical_coverage']=observed
        loss=p['objective']-observed if joint else None
        row.update(coverage_loss=loss,coverage_loss_pct=100*loss/p['objective'] if joint and p['objective'] else None)
        if joint: assert loss>=0 and p['objective']>=observed>=q['objective']
    else:
        row['recourse']=dict(status='missing_joint_certificate')
        if joint:
            rec=limited('Recourse',g,h,qs,costs,mode,budget,(hub_plan,p['objective']))
            if rec['status']=='optimal':
                sets=[set(rec.pop(k)) for k in ('N_P','N_Q','E')]
                a,b,e=sets
                assert a<=b and e==b-a and b==set(hub_plan)
                rec.update(necessary_physical_count=len(a),necessary_hub_count=len(b),hub_only_necessary_count=len(e))
                for term,field,val in [('S_greedy','greedy_replay',q['objective']-rec['delta_greedy']),
                                       ('S_subset','subset_replay',rec['v_P'])]:
                    plan=rec.pop(term)
                    assert set(plan)<=set(hub_plan)
                    ev=replay(g,qs,costs,plan)
                    assert ev['covered']==len(qs) and ev['cost']==val
                    rec[field]=ev
                assert all(rec[k]>=0 for k in ('delta_greedy','delta_synergy','delta_subst'))
                assert sum(rec[k] for k in ('delta_greedy','delta_synergy','delta_subst'))==q['objective']-p['objective']
            row['recourse']=rec
    row['finished_utc']=utc()
    save(ROOT/'cases'/(stage+'_'+c.key+'.json'),row)
    return stage,c.key,joint

def main():
    assert native_traversal.available and all(os.environ.get(k)=='1' for k in THREADS)
    pins=json.loads((ROOT/'reproduce/reference.json').read_text())['cases']
    jobs=[(s,pin) for pin in pins for s in (('equal','gravity') if pin['spec']['part']=='2' else (STAGES[pin['spec']['part']],))]
    jobs.sort(key=lambda x: (x[1]['spec']['city']!='Manhattan',x[1]['spec']['regime']!='Esc',x[0]))
    assert len(jobs)==370
    meta=dict(host=socket.gethostname(),logical_cpus=os.cpu_count(),workers=20,cbc_threads=1,thread_environment={k:os.environ[k] for k in THREADS},cap_s=CAP,
              python=sys.version,executable=sys.executable,numpy=np.__version__,networkx=nx.__version__,pulp=pulp.__version__,
              cbc_version=subprocess.check_output([pulp.PULP_CBC_CMD().path,'-version'],text=True).splitlines()[1],
              system=platform.platform(),started_utc=utc(),samples=[])
    def sample(done):
        meta['samples'].append(dict(utc=utc(),load1=os.getloadavg()[0],completed=done))
        save(ROOT/'host_load.json',meta)
    # No historical case outputs are used to initialize any solver.
    done=0
    resumed=[(s,p) for s,p in jobs if not (ROOT/'cases'/(s+'_'+p['case_id']+'.json')).exists()]
    meta['fresh_jobs_submitted']=len(resumed)
    assert len(resumed)==370
    sample(done); next_sample=time.monotonic()+60
    with cf.ProcessPoolExecutor(20,mp_context=CTX) as pool:
        pending={pool.submit(run,j):j for j in resumed}
        while pending:
            completed,_=cf.wait(pending,max(0,next_sample-time.monotonic()),return_when=cf.FIRST_COMPLETED)
            for f in completed:
                j=pending.pop(f)
                try: print('completed',*f.result(),flush=True)
                except BaseException: print('ERROR',j[0],j[1]['case_id'],traceback.format_exc(),flush=True)
                done+=1
            if time.monotonic()>=next_sample:
                sample(done); next_sample+=60
    meta['finished_utc']=utc()
    sample(done)
    assert len(list((ROOT/'cases').glob('*.json')))==370

if __name__=='__main__': main()
