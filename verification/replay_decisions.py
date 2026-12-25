"""Audit equal-priced S2 solutions under both rules. No new optimisation.
Run with Python 3.12 and the article's replication dependencies and proj.
Use the frozen S2 lists and the final Rotterdam bound certificate.
"""

import json
import os
import sys
from pathlib import Path

if not __debug__:
    raise RuntimeError("Enable assertions")
sys.dont_write_bytecode = True
root = Path(__file__).resolve().parents[1]
os.environ["PACE_BASE"] = str(root)
sys.path.insert(0, str(root / "suites/suite2_spatial"))
from public_case import SPATIAL, build, released, sig


def reversed_search(graph, queries, plan, exempt=False):
    pred = [[] for _ in graph.adj]
    for u, out in enumerate(graph.adj):
        for v in out:
            pred[v].append(u)
    blocked = {v for v, group in enumerate(graph.labels) if plan.intersection(group)}
    misses = []
    for i, (s, t, _) in enumerate(queries):
        forbidden = blocked - {s, t} if exempt else blocked
        if {s, t}.intersection(forbidden):
            continue
        stack = [t]
        visited = {t}
        while stack and s not in visited:
            v = stack.pop()
            for u in pred[v]:
                if u not in visited and u not in forbidden:
                    stack.append(u)
                    visited.add(u)
        if s in visited:
            misses.append(i)
    return misses


records = released(SPATIAL + "spatial_matrix_v4.json")["rows"]
lookup = {sig(r): r for r in records}
assert len(records) == len(lookup)
cases = []
for k, a in sorted(lookup.items()):
    city, mode, kind, radius = k
    if kind != "absorb":
        continue
    e = lookup[city, mode, "edge", radius]
    for key in ("cohort_sha256", "costs_sha256", "zP"):
        assert a["baseline"][key] == e["baseline"][key]
    assert all(a[l] == e[l] for l in ("cost", "r", "queries", "R"))
    assert a["selected_plan_optimality_certified"]
    if e["selected_plan_optimality_certified"]:
        price = e["model_optimum"]
        plan = set(e["selected_sites"])
    else:
        extra = released("verification/rotterdam_edge.json")
        assert (city, mode, radius) == ("Rotterdam", "Prox", 50)
        assert all(extra[key] == e["baseline"][key] for key in ("cohort_sha256", "costs_sha256"))
        price = extra["cost"]
        plan = set(extra["selected_sites"])
    assert a["model_optimum"] <= price
    item = {
        "city": city,
        "mode": mode,
        "R": radius,
        "physical_cost": a["baseline"]["zP"],
        "absorption_cost": a["model_optimum"],
        "edge_drop_cost": price,
        "absorption_total": a["net_cost"],
        "absorption_misses": a["physical_leaks"],
    }
    assert item["absorption_total"] == item["absorption_cost"] + a["minimum_repair"]
    assert a["net_interval"] == [a["net_cost"]] * 2
    if price == a["model_optimum"]:
        row, (P, qs, costs, base, A, map_A, _) = build(k)
        _, (_, eqs, ecosts, _, D, map_D, _) = build((city, mode, "edge", radius))
        assert list(qs) == list(eqs) and list(costs) == list(ecosts) and list(map_A) == list(map_D)
        trips = [(map_A[s], map_A[t], w) for s, t, w in qs]
        assert len(trips) == a["queries"]
        assert not reversed_search(D, trips, plan)
        for method, selected in [("edge", plan), ("absorption", set(a["selected_sites"]))]:
            assert sum(costs[s] for s in selected) == price
            assert not reversed_search(A, trips, selected, exempt=True)
            missed = reversed_search(P, qs, selected)
            assert missed == ([] if method == "edge" else a["physical_leak_od_indices"])
            item[method + "_list_on_physical_missed_OD_indices"] = missed
    cases.append(item)
matches = [x for x in cases if x["absorption_cost"] == x["edge_drop_cost"]]
loss = [x for x in matches if x["absorption_list_on_physical_missed_OD_indices"]]
cheaper = [x for x in cases if x["absorption_cost"] < x["edge_drop_cost"]]
comparison = {
    "before": len(cheaper),
    "after_higher": sum(x["absorption_total"] > x["edge_drop_cost"] for x in cheaper),
    "after_equal": sum(x["absorption_total"] == x["edge_drop_cost"] for x in cheaper),
    "after_lower": sum(x["absorption_total"] < x["edge_drop_cost"] for x in cheaper),
}
deltas = sorted(x["absorption_total"] - x["edge_drop_cost"] for x in cheaper)
assert len(deltas) == comparison["before"] and len(deltas) % 2 == 0
mid = len(deltas) // 2
comparison["repaired_minus_edge_drop"] = {
    "minimum": deltas[0],
    "median": (deltas[mid - 1] + deltas[mid]) / 2,
    "maximum": deltas[-1],
    "sum_over_runs": sum(deltas),
    "individual_differences_sorted": deltas,
}
alarms = {}
for k, a in sorted(lookup.items()):
    city, mode, kind, radius = k
    if kind not in ("nearest", "both"):
        continue
    row, (P, qs, costs, base, A, idx, _) = build(k)
    plan = set(row["selected_sites"])
    mapped = [(idx[s], idx[t], d) for s, t, d in qs]
    flags = set(reversed_search(A, mapped, plan, True))
    leaks = set(reversed_search(P, qs, plan))
    assert not reversed_search(A, mapped, plan, False)
    assert len(flags) == row["exempt_coarse_uncovered"]
    assert len(leaks & flags) == row["endpoint_dependent_false_secure"]
    assert leaks == set(row["physical_leak_od_indices"])
    bucket = alarms.setdefault(
        kind, {"tested": 0, "flagged": 0, "misses": 0, "hits": 0, "false_alarms": 0}
    )
    bucket["tested"] += len(qs)
    bucket["flagged"] += len(flags)
    bucket["misses"] += len(leaks)
    bucket["hits"] += len(flags & leaks)
    bucket["false_alarms"] += len(flags - leaks)

