"""Regression checks for distance limits, site scores and certificate arithmetic. Run with Python 3.9+."""
from collections import Counter
from fractions import Fraction
from heapq import heappop, heappush
from itertools import permutations, product
from math import ceil, inf
from random import Random


def adjacency(n, arcs):
    graph = [[] for _ in range(n)]
    for u, v, length in arcs:
        graph[u].append((v, length))
    return graph


def simple_paths(graph, s, t, owners, selected=0):
    """Enumerate physical paths, including the diagonal, without shortest-path pruning."""
    def visit(v, path, length):
        if v == t:
            yield path, length
            return
        for w, step in graph[v]:
            if w not in path and not owners[w] & selected:
                yield from visit(w, path + (w,), length + step)

    if not owners[s] & selected:
        yield from visit(s, (s,), 0)


def dijkstra(graph, s, owners, selected=0):
    dist, pred = [inf] * len(graph), [None] * len(graph)
    if not owners[s] & selected:
        dist[s] = 0
        queue = [(0, s)]
        while queue:
            value, v = heappop(queue)
            if value != dist[v]:
                continue
            for w, step in graph[v]:
                if not owners[w] & selected and value + step < dist[w]:
                    dist[w], pred[w] = value + step, v
                    heappush(queue, (dist[w], w))
    return dist, pred


def all_dist(graph, owners, selected):
    return [dijkstra(graph, s, owners, selected)[0] for s in range(len(graph))]


def hub(arcs, owners):
    extended, labels = list(arcs), list(owners)
    for bit in sorted(set(owners) - {0}):
        h = len(labels)
        labels.append(bit)
        for p, owner in enumerate(owners):
            if owner == bit:
                extended.extend([(p, h, 0), (h, p, 0)])
    return extended, labels


def contract(arcs, representatives):
    return [(representatives[v], representatives[w], step)
            for v, w, step in arcs if representatives[v] != representatives[w]]


def zero_blocks(graph, owners):
    """Take mutual zero-arc closure through unowned vertices or the given site."""
    def closure(s):
        reached, pending = {s}, [s]
        while pending:
            for w, step in graph[pending.pop()]:
                if step == 0 and owners[w] in {0, owners[s]} and w not in reached:
                    reached.add(w)
                    pending.append(w)
        return reached
    sets = [closure(s) for s in range(len(graph))]
    return [min(v for v in sets[s] if owners[v] == owners[s] and s in sets[v])
            for s in range(len(graph))]


def limits(baseline):
    assert baseline < inf
    return [baseline, Fraction(3, 2) * baseline, 2 * baseline, inf]


def admissible(distance, limit):
    return distance < inf and distance <= limit


def check_graph(arcs, owners, counts):
    n = len(owners)
    graph = adjacency(n, arcs)
    hub_arcs, hub_owners = hub(arcs, owners)
    hub_graph = adjacency(len(hub_owners), hub_arcs)
    rep = zero_blocks(graph, owners)
    quotient = adjacency(n, contract(arcs, rep))
    base = all_dist(graph, owners, 0)
    menu = max(owners).bit_length()
    for selected in range(1 << menu):
        dq = all_dist(hub_graph, hub_owners, selected)
        dc = all_dist(quotient, owners, selected)
        for s in range(n):
            ds, prev = dijkstra(graph, s, owners, selected)
            for t in range(n):
                if base[s][t] == inf or (owners[s] | owners[t]) & selected:
                    continue
                paths = dict(simple_paths(graph, s, t, owners, selected))
                assert ds[t] == min(paths.values(), default=inf)
                assert ds[t] == dc[rep[s]][rep[t]] and dq[s][t] <= ds[t]
                counts['residual distances'] += 1
                if ds[t] < inf:
                    trail = [t]
                    while trail[-1] != s:
                        trail.append(prev[trail[-1]])
                        assert len(trail) <= n
                    assert paths[tuple(reversed(trail))] == ds[t]
                for limit in limits(base[s][t]):
                    assert admissible(ds[t], limit) == any(length <= limit for length in paths.values())
                    counts['Boolean threshold checks'] += 1


