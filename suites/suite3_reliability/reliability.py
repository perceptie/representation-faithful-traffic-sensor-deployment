"""Exact threshold separation for anonymous, vertex-labelled benchmark graphs."""
from collections import Counter
from dataclasses import dataclass
from heapq import heappop, heappush
from itertools import count
from math import inf
from time import monotonic

import pulp


@dataclass(frozen=True)
class Problem:
    adjacency: tuple
    owners: tuple
    multi: frozenset

    @classmethod
    def build(cls, adjacency, owners):
        frequency = Counter(a for row in owners for a in row)
        return cls(adjacency, owners, frozenset(a for a, n in frequency.items() if n > 1))


def cut_vector(owners, vertices, distinct):
    counts = Counter(a for v in vertices for a in owners[v])
    return tuple(sorted((a, 1 if distinct else n) for a, n in counts.items()))


def simple_vertices(states):
    """Cycle erasure preserves or decreases both nonnegative charges."""
    vertices, at = [], {}
    for u, _ in states:
        if u in at:
            while vertices[-1] != u:
                del at[vertices.pop()]
        else:
            at[u] = len(vertices)
            vertices.append(u)
    return vertices


class Weights:
    def __init__(self, graph, selected, weights):
        self.g, self.selected, self.weights = graph, selected, weights
        self.charges = [sum(weights[a] for a in row if a in selected) for row in graph.owners]
        self.repeats = [tuple(a for a in row if a in graph.multi and a in selected) for row in graph.owners]
        self.single = [charge - sum(weights[a] for a in repeated)
                       for charge, repeated in zip(self.charges, self.repeats)]

    def search(self, s, t, distinct, ceiling=inf, need_cut=True, deadline=inf):
        """Return minimum below ceiling; infinity also denotes a certified threshold pass."""
        start_set = frozenset(self.repeats[s]) if distinct else frozenset()
        start = (s, start_set)
        distance = {start: self.charges[s]}
        prior = {start: None} if need_cut else None
        order = count()
        queue = [(self.charges[s], next(order), start)]
        visits = 0
        while queue:
            cost, _, key = heappop(queue)
            if cost >= ceiling:
                break
            if cost != distance[key]:
                continue
            u, paid = key
            if u == t:
                if not need_cut:
                    return cost, ()
                trace = []
                while key is not None:
                    trace.append(key)
                    key = prior[key]
                vertices = simple_vertices(reversed(trace))
                row = cut_vector(self.g.owners, vertices, distinct)
                replay = sum(n*self.weights[a] for a, n in row if a in self.selected)
                if replay != cost:
                    raise AssertionError((cost, replay))
                return cost, row
            visits += 1
            if visits % 1024 == 0 and monotonic() >= deadline:
                raise TimeoutError
            for v in self.g.adjacency[u]:
                new_paid = paid
                charge = self.charges[v]
                if distinct and self.repeats[v]:
                    missing = tuple(a for a in self.repeats[v] if a not in paid)
                    charge = self.single[v] + sum(self.weights[a] for a in missing)
                    if missing:
                        new_paid = paid.union(missing)
                total = cost + charge
                candidate = v, new_paid
                if total >= ceiling or total >= distance.get(candidate, inf):
                    continue
                distance[candidate] = total
                if need_cut:
                    prior[candidate] = (u, paid)
                heappush(queue, (total, next(order), candidate))
        return inf, ()


