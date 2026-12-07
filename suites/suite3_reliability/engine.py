"""Weighted cutting planes on anonymous integer-indexed graphs."""
import ctypes as ct
from collections import Counter
from fractions import Fraction
import math
from pathlib import Path
import subprocess
import tempfile
from time import perf_counter

import numpy as np
import pulp
from pace_opt.abstract_graph import Graph
from pace_opt.pp_kernel import _compact
from reliability import Problem, Weights

HERE = Path(__file__).resolve().parent
LIB = ct.CDLL(str(HERE / "_rel_dijkstra.so"))
P = ct.c_void_p
I = ct.c_int
D = ct.c_double
LIB.rel_shortest.argtypes = [I, P, P, P, P, I, I, D, P, P]
CBC = pulp.PULP_CBC_CMD(msg=False, threads=1).path


class Kernel:
    def __init__(self, graph, queries):
        terminals = [v for pair in queries for v in pair]
        self.g, mapped = _compact(graph, terminals)
        self.qs = list(zip(mapped[::2], mapped[1::2]))
        self.off, self.edges, laboff, labels = self.g.packed_traversal
        self.labels = np.frombuffer(labels, np.int32)
        self.verts = np.repeat(np.arange(len(self.g.adj)), np.diff(np.frombuffer(laboff, np.int32)))
        self.walk = np.empty(len(self.g.adj), np.int32)
        self.times = []
        self.stats = [len(graph.adj), len(self.g.adj), graph.arcs, self.g.arcs]
        self.reference = Problem.build(self.g.adj, self.g.labels)

    def cuts(self, x, weights, tau, distinct=False, diversify=1, deadline=math.inf):
        g = self.g
        values = np.bincount(self.verts, weights=(weights*x)[self.labels], minlength=len(g.adj))
        rows = set()
        for s, t in self.qs:
            secondary = np.zeros(len(g.adj), np.int32)
            for _ in range(diversify):
                if perf_counter() >= deadline:
                    raise TimeoutError
                val = D()
                start = perf_counter()
                count = LIB.rel_shortest(len(g.adj), self.off.buffer_info()[0], self.edges.buffer_info()[0],
                    values.ctypes.data, secondary.ctypes.data, s, t, tau-1e-7, self.walk.ctypes.data, ct.byref(val))
                self.times.append(perf_counter()-start)
                if count < 0:
                    raise MemoryError
                if count == 0:
                    break
                path = self.walk[:count]
                entries = Counter(a for v in path for a in g.labels[v])
                row = tuple(sorted((a, int(weights[a])*(1 if distinct else n)) for a,n in entries.items()))
                rows.add(row)
                if diversify == 1:
                    break
                secondary[path] += len(g.adj)
        return rows

    def exact_site_cuts(self, x, weights, tau, deadline):
        # CBC emits decimal fractions. Price that returned point using integer
        # numerators to avoid floating-point comparisons in the label setter.
        active=set(np.flatnonzero(x))
        priced={a:Fraction(str(float(x[a])))*int(weights[a]) for a in active}
        scale=math.lcm(*(v.denominator for v in priced.values()))
        charges=[int(priced[a]*scale) if a in active else 0 for a in range(len(weights))]
        measure = Weights(self.reference, active, charges)
        rows = set()
        for s,t in self.qs:
            if perf_counter() >= deadline:
                raise TimeoutError
            v, row = measure.search(s,t,True,tau*scale,True,deadline)
            if v < tau*scale:
                rows.add(tuple((a,int(weights[a])) for a,_ in row))
        return rows


def site_quotient(physical, queries):
    """Each explicitly added hub connects every port of its single owner in both directions."""
    assert all(len(r)<=1 for r in physical.labels)
    unowned = {v:i for i,v in enumerate(v for v,r in enumerate(physical.labels) if not r)}
    n = len(unowned)
    ids = [n+r[0] if r else unowned[v] for v,r in enumerate(physical.labels)]
    if any(physical.labels[v] for p in queries for v in p):
        raise ValueError("city benchmark requires unowned terminals")
    g = Graph.create(n+len(physical.site_ports), ((ids[u],ids[v]) for u,v in physical.edges()),
                     [(n+a,) for a in range(len(physical.site_ports))])
    return g, [(ids[s],ids[t]) for s,t in queries]