def check_edge_drop(counts):
    # Original road vertices 0,1,2. Merge 0,1; each included road has its own subdivision.
    roads = list(permutations(range(3), 2))
    for bits in product((0, 1), repeat=len(roads)):
        owners, rep, model_owners, arcs = [0, 0, 0], [0, 0, 2], [0, 0, 0], []
        for i, ((u, v), present) in enumerate(zip(roads, bits)):
            if present:
                p, bit = len(owners), 1 << (i % 2)
                arcs.extend([(u, p, 1), (p, v, i % 3 + 1)])
                owners.append(bit)
                internal = rep[u] == rep[v]
                rep.append(rep[u] if internal else p)
                model_owners.append(0 if internal else bit)
        graph = adjacency(len(owners), arcs)
        model = adjacency(len(owners), contract(arcs, rep))
        for selected in range(4):
            dm = all_dist(model, model_owners, selected)
            for s, t in product(range(3), repeat=2):
                physical = min((w for _, w in simple_paths(graph, s, t, owners, selected)), default=inf)
                assert dm[rep[s]][rep[t]] <= physical
                counts['edge-drop distance comparisons'] += 1


def optimal(branched, owners, limit, counts):
    graph = adjacency(len(owners), branched)
    sizes = []
    for selected in range(1 << max(owners).bit_length()):
        if all(w > limit for _, w in simple_paths(graph, 0, 1, owners, selected)):
            sizes.append(bin(selected).count('1'))
        counts['explicit witness plan evaluations'] += 1
    return min(sizes, default=inf)


def check_witnesses(counts):
    owners = [0, 0, 1, 2, 2]
    roads = [(0, 2, 5), (2, 1, 5), (0, 3, 5), (3, 4, 2), (4, 1, 6)]
    h, ho = hub(roads, owners)
    graph = adjacency(len(owners), roads)
    for cap, selected in product([10,11,13,inf], range(4)):
        dist, pred = dijkstra(graph, 0, owners, selected)
        if admissible(dist[1], cap):
            v, support = 1, owners[1]
            while v != 0:
                v = pred[v]
                support |= owners[v]
            assert not support & selected
            for alternative in range(4):
                mandatory = all(w > cap for _,w in simple_paths(graph, 0, 1, owners, alternative))
                assert not mandatory or support & alternative
                counts['Benders row comparisons'] += 1
    for cap, expected in [(10,(1,1)), (Fraction(109,10),(1,1)), (11,(1,2)),
                          (Fraction(129,10),(1,2)), (13,(2,2)), (inf,(2,2))]:
        assert (optimal(roads, owners, cap, counts), optimal(h, ho, cap, counts)) == expected
    shortcut = [(0, 2, 1), (2, 3, 8), (3, 1, 1), (0, 4, 5), (4, 1, 5)]
    labels = [0, 0, 1, 1, 2]
    h, ho = hub(shortcut, labels)
    assert all_dist(adjacency(5, shortcut), labels, 0)[0][1] == 10
    assert all_dist(adjacency(len(ho), h), ho, 0)[0][1] == 2
    assert (optimal(shortcut, labels, 10, counts), optimal(h, ho, 2, counts)) == (2, 1)
    # In edge-drop, retain both purchased ports on crossing roads while collapsing x -> y.
    # Vertices 0,1,2,3,4,5 denote s,t,x,y,the A-port,the B-port.
    roads = [(0,4,Fraction(1,2)), (4,2,Fraction(1,2)), (2,3,8),
             (3,1,1), (0,5,5), (5,1,5)]
    labels = [0,0,0,0,1,2]
    merged = contract(roads, [0,1,2,2,4,5])
    for edges, expected in [(roads,10), (merged,2)]:
        graph = adjacency(6, edges)
        assert all_dist(graph, labels, 0)[0][1] == expected
        assert all_dist(graph, labels, 1)[0][1] == 10
    # A zero physical baseline still permits every finite-length walk at infinite tolerance.
    graph = adjacency(3, [(0,2,0), (2,1,0), (0,1,3)])
    labels = [0,2,1]
    assert all_dist(graph, labels, 0)[0][1] == 0
    distance = all_dist(graph, labels, 1)[0][1]
    assert not admissible(distance, 0) and admissible(distance, inf)
    for cap in (0, inf):
        assert not admissible(all_dist(graph, labels, 2)[0][1], cap)
    for theta in [1, Fraction(5,4), 3, 100]:
        length = 2 * theta + 1
        tri = [(0, 2, 1), (2, 1, 1), (0, 1, length), (1, 0, 1)]
        own = [1, 1, 2]
        assert all_dist(adjacency(3, tri), own, 0)[0][1] == 2
        assert all_dist(adjacency(3, tri), own, 2)[0][1] > 2*theta
        m = adjacency(3, contract(tri, [0, 0, 2]))
        assert all_dist(m, own, 2)[0][0] == 0
        four = [(0, 2, length), (2, 0, 1), (2, 1, 1), (0, 3, 1), (3, 1, 1)]
        own = [0, 0, 0, 1]
        assert all_dist(adjacency(4, four), own, 0)[0][1] == 2
        assert all_dist(adjacency(4, four), own, 1)[0][1] > 2*theta
        assert all_dist(adjacency(4, contract(four, [0,1,0,3])), own, 1)[0][1] == 1
    for k in range(1, 8):
        labels = [0, 0, 1, 1]
        roads = [(0, 2, 1), (2, 1, 1), (0, 3, 1), (3, 1, 1)]
        for i in range(1, k):
            u, v, left, right = range(len(labels), len(labels) + 4)
            labels.extend([1 << i, 1 << i, 0, 0])
            roads.extend([(0, u, 1), (u, left, 1), (right, v, 1), (v, 1, 1)])
        h, ho = hub(roads, labels)
        for cap in [2, Fraction(5,2), 4, inf]:
            assert (optimal(roads, labels, cap, counts), optimal(h, ho, cap, counts)) == (1, k)


