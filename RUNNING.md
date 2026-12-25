# Running the public benchmark

The JSON files in `results/suite*/` contain the recorded measurements. The table generator reads these files and the follow-up evidence in `verification/`. The [figure scripts](figure_sources/README.md) use frozen copies of the relevant inputs; verify them with `(cd figure_sources && shasum -a 256 -c inputs.sha256)`. They do not run the solvers. The five production directories also contain research scripts for building inputs, solving cases and checking previous runs. Some of those scripts depend on historical files outside this release.

Three kinds of digest serve different purposes. Check this distribution against `SHA256SUMS`. The source digests inside the historical logs identify files used at run time. For example, S3 records `443e23818a50` for `production.py` and S4 records `d8fc41a6de61` for `optimization.py` (prefixes). The distributed scripts include release adaptations and have different digests. Input and site-list digests match individual cases and detect changes of plan, even at the same price. The S4 `rounding/` files are subsequent evidence alongside the original matrix.

The public S5 host log omits background process names. It retains all CPU values, their order and all 247 samples. Fresh S1, S3 and S5 runs can record local paths, host details or other process information. Review generated logs for identifying fields before sharing them.

## Independent checks

The [release guide](README.md) gives commands for reconstructing the article tables and figures and exercising the mathematical claims. From the repository root after installing the Python dependencies and offline PROJ, `python3 -B verification/replay_spatial.py` checks all 100 selected plans on the released maps. It reconstructs coverage and checks costs using the original lists and additions. It does not run optimization or require the full production environment.

Run `python3 -B verification/check_pricing.py` to check the stored solver input digests and the pricing analysis without a native build. The checker verifies 35 raw files against the hashes in [the S5 audit](results/suite5_engine/polyhedral_pricing_audit_v4.json). These are 33 timing and pricing records, one small-support record and one finite-check record. It then enumerates reachable pairs of vertices and supports of size at most three on the 51 configurations (37 on urban networks and 14 on synthetic grids), using a queue independently of the original traversal order. The nine unresolved follow-up checks concern fractional pricing. Integer verification and the finite-distance replay use separate procedures.

## Amsterdam site lists and prices

Run `python3 -B verification/check_amsterdam_tie.py` from the root. The [list file](verification/amsterdam_orders.json) supplies the S1 parent and two subsets, plus a different optimum obtained during verification. A new solve can return a different site list at the same cost. The first new solve here reproduced the value 65 with 42 sites, while the [S1 row](results/suite1_core/exp1_mincost_v4.json) specified 44. The S2 and S4 hub solutions also differ from S1.

We recovered the historical 44-site selection by searching cost-65 solutions of the path constraints. Linear programming reduced the candidate pool, additional surviving routes restricted the search, and the stored SHA-256 of the sorted site identifiers selected the matching list. This was a search for one archived witness. It did not enumerate all ties. The verifier only needs the published list. It checks the graph, trip, price and site digests, and replays both physical and hub coverage. On the physical graph a site whose individual removal restores a route is required in every feasible subset. Testing extensions of these sites through the claimed price proves the two subset optima. The two S1 subsets have the same cost but different recorded digests. The script also repeats greedy deletion. The additional 42-site solution is a separate observation and never enters the S1 aggregate statistics.

The [price certificates](verification/amsterdam_prices.json) use triples of a zero-based trip index, a positive integer numerator and a vertex sequence. Each map has a common denominator. The verifier checks every directed arc and charges each site at most once per route. On the absorption map it exempts both trip endpoints. Total path weights of 37, 643/10 and 54 imply integer lower bounds of 37 on the physical graph, 65 on the hub graph and 54 after absorption. The corresponding feasible plans attain all three. For the two absorption optima the verifier also branches on physical routes to rule out repairs below five and eight units.

To regenerate path weights after building the native libraries, install `highspy==1.16.1` and run `python3 -B verification/generate_amsterdam_bounds.py amsterdam-rebuilt.json` with a new output name. Compare with `verification/amsterdam_prices.json`. A different LP basis can produce different weights. The supplied certificate needs no optimization software for verification.

## Additional cost bounds

The later optimizations have no bearing on the original solver timings or counts. No recorded cost, coverage result or timing in `results/` has been replaced. All indices in the route files start at zero. Run the following checks from the repository root.

```sh
python3 -B verification/check_spatial_bound.py
python3 -B verification/check_reliability.py
python3 -B verification/independent_tree.py
python3 -B verification/reliability_comparison.py
```

