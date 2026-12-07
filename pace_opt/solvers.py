"""Exact and heuristic solvers for abstract labelled directed-graph benchmarks."""

from collections import Counter
from math import isfinite
import os
from pathlib import Path
from time import perf_counter

from . import runtime_limits  # Apply thread limits before loading numerical dependencies.

import pulp

from .abstract_graph import blocked_ports, connected, deleted, envelope, path, reach, reach_mask, support, weighted_path
from .pp_kernel import Fragment, kernelize


def _validate(g, qs, costs, mode, budget):
    if len(g.site_ports) != len(costs) or any(c <= 0 or not isfinite(c) for c in costs):
        raise ValueError("Expected one positive finite cost per label")
    if mode not in ("min_cost", "max_cov"):
        raise ValueError("Unknown objective")
    if mode == "max_cov" and (budget is None or budget < 0 or not isfinite(budget)):
        raise ValueError("Max-Cov requires a finite nonnegative budget")
    for s, t, w in qs:
        if (
            not (0 <= s < len(g.adj) and 0 <= t < len(g.adj))
            or g.labels[s]
            or g.labels[t]
            or w < 0
            or not isfinite(w)
        ):
            raise ValueError("Queries require protected endpoints and nonnegative finite weights")


def _coverage(g, qs, plan):
    block = blocked_ports(g, plan)
    return {i for i, (s, t, _) in enumerate(qs) if not connected(g, s, t, block)}


def _cost(plan, costs):
    return sum(costs[a] for a in plan)


def _cbc(prob, seconds, threads, warm_start=False, *, mip=True):
    """PuLP can set problem status Optimal for a stopped integer incumbent. Check both statuses."""
    if threads != 1:
        raise ValueError("PACE requires CBC threads=1")
    if seconds <= 0:
        return False, False, False
    solver = pulp.PULP_CBC_CMD(msg=False, timeLimit=max(0.001, seconds), threads=threads,
                               warmStart=warm_start, mip=mip)
    scratch = Path(os.environ.get("PACE_CBC_TMPDIR") or (Path(__file__).resolve().parents[1] / "results" / ".cbc"))
    scratch.mkdir(parents=True, exist_ok=True)
    solver.tmpDir = str(scratch)
    prob.solve(solver)
    exact = prob.status == pulp.LpStatusOptimal and prob.sol_status == pulp.LpSolutionOptimal
    incumbent = prob.sol_status in (pulp.LpSolutionOptimal, pulp.LpSolutionIntegerFeasible)
    return exact, incumbent, prob.status == pulp.LpStatusInfeasible


def _result(status, value, plan, bound, start, **kwargs):
    gap = None if value is None or bound is None else abs(value - bound) / max(1.0, abs(value))
    out = {
        "status": status,
        "objective": value,
        "optimal_value": value if status == "optimal" else None,
        "selected_plan": sorted(plan) if plan is not None else None,
        "bound": bound,
        "certified_gap": gap,
        "iterations": 0,
        "total_cuts": 0,
        "kernel_time": 0.0,
        "master_time": 0.0,
        "master_vars": 0,
        "sep_time": 0.0,
        "compression_stats": {},
    }
    out.update(kwargs)
    out["total_time"] = perf_counter() - start
    return out