def charge(mask):
    return (mask & 1) + 3 * bool(mask & 2)


def reliability(graph, owners, selected, s, t, limit, distinct):
    """Label correction. The dictionary key carries the exact charged set for Model II."""
    reverse = [[] for _ in graph]
    for v, out in enumerate(graph):
        for w, step in out:
            reverse[w].append((v, step))
    remaining, _ = dijkstra(reverse, t, [0] * len(graph))
    initial = owners[s] & selected
    queue = [(s, initial if distinct else 0, 0, charge(initial))]
    labels = {}
    while queue:
        v, paid, length, toll = queue.pop()
        if not admissible(length + remaining[v], limit):
            continue
        bucket = labels.setdefault((v, paid), [])
        if any(l <= length and c <= toll for l,c in bucket):
            continue
        bucket[:] = [(l,c) for l,c in bucket if not (length <= l and toll <= c)]
        bucket.append((length, toll))
        for w, step in graph[v]:
            active = owners[w] & selected
            extra = active & ~paid if distinct else active
            queue.append((w, paid | active if distinct else 0, length + step, toll + charge(extra)))
    return min((c for (v,_), bucket in labels.items() if v == t for _,c in bucket), default=inf)


def check_weighted(arcs, counts):
    owners = [1, 3, 2, 0]  # overlapping owners and monitored endpoints
    graph = adjacency(len(owners), arcs)
    for s,t in product(range(4), repeat=2):
        paths = list(simple_paths(graph, s, t, owners))
        if not paths:
            continue
        for limit in limits(min(w for _,w in paths)):
            eligible = [path for path,w in paths if w <= limit]
            for selected in range(4):
                scores = []
                for path in eligible:
                    total, mask = 0, 0
                    for v in path:
                        mask |= owners[v] & selected
                        total += charge(owners[v] & selected)
                    scores.append((total, charge(mask)))
                for distinct in (False, True):
                    actual = reliability(graph, owners, selected, s, t, limit, distinct)
                    assert actual == min(pair[int(distinct)] for pair in scores)
                    counts['reliability minima'] += 1


def check_corrections(counts):
    for g, delta, ub, k in product([0,Fraction(3,4)], [Fraction(1,3),1,2],
                                   (Fraction(i,4) for i in range(25)), range(-2,10)):
        cost = g + k * delta
        assert (cost < ub) == (cost <= g + delta * (ceil((ub-g)/delta) - 1))
        counts['affine-lattice comparisons'] += 1
    for tau, expected in [(2,set()), (3,{1,2,4})]:
        plans = [s for s in range(8) if bin(s).count('1') >= tau]
        assert {bit for bit in [1,2,4] if all(s & bit for s in plans)} == expected
        assert {bit for bit in [1,2,4] if (7 ^ bit) not in plans} == expected


