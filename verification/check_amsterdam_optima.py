"""Check a route missed by every minimum-cost absorption plan in Amsterdam.

The argument uses only this instance's supplied path packings and a single
physical witness. It neither enumerates optimal solutions nor assumes uniqueness.
A site whose price exceeds its path load by more than the total packing gap
cannot belong to any optimum. We check that inference with exact fractions.
"""

import json
import os
import sys
from fractions import Fraction
from itertools import pairwise
from pathlib import Path

if not __debug__:
    raise RuntimeError("Use Python with assertions enabled")

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
os.environ["PACE_BASE"] = str(ROOT)
sys.path[:0] = [str(ROOT / "suites/suite2_spatial"), str(ROOT)]

from public_case import build, hub_graph, released

from shared_modules.quotient.probe_common import physical, road
from suites.suite4_detour.inputs import weighted

# The fifth pair is index 4. One can find this path by deleting the ports
# of all sites still eligible for a price-54 absorption optimum and then
# running a shortest-path search on the original roads. Only existence matters.
ROUTE = (
    329,
    10399,
    7707,
    7705,
    10391,
    627,
    10403,
    10407,
    10389,
    1454,
    4247,
    10405,
    4250,
    1131,
    10386,
    11954,
    1116,
    4300,
    11866,
    11862,
    1465,
    4305,
    4316,
    10378,
    10382,
    1466,
    4312,
    4167,
    1442,
    4209,
    11104,
    4217,
    11100,
    13524,
    2829,
)


def owners(graph, costs):
    """Invert site incidence and compare it to the stored vertex labels."""
    assert len(graph.site_ports) == len(costs)
    result = [set() for _ in graph.adj]
    for a, vertices in enumerate(graph.site_ports):
        for v in vertices:
            assert 0 <= v < len(result)
            result[v].add(a)
    assert result == [set(labels) for labels in graph.labels]
    return result


def verify_path(graph, od, path):
    assert len(path) == len(set(path)) >= 2
    assert (path[0], path[-1]) == tuple(od[:2])
    assert all(type(v) is int and 0 <= v < len(graph.adj) for v in path)
    assert all(v in graph.adj[u] for u, v in pairwise(path))


def check_feasibility(graph, trips, labels, plan, exempt):
    blocked = {v for v, sites in enumerate(labels) if sites & plan}
    for s, t, _ in trips:
        closed = blocked - {s, t} if exempt else blocked
        assert s not in closed and t not in closed
        seen = {s}
        pending = [s]
        while pending:
            for v in graph.adj[pending.pop()]:
                if v not in seen and v not in closed:
                    pending.append(v)
                    seen.add(v)
        assert t not in seen, (s, t)


def check_packing(graph, trips, costs, plan, packing, exempt):
    labels = owners(graph, costs)
    selected = set(plan)
    assert len(selected) == len(plan)
    assert all(type(a) is int and 0 <= a < len(costs) for a in selected)
    check_feasibility(graph, trips, labels, selected, exempt)
    cost = sum(costs[a] for a in selected)
    den = packing["denominator"]
    assert type(den) is int and den > 0
    total = Fraction(0)
    slack = [Fraction(c) for c in costs]
    for j, numerator, path in packing["paths"]:
        assert type(j) is int and 0 <= j < len(trips)
        assert type(numerator) is int and numerator > 0
        verify_path(graph, trips[j], path)
        weight = Fraction(numerator, den)
        total += weight
        indices = path[1:-1] if exempt else path
        support = {a for v in indices for a in labels[v]}
        assert selected & support
        for a in support:  # charge each site just once on this path
            slack[a] -= weight
    assert min(slack) >= 0
    # Integral costs and the exhibited feasible plan prove optimality.
    assert cost - 1 < total <= cost
    gap = cost - total
    # Since any full cover hits each weighted path, its cost is at least
    # total plus the sum of the slacks of the purchased sites.
    assert sum(slack[a] for a in selected) <= gap
    return cost, total, gap, slack


