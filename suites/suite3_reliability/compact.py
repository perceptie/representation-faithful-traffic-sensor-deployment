"""Exact shared-terminal, OD-envelope potential formulation for Model I."""
from collections import defaultdict
from pathlib import Path
from time import perf_counter
import subprocess
import tempfile
from engine import CBC, HERE


def closure(adj,starts):
    seen=set(starts);stack=list(starts)
    while stack:
        for v in adj[stack.pop()]:
            if v not in seen:
                seen.add(v); stack.append(v)
    return seen


def compact(kernel,costs,weights,tau,deadline):
    start=perf_counter()
    g=kernel.g
    reverse=len({t for _,t in kernel.qs})<len({s for s,_ in kernel.qs})
    adj,rev=(g.rev,g.adj) if reverse else (g.adj,g.rev)
    groups=defaultdict(set)
    for source,target in kernel.qs:
        s,t=(target,source) if reverse else (source,target)
        groups[s].add(t)
    nrow=0
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        path,sol=(Path(tmp)/name for name in ('compact.lp','compact.sol'))
        with path.open('w') as f:
            f.write('Minimize\n obj: ')
            for i in range(0,len(costs),32):
                if i:f.write('\n + ')
                f.write(' + '.join(f'{costs[a]} x{a}' for a in range(i,min(len(costs),i+32))))
            f.write('\nSubject To\n')
            for i,(s,ts) in enumerate(groups.items()):
                domain=closure(adj,[s])&closure(rev,ts)
                if s not in domain: continue
                def charge(v):
                    return ''.join(f' - {weights[a]} x{a}' for a in g.labels[v])
                f.write(f' a{i}: d{i}_{s}'+charge(s)+' <= 0\n')
                for t in ts&domain: f.write(f' b{i}_{t}: d{i}_{t} >= {tau}\n')
                for u in sorted(domain):
                    if perf_counter()>=deadline:
                        return dict(status='time_limit',objective=None,wall_s=perf_counter()-start),None
                    for v in adj[u]:
                        if v in domain:
                            f.write(f' r{nrow}: d{i}_{v} - d{i}_{u}'+charge(v)+' <= 0\n');nrow+=1
            f.write('Binary\n'+'\n'.join(f' x{a}' for a in range(len(costs)))+'\nEnd\n')
        remaining=deadline-perf_counter()
        status='time_limit';plan=None
        if remaining>0:
            try:
                proc=subprocess.run([CBC,str(path),'-threads','1','-randomSeed','1','-timeMode','elapsed',
                           '-seconds',str(remaining),'-solve','-solu',str(sol)],capture_output=True,timeout=remaining)
                if proc.returncode: raise RuntimeError(proc.stdout[-500:])
                if sol.exists():
                    with sol.open() as f:
                        header=next(f)
                        if header.startswith('Optimal'):
                            plan=set()
                            for line in f:
                                fields=line.split()
                                if len(fields)>=3 and fields[1].startswith('x') and float(fields[2])>.5:
                                    plan.add(int(fields[1][1:]))
                            if abs(float(header.split()[-1])-sum(costs[a] for a in plan))>1e-5:
                                raise AssertionError('compact objective replay')
                            status='optimal'
                        elif header.startswith('Infeasible'): status='infeasible'
            except subprocess.TimeoutExpired:
                pass
    return dict(status=status,objective=sum(costs[a] for a in plan) if plan is not None else None,
                wall_s=perf_counter()-start,arc_rows=nrow,terminal_groups=len(groups)),plan

