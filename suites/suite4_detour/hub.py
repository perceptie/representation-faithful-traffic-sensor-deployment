"""Zero-mm star contraction and length-envelope utilities for bounded hub proofs."""
import numpy as np
from run import inputs,model,queries,baseline
from graph import Graph,INF

def case():
    city="Manhattan";work="Prox"
    raw=model(city,"Q")
    inp=inputs(city)[0][work]
    origqs=queries(raw,inp["qs"],baseline(city,work),200)
    indep=[i for i,r in enumerate(raw.labels) if not r]
    pos={u:i for i,u in enumerate(indep)}
    start=len(pos);n=start+len(raw.groups)
    ix=[start+r[0] if r else pos[v] for v,r in enumerate(raw.labels)]
    edges=[{} for _ in range(n)]
    for u,row in enumerate(raw.adj):
        for v,w in row:
            x,y=ix[u],ix[v]
            if x!=y:edges[x][y]=min(w,edges[x].get(y,INF))
    labels=[() if i<start else (i-start,) for i in range(n)]
    groups=[(i,) for i in range(start,n)]
    g=Graph(([tuple(row.items()) for row in edges],labels,groups,range(n)),"Q")
    qs=[(ix[s],ix[t],L) for s,t,L in origqs]
    envs=[]
    for s,t,L in qs:
        ds=np.empty(n,np.int64)
        g.call(g.csr,s,-1,INF,g.zero,g.zero,1,all_dist=ds)
        env=np.flatnonzero(ds+g.lower(t)<=L)
        envs.append((ds,g.lower(t),env))
    return g,qs,envs,inp["costs"]

if __name__=="__main__":
    g,qs,envs,c=case()
    sites=[{a for v in env for a in g.labels[v]} for ds,dt,env in envs]
    groups=[{i} for i in range(25)]
    for i in range(25):
        touching=[j for j,row in enumerate(groups) if any(sites[k]&sites[i] for k in row)]
        if touching:
            joined=set.union(*(groups[j] for j in touching))
            groups=[row for j,row in enumerate(groups) if j not in touching]+[joined]
    print("envelopes",[(len(env),len(s)) for (_,_,env),s in zip(envs,sites)])
    print("separable_groups",[sorted(row) for row in groups])

