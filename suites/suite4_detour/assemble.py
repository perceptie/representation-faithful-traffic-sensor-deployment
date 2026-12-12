"""Assemble local Suite 4 records and check unrestricted costs against published peers."""
from fractions import Fraction
import hashlib
import itertools
import json
from pathlib import Path

import numpy as np
import pulp

from inputs import BASE, CITIES, SEED, SPATIAL_CASES, SPATIAL_MATRIX, WORK, spatial_row, write
from certify import read
from run import THETAS, KINDS, key


def effective(city, work, kind, theta):
    name = key(city, work, kind, theta) + ".json"
    updated = WORK / "certified" / name
    cell = read(updated if updated.exists() else WORK / "cells" / name)
    workload = work + ("-Unit" if kind in ("k2", "p95") else "-Hetero")
    threshold = "inf" if theta is None else f"{theta/100:.2f}"
    assert (cell["city"], cell["workload"], cell["representation"], cell["theta"]) == (
        city, workload, kind, threshold), name
    assert (cell["seed"], cell["radius_m"], cell["queries"]) == (SEED, 20, 25)
    return cell


def check_infinite(core):
    raw = (BASE / "results/suite1_core/exp1_mincost_v4.json").read_bytes()
    rows = json.loads(raw)["rows"]
    source_hash = hashlib.sha256(raw).hexdigest()
    checks = []
    for city, work in itertools.product(CITIES, ("Prox", "Esc")):
        spec = dict(city=city, regime=work, cost="Hetero", seed=SEED, radius=20, queries=25)
        full, = (r for r in rows if all(r["spec"][k] == v for k, v in spec.items()))
        for kind in KINDS:
            cell = core[city, work, None, kind]
            # Physical and hub costs are stored together in the 20 m edge baseline.
            peer, matrix_hash = spatial_row(city, work, kind if kind in SPATIAL_CASES else "edge")
            assert cell["OD_sha256"] == peer["baseline"]["cohort_sha256"] == full["od_sha256"]
            assert cell["costs_sha256"] == peer["baseline"]["costs_sha256"] == full["costs_sha256"]
            assert cell["graphml_sha256"] == full["graphml_sha256"]
            z = cell["solve"]["optimal"]
            other = peer["baseline"]["z" + kind] if kind in ("P", "Q") else peer["solve"]["optimal"]
            assert other is not None and z == other, (city, work, kind, z, other)
            entry = dict(city=city, workload=work, representation=kind, suite4=z, suite2=other,
                         od_and_cost_sha256_equal=True, suite2_matrix_sha256=matrix_hash)
            if kind in ("P", "Q"):
                run = full["runs"]["PACE-Opt" if kind == "P" else "Hub-Opt"]
                entry.update(suite1_status=run["status"], suite1=run["objective"],
                             suite1_bound=run["bound"], suite1_matrix_sha256=source_hash)
                if run["status"] == "optimal":
                    assert z == run["objective"] == run["bound"]
                else:
                    assert (run["bound"] or 0) <= z <= (run["objective"] or float("inf"))
            checks.append(entry)
    return checks


