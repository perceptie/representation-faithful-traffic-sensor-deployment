from collections import defaultdict
from itertools import combinations
import networkx as nx

def walk_supports(g,qs,limit=3):
    targets=defaultdict(set)
    for s,t,_ in qs: targets[s].add(t)
    rows=set(); states=0
    for s,ends in targets.items():
        visited={(s,())}; stack=[(s,())]
        while stack:
            v,h=stack.pop()
            if v in ends:rows.add(h)
            for w in g.adj[v]:
                owner=g.labels[w]
                nh=tuple(sorted(set(h).union(owner))) if owner else h
                state=(w,nh)
                if len(nh)<=limit and state not in visited:
                    visited.add(state);stack.append(state)
        states+=len(visited)
    return sorted(rows),states

def signature(rows):
    small=[set(r) for r in rows if len(r) in (2,3)]
    graph=nx.Graph();graph.add_edges_from(r for r in rows if len(r)==2)
    meet=defaultdict(set)
    for i,r in enumerate(small):
        for a in r:meet[a].add(i)
    triple_witness=0
    for i,R in enumerate(small):
        ids=sorted(set.union(*(meet[a] for a in R)))
        for j,k in combinations([z for z in ids if z>i],2):
            S,T=small[j],small[k]
            if (R&S)-T and (R&T)-S and (S&T)-R:triple_witness+=1
    return dict(rows2=graph.number_of_edges(),rows3=sum(len(r)==3 for r in small),
                odd_possible=not nx.is_bipartite(graph), triangles=sum(nx.triangles(graph).values())//3,
                triples_potential=triple_witness)

