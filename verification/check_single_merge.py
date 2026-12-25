"""Finite checks for one same-site merge at a fixed source and target.

Run with Python 3.9+ and the standard library. Signed integers denote literals.
The SAT oracle enumerates truth assignments. The graph oracle deletes purchased
ports and searches the actual physical and contracted graphs independently.
These finite checks exercise the construction, not the general complexity proof.
"""

from collections import Counter
from graphlib import TopologicalSorter
from itertools import combinations, product
from math import lcm, prod


SOURCE, TARGET = 0, 1


class Network:
    """A directed multigraph. A port has one site bit, a road vertex has none."""

    def __init__(self):
        self.owner = [0, 0]
        self.edges = []

    def vertex(self, site=0):
        self.owner.append(site)
        return len(self.owner) - 1

    def chain(self, start, end, sites, length):
        """Insert fresh ports, splitting a positive integer length exactly."""
        step, remainder = divmod(length, len(sites) + 1)
        assert step > 0 and remainder == 0
        ports = [self.vertex(site) for site in sites]
        for u, v in zip([start] + ports, ports + [end]):
            self.edges.append((u, v, step))
        return ports

    def adjacency(self, *merges):
        """Identify disjoint pairs, retaining lengths and parallel arcs."""
        image = list(range(len(self.owner)))
        for u, v in merges:
            assert self.owner[u] == self.owner[v] != 0
            image[v] = u
        graph = [[] for _ in self.owner]
        for u, v, length in self.edges:
            if image[u] != image[v]:
                graph[image[u]].append((image[v], length))
        return graph

    def check_physical(self, frequencies):
        counts = Counter(bit for bit in self.owner if bit)
        assert counts == frequencies
        assert all(bit & (bit - 1) == 0 for bit in counts)
        order = TopologicalSorter()
        for u, v, length in self.edges:
            assert length > 0
            order.add(v, u)
        order.prepare()  # Raises CycleError on a cyclic physical graph.


def escapes(graph, owner, plan):
    """Reachability after deletion, independent of the assignment oracle."""
    pending = [SOURCE]
    seen = {SOURCE}
    while pending:
        u = pending.pop()
        for v, _ in graph[u]:
            if v in seen or owner[v] & plan:
                continue
            if v == TARGET:
                return True
            seen.add(v)
            pending.append(v)
    return False


def paths(graph, owner):
    """Enumerate simple routes, including parallel choices, even after a merge."""
    def visit(u, seen, support, length):
        if u == TARGET:
            yield support, length
            return
        for v, step in graph[u]:
            if v not in seen:
                yield from visit(v, seen | {v}, support | owner[v], length + step)

    yield from visit(SOURCE, {SOURCE}, 0, 0)


def reduction(formula, n):
    """One pair of sites A_r, B_r per occurrence, plus Z and the guard G."""
    occurrences = [(j, literal) for j, clause in enumerate(formula) for literal in clause]
    z, guard = 1, 2
    a = [1 << (2 * r + 2) for r in range(len(occurrences))]
    b = [1 << (2 * r + 3) for r in range(len(occurrences))]
    # Equal-length choices at every stage. The common multiple removes fractions.
    span = lcm(3, 4, *range(1, len(occurrences) + 2))
    baseline = (1 + n + len(formula)) * span
    net = Network()
    start = net.vertex()
    u, _, v = net.chain(SOURCE, start, [z, guard, z], span)
    for variable in range(1, n + 1):
        end = net.vertex()
        for value in (False, True):
            false_sites = [a[r] for r, (_, lit) in enumerate(occurrences)
                           if abs(lit) == variable and (lit > 0) != value]
            net.chain(start, end, false_sites, span)
        start = end
    for j in range(len(formula)):
        end = TARGET if j == len(formula) - 1 else net.vertex()
        for r, (clause, _) in enumerate(occurrences):
            if clause == j:
                net.chain(start, end, [b[r]], span)
        start = end
    for left, right in zip(a, b):
        net.chain(SOURCE, TARGET, [left, right], baseline)

    frequencies = {site: 2 for site in a + b + [z]}
    frequencies[guard] = 1
    net.check_physical(frequencies)
    incoming = Counter(y for _, y, _ in net.edges)
    outgoing = Counter(x for x, _, _ in net.edges)
    assert all(incoming[i] == outgoing[i] == 1 for i, bit in enumerate(net.owner) if bit)
    assert sum(frequencies) == (1 << len(frequencies)) - 1
    return net, (u, v), baseline, sum(frequencies)


def satisfiable(formula, n):
    for values in product((-1, 1), repeat=n):
        if all(any(lit * values[abs(lit) - 1] > 0 for lit in clause)
               for clause in formula):
            return True
    return False


