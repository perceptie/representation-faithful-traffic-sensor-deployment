"""Common child clock, deadline, progress checkpoints, and independent final replay."""
from collections import defaultdict
from fractions import Fraction
from math import ceil
import multiprocessing as mp
import os
import signal
from time import monotonic
import traceback
import pulp
import engine
from pace_opt import solvers
from production_cases import execute_method
from production_evidence import digest

PHASES=('kernel','root_lp','rounding','master','separation','replay','greedy','initial_split','other')
PHASE_MAP={'greedy':'greedy','initial_split':'initial_split','packing':'separation',
           'integer_master':'master','integer_separation':'separation',
           'finished':'other','build':'other'}

def raw_replay(graph, queries, costs, plan):
    assert len(set(plan))==len(plan) and all(0<=a<len(costs) for a in plan)
    blocked={v for a in plan for v in graph.site_ports[a]}
    targets=defaultdict(list)
    for s,t,w in queries: targets[t].append((s,w))
    count=weight=0
    for t,origins in targets.items():
        seen={t}
        stack=[t]
        while stack:
            for v in graph.rev[stack.pop()]:
                if v not in blocked and v not in seen:
                    seen.add(v)
                    stack.append(v)
        for s,w in origins:
            if s not in seen:
                count+=1
                weight+=w
    return dict(n_selected=len(plan),cost=sum(costs[a] for a in plan),queries=len(queries),
                covered=count,coverage=weight,plan_sha256=digest(sorted(plan)))

def checked_dual(prob):
    # All rows at this stage are path-cover inequalities. Relax binary upper bounds.
    scale=10**8
    loads=defaultdict(int)
    total=0
    for con in prob.constraints.values():
        assert con.sense==pulp.LpConstraintGE and con.constant==-1
        u=max(0,round((con.pi or 0)*scale))
        total+=u
        if u:
            for var,coeff in con.items():
                assert coeff==1
                loads[var]+=u
    rho=max([Fraction(scale),*(Fraction(v,int(prob.objective[a])) for a,v in loads.items())])
    assert all(load<=rho*prob.objective[a] for a,load in loads.items())
    g=int(prob.objective.constant)
    val=g+Fraction(total)/rho
    return dict(dual_numerator=val.numerator,dual_denominator=val.denominator,
                dual_check=dict(g=g,u_sum=total,rho_numerator=rho.numerator,rho_denominator=rho.denominator,
                                rows=len(prob.constraints)))

def child(tx, method, graph, queries, costs, cap):
    os.setsid()
    start=monotonic()
    tx.send(('ready',start))
    current='other'
    def mark(name):
        nonlocal current
        name=PHASE_MAP.get(name,name)
        assert name in PHASES,name
        if name!=current:
            current=name
            tx.send(('phase',monotonic(),name))
    def keep(info):
        tx.send(('state',info))
    try:
        if method=='V5':
            original=engine.replay
            def timed_replay(*args):
                prev=current
                mark('replay')
                try: return original(*args)
                finally: mark(prev)
            engine.replay=timed_replay
            def checkpoint(r):
                mark(r['phase'])
                keep(r)
            result=engine.optimize(graph,queries,costs,cap,checkpoint)
        else:
            calls=0
            roots=[]
            original=solvers._cbc
            def observed(prob,seconds,threads,warm_start=False,*,mip=True):
                nonlocal calls
                if mip and seconds>0:
                    calls+=1
                    keep(dict(integer_calls=calls))
                status=original(prob,seconds,threads,warm_start,mip=mip)
                if not mip and status[0]:
                    roots.append(checked_dual(prob))
                    keep(dict(root=roots))
                return status
            solvers._cbc=observed
            def progress(data):
                if '_phase' in data: mark(data['_phase'])
                if 'selected_plan' in data:
                    keep({k:data[k] for k in ('selected_plan','objective','bound','iterations','total_cuts') if k in data})
            result=execute_method(method,graph,None,queries,costs,'min_cost',None,cap,progress,None)
            result={k:result[k] for k in ('status','objective','selected_plan','bound','iterations','total_cuts',
                        'lp_rounds','root_lp_bound','lp_time','kernel_time','master_time','sep_time') if k in result}
            result.update(integer_calls=calls,root=roots)
            if result['status']=='optimal': result['certificate']='native_physical_zero_gap'
        tx.send(('done',monotonic(),result))
        os._exit(0)
    except BaseException:
        tx.send(('error',traceback.format_exc()))
        os._exit(1)

def measure(method, graph, queries, costs, cap):
    rx,tx=mp.get_context('fork').Pipe(False)
    pid=os.fork()
    if pid==0:
        rx.close()
        child(tx,method,graph,queries,costs,cap)
    tx.close()
    totals=dict.fromkeys(PHASES,0.)
    state=dict(status='time_limit',bound=0,objective=sum(costs),selected_plan=list(range(len(costs))),
               root=[],integer_calls=0,certificate=None)
    done=reported=False
    try:
        assert rx.poll(15) and (ready:=rx.recv())[0]=='ready'
        start=last=ready[1]
        deadline=start+cap
        phase='other'
        while monotonic()<deadline and rx.poll(max(0.,deadline-monotonic())):
            msg=rx.recv()
            if msg[0] in ('done','error'): reported=True
            if msg[0]=='phase':
                if msg[1]>deadline: break
                totals[phase]+=msg[1]-last
                last,phase=msg[1:]
            elif msg[0]=='state': state.update(msg[1])
            elif msg[0]=='error': raise RuntimeError(msg[1])
            elif msg[0]=='done':
                if msg[1]<=deadline:
                    stop=msg[1]
                    state.update(msg[2])
                    done=True
                break
        if not done:
            stop=deadline
            state['status']='time_limit'
            state['certificate']=None
        totals[phase]+=stop-last
    finally:
        try:
            if not reported:
                try: os.killpg(pid,signal.SIGKILL)
                except ProcessLookupError: pass
        finally:
            _,code=os.waitpid(pid,0)
            rx.close()
    assert not done or os.waitstatus_to_exitcode(code)==0
    wall=stop-start
    assert abs(sum(totals.values())-wall)<1e-5 and min(totals.values())>=0
    state.update(wall_s=wall,phase_seconds=totals,watchdog_elapsed_s=monotonic()-start,
                 watchdog_triggered=not done,exit_phase=phase)
    plan=state.pop('selected_plan')
    tic=monotonic()
    evidence=raw_replay(graph,queries,costs,plan)
    state['independent_replay_s']=monotonic()-tic
    assert evidence['covered']==len(queries) and evidence['coverage']==sum(w for _,_,w in queries)
    assert evidence['cost']==state['objective']
    if state.get('replay'): assert state['replay']==evidence
    if method=='V5': state.pop('replay')
    state['independent_raw_replay']=evidence
    state['native_bound']=state['bound']
    dual=None
    for rec in state['root']:
        check=rec['dual_check']
        val=Fraction(rec['dual_numerator'],rec['dual_denominator'])
        assert val==check['g']+Fraction(check['u_sum']*check['rho_denominator'],check['rho_numerator'])
        if dual is None or val>dual: dual=val
    state['root_rational_dual']=None if dual is None else dict(numerator=dual.numerator,denominator=dual.denominator)
    if dual is not None: state['bound']=max(state['bound'],ceil(dual))
    assert state['bound']<=state['objective']
    if state['status']=='optimal': assert state['bound']==state['objective'] and state['certificate']
    state['certified']=state['status']=='optimal'
    state['zero_ip_closure']=state['certified'] and state['integer_calls']==0
    return state