For Rotterdam Prox at a grouping distance of 50 m, the edge-drop run in S2 ended with a cost between 174 and 179. Its plan still appears in the original 100-plan replay. The separate [certificate](verification/rotterdam_edge.json) supplies a 91-site design at 176, feasible on both the grouped and physical graphs. Nonnegative weights on 327 routes sum to 351/2. No site carries more weight than its price. This rules out every integer price below 176, and no addition is needed. The article uses this plan in the completed spatial comparison. To regenerate the certificate after the native build described below, install `highspy==1.16.1` and run `python3 -B verification/generate_spatial_bound.py rotterdam-rebuilt.json` with a new output name. Use `python3 -B verification/check_spatial_bound.py --candidate rotterdam-rebuilt.json` to verify the new file.

The [reliability guide](verification/reliability/README.md) describes the 17 plans and their complete lower-bound evidence. Both checkers use the graph generator, with separate code for the bounds and replay. No native build, branch-and-bound run or LP solver is needed for either check. To inspect the Amsterdam shared-outcome hub price alone, use `python3 -B verification/check_reliability.py --case 10` and `python3 -B verification/independent_tree.py 10`. The second command returns a JSON line with the lowest rational bound and four sets of replay checks.

## Environment and import check

Start in the repository root of a writable working copy. Use CPython 3.12, a C11 compiler and the solver dependencies in `requirements.txt` (including PuLP 3.3.2 with an executable CBC). Keep Python assertions enabled. Urban cases additionally require the offline PROJ command `proj` on `PATH` for UTM coordinates. Synthetic grids do not use PROJ. Use Linux for the production drivers. Some depend on `fork`, process groups, CPU affinity or Linux host counters.

Use the per-command warning settings in the [README](README.md). A global `-W error` can turn PuLP 3.3.2 migration notices into solver exceptions. With CPython 3.12.14 and PyMuPDF 2.2 on macOS it also caused a native import failure before any PDF was read. The figure audit still enforces font, geometry, source and resolution checks.

The full-city pilot and the S1 and S5 process wrappers let a solver child exit once it has reported a result or an exception. Sending a further signal at this point could mask the child's response on macOS. Pending solves remain subject to the original deadlines. The published timings come from the archived runs.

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

The older `pilot_five_cities.py` pilot checks the multiport cohorts in `data/cities/manifest.json` at 20 m. These are separate from the full-road cohorts used for the article. The main workflow imports its topology builder. The root-level `pilot_full_cities.py` provides graph builders used by the suites. Running it directly launches a separate historical pilot. The [public report writer](full_city_report.py) validates its completed JSON and writes an English summary alongside it without changing the recorded data. Neither pilot is needed for the article checks. Work in a fresh copy and inspect local host information in generated logs before sharing them.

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

### Recover the finite snap orders

For the distance sensitivity check alone, run `python3 -B verification/check_snap_rounding.py` at the repository root. It first verifies the inputs and all common-path certificates and then checks the resulting ledger against the release. Append `--json` to emit a freshly computed ledger instead. The [data and proof guide](results/suite4_detour/rounding/README.md) describes the fields. This verification needs no solver run or compiled library.

To repeat the optimization used to recover the lists, start in a **separate, fresh Linux copy** with the environment above. Only the Suite 4 library is needed. Run from the root.

```sh
( cd suites/suite4_detour &&
  gcc -std=c11 -O3 -Wall -Wextra -Werror -fPIC -shared lengths.c -o lengths.so &&
  python3 -B inputs.py )
python3 -B verification/recover_snap_plans.py --workers 10
```

This replays the original warm starts in order of increasing allowance for each city and workload, using the whole-road convention. It also solves the physical repairs. The driver compares the site and addition hashes, costs, physical misses and inputs with the unchanged matrix. The 40 recovered plans and their additions are included in the certificates. A different optimal list on a later run fails the identity check even if its price is correct. Keep only cache files generated in that copy. The driver refuses existing cells or cached solver states.

The recovery used x86-64 Linux, CPython 3.12.3, NumPy 1.26.4, PROJ 9.4.0, GCC 13.3.0, PuLP 3.3.2 and single-threaded CBC (SHA-256 `2e17077752aa52b06385ad248c9e90bb4f1ce34038c34c94e1012ca6adea5cc7`). The limit was 180 seconds per solve, including a separate allowance for repair. The alternate price proof in the checker is independent of these solver settings.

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

The historical `assemble_v4.py` reads the fresh host log and all 279 case files. The separate historical `audit_v4.py` expects the original source tree and sealing manifest. For this release use [the self-contained checker](verification/check_pricing.py), the 51 input specifications in `audit_inputs.json` and the [35 archived records](verification/pricing_records). The counts can be verified without repeating the timed fractional searches or the original archive sealing step. Timing and the returned plan among tied optima can vary across runs.