def solve_compact_milp(
    graph,
    queries,
    costs,
    mode="min_cost",
    budget=None,
    time_limit=300,
    threads=1,
    restrict_envelope=False,
    on_progress=None,
):
    start = perf_counter()
    if on_progress:
        on_progress({"_phase": "build", "_at": start, "active_sites": len(costs), "iterations": 0, "total_cuts": 0})
    _validate(graph, queries, costs, mode, budget)
    mincost = mode == "min_cost"
    prob = pulp.LpProblem("Compact", pulp.LpMinimize if mincost else pulp.LpMaximize)
    x = [pulp.LpVariable(f"x{a}", cat="Binary") for a in range(len(costs))]
    y = [pulp.LpVariable(f"y{i}", cat="Binary") for i in range(len(queries))] if not mincost else []
    payment = pulp.lpSum(c * v for c, v in zip(costs, x))
    if mincost:
        prob += payment
    else:
        prob += pulp.lpSum(w * y[i] for i, (_, _, w) in enumerate(queries))
        prob += payment <= budget
    d_count = 0
    for i, (s, t, w) in enumerate(queries):
        domain = (envelope(graph, s, t) | {s, t}) if restrict_envelope else range(len(graph.adj))
        d = {v: pulp.LpVariable(f"d{i}_{v}", 0, 1) for v in domain}
        d_count += len(d)
        prob += d[s] == 0
        prob += d[t] == (1 if mincost else y[i])
        for u, potential_u in d.items():
            for v in graph.adj[u]:
                if v in d:
                    prob += d[v] - potential_u <= pulp.lpSum(x[a] for a in graph.labels[v])
    master = perf_counter()
    if on_progress:
        on_progress({"_phase": "master", "_at": master, "iterations": 1})
    exact, has, inf = _cbc(prob, time_limit - (master - start), threads)
    master_time = perf_counter() - master
    if on_progress:
        on_progress({"_phase": "replay", "_at": perf_counter()})
    plan = {a for a, var in enumerate(x) if (var.value() or 0) > 0.5} if has else None
    value = None
    if plan is not None:
        hit = _coverage(graph, queries, plan)
        if mincost:
            if len(hit) == len(queries):
                value = _cost(plan, costs)
        elif _cost(plan, costs) <= budget:
            value = sum(queries[i][2] for i in hit)
    if exact and value is None:
        raise AssertionError("CBC optimum failed reachability replay")
    if exact and abs(value - (pulp.value(prob.objective) or 0)) > 1e-6:
        raise AssertionError("CBC optimum mismatch")
    status = "optimal" if exact else "infeasible" if inf else "time_limit"
    bound = value if exact else (0 if mincost else sum(q[2] for q in queries))
    return _result(
        status,
        value,
        plan if value is not None else None,
        None if inf else bound,
        start,
        master_time=master_time,
        iterations=1,
        potential_variables=d_count,
        master_vars=len(x),
    )


def _lift_support(f, labels, costs, **kwargs):
    """Shrink short supports only when an actual alternate walk witnesses the cut."""
    if not 1 < len(labels) <= 12:
        return labels
    g = f.graph
    allowed = bytearray(len(g.site_ports))
    for a in labels:
        allowed[a] = 1
    for a in sorted(labels, key=lambda a: (-costs[a] if costs is not None else 0, a)):
        if len(labels) <= 1:
            break
        if not allowed[a]:
            continue
        allowed[a] = 0
        alternate = path(g, f.s, f.t, allowed_site_mask=allowed, **kwargs)
        if alternate is None:
            allowed[a] = 1
        else:
            new_labels = support(g, alternate)
            for dropped in labels - new_labels:
                allowed[dropped] = 0
            labels = new_labels
    return labels


def _bundle(f, plan, minhit, bundling, lifting, costs=None, max_bundle=3):
    g = f.graph
    block = blocked_ports(g, plan)
    kwargs = dict(blocked_mask=block, domain_mask=f.domain_mask)
    if lifting and not minhit and path(g, f.s, f.t, allowed=(), **kwargs) is not None:
        yield frozenset()
        return
    packed = 0
    while max_bundle is None or packed < max_bundle:
        walk = path(g, f.s, f.t, minhit=minhit, **kwargs)
        if walk is None:
            break
        labels = support(g, walk)
        if lifting:
            labels = _lift_support(f, labels, costs, **kwargs)
        yield frozenset(labels)
        packed += 1
        if not bundling or not labels:
            break
        for a in labels:
            for p in g.site_ports[a]:
                block[p] = 1


