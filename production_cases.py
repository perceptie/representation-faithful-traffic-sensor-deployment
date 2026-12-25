"""Case execution and atomic, method-granular checkpoints."""
from dataclasses import asdict
import hashlib
import json
import secrets
from time import monotonic

from pace_opt.abstract_graph import envelope, generate_synthetic_grid, hub_graph
from pace_opt.pp_kernel import private_checks
from pace_opt.provenance import save_report
from pace_opt.solvers import solve_pace_cut, solve_recourse
from pace_opt.workloads import costs_for, sample_grid
from pilot_full_cities import ROOT, HEURISTICS, bounded, inputs, _run_method
from production_evidence import anonymous_sets, digest, figure_candidate, replay
from production_matrix import COMPACT

STATE = ROOT / "results/.production-checkpoints"
OUT = ROOT / "results/production"

def witness_file(path):
    temporary = path.parent / ".witnesses"
    temporary.mkdir(mode=0o700, exist_ok=True)
    return temporary / path.name


def retain_witness(file, method, plan):
    # Temporary, per-case, account-private lookup for the dependent recourse solve.
    # Only non-geographic role membership is written to the production documents.
    state = json.loads(file.read_text()) if file.exists() else {"key": secrets.token_hex(32), "methods": {}}
    key = bytes.fromhex(state["key"])
    state["methods"][method] = [hashlib.blake2b(a.to_bytes(8,"big"),key=key,digest_size=16).hexdigest() for a in plan]
    save_report(file,state)


def restored_witness(file, method, count, expected):
    if not file.exists():
        return None
    state=json.loads(file.read_text())
    if method not in state["methods"]:
        return None
    key=bytes.fromhex(state["key"])
    tags=set(state["methods"][method])
    plan=[a for a in range(count)
          if hashlib.blake2b(a.to_bytes(8,"big"),key=key,digest_size=16).hexdigest() in tags]
    if digest(plan)!=expected:
        return None
    return plan


def variant(name):
    level = int(name[1])
    return dict(use_kernel=level>=1, use_lazy_cols=level>=1, use_minhit_01bfs=level>=2,
                use_disjoint_bundling=level>=2, max_bundle=3, use_warmstart=level>=2,
                use_cut_lifting=level>=3, use_root_lp=level>=4)


def execute_method(method, g, h, qs, costs, mode, budget, limit, callback, recourse):
    if method.startswith("V"):
        return solve_pace_cut(g, qs, costs, mode, budget, time_limit=limit, threads=1,
                              on_progress=callback, **variant(method))
    if method == "Recourse":
        hub, z_p = recourse
        try:
            return dict(status="optimal", **solve_recourse(g, h, qs, costs, hub, z_p,
                        collect_certificates=False, time_limit=limit, threads=1))
        except RuntimeError as e:
            if str(e) == "Physical subset optimum uncertified":
                return dict(status="time_limit")
            raise
    return _run_method(method, g, h, qs, costs, mode, budget, limit, callback, recourse)


def case_inputs(c):
    if not c.grid_n:
        return inputs((c.city, c.radius, "multiport_archive" if c.sparse else "full_road",
                       c.regime, c.cost, c.fixed), c.seed, c.queries)
    g = generate_synthetic_grid(c.grid_n, c.avg_ports, 1.0, c.seed)
    h = hub_graph(g)
    qs = sample_grid(g, c.regime, c.queries, c.seed)
    costs = costs_for(g, c.cost, c.seed)
    return g,h,qs,qs,costs,dict(sites=len(costs), ports=sum(map(len,g.site_ports)),
        nodes=g.nroad, P_vertices=len(g.adj), P_arcs=g.arcs, all_site_cost=sum(costs), site_density=1.0)


def structure(g, qs):
    counts = list(map(len,g.site_ports))
    glob = private_checks(g)
    cache = {}
    totals = dict(local_present=0, local_safe=0, local_multiport_present=0, local_multiport_safe=0,
                  local_globally_multiport_present=0, local_globally_multiport_safe=0)
    for s,t,_ in qs:
        domain = frozenset(envelope(g,s,t))
        if domain not in cache:
            local = private_checks(g, domain)
            multi = [a for a in local if sum(p in domain for p in g.site_ports[a]) >= 2]
            original_multi = [a for a in local if counts[a] >= 2]
            cache[domain] = (len(local),sum(local.values()), len(multi),sum(local[a] for a in multi),
                             len(original_multi),sum(local[a] for a in original_multi))
        for name,val in zip(totals, cache[domain]):
            totals[name] += val
    return dict(total_sites=len(counts), multiport=sum(x>=2 for x in counts),
                mean_ports=sum(counts)/len(counts), max_ports=max(counts), global_safe_all=sum(glob.values()),
                global_safe_multiport=sum(v for a,v in glob.items() if counts[a]>=2), **totals)


