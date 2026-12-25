"""Recalculate the descriptive contrasts from the released data using the standard library.
This is an independent join and count. Solver statuses, SHA matches and replay summaries
do not by themselves check any of the path proofs. See the two tree checkers in the release.
"""

import itertools
import json
import statistics
from collections import Counter
from fractions import Fraction
from pathlib import Path

if not __debug__:
    raise RuntimeError("Run without Python optimisation")
data = Path(__file__).resolve().parents[1]
results = {}


def rows(stem):
    (f,) = (data / "results").glob("*/" + stem + "_v4.json")
    return json.loads(f.read_bytes())["rows"]


def inputs(x):
    return (x["graphml_sha256"], x["od_sha256"], x["costs_sha256"], x["spec"]["radius"])


def unique(items, key):
    by = {key(x): x for x in items}
    assert len(by) == len(items)
    return by


full = unique(rows("exp1_mincost"), inputs)
differences, premium = [], []
part = Counter()
for x in full.values():
    p, h = (x["runs"][n] for n in ["PACE-Opt", "Hub-Opt"])
    assert x["jointly_certified"] and h["physical_replay"]["covered"] == x["spec"]["queries"]
    rec = x["recourse"]
    assert rec["status"] == "optimal"
    a, b, c = p["objective"], rec["v_P"], h["objective"]
    assert 0 < a <= b <= c
    assert rec["subset_replay"]["cost"] == rec["greedy_replay"]["cost"] == b
    differences.append((c - a, c - b, b - a))
    premium.append(Fraction(c - a, a))
    part[
        "no premium"
        if a == c
        else "eliminated"
        if a == b
        else "partial"
        if b < c
        else "nothing removed"
    ] += 1
results["full coverage"] = {
    "cases": len(full),
    "outcomes": part,
    "positive": sum(v > 0 for v in premium),
    "requires_other_sites": sum(b > 0 for _, _, b in differences),
    "median_percent": float(100 * statistics.median(premium)),
    "total_saved_remaining": list(map(sum, zip(*differences))),
}


def compare_baselines(items):
    out = Counter()
    for x in items:
        p, h, split = [x["runs"][n] for n in ["PACE-Opt", "Hub-Opt", "Port-Split"]]
        assert split["physical_replay"]["covered"] == x["spec"]["queries"]
        assert split["objective"] == split["physical_replay"]["cost"]
        a, b, c, s = p["objective"], x["recourse"]["v_P"], h["objective"], split["objective"]
        out["cases"] += 1
        out["premium"] += c - a
        out["premium after deletion"] += b - a
        out["pruned better than hub"] += int(s < c)
        out["pruned better than best subset"] += int(s < b)
    return out


results["Port-Split"] = {
    "all": compare_baselines(full.values()),
    "Prox-Hetero": compare_baselines(
        x for x in full.values() if (x["spec"]["regime"], x["spec"]["cost"]) == ("Prox", "Hetero")
    ),
}

# Costs depend on the footprint when the set of sites changes.
# Only hold fixed the trip input and the price rule, including its seed.
series_by_trip = {}
relative_by_trip = {}
for x in rows("exp3_radius"):
    assert x["jointly_certified"]
    spec = x["spec"]
    k = (
        spec["city"],
        spec["regime"],
        spec["cost"],
        spec["seed"],
        x["graphml_sha256"],
        x["od_sha256"],
    )
    v = series_by_trip.setdefault(k, {})
    assert spec["radius"] not in v
    base = x["runs"]["PACE-Opt"]["objective"]
    extra = x["runs"]["Hub-Opt"]["objective"] - base
    assert base > 0 and extra >= 0
    v[spec["radius"]] = extra
    relative_by_trip.setdefault(k, {})[spec["radius"]] = Fraction(extra, base)
rad = sorted(next(iter(series_by_trip.values())))
assert all(sorted(y) == rad for y in series_by_trip.values())
results["radius"] = {
    "matched": len(series_by_trip),
    "positive": {r: sum(y[r] > 0 for y in series_by_trip.values()) for r in rad},
    "absolute declines": [
        {
            "city": k[0],
            "regime": k[1],
            "price": k[2],
            "seed": k[3],
            "premiums": {r: v[r] for r in rad},
        }
        for k, v in series_by_trip.items()
        if any(v[a] > v[b] for a, b in itertools.pairwise(rad))
    ],
}
results["radius"]["relative declines"] = [
    {
        "city": k[0],
        "regime": k[1],
        "price": k[2],
        "seed": k[3],
        "ratios": {r: str(v[r]) for r in rad},
    }
    for k, v in relative_by_trip.items()
    if any(v[a] > v[b] for a, b in itertools.pairwise(rad))
]
results["radius"]["positive to zero"] = sum(
    any(v[a] > 0 and v[b] == 0 for a, b in itertools.pairwise(rad))
    for v in relative_by_trip.values()
)


