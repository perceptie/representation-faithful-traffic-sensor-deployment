"""Verify Amsterdam prices, hub subsets, route lengths and tied cluster plans.

Run python3 verification/check_amsterdam_tie.py from the release with PROJ
and the Python dependencies installed. Path weights prove the initial prices.
Finite searches prove the cost of deletion and repair. No solver or native
build is needed.
"""
from hashlib import sha256
from collections import Counter
from fractions import Fraction
from itertools import combinations, pairwise
from math import dist
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pace_opt.abstract_graph import hub_graph
from pace_opt.workloads import costs_for, distances_from, sample_grid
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


def check_shortcut(graph, lengths, sites, s, t, reference):
    """Hold the 37-unit plan fixed and allow all hub transfers for OD 12."""
    n = len(lengths)
    hub = hub_graph(graph)
    # Every physical arc retains its length. The added arcs are incident
    # to hubs, with zero length in both directions.
    weighted_graph = [dict(row) for row in lengths]
    for a, ports in enumerate(graph.site_ports):
        weighted_graph.append({v: 0 for v in ports})
        for v in ports:
            weighted_graph[v][n + a] = 0
    assert tuple(tuple(sorted(row)) for row in weighted_graph) == hub.adj
    forbidden = {v for a in sites for v in hub.site_ports[a]}
    short = [1257, 3467, 3475, 39, 14828, 20481, 14827, 14831, 20482, 14829,
             3487, 15991, 3491, 40, 13152, 14834, 2684, 13153, 3166, 7862,
             17873, 7860, 7857, 17872, 7859, 1267]
    assert (short[0], short[-1]) == (s, t) and not forbidden.intersection(short)
    assert [v - n for v in short if v >= n] == [4627, 4628, 137, 2019, 2018]
    length = sum(weighted_graph[u][v] for u, v in pairwise(short))
    residual = [tuple((v, d) for v, d in row.items() if v not in forbidden)
                for row in weighted_graph]
    assert length == distances_from(residual, s)[t]
    assert length == 1_029_212 < reference == 1_049_702
    print("OD 12: a five-transfer route avoids the fixed 37-unit plan in", length, "mm.")


def audit_routes(physical, coarse, od, mapped, s2, costs, lengths):
    """Recheck both routes in Figure 2 against the directed graphs."""
    record = read_matrix("results/suite2_spatial/fig1_amsterdam_v4.json")
    h, c = record["same_OD_hub_control"], record["cluster_absorption_witness"]
    assert h["od"] == c["od"] and h["od"]["number_one_based"] == 12
    i = h["od"]["index_zero_based"]
    s, t, _ = od[i]
    assert (s, t) == (h["od"]["s"], h["od"]["t"]) and i == 11

    def walk(g, path):
        assert all(v in g.adj[u] for u, v in pairwise(path))
        return {a for v in path for a in g.labels[v]}

    original = set(h["selected_P_sites"])
    assert len(original) == 28 and sum(costs[a] for a in original) == 37
    assert not escaped(physical, od, original)
    assert 2018 not in original and 4500 in original
    assert set(physical.site_ports[2018]) == {7857, 7858, 7859}
    assert set(physical.site_ports[4500]) == {14511, 14512, 14513}
    first, last = h["physical_prefix"], h["physical_suffix"]
    assert (first[0], first[-1], last[0], last[-1]) == (s, 7858, 7859, t)
    assert not original & (walk(physical, first) | walk(physical, last))
    assert h["added_model_only_arcs"] == [[7858, h["added_hub_vertex"]], [h["added_hub_vertex"], 7859]]
    via = [7858, 7861, 14512, 3166, 7862, 14513, 7859]
    assert 7859 not in physical.adj[7858]
    assert walk(physical, via) & original == {4500}
    assert sorted(set(via) & set(physical.site_ports[4500])) == [14512, 14513]

    selected = set(c["selected_absorb_sites"])
    assert selected == set(s2["selected_sites"])
    route = c["physical_walk"]
    assert (route[0], route[-1]) == (s, t) and not selected & walk(physical, route)
    # Physical pieces in millimetres. The single inserted transfer is free.
    def length(vertices):
        return sum(dict(lengths[u])[v] for u, v in pairwise(vertices))
    reference = distances_from(lengths, s)[t]
    check_shortcut(physical, lengths, original, s, t, reference)
    metres = [z / 1000 for z in (reference, length(first) + length(last), length(route))]
    print("OD 12 metres (shortest, transfer route, absorption miss)", metres)
    assert [round(v/1000, 2) for v in metres] == [1.05, 14.87, 1.06]
    j = route.index(1261)
    assert route[j-1:j+2] == [3490, 1261, 14825]
    assert 3481 in physical.site_ports[136] and len(physical.site_ports[136]) == 6
    assert tuple(physical.adj[3481]) == (1261,) and 3481 not in physical.adj[1261]
    assert 3481 in physical.adj[7691]
    # The 0.27 m is a separation in the plane, on another incoming arm.
    for case, u, v, gap in [(h, 7858, 7859, 10.18), (c, 1261, 3481, .27)]:
        xy = {p["vertex"]: p["xy_m"] for p in case["geometry"]["road_vertices_and_ports"]}
        assert round(dist(xy[u], xy[v]), 2) == gap

    r, w, _ = mapped[i]
    assert not escaped(coarse, [mapped[i]], selected, exempt=True)
    example = c["coarse_walk_after_single_cluster_relief"]
    walk(coarse, example)
    assert (example[0], example[-1]) == (r, w)
    hits = {(u, a) for u in example if u not in {r, w} for a in coarse.labels[u] if a in selected}
    assert hits == {(3, 136)}
    print("OD 12: one transfer bypasses two of the three ports of site 4500.")
    print("The other route uses 3490 -> 1261 -> 14825. Port 3481 is on a different approach.")


