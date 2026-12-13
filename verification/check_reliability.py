"""Reconstruct the directed graphs, verify selected designs and check route bounds.

All input keys and the original time limits come from the unmodified matrix.
Every lower bound must be justified by integer arithmetic on the stored
paths and complete case splits. No solver status is accepted as evidence.
"""
import argparse
from collections import Counter
from fractions import Fraction
from functools import lru_cache
import gzip
import hashlib
from itertools import product
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FOLDER = HERE / "reliability"
SEED = 20261130
MODES = ("P_port", "P_site", "Q_site")
MATRIX = ROOT / "results/suite3_reliability/reliability_matrix_v4.json"
os.environ["PACE_BASE"] = str(ROOT)
sys.path[:0] = [str(ROOT), str(ROOT / "suites/suite3_reliability")]
from pilot_full_cities import inputs
from production_evidence import digest
from pace_opt.abstract_graph import Graph
from audit import Replay

# Each line specifies: RHS, coefficients on the classes 2, 3, 4, 6,
# maximum numbers of exceptional sites in those classes, and decrement.
# The sixth line is the original transformed demand.
TYPES = (
    (1, (1, 1, 1, 1), (2, 0, 0, 0), 1),
    (2, (1, 1, 2, 2), (1, 0, 0, 0), 1),
    (1, (1, 1, 1, 1), (1, 1, 0, 0), 1),
    (4, (2, 2, 3, 4), (2, 0, 0, 0), 1),
    (3, (1, 2, 2, 3), (0, 1, 0, 0), 1),
    (6, (2, 3, 4, 6), (0, 0, 0, 0), 0),
    (2, (1, 2, 2, 2), (0, 1, 0, 0), 2),
    (2, (1, 1, 1, 2), (0, 0, 0, 0), 0),
    (1, (1, 1, 1, 1), (0, 0, 1, 0), 1),
)
CLASSES = (2, 3, 4, 6)