def key(x):
    return inputs(x), x["budget"]["ratio"], x["budget"]["value"]


cases = [unique(rows("exp2_maxcov_" + w), key) for w in ["equal", "gravity"]]
assert cases[0].keys() == cases[1].keys()
triples, relative = [[], []], []
matched, rotterdam = Counter(), []
for k in sorted(cases[0]):
    aid, level, budget = k
    costs = full[aid]["runs"]
    p, h = [costs[n]["objective"] for n in ["PACE-Opt", "Hub-Opt"]]
    rates = []
    for j, group in enumerate(cases):
        x = group[k]
        assert x["jointly_certified"] and x["budget"]["z_P_ref"] == p
        site, road = [x["runs"][n] for n in ["Hub-Opt", "PACE-Opt"]]
        predicted = site["objective"]
        replay = site["physical_replay"]["coverage"]
        optimum = road["objective"]
        assert site["physical_replay"]["plan_sha256"] == site["hub_replay"]["plan_sha256"]
        assert predicted <= replay <= optimum
        assert optimum - replay == x["coverage_loss"]
        triples[j].append((predicted, replay, optimum))
        rates.append(Fraction(optimum - replay, optimum) if optimum else Fraction())
    relative.append(rates)
    if level == 0.5:
        label = "same price" if h == p else "higher hub price"
        matched[label] += 1
        if any(rates):
            matched[label + ", positive loss"] += 1
    if x["spec"]["city"] == "Rotterdam" and p == h == 3 and budget == 2:
        rotterdam.append(
            {
                "seed": x["spec"]["seed"],
                "regime": x["spec"]["regime"],
                "coverage": [series[-1] for series in triples],
                "same_hub_plan_across_weights": len(
                    {
                        group[k]["runs"]["Hub-Opt"]["physical_replay"]["plan_sha256"]
                        for group in cases
                    }
                )
                == 1,
            }
        )
for name, series in zip(["equal", "gravity"], triples):
    u, v, w = map(sum, zip(*series))
    results[name] = {
        "inputs": len(series),
        "predicted": u,
        "replay": v,
        "optimum": w,
        "reassessment": v - u,
        "reselection": w - v,
        "loss_cases": sum(c > b for _, b, c in series),
    }
results["relative loss under gravity"] = {
    "higher": sum(a < b for a, b in relative),
    "lower": sum(a > b for a, b in relative),
    "both_zero": sum(a == b == 0 for a, b in relative),
    "gravity_only": sum(a == 0 < b for a, b in relative),
}
results["nominal half"] = matched
results["Rotterdam"] = rotterdam

plans = [x for x in rows("spatial_matrix") if x["representation"] == "cluster-absorb"]
combinations = Counter()
for x in plans:
    assert x["selected_plan_optimality_certified"]
    d = x["model_optimum"] - x["baseline"]["zP"]
    assert x["physical_leaks"] == len(set(x["physical_leak_od_indices"]))
    relation = "higher" if d > 0 else "same" if d == 0 else "lower"
    combinations[relation] += 1
    if x["physical_leaks"] > 0:
        combinations[relation + ", uncovered"] += 1
results["absorption"] = combinations

extra = unique(
    json.loads((data / "verification/reliability/summary.json").read_bytes()),
    lambda r: tuple(r["case"]),
)
audit = Counter()
ranges = {}
for x in rows("reliability_matrix"):
    idx = tuple(x[name] for name in ("city", "radius", "regime", "target"))
    band = {}
    for m, (lo, hi) in x["cost_bounds"].items():
        audit["costs"] += 1
        entry = extra.pop(idx + (m,), None)
        if entry:
            assert hi is None or hi > lo
            assert entry["lower"] >= lo and entry["upper"] >= entry["lower"]
            audit["follow-up"] += 1
            lo, hi = entry["lower"], entry["upper"]
            audit["subsequently exact"] += int(lo == hi)
            if m != "Q_site":
                misses = len(entry["replay"]["P_site" if m == "P_port" else "Q_site"])
        else:
            assert hi == lo == x[m]["objective"]
            audit["timed exact"] += 1
            if m == "P_port":
                misses = x[m]["replay"]["site_leaks"]
            if m == "P_site":
                r = x[m]["replay"]
                assert x["P_site_plan_on_Q"]["plan_sha256"] == r["plan_sha256"]
                misses = x["P_site_plan_on_Q"]["site_leaks"]
        band[m] = (lo, hi)
        if m != "Q_site":
            prefix = "reading change" if m == "P_port" else "map change"
            audit[prefix + " misses"] += misses
            audit[prefix + " checks"] += x["queries"]
            audit[prefix + " source plans not proved"] += int(hi != lo)
            if entry is None:
                audit[prefix + " original misses"] += misses
                audit[prefix + " original checks"] += x["queries"]
    # Feasibility is nested. For a fixed target and input, the optimum cannot
    # decrease from I(P) to II(P) or from II(P) to II(Q).
    for left, right, label in [
        ("P_port", "P_site", "reading"),
        ("P_site", "Q_site", "map"),
    ]:
        low, high = band[left]
        low_next, high_next = band[right]
        assert low <= high_next
        if low_next > high:
            outcome = "strict increase"
        elif high_next == low:
            outcome = "same minimum"
        else:
            outcome = "undetermined"
        audit[label + " minimum: " + outcome] += 1
        if label == "map" and low == high == low_next == high_next:
            # These are direct comparisons of archived solutions in the timed sample.
            assert all(x["cost_bounds"][k] == [low, low] for k in ("P_site", "Q_site"))
            q = x["Q_site"]["replay"]
            p = x["P_site_plan_on_Q"]
            assert q["cost"] == p["cost"] == low
            assert p["plan_sha256"] != q["plan_sha256"]
            assert p["queries"] == q["queries"] == x["queries"]
            assert q["site_leaks"] == 0
            audit["tied map checks"] += x["queries"]
            audit["tied map misses using physical optimum"] += p["site_leaks"]
    if idx[2:] == ("Prox", "p95"):
        a, b = band["P_site"]
        c, d = band["Q_site"]
        ranges[idx[0]] = [c - b, d - a]
