# Running the public benchmark

The JSON files in `results/suite*/` contain the published measurements. Table and data-figure generators read those files directly. They do not run the solvers. The five production directories also contain research scripts for building inputs, solving cases and checking previous runs. Some of those scripts depend on historical files outside this release.

## Environment and import check

Start in the repository root of a writable working copy. Use CPython 3.12, a C11 compiler and the solver dependencies in `requirements.txt` (including PuLP 3.3.2 with an executable CBC). Keep Python assertions enabled. Urban cases additionally require the offline PROJ command `proj` on `PATH` for UTM coordinates. Synthetic grids do not use PROJ. Use Linux for the production drivers. Some depend on `fork`, process groups, CPU affinity or Linux host counters.

```sh
export PACE_BASE="$(pwd -P)"
export PYTHONPATH="$PACE_BASE"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 BLIS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
export PYTHONHASHSEED=0
python3 -B - <<'PY'
from verification.smoke_production_solver import compile_all_c_libs, verify_five_suite_imports
compile_all_c_libs()
verify_five_suite_imports()
PY
```

This builds missing shared libraries beside their sources and imports the five entry points in separate processes. Start with a clean build when changing architecture or native sources. Invoking `python3 verification/smoke_production_solver.py` directly also solves a grid case and, when `proj` is available, a Winterswijk case.

`PACE_BASE` points to the directory containing `data/`, `pace_opt/`, `shared_modules/` and `suites/`. Suites 2 and 4 default to this directory relative to their source files. The other suites use the root on `PYTHONPATH`. Run each suite in a fresh interpreter from its own directory. Names such as `production`, `engine` and `finite` occur in multiple suites. Keep the archived results read-only.

The root-level `pilot_full_cities.py` provides graph builders used by the suites. Running its old pilot workflow directly requires the separate `full_city_report.py`, which is absent. Neither that pilot nor its report is needed for the input check below.

## What can be rerun

**1. Core, `suites/suite1_core/`.** The two files in `reproduce/` contain the fields used by the production and assembly scripts. `reference.json` supplies 290 case specifications, graph, OD and cost hashes, prescribed budgets and historical validation intervals. Each of the 80 budget cases runs with both equal and gravity weights, giving 370 jobs. `prior_composite.json` supplies the earlier equal-weight certificates, one minimum-cost comparison, deterministic replay records and cluster counts. A null coverage value means the earlier run left that optimum unresolved. Historical plans do not initialize the solvers.

For a full Linux rerun, complete the environment and import check above. Start in a clean working copy with no earlier case outputs. The main driver uses 20 workers. Run the following commands in order.

```sh
(
  set -e
  cd "$PACE_BASE/suites/suite1_core"
  mkdir -p cases scratch
  c++ -std=c++17 -O3 -fPIC -shared separator.cc -o separators.so
  python3 -B production.py
  python3 -B morphology.py
  python3 -B supplement.py
  python3 -B enumerate_budget.py
  python3 -B assemble.py
)
```

The two follow-up stages check small examples and attempt to certify any remaining open budget models. Assembly reads their outputs and writes reports and a local checksum file in the suite directory. Keep the generated `host_load.json` private because it records machine and interpreter details.

**2. Spatial, `suites/suite2_spatial/`.** From the repository root after the environment setup, replay one published plan or add `--solve` to optimize the same case on Linux. Use a short working path without spaces for CBC.

```sh
(
  cd "$PACE_BASE/suites/suite2_spatial" || exit 1
  mkdir -p tmp
  export TMPDIR="$PWD/tmp"
  python3 -B public_case.py
  python3 -B public_case.py --solve
)
```

The default is Amsterdam, Prox, heterogeneous costs, seed 20261130, a 20 m footprint and 20 m cluster absorption. The script checks the released input records against `SHA256SUMS`, rebuilds the graphs, 25 OD pairs and costs, and verifies the stored plans by reachability. The archived plan costs 54 and misses five physical OD pairs. Its recorded additions cost 5 and cover all 25 together with the original plan. The separate physical optimum costs 37 and leaves 18 pairs open on the hub graph. OD indices in the JSON output start at zero.

Choose any matrix case with `--city`, `--regime Prox|Esc`, `--kind edge|absorb|nearest|both` and `--radius`. Use 15, 20, 30 or 50 m for edge or absorb and 0 for snapping. Replay alone checks feasibility and cost, without proving optimality again. The optional solve uses the primary 180 s cap and a separate 180 s cap for repair if needed. Inspect `fresh_cell` and `same_plan` in stdout. Tied optima can have different sites and repair costs. Neither command overwrites the published results.

