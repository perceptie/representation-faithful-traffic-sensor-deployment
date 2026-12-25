"""Integer adjacency and independent combinatorial fixtures for optimization experiments."""

from collections import deque
from dataclasses import dataclass
from functools import cached_property
from heapq import heappop, heappush
from math import isfinite
from random import Random

from . import native_traversal


@dataclass(frozen=True)
class Graph:
    adj: tuple
    rev: tuple
    labels: tuple
    site_ports: tuple
    nroad: int = 0
    coordinates: tuple = ()
    distances: tuple = ()

    @classmethod
    def create(cls, n, edges, groups, nroad=0, coordinates=(), distances=()):
        forward, reverse = [set() for _ in range(n)], [set() for _ in range(n)]
        for u, v in edges:
            if not (0 <= u < n and 0 <= v < n):
                raise ValueError("Invalid edge")
            if u != v:
                forward[u].add(v)
                reverse[v].add(u)
        owners = [[] for _ in range(n)]
        groups = tuple(tuple(sorted(set(group))) for group in groups)
        for a, group in enumerate(groups):
            for v in group:
                if not 0 <= v < n:
                    raise ValueError("Invalid port")
                owners[v].append(a)
        return cls(
            tuple(tuple(sorted(row)) for row in forward),
            tuple(tuple(sorted(row)) for row in reverse),
            tuple(map(tuple, owners)),
            groups,
            nroad,
            coordinates,
            distances,
        )

    @cached_property
    def packed_traversal(self):
        return (*native_traversal.packed(self.adj), *native_traversal.packed(self.labels))

    @cached_property
    def monitored(self):
        return bytearray(map(bool, self.labels))

    @cached_property
    def arcs(self):
        return sum(map(len, self.adj))

    def edges(self):
        return ((u, v) for u, row in enumerate(self.adj) for v in row)


def hub_graph(graph):
    n = len(graph.adj)
    edges = list(graph.edges())
    groups = []
    for a, ports in enumerate(graph.site_ports):
        h = n + a
        groups.append((*ports, h))
        for p in ports:
            edges.extend(((p, h), (h, p)))
    return Graph.create(n + len(groups), edges, groups, graph.nroad)


def mask_of(n, vertices):
    if isinstance(vertices, (bytes, bytearray)):
        return vertices
    mask = bytearray(n)
    for v in vertices:
        mask[v] = 1
    return mask


def blocked_ports(graph, plan):
    mask = bytearray(len(graph.adj))
    for a in plan:
        for v in graph.site_ports[a]:
            mask[v] = 1
    return mask


def reach_mask(adj, start, blocked=(), domain=None):
    n = len(adj)
    block = mask_of(n, blocked)
    allow = None if domain is None else mask_of(n, domain)
    seen = bytearray(n)
    if block[start] or (allow is not None and not allow[start]):
        return seen
    seen[start] = 1
    stack = [start]
    while stack:
        for v in adj[stack.pop()]:
            if not seen[v] and not block[v] and (allow is None or allow[v]):
                seen[v] = 1
                stack.append(v)
    return seen


def reach(adj, start, blocked=(), domain=None):
    return {v for v, vis in enumerate(reach_mask(adj, start, blocked, domain)) if vis}


def deleted(graph, plan):
    return {v for a in plan for v in graph.site_ports[a]}


def envelope(graph, s, t, blocked=(), domain=None):
    front = reach_mask(graph.adj, s, blocked, domain)
    return reach(graph.rev, t, blocked, front) if front[t] else set()


def connected(g, s, t, block, domain=None):
    """Bidirectional directed BFS, expanding the smaller frontier."""
    if block[s] or block[t] or (domain is not None and not (domain[s] and domain[t])):
        return False
    if s == t:
        return True
    front, back = [s], [t]
    seen = bytearray(len(g.adj))
    seen[s], seen[t] = 1, 2
    while front and back:
        forward = len(front) <= len(back)
        layer, adj, side = (front, g.adj, 1) if forward else (back, g.rev, 2)
        nxt = []
        for u in layer:
            for v in adj[u]:
                mark = seen[v]
                if mark and mark != side:
                    return True
                if not mark and not block[v] and (domain is None or domain[v]):
                    seen[v] = side
                    nxt.append(v)
        if forward:
            front = nxt
        else:
            back = nxt
    return False


