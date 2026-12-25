import ctypes as ct
from math import isclose
import numpy as np

from native import D, lib
from pace_opt.abstract_graph import blocked_ports, path
from pace_opt.solvers import _prune


class PortSplit:
    def __init__(self, graph, queries, costs):
        self.g, self.qs, self.c = graph, queries, costs
        if any(len(a)>1 for a in graph.labels):
            raise ValueError("partial private SCC prototype requires disjoint site footprints")
        self.owner = np.array([a[0] if a else -1 for a in graph.labels], dtype=np.int32)
        self.labelled = self.owner >= 0
        self.cut = np.empty(len(graph.adj), dtype=np.int32)
        self.csr = [a.buffer_info()[0] for a in graph.packed_traversal[:2]]

    def repair(self, weights, seed):
        chosen = set(seed)
        g = self.g
        blocked = blocked_ports(g, chosen)
        cap = np.zeros(len(g.adj))
        cap[self.labelled] = weights[self.owner[self.labelled]]
        infinity = float(cap.sum()+1.)
        cap[~self.labelled] = infinity
        cap[np.frombuffer(blocked, dtype=np.uint8).astype(bool)] = 0
        calls = 0
        for s,t,_ in self.qs:
            if path(g,s,t,blocked_mask=blocked) is None: continue
            amount = D()
            n = lib.split_flow(len(cap), *self.csr, cap.ctypes.data, s, t, infinity,
                               self.cut.ctypes.data, ct.byref(amount))
            if n<0: raise MemoryError("C11 residual graph")
            cut = self.cut[:n]
            if amount.value >= infinity or not n or not isclose(amount.value, float(cap[cut].sum()),abs_tol=1e-7):
                raise ValueError("no verified finite port cut")
            calls += 1
            for a in self.owner[cut].tolist():
                if a in chosen: continue
                if a < 0: raise ValueError("unlabelled min cut")
                chosen.add(a)
                for v in g.site_ports[a]:
                    blocked[v]=1
                    cap[v]=0.
        return _prune(g,self.qs,self.c,chosen), calls