def check_r1_regressions(counts):
    # C01 regression: forced site A (cost 2), optional B (cost 1), valid row x_A >= 1 (u=rho=1 -> L_tot=1, L_res=0)
    g, delta, ub = Fraction(2), Fraction(1), Fraction(3)
    l_tot, l_res = Fraction(1), Fraction(0)
    lb_orig_formula = g + delta * ceil((l_tot - g) / delta)
    lb_res_formula = g + delta * ceil(l_res / delta)
    lb_buggy_double_g = g + delta * ceil(l_tot / delta)
    assert lb_orig_formula <= 2 and lb_res_formula == 2
    assert lb_buggy_double_g == ub and ub > 2  # confirms why double-adding g falsely certifies suboptimal UB=3!
    counts['theorem regression checks'] += 1

    # M03 / K1 regression: ACTUAL graph construction & path enumeration on the 4-port cycle
    # Vertices: 0=s, 1=p1, 2=p2, 3=p3, 4=p4, 5=t (and optional 6=hub h_a)
    # Single selected site a (bit 1) with weight 2 (per port look in Model I, per site in Model II)
    def min_scores(num_v, edges, owned_set, s_node, t_node, wt=2):
        adj = adjacency(num_v, [(u, v, 0) for u, v in edges])
        owners = [1 if v in owned_set else 0 for v in range(num_v)]
        paths = [p for p, _ in simple_paths(adj, s_node, t_node, owners)]
        assert paths
        m1 = min(sum(wt for v in p if v in owned_set) for p in paths)
        m2 = min(wt if any(v in owned_set for v in p) else 0 for p in paths)
        return m1, m2

    base_cycle = [(0, 1), (1, 2), (2, 3), (3, 4), (4, 1), (4, 5)]
    hub_arcs = [(p, 6) for p in (1, 2, 3, 4)] + [(6, p) for p in (1, 2, 3, 4)]
    phys_sc = min_scores(6, base_cycle, {1, 2, 3, 4}, 0, 5)
    owned_hub_sc = min_scores(7, base_cycle + hub_arcs, {1, 2, 3, 4, 6}, 0, 5)
    free_hub_sc = min_scores(7, base_cycle + hub_arcs, {1, 2, 3, 4}, 0, 5)
    # Direct merge: collapse {1,2,3,4} into vertex 1 -> s(0)->1->t(2)
    direct_sc = min_scores(3, [(0, 1), (1, 2)], {1}, 0, 2)
    assert (phys_sc, owned_hub_sc, free_hub_sc, direct_sc) == ((8, 2), (6, 2), (4, 2), (2, 2))
    # Negative mutation test: exiting from p3 instead of p4 drops physical Model I from 8 -> 6!
    mutated_cycle = [(0, 1), (1, 2), (2, 3), (3, 4), (4, 1), (3, 5)]
    assert min_scores(6, mutated_cycle, {1, 2, 3, 4}, 0, 5) == (6, 2)
    counts['theorem regression checks'] += 1

    # M04 / K1 regression: ACTUAL graph construction & all-subset enumeration on the (50,50)/(60,25,60) witness
    # Vertices: 0=s, 1=A, 2=B1, 3=B2, 4=t (and optional 5=hub h_B); site A=bit 1 (cost 1), site B=bit 2 (cost 10)
    phys_edges = [(0, 1, 50), (1, 4, 50), (0, 2, 60), (2, 3, 25), (3, 2, 25), (3, 4, 60)]
    hub_edges = phys_edges + [(2, 5, 0), (5, 2, 0), (3, 5, 0), (5, 3, 0)]
    phys_adj = adjacency(5, phys_edges)
    hub_adj = adjacency(6, hub_edges)
    phys_own = [0, 1, 2, 2, 0]
    hub_own = [0, 1, 2, 2, 0, 2]
    site_costs = {1: 1, 2: 10}
    d0 = dijkstra(phys_adj, 0, phys_own, 0)[0][4]
    assert d0 == 100
    for theta, exp_p, exp_q in [(Fraction(115, 100), 1, 1), (Fraction(130, 100), 1, 11), (Fraction(150, 100), 11, 11)]:
        limit = d0 * theta
        zp = min(
            sum(c for bit, c in site_costs.items() if mask & bit)
            for mask in range(4)
            if dijkstra(phys_adj, 0, phys_own, mask)[0][4] > limit
        )
        zq = min(
            sum(c for bit, c in site_costs.items() if mask & bit)
            for mask in range(4)
            if dijkstra(hub_adj, 0, hub_own, mask)[0][4] > limit
        )
        assert (zp, zq) == (exp_p, exp_q)
        counts['theorem regression checks'] += 1


def main():
    counts = Counter()
    three = list(permutations(range(3), 2))
    for weights in product((-1,0,2), repeat=6):
        arcs = [(v,w,step) for (v,w),step in zip(three,weights) if step >= 0]
        for labels in [[0,1,1],[0,0,1],[1,1,2]]:
            check_graph(arcs, labels, counts)
    rng = Random(603)
    for i in range(120):
        weights = [rng.choice([-1,-1,0,1,3]) for _ in range(12)]
        arcs = [(v,w,step) for (v,w),step in zip(permutations(range(4),2),weights) if step >= 0]
        check_graph(arcs, [0,1,1,2], counts)
        if i < 30:
            check_weighted(arcs, counts)
    check_edge_drop(counts)
    check_witnesses(counts)
    check_corrections(counts)
    check_r1_regressions(counts)
    for key, value in sorted(counts.items()):
        print(f'{key}: {value:,}')
    print('All assertions passed.')


if __name__ == '__main__':
    main()
