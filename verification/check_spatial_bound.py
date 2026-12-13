"""Verify the follow-up certificate on the Rotterdam Prox 50 m edge-drop case.

The JSON records (zero-based trip index, numerator, ordered vertex list).
All numerators have the same denominator. The checker uses neither HiGHS nor
the search code. Reconstructed inputs are shared with the full spatial replay.
"""
import argparse
from collections import Counter
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
CERT = ROOT / "verification" / "rotterdam_edge.json"
CASE = ("Rotterdam", "Prox", "edge", 50)


def certificate(path=CERT):
    if path == CERT:
        name = str(path.relative_to(ROOT).as_posix())
        manifest = (ROOT / "SHA256SUMS").read_text().splitlines()
        digest, = [d for d, key in (line.split(None, 1) for line in manifest) if key == name]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
    result = json.loads(path.read_text())
    assert tuple(result["case"]) == CASE
    return result


def for_display(row, cert):
    """The reported initial optimum, physical misses and final cost for one row.

    This is a join for plots and tables, not an independent certificate check.
    All original results, times and statuses in the recorded matrix stay intact.
    """
    if row["selected_plan_optimality_certified"]:
        assert row["model_optimum"] == row["solve"]["raw_cost"]
        return row["model_optimum"], row["physical_leaks"], row["net_cost"]
    assert (row["city"], row["regime"], row["kind"], row["R"]) == tuple(cert["case"]) == CASE
    for key in ("costs_sha256", "cohort_sha256"):
        assert row["baseline"][key] == cert[key]
    lo, hi = row["model_optimum_interval"]
    assert lo <= cert["cost"] < hi == row["solve"]["raw_cost"]
    assert row["physical_leaks"] == row["minimum_repair"] == 0
    # For edge drop the selected plan is feasible on the physical graph, as
    # checked separately below. Positive costs make zero repair optimal.
    return cert["cost"], 0, cert["cost"]


def uncovered(graph, queries, plan):
    """Reverse traversal after deleting all vertices monitored by the plan."""
    active = [plan.isdisjoint(labels) for labels in graph.labels]
    incoming = [[] for _ in active]
    for u, adj in enumerate(graph.adj):
        if active[u]:
            for v in adj:
                if active[v]:
                    incoming[v].append(u)
    misses = []
    for j, (s, t, _) in enumerate(queries):
        if not active[s] or not active[t]:
            continue
        seen = {t}
        stack = [t]
        while stack and s not in seen:
            for u in incoming[stack.pop()]:
                if u not in seen:
                    stack.append(u)
                    seen.add(u)
        if s in seen:
            misses.append(j)
    return misses


def verify(cert):
    os.environ["PACE_BASE"] = str(ROOT)
    sys.path[:0] = [str(ROOT / "suites" / "suite2_spatial"), str(ROOT)]
    from public_case import build, m, replay
    row, inputs = build(CASE)
    physical, trips, costs, base, graph, mapping, _ = inputs
    reference = replay(row, inputs)
    assert cert["graphml_sha256"] == m.sha(ROOT / "data" / "cities" / "Rotterdam.graph.graphml")
    assert cert["seed"] == m.pc.SEED
    assert all(type(c) is int and c > 0 for c in costs)
    mapped = [(mapping[s], mapping[t], w) for s, t, w in trips]
    assert row["endpoint"] == "inclusive" and len(trips) == len(mapped) == 25
    plan = set(cert["selected_sites"])
    assert len(plan) == len(cert["selected_sites"])
    assert all(type(a) is int and 0 <= a < len(costs) for a in plan)
    upper = sum(costs[a] for a in plan)
    assert not uncovered(graph, mapped, plan)
    assert not uncovered(physical, trips, plan)
    assert for_display(row, cert) == (upper, 0, upper)
    den = cert["denominator"]
    assert type(den) is int and den > 0
    loads = Counter()
    total = 0
    for j, weight, path in cert["paths"]:
        assert type(j) is int and 0 <= j < len(mapped)
        assert type(weight) is int and weight > 0
        assert path and all(type(v) is int and 0 <= v < len(graph.adj) for v in path)
        assert (path[0], path[-1]) == mapped[j][:2] and len(set(path)) == len(path)
        assert all(v in graph.adj[u] for u, v in zip(path, path[1:]))
        support = set().union(*(graph.labels[v] for v in path))
        assert support & plan
        for a in support:  # charge once per path even if several ports occur
            assert 0 <= a < len(costs)
            loads[a] += weight
        total += weight
    assert all(loads[a] <= c * den for a, c in enumerate(costs))
    lower = (total + den - 1) // den
    assert lower == upper == cert["cost"]
    return dict(case=CASE, initial_interval=row["model_optimum_interval"],
                initial_plan_cost=reference["submitted_cost"], paths=len(cert["paths"]),
                candidate_sites=len(costs), selected_sites=len(plan),
                path_weight=str(Fraction(total, den)), lower=lower, upper=upper,
                selected_sha256=m.pc.digest(sorted(plan)), physical_optimum=base["zP"],
                model_covered=len(mapped), physical_covered=len(trips), repair_cost=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path, default=CERT, help="test another proposed certificate")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Keep assertions enabled")
    print(json.dumps(verify(certificate(args.candidate)), indent=2))
