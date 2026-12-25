"""Time-bounded, aggregate-only optimization benchmark on frozen public GraphML."""

import argparse
import hashlib
import json
import multiprocessing as mp
import os
import signal
import tempfile
import traceback
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from functools import lru_cache
from pathlib import Path
from time import monotonic

from pace_opt.runtime_limits import MAX_WORKERS, worker_budget
from pilot_five_cities import _aggregate_topology
from pace_opt.abstract_graph import hub_graph
from pace_opt.port_graph import generate_sites, read_graphml
from pace_opt.provenance import record, save_report
from pace_opt.solvers import (
    _coverage, solve_compact_milp, solve_degree_baseline, solve_od_freq_baseline,
    solve_pace_cut, solve_pace_greedy, solve_recourse,
)
from pace_opt.workloads import costs_for, sample_grid

ROOT = Path(__file__).resolve().parent
CITIES = ("Winterswijk", "Manhattan", "Amsterdam", "Utrecht", "Rotterdam")
REGIMES = ("Unif", "Esc", "Prox")
METHODS = ("PACE-Opt", "Hub-Opt", "Naive-Benders", "PACE-Greedy", "Degree", "OD-Freq", "Compact-MILP-Env")
HEURISTICS = {"PACE-Greedy": solve_pace_greedy, "Degree": solve_degree_baseline, "OD-Freq": solve_od_freq_baseline}
FORK = mp.get_context("fork")


@lru_cache(maxsize=1)
def graphs(city, radius, cohort):
    entry = json.loads((ROOT / "data/cities/manifest.json").read_text())["cities"][city]
    src = ROOT / "data/cities" / entry["filename"]
    if hashlib.sha256(src.read_bytes()).hexdigest() != entry["sha256"]:
        raise ValueError(f"GraphML checksum mismatch for {city}")
    road = read_graphml(src)
    sites = generate_sites(road, radius_m=radius, mode=cohort)
    g = _aggregate_topology(road, sites)
    if cohort == "full_road":
        if any(v < g.nroad for u in range(g.nroad) for v in g.adj[u]):
            raise AssertionError("All-site residual contains an original road arc")
    return g, hub_graph(g), dict(physical_roads=len(road.roads), nodes=g.nroad, sites=len(sites.sites),
                                ports=len(g.adj)-g.nroad, P_vertices=len(g.adj), P_arcs=g.arcs,
                                collisions=sites.counts, graphml_sha256=entry["sha256"])


def _run_method(method, g, h, qs, costs, mode, budget, limit, callback, recourse):
    if method == "Recourse":
        plan, z = recourse
        try:
            result = solve_recourse(g, h, qs, costs, plan, z, collect_certificates=False, time_limit=limit)
        except RuntimeError as exc:
            if str(exc) == "Physical subset optimum uncertified":
                return dict(status="time_limit", reason=str(exc))
            raise
        return dict(status="optimal", **{k: v for k, v in result.items() if k.startswith("delta") or k == "v_P"})
    kw = dict(mode=mode, budget=budget)
    if method in HEURISTICS:
        r = HEURISTICS[method](g, qs, costs, **kw)
        obj = (r["cost"] if r["feasible"] else None) if mode == "min_cost" else r["coverage"]
        return dict(status="heuristic", objective=obj, feasible=r["feasible"], cost=r["cost"], coverage=r["coverage"])
    kw.update(time_limit=limit, threads=1)
    target = h if method == "Hub-Opt" else g
    if method == "Compact-MILP-Env":
        r = solve_compact_milp(g, qs, costs, restrict_envelope=True, on_progress=callback, **kw)
    else:
        enhanced = method != "Naive-Benders"
        r = solve_pace_cut(target, qs, costs, use_kernel=enhanced, use_warmstart=enhanced,
                           use_root_lp=enhanced and method != "PACE-Opt (no Root-LP)",
                           use_minhit_01bfs=enhanced, use_disjoint_bundling=enhanced,
                           use_cut_lifting=enhanced, use_lazy_cols=enhanced, on_progress=callback, **kw)
    return r


