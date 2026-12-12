"""Exhaustive tests for the owner-set theorem and the OD-specific criterion.
Python 3.9+. Labels are two-bit masks. Simple paths suffice for both scores.
"""
from itertools import permutations, product
from math import inf

ARCS = list(permutations(range(3), 2))
PARTITIONS = [(0, 1, 2), (0, 0, 1), (0, 1, 0), (0, 1, 1), (0, 0, 0)]
OWNERS = [(0, 0, 0), (1, 1, 0), (1, 1, 2), (3, 3, 1), (3, 3, 3),
          (1, 1, 3), (0, 0, 3)]


def routes(owner, edges):
    """Return (support, length) pairs on all simple paths including singletons."""
    paths = {(u, v): set() for u in owner for v in owner}
    def visit(s, u, seen, support, length):
        paths[s, u].add((support, length))
        for a, b, w in edges:
            if a == u and b not in seen:
                visit(s, b, seen | {b}, support | owner[b], length + w)
    for v in owner:
        visit(v, v, {v}, owner[v], 0)
    return paths


def profile(paths):
    # Feasibility under every plan, then site scores under nonnegative prices.
    out = []
    for cap in (0, 1, 2, inf):
        masks = {m for m, d in paths if d <= cap}
        minimal = {m for m in masks if not any(a != m and a & m == a for a in masks)}
        hits = tuple(all(m & s for m in masks) for s in range(4))
        scores = tuple(min(((a if m & 1 else 0) + (b if m & 2 else 0)
                            for m in masks), default=inf)
                       for a, b in product((0, 1, 3), repeat=2))
        out.append((minimal, hits, scores))
    return out


def test():
    counts = [0, 0, 0, 0]
    for weights in product((-1, 0, 1), repeat=6):
        edges = [(u, v, w) for (u, v), w in zip(ARCS, weights) if w >= 0]
        for own in OWNERS:
            base = routes(dict(enumerate(own)), edges)
            for part in PARTITIONS:
                if any(own[u] != own[v] and part[u] == part[v] for u, v in ARCS):
                    continue
                contracted = routes(dict(zip(part, own)),
                                    [(part[u], part[v], w) for u, v, w in edges])
                safe = safe_zero = exact = isometry = True
                for (u, v), p in base.items():
                    q = contracted[part[u], part[v]]
                    if part[u] == part[v]:
                        candidates = [d for m, d in p if m | own[u] == own[u]]
                        safe &= bool(candidates)
                        safe_zero &= 0 in candidates
                    for s in range(4):
                        if (own[u] | own[v]) & s:
                            continue
                        left, right = [min((d for m, d in paths if not m & s), default=inf)
                                       for paths in (p, q)]
                        exact &= (left == inf) == (right == inf)
                        isometry &= left == right
                    if p != q:
                        for a, b in zip(profile(p), profile(q)):
                            assert (a[0] == b[0]) == (a[1] == b[1]) == (a[2] == b[2])
                            counts[3] += 1
                assert safe == exact and safe_zero == isometry, (weights, own, part)
                counts[0] += 1
                counts[1] += int(safe)
                counts[2] += int(safe_zero)
    print(dict(zip(("admissible", "reachability", "distance", "OD_cap_comparisons"), counts)))


if __name__ == "__main__":
    test()
