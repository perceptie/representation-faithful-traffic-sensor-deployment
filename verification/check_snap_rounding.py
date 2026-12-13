"""Verify all finite nearest-endpoint plans, trip replays and price bounds.

Run with Python 3.12, the core dependencies and offline PROJ from this checkout.
Only the public inputs and JSON certificates are read. No native solver is used.
"""
import argparse
from hashlib import sha256
import json
import os
import sys
from collections import Counter
from fractions import Fraction
from heapq import heappop, heappush
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ["PACE_BASE"] = str(ROOT)
sys.path.insert(0, str(ROOT))
from suites.suite4_detour.inputs import (CITIES, SEED, costs_for, digest, physical,
                                         road, sample_grid, weighted)

INF = float("inf")
RESULTS = ROOT / "results/suite4_detour"
AUDIT = RESULTS / "rounding"
FACTORS = ("1.15", "1.30", "1.50", "2.00")


def distances(graph, start, blocked=()):
    best = [INF] * len(graph)
    if start in blocked:
        return best
    best[start] = 0
    queue = [(0, start)]
    while queue:
        cost, u = heappop(queue)
        if cost != best[u]:
            continue
        for v, length in graph[u]:
            total = cost + length
            if v not in blocked and total < best[v]:
                best[v] = total
                heappush(queue, (total, v))
    return best


def graphs(city, metadata):
    g, sites = physical(city, 20)
    net = road(city)
    ids = tuple(range(g.nroad))
    phys, ports, _ = weighted(net, sites, ids, "P")
    whole, endpoints, _ = weighted(net, sites, ids, "snap")
    # Preserve direction and take the cheapest parallel arc independently.
    offsets = [[0., rd.length] for rd in net.roads]
    for site in sites.sites:
        for rid, offset in site.ports:
            offsets[rid].append(offset)
    piece = [dict() for _ in ids]
    gaps = []
    for rd, cuts in zip(net.roads, offsets):
        cuts.sort()
        mm = sum(round((b-a) * 1000) for a, b in zip(cuts, cuts[1:]))
        gaps.append(abs(mm - round(rd.length * 1000)))
        for k in rd.directions:
            u, v = (rd.u, rd.v) if k == 1 else (rd.v, rd.u)
            if u != v:
                piece[u][v] = min(piece[u].get(v, INF), mm)
    published = metadata["geometry"]["P"]
    assert sum(d > 0 for d in gaps) == published["road_with_mm_rounding_difference"]
    assert max(gaps) == published["max_whole_road_rounding_difference_mm"]
    assert [set(a) for a in piece] == [set(dict(a)) for a in whole]
    piece = [sorted(a.items()) for a in piece]
    return g, phys, ports, whole, endpoints, piece


def common_rows(paths, queries, caps, whole, piece, owners):
    """Each row is mandatory in both problems, including snapped terminals."""
    rows = []
    for i, *path in paths:
        assert type(i) is int and 0 <= i < len(queries)
        assert len(path) >= 2 and all(type(v) is int and 0 <= v < len(owners) for v in path)
        assert (path[0], path[-1]) == tuple(queries[i][:2])
        for graph in (whole, piece):
            length = sum(dict(graph[u])[v] for u, v in zip(path, path[1:]))
            assert length <= caps[i]
        rows.append(set().union(*(owners[v] for v in path)))
        assert rows[-1]
    return rows


def price_bound(proof, rows, costs, scale, bought=frozenset(), excluded=frozenset()):
    """Lower bound using only integer arithmetic. Check both sides of every split."""
    if isinstance(proof, dict):
        assert set(proof) == {"site", "buy", "skip"}
        a = proof["site"]
        assert type(a) is int and 0 <= a < len(costs) and a not in bought | excluded
        yes = price_bound(proof["buy"], rows, costs, scale, bought | {a}, excluded)
        no = price_bound(proof["skip"], rows, costs, scale, bought, excluded | {a})
        return min(yes, no)
    # Pack only paths still needing a hit. A free site's total charge cannot
    # exceed its cost. Unavailable sites cannot intercept a path in this branch.
    assert isinstance(proof, list)
    total = 0
    load = Counter()
    for i, weight in proof:
        assert type(i) is int and 0 <= i < len(rows) and bought.isdisjoint(rows[i])
        assert type(weight) is int and weight > 0
        total += weight
        for a in rows[i] - excluded:
            load[a] += weight
    assert all(value <= scale * costs[a] for a, value in load.items())
    return sum(costs[a] for a in bought) + (total + scale - 1) // scale


