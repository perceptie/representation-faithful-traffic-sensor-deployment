"""Recompute structural and finite checks and export aggregate Figure 1 evidence."""
import importlib.util
import json
from pathlib import Path
import subprocess
import os
import time

import run_matrix as suite
import networkx as nx
from pace_opt.abstract_graph import hub_graph

D = suite.HERE / "results"


def archive():
    return suite.read(suite.ROOT / "results/production/exp1_mincost.json")["rows"]


def structure():
    spec = importlib.util.spec_from_file_location("frozen_probe_structure", suite.R1/"run_matrix.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # The frozen entry point skips existing output. Redirect its sink to this process.
    module.RESULT = suite.HERE/"tmp"
    rows = []
    def collect(key, computed):
        original = suite.R1/"json"/(key+".json")
        assert computed == suite.read(original)
        assert all(e["extra_vs_restricted_global_pscc"]==0 for e in computed["envelopes"])
        assert sum(e["multiplicity"] for e in computed["envelopes"])==25
        rows.append(dict(**computed,reference_sha256=suite.sha(original)))
    module.save = collect
    for city in suite.pc.CITIES:
        for radius in suite.pc.RADII:
            module.structure(city,radius)
    assert len(rows)==20
    return dict(rows=rows,seed=20261130,reference_cohort="Unif-Unit, 25 OD per city and candidate radius",
                global_R3="Merge all ports of a site only if they belong to a single private SCC.",
                partial_PSCC=("Intersect the SCCs induced by unlabelled vertices plus one site's ports with "
                              "that site's ports. Contract each nonempty intersection. Both comparators "
                              "use the same SCC partition on unlabelled vertices."),
                exactness_domain="All site selections and all surviving ordered vertex pairs; zero-length reachability included.",
                counts="Port counts exclude unlabelled vertices. Arc reductions include loops internal to a quotient block and parallel duplicates.",
                envelope_checks=sum(len(r["envelopes"]) for r in rows),od_envelopes=500,
                extra_classes_vs_restricted_global=0,
                certificate=("For E = Reach(s) intersect CoReach(t), every directed walk between two E vertices "
                             "stays in E. Consequently every private SCC return walk between E ports stays in E. "
                             "Restriction preserves these SCC classes. The program compares the actual partitions."),
                replay="Fresh computation; each of the 20 exported records equals the pinned structural reference.")


def finite():
    from shared_modules.spatial import witness_checks as wc
    binary=suite.HERE/"tmp/finite_audit"
    subprocess.run(["g++","-std=c++17","-O3",str(suite.R2/"finite.cpp"),"-o",str(binary)],check=True)
    fresh=json.loads(subprocess.check_output([str(binary)]))
    frozen=suite.read(suite.R2/"json/finite.json")
    def strip_timing(items):
        return [{k:v for k,v in r.items() if k!="seconds"} for r in items]
    q=fresh["site_respecting_round1_rerun"]
    assert strip_timing(q)==strip_timing(frozen["site_respecting_round1_rerun"])
    assert strip_timing(q)==strip_timing(suite.read(suite.R1/"json/exhaustive.json")["sizes"])
    projection=fresh["residual_projection"]
    assert projection==frozen["residual_projection"]
    assert [r["surviving_pair_plan_tests"] for r in projection]==[4915200,13086228480]
    assert all(r["refinement_iff_exact_discrepancies"]==0 and r["exact_strict_coarsenings"]==0 for r in q)
    assert all(r["survival_projection_violations"]==0 for r in projection)
    cases=dict(fixture=wc.fixture(),minimal_skeleton=wc.minimum_roads(),radius_reversal=wc.radius_reversal(),
               endpoints=wc.endpoint_checks())
    assert cases==suite.read(suite.R2/"json/witness.json")
    return dict(**fresh,**cases,source_sha256={p.name:suite.sha(p) for p in
                     [suite.R1/"exhaustive.cpp",suite.R2/"finite.cpp",suite.R2/"witness_checks.py"]},
                counting="Labeled graph counts recovered by weighting graph-isomorphism orbits.",
                minimality_scope="Four road vertices, one protected OD, simple skeleton, at most three roads, each "
                                 "with a nonempty direction set and two ordered nonempty site footprints. "
                                 "The separate four-road fixture supplies the positive example.",
                pair_plan_tests_total=sum(r["surviving_pair_plan_tests"] for r in projection))


def synthetic():
    def panel(edges, removed, closed, path, extra_edges):
        g=nx.DiGraph()
        g.add_edges_from(edges)
        h=g.copy()
        h.add_edges_from(extra_edges)
        g.remove_nodes_from(removed)
        h.remove_nodes_from(removed)
        assert sorted(nx.descendants(g,"s")|{"s"})==sorted(closed)
        assert "t" not in closed and all(v in closed for u in closed for v in g[u])
        assert path[0]=="s" and path[-1]=="t" and all(h.has_edge(u,v) for u,v in zip(path,path[1:]))
        assert nx.has_path(h,"s","t") and not nx.has_path(g,"s","t")
        return dict(physical_arcs=edges,removed_vertices=removed,physical_reachable_set=closed,
                    added_arcs=extra_edges,augmented_path=path,verified=True)
    phantom=panel([["s","a"],["a","t"],["s","p"],["q","t"]],["a"],["s","p"],
                  ["s","p","h","q","t"],[["p","h"],["h","p"],["q","h"],["h","q"]])
    phantom["site_ports"]={"A":["a"],"B":["p","q"]}
    phantom["display_xy"]={"s":[0,1],"a":[1,2],"t":[3,1],"p":[1,0],"q":[2,0],"h":[1.5,-1]}
    physical_edges=[["s","a"],["a","x"],["s","y"],["x","t"],["x","b"],["b","y"]]
    coarse_edges=[["s","a"],["a","C"],["s","C"],["C","t"]]
    g=nx.DiGraph(physical_edges)
    h=nx.DiGraph(coarse_edges)
    g.remove_node("b")
    h.remove_node("C")
    path=["s","a","x","t"]
    assert all(g.has_edge(u,v) for u,v in zip(path,path[1:]))
    assert nx.has_path(g,"s","t") and not nx.has_path(h,"s","t")
    closure=sorted(nx.descendants(h,"s")|{"s"})
    assert all(v in closure for u in closure for v in h[u]) and "t" not in closure
    absorb=dict(physical_arcs=physical_edges,coarse_arcs=coarse_edges,physical_path=path,
                selected_site="B",site_ports={"A":["a"],"B":["b"]},absorbed_port="b",cluster_members=["x","y"],
                cluster="C",physical_removed=["b"],coarse_removed=["C"],coarse_reachable_set=closure,
                display_xy={"s":[0,1],"a":[1,2],"x":[2,2],"b":[2,1.5],"y":[2,1],"t":[4,2]},verified=True)
    return dict(domain="Constructed finite examples; dimensionless drawing coordinates.",phantom_hub=phantom,
                cluster_absorption=absorb,verification="Independent NetworkX residual reachability and arc-by-arc checks.")


def fig_evidence():
    qs,costs,base=suite.pc.settings("Amsterdam","Prox","Hetero")
    g,_=suite.pc.physical("Amsterdam",20)
    p,plan=suite.solve(g,qs,costs,suite._run_method)
    assert p["optimal"]==base["zP"] and not suite.independent(g,qs,plan)
    hub=hub_graph(g)
    count=suite.pc.leaks(hub,qs,plan)
    assert count==suite.independent(hub,qs,plan) and len(count)>0
    absorb,mapping,_=suite.sp.mapped_graph("Amsterdam","absorb",20)
    mapped=[(mapping[s],mapping[t],w) for s,t,w in qs]
    protected, queries=suite.sp.bypass(absorb,mapped)
    abs_result, abs_plan=suite.solve(protected,queries,costs,suite.plain)
    matrix_row=suite.read(suite.HERE/"cells/Amsterdam_Prox_absorb_20.json")
    assert abs_result["optimal"]==matrix_row["solve"]["optimal"]
    assert suite.pc.digest(sorted(abs_plan))==matrix_row["plan_sha256"]
    leaks=suite.independent(g,qs,abs_plan)
    assert len(leaks)==matrix_row["physical_leaks"] and leaks==suite.pc.leaks(g,qs,abs_plan)
    assert not suite.independent(absorb,mapped,abs_plan,True)
    net=suite.pc.road("Amsterdam")
    edge,_=suite.pc.coarse(net,suite.pc.physical("Amsterdam",20)[1],mapping,"edge")
    assert edge.adj==absorb.adj
    unabsorbed=suite.independent(edge,mapped,abs_plan,True)
    assert set(leaks)<=set(unabsorbed)
    baseline=next(r for r in archive() if (r["spec"]["city"],r["spec"]["regime"],r["spec"]["cost"],
                       r["spec"]["seed"])==("Amsterdam","Prox","Hetero",20261130))
    return dict(physical_optimum=p,plan_sha256=suite.pc.digest(sorted(plan)),physical_uncovered=0,
                matches_frozen_physical_plan_hash=suite.pc.digest(sorted(plan))==
                baseline["runs"]["min_cost"]["PACE-Opt"]["replay"]["plan_sha256"],
                augmented_uncovered=len(count),query_count=len(qs),comparison="identical physical-optimal plan on P and Q",
                absorption_control=dict(identical_adjacency=True,identical_plan_sha256=matrix_row["plan_sha256"],
                        absorb_uncovered=0,physical_uncovered=len(leaks),edge_drop_uncovered=len(unabsorbed),
                        physical_misses_reachable_after_removing_absorbed_labels=len(set(leaks)&set(unabsorbed)),
                        endpoint_convention="both coarse replays exempt the OD endpoints"))


def main():
    load=suite.read(D/"host_load.json")
    assert load.get("completed")==100
    for name, action in (("pscc_five_cities", structure), ("finite_quotient_audit",finite), ("fig1_aggregate_replay",fig_evidence)):
        while True:
            levels=list(os.getloadavg())
            load["samples"].append(dict(utc=suite.now(),load=levels,stage=name,active=0 if levels[0]>90 else 1))
            suite.save(D/"host_load.json",load)
            if levels[0]<=90:
                break
            time.sleep(15)
        obj=action()
        if name=="fig1_aggregate_replay":
            suite.save(suite.HERE/"tmp"/(name+".json"),obj)
        else:
            suite.save(D/(name+".json"),obj)
    load["verification_finished_utc"]=suite.now()
    suite.save(D/"host_load.json",load)


if __name__=="__main__":
    main()

