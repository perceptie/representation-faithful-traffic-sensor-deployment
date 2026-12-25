"""Exact reductions on directed labelled graphs, with original site indices retained."""

from collections import deque
from dataclasses import dataclass
from time import perf_counter

from .abstract_graph import Graph, blocked_ports, envelope, mask_of, path, reach_mask


def tarjan(adj, vertices):
    """Iterative Tarjan SCC on the given induced subgraph (no recursion limit)."""
    domain = set(vertices)
    index = {}
    low = {}
    active = set()
    stack = []
    components = []
    for root in sorted(domain):
        if root in index:
            continue
        index[root] = low[root] = len(index)
        stack.append(root)
        active.add(root)
        frames = [(root, iter(adj[root]))]
        while frames:
            u, row = frames[-1]
            v = next(row, None)
            if v is None:
                frames.pop()
                if low[u] == index[u]:
                    comp = []
                    while True:
                        w = stack.pop()
                        active.remove(w)
                        comp.append(w)
                        if w == u:
                            break
                    components.append(comp)
                if frames:
                    p = frames[-1][0]
                    low[p] = min(low[p], low[u])
            elif v in domain:
                if v not in index:
                    index[v] = low[v] = len(index)
                    stack.append(v)
                    active.add(v)
                    frames.append((v, iter(adj[v])))
                elif v in active:
                    low[u] = min(low[u], index[v])
    return components


def private_safe(graph, site, domain=None):
    """Test mutual reachability of visible ports with all other labels forbidden."""
    ports = [v for v in graph.site_ports[site] if domain is None or v in domain]
    if len(ports) <= 1:
        return True
    if any(len(graph.labels[v]) > 1 for v in ports):
        return False
    wanted = set(ports[1:])
    for adj in (graph.adj, graph.rev):
        remaining = wanted.copy()
        seen = {ports[0]}
        stack = [ports[0]]
        while stack and remaining:
            for v in adj[stack.pop()]:
                if v in seen or (domain is not None and v not in domain):
                    continue
                if graph.labels[v] and graph.labels[v] != (site,):
                    continue
                remaining.discard(v)
                seen.add(v)
                stack.append(v)
        if remaining:
            return False
    return True


def private_checks(graph, domain=None):
    return {
        a: private_safe(graph, a, domain)
        for a, group in enumerate(graph.site_ports)
        if group and (domain is None or any(p in domain for p in group))
    }


@dataclass
class Fragment:
    graph: Graph
    s: int
    t: int
    weight: float
    qid: int
    domain_mask: bytearray | None = None


def _remap(g, domain=None, merge=(), drop=()):
    n = len(g.adj)
    if drop and domain is None and not merge:
        labels = list(g.labels)
        groups = list(g.site_ports)
        for a in drop:
            for p in groups[a]:
                labels[p] = tuple(b for b in labels[p] if b not in drop)
            groups[a] = ()
        return Graph(g.adj, g.rev, tuple(labels), tuple(groups)), range(n)
    vertices = range(n) if domain is None else sorted(domain)
    parent = list(range(n))
    for comp in merge:
        leader = min(comp)
        for v in comp:
            parent[v] = leader
    ix = [-1] * n
    for i, v in enumerate(v for v in vertices if parent[v] == v):
        ix[v] = i
    size = sum(ix[v] >= 0 for v in vertices)
    for v in vertices:
        ix[v] = ix[parent[v]]
    groups = tuple(() if a in drop else tuple(ix[p] for p in ps if ix[p] >= 0)
                   for a, ps in enumerate(g.site_ports))
    if not merge and not drop:
        adj = tuple(tuple(ix[v] for v in g.adj[u] if ix[v] >= 0) for u in vertices)
        rev = tuple(tuple(ix[v] for v in g.rev[u] if ix[v] >= 0) for u in vertices)
        return Graph(adj, rev, tuple(g.labels[v] for v in vertices), groups), ix
    edges = ((ix[u], ix[v]) for u in vertices for v in g.adj[u] if ix[v] >= 0)
    return Graph.create(size, edges, groups), ix


def remap(f, domain=None, merge=(), drop_labels=frozenset()):
    if domain is not None:
        domain = set(domain) | {f.s, f.t}
    g, ix = _remap(f.graph, domain, merge, drop_labels)
    return Fragment(g, ix[f.s], ix[f.t], f.weight, f.qid)


