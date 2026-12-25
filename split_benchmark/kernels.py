import ctypes as ct
from pathlib import Path
import math
import numpy as np
from pace_opt.solvers import _prune
from production_evidence import replay

lib = ct.CDLL(str(Path(__file__).with_name("native.so")))
I, P, D, L = ct.c_int, ct.c_void_p, ct.c_double, ct.c_int64
lib.shortest.argtypes = [I, P, P, P, I, I, D, P, P]
lib.split_flow.argtypes = [I, P, P, P, I, I, L, P, P]


class Kernel:
    def __init__(self, graph):
        self.graph = graph
        self.n = len(graph.adj)
        off, adj, laboff, labels = graph.packed_traversal
        self.off, self.adj = off.buffer_info()[0], adj.buffer_info()[0]
        self.walk = np.empty(self.n, dtype=np.int32)
        self.labels = np.frombuffer(labels, dtype=np.int32)
        self.verts = np.repeat(np.arange(self.n), np.diff(np.frombuffer(laboff, dtype=np.int32)))

    def lengths(self, x):
        return np.bincount(self.verts, weights=x[self.labels], minlength=self.n).astype(np.float64, copy=False)

    def shortest(self, weights, s, t, limit=math.inf):
        value = D(math.inf)
        size = lib.shortest(self.n, self.off, self.adj, weights.ctypes.data, s, t, limit,
                            self.walk.ctypes.data, ct.byref(value))
        if size < 0:
            raise MemoryError
        if not size:
            return None, math.inf
        support = frozenset(a for v in self.walk[:size] for a in self.graph.labels[v])
        return support, value.value


def split_benchmark(graph, queries, costs, after_replay=None):
    from time import perf_counter
    start = perf_counter()
    g = Kernel(graph)
    c = np.asarray(costs, dtype=np.int64)
    if any(int(v) != v or v <= 0 for v in costs):
        raise ValueError("benchmark requires positive integer costs")
    owner = [min(group, key=lambda a: (c[a], a)) if group else -1 for group in graph.labels]
    inf = 1 + sum(int(c[a]) for a in owner if a >= 0)
    cap = np.array([int(c[a]) if a >= 0 else inf for a in owner], dtype=np.int64)
    chosen = set()
    flows = 0
    for s, t, _ in queries:
        amount = L()
        size = lib.split_flow(g.n, g.off, g.adj, cap.ctypes.data, s, t, inf,
                              g.walk.ctypes.data, ct.byref(amount))
        if size < 0:
            raise MemoryError
        if amount.value >= inf:
            raise ValueError("uncuttable demand")
        if amount.value != sum(int(cap[v]) for v in g.walk[:size]):
            raise AssertionError("residual cut capacity differs from max flow")
        if amount.value:
            flows += 1
            added = {owner[v] for v in g.walk[:size]} - chosen
            if not added or -1 in added:
                raise AssertionError("finite cut has invalid support")
            for a in added:
                cap[list(graph.site_ports[a])] = 0
            chosen.update(added)
    before = sum(costs[a] for a in chosen)
    chosen = _prune(graph, queries, costs, chosen)
    wall = perf_counter() - start
    check = replay(graph, queries, costs, chosen)
    if check["covered"] != len(queries):
        raise AssertionError("failed independent physical replay")
    if after_replay is not None:
        after_replay(chosen)
    return dict(wall_s=wall, before_prune=before, flow_positive=flows, flow_calls=len(queries), **check)