def verify_prices(physical, hub, coarse, trips, mapped, costs):
    """Exact path packing lower bounds for the three opening prices."""
    cert = read_matrix("verification/amsterdam_prices.json")
    for name, graph, queries, price in (("P", physical, trips, 37),
                                         ("Q", hub, trips, 65),
                                         ("C", coarse, mapped, 54)):
        data = cert[name]
        den = data["denominator"]
        assert type(den) is int and den > 0
        use = Counter()
        total = 0
        for j, weight, path in data["paths"]:
            assert type(j) is int and 0 <= j < len(queries)
            assert type(weight) is int and weight > 0
            assert len(path) == len(set(path)) >= 2
            assert all(type(v) is int and 0 <= v < len(graph.adj) for v in path)
            assert (path[0], path[-1]) == tuple(queries[j][:2])
            assert all(v in graph.adj[u] for u, v in pairwise(path))
            # Coarsened endpoints are exempt, even if they acquired a label.
            observed = path[1:-1] if name == "C" else path
            support = {a for v in observed for a in graph.labels[v]}
            assert support
            for a in support:
                use[a] += weight
            total += weight
        assert all(0 <= a < len(costs) and use[a] <= costs[a] * den for a in use)
        assert (total + den - 1) // den == price
        print(name, len(data["paths"]), "paths, weight", Fraction(total, den), "lower bound", price)


def verify_subsets(physical, hub, trips, costs, fingerprint):
    """Check the three S1 list identities and a separate tied hub solution."""
    plans = read_matrix("verification/amsterdam_orders.json")
    record = plans["historical"]
    cases = read_matrix("results/suite1_core/exp1_mincost_v4.json")
    row, = (x for x in cases["rows"] if x["case_id"] == record["case_id"])
    assert row["graphml_sha256"] == fingerprint
    assert row["od_sha256"] == digest(trips) and row["costs_sha256"] == digest(costs)
    assert all(type(c) is int and c >= 1 for c in costs)
    parent = row["runs"]["Hub-Opt"]
    rc = row["recourse"]
    assert parent["status"] == rc["status"] == "optimal"
    assert parent["objective"] == parent["bound"] == 65 and rc["v_P"] == 54
    assert parent["hub_replay"] == parent["physical_replay"]

    def cost(sites):
        return sum(costs[i] for i in sites)

    for which, n, expected in (("historical", 44, 54), ("alternative", 42, 53)):
        example = plans[which]
        bought = set(example["hub"])
        assert len(bought) == n and len(example["subset"]) == n - 8
        assert cost(bought) == 65 and not escaped(hub, trips, bought)
        for field in ("hub", "subset", "greedy") if which == "historical" else ("hub", "subset"):
            selection = example[field]
            assert selection == sorted(set(selection)) and set(selection) <= bought
            assert all(type(i) is int and 0 <= i < len(costs) for i in selection)
            assert not escaped(physical, trips, selection)
            if which == "historical":
                check = parent["physical_replay"] if field == "hub" else rc[field + "_replay"]
                assert check["plan_sha256"] == digest(selection)
                assert check["n_selected"] == len(selection) and check["cost"] == cost(selection)
                assert check["covered"] == check["queries"] == 25
        # Removing a necessary site exposes a path even with every other
        # site retained, so every feasible subset must contain it.
        necessary = {a for a in bought if escaped(physical, trips, bought - {a})}
        target = cost(example["subset"])
        assert target == expected and necessary <= set(example["subset"])
        # Try every cheaper extension of the necessary sites, and every
        # extension at the claimed optimum. There are only 9 or 10 free sites.
        extra = sorted(bought - necessary)
        optima = []
        for width in range(len(extra) + 1):
            for extension in combinations(extra, width):
                selected = necessary.union(extension)
                if cost(selected) > target or escaped(physical, trips, selected):
                    continue
                assert cost(selected) == target
                optima.append(sorted(selected))
        assert example["subset"] in optima
        if which == "historical":
            assert len(necessary) == rc["necessary_physical_count"] == 35
            assert cost(necessary) == 53 and escaped(physical, trips, necessary) == [10, 18, 19]
            assert len(optima) == 2 and example["greedy"] in optima
            assert set(example["subset"]) - necessary == {1160}
            assert set(example["greedy"]) - necessary == {1162}
            greedy = set(bought)
            for a in sorted(bought, key=lambda i: (-costs[i], i)):
                if not escaped(physical, trips, greedy - {a}):
                    greedy.remove(a)
            assert sorted(greedy) == example["greedy"]
        print(which, n, "hub sites, necessary", len(necessary), "cost", cost(necessary),
              "best subset", target, "attained by", len(optima), "subset(s)")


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
        if kind == "P":
            audit_routes(physical_graph, coarse, od, mapped, s2, costs, adj)

    hub = hub_graph(physical_graph)
    verify_prices(physical_graph, hub, coarse, od, mapped, costs)
    verify_subsets(physical_graph, hub, od, costs, fingerprint)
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
    print("Initial prices proved by path weights. Both repair costs proved by search.")


if __name__ == "__main__":
    main()
