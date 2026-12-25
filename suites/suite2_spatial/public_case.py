"""Replay a released spatial plan and optionally solve that case from scratch.

The historical batch and its separate provenance checks remain independent.
This entry point reads only the release and writes its report to stdout.
"""
import argparse
import json
import os
from pathlib import Path

import run_matrix as m
from pack import sig, verify_plan
from pace_opt.abstract_graph import hub_graph
from pace_opt.workloads import costs_for, sample_grid


EXAMPLE = ("Amsterdam", "Prox", "absorb", 20)
CORE = "results/suite1_core/exp1_mincost_v4.json"
SPATIAL = "results/suite2_spatial/"


def released(name):
    """Check the specific input file against the published manifest."""
    path = m.ROOT / name
    lines = (m.ROOT / "SHA256SUMS").read_text().splitlines()
    digest, = [value for value, entry in (line.split(maxsplit=1) for line in lines)
               if entry == name]
    if m.sha(path) != digest:
        raise ValueError(f"Release checksum mismatch: {name}")
    return m.read(path)


def settings(physical, row, reference):
    """Rebuild the OD and cost vectors and check both published baselines."""
    city, regime = row["city"], row["regime"]
    spec = dict(city=city, regime=regime, cost="Hetero", seed=m.pc.SEED, radius=20, queries=25)
    core, = [r for r in released(CORE)["rows"] if spec.items() <= r["spec"].items()]
    qs = sample_grid(physical, regime, 25, m.pc.SEED)
    costs = costs_for(physical, "Hetero", m.pc.SEED)
    assert len(qs) == 25 and len(costs) == reference["sites"]
    assert sum(costs) == reference["all_site_cost"]
    assert m.pc.digest(qs) == core["od_sha256"] == reference["cohort_sha256"]
    assert m.pc.digest(costs) == core["costs_sha256"] == reference["costs_sha256"]
    # pc.road also verifies the actual GraphML bytes against this manifest.
    city_entry = released("data/cities/manifest.json")["cities"][city]
    assert city_entry["sha256"] == core["graphml_sha256"] == reference["graphml_sha256"]
    shape, = [r for r in released(SPATIAL + "pscc_five_cities_v4.json")["rows"]
              if r["city"] == city and r["radius"] == 20]
    assert (len(physical.adj), physical.arcs) == (shape["n"], shape["m"])

    p, q = (core["runs"][key] for key in ("PACE-Opt", "Hub-Opt"))
    assert core["jointly_certified"]
    for run, key in ((p, "zP"), (q, "zQ")):
        assert run["status"] == "optimal"
        assert run["bound"] == run["objective"] == reference[key]
        assert run["physical_replay"]["covered"] == 25
    assert reference["physical_bounds"] == [p["objective"]] * 2
    assert reference["Q_physical_leaks"] == 0 and reference["P_method_status"] == p["status"]
    assert all(reference[k] == v for k, v in row["baseline"].items())
    # Ties can change plan hashes. Attribute the fresh baseline to its actual file.
    base = dict(row["baseline"], baseline_file_sha256=m.sha(m.ROOT / CORE))
    return qs, costs, base


def build(spec):
    city, regime, kind, radius = spec
    matrix = released(SPATIAL + "spatial_matrix_v4.json")
    assert matrix["seed"] == m.pc.SEED == 20261130
    row, = [r for r in matrix["rows"] if sig(r) == spec]
    assert row["r"] == 20 and row["cost"] == "Hetero" and row["queries"] == 25
    assert row["baseline_id"] == f"{city}_{regime}"
    physical, sites = m.pc.physical(city, 20)
    qs, costs, base = settings(physical, row, matrix["baselines"][row["baseline_id"]])
    net = m.pc.road(city)
    mapping = m.pc.clusters(net.nodes, radius) if radius else tuple(range(physical.nroad))
    if kind == "edge":
        coarse, geometry = m.pc.coarse(net, sites, mapping, kind)
    else:
        coarse, geometry = m.sp.construct(net, sites, kind, radius, mapping)
    if kind == "absorb":
        edge, = [r for r in matrix["rows"] if sig(r) == (city, "Esc", "edge", radius)]
        assert (geometry["clusters"], geometry["collapsed_roads"], geometry["absorbed_ports"]) == (
            edge["geometry"]["clusters"], edge["geometry"]["collapsed_roads"], edge["geometry"]["lost_ports"])
    assert geometry == row["geometry"] and [len(coarse.adj), coarse.arcs] == row["shape"]
    return row, (physical, qs, costs, base, coarse, mapping, geometry)