def _compact(g, terminals):
    """Return the compact graph and the mapped protected terminals in input order."""
    protected = set(terminals)
    others = [v for v, ps in enumerate(g.labels) if not ps and v not in protected]
    components = [comp for comp in tarjan(g.adj, others) if len(comp) > 1]
    if components:
        g, ix = _remap(g, merge=components)
        terminals = [ix[v] for v in terminals]
        protected = set(terminals)
        others = [v for v, ps in enumerate(g.labels) if not ps and v not in protected]
    def bypassable(v):
        return min(len(adj[v]), len(rev[v])) == 1
    adj, rev = g.adj, g.rev
    queue = deque(v for v in others if bypassable(v))
    if not queue:
        return g, terminals
    adj, rev = list(map(set, adj)), list(map(set, rev))
    alive = bytearray([1]) * len(adj)
    while queue:
        v = queue.popleft()
        if not alive[v] or not bypassable(v):
            continue
        pred, succ = rev[v], adj[v]
        alive[v] = 0
        for u in pred:
            adj[u].remove(v)
        for w in succ:
            rev[w].remove(v)
        for u in pred:
            for w in succ:
                if u != w:
                    adj[u].add(w)
                    rev[w].add(u)
        for u in pred | succ:
            if not g.labels[u] and u not in protected and bypassable(u):
                queue.append(u)
    vertices = [v for v, yes in enumerate(alive) if yes]
    ix = {v: i for i, v in enumerate(vertices)}
    groups = tuple(tuple(ix[v] for v in ps) for ps in g.site_ports)
    result = Graph(tuple(tuple(ix[v] for v in sorted(adj[u])) for u in vertices),
                   tuple(tuple(ix[v] for v in sorted(rev[u])) for u in vertices),
                   tuple(g.labels[v] for v in vertices), groups)
    return result, [ix[v] for v in terminals]


def compact(f):
    g, (s, t) = _compact(f.graph, [f.s, f.t])
    return Fragment(g, s, t, f.weight, f.qid)


def _forced_sites(f):
    """Two unmonitored closures; verify ambiguous multiport boundary matches."""
    g = f.graph
    front = reach_mask(g.adj, f.s, g.monitored, f.domain_mask)
    if front[f.t]:
        return True, set()
    back = reach_mask(g.rev, f.t, g.monitored, f.domain_mask)
    def boundary(closure, adj):
        result = {}
        # Only the reached component touches the boundary.
        v = closure.find(1)
        while v != -1:
            for p in adj[v]:
                labels = g.labels[p]
                if len(labels) == 1 and (f.domain_mask is None or f.domain_mask[p]):
                    result.setdefault(labels[0], set()).add(p)
            v = closure.find(1, v + 1)
        return result
    incoming, outgoing = boundary(front, g.adj), boundary(back, g.rev)
    forced = set()
    for a in incoming.keys() & outgoing.keys():
        if (not incoming[a].isdisjoint(outgoing[a]) or
            path(g, f.s, f.t, allowed=(a,), domain_mask=f.domain_mask) is not None):
            forced.add(a)
    return False, forced


def _local_dominance(g, costs):
    """Series-port certificate, independent of OD. One pass for bounded port multiplicity."""
    def common(row):
        if not row:
            return set()
        result = set(g.labels[row[0]])
        for u in row[1:]:
            if not result:
                break
            result.intersection_update(g.labels[u])
        return result

    possible = [None] * len(costs)
    for p, owners in enumerate(g.labels):
        if owners:
            neighbors = common(g.rev[p]) | common(g.adj[p])
            for a in owners:
                if possible[a] is None:
                    possible[a] = neighbors.copy()
                else:
                    possible[a].intersection_update(neighbors)
    by_replacement = {}
    for a, candidates in enumerate(possible):
        for b in candidates or ():
            if a != b and costs[b] <= costs[a]:
                by_replacement.setdefault(b, []).append(a)
    eliminated, retained = set(), set()
    for b in sorted(by_replacement, key=lambda b: (costs[b], b)):
        if b in eliminated:
            continue
        for a in by_replacement[b]:
            if a not in retained and a not in eliminated:
                eliminated.add(a)
                retained.add(b)
    return eliminated


def _dominance(fragments, costs, active):
    """Residual-envelope certificate on small action sets."""
    eliminated = set()
    for b in sorted(active, key=lambda a: (costs[a], a)):
        if b in eliminated:
            continue
        peers = {a for a in active - eliminated - {b} if costs[b] <= costs[a]}
        for f in fragments:
            if not peers:
                break
            g = f.graph
            residual = envelope(g, f.s, f.t, blocked_ports(g, (b,)), f.domain_mask)
            peers.difference_update(a for v in residual for a in g.labels[v])
        eliminated.update(peers)
    return eliminated


@dataclass
class Kernel:
    fragments: list
    forced: set
    dominated: set
    covered: set
    infeasible: bool
    stats: dict