# Selected witnesses, not an exhaustive enumeration of optimal deployments.
from public_case import costs_for, hub_graph, m, sample_grid

(x,) = [
    r
    for r in released("results/suite1_core/exp2_maxcov_equal_v4.json")["rows"]
    if r["spec"]["city"] == "Rotterdam"
    and r["spec"]["regime"] == "Esc"
    and r["spec"]["cost"] == "Unit"
    and r["spec"]["seed"] == 20261131
    and r["budget"]["value"] == 2
]
P, _ = m.pc.physical("Rotterdam", x["spec"]["radius"])
Q = hub_graph(P)
qs = sample_grid(P, "Esc", 25, 20261131)
costs = costs_for(P, "Unit", 20261131)
assert m.pc.digest(qs) == x["od_sha256"] and m.pc.digest(costs) == x["costs_sha256"]
assert x["jointly_certified"] and all(
    x["runs"][k]["objective"] == x["runs"][k]["bound"] for k in ["Hub-Opt", "PACE-Opt"]
)
rotterdam = []
for plan in [{6904, 7494}, {5439, 7359}, {6904, 9043}]:
    nc = sum(costs[s] for s in plan)
    cv = [len(qs) - len(reversed_search(g, qs, plan)) for g in (Q, P)]
    assert nc == x["budget"]["value"] and cv[0] == x["runs"]["Hub-Opt"]["objective"]
    same = m.pc.digest(sorted(plan)) == x["runs"]["Hub-Opt"]["physical_replay"]["plan_sha256"]
    rotterdam.append(
        {
            "sites": sorted(plan),
            "budget": nc,
            "hub": cv[0],
            "physical": cv[1],
            "recorded": same,
            "physical_optimum": x["runs"]["PACE-Opt"]["objective"],
        }
    )
assert sum(c["recorded"] for c in rotterdam) == 1
# Spending a residual budget can improve physical coverage while keeping the old hub plan.
(rec,) = [
    r
    for r in released("results/suite1_core/exp2_maxcov_equal_v4.json")["rows"]
    if r["spec"]["city"] == "Rotterdam"
    and r["spec"]["regime"] == "Esc"
    and r["spec"]["cost"] == "Hetero"
    and r["spec"]["seed"] == 20261130
    and r["budget"]["value"] == 2
]
assert rec["spec"]["radius"] == x["spec"]["radius"] and rec["graphml_sha256"] == x["graphml_sha256"]
qs = sample_grid(P, "Esc", 25, rec["spec"]["seed"])
costs = costs_for(P, "Hetero", rec["spec"]["seed"])
assert (m.pc.digest(qs), m.pc.digest(costs)) == (rec["od_sha256"], rec["costs_sha256"])
assert rec["jointly_certified"]
budget = {}
for title, plan in [("returned", {5751}), ("completed", {5751, 7359}), ("physical", {7502, 9745})]:
    cost = sum(costs[s] for s in plan)
    assert cost <= rec["budget"]["value"]
    hub, phys = [sorted(set(range(len(qs))) - set(reversed_search(g, qs, plan))) for g in (Q, P)]
    method = "PACE-Opt" if title == "physical" else "Hub-Opt"
    run = rec["runs"][method]
    assert run["objective"] == run["bound"] == len(phys if method == "PACE-Opt" else hub)
    fingerprint = m.pc.digest(sorted(plan))
    recovered = fingerprint == run["physical_replay"]["plan_sha256"]
    if title != "completed":
        assert recovered and cost == run["physical_replay"]["cost"]
    budget[title] = {
        "sites": sorted(plan),
        "cost": cost,
        "hub_pairs": len(hub),
        "original_pairs": len(phys),
        "hub_indices": hub,
        "original_indices": phys,
        "stored_list_digest": recovered,
    }
assert set(budget["returned"]["sites"]) < set(budget["completed"]["sites"])
policy = {
    "before_misses": sum(v["absorption_misses"] for v in cases),
    "avoided_misses": sum(len(v["absorption_list_on_physical_missed_OD_indices"]) for v in matches),
    "avoided_addition_cost": sum(v["absorption_total"] - v["edge_drop_cost"] for v in matches),
    "residual_misses": sum(v["absorption_misses"] for v in cheaper),
    "residual_costlier_misses": sum(
        v["absorption_misses"] > 0 and v["absorption_cost"] > v["physical_cost"] for v in cheaper
    ),
}
assert policy["before_misses"] == policy["avoided_misses"] + policy["residual_misses"]
print(
    json.dumps(
        {
            "compared": len(cases),
            "same_cost": len(matches),
            "cheaper_cases": comparison,
            "endpoint": alarms,
            "examples_Rotterdam": rotterdam,
            "unused_budget": budget,
            "edge_drop_in_ties": policy,
            "same_cost_with_different_coverage": len(loss),
            "of_these_above_physical_optimum": sum(
                x["physical_cost"] < x["absorption_cost"] for x in loss
            ),
            "comparisons": cases,
        },
        indent=2,
    )
)