def solve_pace_cut(
    graph,
    queries,
    costs,
    mode="min_cost",
    budget=None,
    time_limit=300,
    threads=1,
    use_kernel=True,
    use_minhit_01bfs=True,
    use_disjoint_bundling=True,
    use_cut_lifting=True,
    use_warmstart=True,
    allowed_sites=None,
    on_progress=None,
    use_lazy_cols=True,
    dominance_threshold=150,
    use_root_lp=True,
    max_lp_rounds=40,
    max_bundle=3,
    lp_time_frac=0.25,
):
    start = perf_counter()
    if max_bundle is not None and (not isinstance(max_bundle, int) or max_bundle < 1):
        raise ValueError("max_bundle must be a positive integer or None")
    if not isinstance(max_lp_rounds, int) or max_lp_rounds < 0 or not 0 <= lp_time_frac <= 1:
        raise ValueError("Invalid root LP round or time limit")
    lp_rounds = lp_cuts = 0
    lp_time = 0.0
    root_lp_bound = None
    budget_pruned = set()
    primal_cutoff = None
    def diagnostics():
        return dict(lp_rounds=lp_rounds, lp_cuts=lp_cuts, lp_time=lp_time,
                    root_lp_bound=root_lp_bound, budget_pruned=len(budget_pruned), primal_cutoff=primal_cutoff)
    def stage(name, **values):
        if on_progress:
            on_progress(dict(_phase=name, _at=perf_counter(), **values))
    stage("build", active_sites=len(costs), iterations=0, total_cuts=0, **diagnostics())
    _validate(graph, queries, costs, mode, budget)
    mincost = mode == "min_cost"
    allowed = set(range(len(costs))) if allowed_sites is None else set(allowed_sites)
    if not allowed <= set(range(len(costs))):
        raise ValueError("Unknown allowed site")
    if allowed != set(range(len(costs))):
        graph = type(graph).create(
            len(graph.adj),
            graph.edges(),
            [p if a in allowed else () for a, p in enumerate(graph.site_ports)],
        )
    forced = set()
    covered = set()
    stats = {}
    fragments = [Fragment(graph, s, t, w, i) for i, (s, t, w) in enumerate(queries)]
    if use_kernel:
        stage("kernel")
        k = kernelize(graph, queries, costs, mode, dominance_threshold=dominance_threshold, on_progress=(
            (lambda stats: on_progress({"compression_stats": stats})) if on_progress else None))
        fragments, forced, covered, stats = k.fragments, k.forced, k.covered, k.stats
        if k.infeasible:
            return _result(
                "infeasible",
                None,
                None,
                None,
                start,
                kernel_time=stats["kernel_time"],
                compression_stats=stats,
                **diagnostics(),
            )
    graphs = {id(f.graph): f.graph for f in fragments}
    active = ({a for g in graphs.values() for a, ports in enumerate(g.site_ports) if ports} & allowed
              if use_kernel else allowed)
    stage("build", active_sites=len(active))
    x = {}
    category = pulp.LpContinuous if use_root_lp else pulp.LpBinary
    y = {} if mincost else {f.qid: pulp.LpVariable(f"y{f.qid}", 0, 1, cat=category) for f in fragments}
    const = _cost(forced, costs) if mincost else sum(queries[i][2] for i in covered)
    cut_sites = set()
    master = pulp.LpProblem("PathCut", pulp.LpMinimize if mincost else pulp.LpMaximize)
    if mincost:
        payment = pulp.LpAffineExpression(constant=const)
        master.setObjective(payment)
    else:
        master += pulp.lpSum(f.weight * y[f.qid] for f in fragments) + const
        budget_row = pulp.LpConstraint(sense=pulp.LpConstraintLE, rhs=budget)
        master.addConstraint(budget_row)
        payment = budget_row.expr

    cutoff_row = None
    def add_columns(sites):
        for a in sorted(sites):
            var = x[a] = pulp.LpVariable(f"x{a}", 0, 1, cat=category)
            payment.addterm(var, costs[a])
            if cutoff_row is not None:
                cutoff_row.expr.addterm(var, costs[a])

    if not use_lazy_cols and not use_root_lp:
        add_columns(active)
    master_time = sep_time = 0.0
    iteration = 0
    cutkeys = set()
    packing_bounds = {}
    history = []

    def add_cut(f, supp):
        key = (None if mincost else f.qid, supp)
        if key in cutkeys:
            return False
        cutkeys.add(key)
        add_columns(supp - x.keys())
        cut_sites.update(supp)
        master.addConstraint(pulp.lpSum(x[a] for a in supp) >= (1 if mincost else y[f.qid]))
        if on_progress:
            on_progress({"total_cuts": len(cutkeys), "master_vars": len(x), "master_cols": len(x) + len(y)})
        return True

    deferred_seeds = []
    def separate(f, plan, warm=False):
        packing = 0
        cap = min(2, max_bundle or 2) if warm else max_bundle
        for i, supp in enumerate(_bundle(f, plan, use_minhit_01bfs, use_disjoint_bundling, use_cut_lifting,
                                         costs, cap)):
            if use_disjoint_bundling and supp:
                packing += min(costs[a] for a in supp)
            if warm and i:
                deferred_seeds.append((f, supp))
            else:
                add_cut(f, supp)
        if use_disjoint_bundling:
            packing_bounds[f.qid] = max(packing, packing_bounds.get(f.qid, 0))
            if warm and not mincost and packing > budget + 1e-10 * max(1, budget):
                y[f.qid].bounds(0, 0)
                budget_pruned.add(f.qid)

    def finish(status):
        stage("replay", total_cuts=len(cutkeys), iterations=iteration)
        if status == "optimal":
            hits = _coverage(graph, queries, best_plan)
            if mincost:
                verified = len(hits) == len(queries) and _cost(best_plan, costs) == best
            else:
                verified = _cost(best_plan, costs) <= budget and sum(queries[i][2] for i in hits) == best
            if not verified:
                raise AssertionError("Kernel incumbent failed final input-graph replay")
        return _result(
            status,
            best,
            best_plan,
            bound,
            start,
            kernel_time=stats.get("kernel_time", 0),
            compression_stats=stats,
            master_time=master_time,
            sep_time=sep_time,
            iterations=iteration,
            total_cuts=len(cutkeys),
            master_vars=len(x),
            master_cols=len(x) + len(y),
            cut_sites=len(cut_sites),
            packing_bounds=packing_bounds,
            cut_domain="reduced master" if use_kernel else "input action domain",
            incumbent_trace=history,
            **diagnostics(),
        )

    def progress():
        if on_progress is not None:
            on_progress({"objective": best, "selected_plan": sorted(best_plan), "bound": bound,
                         "iterations": iteration, "total_cuts": len(cutkeys), "master_cols": len(x) + len(y),
                         "master_time": master_time, "sep_time": sep_time, **diagnostics()})

    if mincost:
        best_plan = (active | forced) if fragments else forced.copy()
        if len(_coverage(graph, queries, best_plan)) != len(queries):
            best = best_plan = bound = None
            return finish("infeasible")
        best = _cost(best_plan, costs)
        bound = const
    else:
        best_plan = set()
        best = sum(queries[i][2] for i in _coverage(graph, queries, best_plan))
        bound = sum(w for _, _, w in queries)
    if not fragments or best == bound:
        return finish("optimal")
    progress()
    if use_warmstart and time_limit > perf_counter() - start:
        stage("build")
        greedy = solve_pace_greedy(graph, queries, costs, mode, budget)
        candidate = set(greedy["selected_plan"])
        hits = _coverage(graph, queries, candidate)
        candidate_cost = _cost(candidate, costs)
        if mincost and len(hits) == len(queries) and candidate_cost < best:
            best, best_plan = candidate_cost, candidate
        if not mincost and candidate_cost <= budget:
            value = sum(queries[i][2] for i in hits)
            if value > best:
                best, best_plan = value, candidate
        progress()
        if best == bound:
            return finish("optimal")
    if use_warmstart:
        stage("separation")
        then = perf_counter()
        for f in fragments:
            separate(f, set(), warm=True)
        sep_time += perf_counter() - then
        if mincost:
            bound = max(bound, const + max(packing_bounds.values(), default=0))
    if use_root_lp:
        lp_start = perf_counter()
        lp_deadline = start + lp_time_frac * time_limit
        while lp_rounds < max_lp_rounds and perf_counter() < lp_deadline:
            lp_rounds += 1
            stage("root_lp", master_vars=len(x), **diagnostics())
            if not (mincost and not x):
                exact, _, _ = _cbc(master, lp_deadline - perf_counter(), threads, mip=False)
                if not exact:
                    break
            xbar = {a: max(0.0, min(1.0, var.value() or 0.0)) for a, var in x.items()}
            ybar = {i: max(0.0, min(1.0, var.value() or 0.0)) for i, var in y.items()}
            root_lp_bound = const + (sum(costs[a] * val for a, val in xbar.items()) if mincost
                                     else sum(queries[i][2] * val for i, val in ybar.items()))
            # A fragment may be trimmed and have its own dense vertex numbering.
            weights = {}
            previous = lp_cuts
            for f in fragments:
                rhs = 1.0 if mincost else ybar[f.qid]
                if rhs <= 1e-4:
                    continue
                if perf_counter() >= lp_deadline:
                    break
                gid = id(f.graph)
                if gid not in weights:
                    weights[gid] = [sum(xbar.get(a, 0.0) for a in labels) for labels in f.graph.labels]
                walk = weighted_path(f.graph, f.s, f.t, weights[gid], f.domain_mask, threshold=rhs - 1e-4)
                if walk is not None:
                    supp = support(f.graph, walk)
                    if sum(xbar.get(a, 0.0) for a in supp) < rhs - 1e-4:
                        if use_cut_lifting:
                            supp = _lift_support(f, supp, costs, domain_mask=f.domain_mask)
                        lp_cuts += add_cut(f, frozenset(supp))
            lp_time = perf_counter() - lp_start
            if lp_cuts == previous:
                break
        lp_time = perf_counter() - lp_start
        # PuLP internally represents a binary variable as Integer with bounds [0, 1].
        category = pulp.LpBinary
        for var in (*x.values(), *y.values()):
            var.cat = pulp.LpInteger
    for f, supp in deferred_seeds:
        if f.qid not in budget_pruned:
            add_cut(f, supp)
    if not use_lazy_cols:
        add_columns(active - x.keys())
    if mincost and use_warmstart:
        primal_cutoff = best
        cutoff_row = pulp.lpSum(costs[a] * var for a, var in x.items()) <= best - const
        master.addConstraint(cutoff_row)
    progress()
    while perf_counter() - start < time_limit:
        iteration += 1
        stage("master", iterations=iteration, total_cuts=len(cutkeys), master_vars=len(x))
        then = perf_counter()
        # An empty minimum-cost master has the analytic optimum x=0. Avoid
        # PuLP's persistent dummy variable before later columns are installed.
        if mincost and not x:
            exact, has, inf = True, True, False
        else:
            mip_start = False
            if use_warmstart and forced <= best_plan:
                # Project the incumbent onto the priced columns. Only submit a
                # CBC start after checking feasibility in the restricted master.
                warm = x.keys() & best_plan
                violated = {qid for qid, supp in cutkeys if warm.isdisjoint(supp)}
                if not mincost or not violated:
                    for a, var in x.items():
                        var.setInitialValue(int(a in warm))
                    for qid, var in y.items():
                        var.setInitialValue(int(qid not in violated and qid not in budget_pruned))
                    mip_start = True
            exact, has, inf = _cbc(master, time_limit - (perf_counter() - start), threads, mip_start)
        master_time += perf_counter() - then
        stage("separation")
        if inf:
            raise AssertionError("Restricted master contradicted feasible incumbent")
        if not has:
            break
        plan = forced | {a for a, var in x.items() if (var.value() or 0) > 0.5}
        claimed = set() if mincost else {i for i, var in y.items() if (var.value() or 0) > 0.5}
        if exact:
            trial = _cost(plan, costs) if mincost else const + sum(queries[i][2] for i in claimed)
            bound = max(bound, trial) if mincost else min(bound, trial)
        then = perf_counter()
        blocks = {gid: blocked_ports(g, plan) for gid, g in graphs.items()}
        hit = covered | {f.qid for f in fragments if not connected(
            f.graph, f.s, f.t, blocks[id(f.graph)], f.domain_mask)}
        if mincost and len(hit) == len(queries) and _cost(plan, costs) <= best:
            best, best_plan = _cost(plan, costs), plan
        if not mincost:
            value = sum(queries[i][2] for i in hit)
            if _cost(plan, costs) > budget:
                raise AssertionError("Budget violation")
            if value > best:
                best, best_plan = value, plan
        history.append(
            {
                "iteration": iteration,
                "candidate_coverage": sum(queries[i][2] for i in hit),
                "incumbent": best,
                "bound": bound,
                "elapsed": perf_counter() - start,
            }
        )
        if best == bound:
            sep_time += perf_counter() - then
            return finish("optimal")
        before = len(cutkeys)
        for f in fragments:
            if f.qid not in hit and (mincost or f.qid in claimed):
                separate(f, plan)
        sep_time += perf_counter() - then
        if mincost:
            bound = max(bound, const + max(packing_bounds.values(), default=0))
            if best == bound:
                return finish("optimal")
        if not exact:
            break
        progress()
        if before == len(cutkeys):
            raise AssertionError("Separation stalled")
    return finish("time_limit")


