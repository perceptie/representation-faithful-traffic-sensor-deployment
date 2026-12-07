"""Production runner. Graphs, read rates and OD pairs are synthetic benchmark inputs on public topology."""
import argparse
import hashlib
import json
import multiprocessing as mp
import os
import platform
import subprocess
import sys
import time
import traceback
from collections import deque
from datetime import datetime, timezone
from fractions import Fraction
from heapq import heappop, heappush
from pathlib import Path
from time import perf_counter

HERE = Path(__file__).resolve().parent
SEED = 20261130
CAP = 180
PAIR_BARRIER = None
ENV = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS")
for key in ENV:
    os.environ[key] = "1"
os.environ["TMPDIR"] = str(HERE / "scratch")
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

import numpy as np
import pulp
from pilot_full_cities import CITIES, ROOT, inputs
from production_evidence import digest
from pace_opt.abstract_graph import Graph
from engine import CBC, Kernel, site_quotient, solve
from audit import MISS, Replay
from compact import compact

OUT = HERE / "outputs"
ROWS = OUT / "cells"


def write(path, obj):
    temp = path.with_suffix(".part")
    temp.write_text(json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=2) + "\n")
    temp.replace(path)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def keys():
    return [(city, r, regime, target)
            for city in CITIES
            for r, regime in ([(20, "Esc"), (20, "Prox")] +
                              ([(50, "Esc")] if city in ("Amsterdam", "Rotterdam") else []))
            for target in ("k2", "p95")]


def slug(job):
    return "_".join(map(str, job))


def rational_leaks(rep, weights, distinct):
    # For each OD, search only states whose probability still strictly exceeds 1/20.
    factors = [[(rep.multi.get(a, 0) if distinct else 0, MISS[weights[a]]) for a in row]
               for row in rep.owners]
    def fails(pair):
        s, t = pair
        p, bits = Fraction(1), 0
        for bit, factor in factors[s]:
            p *= factor
            bits |= bit
        if p <= Fraction(1, 20):
            return False
        queue, best = [(-p, s, bits)], {(s, bits): p}
        while queue:
            neg, u, bits = heappop(queue)
            p = -neg
            if p != best[u, bits]:
                continue
            if u == t:
                return True
            for v in rep.adj[u]:
                prob, mask = p, bits
                for bit, factor in factors[v]:
                    if not mask & bit:
                        prob *= factor
                        mask |= bit
                if 20 * prob > 1 and prob > best.get((v, mask), 0):
                    best[v, mask] = prob
                    heappush(queue, (-prob, v, mask))
        return False
    return [fails(q) for q in rep.queries]


def audit(g, queries, plan, costs, weights, tau, modes, required=(), probability_weights=None):
    start = perf_counter()
    rep = Replay(g, queries, plan)
    out = {"plan_sha256": digest(sorted(plan)), "selected_count": len(plan),
           "cost": sum(costs[a] for a in plan), "queries": len(queries)}
    for mode in modes:
        distinct = mode == "site"
        failed = [rep.minimum(q, weights, distinct, tau) < tau for q in rep.queries]
        out[mode + "_leaks"] = sum(failed)
        if tau == 9:
            exact = rational_leaks(rep, weights, distinct)
            assert exact == failed, "rational/score OD discrepancies"
            out[mode + "_rational_leaks"] = sum(exact)
    if tau == 9 or probability_weights is not None:
        out["worst_escape"] = rep.worst_probability(weights if probability_weights is None else probability_weights)
    if tau == 9:
        for mode in modes:
            assert (Fraction(out["worst_escape"][mode]) > Fraction(1, 20)) == bool(out[mode + "_leaks"])
    for mode in required:
        assert out[mode + "_leaks"] == 0
    out["wall_s"] = perf_counter() - start
    return out


def instance(city, r, regime):
    cost = "Unit" if regime == "Esc" else "Hetero"
    g, h, sampled, _, costs, info = inputs((city, r, "full_road", regime, cost, None), SEED, 25)
    weights = [(3, 5, 7)[int.from_bytes(hashlib.sha256(f"read:{SEED}:{a}".encode()).digest(),
                                          "big") % 3] for a in range(len(costs))]
    ident = dict(graphml_sha256=info["graphml_sha256"], OD_sha256=digest(sampled),
                 costs_sha256=digest(costs), score_sha256=digest(weights))
    ref = next(row for row in json.loads((HERE / "city_screen.json").read_text())["rows"]
               if (row["city"], row["radius"], row["regime"]) == (city, r, regime))
    assert len(sampled) == 25 and all(ref[k] == v for k, v in ident.items())
    return g, h, [(s, t) for s, t, _ in sampled], costs, weights, ident, ref.get("historic_k1")