def path(graph, s, t, plan=(), allowed=None, minhit=False, *, blocked_mask=None,
         domain_mask=None, allowed_site_mask=None):
    """BFS or 0–1 BFS on dense vertex IDs. Zero-weight arcs enter unmonitored vertices."""
    n = len(graph.adj)
    block = blocked_ports(graph, plan) if blocked_mask is None else blocked_mask
    if allowed is not None:
        allowed_site_mask = mask_of(len(graph.site_ports), allowed)
    if block[s] or block[t] or (domain_mask is not None and not (domain_mask[s] and domain_mask[t])):
        return None
    if native_traversal.available and isinstance(block, bytearray) and (
        domain_mask is None or isinstance(domain_mask, bytearray)
    ) and (allowed_site_mask is None or isinstance(allowed_site_mask, bytearray)):
        return native_traversal.path(graph, s, t, block, domain_mask, allowed_site_mask, minhit)
    owners = graph.labels
    seen = bytearray(n)
    parents = [-1] * n
    queue = deque([s])
    if minhit:
        distance = [n + 1] * n
        distance[s] = 0
    else:
        seen[s] = 1
    while queue:
        u = queue.popleft()
        if u == t:
            walk = [t]
            while u != s:
                u = parents[u]
                walk.append(u)
            walk.reverse()
            return walk
        if minhit:
            if seen[u]:
                continue
            seen[u] = 1
            du = distance[u]
        for v in graph.adj[u]:
            if seen[v] or block[v] or (domain_mask is not None and not domain_mask[v]):
                continue
            labels = owners[v]
            if allowed_site_mask is not None and labels:
                if not allowed_site_mask[labels[0]]:
                    continue
                if len(labels) > 1 and not all(allowed_site_mask[a] for a in labels[1:]):
                    continue
            if minhit:
                dv = du + bool(labels)
                if dv >= distance[v]:
                    continue
                parents[v] = u
                distance[v] = dv
                if not labels:
                    queue.appendleft(v)
                    continue
            else:
                seen[v] = 1
                parents[v] = u
            queue.append(v)
    return None


def weighted_path(graph, s, t, vertex_weights, domain_mask=None, eps=1e-5, *, threshold=float("inf")):
    """Find a walk of perturbed entry weight strictly below threshold, if one exists.

    Endpoints of solver queries are unlabelled. Multiple visits to one site are
    charged separately here and counted once in the subsequent support cut.
    """
    if domain_mask is not None and not (domain_mask[s] and domain_mask[t]):
        return None
    n = len(graph.adj)
    distance = [float("inf")] * n
    distance[s] = 0.0
    parents = [-1] * n
    queue = [(0.0, s)]
    monitored = graph.monitored
    while queue:
        du, u = heappop(queue)
        if du >= threshold:
            break
        if du != distance[u]:
            continue
        if u == t:
            walk = [u]
            while u != s:
                u = parents[u]
                walk.append(u)
            return walk[::-1]
        for v in graph.adj[u]:
            if domain_mask is not None and not domain_mask[v]:
                continue
            dv = du + vertex_weights[v] + (eps if monitored[v] else 0.0)
            if dv < threshold and dv < distance[v]:
                distance[v] = dv
                parents[v] = u
                heappush(queue, (dv, v))
    return None


def support(graph, walk):
    return {a for v in walk for a in graph.labels[v]}


def generate_synthetic_grid(grid_n, avg_ports, site_density, seed):
    """A reproducible abstract directed lattice, pitched at 100 metric units.

    A Hamiltonian snake is bidirectional, ensuring reachable sample endpoints.
    Each other adjacent road is one- or two-way. Sample hosts without replacement,
    then grow each footprint in edge-adjacency BFS layers. The average is truncated at
    the number of links and rounded stochastically for noninteger targets.
    """
    if grid_n < 2 or not isfinite(avg_ports) or avg_ports < 1 or not 0 <= site_density <= 1:
        raise ValueError("Invalid lattice parameters")
    rng = Random(seed)
    n = grid_n**2
    xy = tuple(((v % grid_n) * 100.0, (v // grid_n) * 100.0) for v in range(n))
    snake = [
        r * grid_n + c
        for r in range(grid_n)
        for c in (range(grid_n) if r % 2 == 0 else range(grid_n - 1, -1, -1))
    ]
    backbone = {tuple(sorted(pair)) for pair in zip(snake, snake[1:])}
    links = []
    for u in range(n):
        for v in (u + 1, u + grid_n):
            if v >= n or (v == u + 1 and v // grid_n != u // grid_n):
                continue
            if (u, v) in backbone or rng.random() < 0.4:
                dirs = (1, -1)
            else:
                dirs = (rng.choice((-1, 1)),)
            links.append((u, v, dirs))
    count = round(site_density * len(links))
    attachments = [[] for _ in links]
    groups = []
    next_id = n
    incident = [[] for _ in range(n)]
    for rid, (u, v, _) in enumerate(links):
        incident[u].append(rid)
        incident[v].append(rid)
    for host in sorted(rng.sample(range(len(links)), count)):
        m = min(len(links), int(avg_ports) + int(rng.random() < avg_ports % 1))
        group = []
        footprint = [host]
        seen = {host}
        layer = [host]
        while len(footprint) < m:
            nearby = sorted({edge for rid in layer for node in links[rid][:2]
                             for edge in incident[node]} - seen)
            rng.shuffle(nearby)
            footprint.extend(nearby[:m - len(footprint)])
            seen.update(nearby)
            layer = nearby
        for rid in footprint:
            attachments[rid].append(next_id)
            group.append(next_id)
            next_id += 1
        groups.append(group)
    edges = []
    lengths = [[] for _ in range(n)]
    for (u, v, dirs), ports in zip(links, attachments):
        track = [u, *ports, v]
        for d in dirs:
            seq = track if d == 1 else track[::-1]
            edges.extend(zip(seq, seq[1:]))
            lengths[seq[0]].append((seq[-1], 100.0))
    return Graph.create(next_id, edges, groups, n, xy, tuple(map(tuple, lengths)))
