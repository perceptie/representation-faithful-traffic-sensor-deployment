"""Post hoc replay only. Split each geometric junction group at its internal
weak components. Keep each original S2 absorption deployment and price list.
This does not implement an external street-cleaning package or reoptimise.
Use a clean, extracted copy with the release dependencies and proj on PATH.
"""

import json
import os
import sys
from collections import Counter, deque
from pathlib import Path

import networkx as nx

if not __debug__:
    raise RuntimeError("Run with assertions")
root = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
os.environ["PACE_BASE"] = str(root)
sys.path.insert(0, str(root / "suites/suite2_spatial"))
import itertools

from public_case import SPATIAL, build, m, released, sig


def path(g, s, t, allowed):
    back = {s: None}
    queue = deque([s])
    while queue:
        v = queue.popleft()
        if v == t:
            steps = []
            while v is not None:
                steps.append(v)
                v = back[v]
            return steps[::-1]
        for u in g.adj[v]:
            if u not in back and (u == t or allowed[u]):
                back[u] = v
                queue.append(u)
    return None


def exempt_escape(g, pairs, selection):
    allowed = [not selection.intersection(group) for group in g.labels]
    return [j for j, (s, t, _) in enumerate(pairs) if path(g, s, t, allowed) is not None]


def support(g, steps, s, t):
    assert (steps[0], steps[-1]) == (s, t) and len(steps) == len(set(steps))
    assert all(v in g.adj[u] for u, v in itertools.pairwise(steps))
    return {a for v in steps[1:-1] for a in g.labels[v]}


def reuse(old, opairs, g, pairs, costs):
    # Restricted-support path search suffices. No claim that all available weights were used.
    cert = released("verification/amsterdam_prices.json")["C"]
    denominator = cert["denominator"]
    assert type(denominator) is int and denominator > 0
    load = Counter()
    old_load = Counter()
    weight = 0
    selected = []
    for i, (j, w, walk) in enumerate(cert["paths"]):
        assert type(w) is int and w > 0
        before = support(old, walk, *opairs[j][:2])
        assert before
        old_load.update({a: w for a in before})
        s, t, _ = pairs[j]
        chosen = path(g, s, t, [before.issuperset(lb) for lb in g.labels])
        if chosen is None:
            continue
        after = support(g, chosen, s, t)
        assert after and after <= before
        load.update({a: w for a in after})
        selected.append(i)
        weight += w
    for use in [load, old_load]:
        assert all(0 <= a < len(costs) and use[a] <= denominator * costs[a] for a in use)
    return {
        "paths": len(cert["paths"]),
        "reused": len(selected),
        "zero_based_indices": selected,
        "numerator": weight,
        "denominator": denominator,
        "rounded_lower": (weight + denominator - 1) // denominator,
    }


allrows = []
example = None
for spec in sorted(
    sig(x) for x in released(SPATIAL + "spatial_matrix_v4.json")["rows"] if sig(x)[2] == "absorb"
):
    city, regime, kind, radius = spec
    row, (P, qs, costs, baseline, A, cluster, geometry) = build(spec)
    plan = set(row["selected_sites"])
    assert m.pc.digest(sorted(plan)) == row["plan_sha256"]
    assert sum(costs[i] for i in plan) == row["model_optimum"]
    net = m.pc.road(city)
    _, sites = m.pc.physical(city, 20)
    # Drop only inter-group arcs to find the components of each induced road graph.
    D = nx.DiGraph()
    D.add_nodes_from(range(len(cluster)))
    for road in net.roads:
        if cluster[road.u] == cluster[road.v]:
            for sign in road.directions:
                D.add_edge(road.u, road.v) if sign == 1 else D.add_edge(road.v, road.u)
    comps = sorted(nx.weakly_connected_components(D), key=min)
    index = {v: j for j, vs in enumerate(comps) for v in vs}
    mapped = tuple(index[v] for v in range(len(cluster)))
    assert all(len({cluster[v] for v in vs}) == 1 for vs in comps)
    assert all(
        (mapped[road.u] == mapped[road.v]) == (cluster[road.u] == cluster[road.v])
        for road in net.roads
    )
    W, metadata = m.sp.construct(net, sites, kind, radius, mapped)

    def remap(mapping, queries):
        return [(mapping[u], mapping[v], w) for u, v, w in queries]

    before, trips = remap(cluster, qs), remap(mapped, qs)
    assert not exempt_escape(A, before, plan)
    exposed = exempt_escape(W, trips, plan)
    assert exposed == m.sp.replay_exempt(W, trips, sorted(plan))
    assert all(not P.labels[s] and not P.labels[t] for s, t, _ in qs)
    actual = exempt_escape(P, qs, plan)
    assert actual == row["physical_leak_od_indices"]
    allrows.append(
        {
            "city": city,
            "regime": regime,
            "radius": radius,
            "pairs": len(qs),
            "cost": row["model_optimum"],
            "physical_minimum": baseline["zP"],
            "original_misses": actual,
            "violations_on_split": exposed,
            "hidden_after_split": sorted(set(actual) - set(exposed)),
            "groups": len(set(cluster)),
            "groups_after_split": len(comps),
        }
    )
    if spec == ("Amsterdam", "Prox", "absorb", 20):
        ids = [i for i, k in enumerate(cluster) if k == cluster[1261]]
        sub = D.subgraph(ids)
        assert nx.is_weakly_connected(sub) and not exposed
        example = {
            "original_group": cluster[1261],
            "members": ids,
            "components": nx.number_strongly_connected_components(sub),
            "upper": row["model_optimum"],
            "lower_evidence": reuse(A, before, W, trips, costs),
        }
        assert example["lower_evidence"]["rounded_lower"] <= example["upper"]
assert example is not None
risky = [r for r in allrows if r["cost"] > r["physical_minimum"] and r["original_misses"]]
print(
    json.dumps(
        {
            "comparisons": len(allrows),
            "checks": sum(v["pairs"] for v in allrows),
            "physical_misses": sum(len(v["original_misses"]) for v in allrows),
            "still_credited": sum(len(v["hidden_after_split"]) for v in allrows),
            "violations_on_split": sum(len(v["violations_on_split"]) for v in allrows),
            "costlier_with_misses": len(risky),
            "of_these_feasible_on_split": sum(not v["violations_on_split"] for v in risky),
            "amsterdam": example,
            "cases": allrows,
        },
        indent=2,
    )
)