def exchange_check(P, C, trips, mapped, prices, spatial, optimum):
    """Test two specified substitutions, keeping the archived plans intact."""
    from contextlib import redirect_stdout
    from io import StringIO
    from verification.check_amsterdam_tie import (
        S4_PLAN, S4_ADDITIONS, digest, escaped, prove_repair
    )

    matrix = released("results/suite4_detour/detour_matrix_v4.json")
    detour, = (r for r in matrix["rows"]
               if (r["city"], r["workload"], r["representation"], r["theta"])
               == ("Amsterdam", "Prox-Hetero", "absorb", "inf"))
    assert spatial["r"] == spatial["R"] == detour["radius_m"] == 20
    assert detour["limits_mm"] == [None] * len(trips)
    assert prices[136] == prices[4500] == 1
    out = {}

    for name, row, initial, extra in (
        ("S2", spatial, spatial["selected_sites"], spatial["additional_sites"]),
        ("S4", detour, S4_PLAN, S4_ADDITIONS),
    ):
        assert digest(initial) == row["plan_sha256"]
        assert digest(extra) == row["repair_sha256"]
        original, additions = set(initial), set(extra)
        assert len(original) == len(initial) == 38 and len(additions) == len(extra)
        assert original.isdisjoint(additions) and 136 in original and 4500 in additions
        alternative = (original - {136}) | {4500}
        results = {}
        for key, sites, repair in (
            ("archived", original, additions),
            ("substitution", alternative, additions - {4500}),
        ):
            assert len(sites) == 38 and sites.isdisjoint(repair)
            assert sum(prices[i] for i in sites) == optimum
            assert not escaped(C, mapped, sites, exempt=True)
            misses = escaped(P, trips, sites)
            assert not escaped(P, trips, sites | repair)
            fee = sum(prices[i] for i in repair)
            # This branch search rules out every smaller purchase budget.
            # Capture its progress line so the entire output remains JSON.
            with redirect_stdout(StringIO()):
                prove_repair(P, [trips[i] for i in misses], sites, prices, fee)
            results[key] = {
                "initial_price": optimum,
                "site_count": len(sites),
                "physical_misses_one_based": [i + 1 for i in misses],
                "additions": sorted(repair),
                "minimum_addition_cost": fee,
                "total_cost": optimum + fee,
            }
        old, new = results["archived"], results["substitution"]
        before = set(old["physical_misses_one_based"])
        after = set(new["physical_misses_one_based"])
        assert before == after | {12} and 12 not in after and 5 in after
        assert len(before) == row["physical_leaks"] and old["total_cost"] == row["net_cost"]
        assert old["minimum_addition_cost"] == new["minimum_addition_cost"] + 1
        out[name] = results
    return {"removed": 136, "inserted": 4500, "records": out}


def main():
    row, (P, trips, costs, _, C, mapping, _) = build(("Amsterdam", "Prox", "absorb", 20))
    assert row["endpoint"] == "exempt" and len(trips) == 25
    assert all(type(c) is int and c > 0 for c in costs)
    Q = hub_graph(P)
    mapped = [(mapping[s], mapping[t], w) for s, t, w in trips]
    original = released("results/suite2_spatial/fig1_amsterdam_v4.json")
    orders = released("verification/amsterdam_orders.json")
    data = released("verification/amsterdam_prices.json")
    cases = {
        "P": (P, trips, original["same_OD_hub_control"]["selected_P_sites"]),
        "Q": (Q, trips, orders["historical"]["hub"]),
        "C": (C, mapped, row["selected_sites"]),
    }

    verify_path(P, trips[4], ROUTE)
    support = {a for v in ROUTE for a in P.labels[v]}
    _, sites = physical("Amsterdam", 20)
    lengths, _, _ = weighted(road("Amsterdam"), sites, tuple(range(P.nroad)), "P")
    assert all(set(P.adj[v]) == set(dict(edges)) for v, edges in enumerate(lengths))
    mm = sum(dict(lengths[u])[v] for u, v in pairwise(ROUTE))
    assert len(ROUTE) - 1 == 34 and len(support) == 25 and mm == 1943884

    summary = {}
    allowed = {}
    for name, (graph, queries, plan) in cases.items():
        price, weight, gap, slack = check_packing(
            graph, queries, costs, plan, data[name], name == "C"
        )
        allowed[name] = {a for a in support if slack[a] <= gap}
        summary[name] = {
            "optimum": price,
            "weight": str(weight),
            "gap": str(gap),
            "eligible_sites_on_route": sorted(allowed[name]),
            "slack_on_route": {a: str(slack[a]) for a in sorted(support)},
        }
    assert [summary[k]["optimum"] for k in ("P", "Q", "C")] == [37, 65, 54]
    assert not allowed["C"]  # every absorption optimum misses the route
    assert allowed["P"] == {3581}  # any physical optimum has to hit it
    assert 3581 not in allowed["Q"]  # no subset of a hub optimum can be a P optimum
    assert summary["Q"]["slack_on_route"][3581] == "2" and costs[3581] == 2
    result = {
        "instance": "Amsterdam Prox, heterogeneous prices, 20 m, no distance limit",
        "od_one_based": 5,
        "vertices": ROUTE,
        "length_mm": mm,
        "route_site_count": len(support),
        "minimum_site_price_on_route": min(costs[a] for a in support),
        "maps": summary,
        "equal_price_exchange": exchange_check(
            P, C, trips, mapped, costs, row, summary["C"]["optimum"]
        ),
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