assert not extra
results["reliability"] = audit
results["Prox 95% premium bounds"] = ranges
bench = json.loads((data / "results/suite3_reliability/compact_comparison_v4.json").read_bytes())
pairs = bench["rows"]
from datetime import datetime

starts = [datetime.fromisoformat(t[0]) for r in pairs for t in r["timing_utc"].values()]
results["compact comparison"] = {
    "max start spread (s)": (max(starts) - min(starts)).total_seconds(),
    "path proofs": sum(r["cut"]["status"] == "optimal" for r in pairs),
    "potential proofs": sum(r["compact"]["status"] == "optimal" for r in pairs),
    "lower bound on paired median": statistics.median(
        min(r["compact"]["total_s"], bench["cap_s"]) / r["cut"]["total_s"] for r in pairs
    ),
}
engine_inputs = {}
for name in ["ablation_v4_30", "scaling_v4_33"]:
    raw = json.loads((data / "results/suite5_engine" / f"{name}.json").read_bytes())
    batch = raw["rows"]
    urban_inputs = [x for x in batch if x["spec"]["city"] and x["topology"].get("graphml_sha256")]
    engine_inputs[name] = unique(
        urban_inputs,
        lambda x: (
            x["topology"]["graphml_sha256"],
            x["od_sha256"],
            x["costs_sha256"],
            x["spec"]["radius"],
        ),
    )

    def charged(row, method, cap=raw["cap_s"]):
        run = row["runs"][method]
        return run["wall_s"] if run["status"] == "optimal" else cap

    r = {}
    for method in batch[0]["runs"]:
        assert all(x["runs"][method]["replay_valid"] for x in batch)
        common = [
            x for x in batch if all(x["runs"][j]["status"] == "optimal" for j in (method, "V5"))
        ]

        def ratio(items, method=method):
            return round(statistics.median(charged(x, method) / charged(x, "V5") for x in items), 4)

        r[method] = {
            "proved": sum(x["runs"][method]["status"] == "optimal" for x in batch),
            "charged median": round(statistics.median(charged(x, method) for x in batch), 4),
            "ratio to V5": ratio(batch),
            "joint proofs with V5": len(common),
            "joint ratio": ratio(common),
        }
    unresolved = [
        (x["runs"]["V4"], x["runs"]["V5"])
        for x in batch
        if all(x["runs"][v]["status"] != "optimal" for v in ["V4", "V5"])
    ]

    def improvement(a, b):
        return (
            b["objective"] < a["objective"]
            and b["objective"] - b["bound"] < a["objective"] - a["bound"]
        )

    r["unproved by both"] = len(unresolved)
    r["cheaper incumbent and narrower interval"] = sum(improvement(a, b) for a, b in unresolved)
    if name.startswith("scaling"):
        urban = [x for x in batch if x["spec"]["part"] == "5a" and x["spec"]["regime"] == "Esc"]
        r["Esc city medians"] = {
            j: statistics.median(charged(x, j) for x in urban) for j in ("Naive-Benders", "V5")
        }
    results[name] = r