def _child(conn, scratch, args, runner=_run_method):
    os.setsid()
    os.environ["PACE_CBC_TMPDIR"] = scratch
    try:
        conn.send(("ready", monotonic()))
        r = runner(*args[:-1], callback=lambda d: conn.send(("progress", d)), recourse=args[-1])
        conn.send(("done", r))
    except Exception:
        conn.send(("error", traceback.format_exc()))
    finally:
        conn.close()


def bounded(method, g, h, qs, costs, mode, budget, limit, recourse=None, *, runner=_run_method):
    args = method, g, h, qs, costs, mode, budget, limit, recourse
    fallback = dict(status="time_limit", objective=None, bound=None, selected_plan=None, optimal_value=None)
    if method != "Recourse" and method not in HEURISTICS:
        fallback["bound"] = 0 if mode == "min_cost" else sum(q[2] for q in qs)
        if mode == "max_cov":
            fallback.update(objective=0, selected_plan=[])
    rx, tx = FORK.Pipe(duplex=False)
    with tempfile.TemporaryDirectory(prefix="pace-cbc-") as scratch:
        proc = FORK.Process(target=_child, args=(tx, scratch, args, runner))
        proc.start()
        tx.close()
        if not rx.poll(15):
            proc.kill()
            proc.join()
            raise RuntimeError("Solver worker failed before initialization")
        ready, start = rx.recv()
        if ready != "ready":
            raise RuntimeError("Invalid worker handshake")
        phase = "heuristic" if method in HEURISTICS else "recourse" if method == "Recourse" else "build"
        last = start
        reported = False
        phases = {}
        metrics = {"active_sites": len(costs), "master_vars": None, "iterations": None if method in HEURISTICS else 0,
                   "total_cuts": None if method in HEURISTICS else 0}
        try:
            while rx.poll(max(0, start+limit-monotonic())):
                try:
                    kind, data = rx.recv()
                except EOFError:
                    if proc.exitcode not in (0, None):
                        fallback.update(status="worker_failure", exitcode=proc.exitcode)
                    break
                if kind in ("done", "error"):
                    reported = True
                if kind == "progress":
                    if "_phase" in data:
                        now = data.pop("_at")
                        phases[phase] = phases.get(phase, 0) + now-last
                        last, phase = now, data.pop("_phase")
                    for k in metrics:
                        if k in data:
                            metrics[k] = data[k]
                    current_sites = data.get("compression_stats", {}).get("active_sites")
                    if current_sites is not None:
                        metrics["active_sites"] = current_sites
                    fallback.update(data)
                elif kind == "error":
                    raise RuntimeError(data)
                elif kind == "done":
                    if "master_vars" in data:
                        metrics["master_vars"] = data["master_vars"]
                    fallback = data
                    break
                if monotonic() >= start+limit:
                    break
        finally:
            end = monotonic()
            elapsed = end-start
            phases[phase] = phases.get(phase, 0) + end-last
            # Includes a CBC subprocess still writing an MPS/solution at the deadline.
            try:
                if not reported:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
            finally:
                proc.join()
                rx.close()
    fallback["wall_s"] = elapsed
    if fallback.get("objective") is not None and fallback.get("bound") is not None:
        fallback["certified_gap"] = abs(fallback["objective"] - fallback["bound"]) / max(1, abs(fallback["objective"]))
    fallback["bottleneck"] = dict(metrics, phase_at_exit=phase, phase_seconds=phases,
                                  kernel_time=phases.get("kernel", 0.0), master_time=phases.get("master", 0.0),
                                  sep_time=phases.get("separation", 0.0))
    fallback.pop("incumbent_trace", None)
    fallback.pop("packing_bounds", None)
    stats = fallback.get("compression_stats", {})
    for k in ("unconditionally_forced", "conditional_fixings"):
        if k in stats:
            stats[k] = len(stats[k])
    plan = fallback.pop("selected_plan", None)
    if plan is not None:
        target = h if method == "Hub-Opt" else g
        hit = len(_coverage(target, qs, plan))
        cost = sum(costs[a] for a in plan)
        if mode == "min_cost":
            assert hit == len(qs) and cost == fallback["objective"]
        else:
            assert cost <= budget and hit == fallback["objective"]
        if method == "Hub-Opt":
            fallback["physical_coverage"] = len(_coverage(g, qs, plan))
    return fallback, plan


