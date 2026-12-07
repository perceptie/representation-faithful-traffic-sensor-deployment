"""Predefined sampling on artificial lattices, independent of hub outcomes."""

import hashlib
import heapq
from math import hypot
from random import Random

from .abstract_graph import reach


def costs_for(graph, regime="Unit", seed=0):
    if regime == "Unit":
        return [1] * len(graph.site_ports)
    if regime == "Port":
        return [len(ps) + 1 for ps in graph.site_ports]
    if regime == "Hetero":
        return [
            1 + int.from_bytes(hashlib.sha256(f"{seed}:{a}".encode()).digest(), "big") % 10
            for a in range(len(graph.site_ports))
        ]
    raise ValueError("Unknown cost regime")


def distances_from(adj, s, limit=float("inf")):
    result = {s: 0.0}
    queue = [(0.0, s)]
    while queue:
        d, u = heapq.heappop(queue)
        if d != result[u]:
            continue
        for v, length in adj[u]:
            nd = d + length
            if nd <= limit and nd < result.get(v, float("inf")):
                result[v] = nd
                heapq.heappush(queue, (nd, v))
    return result


def sample_grid(graph, regime, count, seed, *, require_interceptable=False):
    """Sample without replacement from eligible ordered pairs.

    Esc uses fractions of the maximum radius about the centroid. Prox uses
    inclusive directed path distance. Sampling pairs uniformly by rejection
    avoids the bias of drawing a uniform origin followed by an eligible target.
    """
    if count < 0 or regime not in ("Unif", "Esc", "Prox"):
        raise ValueError("Invalid grid workload")
    rng = Random(seed)
    nodes = list(range(graph.nroad))
    starts = ends = nodes
    if regime == "Esc":
        cx, cy = (sum(p[j] for p in graph.coordinates) / len(nodes) for j in (0, 1))
        radial = [hypot(x - cx, y - cy) for x, y in graph.coordinates]
        r = max(radial)
        starts = [v for v, d in enumerate(radial) if d <= 0.3 * r]
        ends = [v for v, d in enumerate(radial) if d >= 0.8 * r]
    targets = set()
    cache = {}
    unseen = {}
    blocked = {p for ps in graph.site_ports for p in ps} if require_interceptable else set()

    def eligible(s, t):
        if s == t:
            return False
        if require_interceptable:
            if s not in unseen:
                unseen[s] = {v for v in reach(graph.adj, s, blocked) if v < graph.nroad}
            if t in unseen[s]:
                return False
        if s not in cache:
            cache[s] = (
                distances_from(graph.distances, s, 2000.0) if regime == "Prox" else
                set(distances_from(graph.distances, s)) if graph.distances else
                {v for v in reach(graph.adj, s) if v < graph.nroad}
            )
        return 300.0 <= cache[s].get(t, float("inf")) <= 2000.0 if regime == "Prox" else t in cache[s]

    if len(starts) * len(ends) < count:
        raise ValueError("Insufficient candidate pairs")
    for _ in range(max(200, 30 * count)):
        if len(targets) == count:
            break
        s, t = rng.choice(starts), rng.choice(ends)
        if eligible(s, t):
            targets.add((s, t))
    if len(targets) < count:
        rem = [(s, t) for s in starts for t in ends if (s, t) not in targets and eligible(s, t)]
        if len(rem) < count - len(targets):
            raise ValueError("Insufficient eligible distinct pairs")
        targets.update(rng.sample(rem, count - len(targets)))
    return [(s, t, 1) for s, t in sorted(targets)]
