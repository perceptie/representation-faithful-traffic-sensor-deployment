import hashlib
import json
from collections import Counter
from pathlib import Path
from statistics import fmean,median
import xml.etree.ElementTree as ET

import numpy as np
from pace_opt.port_graph import read_graphml,generate_sites
from pace_opt.pp_kernel import tarjan,private_checks
from pilot_five_cities import _aggregate_topology
from pilot_full_cities import ROOT
from shared_modules.quotient.probe_common import clusters
from production import save

def hull_area(xy):
    pts=sorted(set(xy))
    def cross(a,b,c):
        return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    def half(vertices):
        out=[]
        for p in vertices:
            while len(out)>1 and cross(out[-2],out[-1],p)<=0:
                out.pop()
            out.append(p)
        return out
    h=half(pts)[:-1]+half(reversed(pts))[:-1]
    return abs(sum(cross(h[0],a,b) for a,b in zip(h[1:],h[2:])))/2

def metrics(city,meta):
    src=ROOT/'data/cities'/meta['filename']
    raw=src.read_bytes()
    assert hashlib.sha256(raw).hexdigest()==meta['sha256']
    xml=ET.fromstring(raw)
    key=next(x.get('id') for x in xml.findall('{*}key') if x.get('attr.name')=='length' and x.get('for')=='edge')
    arcs=Counter()
    lengths=[]
    for ed in xml.find('{*}graph').findall('{*}edge'):
        arcs[ed.get('source'),ed.get('target')]+=1
        lengths.append(float(next(x.text for x in ed.findall('{*}data') if x.get('key')==key)))
    network=read_graphml(src)
    area=hull_area(network.nodes)/1e6
    sites=generate_sites(network,20,mode='full_road')
    g=_aggregate_topology(network,sites)
    comps=tarjan(g.adj,range(len(g.adj)))
    scc={v:i for i,vs in enumerate(comps) for v in vs}
    port_count=[len(vs) for vs in g.site_ports]
    distinct=sum(len({scc[v] for v in vs})>1 for vs in g.site_ports)
    private=sum(not safe for safe in private_checks(g).values())
    assert 0<=distinct<=private<=sum(x>=2 for x in port_count)
    assert network.raw_arcs==len(lengths)==sum(arcs.values()) and all(x>=0 for x in lengths)
    n=len(network.nodes); a=len(lengths); ns=len(port_count)
    one=sum(count for (u,v),count in arcs.items() if (v,u) not in arcs)
    levels={}
    for rad in (15,20,30,50):
        mapping=clusters(network.nodes,rad)
        k=len(set(mapping))
        levels[rad]=dict(clusters=k,clusters_per_vertex=k/n,vertex_reduction_fraction=1-k/n,vertices_per_cluster=n/k)
    return dict(city=city,graphml_sha256=meta['sha256'],crs_utm=network.projection,road_vertices=n,directed_road_arcs=a,
        one_way_arcs=one,one_way_arc_fraction=one/a,unique_physical_roads=len(network.roads),
        directed_segment_length_m=dict(mean=fmean(lengths),median=median(lengths)),
        spatial_density=dict(hull_area_km2=area,vertices_per_km2=n/area,directed_arcs_per_km2=a/area,
            directed_road_km_per_km2=sum(lengths)/1000/area,physical_centerline_km_per_km2=sum(r.length for r in network.roads)/1000/area,
            sites_per_km2=ns/area),
        sites_at_20m=ns,ports_at_20m=sum(port_count),ports_per_site=dict(mean=fmean(port_count),median=median(port_count),
            p95=float(np.percentile(port_count,95)),max=max(port_count),share_ge2=sum(x>=2 for x in port_count)/ns,
            share_ge4=sum(x>=4 for x in port_count)/ns,frequency=dict(sorted(Counter(port_count).items()))),
        parallel_divided_proxy=dict(global_non_mutual_sites=distinct,global_non_mutual_share=distinct/ns,
            private_non_mutual_sites=private,private_non_mutual_share=private/ns),intersection_consolidation=levels)

if __name__=='__main__':
    source=json.loads((ROOT/'data/cities/manifest.json').read_text())['cities']
    out=[metrics(c,source[c]) for c in ('Winterswijk','Manhattan','Amsterdam','Utrecht','Rotterdam')]
    save(Path('network_morphology.json'),dict(definitions=dict(
        road_arcs='Count original GraphML directed multiedges including loops and parallel edges. A one-way arc has no reverse raw arc between its endpoints.',
        segment_length='Per-arc GraphML length in metres, counting each directed multiedge once.',
        density='Convex hull of UTM road-vertex coordinates, including enclosed water/open space; geographic network extracts, no administrative boundary.',
        ports='All protected full-road sites at footprint radius r=20 m, NumPy linear p95. Each port in a site belongs to a distinct physical segment.',
        global_non_mutual='Primary proxy: fraction of all sites with ports on distinct segments in different strongly connected components of raw P.',
        private_non_mutual='Complementary local proxy: fraction of sites whose ports cannot all reach one another in both directions after excluding ports of other sites. Geometric orientation and median barriers are unclassified.',
        consolidation='Transitive connected components of the undirected UTM road-vertex proximity graph with pair distance <= R. Ratios supplied in both directions and as fractional vertex reduction.'),rows=out))
