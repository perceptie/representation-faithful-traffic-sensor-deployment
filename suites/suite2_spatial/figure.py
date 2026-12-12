from collections import defaultdict
from itertools import pairwise
from math import acos,degrees,dist
import geometry as z, cluster as cl, checks
import run_matrix as m

def make():
    from shared_modules.spatial import witness_checks as wc
    d=z.load()
    g,cohort,net,qs,costs,pplan,ar,blocked,h,hblocked,ports,osm,attr=d
    cands=z.candidates(d)
    records,absorb,mapping,leaks,stripped=cl.construct(d)
    edges={}
    chains=defaultdict(list)
    for v,r in ports.items(): chains[r['road']].append((r['offset'],v))
    for rid,r in enumerate(net.roads):
        chain=[(0,r.u),*sorted(chains[rid]),(r.length,r.v)]
        for (a,u),(b,v) in pairwise(chain):
            if u==v: continue
            if 1 in r.directions:edges[u,v]=rid
            if -1 in r.directions:edges[v,u]=rid
    assert set(edges)==set(g.edges())

    def vertex_xy(v):return net.nodes[v] if v<g.nroad else ports[v]['xy']
    def site(a,xy):
        return dict(id=a,host_road=cohort.sites[a].host,center_xy_m=xy(net.roads[cohort.sites[a].host].midpoint()),footprint_radius_m=20,
            ports=[dict(vertex=v,road=ports[v]['road'],offset_m=ports[v]['offset'],xy_m=xy(ports[v]['xy'])) for v in g.site_ports[a]])
    def local(center,routes,sites,nodes):
        xy=lambda pt:[round(pt[0]-center[0],6),round(pt[1]-center[1],6)]
        radius=60
        def near(a,b):
            dx,dy=b[0]-a[0],b[1]-a[1]
            f=max(0,min(1,((center[0]-a[0])*dx+(center[1]-a[1])*dy)/(dx*dx+dy*dy))) if dx or dy else 0
            return dist(center,(a[0]+f*dx,a[1]+f*dy))<=radius
        local_roads={i for i,r in enumerate(net.roads) if any(near(a,b) for a,b in pairwise(r.coords))}
        used=set(local_roads)
        for seq in routes: used.update(edges[u,v] for u,v in pairwise(seq))
        used.update(ports[v]['road'] for a in sites for v in g.site_ports[a])
        used.update(i for i,r in enumerate(net.roads) if r.u in nodes and r.v in nodes)
        vertices=set(nodes)
        arcs=[]; exported_roads=[]
        for rid in sorted(used):
            rd=net.roads[rid]
            chain=[(0,rd.u),*sorted(chains[rid]),(rd.length,rd.v)]
            vertices.update(v for _,v in chain)
            exported_roads.append(dict(road_id=rid,stored_start=rd.u,stored_end=rd.v,directions=sorted(rd.directions),
                length_m=rd.length,polyline_xy_m=[xy(p) for p in rd.coords],source_graphml_arcs=attr[rid],
                ordered_offsets_m=[a for a,_ in chain],ordered_vertices=[v for _,v in chain]))
            for (a,u),(b,v) in pairwise(chain):
                if u==v: continue
                line=[xy(vertex_xy(u)),*(xy(pt) for off,pt in zip(rd.cumulative,rd.coords) if a<off<b),xy(vertex_xy(v))]
                if 1 in rd.directions:arcs.append(dict(u=u,v=v,road_id=rid,geometry_xy_m=line))
                if -1 in rd.directions:arcs.append(dict(u=v,v=u,road_id=rid,geometry_xy_m=line[::-1]))
        assert all(v in g.adj[u] for a in arcs for u,v in [(a['u'],a['v'])])
        return dict(crs=net.projection,local_origin_utm_m=list(center),coordinate_order=['easting','northing'],xy_unit='m',
            detail_view_bbox_local_m=[-60,-60,60,60],context_road_ids=sorted(local_roads),
            geometry_extent='Local context plus complete roads carrying the witness paths, its highlighted site footprints and internal cluster roads.',
            road_vertices_and_ports=[dict(vertex=v,xy_m=xy(vertex_xy(v)),**(dict(type='road_vertex',graphml_node_id=osm[v]) if v<g.nroad else dict(type='port',site=ports[v]['site'],road_id=ports[v]['road'],offset_m=ports[v]['offset']))) for v in sorted(vertices)],
            roads=exported_roads,physical_arcs=arcs,highlight_sites=[site(a,xy) for a in sorted(sites)])
    def od(i):
        s,t,w=qs[i]
        return dict(index_zero_based=i,number_one_based=i+1,s=s,t=t,weight=w,source_graphml_node=osm[s],target_graphml_node=osm[t])
    def hub_witness(c):
        score,i,a,u,v,aa,bb,dot,gap=c
        s,t,_=qs[i]
        forward=z.bfs(g.adj,s,blocked);rev=z.bfs(g.rev,t,blocked)
        assert t not in forward and u in forward and v in rev and v not in forward and u not in rev
        assert not any(w not in blocked and w not in forward for x in forward for w in g.adj[x])
        assert a not in pplan
        head=z.path(forward,u);tail=z.path(rev,v)[::-1]
        augmented=head+[len(g.adj)+a]+tail
        assert all(y in h.adj[x] for x,y in pairwise(augmented)) and not set(augmented)&hblocked
        assert (u,v) not in edges and (v,u) not in edges
        center=net.roads[cohort.sites[a].host].midpoint()
        return dict(od=od(i),site=a,selected_on_P=False,in_port=u,out_port=v,added_hub_vertex=len(g.adj)+a,
            physical_reachable_set=sorted(forward),selected_P_sites=pplan,
            physical_prefix=head,physical_suffix=tail,augmented_path=augmented,
            added_model_only_arcs=[[u,len(g.adj)+a],[len(g.adj)+a,v]],
            site_center_semantics='Midpoint of frozen candidate host road. The hub is an abstract vertex drawn at that midpoint.',
            road_names=[aa.get('name'),bb.get('name')],road_refs=[aa.get('ref'),bb.get('ref')],
            port_gap_m=gap,heading_difference_degrees=degrees(acos(max(-1,min(1,dot)))),
            shared_physical_road_endpoints=sorted({net.roads[ports[u]['road']].u,net.roads[ports[u]['road']].v}&{net.roads[ports[v]['road']].u,net.roads[ports[v]['road']].v}),
            no_direct_physical_port_transfer=True,physical_OD_reachable=False,with_only_this_hub_reachable=True,
            geometry=local(center,[head,tail],{a},set()))
    primary=hub_witness(cands[0])
    # A second measured OD supplies both mechanisms in one cohort member.
    # Its roads approach a roundabout, so the straight divided-arterial inset uses the first witness.
    shared=next(r for r in records if r['od']==11)
    common_hub=hub_witness(next(c for c in cands if c[1]==shared['od']))
    i,c=shared['od'],shared['cluster']
    member=set(shared['member_nodes'])
    center=tuple(sum(net.nodes[v][axis] for v in member)/len(member) for axis in (0,1))
    aplan=ar['selected_sites']
    selected_labels=set(absorb.labels[c])&set(aplan)
    assert len(selected_labels)==1
    a,=selected_labels
    assert all(ports[v]['site']==a for v in shared['absorbed_selected_ports'])
    full={v for j in aplan for v in absorb.site_ports[j]}
    s,t,_=qs[i]
    disabled=full-{mapping[s],mapping[t]}
    reachable=z.bfs(absorb.adj,mapping[s],disabled)
    assert mapping[t] not in reachable and not set(shared['physical_walk']) & {v for j in aplan for v in g.site_ports[j]}
    assert all(y in absorb.adj[x] for x,y in pairwise(shared['projected_walk']))
    actual=[v for v in shared['physical_walk'] if mapping[v]==c]
    assert not set(actual)&set(shared['absorbed_selected_ports'])
    w={**shared,'od':od(i)}
    w.update(selected_absorb_sites=aplan,selected_site_on_cluster=a,walk_members_in_cluster=actual,
        mapped_endpoints=[mapping[s],mapping[t]],full_coarse_reachable_set=sorted(reachable),
        cluster_members_graphml_ids=[osm[v] for v in sorted(member)],absorbed_selected_ports_on_this_cluster=shared['absorbed_selected_ports'],
        internal_roads=[rid for rid,r in enumerate(net.roads) if r.u in member and r.v in member],
        physical_reachable=True,absorb_reachable=False,only_one_cluster_label_removed_reachable=True,
        geometry=local(center,[shared['physical_walk']],{a},member),
        coordinate_origin_definition='Arithmetic mean of the physical road vertices in this 20 m single-linkage cluster.')
    by={}
    for kind,key in [('edge','edge-drop'),('absorb','cluster-absorb'),('nearest','snap-nearest'),('both','snap-both')]:
        rr=m.read(m.HERE/'cells'/f'Amsterdam_Prox_{kind}_{20 if kind in ("edge","absorb") else 0}.json')
        by[key]=dict(model_optimum=rr['solve']['optimal'],raw_cost=rr['solve']['raw_cost'],physical_leaks=rr['physical_leaks'],
            minimum_repair=rr['repair']['optimal'],net_cost=rr['union_replay_cost'],selected_sites=rr['selected_sites'],
            additional_sites=rr['additional_sites'],plan_sha256=rr['plan_sha256'],model_radius_m=rr['R'],
            physical_leak_od_indices=rr['physical_leak_od_indices'],physical_union_covered=rr['independent_union_covered'])
    pq=m.read(m.HERE/'tmp/figure_pq.json')
    main=pq|{k:v for k,v in by.items() if k!='snap-both'}
    prior=m.read(m.HERE/'references/fig1_v3_case_data.json')
    for k,v in (main|{'snap-both':by['snap-both']}).items():
        old=prior['additional_snap_both_control'] if k=='snap-both' else prior['main_representations'][k]
        assert all(v[j]==old[j] for j in ('model_optimum','physical_leaks','minimum_repair','net_cost'))
    od_indices=m.independent(h,qs,pplan)
    assert len(od_indices)==18 and len(leaks)==len(records)==5 and {r['od'] for r in records}==set(leaks)
    agg=dict(physical_uncovered=0,augmented_uncovered=len(od_indices),query_count=25,augmented_uncovered_od_indices=od_indices,
        physical_plan_sha256=m.pc.digest(sorted(pplan)),matches_frozen_physical_plan_hash=m.pc.digest(sorted(pplan))==prior['real_aggregate_checks']['plan_sha256'],
        absorption_control=dict(identical_adjacency=True,absorb_uncovered=0,physical_uncovered=5,
            physical_leak_od_indices=leaks,edge_drop_uncovered=len(stripped),uncovered_after_removing_all_absorbed_labels=stripped,
            physical_misses_reachable_after_removing_absorbed_labels=len(set(leaks)&set(stripped)),
            single_cluster_relief_per_physical_leak=[dict(od_index=r['od'],cluster=r['cluster'],selected_sites=sorted({ports[v]['site'] for v in r['absorbed_selected_ports']})) for r in records],
            endpoint_convention='Exempt the two coarse OD endpoints on both replays.'))
    schemes=checks.synthetic()
    schemes['four_road_minimality_fixture']=dict(road_vertex_xy=[[0,0],[10,0],[10,1],[20,0]],directed_roads=[[0,1],[0,2],[1,3],[1,2]],sites={'A':'midpoint of road 0','B':'midpoint of road 3'},od=[0,3],cluster_radius=1,plan_table=wc.fixture())
    return dict(city='Amsterdam',regime='Prox-Hetero',seed=m.pc.SEED,queries=25,footprint_radius_m=20,coarsening_radius_m=20,
        graphml_sha256=prior['graphml_sha256'],query_sha256=ar['baseline']['cohort_sha256'],costs_sha256=ar['baseline']['costs_sha256'],
        main_representations=main,additional_snap_both_control=by['snap-both'],real_aggregate_checks=agg,schematic_examples=schemes,
        divided_arterial_witness=primary,cluster_absorption_witness=w,same_OD_hub_control=common_hub,
        witness_scope='Sampled OD numbers are one-based in narrative and zero-based in index fields. Real GraphML ways and metric coordinates are used for all three real records. The sites, selections and hub arcs belong to the experiment. The separated ways and absent physical lateral arc support a modeled median crossing; median construction and material were not surveyed.',
        source_attribution='OpenStreetMap contributors, frozen Amsterdam GraphML; street attributes are retained as supplied in each directed record.')
if __name__=='__main__':m.save(m.HERE/'results/fig1_amsterdam_v4.json',make())
