import hashlib,json,sys
from pathlib import Path
from math import dist
def pairwise(seq): return zip(seq,seq[1:])
def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def verify(D):
    manifests={n:h for h,n in (line.split(maxsplit=1) for line in (D/'SHA256SUMS').read_text().splitlines())}
    files={str(p.relative_to(D)) for p in D.rglob('*') if p.is_file() and p!=D/'SHA256SUMS' and not p.name.startswith('.')}
    assert set(manifests)==files
    for n,h in manifests.items(): assert sha(D/n)==h,n
    matrix=read(D/'spatial_matrix_v4.json')
    figures=read(D/'fig1_amsterdam_v4.json')
    keys=lambda r:tuple(r[k] for k in ('city','regime','kind','R'))
    rows=matrix['rows'];assert len(rows)==len({keys(r) for r in rows})==100
    assert {keys(r) for r in rows}=={(c,w,k,rr) for c in ('Amsterdam','Rotterdam','Winterswijk','Manhattan','Utrecht') for w in ('Esc','Prox') for k in ('edge','absorb','nearest','both') for rr in ((15,20,30,50) if k in ('edge','absorb') else (0,))}
    for r in rows:
        assert r['independent_union_covered']==25 and not r['independent_union_leak_od_indices']
        assert r['physical_leaks']==len(r['physical_leak_od_indices'])
        assert r['repair']['status']=='optimal' and r['net_cost']==r['solve']['raw_cost']+r['minimum_repair']
        assert r['model_optimum_interval'][0]<=r['model_optimum_interval'][1]<=r['solve']['raw_cost']
        assert not set(r['selected_sites'])&set(r['additional_sites'])
        assert hashlib.sha256(json.dumps(r['selected_sites'],separators=(',',':')).encode()).hexdigest()==r['plan_sha256']
    counts=matrix['counts']['all']
    assert counts['checked_union_ods']==2500 and counts['union_replay_discrepancies']==0
    assert {k for k in figures['main_representations']}=={'Q','P','Pi_PSCC','edge-drop','snap-nearest','cluster-absorb'}
    assert figures['real_aggregate_checks']['augmented_uncovered']==18
    assert figures['real_aggregate_checks']['absorption_control']['physical_misses_reachable_after_removing_absorbed_labels']==5
    for key in ('divided_arterial_witness','cluster_absorption_witness','same_OD_hub_control'):
        w=figures[key]; geo=w['geometry'];arcs={(a['u'],a['v']):a for a in geo['physical_arcs']}
        nodes={v['vertex']:v for v in geo['road_vertices_and_ports']}
        for (u,v),a in arcs.items():
            coords=a['geometry_xy_m'];assert coords[0]==nodes[u]['xy_m'] and coords[-1]==nodes[v]['xy_m']
        if key!='cluster_absorption_witness':
            walk=w['augmented_path']
            model_only=set(map(tuple,w['added_model_only_arcs']))
            assert walk[0]==w['od']['s'] and walk[-1]==w['od']['t']
            assert all(e in arcs or e in model_only for e in pairwise(walk)) and all(e not in arcs for e in model_only)
            assert set(w['physical_prefix'])<=set(w['physical_reachable_set']) and w['od']['t'] not in w['physical_reachable_set']
            assert (w['in_port'],w['out_port']) not in arcs and abs(dist(nodes[w['in_port']]['xy_m'],nodes[w['out_port']]['xy_m'])-w['port_gap_m'])<2e-6
            assert w['site'] not in w['selected_P_sites']
        else:
            route=w['physical_walk']
            assert route[0]==w['od']['s'] and route[-1]==w['od']['t'] and all(e in arcs for e in pairwise(route))
            assert w['cluster'] in w['projected_walk'] and w['mapped_endpoints'][1] not in w['full_coarse_reachable_set']
            assert not set(route)&set(w['absorbed_selected_ports']) and w['selected_site_on_cluster'] in w['selected_absorb_sites']
    assert figures['same_OD_hub_control']['od']==figures['cluster_absorption_witness']['od']
    assert figures['divided_arterial_witness']['heading_difference_degrees']>175
    ps=read(D/'pscc_five_cities_v4.json');f=read(D/'finite_quotient_audit_v4.json')
    assert len(ps['rows'])==20 and ps['envelope_checks']==36 and ps['od_envelopes']==500
    assert f['c11_matches_fresh_reference'] and f['pair_plan_tests_total']==13091143680
    print(f"{len(manifests)} files verified; matrix {len(rows)}/100; all 2,500 final plan-OD checks and exported witness paths passed.")
if __name__=='__main__':verify(Path(sys.argv[1]))