def aggregate():
    core={(c,w,t,k):effective(c,w,k,t) for c,w,t,k in itertools.product(CITIES,("Prox","Esc"),THETAS,KINDS)}
    rel={(c,t,k):effective(c,"Esc",k,t) for c,t,k in itertools.product(CITIES,(115,130,150,None),("k2","p95"))}
    assert len(core)==250 and len(rel)==40
    for cell in core.values():
        r=cell["solve"];assert r["status"]=="optimal" and r["optimal"]==r["objective"]==r["lower_bound"],(cell["city"],cell["theta"],cell["representation"],r)
        assert cell["independent_model_replay_leaks"]==0
        if cell["representation"] in SPATIAL_CASES:
            rr=cell["repair"]
            assert rr["status"]=="optimal" and rr["optimal"]==rr["lower_bound"]==rr["objective"]
            assert cell["repaired_physical_leaks"]==0 and cell["net_cost"]==r["optimal"]+rr["optimal"]
    assert all(cell["solve"]["status"]=="optimal" and cell["audit"]["port_leaks"]==0 for cell in rel.values())
    for c,w in itertools.product(CITIES,("Prox","Esc")):
        for k in KINDS:
            vals=[core[c,w,t,k]["solve"]["optimal"] for t in THETAS]
            assert vals==sorted(vals)
        for t in THETAS:
            p=core[c,w,t,"P"]["solve"]["optimal"]
            assert p<=core[c,w,t,"Q"]["solve"]["optimal"]
            assert all(core[c,w,t,k]["net_cost"]>=p for k in SPATIAL_CASES)
    checks=check_infinite(core)
    stats=[];opts=lambda c,w,t,k:core[c,w,t,k]["solve"]["optimal"]
    for t in THETAS:
        grid=list(itertools.product(CITIES,("Prox","Esc")))
        ratios=[Fraction(opts(c,w,t,"Q"),opts(c,w,t,"P")) for c,w in grid]
        q=sum(qq>1 for qq in ratios)
        both=sum(opts(c,w,t,"absorb")>opts(c,w,t,"P") and core[c,w,t,"absorb"]["physical_leaks"]>0 for c,w in grid)
        snap_economy=sum(opts(c,w,t,"snap")<opts(c,w,t,"P") for c,w in grid)
        snap_cost=sum(core[c,w,t,"snap"]["net_cost"]>opts(c,w,t,"P") for c,w in grid)
        snap_false=sum(opts(c,w,t,"snap")<opts(c,w,t,"P") and core[c,w,t,"snap"]["physical_leaks"]>0 and core[c,w,t,"snap"]["net_cost"]>opts(c,w,t,"P") for c,w in grid)
        stats.append(dict(theta=core[CITIES[0],"Prox",t,"P"]["theta"],instances=10,positive_hub_gap=q,max_hub_ratio=str(max(ratios)),
                         cluster_positive_cost_and_leaks=both,snap_lower_raw_cost=snap_economy,snap_higher_repaired_cost=snap_cost,
                         snap_lower_raw_and_leaks_and_higher_repaired=snap_false,edge_physical_OD_leaks=sum(core[c,w,t,"edge"]["physical_leaks"] for c,w in grid)))
    meta=dict(seed=20261130,site_radius_m=20,OD_count=25,solve_cap_s=180,cbc_threads=1,
              units="UTM metres; edge lengths are round(1000 * subsegment metres), integer millimetres; floor(theta_numerator * baseline_mm / 100).",
              representations=dict(P="physical",Q="physical graph plus a zero-mm bidirectional star per site",edge="edge-drop 20 m",absorb="cluster-absorb 20 m, each OD exempts its own endpoints",snap="snap-nearest 0 m, endpoints included"),
              tie_handling="One certified optimum per instance; its leak count and repair can vary across cost ties.",
              geometry={c:read(WORK/"cache"/(c+".json")) for c in CITIES})
    repairs = [r for r in core.values() if r["representation"] in SPATIAL_CASES]
    assert len(repairs) == 150
    counts = dict(optimal_cells=len(core), exact_physical_repairs=len(repairs),
                  independent_model_replay_discrepancies=sum(r["independent_model_replay_leaks"] for r in core.values()),
                  independent_repair_union_discrepancies=sum(r["repaired_physical_leaks"] for r in repairs))
    matrix = dict(metadata=meta,counts=counts,by_theta=stats,rows=list(core.values()))
    reliability = dict(seed=SEED,radius_m=20,regime="Esc-Unit",rows=list(rel.values()),row_count=len(rel),
          target_definitions=dict(k2="at least two reads, unit score",p95="per-site miss probabilities 7/20, 1/5, 1/10, scores 3, 5, 7; required additive score >=9, crosschecked per OD with exact rational escape <=1/20"),
          method="Integer-mm Dijkstra indexed by (vertex, accumulated integer score below threshold), pruned by reverse lower distance. Independent event-to-event shortest lengths preserve paths for exact distinct-site and rational-product replay. The reported rational probabilities for k2 use the same synthetic probabilities as p95.")
    finite=read(WORK/"cache/finite.json")
    finite.update(unrestricted_checks=checks,unrestricted_cost_discrepancies=sum(r["suite4"] != r["suite2"] for r in checks),
                  suite1_certified_cost_comparisons=sum(r.get("suite1_status")=="optimal" for r in checks),
                  suite2_cost_comparisons=len(checks))
    return matrix, reliability, finite


def host_record(rows):
    # Preserve the new run's timing and worker counts without publishing machine names.
    modes = ["all"] if (WORK / "host_all.json").exists() else ["core", "rel"]
    if modes == ["all"] and any((WORK / f"host_{k}.json").exists() for k in ("core", "rel")):
        raise ValueError("Mixed run logs. Assemble a single run in a clean working directory.")
    logs = {}
    for mode in modes:
        log = read(WORK / f"host_{mode}.json")
        assert "finish_utc" in log
        log.pop("host", None)
        logs["reliability" if mode == "rel" else mode] = log
    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()
    dependencies = [*BASE.glob("pace_opt/*.py"), BASE / "pilot_full_cities.py",
                    BASE / "pilot_five_cities.py", BASE / "production_evidence.py",
                    BASE / "shared_modules/quotient/probe_common.py",
                    BASE / "shared_modules/spatial/spectrum.py",
                    BASE / "shared_modules/spatial/fast_master.py",
                    BASE / "suites/suite3_reliability/city_screen.json", SPATIAL_MATRIX,
                    BASE / "results/suite1_core/exp1_mincost_v4.json"]
    if (BASE / "pace_opt/_traverse.so").is_file():
        dependencies.append(BASE / "pace_opt/_traverse.so")
    return dict(**logs, numpy=np.__version__, cbc_binary_sha256=sha(Path(pulp.PULP_CBC_CMD().path)),
                native_dijkstra_sha256=sha(WORK / "lengths.so"),
                base_dependency_sha256={p.relative_to(BASE).as_posix(): sha(p) for p in dependencies},
                source_sha256={p.name: sha(p) for p in WORK.iterdir() if p.suffix in (".py", ".c")},
                supplementary_certificates=[
                    dict(city=r["city"], workload=r["workload"], theta=r["theta"],
                         representation=r["representation"], primary=r["first_pass"], final=r["solve"])
                    for r in rows if "first_pass" in r])


def main():
    matrix, reliability, finite = aggregate()
    host = host_record(matrix["rows"])
    write(WORK / "detour_matrix_v4.json", matrix)
    write(WORK / "detour_reliability_v4.json", reliability)
    write(WORK / "finite_detour_audit_v4.json", finite)
    write(WORK / "host_load.json", host)
    lines = ["# Detour audit", "",
             "Each row compares ten city and workload combinations. Counts refer to the returned plans.", "",
             "| Detour factor | Higher hub cost | Higher absorption cost with leaks | Snapping losses after repair |",
             "| --- | --- | --- | --- |"]
    for r in matrix["by_theta"]:
        lines.append(f"| {r['theta']} | {r['positive_hub_gap']} | {r['cluster_positive_cost_and_leaks']} | "
                     f"{r['snap_lower_raw_and_leaks_and_higher_repaired']} |")
    (WORK / "summary_suite4_detour.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
