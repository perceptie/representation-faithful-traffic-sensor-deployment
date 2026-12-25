#!/usr/bin/env python3
"""Generate interact tables from frozen results with Python 3.9+.

Run python3 tables/generate_tables.py [--check] from the supplement root.
All joins use full digests. No solver or graph replay is run here.
"""
import argparse
import hashlib
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path
from statistics import mean, median, quantiles

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tables" / "generated"
sys.path.insert(0, str(ROOT / "verification"))
from check_spatial_bound import certificate, for_display
from reliability_comparison import join, signature, summarise

MODELS = ("P_port", "P_site", "Q_site")
OPERATORS = ("edge-drop", "cluster-absorb", "snap-nearest", "snap-both")
MID = r"\midrule"
DASH = "---"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def load_results():
    """Check only the inputs used, independently of generated-file checksums."""
    manifest = ROOT / "SHA256SUMS"
    hashes = {}
    if manifest.exists():
        for line in manifest.read_text(encoding="utf-8").splitlines():
            digest, path = line.split(None, 1)
            hashes[path] = digest
    results = {}
    for folder, files in (
        ("suite1_core", "exp1_mincost_v4 exp2_maxcov_equal_v4 exp2_maxcov_gravity_v4 "
                        "exp3_radius_v4 stats_core_v4 network_morphology"),
        ("suite2_spatial", "fig1_amsterdam_v4 pscc_five_cities_v4 spatial_matrix_v4"),
        ("suite3_reliability", "reliability_matrix_v4 compact_comparison_v4"),
        ("suite4_detour", "detour_matrix_v4 detour_reliability_v4"),
        ("suite5_engine", "ablation_v4_30 scaling_v4_33 stats_engine_v4"),
    ):
        for name in files.split():
            path = f"results/{folder}/{name}.json"
            data = (ROOT / path).read_bytes()
            if hashes:
                check(hashlib.sha256(data).hexdigest() == hashes[path], f"Changed input: {path}")
            results[name.replace("_v4", "")] = json.loads(data)
    if hashes:
        print(f"SHA256SUMS: {len(results)} frozen JSON files matched")
    return results


def unique(rows, key):
    result = {key(x): x for x in rows}
    check(len(result) == len(rows), f"Duplicate keys among {len(rows)} records")
    return result


def group(rows, key):
    groups = defaultdict(list)
    for x in rows:
        groups[key(x)].append(x)
    return groups


def single(items):
    value, = set(items)
    return value


def pair(x):
    """Unweighted OD cohort and site prices, with schema-specific OD keys."""
    od = next(x[k] for k in ("od_sha256", "OD_sha256", "cohort_sha256", "query_sha256") if k in x)
    costs = x["costs_sha256"]
    check(all(re.fullmatch("[0-9a-f]{64}", v) for v in (od, costs)), "Incomplete hash")
    return od, costs


def sample(x):
    return (*pair(x), x["spec"]["radius"])


def count(a, b):
    return f"{a:,}/{b:,}"


def number(n):
    return f"{n:,}"


def pct(x, digits=2):
    return f"{100 * float(x):.{digits}f}" + r"\%"


def row(*cells):
    return " & ".join(map(str, cells)) + r" \\"


def plain(line):
    return line.rstrip(" \\").replace(" & ", "  ").replace(r"\%", "%")


def panel(n, label):
    return row(rf"\multicolumn{{{n}}}{{@{{}}l}}{{\textit{{{label}}}}}")


def span(n, label):
    return rf"\multicolumn{{{n}}}{{c}}{{{label}}}"


def grid(cols, *lines):
    return "\n".join([r"\begin{tabular*}{\linewidth}{@{\extracolsep{\fill}}" + cols + "@{}}",
                      r"\toprule", *lines, r"\bottomrule", r"\end{tabular*}"])


def table(name, title, note, *grids):
    body = "\n\\par\\smallskip\n".join(grids)
    placement = "tbp"
    return rf"""\begin{{table}}[{placement}]
\tbl{{{title}}}{{%
\begin{{minipage}}{{\linewidth}}
\footnotesize
\setlength{{\tabcolsep}}{{2.5pt}}
\renewcommand{{\arraystretch}}{{1.09}}
{body}
\end{{minipage}}}}
\label{{tab:{name}}}
\begin{{tabnote}}
\noindent {note}
\end{{tabnote}}
\end{{table}}
"""


def cities(data, radius, core):
    networks = data["network_morphology"]["rows"]
    pscc = unique([x for x in data["pscc_five_cities"]["rows"] if x["radius"] == radius],
                  lambda x: x["city"])
    lines = []
    for x in networks:
        city = x["city"]
        p = pscc[city]
        raw = (ROOT / "data/cities" / f"{city}.graph.graphml").read_bytes()
        check(hashlib.sha256(raw).hexdigest() == x["graphml_sha256"], city)
        graph = ET.fromstring(raw).find("{*}graph")
        arcs = Counter((e.get("source"), e.get("target")) for e in graph.findall("{*}edge"))
        total = sum(arcs.values())
        unpaired = sum(n for (u, v), n in arcs.items() if (v, u) not in arcs)
        check(graph.get("edgedefault") == "directed" and
              len(graph.findall("{*}node")) == x["road_vertices"] and
              total == x["directed_road_arcs"] and unpaired / total == x["one_way_arc_fraction"],
              f"Reverse arcs or network size in {city}")
        print(f"{city}, directed arcs with no reverse arc: {unpaired}/{total}")
        sites, ports = x[f"sites_at_{radius}m"], x[f"ports_at_{radius}m"]
        multi = sites - x["ports_per_site"]["frequency"]["1"]
        private = x["parallel_divided_proxy"]["private_non_mutual_sites"]
        check((multi, private, ports) == (p["multi"], p["multi"] - p["full"], p["ports"]), city)
        check({r["graphml_sha256"] for r in core if r["spec"]["city"] == city} ==
              {x["graphml_sha256"]}, f"Road graph mismatch in {city}")
        lines.append(row(city, number(x["road_vertices"]), number(x["directed_road_arcs"]),
                         pct(x["one_way_arc_fraction"]), number(sites), number(ports),
                         pct(multi / sites), pct(private / sites), number(p["global_pscc_ports_removed"])))
    return table("cities", rf"Road networks and candidate sites at $r={radius}$\,m.",
                  "Unpaired is the percentage of directed arcs with no reverse arc between the same two vertices. Multi-port and non-mutual use all candidate sites. The last column counts ports removed by merging private strongly connected components. "
                 "A site is non-mutual if removing all other sites' ports leaves "
                 "two of its ports in different strongly connected components.",
                 grid("lrrrrrrrr", row("", span(3, "Road network"), span(4, "Candidate sites"), "Merging"),
                      r"\cmidrule(lr){2-4}\cmidrule(lr){5-8}\cmidrule(l){9-9}",
                      row("City", "Nodes", "Arcs", "Unpaired", "Sites", "Ports", "Multi-port",
                          "Non-mutual", "Removed"), MID, *lines))