This single-case workflow uses the public Suite 1 and Suite 2 records. The historical 20-worker preflight, supplemental runs, structural probes and delivery checks still require separate source snapshots, logs and reference files. They are outside this workflow.

**3. Reliability, `suites/suite3_reliability/`.** The five graphs and `city_screen.json` supply the city inputs and reference hashes. On Linux, `python3 production.py --workers 20` checks CBC 2.10.3, calls GCC, samples `/proc` and writes to `scratch/` and `outputs/`, including `outputs/cells/`. This driver produces raw cell and timing records. The release does not include a complete pipeline for repackaging them as the published aggregate JSON files.

**4. Detour, `suites/suite4_detour/`.** After the native build and environment setup above, run the following commands in a fresh, writable Suite 4 directory with `proj` on `PATH`. The two production commands run the full workloads. For an input-only check, stop after the first command.

```sh
python3 inputs.py
python3 finite.py
python3 run.py --mode core --workers 14
python3 run.py --mode rel --workers 6
```

`inputs.py` builds the local cache from the five shared GraphML files, checks the ten heterogeneous OD and cost baselines against the 20 m edge rows of `results/suite2_spatial/spatial_matrix_v4.json`, and checks the reliability inputs against the Suite 3 city screen. No separate Suite 2 run is needed. Use only the pickle files generated locally in this run.

Inspect `cells/` for timeouts before assembly. For unresolved unrestricted cases, `python3 unrestricted.py Manhattan,Prox,Q` illustrates the comma-separated city, workload and representation arguments. Pass the cases needing a topological solve, then run `python3 certify.py`. For a spatial case without a topological certificate, the selected sites come from the matching published Suite 2 row. Certification requires equality with the first-pass lower bound and independent replay. The archived Rotterdam Prox absorption case closed at 82 this way. If the Manhattan Prox hub case at factor 2.00 remains open, first generate its unrestricted topological seed, then run `python3 refine.py` followed by `python3 fractional.py` if further tightening is needed. Other unresolved cases may prevent completion.

Run `python3 assemble.py` after all required certificates are present. It checks 250 core cases, 150 conditional repairs and 40 reliability cases, compares 50 unrestricted costs with Suite 2 and 20 with Suite 1, and writes local reports under `suites/suite4_detour/`. Fresh references hash the public matrices actually read. The archived references hash individual historical case files. Equal-cost plans may differ in leakage and repair cost.

**5. Engine, `suites/suite5_engine/`.** `inputs.json` is included next to `batch.py` and `assemble_v4.py`. Its 30 ablation and 33 scaling specifications define 279 timed runs. The following check builds all 63 inputs with PROJ, or just the nine grids if PROJ is absent. It does not solve them.

```sh
(
  cd "$PACE_BASE/suites/suite5_engine" || exit 1
  python3 -B - <<'PY'
from shutil import which
from batch import Case, HERE, digest, make_input, read
rows = read(HERE / "inputs.json")["rows"]
grids = [r for r in rows if r["spec"]["grid_n"] is not None]
assert (len(rows), len(grids)) == (63, 9)
inputs = rows if which("proj") else grids
for r in inputs:
    case = Case(**r["spec"])
    _, queries, costs, top = make_input(case)
    for k in ("sites", "ports", "P_vertices", "P_arcs", "nodes", "graphml_sha256"):
        assert top.get(k) == r["topology"].get(k)
    assert case.key == r["id"]
    assert digest(queries) == r["od_sha256"]
    assert digest(costs) == r["costs_sha256"]
print(len(inputs), "inputs verified")
PY
)
```

The 54 urban inputs need PROJ. A fresh `batch.py` run requires Linux, GCC, readable CPU topology under `/sys`, and at least 18 distinct physical cores available to the process. It skips two cores, pins 16 workers and checks background load. Prepare empty `cases/` and writable `scratch/` **inside the suite directory**. Stage the released `results/suite5_engine/verification.json` there as `verification.json` for the preflight check. This is archived evidence. The standalone `verify.py` writes a shorter file under the same name without the required `discrepancies` field. Run it separately. Direct engine calls need `PACE_CBC_TMPDIR` set to an existing writable directory.

`assemble_v4.py` reads the fresh host log and all 279 case files. The separate `audit_v4.py` has its 51 input specifications in `audit_inputs.json`, but the original `shared_modules/polyhedral/` source and log bundle is absent. Archive sealing and raw-log checks require the original delivery layout. The published aggregates alone cannot reproduce them. Timing and the returned plan among tied optima can vary across runs.