def _prune(g, qs, costs, plan):
    """Maintain exact reachability as selected sites are tentatively reopened."""
    plan = set(plan)
    block = blocked_ports(g, plan)
    targets = {}
    for s, t, _ in qs:
        targets.setdefault(s, set()).add(t)
    closures = []
    for s, ts in targets.items():
        vis = reach_mask(g.adj, s, block)
        protected = {t for t in ts if not vis[t]}
        if protected:
            closures.append((vis, protected))
    for a in sorted(plan, key=lambda a: (-costs[a], a)):
        opened = [v for v in g.site_ports[a] if len(g.labels[v]) == 1 or
                  all(b == a or b not in plan for b in g.labels[v])]
        for v in opened:
            block[v] = 0
        deltas = []
        keep = False
        for vis, ts in closures:
            added = [v for v in opened if any(vis[u] for u in g.rev[v])]
            deltas.append((vis, added))
            for v in added:
                vis[v] = 1
            for u in added:
                if u in ts:
                    keep = True
                    break
                for v in g.adj[u]:
                    if not vis[v] and not block[v]:
                        added.append(v)
                        vis[v] = 1
            if keep:
                break
        if keep:
            for v in opened:
                block[v] = 1
            for vis, added in deltas:
                for v in added:
                    vis[v] = 0
        else:
            plan.remove(a)
    return plan