def objective(x, method):
    return x["runs"][method]["objective"]


def costs(x):
    return objective(x, "PACE-Opt"), objective(x, "Hub-Opt")


def premium(x):
    p, q = costs(x)
    return (q - p) / p


def breakdown(rows):
    """A sum of costs, not an average of instance-level percentages."""
    p, q = map(sum, zip(*(costs(x) for x in rows)))
    deleted = sum(x["recourse"]["delta_greedy"] for x in rows)
    replaced = sum(x["recourse"]["delta_subst"] for x in rows)
    check(q - p == deleted + replaced, "Cost decomposition")
    return p, q, q - p, deleted, replaced


def cost_tables(data, cities_order, radius):
    main = data["exp1_mincost"]["rows"]
    sweep = data["exp3_radius"]["rows"]
    for x in main + sweep:
        p, q = costs(x)
        rec = x["recourse"]
        v = rec["subset_replay"]["cost"]
        check(rec["status"] == "optimal" and
              v == rec["v_P"] == rec["greedy_replay"]["cost"] and
              rec["delta_synergy"] == 0 and q - v == rec["delta_greedy"] and
              v - p == rec["delta_subst"] and p <= v <= q, x["case_id"])
        for plan in [run["physical_replay"] for run in x["runs"].values()] + [
                rec["greedy_replay"], rec["subset_replay"]]:
            check(plan["covered"] == x["spec"]["queries"], x["case_id"])

    by_radius = group(sweep, lambda x: x["spec"]["radius"])
    by_city = group(main, lambda x: x["spec"]["city"])
    base = unique(main, sample)
    radial = unique(sweep, sample)
    overlap = base.keys() & radial.keys()
    check(overlap == {sample(x) for x in by_radius[radius]} and
          all(costs(base[k]) == costs(radial[k]) for k in overlap), "Radius overlap")
    check(all({pair(x) for x in rows} == {pair(y) for y in by_radius[radius]}
              for rows in by_radius.values()), "Unmatched radius cohorts")
    distinct = list((radial | base).values())  # Keep the main run for repeated inputs.
    combined = main + sweep

    def summary(rows, reference=None):
        values = [premium(x) for x in rows]
        n = sum(y > 0 for y in values)
        if reference is not None:
            ref = reference["hub_premium_pct"]
            check((len(rows), n) == (ref["n"], ref["positive"]) and
                  math.isclose(median(values) * 100, ref["median"]) and
                  math.isclose(max(values) * 100, ref["maximum"]), "Premium summary")
        return count(n, len(rows)), pct(median(values)), pct(max(values))

    def city_line(name, rows):
        ref = data["exp1_mincost"]["summary"][name if name in by_city else "all"]
        return row(name, *summary(rows, ref), *map(number, breakdown(rows)))

    def radius_line(name, rows, reference=None):
        _, _, diff, saved, replaced = breakdown(rows)
        return row(name, *summary(rows, reference), diff, saved, replaced, pct(replaced / diff))

    workloads = sorted({f"{x['spec']['regime']}-{x['spec']['cost']}" for x in sweep})
    for kind, rows in sorted(group(main, lambda x: x["spec"]["cost"]).items()):
        _, _, total, _, left = breakdown(rows)
        print(f"{kind} prices, part requiring new sites: {left}/{total}")
    print(f"S1: {len({pair(x)[0] for x in main})} OD cohorts; main {plain(row(*summary(main)))}, "
          f"(P,Q,premium,deleted,replaced)={breakdown(main)}")
    print(f"S1 radius: {workloads}, positive/total by radius "
          f"{[(r, summary(rows)[0]) for r, rows in sorted(by_radius.items())]}; "
          f"{len(overlap)} repeats, pooled={breakdown(combined)}, "
          f"{len(distinct)} unique, breakdown={breakdown(distinct)}")
    cost = table("cost", rf"Hub premiums and savings from changing the hub plan at $r={radius}$\,m.",
                 r"Positive premiums have $z_Q>z_P$. Percentages use "
                 r"$(z_Q-z_P)/z_P$. For the archived hub plans, greedy deletion saved the amounts "
                 r"shown and attained the cheapest feasible subset cost in every case. Closing the remaining gap requires new sites.",
                 grid("lrrrrrrrr", row("", span(3, "Premium by case"), span(5, "Total cost units")),
                      r"\cmidrule(lr){2-4}\cmidrule(l){5-9}",
                      row("City", "Positive", "Median", "Max.", "$P$", "$Q$", "Premium",
                          "Saved", "Remaining"), MID,
                      *(city_line(c, by_city[c]) for c in cities_order),
                      MID, city_line("All cities", main)))
    radial_table = table("radius", "Hub premiums by sensing radius and sample.",
                         rf"The radius sweep uses {' and '.join(workloads)}. The pooled sample "
                         rf"counts the {len(overlap)} repeated inputs at {radius}\,m twice. "
                         "The unique sample keeps the main run for each OD set, price vector and radius. "
                         "Deletion saves part of the premium. The remaining gap is shown in cost units and as a share of the total premium.",
                         grid("lrrrrrrr", row("", span(3, "Premium by case"),
                                              span(3, "Total cost units"), "Premium"),
                              r"\cmidrule(lr){2-4}\cmidrule(lr){5-7}\cmidrule(l){8-8}",
                              row("$r$ (m) or sample", "Positive", "Median", "Max.", "Premium",
                                  "Saved", "Remaining", "Share left"), MID,
                              *(radius_line(r, rows, data["exp3_radius"]["summary"][f"r={r}"])
                                for r, rows in sorted(by_radius.items())), MID,
                              radius_line("Main", main), radius_line("Pooled", combined),
                              radius_line("Unique", distinct)))
    return cost, radial_table