def _fragments(g, queries, covered, diagnostics, trim=True):
    """Endpoints in the same SCC have precisely that SCC as their envelope."""
    scc = tarjan(g.adj, range(len(g.adj)))
    index = [0] * len(g.adj)
    for i, comp in enumerate(scc):
        for v in comp:
            index[v] = i
    cache = {}
    frags = []
    sizes = dict(envelope_vertices=0, envelope_arcs=0, kernel_vertices=0, kernel_arcs=0,
                 shared_views=0, trimmed_views=0)
    if diagnostics:
        sizes.update(local_present=0, local_safe=0)
    for qid, (s, t, w) in enumerate(queries):
        if qid in covered:
            continue
        same = index[s] == index[t]
        key = index[s] if same else (index[s], index[t])
        if key not in cache:
            domain = scc[key] if same else envelope(g, s, t)
            size = len(domain)
            mask = mask_of(len(g.adj), domain)
            if size == len(g.adj):
                arcs = g.arcs
            else:
                arcs = sum(mask[v] for u in domain for v in g.adj[u])
            checks = private_checks(g, set(domain)) if diagnostics else {}
            cache[key] = domain, mask, size, arcs, checks
        domain, mask, size, arcs, checks = cache[key]
        if not size:
            covered.add(qid)
            continue
        f = Fragment(g, s, t, w, qid, mask)
        sizes["envelope_vertices"] += size
        sizes["envelope_arcs"] += arcs
        if diagnostics:
            sizes["local_present"] += len(checks)
            sizes["local_safe"] += sum(checks.values())
        if trim and size < .70 * len(g.adj):
            f = compact(remap(f, domain))
            sizes["trimmed_views"] += 1
            sizes["kernel_vertices"] += len(f.graph.adj)
            sizes["kernel_arcs"] += f.graph.arcs
        else:
            sizes["shared_views"] += 1
            sizes["kernel_vertices"] += size
            sizes["kernel_arcs"] += arcs
        frags.append(f)
    return frags, sizes


def kernelize(graph, queries, costs, mode, collect_global_scc=False, on_progress=None,
              collect_diagnostics=False, dominance_threshold=150):
    start = perf_counter()
    ts = [v for s, t, _ in queries for v in (s, t)]
    weights = [w for _, _, w in queries]
    n, m = len(graph.adj), graph.arcs
    stats = dict(raw_vertices=n, raw_arcs=m, raw_sites=len(costs),
                 raw_query_vertices=n*len(queries), raw_query_arcs=m*len(queries))
    if collect_global_scc:
        checks = private_checks(graph)
        stats.update(global_present=len(checks), global_safe=sum(checks.values()))
    shared, ts = _compact(graph, ts)
    merges = [ps for a, ps in enumerate(shared.site_ports) if len(ps) > 1 and private_safe(shared, a)]
    if merges:
        shared, ix = _remap(shared, merge=merges)
        ts = [ix[v] for v in ts]
    stats.update(shared_shape_vertices=len(shared.adj), shared_shape_arcs=shared.arcs)
    forced, covered, dominated = set(), set(), set()
    active = {a for a, ps in enumerate(shared.site_ports) if ps}
    if len(active) <= dominance_threshold:
        fs, _ = _fragments(shared, list(zip(ts[::2], ts[1::2], weights)), covered, False, trim=False)
        dominated = _dominance(fs, costs, active) if fs else set()
        stats["dominance_rule"] = "envelope"
    else:
        dominated = _local_dominance(shared, costs)
        stats["dominance_rule"] = "series-port"
    if dominated:
        shared, ix = _remap(shared, drop=dominated)
        shared, ts = _compact(shared, [ix[v] for v in ts])
    impossible = False
    for round_index in range(3):
        mapped = list(zip(ts[::2], ts[1::2], weights))
        fs, sizes = _fragments(shared, mapped, covered, collect_diagnostics)
        if mode != "min_cost" or round_index == 2:
            break
        required = set()
        for f in fs:
            impossible, new = _forced_sites(f)
            if impossible:
                break
            required.update(new)
        if impossible or not required:
            break
        forced.update(required)
        block = blocked_ports(shared, required)
        shared, ix = _remap(shared, [v for v, gone in enumerate(block) if not gone])
        ts = [ix[v] for v in ts]
    active = set()
    for g in {id(f.graph): f.graph for f in fs}.values():
        active.update(a for a, ps in enumerate(g.site_ports) if ps)
    stats.update(sizes, shared_vertices=len(shared.adj), shared_arcs=shared.arcs,
                 unconditionally_forced=sorted(forced) if not dominated else [],
                 conditional_fixings=sorted(forced) if dominated else [],
                 active_sites=len(active), forced_sites=len(forced), dominated_sites=len(dominated),
                 remaining_queries=len(fs), kernel_complete=True, kernel_time=perf_counter()-start)
    if on_progress:
        on_progress(stats)
    return Kernel(fs, forced, dominated, covered, impossible, stats)
