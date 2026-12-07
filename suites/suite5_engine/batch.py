"""Run both matrices once from a single randomized, pinned 16-worker queue."""
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
from collections import Counter
from datetime import datetime,timezone
import json
import multiprocessing as mp
import os
from pathlib import Path
import platform
import random
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic,sleep
import uuid

import networkx
import numpy as np
import psutil
import pulp
from common import HERE,OUT,CASES,FROZEN,read,write,sha
from measurement import measure
from pace_opt.native_traversal import available
from pilot_full_cities import graphs
from pace_opt.workloads import costs_for,sample_grid
from production_cases import case_inputs
from production_evidence import digest
from production_matrix import Case,matrix

SEED=2026120605
WIDTH=16
DATA={}
CITY={}
def utc(): return datetime.now(timezone.utc).isoformat()

def make_input(c):
    if c.grid_n is None:
        if c.city not in CITY:
            g,_,meta=graphs(c.city,c.radius,'full_road')
            CITY[c.city]=g,meta
        g,meta=CITY[c.city]
        return g,sample_grid(g,c.regime,c.queries,c.seed),costs_for(g,c.cost,c.seed),meta
    g,_,q,_,costs,meta=case_inputs(c)
    return g,q,costs,meta

def initialize(core_queue):
    os.sched_setaffinity(0,{core_queue.get()})

def run_one(item):
    ident,m,cap,batch=item
    g,q,c=DATA[ident]
    with TemporaryDirectory(dir=OUT/'scratch') as temp:
        os.environ['PACE_CBC_TMPDIR']=temp
        started=utc()
        result=measure(m,g,q,c,cap)
    record=dict(batch_id=batch,case_id=ident,method=m,cap_s=cap,cpu=list(os.sched_getaffinity(0)),
                started_utc=started,finished_utc=utc(),result=result)
    write(CASES/(ident+'__'+m+'.json'),record)
    return result['status']

class Host:
    def __init__(self):
        self.prev={}
        self.last=monotonic()
        self.system=psutil.cpu_times()
    def record(self,phase,completed):
        now=monotonic()
        family={p.pid for p in psutil.Process().children(recursive=True)}|{os.getpid()}
        ticks={}
        external=[]
        for p in psutil.process_iter(['pid','create_time','name','cpu_times'],ad_value=None):
            a=p.info
            if a['cpu_times'] is None: continue
            key=(p.pid,a['create_time'])
            ticks[key]=a['cpu_times'].user+a['cpu_times'].system
            if p.pid not in family and key in self.prev:
                delta=ticks[key]-self.prev[key]
                if delta>0: external.append((delta/(now-self.last),a['name']))
        cur=psutil.cpu_times()
        busy=sum(getattr(cur,k)-getattr(self.system,k) for k in ('user','nice','system','irq','softirq','steal'))
        row=dict(utc=utc(),phase=phase,completed=completed,loadavg=list(os.getloadavg()),elapsed_sample_s=now-self.last,
                 aggregate_busy_cpu_equivalents=busy/(now-self.last),sampled_external_cpu_equivalents=sum(x for x,_ in external),
                 largest_external_consumers=[{'name':n,'cpu_equivalents':v} for v,n in sorted(external,reverse=True)[:5]])
        self.prev,self.last,self.system=ticks,now,cur
        return row