def budget(data, core):
    def key(x):
        return (*sample(x), x["budget"]["ratio"], x["budget"]["value"])

    def physical(x):
        return objective(x, "PACE-Opt")

    def replay(x):
        return x["runs"]["Hub-Opt"]["physical_replay"]["coverage"]

    def loss(x):
        return physical(x) - replay(x)

    def relative(x):
        return Fraction(loss(x), physical(x))

    comparisons = []
    extrema = []
    for weighting in ("Equal", "Gravity"):
        d = data["exp2_maxcov_" + weighting.lower()]
        rows = d["rows"]
        comparisons.append(unique(rows, key))
        for x in rows:
            check(x["budget"]["prescribed_budget_certified"] and
                  x["budget"]["z_P_ref"] == costs(core[pair(x)])[0] and
                  replay(x) == x["hub_physical_coverage"] and
                  loss(x) == x["coverage_loss"] >= 0 and
                  math.isclose(100 * relative(x), x["coverage_loss_pct"]), x["case_id"])
        ref = d["summary"]["all"]
        check(sum(loss(x) > 0 for x in rows) == ref["deployment_loss"]["positive"] and
              max(map(loss, rows)) == ref["deployment_loss"]["maximum"] and
              math.isclose(100 * max(map(relative, rows)), ref["deployment_loss_pct"]["maximum"]),
              f"{weighting} losses")
        for label, metric in (("Absolute", loss), ("Relative", relative)):
            x = max(rows, key=metric)
            s = x["spec"]
            extrema.append(row(weighting, label, s["cost"], s["seed"], pct(s["ratio"], 0),
                               number(physical(x)), number(replay(x)), loss(x), pct(relative(x))))
            print(f"S1 {weighting} max {label}: {x['case_id']}, B={x['budget']['value']}, "
                  f"{physical(x)} - {replay(x)} = {loss(x)}, {plain(pct(relative(x)))}")

    eq, gr = comparisons
    check(eq.keys() == gr.keys() and len(eq) == data["stats_core"]["verification"][
        "matched_equal_gravity_pairs"], "Budget pairing")
    pairs = [(eq[k], gr[k]) for k in eq]
    check(all(x["spec"] == y["spec"] and x["budget"] == y["budget"] for x, y in pairs),
          "Mismatched demand comparison")

    def incidence(name, subset):
        cells = Counter((loss(x) > 0, loss(y) > 0) for x, y in subset)
        neither, e, g, both = (cells[k] for k in ((False, False), (True, False),
                                                 (False, True), (True, True)))
        return row(name, neither, e, g, both, count(e + both, len(subset)), count(g + both, len(subset)))

    strata = group(pairs, lambda xy: xy[0]["budget"]["ratio"])
    diffs = [relative(y) - relative(x) for x, y in pairs]
    order = sum(v > 0 for v in diffs), diffs.count(0), sum(v < 0 for v in diffs)
    print(f"S1 budget: matched on OD, prices, radius, fraction and budget: {len(pairs)}; "
          f"four cells and marginals: {plain(incidence('All', pairs))}; Gravity >, =, < Equal: {order}")
    extremes = [max(rows.values(), key=f) for rows in comparisons for f in (loss, relative)]
    city = single(x["spec"]["city"] for x in extremes)
    regime = single(x["spec"]["regime"] for x in extremes)
    b = single(x["budget"]["value"] for x in extremes)
    half = strata[0.5]
    classes = group(half,lambda xy: costs(core[pair(xy[0])])[0] == costs(core[pair(xy[0])])[1])
    def comparison(name, items):
        result = [sum(loss(x[i])>0 for x in items) for i in (0,1)]
        either = sum(any(loss(z)>0 for z in x) for x in items)
        print(f"Half budget: {name}, {len(items)} inputs, {result}, union {either}")
        return row(name,len(items),*result,either)
    return table("budget", "Coverage losses under a fixed budget.",
                 r"Each weighting is optimized separately. Fractions are rounded to integer budgets. "
                 r"Loss is optimal physical coverage ($P$) "
                 r"minus physical coverage of the hub plan (replay). Relative loss divides by "
                 r"optimal physical coverage. Equal counts OD pairs and Gravity counts demand units.",
                 grid("lrrrrrr", panel(7, "A. Loss by nominal budget fraction"),
                      row("Fraction", "Neither", "Equal only", "Gravity only", "Both", "Equal", "Gravity"),
                      MID, *(incidence(pct(b, 0), rows) for b, rows in sorted(strata.items())),
                      MID, incidence("All", pairs)),
                 grid("lrrrr", panel(5, r"B. Nominal 50\% budget by minimum cost of full coverage"),
                      row("Full coverage","Inputs","Equal","Gravity","Either"),MID,
                      comparison("$z_Q=z_P$",classes[True]),comparison("$z_Q>z_P$",classes[False])),
                 grid("lllrrrrrr", panel(9, f"C. Largest losses in {city}, {regime}, $B={b}$"),
                      row("Weights", "Maximum", "Cost", "Seed", "Fraction", "$P$", "Replay",
                          "Loss", "Relative"), MID, *extrema))


