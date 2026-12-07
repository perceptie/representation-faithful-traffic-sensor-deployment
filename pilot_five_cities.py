"""Aggregate, non-geolocating public topology and historical geometry audit."""

import argparse
import hashlib
import json
import platform
import random
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter

from pace_opt.runtime_limits import MAX_WORKERS, worker_budget
from extract_cities import cohort_digest
from pace_opt.abstract_graph import Graph, envelope, reach
from pace_opt.motifs import motif_comparison
from pace_opt.port_graph import generate_sites, read_graphml
from pace_opt.pp_kernel import Fragment, compact, private_checks, private_safe, remap
from pace_opt.provenance import record, save_report

ROOT = Path(__file__).resolve().parent


def _aggregate_topology(network, cohort):
    """Build anonymous local integer indices for structural measurements; discard the crosswalk."""
    chains = [[] for _ in network.roads]
    groups = []
    next_id = len(network.nodes)
    for site in cohort.sites:
        group = []
        for rid, offset in site.ports:
            chains[rid].append((offset, next_id))
            group.append(next_id)
            next_id += 1
        groups.append(group)
    edges = []
    lengths = [[] for _ in network.nodes]
    for road, chain in zip(network.roads, chains):
        chain.sort()
        positions = [0.0, *(s for s, p in chain), road.length]
        if chain and any(a >= b for a, b in zip(positions, positions[1:])):
            raise AssertionError("Noninterior or tied offset")
        nodes = [road.u, *(p for s, p in chain), road.v]
        if 1 in road.directions:
            edges.extend(zip(nodes, nodes[1:]))
            lengths[road.u].append((road.v, road.length))
        if -1 in road.directions:
            edges.extend(zip(nodes[:0:-1], nodes[-2::-1]))
            lengths[road.v].append((road.u, road.length))
    return Graph.create(next_id, edges, groups, len(network.nodes), network.nodes, tuple(map(tuple, lengths)))


def uniform_pairs(g, seed, count):
    rng = random.Random(seed)
    pairs = []
    cache = {}
    if not 0 <= count <= g.nroad * (g.nroad - 1):
        raise ValueError("Requested number exceeds distinct ordered pairs")
    for _ in range(max(200, 30 * count)):
        if len(pairs) == count:
            break
        s, t = rng.sample(range(g.nroad), 2)
        if (s, t) in pairs:
            continue
        if s not in cache:
            cache[s] = reach(g.adj, s)
        if t in cache[s]:
            pairs.append((s, t))
    if len(pairs) < count:
        selected = set(pairs)
        needed = count - len(pairs)
        seen = 0
        reservoir = []
        for s in range(g.nroad):
            eligible = cache[s] if s in cache else reach(g.adj, s)
            for t in sorted(v for v in eligible if v < g.nroad and v != s and (s, v) not in selected):
                seen += 1
                if len(reservoir) < needed:
                    reservoir.append((s, t))
                else:
                    pos = rng.randrange(seen)
                    if pos < needed:
                        reservoir[pos] = (s, t)
        if seen < needed:
            raise ValueError("Insufficient reachable distinct ordered pairs")
        pairs.extend(reservoir)
    return pairs