def solve_recourse(port_graph, hub_graph, queries, costs, hub_plan, z_P, *,
                   collect_certificates=True, time_limit=300, threads=1):
    start = perf_counter()
    plan = set(hub_plan)
    if len(_coverage(hub_graph, queries, plan)) != len(queries):
        raise ValueError("Hub plan must be feasible")
    certificates = {}
    necessary = {}
    for name, g in [("P", port_graph), ("Q", hub_graph)]:
        necessary[name] = set()
        certificates[name] = {}
        for a in sorted(plan):
            retained = plan - {a}
            blocked = deleted(g, retained)
            certs = []
            for s, t, _ in queries:
                walk = path(g, s, t, retained)
                if walk is not None:
                    certs.append({"source": s, "target": t, "path": walk})
                    necessary[name].add(a)
                    break
                if collect_certificates:
                    certs.append({"source": s, "target": t, "closure": sorted(reach(g.adj, s, blocked))})
            if collect_certificates:
                certificates[name][a] = certs
    if not necessary["P"] <= necessary["Q"]:
        raise AssertionError("Necessity inclusion failed")
    greedy = _prune(port_graph, queries, costs, plan)
    subset = solve_pace_cut(port_graph, queries, costs, allowed_sites=plan, threads=threads,
                            time_limit=max(0, time_limit - (perf_counter()-start)))
    if subset["status"] != "optimal":
        raise RuntimeError("Physical subset optimum uncertified")
    hub_cost = _cost(plan, costs)
    g_cost = _cost(greedy, costs)
    v = subset["optimal_value"]
    if not z_P <= v <= g_cost <= hub_cost:
        raise ValueError("Inconsistent physical optimum or subset")
    return {
        "N_P": sorted(necessary["P"]),
        "N_Q": sorted(necessary["Q"]),
        "E": sorted(necessary["Q"] - necessary["P"]),
        "certificates": certificates,
        "S_greedy": sorted(greedy),
        "S_subset": subset["selected_plan"],
        "v_P": v,
        "delta_greedy": hub_cost - g_cost,
        "delta_synergy": g_cost - v,
        "delta_subst": v - z_P,
    }