def amsterdam(data, core, spatial_index):
    a = data["fig1_amsterdam"]
    key = pair(a)
    main = core[key]
    models = {**a["main_representations"], "snap-both": a["additional_snap_both_control"]}
    check(costs(main) == (models["P"]["raw_cost"], models["Q"]["raw_cost"]) and
          a["graphml_sha256"] == main["graphml_sha256"] and
          a["seed"] == main["spec"]["seed"], "Amsterdam inputs")
    hub = a["same_OD_hub_control"]
    absorb = a["cluster_absorption_witness"]
    check(hub["od"] == absorb["od"] and not hub["physical_OD_reachable"] and
          hub["with_only_this_hub_reachable"] and absorb["physical_reachable"] and
          not absorb["absorb_reachable"] and absorb["only_one_cluster_label_removed_reachable"],
          "Amsterdam OD witnesses")
    lines = []
    labels = {"P": "Physical $P$", "Pi_PSCC": "Private components", "Q": "Site hubs $Q$"}
    for name in (*labels, *OPERATORS):
        m = models[name]
        check(m["raw_cost"] == m["model_optimum"] and
              m["net_cost"] == m["raw_cost"] + m["minimum_repair"] and
              m["physical_union_covered"] == a["queries"], name)
        if name in OPERATORS:
            x = spatial_index[key, name, m["model_radius_m"]]
            check(all(m[k] == x[k] for k in ("plan_sha256", "physical_leaks", "minimum_repair",
                                             "net_cost", "selected_sites")), name)
        if name == OPERATORS[0]:
            lines.append(r"\addlinespace")
        lines.append(row(labels.get(name, {"edge-drop": "Drop", "cluster-absorb": "Absorb (spatial study)", "snap-nearest": "Nearest endpoint", "snap-both": "Both endpoints"}.get(name)), m.get("model_radius_m", DASH), len(m["selected_sites"]),
                         m["raw_cost"], count(m["physical_leaks"], a["queries"]),
                         m["minimum_repair"], m["net_cost"]))
    parent = main["runs"]["Hub-Opt"]["physical_replay"]
    s1q = parent["plan_sha256"]
    check(parent["cost"] == costs(main)[1] == models["Q"]["raw_cost"] and
          parent["covered"] == parent["queries"] == a["queries"], "Parent of the optimal subset")
    lines[2] = row("Site hubs $Q$", DASH, parent["n_selected"], parent["cost"],
                   count(a["queries"] - parent["covered"], a["queries"]), 0, parent["cost"])
    print(f"S1/S2 {a['city']}: OD {key[0]}, costs {key[1]}, witness OD {hub['od']['number_one_based']}; "
          f"Q plans {s1q[:8]} / {models['Q']['plan_sha256'][:8]}, "
          f"S1 subset {main['recourse']['v_P']}, S2 P on Q misses "
          f"{models['Q']['physical_plan_model_uncovered']}/{a['queries']}")
    subset = main["recourse"]["subset_replay"]
    later, = (r for r in data["detour_matrix"]["rows"] if pair(r)==key
              and r["theta"]=="inf" and r["representation"]=="absorb")
    check(later["solve"]["objective"] == models["cluster-absorb"]["raw_cost"]
          and later["plan_sha256"] != models["cluster-absorb"]["plan_sha256"]
          and later["plan_size"] == len(models["cluster-absorb"]["selected_sites"])
          and subset["cost"] == main["recourse"]["v_P"], "Amsterdam equal prices")
    lines.insert(3, row("Best subset of $Q$ plan", DASH, subset["n_selected"], subset["cost"],
                        count(a["queries"]-subset["covered"],a["queries"]), 0, subset["cost"]))
    lines.insert(7, row("Absorb (detour study)",models["cluster-absorb"]["model_radius_m"],
                        later["plan_size"],later["solve"]["objective"],
                        count(later["physical_leaks"],later["queries"]),
                        later["repair"]["objective"],later["net_cost"]))
    return table("amsterdam", rf"Site selection and minimum additions in {a['city']} "
                 rf"({a['regime']}, $r={a['footprint_radius_m']}$\,m).",
                 r"All rows use the same 25 short trips (Prox, 300--2,000\,m), prices from one to ten (Hetero) and no length limit. The hub plan and subset come "
                 r"from the cost study. The two absorption plans are tied on the same map. "
                 r"Misses count pairs with an uncovered route on $P$. Added cost is the least extra expenditure for full coverage with all selected sites retained.",
                 grid("lrrrrrr", row("Plan", "$R$ (m)", "Sites", "Cost",
                                      "Misses", "Added cost", "Total cost"), MID, *lines))


def spatial(data, core):
    d = data["spatial_matrix"]
    rows = d["rows"]
    indexed = unique(rows, lambda x: (pair(x["baseline"]), x["representation"], x["R"]))
    for x in rows:
        b = x["baseline"]
        main = core[pair(b)]
        check((b["zP"], b["zQ"]) == costs(main) and main["spec"]["radius"] == x["r"] and
              x["city"] == main["spec"]["city"] and x["regime"] == main["spec"]["regime"] and
              x["repair"]["status"] == "optimal" and x["independent_union_covered"] == x["queries"] and
              x["net_cost"] == x["union_replay_cost"] == x["solve"]["raw_cost"] + x["minimum_repair"]
              and x["physical_leaks"] == len(x["physical_leak_od_indices"]), x["baseline_id"])
    followup = certificate()
    lines = []
    for method in OPERATORS:
        sub = [x for x in rows if x["representation"] == method]
        n = len(sub)
        cert = sum(x["selected_plan_optimality_certified"] for x in sub)
        misses = sum(x["physical_leaks"] for x in sub)
        ods = sum(x["queries"] for x in sub)
        leaking = [x for x in sub if x["physical_leaks"]]
        expensive = sum(x["solve"]["raw_cost"] > x["baseline"]["zP"] for x in leaking)
        tied = sum(x["solve"]["raw_cost"] == x["baseline"]["zP"] for x in leaking)
        revised = [for_display(x, followup) for x in sub]
        check(all(k[1] == x["physical_leaks"] for k, x in zip(revised, sub)), "Follow-up replay")
        raw = median(k[0] / x["baseline"]["zP"] for k, x in zip(revised, sub))
        net = median(k[2] / x["baseline"]["zP"] for k, x in zip(revised, sub))
        ref = d["counts"][method]
        check((n, cert, len(leaking), ods, expensive) ==
              (ref["cells"], ref["selected_plan_optimality_certified"], ref["leaking_plans"],
               ref["checked_union_ods"], ref["simultaneous_certified"]), method)
        names = ("Edge drop", "Absorption", "Nearest endpoint", "Both endpoints")
        lines.append(row(names[OPERATORS.index(method)], n, count(len(leaking), n), count(misses, ods),
                         count(expensive, n), f"{raw:.2f}", f"{net:.2f}"))
        print(f"S2 {method}: certified {cert}/{n}, leaking {len(leaking)}/{n}, "
              f"OD {misses}/{ods}, leaking above/equal/below P: "
              f"{expensive}/{tied}/{len(leaking)-expensive-tied}, medians {raw:.2f}/{net:.2f}")
    timeout, = [x for x in rows if not x["selected_plan_optimality_certified"]]
    lo, hi = timeout["model_optimum_interval"]
    check(hi == timeout["solve"]["raw_cost"], "Spatial incumbent")
    check(d["counts"]["all"]["exact_repairs"] == len(rows), "Spatial repairs")
    print(f"S2: {d['counts']['all']['exact_model_any_certificate']}/{len(rows)} certified optima, "
          f"{len(rows)} exact repairs, original cost interval [{lo},{hi}], "
          f"follow-up cost {followup['cost']} with no additional sites")
    result = table("spatial", "Coverage on the original roads and the cost of restoring it.",
                   rf"All {len(rows)} initial costs and minimum additions are certified, including "
                   rf"the follow-up for {timeout['city']} {timeout['regime']} at $R={timeout['R']}$\,m. "
                   r"Costs are relative to $z_P$. Costlier means the initial cost exceeds $z_P$.",
                   grid("lrrrrrr", row("", "", span(2, "Physical misses"), "Costlier",
                                        span(2, "Median cost ratio")),
                        r"\cmidrule(lr){3-4}\cmidrule(l){6-7}",
                        row("Operation", "Cases", "Plans", "OD checks", "with misses",
                            "Initial", "Repaired"), MID, *lines))
    return result, indexed