first, second = engine_inputs.values()
results["common urban inputs"] = [
    {
        **{i: first[k]["spec"][i] for i in ("city", "regime", "cost", "seed", "queries")},
        "ablation V5 seconds": first[k]["runs"]["V5"]["wall_s"],
        "scaling V5 seconds": second[k]["runs"]["V5"]["wall_s"],
    }
    for k in sorted(set(first).intersection(second))
]
# Compare prices under the same trip sets and check the S1 algorithm order.
class_pairs = {}
ratios = []
for x in full.values():
    p = x["runs"]["PACE-Opt"]
    h = x["runs"]["Hub-Opt"]
    ratios.append(h["wall_s"] / p["wall_s"])
    spec = x["spec"]
    if spec["regime"] in ("Esc", "Prox") and spec["cost"] in ("Unit", "Hetero"):
        k = (
            spec["city"],
            spec["regime"],
            spec["seed"],
            x["graphml_sha256"],
            x["od_sha256"],
            spec["radius"],
        )
        u = class_pairs.setdefault(k, {})
        assert spec["cost"] not in u
        u[spec["cost"]] = x["recourse"]["v_P"] > p["objective"]
assert all(set(v) == {"Hetero", "Unit"} for v in class_pairs.values())
results["S1 prices by fixed trip set"] = {
    regime: {
        "pairs": len(group),
        "unit": sum(x["Unit"] for x in group),
        "hetero": sum(x["Hetero"] for x in group),
        "unit_only": sum(x["Unit"] and not x["Hetero"] for x in group),
        "hetero_only": sum(x["Hetero"] and not x["Unit"] for x in group),
    }
    for regime in ["Esc", "Prox"]
    for group in [[v for k, v in class_pairs.items() if k[1] == regime]]
}
results["S1 runtime"] = {
    "Q faster": sum(x < 1 for x in ratios),
    "median Q over P": statistics.median(ratios),
    "wall time by solver": {},
}
for method in ("PACE-Opt", "Hub-Opt"):
    elapsed = [x["runs"][method]["wall_s"] for x in full.values()]
    assert all(
        x["cap_s"] == 180
        and x["runs"][method]["status"] == "optimal"
        and x["runs"][method]["wall_s"] <= x["cap_s"]
        for x in full.values()
    )
    results["S1 runtime"]["wall time by solver"][method] = {
        "max": max(elapsed),
        "median": statistics.median(elapsed),
    }
results["S2 counts"] = {
    "distinct city and site list combinations": len({(s["city"], s["plan_sha256"]) for s in plans}),
    "inputs with a costlier plan and misses": len(
        {
            (s["city"], s["regime"])
            for s in plans
            if s["physical_leaks"] and s["model_optimum"] > s["baseline"]["zP"]
        }
    ),
}

# S2 versus uncapped S4. Keep even the case with a reused plan.
spatial20 = unique(
    [r for r in rows("spatial_matrix") if r["R"] == 20],
    lambda x: (
        x["city"],
        x["baseline"]["cohort_sha256"],
        x["baseline"]["costs_sha256"],
        x["representation"],
    ),
)
evidence = []
for s in rows("detour_matrix"):
    if s["theta"] != "inf" or s["representation"] != "absorb":
        continue
    k = s["city"], s["OD_sha256"], s["costs_sha256"]
    a, e = (spatial20[k + (rep,)] for rep in ["cluster-absorb", "edge-drop"])
    assert s["radius_m"] == a["r"] == e["r"] == 20 and a["regime"] == e["regime"]
    assert all(r["selected_plan_optimality_certified"] for r in [a, e])
    assert s["solve"]["status"] == "optimal" and s["solve"]["objective"] == a["model_optimum"]
    assert a["model_optimum"] <= e["model_optimum"] and e["physical_leaks"] == 0
    assert all(r["repair"]["status"] == "optimal" for r in [a, s])
    assert s["net_cost"] == s["solve"]["objective"] + s["repair"]["objective"]
    assert a["net_cost"] == a["model_optimum"] + a["minimum_repair"]
    edge = e["model_optimum"]
    evidence.append(
        {
            "city": s["city"],
            "regime": a["regime"],
            "initial": a["model_optimum"],
            "edge": edge,
            "final_S2": a["net_cost"],
            "final_S4": s["net_cost"],
            "same_list": s["plan_sha256"] == a["plan_sha256"],
            "missed_S2": a["physical_leaks"],
            "missed_S4": s["physical_leaks"],
            "strict_change": (a["net_cost"] - edge) * (s["net_cost"] - edge) < 0,
        }
    )
assert len(evidence) == len({(r["city"], r["regime"]) for r in evidence}) == len(spatial20) // 2
lower = [r for r in evidence if r["initial"] < r["edge"]]
results["twenty metre comparisons"] = {
    "initially_lower": len(lower),
    "above_edge_after_S2": sum(x["final_S2"] > x["edge"] for x in lower),
    "above_edge_after_S4": sum(x["final_S4"] > x["edge"] for x in lower),
    "switches": sum(x["strict_change"] for x in lower),
    "observations": evidence,
}

print(json.dumps(results, indent=2, ensure_ascii=False))