def check_plan(x, cert, costs):
    plan, extra = cert["selected_sites"], cert["repair_sites"]
    for ids, key, solve in [(plan, "plan_sha256", "solve"), (extra, "repair_sha256", "repair")]:
        assert ids == sorted(set(ids)) and all(type(a) is int and 0 <= a < len(costs) for a in ids)
        assert digest(ids) == x[key]
        record = x[solve]
        assert record["status"] == "optimal"
        assert sum(costs[a] for a in ids) == record["objective"] == record["lower_bound"]
    assert len(plan) == x["plan_size"] and set(plan).isdisjoint(extra)
    assert sum(costs[a] for a in plan + extra) == x["net_cost"]
    return plan, extra


def replay(queries, baseline, caps, prior, whole, piece, physical_graph, blocked, ports, repaired):
    """Unrestricted shortest distance after deletion. The cap is inclusive."""
    checks = []
    for i, (s, t, _) in enumerate(queries):
        cap = caps[i]
        w = distances(whole, s, blocked)[t]
        p = distances(piece, s, blocked)[t]
        raw = distances(physical_graph, s, ports)[t]
        fixed = distances(physical_graph, s, repaired)[t]
        assert w > cap and p > cap and fixed > cap, (i, w, p, fixed, cap)
        assert (w == INF) == (p == INF)
        checks.append(dict(od_index=i, origin=s, destination=t, baseline_mm=baseline[i], cap_mm=cap,
                           previous_status=prior[i], origin_blocked=s in blocked,
                           destination_blocked=t in blocked, whole_mm=None if w == INF else w,
                           split_mm=None if p == INF else p, physical_mm=None if raw == INF else raw,
                           repaired_mm=None if fixed == INF else fixed))
    return checks


def summary(checks):
    finite = [q for q in checks if q["whole_mm"] is not None]
    deltas = [q["split_mm"] - q["whole_mm"] for q in finite]
    return dict(checks=len(checks), prior_counts=Counter(q["previous_status"] for q in checks),
                unreachable=len(checks)-len(finite),
                terminal_blocked=sum(q["origin_blocked"] or q["destination_blocked"] for q in checks),
                finite_distances=len(finite), finite_distance_changed=sum(d != 0 for d in deltas),
                max_abs_difference_mm=max(map(abs, deltas)),
                minimum_split_margin_mm=min(q["split_mm"]-q["cap_mm"] for q in finite),
                coverage_changed=sum((q["split_mm"] <= q["cap_mm"]) !=
                                     (q["whole_mm"] <= q["cap_mm"]) for q in finite),
                physical_leaks=sum(q["physical_mm"] is not None and q["physical_mm"] <= q["cap_mm"]
                                   for q in checks))


def indexed(records):
    index = {(r["city"], r["regime"], r["theta"]): r for r in records}
    assert len(index) == len(records) == 40
    return index