def check_formula(formula, n, all_plans, counts):
    net, pair, baseline, universe = reduction(formula, n)
    physical = net.adjacency()
    merged = net.adjacency(pair)
    # Both graphs use the physical baseline. Positive lengths allow cycle
    # erasure, so checking all simple routes covers every detour factor >= 1.
    physical_count = 0
    for _, length in paths(physical, net.owner):
        assert length == baseline, (formula, length, baseline)
        physical_count += 1
    short_paths = sum(map(len, formula))
    main_paths = 2**n * prod(map(len, formula))
    assert physical_count == short_paths + main_paths, (formula, physical_count)
    counts["physical paths"] += physical_count

    complements = set()
    lengths = Counter()
    for support, length in paths(merged, net.owner):
        assert 0 < length <= baseline, (formula, length, baseline)
        complements.add(universe ^ support)
        lengths[length] += 1
    # Only the two prefix arcs through the guard disappear from simple paths.
    saving = 2 * baseline // (4 * (1 + n + len(formula)))
    assert lengths == {baseline: short_paths, baseline - saving: main_paths}, (formula, lengths)
    counts["quotient paths"] += sum(lengths.values())

    # A surviving quotient path with support H survives buying everything
    # outside H. This extends any plan witnessing an error on that path and
    # cannot reopen the physical graph. Thus these complements suffice for
    # the existence test when there are too many plans to enumerate.
    plans = range(universe + 1) if all_plans else sorted(complements)
    witnesses = set()
    for plan in plans:
        before = escapes(physical, net.owner, plan)
        after = escapes(merged, net.owner, plan)
        assert not before or after, (formula, plan)
        if after and not before:
            witnesses.add(plan)
    if all_plans:
        # Cross-check the smaller test family against exhaustive enumeration.
        assert bool(witnesses & complements) == bool(witnesses), formula
    sat = satisfiable(formula, n)
    assert sat == bool(witnesses), (formula, sat, len(witnesses))
    counts["plans exhibiting a spurious escape"] += len(witnesses)
    counts["satisfiable" if sat else "unsatisfiable"] += 1
    counts["formulas"] += 1
    counts["plans tested"] += len(plans)


def check_join(short_branches):
    """Two safe merges have an unsafe join for this single protected pair."""
    a, b, g, h = 1, 2, 4, 8
    net = Network()
    a1, _, a2, b1, _, b2 = net.chain(SOURCE, TARGET, [a, g, a, b, h, b], 28)
    for site in (g, h):
        net.chain(SOURCE, TARGET, [site] if short_branches else [a, b, site], 28)
    frequency = 2 if short_branches else 4
    net.check_physical({a: frequency, b: frequency, g: 2, h: 2})
    left, right = (a1, a2), (b1, b2)
    graphs = [net.adjacency(*pairs) for pairs in ((), (left,), (right,), (left, right))]
    errors = set()
    for plan in range(16):
        physical, only_a, only_b, both = [escapes(graph, net.owner, plan) for graph in graphs]
        assert physical == only_a == only_b, (plan, frequency)
        if both != physical:
            assert both and not physical
            errors.add(plan)
    # Every admissible common coarsening retains this surviving walk.
    assert errors == {g | h}, errors
    print(f"Join witness (maximum frequency {frequency}): 16 plans, "
          "both individual merges exact, joint error only at {g, h}.")


def check_family(clauses, n, max_size, all_plans):
    counts = Counter()
    for size in range(1, max_size + 1):
        for formula in combinations(clauses, size):
            check_formula(formula, n, all_plans, counts)
    assert counts["satisfiable"] and counts["unsatisfiable"]
    print(", ".join(f"{key}: {value:,}" for key, value in sorted(counts.items())))


def main():
    if not __debug__:
        raise RuntimeError("Run without -O or -OO so all checks are enabled.")
    print("Two variables, 1-3 distinct clauses from 4 units and 4 signed pairs, all plans:")
    units = [(x,) for x in (1, -1, 2, -2)]
    pairs = list(product((1, -1), (2, -2)))
    check_family(units + pairs, 2, 3, True)
    print("Three variables, all nonempty subsets of the 8 signed triples, "
          "distinct quotient path-support complements per formula:")
    triples = list(product((1, -1), (2, -2), (3, -3)))
    check_family(triples, 3, 8, False)
    print("Reduction checks: physical DAG, site frequency <= 2, positive integer lengths, "
          "common physical cap for all detour factors >= 1, SAT iff an error exists.")
    check_join(short_branches=False)
    check_join(short_branches=True)
    print("All finite checks passed.")


if __name__ == "__main__":
    main()
