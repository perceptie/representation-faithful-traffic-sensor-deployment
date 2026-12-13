"""Independent S3 certificate check. Run with -B and optional one-based case numbers, e.g. 10 14."""
import argparse
from collections import Counter, defaultdict, deque
from fractions import Fraction as F
import gzip
from hashlib import sha256
from itertools import combinations_with_replacement, product
import json
from math import ceil, prod
from pathlib import Path
import sys

PUBLIC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PUBLIC))
from pilot_full_cities import inputs  # only shared reconstruction entry point

MISS = {3: F(7, 20), 5: F(1, 5), 7: F(1, 10)}
UNIT = {3: 2, 5: 3, 7: 4}
MODES = ("P_port", "P_site", "Q_site")
ALLOW = [(2, 2), (2,), (2, 3), (2, 2), (3,), (), (3,), (), (4,)]
RHS = (1, 2, 1, 4, 3, 6, 2, 2, 1)


def coefficient(k, t, discounted):
    half = (t + 1) // 2
    v = (1, (t + 2) // 3, 1, (2*t + 2) // 3, half, t, min(2, half), 1 + (t == 6), 1)[k]
    return v - discounted * (2 if k == 6 else 1)


def lemmas():
    # Any sequence of three encounters meets the target. Any feasible support
    # contains a feasible set of <=3 columns; enumerate each discount placement.
    for n in range(4):
        for rr in combinations_with_replacement(MISS, n):
            assert (prod(map(MISS.get, rr)) <= F(1, 20)) == (sum(rr) >= 9) == (sum(map(UNIT.get, rr)) >= 6)
        for tt in combinations_with_replacement((2, 3, 4, 6), n):
            for flags in product((0, 1), repeat=n):
                discounts = Counter(t for t, f in zip(tt, flags) if f)
                for k, allowed in enumerate(ALLOW):
                    if discounts <= Counter(allowed):
                        v = [coefficient(k, t, f) for t, f in zip(tt, flags)]
                        assert all(x >= 0 for x in v) and (sum(tt) < 6 or sum(v) >= RHS[k])


def index(i, seq):
    assert type(i) is int and 0 <= i < len(seq), i
    return seq[i]


def rows(d, adj, owner, od, score, bought):
    target, mode = d["case"][-2:]
    tau = {"k2": 2, "p95": 6}[target]
    base = []
    for j, path in d["paths"]:
        assert path and [path[0], path[-1]] == list(index(j, od))
        counts = Counter(index(v, owner) for v in path)
        counts.pop(None, None)
        assert all(y in adj[x] for x, y in zip(path, path[1:])), j
        r = {}
        for a, n in counts.items():
            w = UNIT[score[a]] if tau == 6 else 1
            r[a] = min(tau, w * (n if mode == "P_port" else 1))
        assert sum(r.get(a, 0) for a in bought) >= tau
        base.append(r)

    def derive(i, choice):
        r = index(i, base)
        assert type(choice) is list
        if not choice:
            return r, tau
        k, *exc = choice
        cap = index(k, ALLOW)
        assert tau == 6 and len(set(exc)) == len(exc) and all(type(a) is int for a in exc)
        assert Counter(r[a] for a in exc) <= Counter(cap)
        line = {a: coefficient(k, t, a in exc) for a, t in r.items()}
        assert sum(line.get(a, 0) for a in bought) >= RHS[k]
        return line, RHS[k]

    if "tree" in d:
        assert d["terms"] == [] and d["lines"]
        return [derive(*line) for line in d["lines"]], d["tree"]
    assert d["terms"] and "lines" not in d
    return ([derive(i, c) for i, c, _ in d["terms"]],
            [[i, term[2]] for i, term in enumerate(d["terms"])])


def bound(lines, tree, costs, scale):
    assert type(scale) is int and scale > 0
    todo, values, dead, mass = [(tree, {})], [], 0, F()
    while todo:
        node, fixed = todo.pop()
        if isinstance(node, dict) and "site" in node:
            assert set(node) == {"site", "buy", "skip"}
            a = node["site"]
            index(a, costs)
            assert a not in fixed
            todo.extend((node[key], fixed | {a: x}) for key, x in (("buy", 1), ("skip", 0)))
            continue
        mass += F(1, 2**len(fixed))
        if isinstance(node, dict):
            assert set(node) == {"zero"}
            r, b = index(node["zero"], lines)
            assert sum(w * fixed.get(a, 1) for a, w in r.items()) < b
            dead += 1
            continue
        assert type(node) is list
        # Minimise D*c*x + sum m*(b-A*x) independently per coordinate.
        reduced = {a: scale * costs[a] for a in fixed}
        constant = 0
        for i, m in node:
            assert type(m) is int and m > 0
            r, b = index(i, lines)
            constant += b*m
            for a, w in r.items():
                reduced[a] = reduced.get(a, scale*costs[a]) - m*w
        values.append(F(constant + sum(v * fixed.get(a, int(v < 0)) for a, v in reduced.items()), scale))
    assert mass == 1 and values
    return min(values), len(values), dead


def maps(g, h, n):
    # Reconstruct ownership from ports. Terminals are unowned and retain IDs.
    r, v = g.nroad, len(g.adj)
    owner = [None] * v
    assert len(g.site_ports) == n and len(h.adj) == v+n
    for a, ps in enumerate(g.site_ports):
        assert ps and set(h.adj[v+a]) == set(ps) and h.labels[v+a] == (a,)
        for p in ps:
            assert r <= p < v and owner[p] is None
            owner[p] = a
    q = [set() for _ in range(r+n)]
    ids = [i if a is None else r+a for i, a in enumerate(owner)]
    for u, a in enumerate(owner):
        assert (a is None) == (u < r)
        assert g.labels[u] == h.labels[u] == (() if a is None else (a,))
        assert set(h.adj[u]) == set(g.adj[u]) | (set() if a is None else {v+a})
        q[ids[u]].update(ids[w] for w in g.adj[u] if ids[w] != ids[u])
    # Explicit hubs carry no charge here. Only physical ports count.
    return (g.adj, owner), (h.adj, owner + [None]*n), (q, [None]*r + list(range(n)))


def replay(adj, owner, od, plan, scores, p95, distinct):
    # Reverse fixed point on the raw arcs: one bit per first paid port or
    # reachable destination. Destinations do not stop other OD walks.
    rev = [[] for _ in adj]
    for u, row in enumerate(adj):
        for v in row:
            rev[v].append(u)
    ports = [v for v, a in enumerate(owner) if a in plan]
    bits = [0]*len(adj)
    for i, v in enumerate(ports):
        bits[v] = 1 << i
    for j, (_, t) in enumerate(od):
        bits[t] |= 1 << (len(ports)+j)
    queue = deque(v for v, x in enumerate(bits) if x)
    while queue:
        v = queue.popleft()
        for u in rev[v]:
            if owner[u] not in plan and bits[v] & ~bits[u]:
                bits[u] |= bits[v]
                queue.append(u)
    after = [0]*len(ports)
    for i, v in enumerate(ports):
        for u in adj[v]:
            after[i] |= bits[u]
    # Explore every relevant history, coalescing exits of equal states.
    paid = (1 << len(ports))-1
    codes = {a: 1 << i if distinct else 0 for i, a in enumerate(sorted(plan))}
    frontier = {(j, 0, 0, F(1)): bits[s] for j, (s, _) in enumerate(od)}
    seen, leaks, rational, worst = defaultdict(int), set(), set(), F()
    tau = 9 if p95 else 2
    while frontier:
        nxt = defaultdict(int)
        for key, mask in frontier.items():
            j, used, val, prob = key
            if mask >> (len(ports)+j) & 1:
                worst = max(worst, prob)
                if val < tau:
                    leaks.add(j)
                if prob > F(1, 20):
                    rational.add(j)
                continue  # stopping here dominates any extension
            if val >= tau and prob <= worst and (not p95 or prob <= F(1, 20)):
                continue
            remaining = mask & paid & ~seen[key]
            seen[key] |= remaining
            while remaining:
                i = remaining.bit_length()-1
                remaining ^= 1 << i
                a = owner[ports[i]]
                s, bit = scores[a], codes[a]
                state = key if bit & used else (j, used | bit, val + (s if p95 else 1), prob * MISS[s])
                nxt[state] |= after[i]
        frontier = nxt
    assert not p95 or leaks == rational
    return sorted(leaks), str(worst)


def digest(x):
    return sha256(json.dumps(x, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def check(path, number):
    raw = path.read_bytes()
    d = json.loads(gzip.decompress(raw))
    matrix = (PUBLIC / "results/suite3_reliability/reliability_matrix_v4.json").read_bytes()
    assert sha256(matrix).hexdigest() == "2d83f153d00a96feead84270910b9edc8879de9bd737818dc62cfa5d1d7a0cb0"
    prior = [(r, m) for r in json.loads(matrix)["rows"] for m in MODES if r[m]["status"] == "time_limit"]
    r, mode = index(number-1, prior)
    city, radius, regime, target, model = d["case"]
    assert d["case"] == [r["city"], r["radius"], r["regime"], r["target"], mode]
    seed = 20261130
    spec = (city, radius, "full_road", regime, {"Esc": "Unit", "Prox": "Hetero"}[regime], None)
    g, h, sampled, _, costs, meta = inputs(spec, seed, 25)
    assert all(type(c) is int and c > 0 for c in costs)
    # 256 == 1 mod 3, so byte sum independently implements the big-endian assignment.
    scores = [tuple(MISS)[sum(sha256(f"read:{seed}:{a}".encode()).digest()) % 3] for a in range(len(costs))]
    assert d["input"] == r["input"] == dict(graphml_sha256=meta["graphml_sha256"], OD_sha256=digest(sampled),
                                            costs_sha256=digest(costs), score_sha256=digest(scores))
    od = [(s, t) for s, t, _ in sampled]
    assert len(od) == 25 and all(0 <= v < g.nroad for p in od for v in p)
    p, hub, q = maps(g, h, len(costs))
    plan = set(d["selected"])
    assert sorted(plan) == d["selected"] and type(d["upper"]) is type(d["lower"]) is int
    assert sum(index(a, costs) for a in plan) == d["upper"]
    lines, tree = rows(d, *(q if model == "Q_site" else p), od, scores, plan)
    raw_bound, leaves, dead = bound(lines, tree, costs, d["scale"])
    old_l, old_u = r["cost_bounds"][model]
    assert old_l <= d["lower"] == ceil(raw_bound) <= d["upper"] and (old_u is None or d["upper"] <= old_u)
    audit = [replay(*graph, od, plan, scores, target == "p95", i != 0) for i, graph in enumerate((p, p, hub, q))]
    assert audit[2] == audit[3] and not audit[MODES.index(model)][0]
    assert set(audit[0][0]) <= set(audit[1][0]) <= set(audit[2][0])
    assert F(audit[0][1]) <= F(audit[1][1]) <= F(audit[2][1])
    print(json.dumps(dict(case=d["case"], sha256=sha256(raw).hexdigest(), selected=digest(d["selected"]),
                          paths=len(d["paths"]), lines=len(lines), weighted=leaves, zero=dead,
                          bound=str(raw_bound), interval=[ceil(raw_bound), d["upper"]],
                          replay=dict(zip((*MODES, "quotient"), audit)))), flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", nargs="*", type=int, default=list(range(1, 18)))
    parser.add_argument("--folder", type=Path, default=PUBLIC / "verification/reliability")
    args = parser.parse_args()
    lemmas()
    for number in args.cases:
        check(args.folder / f"case{number:02}.json.gz", number)