def _city(args):
    city, radius, seed, count, clearance_policy = args
    manifest = json.loads((ROOT / "data/cities/manifest.json").read_text())
    entry = manifest["cities"][city]
    p = ROOT / "data/cities" / entry["filename"]
    assert hashlib.sha256(p.read_bytes()).hexdigest() == entry["sha256"]
    network = read_graphml(p)
    then = perf_counter()
    clearance = radius if clearance_policy == "radius" else 20.0
    cohort = generate_sites(network, radius, min_endpoint_clearance_m=clearance)
    gen = perf_counter() - then
    g = _aggregate_topology(network, cohort)
    assert not any(v in neighbors for v, neighbors in enumerate(g.adj))
    reference = None
    if radius == 20 and city in manifest["frozen_cohorts"]:
        archive = manifest["frozen_cohorts"][city]
        rows = [
            {"host_road": s.host, "ports": [{"road": r, "s_m": o} for r, o in s.ports]}
            for s in cohort.geometric_sites
        ]
        digest = cohort_digest(rows)
        reference = {
            "original_sites": archive["original_sites"],
            "original_mm_digest": archive["cohort_mm_sha256"],
            "replay_sites": len(rows),
            "replay_mm_digest": digest,
            "match": (digest == archive["cohort_mm_sha256"]),
        }
        if not reference["match"]:
            raise AssertionError((city, reference))
    global_safe = private_checks(g)
    totals = {
        "envelope_vertices": 0,
        "envelope_arcs": 0,
        "r2_vertices": 0,
        "r2_arcs": 0,
        "r3_vertices": 0,
        "r3_arcs": 0,
        "local_present": 0,
        "local_safe": 0,
        "locally_safe_only": 0,
        "local_multiport_present": 0,
        "local_multiport_safe": 0,
    }
    queries = uniform_pairs(g, seed, count)
    ports = frozenset(v for ps in g.site_ports for v in ps)
    unreachable_to_any_sensor = sum(t in reach(g.adj, s, ports) for s, t in queries)
    # Caching repeated envelopes preserves individual query weighting.
    env_cache = {}
    for qid, (s, t) in enumerate(queries):
        env = frozenset(envelope(g, s, t))
        if env not in env_cache:
            checks = private_checks(g, env)
            multi = [a for a in checks if sum(p in env for p in g.site_ports[a]) > 1]
            env_cache[env] = (
                len(checks),
                sum(checks.values()),
                sum(ok and not global_safe[a] for a, ok in checks.items()),
                len(multi),
                sum(checks[a] for a in multi),
            )
        for key, value in zip(
            (
                "local_present",
                "local_safe",
                "locally_safe_only",
                "local_multiport_present",
                "local_multiport_safe",
            ),
            env_cache[env],
        ):
            totals[key] += value
        f = remap(Fragment(g, s, t, 1, qid), env)
        totals["envelope_vertices"] += len(f.graph.adj)
        totals["envelope_arcs"] += f.graph.arcs
        r = compact(f)
        totals["r2_vertices"] += len(r.graph.adj)
        totals["r2_arcs"] += r.graph.arcs
        merges = [
            ps for a, ps in enumerate(r.graph.site_ports) if len(ps) > 1 and private_safe(r.graph, a)
        ]
        if merges:
            r = compact(remap(r, merge=merges))
        totals["r3_vertices"] += len(r.graph.adj)
        totals["r3_arcs"] += r.graph.arcs
    return dict(
        city=city,
        radius_m=radius,
        clearance_m=clearance,
        projection=network.projection,
        seed=seed,
        queries=count,
        workload="Unif",
        clipped_motif=motif_comparison(network, cohort.sites, seed),
        full_city_budget_comparison={
            "budget": 2,
            "cost": "Unit",
            "P_feasible": False if unreachable_to_any_sensor else None,
            "Q_feasible": False if unreachable_to_any_sensor else None,
            "separation": False if unreachable_to_any_sensor else None,
            "price": None,
            "price_status": "infeasible" if unreachable_to_any_sensor else "not_solved",
            "equal_budget_coverage_loss": None,
            "coverage_status": "not_solved",
        },
        shared_infeasible_queries=unreachable_to_any_sensor,
        workload_min_cost_infeasible=bool(unreachable_to_any_sensor),
        nodes=g.nroad,
        raw_arcs=network.raw_arcs,
        physical_roads=len(network.roads),
        geometric_sites=len(cohort.geometric_sites),
        sites=len(cohort.sites),
        ports=len(g.adj) - g.nroad,
        P_vertices=len(g.adj),
        P_arcs=g.arcs,
        Q_vertices=len(g.adj) + len(g.site_ports),
        Q_arcs=g.arcs + 2 * (len(g.adj) - g.nroad),
        generation_s=gen,
        exclusions=cohort.counts,
        global_safe=sum(global_safe.values()),
        global_present=len(global_safe),
        archive_replay=reference,
        **totals,
        retained_vertices=totals["r3_vertices"] / (count * len(g.adj)),
        retained_arcs=totals["r3_arcs"] / (count * g.arcs),
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, choices=range(1, MAX_WORKERS+1), default=MAX_WORKERS)
    ap.add_argument("--seed", type=int, default=20261130)
    ap.add_argument("--queries", type=int, default=25)
    ap.add_argument("--clearance", choices=["radius", "fixed20"], default="radius")
    args = ap.parse_args()
    if args.queries < 1:
        ap.error("Require positive queries")
    args.workers = worker_budget(args.workers)
    cities = ["Winterswijk", "Manhattan", "Amsterdam", "Utrecht", "Rotterdam"]
    jobs = [(c, r, args.seed, args.queries, args.clearance) for r in [20.0, 30.0] for c in cities]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        rows = list(pool.map(_city, jobs))
    results = ROOT / "results"
    results.mkdir(exist_ok=True)
    payload = {
        "scope": "Public-city 25-OD Unif structural audit (R1, R2, safe R3); separate exact budget/coverage comparisons on four-site clipped motifs.",
        "python": platform.python_version(),
        "workers": args.workers,
        "seed": args.seed,
        "projection": "UTM per city; continuous WKT geometry, strict footprint",
        "clearance_policy": args.clearance,
        "seconds_definition": "Wall time of site generation, including both grid indices, excluding GraphML parsing",
        "aggregation": "Sum per-query vertex/arc counts divided by Q times raw graph size; absent sites excluded in local rates",
        "provenance": record(__file__),
        "min_cost_feasibility": "P and Q share feasibility for the full unrestricted action domain by all-site deletion.",
        "rows": rows,
    }
    save_report(results / "pilot_summary.json", payload)
    for row in rows:
        print(
            "{city} r={radius_m:.0f} roads={physical_roads} sites={sites} ports={ports} gen={generation_s:.3f}s "
            "global={global_safe}/{global_present} local={local_safe}/{local_present} Vfrac={retained_vertices:.4f} Efrac={retained_arcs:.4f}".format(
                **row
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