def _ranked_plan(graph, queries, costs, ordered, mode, budget):
    _validate(graph, queries, costs, mode, budget)
    block = bytearray(len(graph.adj))
    surviving = {}
    for i, (s, t, _) in enumerate(queries):
        walk = path(graph, s, t, blocked_mask=block)
        if walk is not None:
            surviving[i] = support(graph, walk)
    plan = set()
    spent = 0
    for a in ordered:
        if not surviving:
            break
        if mode != "min_cost" and spent + costs[a] > budget:
            continue
        plan.add(a)
        spent += costs[a]
        for v in graph.site_ports[a]:
            block[v] = 1
        for i in [i for i, labels in surviving.items() if a in labels]:
            s, t, _ = queries[i]
            walk = path(graph, s, t, blocked_mask=block)
            if walk is None:
                del surviving[i]
            else:
                surviving[i] = support(graph, walk)
    plan = _prune(graph, queries, costs, plan)
    hit = set(range(len(queries))) - surviving.keys()
    return {
        "selected_plan": sorted(plan),
        "cost": _cost(plan, costs),
        "coverage": sum(queries[i][2] for i in hit),
        "feasible": len(hit) == len(queries),
    }


def solve_degree_baseline(graph, queries, costs, mode="min_cost", budget=None):
    score = [
        sum(len(graph.adj[v]) + len(graph.rev[v]) for v in group) / costs[a]
        for a, group in enumerate(graph.site_ports)
    ]
    return _ranked_plan(
        graph, queries, costs, sorted(range(len(costs)), key=lambda a: (-score[a], a)), mode, budget
    )


