# When can a traffic sensor site be represented by a single road vertex?

A single purchase can activate several observation points. To test whether the map also gives drivers a new turn, we keep the price and trip list fixed and replay each plan on the original directed roads.

This repository accompanies the research manuscript and contains the five street networks, benchmark records, solver code, finite checks and editable graphics. Start with the published results to reproduce the exhibits. See [Running the benchmark](RUNNING.md) for individual solvers, dependencies and limits of the original Linux batch workflows.

## Reproduce the central example

The Amsterdam Prox case uses 25 trips, seed 20261130, heterogeneous prices and a 20 m sensor radius. A physical plan costs 37. On the hub map it leaves 18 trips uncovered. Optimizing on the hub map costs 65. An intersection-cluster plan at 20 m costs 54, misses five trips on the original graph and costs 59 after repair. Another optimal cluster plan at the same initial price costs 62 after repair.

- [Local geometry and plans](results/suite2_spatial/fig1_amsterdam_v4.json) give two separate controls on trip 12. The example on the S115 is trip 20. Stored OD indices start at zero.
- [Replay or solve a spatial case](RUNNING.md#what-can-be-rerun) with the original roads, trip list, site prices and purchased sites.
- The 100 spatial records include the sites and additions. Some cost and distance records retain only their hashes, counts and objective values. For Amsterdam we recovered the second list and additions by repeating the original S4 sequence. The hashes of both lists match the saved record. Other runs may select different tied optima.
- [Matched comparisons](tables/generate_tables.py) cross-check shared benchmark inputs and distinguish the optimal price from the sites returned among ties.

## Check the release

Run from the root of a clean, writable copy. Verify the manifest before regenerating files. Python 3.9 or later suffices for the following checks. Use Python 3.12 for solver and figure workflows.

```sh
shasum -a 256 -c SHA256SUMS
python3 verification/check_quotients.py
python3 verification/check_single_merge.py
python3 verification/check_theorem6.py
python3 -W error tables/generate_tables.py --check
```

The three verification programs check owner-set contractions, single-merge counterexamples and reductions, and distance, reliability and certificate regressions. These are finite checks of the mathematical constructions. They do not run the city experiments. The last script verifies ten generated LaTeX tables and reports the matched comparisons. Omit `--check` to regenerate those tables. The remaining [contraction rules](tables/rules.tex) summarize the analytical results.

## Build and test the solver

Install the dependencies in an isolated environment. The smoke test needs a C11 compiler and CBC through PuLP. Install the PROJ command-line utilities for the urban case. The test compiles five libraries, imports all five suites in separate processes and solves Grid Esc with side length 10. With `proj` available it also solves the Winterswijk case. Both are compared with their stored optima and checked by physical replay.

```sh
python3 -m pip install -r requirements.txt
python3 verification/smoke_production_solver.py
```

## Replay the two Amsterdam orders

With the Python dependencies and PROJ installed, run `python3 -B verification/check_amsterdam_tie.py`. The script verifies the two network representations, trip and price data, the four site-list hashes and the published bounds, and independently checks coverage by graph search. Both 38-site plans cost 54. One needs three further sites costing 5 and the other needs six costing 8. A separate search branches on the sites along each surviving route and rules out repairs at budgets 4 and 7. The two initial optimum certificates come from the published records.

## Check distance rounding

With the core dependencies and offline PROJ installed, run `python3 -B verification/check_snap_rounding.py`. It rebuilds the five networks, checks every trip against the [published ledger](results/suite4_detour/rounding/replay.json) and verifies both the plans and the lower bounds without invoking a solver.

We held the physical trip limits fixed and changed how the snapped map measures distance. In all 40 finite cases, the archived order is optimal both when rounding each road once and when summing its rounded pieces. Coverage agrees on all 1,000 checks, including the 263 previously undecided. Of 439 finite residual distances, 394 change by up to 14 mm. The smallest remaining margin under piecewise rounding is 3,139 mm. Returning the same sensors to their physical ports exposes 601 misses before repair. The [certificate guide](results/suite4_detour/rounding/README.md) explains the bounds and [optional recovery run](RUNNING.md#recover-the-finite-snap-orders).

## Rebuild the figures

Figure 1 combines original road geometry and a schematic Blender render. The PNG is included. To rerender it, run `blender --background --python figure_sources/render_fig1a_gantry.py` with Blender 5.2. The [editable PowerPoint diagrams](figure_sources/pptx_sources) for Figures 2 and 3 contain native text, nodes and connectors. Export from the included source with LibreOffice (`soffice` on PATH). The chart scripts prefer Arial, with a fallback on systems without it. Font metrics and PDF metadata can vary by system.

```sh
python3 figure_sources/build_fig01_amsterdam.py
python3 figure_sources/build_pptx_diagrams.py
python3 figure_sources/build_data_figures.py
python3 figure_sources/audit_pdf_figures.py
```

## Evidence by experiment

| Records | Question | Comparisons |
|---|---|---|
| [S1](results/suite1_core) | What does the hub assumption cost? | 90 primary cases, 120 radius cases with 30 repeats, 80 budgets under each of two weightings |
| [S2](results/suite2_spatial) | What will it cost to retain the selected sites? | 100 spatial plans, 99 certified initial optima and 100 certified minimum additions |
| [S3](results/suite3_reliability) | How often do repeated readings matter? | 55 of 72 model costs certified, 19 certified independent designs replayed under shared failure |
| [S4](results/suite4_detour) | Does a short distance allowance protect the decision? | 250 model costs, 150 repairs, 40 independent designs with shared-site checks |
| [S5](results/suite5_engine) | How much can be proved within a fixed time? | 180 ablation runs and 99 scaling runs |

Trips, costs, cutoffs and reading probabilities are benchmark inputs. No vehicle traces or field performance data are used. The recorded solver timings are observations on the original host. Repeating a solve may return a different optimum or a different completion time.

## Attribution

The [five GraphML extracts](data/cities) are © OpenStreetMap contributors, under the [Open Database License](https://www.openstreetmap.org/copyright), via the CoarseningFIP benchmark of [van Droffelaar and colleagues](https://doi.org/10.1007/s41109-024-00689-1). See [LICENSE](LICENSE) for the MIT terms for code and the data attribution.