def validate_rows():
    # Three encounters suffice. Check short products against both scores.
    misses = {3: Fraction(7, 20), 5: Fraction(1, 5), 7: Fraction(1, 10)}
    for length in range(4):
        for reads in product(misses, repeat=length):
            escape = Fraction(1)
            for s in reads:
                escape *= misses[s]
            assert (escape <= Fraction(1, 20)) == (sum(reads) >= 9)
            assert (sum(reads) >= 9) == (sum((s + 1) // 2 for s in reads) >= 6)
    # Every feasible subset contains a feasible subset of at most three
    # distinct columns because each nonzero coefficient is at least two.
    for counts in product(range(4), repeat=4):
        if sum(k * n for k, n in zip(CLASSES, counts)) < 6:
            continue
        for b, w, limits, dec in TYPES:
            assert all(i >= dec or not j for i, j in zip(w, limits))
            # Worst possible choice of exceptional sites in a purchased subset.
            assert sum(i * n - dec * min(n, j) for n, i, j in zip(counts, w, limits)) >= b


def cases():
    rows = json.loads(MATRIX.read_text())["rows"]
    out = {(r["city"], r["radius"], r["regime"], r["target"], m): r
           for r in rows for m in MODES if r[m]["status"] == "time_limit"}
    assert len(rows) == 24 and len(out) == 17 and all(k[1] == 20 for k in out)
    return out


@lru_cache(maxsize=1)
def graphs(city, radius, regime):
    cost = "Unit" if regime == "Esc" else "Hetero"
    g, h, sampled, _, costs, info = inputs((city, radius, "full_road", regime, cost, None), SEED, 25)
    scores = [(3, 5, 7)[int(hashlib.sha256(f"read:{SEED}:{a}".encode()).hexdigest(), 16) % 3]
              for a in range(len(costs))]
    keys = dict(graphml_sha256=info["graphml_sha256"], OD_sha256=digest(sampled),
                costs_sha256=digest(costs), score_sha256=digest(scores))
    qs = [(s, t) for s, t, _ in sampled]
    assert len(qs) == 25 and len(g.site_ports) == len(costs) and all(c > 0 for c in costs)
    assert all(len(L) <= 1 for L in g.labels)
    assert all(not g.labels[v] for pair in qs for v in pair)
    # Keep the explicit hub graph h for independent replay. The unbounded
    # distinct-site master may identify all ports of each single owner.
    junction = [v for v, labels in enumerate(g.labels) if not labels]
    idx = dict(zip(junction, range(len(junction))))
    qports = [(len(junction) + a,) for a in range(len(costs))]
    ids = [qports[L[0]][0] if L else idx[v] for v, L in enumerate(g.labels)]
    q = Graph.create(len(junction) + len(costs), ((ids[u], ids[v]) for u, v in g.edges()), qports)
    pairs = [(ids[s], ids[t]) for s, t in qs]
    return g, h, qs, q, pairs, costs, scores, keys


def replay(g, h, qs, q, pairs, scores, plan, target, mode):
    w, tau = (scores, 9) if target == "p95" else ([1] * len(scores), 2)
    def test(G, trips, distinct):
        rep = Replay(G, trips, set(plan))
        fail = [j for j, pair in enumerate(rep.queries) if rep.minimum(pair, w, distinct, tau) < tau]
        return fail, rep
    f1, rep = test(g, qs, False)
    f2, _ = test(g, qs, True)
    f3, _ = test(h, qs, True)
    compact, _ = test(q, pairs, True)
    assert not f1 and set(f1) <= set(f2) <= set(f3) and f3 == compact
    assert not dict(zip(MODES, (f1, f2, f3)))[mode]
    audit = dict(P_port=f1, P_site=f2, Q_site=f3)
    if target == "p95" and mode == "P_port":
        p = rep.worst_probability(w)
        assert Fraction(p["port"]) <= Fraction(1, 20)
        assert (Fraction(p["site"]) > Fraction(1, 20)) == bool(f2)
        audit["worst_escape"] = {k: p[k] for k in ("port", "site")}
    return audit


def path_rows(data, G, queries, scores):
    target, mode = data["case"][-2:]
    assert mode in MODES
    b = {"k2": 2, "p95": 6}[target]
    w = [1 if b == 2 else (s + 1) // 2 for s in scores]
    rows = []
    for j, walk in data["paths"]:
        assert type(j) is int and 0 <= j < len(queries)
        assert (walk[0], walk[-1]) == queries[j]
        assert all(type(v) is int and 0 <= v < len(G.adj) for v in walk)
        assert all(v in G.adj[u] for u, v in zip(walk, walk[1:]))
        multiplicity = Counter(a for v in walk for a in G.labels[v])
        row = tuple(sorted((a, min(b, w[a] * (n if mode == "P_port" else 1)))
                           for a, n in multiplicity.items()))
        assert row and sum(v for _, v in row) >= b
        rows.append((row, b))
    return rows


def line(base, choice):
    if not choice:
        return base
    row, threshold = base
    k, *excluded = choice
    assert threshold == 6 and type(k) is int and 0 <= k < len(TYPES)
    b, coeff, cap, dec = TYPES[k]
    classes = {a: CLASSES.index(w) for a, w in row}
    S = frozenset(excluded)
    assert len(S) == len(excluded) and all(type(a) is int and a in classes for a in S)
    num = Counter(classes[a] for a in S)
    assert all(num[i] <= cap[i] for i in range(4))
    out = tuple((a, val) for a, i in classes.items() if (val := coeff[i] - dec * (a in S)) > 0)
    return out, b


def arithmetic(data, base, costs):
    scale = data["scale"]
    assert type(scale) is int and scale > 0
    value = 0
    load = Counter()
    extra = {}
    for i, choice, m in data["terms"]:
        assert type(m) is int and m > 0 and type(i) is int and 0 <= i < len(base)
        row, b = line(base[i], choice)
        if b != base[i][1]:
            extra[row, b] = None
        value += b * m
        for a, w in row:
            load[a] += m * w
    # Overloads are charged at the binary upper bound x_a <= 1.
    value -= sum(max(0, v - scale * costs[a]) for a, v in load.items())
    return -(-value // scale), list(extra)


def tree_bound(data, base, costs):
    """Recheck conditional weighted sums on a complete binary case split."""
    assert data["lines"] and data["tree"]
    lines = []
    for i, choice in data["lines"]:
        assert type(i) is int and 0 <= i < len(base)
        lines.append(line(base[i], choice))
    scale = data["scale"]
    assert type(scale) is int and scale > 0

    def visit(node, bought, excluded):
        if type(node) is dict:
            if set(node) == {"zero"}:
                i = node["zero"]
                assert type(i) is int and 0 <= i < len(lines)
                row, b = lines[i]
                assert sum(w for a, w in row if a not in excluded) < b
                return sum(costs) + 1, 1
            assert set(node) == {"site", "buy", "skip"}
            a = node["site"]
            assert type(a) is int and 0 <= a < len(costs) and a not in bought | excluded
            left, n = visit(node["buy"], bought | {a}, excluded)
            right, m = visit(node["skip"], bought, excluded | {a})
            return min(left, right), n + m
        assert type(node) is list
        total = scale * sum(costs[a] for a in bought)
        load = Counter()
        for i, weight in node:
            assert type(i) is int and 0 <= i < len(lines) and type(weight) is int and weight > 0
            row, b = lines[i]
            total += weight * b
            for a, w in row:
                if a in bought:
                    total -= weight * w
                elif a not in excluded:
                    load[a] += weight * w
        total -= sum(max(0, v - scale * costs[a]) for a, v in load.items())
        return -(-total // scale), 1

    return visit(data["tree"], frozenset(), frozenset())


def check(data, prior):
    key = tuple(data["case"])
    assert key in prior
    original = prior[key]
    city, radius, regime, target, mode = key
    g, h, qs, q, pairs, costs, scores, keys = graphs(city, radius, regime)
    assert keys == original["input"] == data["input"]
    plan = data["selected"]
    assert plan == sorted(set(plan)) and all(type(a) is int and 0 <= a < len(costs) for a in plan)
    price = sum(costs[a] for a in plan)
    assert price == data["upper"]
    audit = replay(g, h, qs, q, pairs, scores, plan, target, mode)
    base = path_rows(data, q if mode == "Q_site" else g, pairs if mode == "Q_site" else qs, scores)
    assert base
    root, extra = arithmetic(data, base, costs)
    leaves = 0
    if "tree" in data:
        assert not data["terms"]
        root, leaves = tree_bound(data, base, costs)
    chosen = set(plan)
    assert all(sum(w for a, w in row if a in chosen) >= rhs for row, rhs in base + extra)
    bound = data["lower"]
    assert type(bound) is int and root == bound <= price
    old_l, old_u = original["cost_bounds"][mode]
    assert old_l <= bound and (old_u is None or price <= old_u)
    tag = "branch arithmetic" if leaves else "arithmetic"
    print(f"{key}: {len(base)} paths, arithmetic {root}, interval [{bound}, {price}], {tag}", flush=True)
    return dict(case=list(key), lower=bound, upper=price, arithmetic=root, method=tag,
                paths=len(base), leaves=leaves, selected_sha256=digest(plan), replay=audit,
                certificate_sha256=digest(data))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--case", type=int, action="append", help="one-based index in summary.json, repeatable")
    opt = p.parse_args()
    if not __debug__:
        raise SystemExit("Run with Python assertions enabled.")
    validate_rows()
    prior = cases()
    summary = json.loads((FOLDER / "summary.json").read_text())
    assert len(summary) == len(prior) and {tuple(r["case"]) for r in summary} == set(prior)
    use = set(opt.case or range(1, len(summary) + 1))
    assert use and use <= set(range(1, len(summary) + 1))
    closed = 0
    for i, ref in enumerate(summary, 1):
        if i not in use:
            continue
        with gzip.open(FOLDER / f"case{i:02}.json.gz", "rt") as stream:
            data = json.load(stream)
        assert tuple(data["case"]) == list(prior)[i-1]
        result = check(data, prior)
        assert result == ref
        closed += result["lower"] == result["upper"]
    print(f"{len(use)} plans and bounds verified, {closed} exact prices and {len(use) - closed} intervals.")


if __name__ == "__main__":
    main()