def verify():
    matrix = (RESULTS / "detour_matrix_v4.json").read_bytes()
    data = json.loads(matrix)
    previous = (AUDIT / "previous.json").read_bytes()
    assert sha256(previous).hexdigest() == "d54f78b4c0978256a14a4f8142a126e8953614dcf92039feb82ca37000d921bc"
    prior = indexed(json.loads(previous)["cases"])
    packet = json.loads((AUDIT / "certificates.json").read_bytes())
    certs = indexed(packet["cases"])
    scale = packet["scale"]
    assert type(scale) is int and scale > 0
    manifest = json.loads((ROOT / "data/cities/manifest.json").read_bytes())["cities"]
    rows = [x for x in data["rows"] if x["representation"] == "snap" and x["theta"] != "inf"]
    assert len(rows) == 40
    output = []
    for city in CITIES:
        meta = data["metadata"]["geometry"][city]
        g, phys, ports, whole, endpoints, piece = graphs(city, meta)
        owners = [set() for _ in whole]
        for a, vertices in enumerate(endpoints):
            for v in vertices:
                owners[v].add(a)
        costs = costs_for(g, "Hetero", SEED)
        assert len(costs) == len(ports) == len(endpoints)
        assert all(type(c) is int and c > 0 for c in costs)
        for regime in ("Prox", "Esc"):
            queries = sample_grid(g, regime, 25, SEED)
            baseline = [distances(phys, s)[t] for s, t, _ in queries]
            assert [distances(piece, s)[t] for s, t, _ in queries] == baseline
            for theta in FACTORS:
                key = (city, regime, theta)
                cert, old = certs[key], prior[key]
                x, = [r for r in rows if (r["city"], r["workload"], r["theta"]) ==
                      (city, regime+"-Hetero", theta)]
                caps = [int(d * Fraction(theta)) for d in baseline]
                assert x["seed"] == SEED and x["radius_m"] == 20 and x["queries"] == len(queries) == 25
                assert x["graphml_sha256"] == manifest[city]["sha256"]
                assert x["OD_sha256"] == digest(queries) and x["costs_sha256"] == digest(costs)
                assert x["baseline_distances_mm"] == baseline and x["limits_mm"] == caps
                assert x["independent_model_replay_leaks"] == x["repaired_physical_leaks"] == 0
                assert old["plan_sha256"] == x["plan_sha256"] == cert["plan_sha256"]
                assert len(old["status_by_od"]) == 25
                plan, extra = check_plan(x, cert, costs)
                blocked = {v for a in plan for v in endpoints[a]}
                original = {v for a in plan for v in ports[a]}
                repaired = original | {v for a in extra for v in ports[a]}
                checks = replay(queries, baseline, caps, old["status_by_od"], whole, piece, phys,
                                blocked, original, repaired)
                assert sum(q["physical_mm"] is not None and q["physical_mm"] <= q["cap_mm"]
                           for q in checks) == x["physical_leaks"]
                supports = common_rows(cert["paths"], queries, caps, whole, piece, owners)
                assert all(not row.isdisjoint(plan) for row in supports)
                lower = price_bound(cert["proof"], supports, costs, scale)
                assert lower == x["solve"]["objective"], (key, lower, x["solve"]["objective"])
                output.append(dict(city=city, regime=regime, theta=theta, plan_sha256=x["plan_sha256"],
                                   repair_sha256=x["repair_sha256"], price=x["solve"]["objective"],
                                   lower_bound=lower, common_paths=len(supports), od=checks))
    checks = [q for r in output for q in r["od"]]
    pending = [q for q in checks if q["previous_status"] in ("search_limit", "path_across_cap")]
    assert len(checks) == 1000 and len(pending) == 263
    assert Counter(q["previous_status"] for q in checks) == json.loads(previous)["counts"]
    return dict(matrix_sha256=sha256(matrix).hexdigest(), previous_sha256=sha256(previous).hexdigest(),
                common_price_certificates=len(output), common_paths=sum(r["common_paths"] for r in output),
                full=summary(checks), formerly_unresolved=summary(pending), cases=output)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O so all certificate checks are active.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="print a fresh trip ledger to stdout")
    args = parser.parse_args()
    result = verify()
    if args.json:
        print(json.dumps(result, indent=2, allow_nan=False))
    else:
        assert result == json.loads((AUDIT / "replay.json").read_bytes()), "Trip ledger differs"
        print(json.dumps({k: v for k, v in result.items() if k != "cases"}, indent=2))