def instances():
    rows = [(c, r, "full_road", w, k, None)
            for c in CITIES for r in ([20, 30] if c in ("Amsterdam", "Rotterdam") else [20])
            for w in REGIMES for k in (["Unit", "Hetero"] if w == "Esc" else ["Unit"])]
    rows.extend(("Amsterdam", 20, "multiport_archive", w, "Unit", None) for w in REGIMES)
    rows.extend(("Rotterdam", 20, "multiport_archive", w, "Unit", b) for w in REGIMES for b in (5, 10))
    return rows


def proven(results):
    values = {r["optimal_value"] for name, r in results.items()
              if name != "Hub-Opt" and r["status"] == "optimal"}
    if len(values) > 1:
        raise AssertionError("Disagreeing optimal physical objectives")
    return next(iter(values), None)


@lru_cache(maxsize=2)
def inputs(spec, seed, count):
    city, radius, cohort, regime, cost, fixed = spec
    g, h, topology = graphs(city, radius, cohort)
    sparse_cost = cohort == "multiport_archive" and fixed is None
    qs = sample_grid(g, regime, count, seed, require_interceptable=sparse_cost)
    qs_max = sample_grid(g, regime, count, seed) if sparse_cost else qs
    costs = costs_for(g, cost, seed)
    all_sites = range(len(costs))
    for workload in (qs, qs_max) if qs != qs_max else (qs,):
        if _coverage(g, workload, all_sites) != _coverage(h, workload, all_sites):
            raise AssertionError("Different all-site reachability on P and Q")
    feasible = len(_coverage(g, qs, all_sites))
    if fixed is None and feasible != count:
        raise AssertionError("Infeasible Min-Cost sample")
    info = dict(**topology, eligible_min_count=feasible if fixed is None else None,
                max_interceptable=len(_coverage(g, qs_max, all_sites)), all_site_cost=sum(costs),
                same_query_samples=(qs == qs_max) if fixed is None else None)
    return g, h, qs, qs_max, costs, info


def run_one(job, seed, count, limit):
    spec, mode, method, budget, recourse = job
    g, h, qs, qs_max, costs, info = inputs(spec, seed, count)
    result, plan = bounded(method, g, h, qs if mode == "min_cost" else qs_max,
                           costs, mode, budget, limit, recourse)
    # Keep a certified hub plan in memory only until the subset replay finishes.
    return info, result, plan if method == "Hub-Opt" and mode == "min_cost" and result["status"] == "optimal" else None