def optimized_cut(graph, queries, costs, weights, tau, distinct, limit=45, allowed=None, progress=None):
    start = monotonic()
    deadline = start + limit
    permitted = set(range(len(costs))) if allowed is None else set(allowed)
    cuts, plan, iterations = set(), set(), 0
    last_lb = 0
    model = pulp.LpProblem("anonymous_threshold_master", pulp.LpMinimize)
    x = {}
    objective = pulp.LpAffineExpression()
    def finish(status):
        optimal = status == "optimal"
        return dict(status=status, objective=last_lb if optimal else None,
                    lower_bound=last_lb, iterations=iterations, cuts=len(cuts),
                    wall_s=monotonic()-start), (plan if optimal else None)

    try:
        while monotonic() < deadline:
            iterations += 1
            if progress:
                progress(dict(iterations=iterations, cuts=len(cuts), lower_bound=last_lb))
            valuation = Weights(graph, plan, weights)
            found = False
            for s, t in queries:
                if monotonic() >= deadline:
                    raise TimeoutError
                val, row = valuation.search(s,t,distinct,tau,deadline=deadline)
                if val >= tau:
                    continue
                filtered = tuple((a, n) for a,n in row if a in permitted)
                if sum(n*weights[a] for a,n in filtered) < tau:
                    return finish("infeasible")
                if filtered in cuts:
                    continue
                found = True
                cuts.add(filtered)
                for a, _ in filtered:
                    if a not in x:
                        x[a] = pulp.LpVariable(f"x_{a}", cat="Binary")
                        objective.addterm(x[a], costs[a])
                model += pulp.lpSum(n*weights[a]*x[a] for a,n in filtered) >= tau
            if not found:
                # Repeated violated cuts would invalidate this optimality claim.
                if any(valuation.search(s,t,distinct,tau,need_cut=False,deadline=deadline)[0] < tau
                       for s,t in queries):
                    raise AssertionError("An existing master row is violated")
                return finish("optimal")
            model.setObjective(objective)
            if monotonic() >= deadline:
                raise TimeoutError
            model.solve(pulp.PULP_CBC_CMD(msg=False,threads=1,timeLimit=max(.01,deadline-monotonic())))
            if model.status == pulp.LpStatusInfeasible:
                return finish("infeasible")
            if model.status != pulp.LpStatusOptimal or model.sol_status != pulp.LpSolutionOptimal:
                return finish("time_limit")
            plan = {a for a,v in x.items() if v.value() is not None and v.value() > .5}
            last_lb = sum(costs[a] for a in plan)
    except TimeoutError:
        pass
    return finish("time_limit")


def compact(graph, queries, costs, weights, tau, limit=60):
    start = monotonic()
    model = pulp.LpProblem("anonymous_potentials", pulp.LpMinimize)
    x = [pulp.LpVariable(f"x_{a}", cat="Binary") for a in range(len(costs))]
    model += pulp.lpSum(c*v for c,v in zip(costs,x))
    charges = [pulp.lpSum(weights[a]*x[a] for a in row) for row in graph.owners]
    rev=[[] for _ in charges]
    for u,adj in enumerate(graph.adjacency):
        for v in adj:
            rev[v].append(u)
    def closure(adj, source):
        reached={source}
        stack=[source]
        while stack:
            for v in adj[stack.pop()]:
                if v not in reached:
                    reached.add(v)
                    stack.append(v)
        return reached
    for j,(s,t) in enumerate(queries):
        domain=closure(graph.adjacency,s)&closure(rev,t)
        if not domain:
            continue
        d = {v:pulp.LpVariable(f"d_{j}_{v}", lowBound=0,upBound=tau) for v in sorted(domain)}
        # Source ownership is included for abstract all-pairs tests. City terminals are unowned.
        model += d[s] <= charges[s]
        model += d[t] >= tau
        for u,adj in enumerate(graph.adjacency):
            if u % 512 == 0 and monotonic()-start >= limit:
                return dict(status="time_limit", objective=None,wall_s=monotonic()-start)
            if u not in domain:
                continue
            for v in adj:
                if v in domain:
                    model += d[v]-d[u] <= charges[v]
    remaining = limit - (monotonic()-start)
    if remaining <= 0:
        return dict(status="time_limit",objective=None,wall_s=monotonic()-start)
    model.solve(pulp.PULP_CBC_CMD(msg=False, threads=1, timeLimit=remaining))
    optimal = model.status == pulp.LpStatusOptimal and model.sol_status == pulp.LpSolutionOptimal
    status = "optimal" if optimal else ("infeasible" if model.status == pulp.LpStatusInfeasible else "time_limit")
    val = round(pulp.value(model.objective) or 0) if optimal else None
    if optimal:
        chosen = {a for a,v in enumerate(x) if v.value() is not None and v.value() > .5}
        measure = Weights(graph, chosen, weights)
        if any(measure.search(s,t,False,tau,False)[0] < tau for s,t in queries):
            raise AssertionError("Compact optimum failed replay")
    return dict(status=status, objective=val,wall_s=monotonic()-start)