def solve(c, method, g, h, qs, costs, mode, budget):
    if method in HEURISTICS:
        start = monotonic()
        r = HEURISTICS[method](g,qs,costs,mode,budget)
        wall = monotonic()-start
        plan = r.pop("selected_plan")
        val = (r["cost"] if r["feasible"] else None) if mode=="min_cost" else r["coverage"]
        result = dict(status="heuristic", objective=val, optimal_value=None, wall_s=wall)
    else:
        result, plan = bounded(method,g,h,qs,costs,mode,budget,c.limit,runner=execute_method)
        if result["status"] not in ("optimal","time_limit","infeasible"):
            raise RuntimeError(f"{c.key} {method} {result}")
        for name in ("compression_stats","cut_sites","cut_domain"):
            result.pop(name,None)
        metrics = result.pop("bottleneck")
        result["total_time"] = result["wall_s"]
        result["active_sites"] = metrics["active_sites"]
        result["gap"] = result.get("certified_gap")
        result["phase_at_exit"] = metrics["phase_at_exit"]
        result["phase_seconds"] = metrics["phase_seconds"]
        for k in ("kernel_time","master_time","sep_time","iterations","total_cuts"):
            result[k] = result.get(k,metrics[k])
        result["lp_time"] = max(result.get("lp_time",0),metrics["phase_seconds"].get("root_lp",0))
        result["lp_rounds"] = result.get("lp_rounds",0)
        result["master_cols"] = result.get("master_cols")
        if result["master_cols"] is None and method != COMPACT and metrics["master_vars"] is not None and mode=="min_cost":
            result["master_cols"] = metrics["master_vars"]
    if plan is not None:
        evidence = replay(h if method=="Hub-Opt" else g, qs, costs, plan)
        result["replay"] = evidence
        valid = (evidence["coverage"]==result["objective"] and evidence["cost"]<=budget if mode=="max_cov"
                 else evidence["covered"]==len(qs) and evidence["cost"]==result["objective"])
        result["replay_valid"] = valid
        if not valid:
            raise ValueError(f"{c.key} {method} {mode}: replay mismatch {evidence} {result['objective']}")
        if method=="Hub-Opt":
            result["physical_replay"]=replay(g,qs,costs,plan)
            if result["physical_replay"]["coverage"] < evidence["coverage"]:
                raise ValueError("Physical coverage lower than hub coverage for the same plan")
    if result["status"]=="optimal" and (plan is None or result.get("certified_gap") != 0):
        raise ValueError("Optimum lacks a replayable zero-gap certificate")
    return result,plan


def min_reference(row):
    records=row["runs"]["min_cost"]
    upper={"all_sites":row["topology"]["all_site_cost"]}
    lower=[0]
    for name,r in records.items():
        if r.get("replay_valid") and r.get("objective") is not None:
            upper[name]=r["objective"]
        if name!="Hub-Opt" and r.get("bound") is not None:
            lower.append(r["bound"])
    lb,ub=max(lower),min(upper.values())
    hub=records.get("Hub-Opt",{})
    return dict(physical_lower_bound=lb, best_physical_feasible=ub,
                best_sources=sorted(k for k,v in upper.items() if v==ub),
                z_P=ub if lb==ub else None,
                z_Q=hub.get("optimal_value") if hub.get("status")=="optimal" else None)


def budget_for(c, row, external):
    if c.fixed:
        return dict(value=c.fixed,source="fixed",prescribed_budget_certified=True)
    refs=[r for r in (row.get("min_reference"),external) if r]
    if not refs:
        raise ValueError(f"{c.key}: stage requires a completed Exp 1 cost reference")
    lb=max(r["physical_lower_bound"] for r in refs)
    ub=min(r["best_physical_feasible"] for r in refs)
    if lb>ub:
        raise ValueError("Conflicting physical bounds")
    b=max(1,round(c.ratio*ub))
    same=b==max(1,round(c.ratio*lb))
    return dict(value=b,source="certified_z_P" if lb==ub else "verified_incumbent",
                z_P_ref=ub,reference_interval=[lb,ub],ratio=c.ratio,prescribed_budget_certified=same)


