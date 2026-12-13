"""Reconstruct the post hoc contrasts in the article from frozen records.

Run from anywhere. --json writes the disaggregated comparisons to stdout.
Only selected plans in the supplied experiments are compared, never a search
over all ties. No solver is invoked. Python 3.9+.
"""
from collections import Counter
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def rows(prefix):
    path, = (ROOT / "results").glob("*/" + prefix + "_v4.json")
    return json.loads(path.read_text(encoding="utf-8"))["rows"]


def key(x):
    return (x["graphml_sha256"], x["od_sha256"], x["costs_sha256"], x["spec"]["radius"])


def index(seq, k):
    seq=list(seq)
    result = {k(r): r for r in seq}
    assert len(result) == len(seq)
    return result


def cost_and_budget():
    main = index(rows("exp1_mincost"), key)
    def instance(x):
        return key(x), x["budget"]["ratio"], x["budget"]["value"]
    matched = [index(rows("exp2_maxcov_" + w), instance) for w in ("equal","gravity")]
    assert matched[0].keys() == matched[1].keys()
    out = []
    for spec in sorted(matched[0]):
        a = main[spec[0]]
        cases = [d[spec] for d in matched]
        assert a["jointly_certified"] and cases[0]["budget"] == cases[1]["budget"]
        assert cases[0]["spec"] == cases[1]["spec"]
        p, q = (a["runs"][m]["objective"] for m in ("PACE-Opt","Hub-Opt"))
        assert p <= q
        r = dict(city=a["spec"]["city"], workload=a["spec"]["regime"],
                 price=a["spec"]["cost"], seed=a["spec"]["seed"], ids=spec[0],
                 fraction=spec[1], budget=spec[2], physical=p, hub=q)
        for w, x in zip(("equal","gravity"), cases):
            assert x["jointly_certified"] and x["budget"]["z_P_ref"] == p
            u = x["runs"]["Hub-Opt"]
            g, v, h = u["objective"], u["physical_replay"]["coverage"], x["runs"]["PACE-Opt"]["objective"]
            assert g <= v <= h and h-v == x["coverage_loss"]
            r[w] = dict(model=g, replay=v, optimum=h, loss=h-v,
                        plan=u["physical_replay"]["plan_sha256"],
                        physical_plan=x["runs"]["PACE-Opt"]["physical_replay"]["plan_sha256"])
            assert all(isinstance(r[w][field], str) and len(r[w][field]) == 64
                       for field in ("plan", "physical_plan"))
        out.append(r)
    return out


def cross_map():
    out = []
    for x in rows("reliability_matrix"):
        lo, hi = x["cost_bounds"]["P_site"]
        if lo is None or lo != hi:
            continue
        original, replay = x["P_site"]["replay"], x["P_site_plan_on_Q"]
        assert x["P_site"]["status"] in ("optimal","certified_by_replay")
        assert x["P_site"]["objective"] == lo == original["cost"]
        assert original["site_leaks"] == 0
        for k in ("plan_sha256","selected_count","queries","cost"):
            assert original[k] == replay[k]
        qlo, qhi = x["cost_bounds"]["Q_site"]
        out.append(dict(city=x["city"],workload=x["regime"],radius=x["radius"],target=x["target"],
                        plan=original["plan_sha256"],pairs=x["queries"],physical=lo,
                        hub=qlo if qlo == qhi else None, violations=replay["site_leaks"]))
    return out


def tied_plans():
    operators = {"absorb":("cluster-absorb",20),"edge":("edge-drop",20),"snap":("snap-nearest",0)}
    spatial = index(rows("spatial_matrix"),lambda r: (r["baseline"]["cohort_sha256"],
                    r["baseline"]["costs_sha256"],r["representation"],r["R"]))
    out = []
    for y in rows("detour_matrix"):
        code=y["representation"]
        if y["theta"]!="inf" or code not in operators:
            continue
        x=spatial[(y["OD_sha256"],y["costs_sha256"],*operators[code])]
        assert x["city"]==y["city"] and x["r"]==y["radius_m"] and x["queries"]==y["queries"]
        assert x["selected_plan_optimality_certified"] and y["solve"]["status"]=="optimal"
        assert x["model_optimum"]==x["solve"]["raw_cost"]==y["solve"]["objective"]
        for r in (x,y):
            assert r["repair"]["status"]=="optimal"
        assert x["net_cost"]-x["model_optimum"]==x["minimum_repair"]
        assert y["net_cost"]-x["model_optimum"]==y["repair"]["objective"]
        record = dict(city=x["city"],workload=x["regime"],operator=code,query=y["OD_sha256"],
                      price=x["model_optimum"],physical=x["baseline"]["zP"],pairs=x["queries"],
                      plans=[r["plan_sha256"] for r in (x,y)],misses=[r["physical_leaks"] for r in (x,y)],
                      final=[r["net_cost"] for r in (x,y)])
        out.append(record)
    return out