def solve_master(rows, costs, integer, deadline, basis=None):
    active = sorted({a for row,rhs in rows for a,k in row})
    if not active:
        return np.zeros(len(costs)), 0
    def expr(row):
        return ' + '.join(f'{k} x{a}' if k!=1 else f'x{a}' for a,k in row)
    with tempfile.TemporaryDirectory(dir=HERE) as temp:
        lp,sol = (Path(temp)/name for name in ('m.lp','m.sol'))
        # Keep lines short so that the Coin LP reader can load wide objectives.
        with lp.open('w') as f:
            f.write('Minimize\n obj: ' + '\n + '.join(expr([(a,costs[a]) for a in active[i:i+32]]) for i in range(0,len(active),32))+'\nSubject To\n')
            for i,(row,rhs) in enumerate(rows):
                f.write(f' r{i}: '+expr(row)+f' >= {rhs}\n')
            if integer:
                f.write('Binary\n'+'\n'.join(' x'+str(a) for a in active)+'\n')
            else:
                f.write('Bounds\n'+'\n'.join(' 0 <= x'+str(a)+' <= 1' for a in active)+'\n')
            f.write('End\n')
        remaining = deadline-perf_counter()
        if remaining<=0: raise TimeoutError
        restart = ['-basisIn', str(basis)] if basis is not None and basis.exists() else []
        action = ['-solve'] if integer else [*restart, '-initialSolve']
        if basis is not None:
            action.extend(['-basisOut', str(basis)])
        try:
            proc = subprocess.run([CBC,str(lp),'-threads','1','-randomSeed','1','-timeMode','elapsed',
                         '-seconds',str(remaining),*action,'-solu',str(sol)],
                         capture_output=True, timeout=remaining)
        except subprocess.TimeoutExpired:
            raise TimeoutError from None
        if proc.returncode or not sol.exists():
            raise RuntimeError(proc.stdout[-500:].decode(errors='replace'))
        with sol.open() as f:
            header = next(f)
            if not header.startswith('Optimal'):
                if header.startswith('Infeasible'):
                    raise ValueError('infeasible master')
                raise TimeoutError
            obj = float(header.split()[-1])
            x = np.zeros(len(costs))
            for line in f:
                fields=line.split()
                if len(fields)>=3 and fields[1].startswith('x'):
                    x[int(fields[1][1:])] = float(fields[2])
        if abs(sum(costs[a]*x[a] for a in active)-obj)>1e-3:
            raise ValueError('CBC objective replay failed')
        return x,obj


def solve(kernel,costs,weights,tau,deadline,*,distinct=False,allowed=None,seeds=(),witness=None):
    started = perf_counter()
    weights = np.array(weights, dtype=int)
    master = {}
    source = set()
    root_rounds = integer_rounds = 0
    basis_dir = tempfile.TemporaryDirectory(dir=HERE)
    basis_path = Path(basis_dir.name) / "root.bas"
    basis_restarts = 0
    lb = 0
    idx = len(kernel.times)
    def result(status,plan=None):
        return dict(status=status,objective=sum(costs[a] for a in plan) if plan is not None else None,
                    lower_bound=lb,wall_s=perf_counter()-started,root_rounds=root_rounds,root_basis_restarts=basis_restarts,integer_rounds=integer_rounds,
                    paths=len(source),rows=len(master),active_columns=len({a for row,rhs in master for a,k in row}),
                    c_calls=len(kernel.times)-idx,kernel=kernel.stats),plan,source
    def add(row):
        row = tuple((a,min(tau,k)) for a,k in row if allowed is None or a in allowed)
        if row in source: return False
        if sum(k for _,k in row)<tau:
            raise ValueError('infeasible master')
        source.add(row)
        master[(row,tau)]=None
        # Integer equivalence under positive scaling and upward coefficient rounding.
        # For our regimes this includes the necessary two-read cardinality row.
        for scale in {max(k for _,k in row), (tau+1)//2}:
            lhs=tuple((a,(k+scale-1)//scale) for a,k in row)
            rhs=(tau+scale-1)//scale
            if rhs>1:
                master[(lhs,rhs)]=None
        return True
    try:
        for row in sorted(seeds):
            # Any physical port path is also a site constraint on its support.
            # The projected walk in the hub graph likewise visits these sites.
            add(tuple((a, int(weights[a])) for a, _ in row) if distinct else row)
        x = np.zeros(len(costs))
        for i in range(25):
            found=kernel.cuts(x,weights,tau,distinct=distinct,diversify=3 if i<3 else 1,deadline=deadline)
            if distinct and not found:
                # Fractional cuts only tighten the relaxation. Reserve time for
                # the integral proof when fractional state pricing becomes costly.
                try:
                    found=kernel.exact_site_cuts(x,weights,tau,min(deadline,perf_counter()+2))
                except TimeoutError:
                    break
            if not sum(add(r) for r in sorted(found)) and (i>0 or not seeds):
                break
            if basis_path.exists():
                basis_restarts += 1
            x,_ = solve_master(master,costs,False,deadline,basis_path)
            root_rounds+=1
        while True:
            x,obj = solve_master(master,costs,True,deadline)
            integer_rounds+=1
            plan=set(np.flatnonzero(x>.5).tolist())
            lb=sum(costs[a] for a in plan)
            if abs(lb-obj)>1e-5: raise ValueError('nonintegral objective')
            x[:]=0
            if plan: x[list(plan)]=1
            if witness is not None and lb==sum(costs[a] for a in witness):
                return result('optimal',witness)
            found=kernel.cuts(x,weights,tau,distinct=distinct,diversify=2,deadline=deadline)
            if distinct and not found:
                found=kernel.exact_site_cuts(x,weights,tau,deadline)
            if not found:
                return result('optimal',plan)
            if not sum(add(r) for r in sorted(found)):
                raise AssertionError('existing integer master cut violated')
    except TimeoutError:
        return result('time_limit')
    except ValueError as exc:
        if str(exc)=='infeasible master': return result('infeasible')
        raise
    finally:
        basis_dir.cleanup()

