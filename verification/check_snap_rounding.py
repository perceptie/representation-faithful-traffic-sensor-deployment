"""Sensitivity check for finite Suite 4 nearest-endpoint plans.

From a public checkout, run python3 -B verification/check_snap_rounding.py.
Requires Python 3.12, requirements.txt and the offline PROJ command-line tool.
No optimization, native builds or archived pickle files are used.

Keep each published physical baseline and length limit fixed. On the same
snapped graph, compare rounding a road once (published) with summing its
rounded physical pieces. Direct replay requires a list matching plan_sha256.
If only the plan hash survives, a path test may certify coverage conditional
on the recorded whole-road feasibility. An unfinished test is inconclusive.
"""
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
MAX_PREFIXES = 50_000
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


def reverse(graph):
    result = [[] for _ in graph]
    for u, arcs in enumerate(graph):
        for v, length in arcs:
            result[v].append((u, length))
    return result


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
    both = [[(v, p, w) for (v, p), (_, w) in zip(a, b)] for a, b in zip(piece, whole)]
    # Every simple path uses at most one outgoing arc per vertex.
    excess = sum(max([0] + [w-p for v, p, w in arcs]) for arcs in both)
    return g, phys, ports, whole, endpoints, piece, both, excess


def check_paths(both, incoming, lower, source, target, cap, verified_cap, excess):
    """Show that a surviving piece-eligible path would contradict the old replay.

    We only need simple paths because all lengths are nonnegative. A lower
    bound on remaining length prunes ineligible branches. For any simple path
    under the new cap, its whole-road length must be at most cap + excess.
    If a previous replay of this exact plan covers that bound, no enumeration
    is needed. Otherwise consider a shortest surviving path under piece lengths,
    breaking ties in favor of fewer arcs. No forward arc between nonconsecutive
    vertices on this path can cost at most the skipped part. Such a chord would
    also survive and yield a better route. Search up to a fixed prefix limit.
    """
    if cap + excess <= verified_cap:
        return "larger_cap"
    stack = [(source, 0, 0, {source: 0})]
    count = 0
    while stack:
        u, p, w, seen = stack.pop()
        count += 1
        if count > MAX_PREFIXES:
            return "search_limit"
        if u == target:
            if w > verified_cap:
                # This path might be blocked. It does not establish a change.
                return "path_across_cap"
            continue
        for v, part, whole in both[u]:
            if v not in seen and p + part + lower[v] <= cap:
                if any(x != u and x in seen and seen[x] + d <= p + part
                       for x, d in incoming[v]):
                    continue
                stack.append((v, p+part, w+whole, seen | {v: p+part}))
    return "no_crossing"


def main():
    if not __debug__:
        raise SystemExit("Run without -O to keep input and replay checks enabled.")
    data = json.loads((ROOT / "results/suite4_detour/detour_matrix_v4.json").read_text())
    spatial = json.loads((ROOT / "results/suite2_spatial/spatial_matrix_v4.json").read_text())
    manifest = json.loads((ROOT / "data/cities/manifest.json").read_text())["cities"]
    rows = [x for x in data["rows"] if x["representation"] == "snap" and x["theta"] != "inf"]
    assert len(rows) == 40
    records = []
    for city in CITIES:
        meta = data["metadata"]["geometry"][city]
        g, phys, ports, whole, endpoints, piece, both, excess = graphs(city, meta)
        rev = reverse(piece)
        costs = costs_for(g, "Hetero", SEED)
        for regime in ("Prox", "Esc"):
            queries = sample_grid(g, regime, 25, SEED)
            baseline = [distances(phys, s)[t] for s, t, _ in queries]
            assert [distances(piece, s)[t] for s, t, _ in queries] == baseline
            bounds = [distances(rev, t) for s, t, _ in queries]
            cells = [x for x in rows if x["city"] == city and x["workload"] == regime+"-Hetero"]
            assert len(cells) == 4 and sorted(x["theta"] for x in cells) == list(FACTORS)
            for x in cells:
                assert x["seed"] == SEED and x["radius_m"] == 20 and x["queries"] == 25
                assert x["graphml_sha256"] == manifest[city]["sha256"]
                assert x["OD_sha256"] == digest(queries) and x["costs_sha256"] == digest(costs)
                assert x["baseline_distances_mm"] == baseline
                assert x["limits_mm"] == [int(d * Fraction(x["theta"])) for d in baseline]
                assert x["independent_model_replay_leaks"] == 0
            uncapped, = (r for r in data["rows"] if r["city"] == city and
                         r["workload"] == regime+"-Hetero" and r["representation"] == "snap"
                         and r["theta"] == "inf")
            assert uncapped["OD_sha256"] == digest(queries) and uncapped["radius_m"] == 20
            assert uncapped["graphml_sha256"] == manifest[city]["sha256"]
            assert uncapped["independent_model_replay_leaks"] == 0
            assert uncapped["limits_mm"] == [None]*25
            for x in cells:
                same = [r for r in spatial["rows"] if r["city"] == city and
                        r["regime"] == regime and r["kind"] == "nearest" and
                        r["plan_sha256"] == x["plan_sha256"]]
                verified = [r for r in cells if r["plan_sha256"] == x["plan_sha256"]]
                statuses = []
                if same:
                    source, = same
                    plan = source["selected_sites"]
                    assert plan == sorted(set(plan)) and digest(plan) == x["plan_sha256"]
                    assert len(plan) == x["plan_size"] and all(0 <= i < len(costs) for i in plan)
                    assert sum(costs[i] for i in plan) == x["solve"]["objective"]
                    blocked = {v for i in plan for v in endpoints[i]}
                    blocked_ports = {v for i in plan for v in ports[i]}
                    leaks = 0
                    for (s, t, _), cap in zip(queries, x["limits_mm"]):
                        assert distances(whole, s, blocked)[t] > cap
                        leaks += distances(phys, s, blocked_ports)[t] <= cap
                        new = distances(piece, s, blocked)[t]
                        statuses.append("direct_same" if new > cap else "direct_change")
                    assert leaks == x["physical_leaks"]
                elif x["plan_sha256"] == uncapped["plan_sha256"]:
                    statuses = ["uncapped"] * 25
                else:
                    for i, (s, t, _) in enumerate(queries):
                        high = max(r["limits_mm"][i] for r in verified)
                        statuses.append(check_paths(both, rev, bounds[i], s, t, x["limits_mm"][i],
                                                    high, excess))
                assert len(statuses) == 25
                records.append(dict(city=city, regime=regime, theta=x["theta"],
                                    plan_sha256=x["plan_sha256"], status_by_od=statuses))
    counts = Counter(z for r in records for z in r["status_by_od"])
    assert sum(counts.values()) == 1000
    certified = {"no_crossing", "larger_cap", "uncapped", "direct_same"}
    print(json.dumps(dict(counts=counts, unchanged=sum(counts[k] for k in certified),
                          all_25_unchanged=sum(set(r["status_by_od"]) <= certified for r in records),
                          max_prefixes=MAX_PREFIXES, cases=records), indent=2))


if __name__ == "__main__":
    main()