def rounded_routes():
    file=ROOT/"results"/"suite4_detour"/"rounding"/"replay.json"
    source=json.loads(file.read_text(encoding="utf-8"))
    records=index((r for r in rows("detour_matrix") if r["theta"]!="inf"
                  and r["representation"]=="snap"),lambda x:(x["city"],x["workload"].split("-")[0],x["theta"]))
    out=[]
    for c in source["cases"]:
        case=(c["city"],c["regime"],c["theta"])
        r=records.pop(case)
        assert c["plan_sha256"]==r["plan_sha256"] and c["repair_sha256"]==r["repair_sha256"]
        assert c["price"]==c["lower_bound"]==r["solve"]["objective"]
        for x in c["od"]:
            L=x["cap_mm"]
            assert L==r["limits_mm"][x["od_index"]]
            assert all(x[k] is None or x[k]>L for k in ("whole_mm","split_mm","repaired_mm"))
            out.append(dict(case=case,pair=x["od_index"],blocked=x["origin_blocked"] or x["destination_blocked"],
                            missed=x["physical_mm"] is not None and x["physical_mm"]<=L))
    assert not records and len(out)==source["full"]["checks"]
    return out


def same_map():
    out=[]
    for x in rows("reliability_matrix"):
        lo,hi=x["cost_bounds"]["P_port"]
        if lo is None or lo!=hi:
            continue
        a=x["P_port"]
        assert a["status"]=="optimal" and a["objective"]==lo
        r=a["replay"]
        assert r["cost"]==lo and r["port_leaks"]==0 and r["queries"]==x["queries"]
        out.append(dict(city=x["city"],workload=x["regime"],radius=x["radius"],target=x["target"],
                        plan=r["plan_sha256"],pairs=x["queries"],violations=r["site_leaks"]))
    return out


def subset_costs():
    out=[]
    for r in rows("exp1_mincost"):
        p,q=(r["runs"][k]["objective"] for k in ("PACE-Opt","Hub-Opt"))
        rc=r["recourse"]
        g,v=(rc[k] for k in ("greedy_replay","subset_replay"))
        assert r["jointly_certified"] and rc["status"]=="optimal"
        assert g["covered"]==v["covered"]==g["queries"]==v["queries"]
        assert q>=g["cost"]>=v["cost"]>=p and v["cost"]==rc["v_P"]
        out.append(dict(case=r["spec"],physical=p,hub=q,greedy=g["cost"],subset=v["cost"],
                        changed=g["plan_sha256"]!=v["plan_sha256"]))
    return out


def compare_uncapped():
    """Pair the two independent-reading solves at each target and city."""
    left = index((r for r in rows("reliability_matrix") if r["radius"] == 20 and r["regime"] == "Esc"),
                 lambda x: (x["city"], x["target"]))
    right = index((r for r in rows("detour_reliability") if r["theta"] == "inf"),
                  lambda x: (x["city"], x["representation"]))
    assert left.keys() == right.keys() and len(left) == 10
    out = []
    for city, target in sorted(left):
        a, b = left[city, target], right[city, target]
        assert b["radius_m"] == 20 and b["workload"] == "Esc-Unit"
        assert set(a["input"]) == {"graphml_sha256", "OD_sha256", "costs_sha256", "score_sha256"}
        # S3 saves the recognition weights for both targets. In S4 the
        # count optimisation uses unit weights, just like its unit costs.
        assert all(a["input"][k] == b[k] for k in ("graphml_sha256","OD_sha256","costs_sha256"))
        assert a["input"]["score_sha256"] == b["probability_weights_sha256"]
        assert target in ("k2", "p95")
        assert b["score_sha256"] == (b["costs_sha256"] if target=="k2" else b["probability_weights_sha256"])
        x, y = a["P_port"], b["solve"]
        assert a["queries"] == b["queries"] == 25
        assert x["status"] == y["status"] == "optimal"
        assert x["objective"] == y["objective"] == x["replay"]["cost"]
        p, q = x["replay"], b["audit"]
        assert p["port_leaks"] == q["port_leaks"] == 0
        out.append(dict(city=city, target=target, objective=x["objective"], inputs=a["input"],
                        plans=[p["plan_sha256"], b["plan_sha256"]],
                        violations=[p["site_leaks"], q["site_leaks"]],
                        shared_miss=[p["worst_escape"]["site"], q["site_worst_escape"]]))
    return out