def timed(g, queries, c, w, tau, *, mode="port", seeds=()):
    start = perf_counter()
    graph, qs = site_quotient(g, queries) if mode == "hub" else (g, queries)
    kernel = Kernel(graph, qs)
    ready = perf_counter()
    if mode == "compact":
        result, plan = compact(kernel, c, w, tau, start + CAP)
        cuts = ()
    else:
        if mode == "hub":
            seeds = {tuple((a,w[a]) for a,_ in row) for row in seeds}
        result, plan, cuts = solve(kernel, c, w, tau, start + CAP, distinct=mode == "site", seeds=seeds)
    elapsed = perf_counter() - start
    result.update(preprocessing_s=ready - start, total_s=elapsed, cap_s=CAP)
    if plan is not None and elapsed > CAP:
        result.update(status="time_limit", objective=None, late_return_s=elapsed)
        plan = None
    return result, plan, cuts


def transfer(source, replay):
    return dict(status="certified_by_replay", certificate_source=source,
                objective=replay["cost"], replay=replay)


def recourse(g, qs, hub, c, w, tau, zp, zq):
    if zq == zp:
        return dict(status="certified_by_equal_optima", components=[0, 0, 0], greedy=zp, subset=zp)
    # Represent all walks between hub-plan events by reachability through raw zero-cost vertices.
    compressed = Replay(g, qs, hub)
    qs2 = compressed.queries
    members = sorted(hub)
    indices = {a: i for i, a in enumerate(members)}
    groups = [[] for a in members]
    for v, row in enumerate(compressed.owners):
        for a in row:
            groups[indices[a]].append(v)
    reduced = Graph.create(len(compressed.adj),
                           ((u, v) for u, row in enumerate(compressed.adj) for v in row), groups)
    rc, rw = [c[a] for a in members], [w[a] for a in members]
    kept = set(range(len(members)))
    for i in sorted(kept, key=lambda i: (-rc[i], members[i])):
        trial = kept - {i}
        check = Replay(reduced, qs2, trial)
        if all(check.minimum(q, rw, True, tau) >= tau for q in check.queries):
            kept = trial
    greedy = {members[i] for i in kept}
    replay = audit(g, qs, greedy, c, w, tau, ("site",), ("site",))
    vg = replay["cost"]
    out = dict(greedy=vg, greedy_replay=replay, subset=None, components=None)
    if vg == zp:
        v = vg
        out["status"] = "certified_by_global_bound"
    else:
        start = perf_counter()
        kernel = Kernel(reduced, qs2)
        sub, ans, _ = solve(kernel, rc, rw, tau, start + CAP, distinct=True, witness=kept)
        sub["total_s"] = perf_counter() - start
        out.update(status=sub["status"], restricted_solve=sub)
        if ans is None or sub["total_s"] > CAP:
            out["status"] = "time_limit"
            return out
        exact = {members[i] for i in ans}
        out["subset_replay"] = audit(g, qs, exact, c, w, tau, ("site",), ("site",))
        v = out["subset_replay"]["cost"]
    assert zp <= v <= vg <= zq
    out.update(subset=v, components=[zq - vg, vg - v, v - zp])
    return out


