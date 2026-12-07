import json
from bisect import bisect_left
from collections import defaultdict,deque
from math import dist, hypot
from xml.etree import ElementTree as ET
import run_matrix as m
from pace_opt.port_graph import _project
from pace_opt.abstract_graph import hub_graph

def attrs_for(net):
    root=ET.parse(m.ROOT/'data/cities/Amsterdam.graph.graphml').getroot()
    keys={k.get('id'):k.get('attr.name') for k in root.findall('{*}key')}
    def attrs(e): return {keys[x.get('key')]:x.text for x in e.findall('{*}data')}
    graph=root.find('{*}graph')
    nodes={n.get('id'):attrs(n) for n in graph.findall('{*}node')}
    ids=sorted(nodes)
    ix={k:i for i,k in enumerate(ids)}
    pts=[(float(nodes[k]['x']),float(nodes[k]['y'])) for k in ids]
    records=defaultdict(list)
    points=dict.fromkeys(pts)
    for e in graph.findall('{*}edge'):
        u,v=ix[e.get('source')],ix[e.get('target')]
        a=attrs(e)
        line=tuple(tuple(map(float,p.split())) for p in a['geometry'].split('(')[1][:-1].split(',')) if 'geometry' in a else (pts[u],pts[v])
        points.update(dict.fromkeys(line))
        records[min(u,v),max(u,v),min(line,line[::-1])].append(dict(source=ids[u],target=ids[v],edge_key=e.get('id'),**{k:a[k] for k in ('osmid','name','ref','oneway','highway','lanes','bridge','tunnel','junction') if k in a}))
    metric,crs=_project(points,tuple(sum(p[i] for p in pts)/len(pts) for i in (0,1)),'utm')
    assert crs==net.projection and len(records)==len(net.roads)
    for rd,(u,v,line) in zip(net.roads,records):
        xy=tuple(metric[p] for p in line)
        assert {u,v}=={rd.u,rd.v} and xy in (rd.coords,rd.coords[::-1])
    return ids,list(records.values())

def bfs(adj,s,blocked):
    parent={s:None} if s not in blocked else {}
    todo=deque(parent)
    while todo:
        u=todo.popleft()
        for v in adj[u]:
            if v not in blocked and v not in parent:
                parent[v]=u
                todo.append(v)
    return parent

def path(parent,v):
    if v not in parent: return []
    result=[v]
    while parent[result[-1]] is not None: result.append(parent[result[-1]])
    return result[::-1]

def ports(net,cohort,g):
    prow={}
    for a,site in enumerate(cohort.sites):
        for vertex,(rid,off) in zip(g.site_ports[a],site.ports,strict=True):
            r=net.roads[rid]
            i=max(1,bisect_left(r.cumulative,off))
            x,y=r.coords[i-1]
            dx,dy=r.coords[i][0]-x,r.coords[i][1]-y
            d=hypot(dx,dy)
            f=(off-r.cumulative[i-1])/d
            sign=next(iter(r.directions)) if len(r.directions)==1 else 0
            prow[vertex]=dict(site=a,road=rid,offset=off,xy=(x+f*dx,y+f*dy),unit=(dx*sign/d,dy*sign/d))
    return prow

def load():
    g,cohort=m.pc.physical('Amsterdam',20)
    net=m.pc.road('Amsterdam')
    qs,costs,base=m.pc.settings('Amsterdam','Prox','Hetero')
    cache=m.HERE/'tmp/figure_physical.json'
    if not cache.exists():
        solve,plan=m.solve(g,qs,costs,m._run_method)
        assert solve['optimal']==base['zP']
        m.save(cache,dict(solve=solve,plan=sorted(plan)))
    pplan=m.read(cache)['plan']
    ar=m.read(m.HERE/'cells/Amsterdam_Prox_absorb_20.json')
    pblocked={v for a in pplan for v in g.site_ports[a]}
    q=hub_graph(g)
    qblocked={v for a in pplan for v in q.site_ports[a]}
    prow=ports(net,cohort,g)
    ids,attrs=attrs_for(net)
    return g,cohort,net,qs,costs,pplan,ar,pblocked,q,qblocked,prow,ids,attrs

def candidates(data):
    g,cohort,net,qs,costs,pplan,ar,pblocked,q,qblocked,prow,ids,attrs=data
    candidates=[]
    reopened=m.independent(q,qs,pplan)
    assert len(reopened)==18 and not m.independent(g,qs,pplan)
    for i in reopened:
        s,t,_=qs[i]
        forward=bfs(g.adj,s,pblocked)
        reverse=bfs(g.rev,t,pblocked)
        # Look for a single added hub that by itself reconnects this OD.
        for a,ps in enumerate(g.site_ports):
            for u in ps:
                if u not in forward: continue
                for v in ps:
                    if u==v or v not in reverse: continue
                    p,r=prow[u],prow[v]
                    aa,bb=attrs[p['road']][0],attrs[r['road']][0]
                    dot=sum(x*y for x,y in zip(p['unit'],r['unit']))
                    name=aa.get('name') and aa.get('name')==bb.get('name')
                    ref=aa.get('ref') and aa.get('ref')==bb.get('ref')
                    road_class=aa.get('highway')==bb.get('highway') and aa.get('highway') in ('motorway','trunk','primary','secondary','tertiary')
                    gap=dist(p['xy'],r['xy'])
                    score=(int(dot<-.90 and bool(name or ref) and gap>2),int(i in ar['physical_leak_od_indices']),int(road_class),int(bool(name)),int(dot<-.90),-len(path(forward,u))-len(path(reverse,v)))
                    candidates.append((score,i,a,u,v,aa,bb,dot,gap))
    return sorted(candidates,key=lambda c:c[0],reverse=True)

if __name__=='__main__':
    data=load()
    cs=candidates(data)
    print('single-transfer candidates',len(cs))
    for item in cs[:12]: print(item,flush=True)