def detour(data, core, spatial_index):
    d = data["detour_matrix"]
    # The coarsening radius is encoded in representation descriptions, not in radius_m.
    operators = {}
    for k, text in d["metadata"]["representations"].items():
        if k in ("P", "Q"):
            continue
        name, radius = re.match(r"(\S+) (\d+) m", text).groups()
        operators[k] = (name, int(radius))
    ref = d["counts"]
    rows = d["rows"]
    check(len(rows) == ref["optimal_cells"] and
          sum("repair" in x for x in rows) == ref["exact_physical_repairs"], "Detour counts")
    for x in rows:
        check(x["solve"]["status"] == "optimal" and not x["independent_model_replay_leaks"] and
              x["graphml_sha256"] == core[pair(x)]["graphml_sha256"] and
              x["radius_m"] == core[pair(x)]["spec"]["radius"], "Detour model")
        if x["representation"] in operators:
            check(x["repair"]["status"] == "optimal" and not x["repaired_physical_leaks"] and
                  x["net_cost"] == x["solve"]["objective"] + x["repair"]["objective"], "Detour repair")
    by_cap = group(rows, lambda x: x["theta"])
    by_input = {cap: {k: unique(v, lambda x: x["representation"])
                      for k, v in group(sub, pair).items()} for cap, sub in by_cap.items()}
    inputs = by_input["inf"]
    check(all(v.keys() == inputs.keys() for v in by_input.values()), "Detour input coverage")
    check(inputs.keys() == {pair(b) for b in data["spatial_matrix"]["baselines"].values()},
          "Unmatched spatial and detour inputs")

    def value(c, k):
        return c[k]["solve"]["objective"]

    comparisons = []
    for key, c in inputs.items():
        check((value(c, "P"), value(c, "Q")) == costs(core[key]), "Unbounded P/Q costs")
        print(f"S1/S2/S4 {c['P']['city']} {c['P']['workload']}: OD {key[0]}, costs {key[1]}")
        for op, (name, radius) in operators.items():
            x, y = spatial_index[key, name, radius], c[op]
            check(x["model_optimum"] == value(c, op) and x["queries"] == y["queries"] and
                  x["r"] == y["radius_m"] and x["city"] == y["city"], "Unbounded spatial optimum")
            if x["plan_sha256"] == y["plan_sha256"]:
                check(x["physical_leaks"] == y["physical_leaks"] and x["net_cost"] == y["net_cost"],
                      "Identical plan with inconsistent replay")
            comparisons.append((x, y))
    n = len(comparisons)
    changes = {k: sum(x[k] != y[k] for x, y in comparisons)
               for k in ("plan_sha256", "physical_leaks", "net_cost")}
    print(f"S2/S4 full OD + cost digests, operator and R matched: {n}/{n} equal optima; "
          f"changes {changes}; S1/S4 P,Q matched on {len(inputs)} inputs")
    a = data["fig1_amsterdam"]
    x, y = next((x, y) for x, y in comparisons if pair(y) == pair(a) and
                x["representation"] == "cluster-absorb")
    print(f"{a['city']} tied at {x['model_optimum']}, (plan, misses, net): " +
          " / ".join(f"({z['plan_sha256']}, {z['physical_leaks']}, {z['net_cost']})" for z in (x, y)))

    lines = []
    for ref in d["by_theta"]:
        cap = ref["theta"]
        cases = list(by_input[cap].values())
        size = len(cases)
        ratios = [Fraction(value(c, "Q"), value(c, "P")) for c in cases]
        positive = sum(v > 1 for v in ratios)
        both = sum(value(c, "absorb") > value(c, "P") and c["absorb"]["physical_leaks"] > 0
                   for c in cases)
        reversal = sum(value(c, "snap") < value(c, "P") < c["snap"]["net_cost"] and
                       c["snap"]["physical_leaks"] > 0 for c in cases)
        misses = sum(c["edge"]["physical_leaks"] for c in cases)
        ods = sum(c["edge"]["queries"] for c in cases)
        check((size, positive, both, reversal, misses, max(ratios)) ==
              (ref["instances"], ref["positive_hub_gap"], ref["cluster_positive_cost_and_leaks"],
               ref["snap_lower_raw_and_leaks_and_higher_repaired"], ref["edge_physical_OD_leaks"],
               Fraction(ref["max_hub_ratio"])), f"Detour summary {cap}")
        net = {k: median(c[k]["net_cost"] / value(c, "P") for c in cases) for k in ("absorb", "snap")}
        label = "Uncapped" if cap == "inf" else "+" + pct(Fraction(cap) - 1, 0)
        lines.append(row(label, count(positive, size), f"{float(median(ratios)):.2f}",
                         f"{float(max(ratios)):.2f}", count(both, size), f"{net['absorb']:.2f}",
                         count(reversal, size), f"{net['snap']:.2f}", count(sum(c["snap"]["physical_leaks"] for c in cases), ods)))
    print(f"S4: {len(rows)} optima, {d['counts']['exact_physical_repairs']} repairs; "
          f"hub/absorb/snap at tightest cap: {plain(lines[0])}")
    return table("detour", "Hub premiums and physical misses by detour allowance.",
                 r"Hub and net costs use $z_P$ at that cap as denominator. Net ratios are medians after repair. Clusters use $R=20$\,m. "
                 r"Reversals cross that optimum from below after repair. Dropping internal roads gave no misses. "
                 rf"With no detour limit, two {a['city']} {x['regime']} absorption plans cost "
                 rf"{x['model_optimum']} each. The plan here misses {y['physical_leaks']} pairs "
                 rf"and the spatial audit plan misses {x['physical_leaks']}.",
                 grid("lrrrrrrrr", row("", span(3, "Hub cost ratio"), span(2, "Cluster absorption"),
                                       span(3, "Nearest endpoint")),
                      r"\cmidrule(lr){2-4}\cmidrule(lr){5-6}\cmidrule(lr){7-9}",
                      row("Allowance", "$>1$", "Median", "Max.", "Higher with misses", "Net",
                          "Reversals", "Net", "Missed pairs"), MID, *lines))


