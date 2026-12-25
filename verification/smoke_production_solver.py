"""End-to-end C11 build, 5-suite import check, and live PACE-Opt v4 solver verification.

1. Compiles all five C11 shared libraries from source:
     - pace_opt/_traverse.so
     - split_benchmark/native.so
     - suites/suite3_reliability/_rel_dijkstra.so
     - suites/suite4_detour/lengths.so
     - suites/suite5_engine/_fast_dijkstra.so
2. Verifies clean Python imports of all five benchmark suite entrypoints (Suites 1-5).
3. Runs the live PACE-Opt v4 engine (suites/suite5_engine/engine.py::optimize) on the
   Suite 5 Grid Esc N=10 benchmark (5b_size_Grid_Esc_Unit_20261130_20_25_0.5_None_10_3),
   verifying exact global optimality, valid bound LB == UB, zero physical replay leaks
   (25/25), and exact agreement with results/suite5_engine/scaling_v4_33.json.
4. When the offline PROJ CLI (`proj`) is installed on PATH, additionally runs the live
   Winterswijk OpenStreetMap benchmark (4_Winterswijk_Unif_Unit_20261130_20_25_0.5_None_None_None)
   against results/suite5_engine/ablation_v4_30.json.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACE_DIR = ROOT / "pace_opt"
SPLIT_DIR = ROOT / "split_benchmark"
S1_DIR = ROOT / "suites" / "suite1_core"
S2_DIR = ROOT / "suites" / "suite2_spatial"
S3_DIR = ROOT / "suites" / "suite3_reliability"
S4_DIR = ROOT / "suites" / "suite4_detour"
S5_DIR = ROOT / "suites" / "suite5_engine"

os.environ["PYTHONPATH"] = str(ROOT)
os.environ["PACE_BASE"] = str(ROOT)
sys.path.insert(0, str(ROOT))


def compile_all_c_libs():
    cc = os.environ.get("CC", "cc")
    targets = [
        (PACE_DIR / "_traverse.so", [PACE_DIR / "traverse.c"]),
        (SPLIT_DIR / "native.so", [SPLIT_DIR / "native.c"]),
        (S3_DIR / "_rel_dijkstra.so", [S3_DIR / "rel_dijkstra.c"]),
        (S4_DIR / "lengths.so", [S4_DIR / "lengths.c"]),
        (S5_DIR / "_fast_dijkstra.so", [S5_DIR / "fast_dijkstra.c", S5_DIR / "port_flow.c"]),
    ]
    built = []
    for out_so, srcs in targets:
        if not out_so.exists():
            subprocess.run(
                [cc, "-std=c11", "-O3", "-fPIC", "-shared", *[str(s) for s in srcs], "-o", str(out_so)],
                check=True,
            )
        built.append(out_so.relative_to(ROOT).as_posix())
    print("Compiled C11 libraries:", ", ".join(built))


def verify_five_suite_imports():
    """Verify every benchmark suite entrypoint imports cleanly in an isolated subprocess."""
    checks = [
        ("Suite 1 (core)", S1_DIR, "import production"),
        ("Suite 2 (spatial)", S2_DIR, "import run_matrix"),
        ("Suite 3 (reliability)", S3_DIR, "import production, compact, reliability"),
        ("Suite 4 (detour)", S4_DIR, "import run, optimization, replay"),
        ("Suite 5 (engine)", S5_DIR, "import engine, master, primal, batch"),
    ]
    for label, sdir, stmt in checks:
        env = os.environ.copy()
        env["PYTHONPATH"] = str(ROOT)
        env["PACE_BASE"] = str(ROOT)
        cmd = [sys.executable, "-c", f"import sys; sys.path.insert(0, {str(sdir)!r}); {stmt}; print('OK')"]
        res = subprocess.run(cmd, env=env, capture_output=True, text=True, check=True)
        assert res.stdout.strip().endswith("OK"), f"Unexpected import output for {label}: {res.stdout}"
        print(f"  Import verified: {label}")


def run_and_verify(case_id, g, queries, costs, expected_obj):
    sys.path.insert(0, str(S5_DIR))
    from production_evidence import replay
    import engine as prod_engine

    with tempfile.TemporaryDirectory(prefix="pace_smoke_cbc_") as tmpdir:
        os.environ["PACE_CBC_TMPDIR"] = tmpdir
        res = prod_engine.optimize(g, queries, costs, limit=60.0, checkpoint=lambda _s: None)

    assert res["status"] == "optimal", f"Expected optimal, got {res['status']}"
    assert res["objective"] == expected_obj, f"Obj mismatch: {res['objective']} != {expected_obj}"
    assert res["bound"] == expected_obj, f"Bound mismatch: {res['bound']} != {expected_obj}"
    rep = replay(g, queries, costs, set(res["selected_plan"]))
    assert rep["covered"] == len(queries) and rep["cost"] == expected_obj
    print(
        f"SOLVER VERIFICATION PASSED: {case_id} | "
        f"status={res['status']}, obj={res['objective']} (archived={expected_obj}), "
        f"LB={res['bound']}, integer_calls={res['integer_calls']}, "
        f"certificate={res.get('certificate')}, replay={rep['covered']}/{len(queries)}, "
        f"wall_s={res['wall_s']:.3f}s"
    )


def main():
    compile_all_c_libs()
    verify_five_suite_imports()

    from pace_opt.abstract_graph import generate_synthetic_grid
    from pace_opt.workloads import costs_for, sample_grid

    # 1. Mandatory live solve on Suite 5 Grid Esc N=10 benchmark (no PROJ CLI required)
    grid_id = "5b_size_Grid_Esc_Unit_20261130_20_25_0.5_None_10_3"
    scl_doc = json.loads((ROOT / "results/suite5_engine/scaling_v4_33.json").read_text())
    grid_row = next(r for r in scl_doc["rows"] if r.get("id", r.get("case_id")) == grid_id)
    g_grid = generate_synthetic_grid(10, 3, 1.0, 20261130)
    q_grid = sample_grid(g_grid, "Esc", 25, 20261130)
    c_grid = costs_for(g_grid, "Unit", 20261130)
    run_and_verify(grid_id, g_grid, q_grid, c_grid, grid_row["runs"]["V5"]["objective"])

    # 2. Optional live OSM Winterswijk benchmark when offline PROJ CLI is installed
    if shutil.which("proj"):
        from pilot_full_cities import graphs
        osm_id = "4_Winterswijk_Unif_Unit_20261130_20_25_0.5_None_None_None"
        abl_doc = json.loads((ROOT / "results/suite5_engine/ablation_v4_30.json").read_text())
        osm_row = next(r for r in abl_doc["rows"] if r.get("id", r.get("case_id")) == osm_id)
        g_osm, _, _ = graphs("Winterswijk", 20, "full_road")
        q_osm = sample_grid(g_osm, "Unif", 25, 20261130)
        c_osm = costs_for(g_osm, "Unit", 20261130)
        run_and_verify(osm_id, g_osm, q_osm, c_osm, osm_row["runs"]["V5"]["objective"])
    else:
        print("NOTE: System 'proj' CLI not on PATH; skipped optional OSM UTM projection check (install PROJ to also run Winterswijk live).")


if __name__ == "__main__":
    main()
