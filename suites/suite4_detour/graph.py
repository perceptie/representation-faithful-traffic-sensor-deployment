"""Length-bounded path separation and separate raw Python Dijkstra replay."""
from collections import Counter
import ctypes as ct
from functools import cached_property
from heapq import heappush, heappop
from pathlib import Path
import numpy as np

INF=1<<60
LIB=ct.CDLL(str(Path(__file__).with_name("lengths.so")))
I=ct.c_int
P=ct.c_void_p
LIB.search.argtypes=[I,P,P,P,I,I,ct.c_int64,P,P,I,P,P,P]
LIB.search.restype=I

def csr(adj):
    off=np.asarray([0,*np.cumsum([len(r) for r in adj])],dtype=np.int32)
    end=np.fromiter((v for r in adj for v,d in r),np.int32,count=int(off[-1]))
    w=np.fromiter((d for r in adj for v,d in r),np.int64,count=int(off[-1]))
    return off,end,w

def reverse(adj):
    back=[[] for _ in adj]
    for u,row in enumerate(adj):
        for v,w in row:
            back[v].append((u,w))
    return back

def shortest(adj,s,t,blocked,cap=INF):
    if s in blocked or t in blocked:return None
    heap=[(0,s)]
    best={s:0}
    while heap:
        d,u=heappop(heap)
        if best[u]!=d:continue
        if u==t:return d
        for v,w in adj[u]:
            nd=d+w
            if v not in blocked and nd<=cap and nd<best.get(v,INF):
                best[v]=nd
                heappush(heap,(nd,v))
    return None

class Graph:
    def __init__(self,data,kind):
        self.adj,self.labels,self.groups,self.mapping=data
        self.kind=kind
        self.csr=csr(self.adj)
        self.back=reverse(self.adj)
        self.rcsr=csr(self.back)
        self.n=len(self.adj)
        self.zero=np.zeros(self.n,np.uint8)
        self.out=np.empty(self.n*9,np.int32)
        self.revs={}
        self.owners=np.array([a for r in self.labels for a in r],np.int32)
        self.vertices=np.repeat(np.arange(self.n,dtype=np.int32),[len(r) for r in self.labels])

    def call(self,csr,s,t,limit,ban,charge,layers,rev=None,all_dist=None):
        def ptr(a):return None if a is None else a.ctypes.data
        k=LIB.search(self.n,*map(ptr,csr),s,t,limit,ptr(ban),ptr(charge),layers,ptr(rev),ptr(self.out),ptr(all_dist))
        if k<0:raise MemoryError
        return self.out[:k]

    def lower(self,t):
        if t not in self.revs:
            d=np.empty(self.n,np.int64)
            self.call(self.rcsr,t,-1,INF,self.zero,self.zero,1,all_dist=d)
            self.revs[t]=d
        return self.revs[t]

    def mask(self,chosen,weights=None,tau=1):
        x=np.zeros(len(self.groups),np.uint8)
        if len(chosen):
            ix=np.array(sorted(chosen),dtype=int)
            x[ix]=1 if weights is None else weights[ix]
        return np.minimum(tau,np.bincount(self.vertices,weights=x[self.owners],minlength=self.n)).astype(np.uint8)

    def witness(self,s,t,L,ban,charge,layers):
        saved=None
        if self.kind=="absorb":
            saved=ban[s],ban[t]
            ban[s]=ban[t]=0
        seq=self.call(self.csr,s,t,L,ban,charge,layers,self.lower(t) if L<INF else None)
        if saved is not None:ban[s],ban[t]=saved
        return seq

    def raw_distances(self,queries,chosen):
        # Build blocked vertices from the owners on the uncompressed raw graph.
        chosen=set(chosen)
        blocked={v for v,row in enumerate(self.labels) if not chosen.isdisjoint(row)}
        return [shortest(self.adj,s,t,blocked-{s,t} if self.kind=="absorb" else blocked,L) for s,t,L in queries]

    def hits(self,seq,s,t):
        if self.kind=="absorb":return Counter(a for v in seq if v!=s and v!=t for a in self.labels[v])
        return Counter(a for v in seq for a in self.labels[v])