def detour_passes():
    records = rows("detour_matrix")
    assert len(records) == 250 and all(x["solve"]["status"] == "optimal" for x in records)
    out = []
    for x in records:
        if not x.get("first_pass"):
            continue
        assert x["first_pass"]["status"] == "time_limit"
        out.append(dict(city=x["city"], workload=x["workload"], map=x["representation"],
                        theta=x["theta"], price=x["solve"]["objective"],
                        method=x["solve"].get("engine") or x["solve"]["certificate"]))
    return out


def comparisons():
    return dict(budgets=cost_and_budget(), shared=cross_map(), ties=tied_plans(),
                rounded=rounded_routes(), dependence=same_map(), subsets=subset_costs(),
                uncapped=compare_uncapped(), additional=detour_passes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json",action="store_true")
    args = parser.parse_args()
    d=comparisons()
    if args.json:
        print(json.dumps(d,indent=2))
        return
    for w in ("equal","gravity"):
        print(w, "model, replay, optimum sums", [sum(x[w][k] for x in d["budgets"])
                                                  for k in ("model","replay","optimum")])
    for label, field in (("physical", "physical_plan"), ("hub", "plan")):
        changed = sum(r["equal"][field] != r["gravity"][field] for r in d["budgets"])
        print(label, "different lists under equal and gravity weights", changed, "of", len(d["budgets"]))
    for same in (True,False):
        group=[r for r in d["budgets"] if r["fraction"]==.5 and (r["hub"]==r["physical"])==same]
        print("half budget, same full price",same,len(group),
              Counter((r["equal"]["loss"]>0,r["gravity"]["loss"]>0) for r in group))
    print("physical misses by blocked terminal and miss",Counter((x["blocked"],x["missed"]) for x in d["rounded"]))
    print("I(P) to II(P) plans, positive, violations, pairs",len(d["dependence"]),
          sum(x["violations"]>0 for x in d["dependence"]),sum(x["violations"] for x in d["dependence"]),
          sum(x["pairs"] for x in d["dependence"]))
    print("deletion saves, premium remains",Counter((x["hub"]>x["subset"],x["subset"]>x["physical"]) for x in d["subsets"]))
    print("greedy versus optimal subset: different prices, lists",sum(r["greedy"]!=r["subset"] for r in d["subsets"]),
          sum(r["changed"] for r in d["subsets"]))
    print("uncapped Esc, change of list and change of shared-outcome failure count",
          Counter((r["plans"][0]!=r["plans"][1], r["violations"][0]!=r["violations"][1])
                  for r in d["uncapped"]))
    for r in d["uncapped"]:
        if r["violations"][0] != r["violations"][1]:
            print(r["city"],r["target"],r["violations"])
    print("additional solves or transfers after the initial detour runs",len(d["additional"]),
          Counter((r["theta"], r["method"]) for r in d["additional"]))
    changes = Counter(tuple(r[k][0]!=r[k][1] for k in ("plans","misses","final")) for r in d["ties"])
    print("different lists, miss counts, final costs",changes)
    for target in sorted({x["target"] for x in d["shared"]}):
        a=[r for r in d["shared"] if r["target"]==target]
        print(target, "plans, positive, violations, pairs",len(a),sum(r["violations"]>0 for r in a),
              sum(r["violations"] for r in a),sum(r["pairs"] for r in a))
    both = [x for x in d["shared"] if x["hub"] is not None]
    print("same shared-outcome price, comparable pairs",sum(x["hub"]==x["physical"] for x in both),len(both))


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    main()