def case(job):
    city, r, regime, target, method = job
    file = ROWS / (slug(job) + ".json")
    started = perf_counter()
    g, h, qs, c, w, ident, frozen = instance(city, r, regime)
    read_weights = w
    tau = 9 if target == "p95" else 2
    if tau == 2:
        w = [1] * len(c)
    out = dict(city=city, radius=r, regime=regime, target=target, method=method, input=ident,
               frozen_k1=frozen, queries=len(qs), input_s=perf_counter()-started)
    def stage(name):
        out.update(stage=name, elapsed_s=perf_counter()-started)
        write(file, out)
    stage("P_port")
    paired = r == 20 and regime == "Esc"
    if paired:
        PAIR_BARRIER.wait(timeout=600)
    out["model_I_started_utc"] = utc()
    result, port, seeds = timed(g, qs, c, w, tau, mode="compact" if method == "compact" else "port")
    out["model_I_returned_utc"] = utc()
    if paired:
        PAIR_BARRIER.wait(timeout=600)
    benchmark = dict(result)
    out["P_port"] = result
    site = hub = None
    if port is not None:
        result["replay"] = audit(g, qs, port, c, w, tau, ("port", "site"), ("port",), read_weights)
        assert result["objective"] == result["replay"]["cost"]
        if result["replay"]["site_leaks"] == 0:
            site = port
    if method == "compact":
        stage("finished")
        return
    out["benchmark_model_I"] = benchmark
    stage("P_site")
    if site is not None:
        out["P_site"] = transfer("P_port", result["replay"])
    else:
        result, site, _ = timed(g, qs, c, w, tau, mode="site", seeds=seeds)
        out["P_site"] = result
        if site is not None:
            result["replay"] = audit(g, qs, site, c, w, tau, ("site",), ("site",))
            assert result["objective"] == result["replay"]["cost"]
    stage("Q_site")
    if site is not None:
        cross = audit(h, qs, site, c, w, tau, ("site",))
        if not cross["site_leaks"]:
            hub = site
            out["Q_site"] = transfer("P_site", cross)
        else:
            out["P_site_plan_on_Q"] = cross
    if hub is None:
        result, hub, _ = timed(g, qs, c, w, tau, mode="hub", seeds=seeds)
        out["Q_site"] = result
        if hub is not None:
            result["replay"] = audit(h, qs, hub, c, w, tau, ("site",), ("site",))
            assert result["objective"] == result["replay"]["cost"]
    # A feasible upper bound from a stricter model may close a weaker model's last proved bound.
    if site is None and hub is not None and out["P_site"].get("lower_bound") == out["Q_site"]["objective"]:
        site = hub
        proof = audit(g, qs, site, c, w, tau, ("site",), ("site",))
        out["P_site_direct"] = out["P_site"]
        out["P_site"] = transfer("P_site_master_LB_and_Q_site_UB", proof)
    if port is None and site is not None and out["P_port"].get("lower_bound") == out["P_site"]["objective"]:
        port = site
        proof = audit(g, qs, port, c, w, tau, ("port", "site"), ("port",), read_weights)
        out["P_port"] = transfer("P_port_master_LB_and_P_site_UB", proof)
    if site is not None and port is not None:
        out["model_gap"] = out["P_site"]["objective"] - out["P_port"]["objective"]
        assert out["model_gap"] >= 0
    if site is not None and hub is not None:
        zp, zq = out["P_site"]["objective"], out["Q_site"]["objective"]
        assert zq >= zp > 0
        price = Fraction(zq, zp)
        out["price"] = str(price)
        if frozen:
            old = Fraction(frozen["Q"], frozen["P"])
            out.update(k1_price=str(old), price_change=str(price - old))
        stage("recourse")
        out["recourse"] = recourse(g, qs, hub, c, w, tau, zp, zq)
    stage("finished")


def finite_bundle():
    from finite import check_finite, mechanisms, adjacency
    from edge_checks import checks
    from verification import verify
    from reliability import Problem, Weights
    count = check_finite()
    assert count["graphs"] == 4096 and count["counts"]["separator_checks"] == 786432
    assert count["counts"]["separator_mismatches"] == 0
    assert [(count["envelope"][m+"_safe_OD_checks"], count["envelope"][m+"_merge_failures"])
            for m in ("port", "site")] == [(41280, 192), (41280, 0)]
    witness = mechanisms()
    check = checks()
    vertices = [(), (0,), (0,), (0,), (0,), ()]
    edges = [(0,1), (1,2), (2,3), (3,4), (4,1), (4,5)]
    extra = [(u,v) for i in range(1,5) for u,v in ((i,6),(6,i))]
    def distance(n, arcs, owners, pair):
        g = Problem.build(adjacency(n, arcs), owners)
        return [Weights(g, {0}, (2,)).search(*pair, distinct)[0] for distinct in (False, True)]
    cycle = {"physical": distance(6, edges, vertices, (0,5)),
             "charged_explicit_hub": distance(7, edges+extra, vertices+[(0,)], (0,5)),
             "uncharged_transfer_hub": distance(7, edges+extra, vertices+[()], (0,5)),
             "merged": distance(3, [(0,1),(1,2)], [(),(0,),()], (0,2))}
    assert list(cycle.values()) == [[8,2],[6,2],[4,2],[2,2]]
    p95 = next(x for x in witness["synthetic"] if x["target"] == "p95")
    assert p95["port"]["objective"] == 1 and p95["site"]["objective"] == 5
    chain = Graph.create(6, [(i,i+1) for i in range(5)], [(1,2),(3,),(4,)])
    observed = audit(chain, [(0,5)], {0}, [1,2,4], [5,3,7], 9, ("port","site"), ("port",))
    assert observed["worst_escape"]["port"] == "1/25" and observed["worst_escape"]["site"] == "1/5"
    write(OUT/"finite_reliability_audit.json",
          dict(finite=count, four_port_cycle=cycle, distance_order=["per_port","distinct_site"],
               four_vertex_local_merge=check["merge_witness"],
               three_site_false_reliability=dict(costs=[1,2,4], read_probability=["4/5","13/20","9/10"],
                   site_sequence=["a","a","b","c"], certified_objectives={"port":1,"site":5}, replay=observed),
               integer_encoding_checks=witness["integer_encoding_checks"], engine_validation=verify(),
               supplementary_checks=check))


