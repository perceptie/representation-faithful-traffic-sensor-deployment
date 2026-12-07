"""Independent budget certificates for synthetic rows lacking a certified half-cost budget."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import sys

from pilot_full_cities import FORK,bounded
from production_matrix import Case,COMPACT
from production_cases import STATE,case_inputs,solve,execute_method
from production_evidence import anonymous_sets,digest,replay
from pace_opt.provenance import save_report


def half(cost):
    return max(1,round(.5*cost))


def check_row(row):
    c=Case(**row["spec"])
    directory=STATE/"synthetic_budget_checks"
    directory.mkdir(exist_ok=True)
    file=directory/(c.key+".json")
    fingerprint=digest([row["fingerprint"],row["min_reference"],row["budget"],row["query_hashes"],row["costs_sha256"]])
    if file.exists():
        result=json.loads(file.read_text())
        if result["input_sha256"]!=fingerprint:
            raise ValueError("A budget-check checkpoint has different inputs")
        if result["complete"]:
            return result
    else:
        result=dict(case_id=c.key,input_sha256=fingerprint,original_budget=row["budget"]["value"],
                    complete=False,min_cost_runs={},corrected_max_cov={})
    g,h,qs,qmax,costs,_=case_inputs(c)
    if (digest(qs)!=row["query_hashes"]["min_cost"] or digest(qmax)!=row["query_hashes"]["max_cov"] or
            digest(costs)!=row["costs_sha256"]):
        raise ValueError("Synthetic budget check rebuilt a different workload")
    lb,ub=row["budget"]["reference_interval"]
    for method in (COMPACT,"Naive-Benders"):
        if half(lb)==half(ub):
            break
        runs=result["min_cost_runs"]
        if method not in runs:
            runs[method],_=solve(c,method,g,h,qs,costs,"min_cost",None)
            save_report(file,result)
        v=runs[method]
        if v.get("bound") is not None:
            lb=max(lb,v["bound"])
        if v.get("replay_valid"):
            ub=min(ub,v["objective"])
        if lb>ub:
            raise ValueError("Conflicting independent synthetic cost certificates")
    result["cost_interval"]=[lb,ub]
    result["half_budget_interval"]=[half(lb),half(ub)]
    b=half(ub) if half(lb)==half(ub) else None
    result["prescribed_budget"]=b
    result["z_P"]=ub if ub==lb else None
    if b is None:
        result["status"]="incumbent_budget_sensitivity"
    elif b==row["budget"]["value"]:
        result["status"]="original_budget_certified"
        result["max_reference"]=row["max_reference"]
    else:
        result["status"]="rerun_at_certified_budget"
        for name in ("PACE-Opt","Hub-Opt"):
            if name not in result["corrected_max_cov"]:
                result["corrected_max_cov"][name],_=solve(c,name,g,h,qmax,costs,"max_cov",b)
                save_report(file,result)
        phys,hub=(result["corrected_max_cov"][name] for name in ("PACE-Opt","Hub-Opt"))
        p=phys.get("optimal_value")
        q=hub.get("optimal_value")
        obs=hub.get("physical_replay",{}).get("coverage")
        result["max_reference"]=dict(Phi_P=p,Phi_Q=q,hub_physical_coverage=obs,
                                     real_coverage_loss=p-obs if p is not None and q is not None else None)
    if lb==ub and row["min_reference"]["z_Q"] is not None and row["recourse"]["status"]!="optimal":
        q=row["min_reference"]["z_Q"]
        rr,plan=solve(c,"Hub-Opt",g,h,qs,costs,"min_cost",None)
        result["recovered_hub"]=rr
        result["hub_witness_matches_original"]=(rr.get("replay",{}).get("plan_sha256")==
                                                row["runs"]["min_cost"]["Hub-Opt"]["replay"]["plan_sha256"])
        if rr.get("objective")==q and rr.get("replay_valid"):
            rec,_=bounded("Recourse",g,h,qs,costs,"min_cost",None,c.limit,(plan,ub),runner=execute_method)
            if rec["status"]=="optimal":
                a={k:set(rec[k]) for k in ("N_P","N_Q","E")}
                result["recourse"]=dict(status="optimal",v_P=rec["v_P"],**anonymous_sets(a),
                    **{k:v for k,v in rec.items() if k.startswith("delta_")},
                    hub_greedy_prune_cost=q-rec["delta_greedy"],
                    subset_replay=replay(g,qs,costs,rec["S_subset"]),greedy_replay=replay(g,qs,costs,rec["S_greedy"]))
                r=result["recourse"]
                if (q-ub!=sum(r[k] for k in ("delta_subst","delta_synergy","delta_greedy")) or
                    r["subset_replay"]["cost"]!=r["v_P"] or r["greedy_replay"]["cost"]!=r["hub_greedy_prune_cost"] or
                    any(r[k]["covered"]!=len(qs) for k in ("subset_replay","greedy_replay"))):
                    raise ValueError("Invalid recourse for a newly certified synthetic cost")
            else:
                result["recourse"]=dict(status=rec["status"])
    result["complete"]=True
    save_report(file,result)
    return result


def resolve(report):
    from run_production_suite import precheck
    rows=[r for r in report["rows"] if r["spec"]["part"]=="5b_phase" and not r["budget"]["prescribed_budget_certified"]]
    if not rows:
        return []
    parser=argparse.ArgumentParser(add_help=False)
    parser.add_argument("--workers",type=int,default=1)
    args,_=parser.parse_known_args(sys.argv[1:])
    requested=min(4,max(1,args.workers))
    result=[]
    while rows:
        cap=precheck("exp6_budget",requested)
        batch,rows=rows[:cap],rows[cap:]
        with ProcessPoolExecutor(max_workers=cap,mp_context=FORK) as pool:
            result.extend(pool.map(check_row,batch))
    return result