def objective_summary(row, hub=False):
    runs = row["methods"]["min_cost"]
    candidates = {"all_sites": row["all_site_cost"]}
    lower = 1
    for name, run in runs.items():
        if (name == "Hub-Opt") == hub and run.get("bound") is not None:
            lower = max(lower, run["bound"])
        # A feasible hub plan is also feasible on the physical graph (replayed).
        if (not hub or name == "Hub-Opt") and run.get("objective") is not None:
            candidates[name] = run["objective"]
    upper = min(candidates.values())
    if lower > upper:
        raise AssertionError("Incompatible cost certificates")
    return dict(certified_lower_bound=lower, best_feasible_incumbent=upper,
                incumbent_sources=sorted(k for k, v in candidates.items() if v==upper),
                certified_gap=(upper-lower)/max(1, upper))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, choices=range(1, MAX_WORKERS+1), default=MAX_WORKERS)
    ap.add_argument("--time-limit", type=int, default=120)
    ap.add_argument("--seed", type=int, default=20261130)
    ap.add_argument("--queries", type=int, default=25)
    args = ap.parse_args()
    if args.time_limit <= 0 or args.queries <= 0:
        ap.error("Invalid worker count, time limit or workload size")
    args.workers = worker_budget(args.workers)
    specs = instances()
    rows = {}
    todo, compact = [], []
    private_plans = {}
    def schedule(spec, mode, budget):
        for method in METHODS:
            (compact if method == "Compact-MILP-Env" else todo).append((spec, mode, method, budget, None))
    for spec in specs:
        city, radius, cohort, regime, cost, fixed = spec
        rows[spec] = dict(city=city, radius_m=radius, cohort=cohort, regime=regime, cost=cost,
                          queries=args.queries, budget=fixed, budget_source="fixed" if fixed else None,
                          methods={}, recourse=None, recourse_status="not_applicable" if fixed else "uncertified",
                          price=None, z_P=None, z_Q=None, Phi_P=None, Phi_Q=None)
        schedule(spec, "max_cov" if fixed else "min_cost", fixed)
    out = ROOT / "results/full_city_pilot.json"
    provenance = record(__file__)
    for path in ("pilot_five_cities.py", "full_city_report.py"):
        provenance["files"][path] = hashlib.sha256((ROOT/path).read_bytes()).hexdigest()
    payload = dict(seed=args.seed, queries=args.queries, time_limit_s=args.time_limit, workers=args.workers,
                   cbc_threads=1, max_simultaneous_compact=min(4,args.workers), expected_rows=len(specs),
                   budget_policy="half_exact_zP when certified, half_incumbent otherwise; Python round (ties to even)",
                   provenance=provenance)
    completed = 0
    inflight = {}
    with ProcessPoolExecutor(max_workers=args.workers, mp_context=FORK) as pool:
        while todo or compact or inflight:
            ncompact = sum(job[2] == "Compact-MILP-Env" for job in inflight.values())
            while len(inflight) < args.workers:
                if compact and ncompact < payload["max_simultaneous_compact"]:
                    job = compact.pop(0)
                    ncompact += 1
                elif todo:
                    job = todo.pop(0)
                else:
                    break
                fut = pool.submit(run_one, job, args.seed, args.queries, args.time_limit)
                inflight[fut] = job
            done, _ = wait(inflight, return_when=FIRST_COMPLETED)
            for fut in done:
                spec, mode, method, budget, _ = inflight.pop(fut)
                info, result, plan = fut.result()
                row = rows[spec]
                row.update(info)
                completed += 1
                if method == "Recourse":
                    row["recourse"] = result
                    row["recourse_status"] = result["status"]
                    if result["status"] == "optimal":
                        assert sum(v for k,v in result.items() if k.startswith("delta")) == row["z_Q"]-row["z_P"]
                    continue
                records = row["methods"].setdefault(mode, {})
                records[method] = result
                if plan is not None:
                    private_plans[spec] = plan
                if len(records) != len(METHODS):
                    continue
                if mode == "min_cost":
                    phys = row["physical_min_cost"] = objective_summary(row)
                    hub = row["hub_min_cost"] = objective_summary(row, True)
                    p = row["z_P"] = phys["best_feasible_incumbent"] if phys["certified_gap"] == 0 else None
                    q = row["z_Q"] = records["Hub-Opt"].get("optimal_value")
                    exact = proven(records)
                    assert exact is None or exact == p
                    if q is not None:
                        assert hub["certified_gap"] == 0
                    row["budget_source"] = "half_exact_zP" if p is not None else "half_incumbent"
                    row["budget"] = max(1, round(phys["best_feasible_incumbent"]/2))
                    if p is not None and q is not None:
                        assert q >= p > 0
                        row["price"] = q/p
                        todo.append((spec, "min_cost", "Recourse", None, (private_plans[spec], p)))
                    private_plans.pop(spec, None)
                    schedule(spec, "max_cov", row["budget"])
                else:
                    p = row["Phi_P"] = proven(records)
                    row["Phi_Q"] = records["Hub-Opt"].get("optimal_value")
                    observed = records["Hub-Opt"].get("physical_coverage")
                    row["physical_hub_plan_loss"] = p-observed if p is not None and observed is not None else None
                print(f"{completed} method runs; {spec} {mode}: B={row['budget']} {row['budget_source']}", flush=True)
            save_report(out, dict(payload, status="running", completed_method_runs=completed, rows=list(rows.values())))
    assert all(len(r["methods"]["max_cov"]) == len(METHODS) for r in rows.values())
    save_report(out, dict(payload, status="finished", completed_method_runs=completed, rows=list(rows.values())))
    from full_city_report import render
    render(out)


if __name__ == "__main__":
    main()
