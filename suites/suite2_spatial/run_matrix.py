"""Aggregate-only reproduction on the frozen five-city benchmark."""
import argparse
from collections import deque
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from datetime import datetime, timezone
import hashlib
import json
import multiprocessing
import os
from pathlib import Path
import platform
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("PACE_BASE") or HERE.parents[1]).resolve()
EXP = ROOT / "shared_modules"
R1 = EXP / "quotient"
R2 = EXP / "spatial"
sys.path.insert(0, str(ROOT))
from shared_modules.spatial import spectrum as sp
from shared_modules.quotient import probe_common as pc
from shared_modules.spatial.fast_master import runner as dominated
from pilot_full_cities import _run_method
from pace_opt.solvers import solve_pace_cut
from pace_opt import native_traversal
import pulp
import networkx as nx

THREADS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS")
CAP = 180
KINDS = [("edge", r) for r in (50, 30, 20, 15)] + [("absorb", r) for r in (20, 50, 30, 15)] + [("nearest", 0), ("both", 0)]
SPECS = [(c, w, k, r) for c in ("Rotterdam", "Utrecht", "Amsterdam", "Manhattan", "Winterswijk")
         for w in ("Prox", "Esc") for k, r in KINDS]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def save(path, record):
    target = path.with_suffix(".part")
    target.write_text(json.dumps(record, sort_keys=True, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    target.replace(path)


def now():
    return datetime.now(timezone.utc).isoformat()


def preflight():
    assert Path.cwd() == HERE and Path(os.environ["TMPDIR"]).resolve().is_relative_to(HERE)
    assert all(os.environ[n] == "1" for n in THREADS) and native_traversal.available
    pinned = read(HERE / "frozen_inputs.json")
    libraries = {"v2": ROOT, "probe1": R1, "round2": R2}
    for group, entries in pinned.items():
        for name, digest in entries.items():
            assert sha(libraries[group] / name) == digest, (group, name)
    versions = read(ROOT / "results/production/exp1_mincost.json")
    fingerprints = {a["fingerprint"]: a["provenance"] for a in (versions, versions["previous_attempt"])}
    cbc_sha = sha(Path(pulp.PULP_CBC_CMD().path))
    differences = {}
    solver_files = set(read(R2 / "json/run.json")["dependencies"])
    for fingerprint in {row["fingerprint"] for row in versions["rows"] if row["spec"]["seed"] == 20261130
                        and row["spec"]["cost"] == "Hetero" and row["spec"]["regime"] in ("Prox","Esc")}:
        v = fingerprints[fingerprint]
        assert v["cbc_sha256"] == cbc_sha
        for name, value in v["files"].items():
            actual = sha(ROOT / name)
            if actual != value:
                assert name not in solver_files and name != "data/cities/manifest.json", (fingerprint, name)
                differences.setdefault(fingerprint, {})[name] = dict(archived=value, current=actual)
    return dict(python=sys.version, python_path=sys.executable, pulp=pulp.__version__, networkx=nx.__version__,
                native=bool(native_traversal.available), cbc_sha256=cbc_sha, thread_env={n:os.environ[n] for n in THREADS},
                cbc_threads=1, frozen_inputs=pinned, source_sha256=sha(Path(__file__)),
                archived_nonruntime_file_differences=differences)


def independent(graph, queries, selected, exempt=False):
    # Forward traversal with a per-OD mask built directly from vertex labels.
    chosen = set(selected)
    disabled = {v for v, labels in enumerate(graph.labels) if not chosen.isdisjoint(labels)}
    misses = []
    for i, (s, t, _) in enumerate(queries):
        excluded = disabled - {s,t} if exempt else disabled
        if s in excluded or t in excluded:
            continue
        seen = {s}
        queue = deque([s])
        while queue and t not in seen:
            for v in graph.adj[queue.popleft()]:
                if v not in seen and v not in excluded:
                    seen.add(v)
                    queue.append(v)
        if t in seen:
            misses.append(i)
    return misses


def plain(method, g, h, qs, costs, mode, budget, limit, callback, recourse):
    return solve_pace_cut(g,qs,costs,time_limit=limit,threads=1,use_kernel=False,use_warmstart=False,
                          use_root_lp=False,use_cut_lifting=True,use_minhit_01bfs=True,
                          use_disjoint_bundling=True,on_progress=callback)


def solve(graph, queries, costs, runner):
    r, plan = sp.bounded("PACE-Opt",graph,graph,queries,costs,"min_cost",None,CAP,runner=runner)
    assert r["status"] in ("optimal","time_limit","infeasible")
    if r["status"] == "optimal":
        assert plan is not None and r["objective"] == r["bound"] == r["optimal_value"]
    return dict(status=r["status"], raw_cost=r.get("objective"), lower_bound=r.get("bound"),
                optimal=r.get("optimal_value"), seconds=r["wall_s"], engine=runner.__name__,
                cap_s=CAP, iterations=r.get("iterations"), cuts=r.get("total_cuts")),plan


def cell(spec):
    city, workload, kind, radius = spec
    physical, sites = pc.physical(city, 20)
    qs,costs,base = pc.settings(city,workload,"Hetero")
    assert base["physical_bounds"] == [base["zP"]]*2 and len(qs)==25
    if kind == "edge":
        net = pc.road(city)
        mapping = pc.clusters(net.nodes,radius)
        coarse, geometry = pc.coarse(net,sites,mapping,kind)
    else:
        coarse,mapping,geometry = sp.mapped_graph(city,kind,radius)
    return solve_cell(spec, physical, qs, costs, base, coarse, mapping, geometry)


def solve_cell(spec, physical, qs, costs, base, coarse, mapping, geometry):
    """Solve and repair one case after the caller verifies its input records."""
    city, workload, kind, radius = spec
    mapped = [(mapping[s],mapping[t],w) for s,t,w in qs]
    if kind == "absorb":
        model,queries = sp.bypass(coarse,mapped)
    elif kind == "edge":
        model,queries = coarse,mapped
    else:
        model,queries = sp.protect_endpoints(coarse,mapped)
    unavoid = pc.leaks(model,queries,range(len(costs)))
    assert unavoid == independent(coarse,mapped,range(len(costs)),kind=="absorb")
    row = dict(city=city,regime=workload,cost="Hetero",r=20,R=radius,kind=kind,baseline=base,queries=25,
               endpoint="exempt" if kind=="absorb" else "inclusive",geometry=geometry,
               shape=[len(coarse.adj),coarse.arcs],same_cluster=sum(s==t for s,t,_ in mapped),
               unavoidable_under_all_sites=len(unavoid))
    if unavoid:
        row["solve"] = dict(status="infeasible",certificate="all-sites residual reachability",
                            optimal=None,raw_cost=None,lower_bound=None,seconds=0,cap_s=CAP)
        return row
    engine = _run_method if kind=="edge" else plain if kind=="absorb" and radius==20 else dominated
    row["solve"], plan = solve(model,queries,costs,engine)
    assert plan is not None
    missed = pc.leaks(physical,qs,plan)
    assert missed == independent(physical,qs,plan)
    inclusive = pc.leaks(coarse,mapped,plan)
    exempt = sp.replay_exempt(coarse,mapped,plan)
    assert inclusive == independent(coarse,mapped,plan) and exempt == independent(coarse,mapped,plan,True)
    assert not (exempt if kind=="absorb" else inclusive)
    if kind=="edge":
        assert not missed and inclusive==exempt
    row.update(physical_leaks=len(missed),inclusive_coarse_uncovered=len(inclusive),
               exempt_coarse_uncovered=len(exempt),endpoint_dependent_false_secure=len(set(missed)&(set(exempt)-set(inclusive))),
               plan_sha256=pc.digest(sorted(plan)))
    if missed:
        mask = sp.blocked_ports(physical,plan)
        residual, ix = sp._remap(physical,domain=[v for v,b in enumerate(mask) if not b])
        rq = [(ix[qs[i][0]],ix[qs[i][1]],qs[i][2]) for i in missed]
        rep, extra = solve(residual,rq,costs,_run_method)
        assert extra is not None
        extra = sorted(set(extra)-set(plan))
        actual = sum(costs[a] for a in extra)
        assert rep["status"]!="optimal" or actual == rep["optimal"]
        rep["raw_cost"]=actual
    else:
        extra = []
        rep = dict(status="optimal",raw_cost=0,lower_bound=0,optimal=0,seconds=0,cap_s=CAP,
                   engine="zero leaks and nonnegative costs")
    union = set(plan).union(extra)
    assert not pc.leaks(physical,qs,union) and not independent(physical,qs,union)
    cost=row["solve"]["raw_cost"]
    lo=max(rep["lower_bound"], base["zP"]-cost)
    hi=min(rep["raw_cost"],base["zP"])
    assert lo <= hi and sum(costs[a] for a in union)==cost+rep["raw_cost"]
    row.update(repair=rep, repair_interval=[lo,hi],net_interval=[cost+lo,cost+hi],
               independent_union_covered=25,union_replay_cost=cost+rep["raw_cost"],repair_sha256=pc.digest(extra),selected_sites=sorted(plan),additional_sites=extra,physical_leak_od_indices=missed,independent_union_leak_od_indices=independent(physical,qs,union))
    return row


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--workers",type=int,required=True,choices=[20])
    args=ap.parse_args()
    meta=preflight()
    load=dict(start_utc=now(),hostname=platform.node(),logical_cpus=os.cpu_count(),cap_s=CAP,requested_workers=args.workers,
              backoff_rule="fixed concurrency; 20 single-thread solver workers",
              samples=[],meta=meta)
    pending=deque(SPECS)
    active={}
    with ProcessPoolExecutor(args.workers,mp_context=multiprocessing.get_context("fork")) as pool:
        while pending or active:
            one,five,fifteen=os.getloadavg()
            target=args.workers
            new=[]
            while pending and len(active)<target:
                spec=pending.popleft()
                destination=HERE/"cells"/("_".join(map(str,spec))+".json")
                if destination.exists():
                    raise FileExistsError(destination)
                active[pool.submit(cell,spec)]=destination
                new.append(destination.stem)
            load["samples"].append(dict(utc=now(),load=[one,five,fifteen],admission_limit=target,
                                        active=len(active),admitted=new))
            save(HERE/"results/host_load.json",load)
            if target==0:
                time.sleep(15)
            if active:
                done,_=wait(active,timeout=5,return_when=FIRST_COMPLETED)
                for f in done:
                    dest=active.pop(f)
                    row=f.result()
                    save(dest,row)
                    print(dest.stem,row["solve"]["status"],row.get("repair",{}).get("status"),flush=True)
    load.update(finish_utc=now(),completed=len(SPECS))
    save(HERE/"results/host_load.json",load)


if __name__=="__main__":
    main()

