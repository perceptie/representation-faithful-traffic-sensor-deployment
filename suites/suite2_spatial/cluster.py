import geometry as z
from collections import defaultdict
import run_matrix as m

def construct(data):
    g,cohort,net,qs,costs,pplan,ar,pblocked,q,qblocked,prow,ids,attrs=data
    absorb,mp,_=m.sp.mapped_graph('Amsterdam','absorb',20)
    edge,_=m.pc.coarse(net,cohort,mp,'edge')
    assert edge.adj==absorb.adj
    mapping=list(mp); n=max(mp)+1; pos=n
    for v in range(len(mp),len(g.adj)):
        rd=net.roads[prow[v]['road']]
        if mp[rd.u]==mp[rd.v]: mapping.append(mp[rd.u])
        else: mapping.append(pos);pos+=1
        assert prow[v]['site'] in absorb.labels[mapping[v]]
    assert pos==len(absorb.adj)
    assert all(mapping[u]==mapping[v] or mapping[v] in absorb.adj[mapping[u]] for u,v in g.edges())
    plan=ar['selected_sites']; physical_disabled={v for a in plan for v in g.site_ports[a]}
    full={v for a in plan for v in absorb.site_ports[a]}
    stripped={v for a in plan for v in edge.site_ports[a]}
    mapped=[(mp[s],mp[t],w) for s,t,w in qs]
    leaks=set(m.independent(g,qs,plan))
    empty=m.independent(absorb,mapped,plan,True)
    stripped_reopened=m.independent(edge,mapped,plan,True)
    assert not empty and len(leaks)==5 and leaks.issubset(stripped_reopened)
    members=defaultdict(list)
    for v,c in enumerate(mp):members[c].append(v)
    real=[]
    for i in sorted(leaks):
        s,t,_=qs[i]
        excluded=full-{mp[s],mp[t]}
        for cluster in sorted(full-stripped-{mp[s],mp[t]}):
            coarse_path=z.path(z.bfs(absorb.adj,mp[s],excluded-{cluster}),mp[t])
            if not coarse_path:continue
            # May use only this one selected cluster among internal vertices.
            disabled=physical_disabled | {v for v,c in enumerate(mapping) if c in excluded and c!=cluster}
            walk=z.path(z.bfs(g.adj,s,disabled),t)
            if not walk:continue
            projection=[mapping[v] for j,v in enumerate(walk) if j==0 or mapping[v]!=mapping[walk[j-1]]]
            assert cluster in projection and not (set(projection)&(excluded-{cluster}))
            consumed=sorted(v for v in physical_disabled if mapping[v]==cluster)
            real.append(dict(od=i,cluster=cluster,physical_walk=walk,projected_walk=projection,
                coarse_walk_after_single_cluster_relief=coarse_path,absorbed_selected_ports=consumed,member_nodes=members[cluster]))
    return real,absorb,mapping,sorted(leaks),stripped_reopened

if __name__=='__main__':
    d=z.load();real,*_=construct(d)
    print([(r['od'],r['cluster'],len(r['physical_walk']),len(r['member_nodes']),[(v,d[12][d[10][v]['road']][0].get('name')) for v in r['absorbed_selected_ports']]) for r in real])
    print([c for c in z.candidates(d) if c[1]==11][:2])