def main():
    assert available and read(OUT/'verification.json')['discrepancies']==0
    assert not any(CASES.glob('*.json')), 'Fresh batch requires an empty case directory'
    batch=uuid.uuid4().hex
    rows=read(HERE/'inputs.json')['rows']
    ordered=[]
    for row in rows:
        c=Case(**row['spec'])
        assert c.key==row['id']
        g,q,cost,top=make_input(c)
        assert all(top.get(k)==row['topology'].get(k) for k in ('sites','ports','P_vertices','P_arcs','nodes','graphml_sha256'))
        assert digest(q)==row['od_sha256'] and digest(cost)==row['costs_sha256']
        DATA[c.key]=(g,q,cost)
        methods=['V'+str(i) for i in range(6)] if c.part=='4' else ['Naive-Benders','V4','V5']
        ordered.extend((c.key,m,180 if c.part=='4' else 240,batch) for m in methods)
    expected={c.key for c in matrix('exp4')}|{c.key for c in matrix('exp5') if c.seed==20261130 and c.cost=='Unit' and
            (c.part=='5b_size' or c.part=='5b_phase' and c.regime=='Prox' and c.avg_ports in (2,3,4) or
             c.part=='5a' and (c.regime=='Esc' or c.queries in (25,50,100)))}
    assert set(DATA)==expected and len(ordered)==279
    random.Random(SEED).shuffle(ordered)
    physical={}
    for cpu in sorted(os.sched_getaffinity(0)):
        path=Path('/sys/devices/system/cpu')/f'cpu{cpu}/topology'
        key=tuple((path/name).read_text().strip() for name in ('physical_package_id','core_id'))
        physical.setdefault(key,cpu)
    cores=list(physical.values())[2:2+WIDTH]
    assert len(cores)==WIDTH
    ctx=mp.get_context('fork')
    core_queue=ctx.Queue()
    for cpu in cores: core_queue.put(cpu)
    paths=[*HERE.glob('*.py'),*HERE.glob('*.c'),HERE/'launch.sh',HERE/'inputs.json',HERE/'_fast_dijkstra.so',
           *FROZEN.glob('*.py'),*FROZEN.glob('pace_opt/*'),*FROZEN.glob('data/cities/*')]
    versions={str(p.relative_to(OUT.parent)):sha(p) for p in paths if p.is_file()}
    threads={n:os.environ[n] for n in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','BLIS_NUM_THREADS','VECLIB_MAXIMUM_THREADS')}
    assert all(x=='1' for x in threads.values())
    env=dict(batch_id=batch,python=sys.version,executable=sys.executable,platform=platform.platform(),hostname=platform.node(),
             logical_cpus=os.cpu_count(),physical_cpus=psutil.cpu_count(logical=False),worker_cpus=cores,workers=WIDTH,
             cbc_threads=1,numeric_threads=threads,numpy=np.__version__,networkx=networkx.__version__,pulp=pulp.__version__,
             cbc_sha256=sha(Path(pulp.PULP_CBC_CMD().path)),
             gcc=subprocess.check_output(['gcc','--version'],text=True).splitlines()[0],compiler_flags='-std=c11 -O3 -fPIC -shared',
             pyhashseed=os.environ['PYTHONHASHSEED'],code_data_sha256=versions,schedule_seed=SEED,
             schedule=[{'case_id':i,'method':m,'cap_s':c} for i,m,c,_ in ordered])
    sampler=Host()
    sampler.record('warmup',0)
    sleep(2)
    samples=[sampler.record('before_solver_batch',0)]
    print('initial',samples[-1],flush=True)
    assert samples[0]['aggregate_busy_cpu_equivalents']<6, 'Host is busy before solver batch'
    completed=0
    def capture(phase):
        samples.append(sampler.record(phase,completed))
        write(OUT/'host_load.json',dict(environment=env,samples=samples))
    with ProcessPoolExecutor(WIDTH,mp_context=ctx,initializer=initialize,initargs=(core_queue,)) as pool:
        tasks={pool.submit(run_one,i):i for i in ordered}
        last=monotonic()
        while tasks:
            done,_=wait(tasks,timeout=max(0,5-(monotonic()-last)),return_when=FIRST_COMPLETED)
            for f in done:
                ident,method,cap,_=tasks.pop(f)
                status=f.result()
                completed+=1
                print(completed,ident,method,status,flush=True)
            if monotonic()-last>=5:
                capture('solver_batch')
                last=monotonic()
    capture('finished')
    assert completed==279
    print('finished',batch,completed)

if __name__=='__main__': main()

