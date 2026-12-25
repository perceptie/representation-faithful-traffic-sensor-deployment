"""Anonymous four-site geometry fixtures for neutral, clipped topology comparisons."""

from random import Random

from .abstract_graph import Graph, hub_graph
from .solvers import _coverage, solve_compact_milp, solve_pace_cut, solve_recourse


def sampled_motif(road, sites, seed):
    sample = Random(seed).sample(sites, 4)
    attachments = {}
    for site, item in enumerate(sample):
        for rid, offset in item.ports:
            attachments.setdefault(rid, []).append((offset, site))
    originals = sorted({v for rid in attachments for v in (road.roads[rid].u, road.roads[rid].v)})
    local = {v: i for i, v in enumerate(originals)}
    groups = [[] for item in sample]
    n = len(originals)
    edges = []
    pairs = []
    for rid, ports in sorted(attachments.items()):
        link = road.roads[rid]
        chain = [local[link.u]]
        for _, owner in sorted(ports):
            groups[owner].append(n)
            chain.append(n)
            n += 1
        chain.append(local[link.v])
        for direction in sorted(link.directions):
            route = chain if direction == 1 else chain[::-1]
            edges.extend(zip(route, route[1:]))
            if route[0] != route[-1]:
                pairs.append((route[0], route[-1], 1))
    return Graph.create(n, edges, groups, nroad=len(originals)), list(dict.fromkeys(pairs))[:5]


def motif_comparison(road, sites, seed):
    g, qs = sampled_motif(road, sites, seed)
    h = hub_graph(g)
    costs = [1] * 4
    budget = 2
    methods = {}
    for mode in ("min_cost", "max_cov"):
        kw = {"mode": mode, "budget": budget, "threads": 1}
        rows = {
            "compact": solve_compact_milp(g, qs, costs, **kw),
            "compact_envelope": solve_compact_milp(g, qs, costs, restrict_envelope=True, **kw),
            "naive": solve_pace_cut(
                g,
                qs,
                costs,
                use_kernel=False,
                use_minhit_01bfs=False,
                use_disjoint_bundling=False,
                use_cut_lifting=False,
                use_warmstart=False,
                use_root_lp=False,
                **kw,
            ),
            "pace": solve_pace_cut(g, qs, costs, **kw),
            "hub": solve_pace_cut(h, qs, costs, **kw),
        }
        if any(r["status"] != "optimal" for r in rows.values()):
            raise AssertionError("Uncertified finite fixture")
        if len({r["optimal_value"] for name, r in rows.items() if name != "hub"}) != 1:
            raise AssertionError("Clipped subinstance objective discrepancy")
        methods[mode] = rows
    p = methods["min_cost"]["pace"]["optimal_value"]
    q = methods["min_cost"]["hub"]["optimal_value"]
    rec = solve_recourse(g, h, qs, costs, methods["min_cost"]["hub"]["selected_plan"], p)
    phi_p = methods["max_cov"]["pace"]["optimal_value"]
    phi_q = methods["max_cov"]["hub"]["optimal_value"]
    hit = len(_coverage(g, qs, methods["max_cov"]["hub"]["selected_plan"]))
    return {
        "scope": "Clipped four-site motif, five prespecified road endpoint pairs at most, Unit cost",
        "original_vertices": g.nroad,
        "vertices": len(g.adj),
        "arcs": g.arcs,
        "queries": len(qs),
        "sites": 4,
        "budget": budget,
        "z_P": p,
        "z_Q": q,
        "price": q / p if p > 0 else None,
        "budget_feasible_P": p <= budget,
        "budget_feasible_Q": q <= budget,
        "budget_separation": p <= budget < q,
        "Phi_P": phi_p,
        "Phi_Q": phi_q,
        "hub_plan_physical_coverage": hit,
        "model_coverage_gap": phi_p - phi_q,
        "hub_plan_coverage_loss": phi_p - hit,
        "recourse": {k: v for k, v in rec.items() if k.startswith("delta_")},
        "methods": {
            mode: {
                name: {
                    k: v for k, v in result.items() if k not in ("selected_plan", "compression_stats")
                }
                for name, result in rows.items()
            }
            for mode, rows in methods.items()
        },
    }