def certified(x, model):
    return x[model]["status"] in {"optimal", "certified_by_replay"}


def bounds(x, model):
    lo, hi = x[model]
    if model not in x["extension"]:
        check(lo == hi, f"Untimed interval {x['case']} {model}")
        return str(lo)
    return f"${lo}^{{*}}$" if lo == hi else f"$[{lo},{hi}]$"


def reliability(data, core, cities_order):
    d = data["reliability_matrix"]
    rows = d["rows"]
    index = unique(rows, lambda x: (pair(x["input"]), x["radius"], x["target"]))
    ref = d["counts"]["all"]
    by_model = {m: sum(certified(x, m) for x in rows) for m in MODELS}
    check(by_model == ref["certified_by_model"] and len(rows) == ref["workload_targets"],
          "Reliability denominators")
    for radius, sub in sorted(group(rows, lambda x: x["radius"]).items()):
        total = sum(certified(x, k) for x in sub for k in MODELS)
        print(f"S3 at {radius} m: {total}/{len(sub) * len(MODELS)} certified")
    for x in rows:
        main = core[pair(x["input"])]
        check(x["regime"] == main["spec"]["regime"] and x["city"] == main["spec"]["city"] and
              x["input"]["graphml_sha256"] == main["graphml_sha256"] and
              (x["radius"] != main["spec"]["radius"] or
               (pair(x["input"]) == pair(x["frozen_k1"]) and
                (x["frozen_k1"]["P"], x["frozen_k1"]["Q"]) == costs(main))),
              "Reliability hash mismatch")
    audited = [x for x in rows if certified(x, "P_port")]
    pairs = [x for x in audited if certified(x, "P_site")]
    gaps = [x["P_site"]["objective"] - x["P_port"]["objective"] for x in pairs]
    prices = sum(certified(x, "P_site") and certified(x, "Q_site") for x in rows)
    triples = sum(certified(x, "Q_site") for x in pairs)
    check((len(gaps), prices) == (ref["model_gap_pairs"], ref["price_pairs"]), "Paired models")
    print(f"S3: {sum(by_model.values())}/{len(rows)*len(MODELS)} certified {by_model}; "
          f"paired {len(gaps)}/{prices}, triples {triples}; II(P)-I(P) median {median(gaps)} "
          f"range [{min(gaps)},{max(gaps)}]")

    def failures(sub):
        leaks = [x["P_port"]["replay"]["site_leaks"] for x in sub]
        return sum(v > 0 for v in leaks), len(sub), sum(leaks), sum(x["queries"] for x in sub)

    totals = failures(audited)
    check(totals == tuple(ref[k] for k in ("port_plans_with_site_leaks", "audited_port_plans",
                                           "total_site_leaks", "audited_od_target_occurrences")),
          "Model I audits")
    print(f"S3 failures (plans, audited, OD misses, checks): {totals}; "
          f"{[(k, failures(v)) for k, v in group(audited, lambda x: x['target']).items()]}")
    det = data["detour_reliability"]
    check(len(det["rows"]) == det["row_count"], "Detour reliability rows")
    for x in det["rows"]:
        s3 = index[pair(x), x["radius_m"], x["representation"]]
        check(x["solve"]["status"] == "optimal" and x["audit"]["port_leaks"] == 0 and
              s3["input"]["score_sha256"] == x["probability_weights_sha256"],
              "Detour reliability input or audit")
    for k, sub in group(det["rows"], lambda x: (x["theta"], x["representation"])).items():
        leaks = [x["audit"]["site_leaks"] for x in sub]
        print(f"S4 {k}: site failures {sum(v>0 for v in leaks)}/{len(sub)}, "
              f"OD {sum(leaks)}/{sum(x['queries'] for x in sub)}")

    updated = join()
    print("S3 after follow-up:", summarise(updated))

    def line(x, city):
        rec = updated[signature(x)]
        for m in MODELS:
            if certified(x, m):
                check(rec[m] == x["cost_bounds"][m] == [x[m]["objective"]] * 2, "Original price changed")
            else:
                check(m in rec["extension"], "No proof for time-limited cell")
        escape = DASH if rec["miss"] is None else r"\,$\to$\,".join(
            pct(Fraction(rec["miss"][k])) for k in ("port", "site"))
        return row(city, x["regime"], *(bounds(rec, m) for m in MODELS),
                   count(rec["reading"], x["queries"]), escape, count(rec["movement"], x["queries"]))

    lines = []
    for (radius, target), sub in sorted(group(rows, lambda x: (x["radius"], x["target"])).items()):
        goal = rf"$\tau_q={target[1:]}$" if target.startswith("k") else target[1:] + r"\%"
        if lines:
            lines.append(MID)
        lines.append(panel(8, rf"$r={radius}$\,m, {goal} target"))
        by_city = group(sub, lambda x: x["city"])
        for city in cities_order:
            for i, x in enumerate(sorted(by_city.get(city, []), key=lambda x: x["regime"])):
                lines.append(line(x, "" if i else city))
    regimes = sorted({(x["regime"], core[pair(x["input"])]["spec"]["cost"]) for x in rows})
    return table("reliability", "Minimum cost and violations after changing the reading rule or the map.",
                 " and ".join(f"{k} uses {v} costs" for k, v in regimes) + ". "
                 r"Stars mark optima certified after the 180\,s runs. Brackets give bounds. "
                 r"For each arrow, the model on the right evaluates the plan chosen on the left. For intervals we use the plan at the upper bound. Pairs count trips with an eligible route below target. "
                 r"Worst miss is the largest route miss probability under each reading rule.",
                 grid("llrrrrrr", row("", "", span(3, "Minimum cost"), span(2, r"I($P$) $\to$ II($P$)"),
                                       r"II($P$) $\to$ II($Q$)"),
                      r"\cmidrule(lr){3-5}\cmidrule(lr){6-7}\cmidrule(l){8-8}",
                      row("City", "Trips", "I($P$)", "II($P$)", "II($Q$)", "Pairs",
                          "Worst miss", "Pairs"), MID, *lines))


