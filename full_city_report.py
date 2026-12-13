"""Check a completed full-city pilot and write a compact English summary.

This optional historical workflow is separate from the five article suites.
The JSON and its recorded build information are read-only inputs.
"""
from pathlib import Path
import json

from pilot_full_cities import METHODS, instances


def validate(data):
    observed = set()
    for r in data["rows"]:
        fixed = r["budget"] if r["cohort"] == "multiport_archive" and r["city"] == "Rotterdam" else None
        spec = (r["city"], r["radius_m"], r["cohort"], r["regime"], r["cost"], fixed)
        assert spec not in observed
        observed.add(spec)
        if fixed is None:
            assert r["eligible_min_count"] == data["queries"]
            phys = r["physical_min_cost"]
            assert r["budget"] == max(1, round(phys["best_feasible_incumbent"]/2))
            assert r["budget_source"] == ("half_incumbent" if r["z_P"] is None else "half_exact_zP")
            assert r["price"] is None or (r["z_P"] is not None and r["z_Q"] is not None)
        else:
            assert r["budget_source"] == "fixed"
        for mode, runs in r["methods"].items():
            assert set(runs) == set(METHODS)
            for method, item in runs.items():
                assert item["status"] in ("time_limit", "optimal", "heuristic"), (spec, mode, method, item)
                assert item["wall_s"] >= 0
                assert abs(sum(item["bottleneck"]["phase_seconds"].values())-item["wall_s"]) < .01
                if mode == "max_cov" and item.get("objective") is not None:
                    assert 0 <= item["objective"] <= r["max_interceptable"]
                if item["status"] == "optimal":
                    assert item["optimal_value"] == item["bound"] == item["objective"]
                assert "selected_plan" not in item
        if r["price"] is not None:
            assert r["z_Q"] >= r["z_P"] > 0 and r["price"] == r["z_Q"]/r["z_P"]
        if r["Phi_Q"] is not None and r["Phi_P"] is not None:
            hub = r["methods"]["max_cov"]["Hub-Opt"]["physical_coverage"]
            assert r["Phi_Q"] <= hub <= r["Phi_P"]
    assert len(observed) == data["expected_rows"] and observed == set(instances())


def render(src):
    if not __debug__:
        raise SystemExit("Run with Python assertions enabled")
    src = Path(src)
    data = json.loads(src.read_text(encoding="utf-8"))
    if data["status"] != "finished":
        raise ValueError("Pilot run is incomplete")
    validate(data)
    rows = data["rows"]
    runs = [run for row in rows for methods in row["methods"].values()
            for run in methods.values()]
    repairs = sum(row["recourse"] is not None for row in rows)
    assert len(runs) + repairs == data["completed_method_runs"]
    lines = [
        "# Full-city pilot",
        "",
        "This exploratory pilot is separate from the article comparisons.",
        "",
        f"Seed {data['seed']}. Each of the {len(rows)} inputs has "
        f"{data['queries']} trips. There are {len(runs)} method runs and "
        f"{repairs} follow-up evaluations. The method runs include "
        f"{sum(r['status'] == 'time_limit' for r in runs)} time limits.",
        "",
        "P denotes the physical network and Q the hub network. The two cost "
        "columns report certified minima. The two coverage columns report "
        "certified maxima at budget B. A dash means that the value was not "
        "computed or was not certified. See the JSON for bounds and statuses.",
        "",
        "| City | Radius (m) | Cohort | Trips | Price | Cost P | Cost Q | B | Coverage P | Coverage Q |",
        "|---|---:|---|---|---|---:|---:|---:|---:|---:|",
    ]
    keys = ("city", "radius_m", "cohort", "regime", "cost", "z_P", "z_Q",
            "budget", "Phi_P", "Phi_Q")
    for r in rows:
        values = ["—" if r[key] is None else str(r[key]) for key in keys]
        lines.append("| " + " | ".join(values) + " |")
    report = src.with_suffix(".md")
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    render(Path(__file__).resolve().parent / "results/full_city_pilot.json")
