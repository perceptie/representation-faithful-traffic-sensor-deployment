"""Independent replay on the original input topology, using exact rational probabilities."""
from collections import Counter
from fractions import Fraction
from functools import lru_cache
from heapq import heappush, heappop
from math import inf
from time import perf_counter

MISS = {3:Fraction(7,20),5:Fraction(1,5),7:Fraction(1,10)}


class Replay:
    def __init__(self,g,qs,selected):
        self.qs=qs
        # Eliminate only vertices with zero selected charge. Each resulting edge
        # means an original directed walk with zero-charge internal vertices.
        vertices=sorted({v for q in qs for v in q}|{v for a in selected for v in g.site_ports[a]})
        index={v:i for i,v in enumerate(vertices)}
        self.queries=[(index[s],index[t]) for s,t in qs]
        self.owners=[tuple(a for a in g.labels[v] if a in selected) for v in vertices]
        stop=bytearray(len(g.adj))
        for v in vertices: stop[v]=1
        self.adj=[]
        for u in vertices:
            seen=bytearray(len(g.adj));seen[u]=1
            stack=[u]; exits=[]
            while stack:
                for v in g.adj[stack.pop()]:
                    if seen[v]: continue
                    seen[v]=1
                    if stop[v]: exits.append(index[v])
                    else: stack.append(v)
            self.adj.append(exits)
        counts=Counter(a for row in self.owners for a in row)
        self.multi={a:1<<i for i,a in enumerate(a for a,n in counts.items() if n>1)}

    def minimum(self,pair,weights,distinct,cutoff):
        s,t=pair
        start=sum(weights[a] for a in self.owners[s])
        mask=sum(self.multi.get(a,0) for a in self.owners[s]) if distinct else 0
        heap=[(start,s,mask)]
        best={(s,mask):start}
        while heap:
            w,u,b=heappop(heap)
            if w>=cutoff: break
            if w!=best.get((u,b)): continue
            if u==t: return w
            for v in self.adj[u]:
                nc=w;nb=b
                for a in self.owners[v]:
                    bit=self.multi.get(a,0) if distinct else 0
                    if not nb&bit:
                        nc+=weights[a];nb|=bit
                if nc<cutoff and nc<best.get((v,nb),inf):
                    best[v,nb]=nc;heappush(heap,(nc,v,nb))
        return inf

    def worst_probability(self,weights):
        factors=[[ (self.multi.get(a,0),MISS[weights[a]]) for a in row] for row in self.owners]
        def best_od(pair,distinct,incumbent):
            s,t=pair
            initial=Fraction(1);initial_bits=0
            for bit,f in factors[s]:
                initial*=f
                if distinct: initial_bits|=bit
            heap=[(-initial,s,initial_bits)]
            best={(s,initial_bits):initial}
            while heap:
                neg,u,b=heappop(heap);p=-neg
                if p<=incumbent: break
                if p!=best.get((u,b)): continue
                if u==t: return p
                for v in self.adj[u]:
                    prob=p;nb=b
                    for bit,f in factors[v]:
                        if not distinct or not nb&bit:
                            prob*=f
                            if distinct: nb|=bit
                    if prob>incumbent and prob>best.get((v,nb),0):
                        best[v,nb]=prob;heappush(heap,(-prob,v,nb))
            return incumbent
        # A feasible additive path gives a lower bound on the global maximum.
        p=Fraction(0)
        for pair in self.queries: p=best_od(pair,False,p)
        port=p
        for pair in self.queries: p=best_od(pair,True,p)
        return dict(port=str(port),site=str(p),site_decimal=float(p))

    def audit(self,weights,tau,modes=('site',),probability=False):
        result={}
        for mode in modes:
            result[mode+'_leaks']=sum(self.minimum(q,weights,mode=='site',tau)<tau for q in self.queries)
        if probability: result['worst_escape']=self.worst_probability(weights)
        return result

