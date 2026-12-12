"""Replay two optimal Amsterdam site lists at the same quoted price.

Run python3 verification/check_amsterdam_tie.py from the release with PROJ
and the Python dependencies installed. The two initial bounds come from the matrices. A small independent search
proves both minimum repair bills. No solver, native build or cache is needed.
"""
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pace_opt.workloads import costs_for, sample_grid
from shared_modules.quotient.probe_common import clusters, physical, road
from shared_modules.spatial.spectrum import construct
from suites.suite4_detour.inputs import weighted

# Suite 2 supplies both lists directly. Suite 4 recorded hashes, not the IDs.
# These two lists were recovered by rerunning only the Suite 4 job
# run.chain(("Amsterdam", "Prox", "absorb")) in its original order, keeping
# the preceding four finite-cap warm starts. They are witnesses for the
# unrestricted row. The archived matrix hashes take precedence over these
# constants and over any different optimal list obtained in a future solve.
S4_PLAN = (
    18, 136, 193, 323, 372, 449, 451, 502, 567, 615, 685, 705, 1115,
    1145, 1160, 1270, 1279, 1433, 1451, 1746, 1768, 1817, 2302, 2458,
    2511, 2559, 2862, 2958, 3390, 3572, 3603, 3715, 3759, 3908, 3936,
    4310, 4923, 4950,
)
S4_ADDITIONS = (288, 620, 2924, 2957, 3581, 4500)


def digest(values):
    encoded = json.dumps(values, sort_keys=True, separators=(",", ":")).encode()
    return sha256(encoded).hexdigest()


def read_matrix(filename):
    raw = (ROOT / filename).read_bytes()
    lines = (ROOT / "SHA256SUMS").read_text().splitlines()
    expected, = (value for value, name in (line.split(maxsplit=1) for line in lines)
                 if name == filename)
    assert sha256(raw).hexdigest() == expected, filename
    return json.loads(raw)


def escaped(graph, queries, sites, *, exempt=False):
    """List zero-based OD indices with a surviving directed walk."""
    blocked = {v for a in sites for v in graph.site_ports[a]}
    leaks = []
    for index, (s, t, _) in enumerate(queries):
        closed = blocked - {s, t} if exempt else blocked
        if s in closed or t in closed:
            continue
        pending = [s]
        seen = {s}
        while pending and t not in seen:
            for v in graph.adj[pending.pop()]:
                if v not in closed and v not in seen:
                    seen.add(v)
                    pending.append(v)
        if t in seen:
            leaks.append(index)
    return leaks


def prove_repair(graph, queries, selected, costs, addition_cost):
    """Rule out every cheaper extension by branching on uncovered routes."""
    assert all(c > 0 and int(c) == c for c in costs)
    blocked = {v for a in selected for v in graph.site_ports[a]}
    cuts = []

    def possible(taken, money):
        # A previously found path still witnesses failure whenever none
        # of its owners was bought. Branch without repeating graph search.
        for support in cuts:
            if support.isdisjoint(taken):
                return any(possible(taken | {a}, money - costs[a])
                           for a in sorted(support) if costs[a] <= money)
        closed = blocked | {v for a in taken for v in graph.site_ports[a]}
        for s, t, _ in queries:
            if s in closed or t in closed:
                continue
            parent = {s: None}
            frontier = [s]
            for u in frontier:
                if u == t:
                    break
                for v in graph.adj[u]:
                    if v not in closed and v not in parent:
                        parent[v] = u
                        frontier.append(v)
            if t not in parent:
                continue
            # Every feasible extension must buy an owner on this path.
            choices = set()
            u = t
            while u is not None:
                choices.update(graph.labels[u])
                u = parent[u]
            cuts.append(choices)
            return any(possible(taken | {a}, money - costs[a])
                       for a in sorted(choices) if costs[a] <= money)
        return True

    assert not possible(set(), addition_cost - 1)
    print(f"    No repair costs at most {addition_cost - 1} ({len(cuts)} path constraints).")