def run_case(stage, c, ref, fingerprint, allowed):
    path=STATE/stage/(c.key+".json")
    row=json.loads(path.read_text()) if path.exists() else dict(spec=asdict(c),case_id=c.key,
                fingerprint=fingerprint,runs={},complete=False)
    if row["fingerprint"] not in allowed:
        raise RuntimeError("Checkpoint provenance differs")
    if row["complete"]:
        return
    if row["fingerprint"]!=fingerprint:
        row["resumed_under"]=fingerprint
    g,h,qs,qmax,costs,info=case_inputs(c)
    row.update(topology=info, costs_sha256=digest(costs),
               query_hashes=dict(min_cost=digest(qs),max_cov=digest(qmax)))
    if c.structural:
        row["structure"]=structure(g,qs)
    plans={}
    private=witness_file(path) if c.recourse else None
    for mode in c.modes:
        queries=qs if mode=="min_cost" else qmax
        records=row["runs"].setdefault(mode,{})
        b=None
        if mode=="max_cov":
            row["budget"]=budget_for(c,row,ref)
            b=row["budget"]["value"]
        for method in c.methods:
            if method in records:
                continue
            r,plan=solve(c,method,g,h,queries,costs,mode,b)
            records[method]=r
            if mode=="min_cost" and plan is not None:
                plans[method]=plan
                if private and r.get("replay_valid"):
                    retain_witness(private,method,plan)
            save_report(path,row)
        if mode=="min_cost":
            row["min_reference"]=min_reference(row)
            reference=row["min_reference"]
            if reference["physical_lower_bound"]>reference["best_physical_feasible"]:
                raise ValueError("Conflicting optimality certificates")
            if c.recourse and "recourse" not in row:
                p,q=reference["z_P"],reference["z_Q"]
                if p is None or q is None:
                    row["recourse"]=dict(status="missing_joint_certificate")
                else:
                    winner=next((m for m in c.methods if m in reference["best_sources"]),"all_sites")
                    for m in {winner,"Hub-Opt"}-plans.keys():
                        if m=="all_sites":
                            plans[m]=list(range(len(costs)))
                        else:
                            original=records[m]["replay"]["plan_sha256"]
                            plans[m]=restored_witness(private,m,len(costs),original)
                            if plans[m] is None:
                                target=h if m=="Hub-Opt" else g
                                target_value=q if m=="Hub-Opt" else p
                                for backend in ("PACE-Opt","Naive-Benders"):
                                    rr,candidate=solve(c,backend,target,target,qs,costs,mode,b)
                                    if rr.get("objective")==target_value and rr.get("replay_valid"):
                                        plans[m]=candidate
                                        retain_witness(private,m,candidate)
                                        row.setdefault("witness_recovery",{})[m]=dict(
                                            backend=backend,original_sha256=original,
                                            recovered_sha256=rr["replay"]["plan_sha256"],
                                            matches_original=(original==rr["replay"]["plan_sha256"]))
                                        break
                    if plans["Hub-Opt"] is None:
                        raise RuntimeError("Certified hub witness could not be recovered from this older checkpoint")
                    rec,_=bounded("Recourse",g,h,qs,costs,mode,b,c.limit,
                                  (plans["Hub-Opt"],p),runner=execute_method)
                    if rec["status"]=="optimal":
                        sets={name:set(rec[name]) for name in ("N_P","N_Q","E")}
                        row["recourse"]=dict(status="optimal",v_P=rec["v_P"],wall_s=rec["wall_s"],
                            hub_greedy_prune_cost=q-rec["delta_greedy"],
                            **{k:v for k,v in rec.items() if k.startswith("delta_")},
                            **anonymous_sets(sets))
                        for source,name in (("S_greedy","greedy_replay"),("S_subset","subset_replay")):
                            evidence=replay(g,qs,costs,rec[source])
                            expected=q-rec["delta_greedy"] if source=="S_greedy" else rec["v_P"]
                            if evidence["cost"]!=expected or evidence["covered"]!=len(qs):
                                raise AssertionError("Invalid recourse replay")
                            row["recourse"][name]=evidence
                        if sum(v for k,v in rec.items() if k.startswith("delta_")) != q-p:
                            raise AssertionError("Invalid recourse decomposition")
                        if plans[winner] is not None:
                            figure_candidate(ROOT,STATE,c,row,g,h,qs,costs,
                                             dict(physical=plans[winner],hub=plans["Hub-Opt"]),sets)
                    else:
                        row["recourse"]=dict(status=rec["status"],wall_s=rec["wall_s"])
            save_report(path,row)
        else:
            optima={r["optimal_value"] for m,r in records.items() if m!="Hub-Opt" and r["status"]=="optimal"}
            hub=records.get("Hub-Opt",{})
            p=next(iter(optima)) if len(optima)==1 else None
            q=hub.get("optimal_value")
            observed=hub.get("physical_replay",{}).get("coverage")
            row["max_reference"]=dict(Phi_P=p,Phi_Q=q,hub_physical_coverage=observed,
                real_coverage_loss=p-observed if p is not None and q is not None else None)
    row["complete"]=True
    save_report(path,row)
    if private:
        private.unlink(missing_ok=True)

