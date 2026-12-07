import ctypes as ct
from math import inf, isfinite
from pathlib import Path
from time import monotonic

import numpy as np

lib = ct.CDLL(str(Path(__file__).with_name("_fast_dijkstra.so")))
I, P, D = ct.c_int, ct.c_void_p, ct.c_double
lib.separate.argtypes = [I,I,P,P,P,P,P,P,D,D,I,P,P,P,P,P,P,P]
lib.split_flow.argtypes = [I,P,P,P,I,I,D,P,P]


class Paths:
    def __init__(self, graph, fragments):
        self.graph = graph
        self.fragments = sorted(fragments, key=lambda f: (f.s, f.t, f.qid))
        self.queries = self.ends(self.fragments)
        self.csr = [a.buffer_info()[0] for a in graph.packed_traversal]
        self.ports = np.maximum(1, np.array(list(map(len, graph.site_ports))))

    @staticmethod
    def ends(fragments):
        return tuple(np.array([getattr(f, k) for f in fragments], dtype=np.int32) for k in ('s','t'))

    def run(self, weights, eps=1e-5, limit=inf, only=None, physical=None):
        s,t = self.queries if only is None else self.ends([only])
        sites = len(self.graph.site_ports)
        rows = np.empty((len(s), sites), dtype=np.int32)
        sizes = np.empty(len(s), dtype=np.int32)
        repeat = np.empty_like(sizes)
        values = np.empty(len(s))
        weights = np.ascontiguousarray(weights, dtype=np.float64)
        physical = weights if physical is None else np.ascontiguousarray(physical,dtype=np.float64)
        violated = np.empty_like(sizes)
        status = lib.separate(len(self.graph.adj), sites, *self.csr, weights.ctypes.data, physical.ctypes.data, eps, limit,
                              len(s), *(v.ctypes.data for v in (s,t,rows,sizes,repeat,values,violated)))
        if status: raise MemoryError("C11 CSR Dijkstra workspace")
        return [(f, frozenset(map(int, row[:size])), bool(dup), val, bool(hit)) for f,row,size,dup,val,hit in
                zip(self.fragments if only is None else [only],rows,sizes,repeat,values,violated)]


def distinct(paths, f, x, deadline, max_states=192, threshold=1-1e-4):
    # A simple path pays each site at most its port count times. Dividing
    # its fee by that count gives an admissible path bound. A branch can
    # forbid the chosen site or prepay it, allowing all of its ports free.
    active = [((),())]
    tested = 0
    while active:
        if monotonic() >= deadline or tested >= max_states:
            return 'unknown', None, tested
        paid,banned = active.pop()
        base = sum(x[a] for a in paid)
        if base >= threshold: continue
        per = x / paths.ports
        per[list(paid)] = 0
        per[list(banned)] = inf
        tested += 1
        _,row,_,cost,_ = paths.run(per, eps=0., limit=threshold-base+1e-10, only=f, physical=x)[0]
        if not isfinite(cost): continue
        if sum(x[a] for a in row) < threshold: return 'violated', row, tested
        choices = [a for a in row if x[a]>0 and paths.ports[a]>1 and a not in paid]
        if not choices:
            # A numerical boundary tie supplies no exact negative certificate.
            return 'unknown', None, tested
        a = max(choices,key=lambda a: (x[a]*(1-1/paths.ports[a]),-a))
        active.extend([(paid+(a,),banned), (paid,banned+(a,))])
    return 'clear', None, tested