def solve_od_freq_baseline(graph, queries, costs, mode="min_cost", budget=None):
    score = Counter()
    for s, t, w in queries:
        for a in support(graph, path(graph, s, t) or ()):
            score[a] += w
    order = sorted(range(len(costs)), key=lambda a: (-score[a] / costs[a], a))
    return _ranked_plan(graph, queries, costs, order, mode, budget)


def solve_pace_greedy(graph, queries, costs, mode="min_cost", budget=None):
    _validate(graph, queries, costs, mode, budget)
    chosen = set()
    spent = 0
    block = bytearray(len(graph.adj))
    surviving = {}
    dirty = range(len(queries))
    while True:
        for i in dirty:
            s, t, _ = queries[i]
            walk = path(graph, s, t, minhit=True, blocked_mask=block)
            if walk is None:
                surviving.pop(i, None)
            else:
                surviving[i] = support(graph, walk)
        score = Counter()
        for i, labels in surviving.items():
            for a in labels:
                if mode == "min_cost" or spent + costs[a] <= budget:
                    score[a] += queries[i][2]
        if not score:
            break
        a = min(score, key=lambda a: (-score[a] / costs[a], a))
        chosen.add(a)
        spent += costs[a]
        for v in graph.site_ports[a]:
            block[v] = 1
        dirty = [i for i, labels in surviving.items() if a in labels]
    chosen = _prune(graph, queries, costs, chosen)
    return dict(selected_plan=sorted(chosen), cost=_cost(chosen, costs),
                coverage=sum(w for i, (_, _, w) in enumerate(queries) if i not in surviving),
                feasible=not surviving)