def main():
    if not __debug__:
        raise SystemExit("Run without -O so that all checks execute.")
    spatial = read_matrix("results/suite2_spatial/spatial_matrix_v4.json")
    detour = read_matrix("results/suite4_detour/detour_matrix_v4.json")
    city = "Amsterdam"
    s2, = (r for r in spatial["rows"] if (r["city"], r["regime"], r["kind"], r["R"])
           == (city, "Prox", "absorb", 20))
    s4, = (r for r in detour["rows"] if (r["city"], r["workload"], r["representation"],
           r["theta"]) == (city, "Prox-Hetero", "absorb", "inf"))
    assert s2["baseline_id"] == "Amsterdam_Prox"
    base = spatial["baselines"][s2["baseline_id"]]
    assert all(base[k] == v for k, v in s2["baseline"].items())
    assert s2["endpoint"] == "exempt" and s2["cost"] == "Hetero"
    assert spatial["seed"] == s4["seed"] == 20261130
    assert s2["r"] == s4["radius_m"] == 20
    assert s2["queries"] == s4["queries"] == 25 and s4["limits_mm"] == [None] * 25

    net = road(city)
    physical_graph, sites = physical(city, 20)
    od = sample_grid(physical_graph, "Prox", 25, spatial["seed"])
    costs = costs_for(physical_graph, "Hetero", spatial["seed"])
    entry = json.loads((ROOT / "data/cities/manifest.json").read_bytes())["cities"][city]
    fingerprint = sha256((ROOT / "data/cities" / entry["filename"]).read_bytes()).hexdigest()
    assert fingerprint == entry["sha256"] == base["graphml_sha256"] == s4["graphml_sha256"]
    assert digest(od) == base["cohort_sha256"] == s4["OD_sha256"]
    assert digest(costs) == base["costs_sha256"] == s4["costs_sha256"]
    assert len(costs) == base["sites"] and sum(costs) == base["all_site_cost"]

    mapping = clusters(net.nodes, 20)
    coarse, geometry = construct(net, sites, "absorb", 20, mapping)
    assert geometry == s2["geometry"] and [len(coarse.adj), coarse.arcs] == s2["shape"]
    mapped = [(mapping[s], mapping[t], w) for s, t, w in od]
    # Unrestricted reachability ignores lengths. Verify that the distance
    # builder produces exactly the same directed neighbors and site owners.
    for kind, graph, nodes in (("P", physical_graph, tuple(range(physical_graph.nroad))),
                               ("absorb", coarse, mapping)):
        adj, groups, _ = weighted(net, sites, nodes, kind)
        assert tuple(tuple(v for v, _ in edges) for edges in adj) == graph.adj
        assert tuple(groups) == graph.site_ports

    assert s2["primary_plan_sha256"] == s2["plan_sha256"] != s4["plan_sha256"]
    assert s2["model_optimum"] == s4["solve"]["optimal"] == 54
    assert s2["minimum_repair"] == 5 and s4["repair"]["optimal"] == 8
    print("Amsterdam Prox, 20 m absorption, unrestricted travel, 25 OD pairs")
    for suite, row, selected, extra, field in (
        ("S2", s2, s2["selected_sites"], s2["additional_sites"], "raw_cost"),
        ("S4", s4, S4_PLAN, S4_ADDITIONS, "objective"),
    ):
        assert len(selected) == s4["plan_size"] == 38
        assert set(selected).isdisjoint(extra)
        for ids, name, stage in ((selected, "plan_sha256", "solve"),
                                 (extra, "repair_sha256", "repair")):
            assert list(ids) == sorted(set(ids)) and all(0 <= i < len(costs) for i in ids)
            assert digest(ids) == row[name], (suite, name)
            record = row[stage]
            assert record["status"] == "optimal"
            assert sum(costs[i] for i in ids) == record[field] == record["lower_bound"] == record["optimal"]
        assert not escaped(coarse, mapped, selected, exempt=True)
        leaks = escaped(physical_graph, od, selected)
        assert len(leaks) == row["physical_leaks"]
        combined = set(selected) | set(extra)
        remaining = escaped(physical_graph, od, combined)
        assert not remaining
        total = sum(costs[i] for i in combined)
        assert total == row["net_cost"] == row["solve"][field] + row["repair"][field]
        if suite == "S2":
            assert s2["exempt_coarse_uncovered"] == 0
            assert leaks == s2["physical_leak_od_indices"]
            assert remaining == s2["independent_union_leak_od_indices"]
            assert len(od) == s2["independent_union_covered"] == 25
            assert total == s2["union_replay_cost"]
        else:
            assert s4["independent_model_replay_leaks"] == s4["repaired_physical_leaks"] == 0
        print(f"{suite}  {len(selected)} sites cost {row['solve'][field]}, "
              f"{len(leaks)} missed OD pairs (zero-based {leaks})")
        print(f"    Add {len(extra)} sites for {row['repair'][field]}, "
              f"total {total}, physical coverage {len(od) - len(remaining)}/{len(od)}")
        prove_repair(physical_graph, [od[i] for i in leaks], selected, costs, row["repair"][field])
    print("Both initial plans cover the coarse graph. All four site-list hashes match.")
    print("Initial bounds checked against published records. Both repair costs proved by search.")


if __name__ == "__main__":
    main()
