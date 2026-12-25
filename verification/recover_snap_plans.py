"""Optional Linux recovery of all finite snap orders in a fresh Suite 4 copy.

Prepare lengths.so and run inputs.py first, as described in RUNNING.md.
Use only the cache created by that command. The routine intentionally refuses
to reuse completed cells. Tied optima may depend on the solver environment.
"""
import argparse
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ["PACE_BASE"] = str(ROOT)
sys.path.insert(0, str(ROOT / "suites/suite4_detour"))
import inputs
import run


def recover(pair):
    # Keep the site list and the generated cuts as warm starts in the original order.
    # run.chain saves the hashes of both lists, so an equal-cost substitution fails.
    run.THETAS = (115, 130, 150, 200)
    city, regime = pair
    run.chain((city, regime, "snap"))
    return [json.loads((inputs.WORK / "cells" / (run.key(city, regime, "snap", t)+".json")).read_bytes())
            for t in run.THETAS]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, choices=range(1, 11), default=10)
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("Run without -O to enable solver and identity checks.")
    cache, cells = inputs.WORK / "cache", inputs.WORK / "cells"
    if not cache.is_dir() or any(cache.glob("*_state.pkl")) or cells.exists():
        raise SystemExit("Use a fresh copy just after inputs.py. Existing runs are never overwritten.")
    cells.mkdir()
    tmp = inputs.WORK / "tmp"
    tmp.mkdir(exist_ok=True)
    os.environ["PACE_CBC_TMPDIR"] = os.environ["TMPDIR"] = str(tmp)
    matrix = ROOT / "results/suite4_detour/detour_matrix_v4.json"
    frozen = json.loads(matrix.read_bytes())["rows"]
    pairs = [(city, regime) for city in inputs.CITIES for regime in ("Prox", "Esc")]
    with ProcessPoolExecutor(args.workers) as pool:
        results = [row for group in pool.map(recover, pairs) for row in group]
    assert len(results) == 40
    for r in results:
        fields = ("city", "workload", "representation", "theta")
        key = tuple(r[k] for k in fields)
        archived, = (x for x in frozen if tuple(x[k] for k in fields) == key)
        for field in ("graphml_sha256", "OD_sha256", "costs_sha256", "baseline_distances_mm",
                      "limits_mm", "seed", "radius_m", "plan_sha256", "repair_sha256", "plan_size",
                      "physical_leaks", "independent_model_replay_leaks", "repaired_physical_leaks",
                      "net_cost"):
            assert r[field] == archived[field], (key, field)
        for kind in ("solve", "repair"):
            assert r[kind]["status"] == "optimal"
            assert r[kind]["objective"] == r[kind]["lower_bound"] == archived[kind]["objective"]
    print("All 40 finite snap orders and additions match the archived hashes and costs.")


if __name__ == "__main__":
    main()