def work(job):
    try:
        if job == ("finite",):
            finite_bundle()
        else:
            case(job)
    except BaseException:
        write(OUT / ("error_" + slug(job) + ".json"), dict(job=job, traceback=traceback.format_exc()))
        if len(job) == 5 and job[1:3] == (20, "Esc"):
            PAIR_BARRIER.abort()
        raise


def utc():
    return datetime.now(timezone.utc).isoformat()


def main(n):
    global PAIR_BARRIER
    for path in (HERE/"scratch", OUT, ROWS):
        path.mkdir(exist_ok=True)
    # Fingerprint execution inputs and libraries, including the actual verified Linux binary.
    provenance = dict(python=sys.version, executable=sys.executable, platform=platform.platform(),
                      cpu_count=os.cpu_count(), numpy=np.__version__, pulp=pulp.__version__,
                      cbc_path=CBC, cbc_sha256=sha(Path(CBC)),
                      thread_env={key:os.environ[key] for key in ENV}, cbc_threads=1,
                      source_sha256={p.name:sha(p) for p in sorted(HERE.iterdir())
                                     if p.suffix in {".so",".py",".c"} or p.name=="city_screen.json"},
                      dependency_sha256={str(p.relative_to(ROOT)):sha(p) for p in
                         [ROOT/"pilot_full_cities.py", ROOT/"production_evidence.py", ROOT/"data/cities/manifest.json",
                          *sorted((ROOT/"pace_opt").glob("*.py")), *sorted((ROOT/"pace_opt").glob("*.so"))]})
    provenance.update(hostname=platform.node(), gcc=subprocess.check_output(["gcc","-dumpfullversion"],text=True).strip(),
                      build="gcc -O3 -std=c11 -fPIC -shared rel_dijkstra.c -o _rel_dijkstra.so",
                      cbc_version=subprocess.check_output([CBC,"-version","-quit"],text=True).splitlines()[1],
                      root_lp_round_cap=25, root_method="CLP basisIn/basisOut after first root LP",
                      fractional_site_pricing_budget_s=2,
                      baseline_source_sha256={p.name:sha(p) for p in sorted((HERE).glob("*"))
                                              if p.suffix in {".py",".c",".json"}})
    assert "2.10.3" in provenance["cbc_version"]
    write(OUT/"provenance.json", provenance)
    main_jobs = [(*k, "fast") for k in keys()]
    paired_jobs = [(*k,m) for k in keys() if k[1:3] == (20,"Esc") for m in ("fast","compact")]
    todo = deque(paired_jobs + [("finite",)] + [j for j in main_jobs if j[1:3] != (20,"Esc")])
    log = dict(started_utc=utc(), requested=n, dispatch_policy="fixed 20; first wave is all 10 paired Model-I comparisons",
               cap_s=CAP, samples=[], completed=[])
    live = {}
    ctx = mp.get_context("fork")
    PAIR_BARRIER = ctx.Barrier(len(paired_jobs))
    while todo or live:
        for job, proc in list(live.items()):
            if not proc.is_alive():
                proc.join()
                log["completed"].append(dict(job=job, exitcode=proc.exitcode, utc=utc()))
                del live[job]
        avg = os.getloadavg()
        capacity = n
        while len(live)<capacity and todo:
            job = todo.popleft()
            proc = ctx.Process(target=work,args=(job,))
            proc.start()
            live[job] = proc
        log["samples"].append(dict(utc=utc(), load_1m=avg[0],load_5m=avg[1],load_15m=avg[2],
            capacity=capacity, live=list(live), queued=len(todo),
            proc_stat_cpu=Path("/proc/stat").read_text().splitlines()[0],
            mem_available_kib=int(next(x for x in Path("/proc/meminfo").read_text().splitlines()
                                       if x.startswith("MemAvailable:")).split()[1])))
        write(OUT/"host_load.json", log)
        if live or todo:
            if capacity==0:
                time.sleep(15)
            else:
                # Wait for a worker exit or the next load sample, whichever arrives first.
                from multiprocessing.connection import wait
                wait([p.sentinel for p in live.values()],timeout=5)
    log["finished_utc"] = utc()
    write(OUT/"host_load.json", log)
    if any(r["exitcode"] for r in log["completed"]):
        raise SystemExit("One or more jobs failed, see error files")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", required=True, type=int, choices=(20,))
    main(parser.parse_args().workers)