def replay(row, inputs):
    physical, qs, costs, base, coarse, mapping, _ = inputs
    plan = row["selected_sites"]
    for sites in (plan, row["additional_sites"]):
        assert len(sites) == len(set(sites)) and all(0 <= a < len(costs) for a in sites)
    verify_plan(row, settings=(qs, costs, base))
    mapped = [(mapping[s], mapping[t], w) for s, t, w in qs]
    inclusive = m.pc.leaks(coarse, mapped, plan)
    exempt = m.sp.replay_exempt(coarse, mapped, plan)
    assert inclusive == m.independent(coarse, mapped, plan)
    assert exempt == m.independent(coarse, mapped, plan, True)
    assert len(inclusive) == row["inclusive_coarse_uncovered"]
    assert len(exempt) == row["exempt_coarse_uncovered"]
    assert row["endpoint"] == ("exempt" if row["kind"] == "absorb" else "inclusive")
    assert not (exempt if row["kind"] == "absorb" else inclusive)
    report = dict(physical_optimum=base["zP"], submitted_cost=row["solve"]["raw_cost"],
                  physical_leak_od_indices=row["physical_leak_od_indices"],
                  added_cost=row["repair"]["raw_cost"], union_cost=row["union_replay_cost"],
                  union_covered=row["independent_union_covered"], plan_sha256=row["plan_sha256"])
    if sig(row) == EXAMPLE:
        figure = released(SPATIAL + "fig1_amsterdam_v4.json")
        models = figure["main_representations"]
        assert models["cluster-absorb"]["selected_sites"] == plan
        p = models["P"]["selected_sites"]
        assert m.pc.digest(sorted(p)) == models["P"]["plan_sha256"]
        assert sum(costs[a] for a in p) == base["zP"] and not m.independent(physical, qs, p)
        hub_misses = m.independent(hub_graph(physical), qs, p)
        assert hub_misses == figure["real_aggregate_checks"]["augmented_uncovered_od_indices"]
        report["physical_plan_hub_leak_od_indices"] = hub_misses
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--city", choices=m.pc.CITIES, default=EXAMPLE[0])
    parser.add_argument("--regime", choices=("Prox", "Esc"), default=EXAMPLE[1])
    parser.add_argument("--kind", choices=("edge", "absorb", "nearest", "both"), default=EXAMPLE[2])
    parser.add_argument("--radius", type=int, help="Clustering radius in metres, default 20 or 0 for snapping")
    parser.add_argument("--solve", action="store_true", help="Run one new primary solve and conditional repair")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Keep assertions enabled")
    radius = args.radius if args.radius is not None else (0 if args.kind in ("nearest", "both") else 20)
    spec = (args.city, args.regime, args.kind, radius)
    if spec not in m.SPECS:
        parser.error("Use radius 15, 20, 30 or 50 for edge/absorb and 0 for nearest/both")
    if args.solve:
        if not m.native_traversal.available or not m.pulp.PULP_CBC_CMD().available():
            parser.error("Build the native traversal library and provide CBC before solving")
        if any(os.environ.get(name) != "1" for name in m.THREADS):
            parser.error("Set the single-thread environment described in RUNNING.md")
        scratch = Path(os.environ.get("TMPDIR", "")).resolve()
        if not scratch.is_relative_to(m.HERE) or not scratch.is_dir() or not os.access(scratch, os.W_OK):
            parser.error("Set TMPDIR to an existing writable directory inside this suite")
    row, inputs = build(spec)
    report = dict(case=spec, archived_replay=replay(row, inputs))
    if args.solve:
        fresh = m.solve_cell(spec, *inputs)
        assert fresh["solve"]["raw_cost"] is not None
        lo, hi = row["model_optimum_interval"]
        assert fresh["solve"]["raw_cost"] >= lo and fresh["solve"]["lower_bound"] <= hi
        report.update(fresh_cell=fresh, same_plan=fresh["plan_sha256"] == row["plan_sha256"])
    print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