def engine(data, core):
    a, s, stats = (data[k] for k in ("ablation_30", "scaling_33", "stats_engine"))
    check(a["batch_id"] == s["batch_id"] == stats["batch_id"], "Timing batch")
    # V0--V4 switch features in production_cases.variant. V5 uses the separate engine.
    labels = {"V0": "Benders", "V1": "+ preprocessing and lazy columns",
              "V2": "+ path bundles and starts", "V3": "+ cut lifting",
              "V4": "+ root LP", "V5": "Adaptive solver"}

    def score(run, cap):
        return run["wall_s"] if run["certified"] else cap

    def measure(rows, cap, method, ref):
        runs = [x["runs"][method] for x in rows]
        times = [score(run, cap) for run in runs]
        solved = sum(run["certified"] for run in runs)
        zero = sum(run["zero_ip_closure"] for run in runs)
        check((solved, zero) == (ref["certified"], ref["zero_ip"]) and
              math.isclose(median(times), ref["median_capped_time_s"]), f"Engine {method}")
        ratios = [t / score(x["runs"]["V5"], cap) for t, x in zip(times, rows)]
        joint = [ratio for ratio, x, run in zip(ratios, rows, runs)
                 if run["certified"] and x["runs"]["V5"]["certified"]]
        return count(solved, len(rows)), zero, f"{median(times):.2f}", median(ratios), joint

    lines = []
    for d, title in ((a, "A. Ablation"), (s, "B. Scaling")):
        runs = [run for x in d["rows"] for run in x["runs"].values()]
        check(len(runs) == d["completed"] == d["replay_passed"] and all(r["replay_valid"] for r in runs)
              and len(d["rows"]) == d["cases"] and not d["bound_conflicts"], title)
        matched = [x for x in d["rows"] if pair(x) in core and
                   x["spec"]["radius"] == core[pair(x)]["spec"]["radius"]]
        check(len(matched) == d["suite1_overlap_cases"] and
              all(x["cap_s"] == d["cap_s"] for x in d["rows"]), "Engine overlaps or cap")
        if lines:
            lines.append(MID)
        lines.append(panel(8, rf"{title} ({d['cases']} cases, {d['cap_s']}\,s limit)"))
        for name, ref in d["summary"].items():
            cert, zero, time, ratio, joint = measure(d["rows"], d["cap_s"], name, ref)
            label = f"{name} {labels[name]}" if d is a else ("Benders" if name == "Naive-Benders" else name)
            master = median(x["runs"][name]["phase_seconds"]["master"] for x in d["rows"])
            master_cell = f"{master:.2f}"
            if name == "V5":
                lines.append(row(label, cert, zero, time, master_cell, DASH, DASH, DASH))
                continue
            if d is a:
                for test in stats["comparisons"]:
                    if test["baseline"] != name or test["metric"] == "observed_wall_time":
                        continue
                    val = ratio if test["metric"] == "capped_time_to_proof" else median(joint)
                    check(math.isclose(val, test["median_speedup"]), f"Ratio for {name}")
            if d is s and name == "V4":
                check(math.isclose(ratio, stats["frontier_all"]["median_capped_v4_speedup"]) and
                      math.isclose(median(joint), stats["frontier_all"]["median_joint_v4_speedup"]),
                      "Scaling ratio")
            lines.append(row(label, cert, zero, time, master_cell, f"{ratio:.2f}", len(joint), f"{median(joint):.2f}"))
        print(f"S5 {title}, {len(runs)} runs, {len(matched)} S1 matches: " +
              " | ".join(plain(v) for v in lines[-len(d["summary"]):]))

    shared = [(x["runs"]["V4"], x["runs"]["V5"]) for x in s["rows"]
              if not x["runs"]["V4"]["certified"] and not x["runs"]["V5"]["certified"]]
    narrower = sum(v["objective"] - v["bound"] < u["objective"] - u["bound"] for u, v in shared)
    check(narrower == stats["frontier_all"]["narrower"], "Width comparison")
    print(f"S5 shared timeouts: {narrower}/{len(shared)} narrower, "
          f"{sum(v['bound'] < u['bound'] for u, v in shared)} with a smaller lower bound")
    return table("engine", "Time to certify optimality in the ablation and scaling experiments.",
                 "Total and Master are median total and integer master times. Unfinished runs count at the limit "
                 "for Total. Ratios are median paired total times relative to V5. Joint pairs require "
                 "both proofs. No IP counts certificates proved without an integer program (IP).",
                 grid("lrrrrrrr", row("", span(2, "Certificates"), span(3, "All cases"),span(2, "Joint pairs")),
                      r"\cmidrule(lr){2-3}\cmidrule(lr){4-6}\cmidrule(l){7-8}",
                      row("Configuration", "Proofs", "No IP", "Total (s)", "Master (s)", "Ratio", "Pairs", "Ratio"),
                      MID, *lines))


def baselines(data):
    main = data["exp1_mincost"]["rows"]
    lines = []
    for cohort in (main, [x for x in main if x["spec"]["regime"] == "Prox"
                           and x["spec"]["cost"] == "Hetero"]):
        v = [objective(x, "Port-Split") for x in cohort]
        for name, quotes in (("hub", [costs(x)[1] for x in cohort]),
                             ("subset", [x["recourse"]["v_P"] for x in cohort])):
            print(f"Port-Split vs {name} ({len(v)} cases): "
                  f"{sum(a < b for a,b in zip(v, quotes))} cheaper, "
                  f"{sum(a == b for a,b in zip(v, quotes))} tied")
    for method in ("Hub-Opt", "Port-Split", "PACE-Greedy", "OD-Freq", "Degree"):
        ratios = [objective(x, method) / costs(x)[0] for x in main]
        q1, med, q3 = quantiles(ratios, method="inclusive")
        ref = data["exp1_mincost"]["summary"]["all"][
            "hub_premium_pct" if method == "Hub-Opt" else method + "_cost_ratio"]
        check(math.isclose(med, 1 + ref["median"] / 100 if method == "Hub-Opt" else ref["median"]),
              method)
        below = sum(objective(x, method) < costs(x)[1] for x in main)
        lines.append(row("Site hubs" if method == "Hub-Opt" else method, f"{med:.2f}",
                         f"{q1:.2f}--{q3:.2f}", f"{mean(ratios):.2f}", f"{max(ratios):.2f}",
                         count(ratios.count(1), len(main)), DASH if method == "Hub-Opt" else
                         count(below, len(main))))
    d = data["compact_comparison"]
    index = unique(data["reliability_matrix"]["rows"],
                   lambda x: (pair(x["input"]), x["radius"], x["target"]))
    lower = []
    for x in d["rows"]:
        y = index[pair(x["input"]), d["radius_m"], x["target"]]
        check(x["input"] == y["input"] and x["cut"] == y["benchmark_model_I"] and
              x["cut"]["status"] == "optimal" and x["compact"]["status"] == "time_limit" and
              x["censoring_horizon_s"] == d["cap_s"], "Compact comparison inputs")
        lower.append(Fraction(x["speedup_lower_bound_exact"]))
        check(math.isclose(lower[-1], d["cap_s"] / x["cut"]["total_s"]), "Time bound")
    check(math.isclose(median(lower), d["stats"]["median_censored_pair_lower_bound"]),
          "Median time bound")
    # Round towards zero: rounding up could invalidate a strict lower bound.
    limit = math.floor(median(lower) * 100) / 100
    timings = []
    for k, name in (("cut", "Cutting planes"), ("compact", "Compact formulation")):
        times = [x[k]["total_s"] for x in d["rows"]]
        n = sum(x[k]["status"] == "optimal" for x in d["rows"])
        check(n == d["stats"][k]["certified"] and
              math.isclose(median(times), d["stats"][k]["median_observed_all_s"]), name)
        timings.append(row(name, count(n, len(times)), f"{min(times):.2f}",
                           f"{median(times):.2f}", f"{max(times):.2f}"))
    print(f"S3 compact: {len(lower)} matched pairs, median proof-time ratio > {limit:.2f}")
    return table("baselines", "Deployment heuristics and the compact reliability formulation.",
                 r"Panel A divides costs by the physical optimum. All four heuristics use the final deletion pass in Appendix~\ref{app:ports}. PACE-Greedy ranks sites on surviving routes and OD-Freq on fixed routes, both by trip weight per unit cost. Panel B includes preprocessing. "
                 rf"Using the {d['cap_s']}\,s limit for compact timeouts gives a median paired "
                 rf"compact-to-cutting-plane certification time ratio above {limit:.2f}.",
                 grid("lrrrrrr", panel(7, r"A. Physical cost ratios (90 cases at 20\,m)"),
                      row("Method", "Median", "Quartiles", "Mean", "Max.", "Optimal", "Below original hub"),
                      MID, *lines),
                 grid("lrrrr", panel(5, rf"B. Observed wall time for Model I "
                                      rf"({d['regime']}, $r={d['radius_m']}$\,m)"),
                      row("Formulation", "Certified", "Min. (s)", "Median (s)", "Max. (s)"), MID, *timings))


def generate(data):
    matrices = [data[n] for n in ("exp1_mincost", "exp3_radius", "exp2_maxcov_equal",
                                   "exp2_maxcov_gravity")]
    v = data["stats_core"]["verification"]
    check(all(len(d["rows"]) == d["scheduled"] == d["summary"]["all"]["joint"] and
              all(x["jointly_certified"] for x in d["rows"]) for d in matrices) and
          sum(d["scheduled"] for d in matrices) == v["fingerprinted_rows"] and
          not v["replay_errors"] and not v["bound_conflicts"], "Core verification")
    print(f"S1: jointly certified {[d['scheduled'] for d in matrices]}, "
          f"physical replays {v['physical_plan_replays'] + v['supplemental_physical_replays'] + v['enumeration_physical_replays']}")
    main = data["exp1_mincost"]["rows"]
    core = unique(main, pair)
    radius = single(x["spec"]["radius"] for x in main)
    order = [r["city"] for r in data["network_morphology"]["rows"]]
    cost, radial = cost_tables(data, order, radius)
    audit, spatial_index = spatial(data, core)
    return {"amsterdam": amsterdam(data, core, spatial_index),
            "cities": cities(data, radius, main), "cost": cost, "spatial": audit,
            "detour": detour(data, core, spatial_index),
            "reliability": reliability(data, core, order), "engine": engine(data, core),
            "radius": radial, "budget": budget(data, core), "baselines": baselines(data)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify existing files without writing")
    args = parser.parse_args()
    tables = generate(load_results())
    if args.check:
        check({p.stem for p in OUT.glob("*.tex")} == tables.keys(), "Unexpected or missing tables")
    else:
        OUT.mkdir(exist_ok=True)
    for name, text in tables.items():
        path = OUT / f"{name}.tex"
        check(text.count(rf"\label{{tab:{name}}}") == 1, f"Label mismatch in {name}")
        if args.check:
            check(path.read_bytes() == text.encode("utf-8"), f"Outdated table: {name}")
        else:
            path.write_text(text, encoding="utf-8")
    print(f"{'Checked' if args.check else 'Wrote'} {len(tables)} tables in {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
