# How road network simplification affects the cost and coverage of traffic sensor deployments

This supplement accompanies the research manuscript by Zixi Wang and Weimin Wu. It contains the five directed road networks, experimental records, solvers, verification programs and editable figures. [Running the benchmark](RUNNING.md) describes the environment, individual solvers and the limits of the historical Linux workflows. The [online supplement](online.pdf) presents Figure S1. Its [LaTeX file](online.tex) compiles independently with pdfLaTeX.

A sensor site may cover several roads. The models use the same sites, prices and trips while changing where vehicles can travel or where a sensor is credited with observing them. Replay evaluates the selected sites on the original directed roads. Repair retains those sites and minimizes the cost of additional installations.

## The Amsterdam comparison

For the 25 Prox pairs in Amsterdam, use seed 20261130, heterogeneous prices and a 20 m footprint. The physical optimum costs 37. Connecting each site's ports through a hub raises the minimum to 65. [Figure 2](figures/fig02_amsterdam.pdf) traces OD pair 12 through two different changes to the map. The [geometry record](results/suite2_spatial/fig1_amsterdam_v4.json) contains the arc sequences, local origins, ports and observations. Indices in the records start at zero.

The 14.87 km route in panel (a) isolates one transfer. With all hub transfers available, a different route for the same pair avoids the same 37-unit plan in 1,029.212 m. It uses the hubs of sites 4627, 4628, 137, 2019 and 2018. Even the shortest physical route before monitoring is longer at 1,049.702 m. The [route check](verification/check_amsterdam_tie.py) verifies every arc, the selected sites and both shortest distances. This comparison holds the plan fixed. The detour experiment reoptimizes at each limit.

| Plan retained at cost 54 | Missed OD pairs | Minimum additional cost | Final cost |
|---|---:|---:|---:|
| Cheapest feasible subset of a hub optimum in S1 | 0 | 0 | 54 |
| Absorption optimum in S2 | 5 | 5 | 59 |
| Tied absorption optimum in uncapped S4 | 8 | 8 | 62 |

The two absorption plans use the same junction grouping at 20 m. Each buys 38 sites. Their additions contain three and six sites, respectively.

The subset in the table comes from the 44 sites selected in S1. Of these sites, 35 are indispensable and cost 53. Retaining one more site, either 1160 or 1162, completes coverage. A separate solve returned a 42-site hub optimum, also at 65, whose cheapest feasible subset costs 53. The [site lists](verification/amsterdam_orders.json) distinguish the archived selections from this additional example. [Path weights](verification/amsterdam_prices.json) prove the three starting prices of 37, 65 and 54. See the [recovery notes](RUNNING.md#amsterdam-site-lists-and-prices) for the scope of these checks.

Some consequences hold for all optima in this instance. The [packing check](verification/check_amsterdam_optima.py) verifies a 34-arc route for OD pair 5 (index 4) on the original network. Every physical optimum includes site 3581. No hub optimum includes it. No absorption optimum observes this route. The check uses the original 25 trips without distance limits. It does not assign a common repair cost to the absorption optima.

The same check replaces site 136 with site 4500 in each of the two absorption plans above. Both sites cost one unit. The substituted plans still cost 54 and cover all pairs under absorption. Each now covers OD pair 12 on the roads, while OD pair 5 remains uncovered. The minimum additions cost 4 and 7, bringing the totals to 58 and 61. The script checks each lower bound by branching over uncovered routes. These are two additional examples. They do not replace the archived S2 or S4 selections in the comparisons.

## Reproduce the manuscript comparisons

Start in a clean, writable copy of the repository. Verify the manifest before rebuilding any files. Use CPython 3.12 with assertions enabled. The first group of checks uses only the standard library.

```sh
shasum -a 256 -c SHA256SUMS
python3 -B verification/check_quotients.py
python3 -B verification/check_single_merge.py
python3 -B verification/check_scores.py
python3 -B verification/check_transfers.py
python3 -B verification/matched_replays.py
python3 -B verification/decision_contrasts.py
python3 -B -W error tables/generate_tables.py --check
```

- The four finite checks cover label-preserving contractions, one specified merge, distance and score examples, cost bounds, support families and explicit hubs.
- [Matched replays](verification/matched_replays.py) links the original runs by input and plan digests. Use `--json` for the individual comparisons. Each of the 80 paired budget rows stores the physical and hub plan digests as `physical_plan` and `plan` under both demand weightings. The 60 half-budget inputs, 30 tied-price comparisons, 19 changes of reading rule on the physical graph and 18 changes of graph under shared outcomes have separate denominators. Ten further pairs compare unrestricted Esc solutions from the reliability and detour studies. The script also identifies the nine initial detour costs requiring a further solve or a transfer.
- [Decision comparisons](verification/decision_contrasts.py) recomputes matched counts, cost rankings, reliability intervals, necessary price increases and time summaries from the recorded runs. The output is JSON. The comparisons distinguish repeated inputs from distinct deployments and keep the original time limits separate from later certificates.
- [The table generator](tables/generate_tables.py) checks the ten [data tables](tables/generated). Omit `--check` to regenerate them. Two analytical tables describe [map operations](tables/maps.tex) and [conditions for preserving coverage](tables/rules.tex).

## What the later checks add

The bound for the last edge-drop case gives a complete comparison of 100 optimal plans under the four spatial operations. For the 95% detection target, use the five 20 m Prox inputs with heterogeneous site prices and one outcome per site. In every city the lower bound on hub cost exceeds the cost of a feasible physical plan. This comparison does not require either price to be known exactly. See the [follow-up records](verification/reliability/README.md).

## Rebuild and check the networks

Install the dependencies in an isolated environment. For the city checks, install the offline PROJ command `proj` on `PATH`. The solver smoke test also requires a C11 compiler and CBC via PuLP. Each program below runs independently.

```sh
python3 -m pip install -r requirements.txt
python3 -B verification/check_amsterdam_tie.py
python3 -B verification/check_amsterdam_optima.py
python3 -B verification/replay_decisions.py
python3 -B verification/check_group_connectivity.py
python3 -B verification/replay_weak_groups.py
python3 -B verification/replay_spatial.py
python3 -B verification/check_spatial_bound.py
python3 -B verification/check_reliability.py
python3 -B verification/independent_tree.py
python3 -B verification/reliability_comparison.py
python3 -B verification/check_snap_rounding.py
python3 -B verification/check_pricing.py
python3 -B verification/smoke_production_solver.py
```

| Check | Evidence and scope |
|---|---|
| [Amsterdam](verification/check_amsterdam_tie.py) | Checks the two illustrated routes, the S1 hub and subset identities, a second hub optimum and 150 routes proving the three prices. Rules out cheaper subsets and repairs by finite search. |
| [100 spatial plans](verification/replay_spatial.py) | Rebuilds the original and modified maps for all 100 cases, checks each plan before and after the recorded additions, and verifies all 2,500 physical OD checks after repair. The replay retains the 179-unit Rotterdam edge-drop plan. Table 6 uses the separate 176-unit certificate below. Use `--json` for case-level results. |
| [Choices at the same price](verification/replay_decisions.py) | Tests both recorded lists at each tied absorption and edge-drop price. Checks the effect of exempting terminal groups and replays selected Rotterdam plans, including a way to use unspent funds. These examples do not enumerate all optima. |
| [Junction groups](verification/check_group_connectivity.py) | Counts weakly and strongly connected groups on the five directed road networks at a grouping radius of 20 m. |
| [Splitting disconnected groups](verification/replay_weak_groups.py) | Subdivides each distance group into the weak components of its induced road graph. Replays the same 40 absorption plans with terminal groups exempt. For one Amsterdam case, a subset of route weights also yields a lower bound. The check retains the original site lists and does not optimize on the refined maps. |
| [Rotterdam](verification/check_spatial_bound.py) | Verifies the later 91-site plan at price 176 on both maps. Weights on 327 paths prove the initial price. The timed matrix retains its earlier interval. |
| [Detection targets](verification/check_reliability.py) | Rebuilds all 17 unresolved inputs from the original time-limited study, checks the added plans on three models and verifies integer multipliers on the supplied paths. A [second implementation](verification/independent_tree.py) repeats the proofs and rational probability checks. The [comparison](verification/reliability_comparison.py) combines [archived replay counts and new checks of the 17 supplied lists](verification/reliability/README.md) without changing the timed matrix. Neither verifier uses an optimizer. |
| [Rounding](verification/check_snap_rounding.py) | Checks both distance conventions and the common-path price certificates against the [ledger](results/suite4_detour/rounding/replay.json). The [certificate guide](results/suite4_detour/rounding/README.md) describes the 40 designs and 1,000 OD comparisons. |
| [Pricing and solver inputs](verification/check_pricing.py) | Recounts 33 [archived pricing logs](verification/pricing_records), reconstructs 63 timed inputs and repeats the small-support traversal on 51 configurations (37 on urban networks and 14 on synthetic grids). The fractional oracles are not rerun. |
| [Solver](verification/smoke_production_solver.py) | Compiles five C11 libraries, imports the five suites separately and solves a grid case. With PROJ available it also solves one Winterswijk case. Checks costs, bounds and physical coverage. |

## Figures and online material

The [article figures](figures/) are numbered 1–10. [Supplementary Figure S1](figures/figS1_budgets.pdf) compares coverage losses under equal and gravity weights. The [illustration guide](figure_sources/README.md) links the printed numbers to the editable sources and explains how to match data, layers and rendered output. This release supplies the final plates and offline rebuild sources for the article.

Use a fresh output directory. With the dependencies installed, the following checks run offline. They do not invoke an optimizer.

~~~sh
(cd figure_sources && shasum -a 256 -c inputs.sha256)
python3 -B figure_sources/build.py --out redrawn --trace
python3 -B figure_sources/checks/verify.py redrawn
pdflatex -halt-on-error online.tex
pdflatex -halt-on-error online.tex
~~~

[Figure 1](figures/fig01_site.pdf) separates the 10.18 m planar gap, 58.61 m of directed travel and a zero-length link in the hub graph. [Figure 2](figures/fig02_amsterdam.pdf) uses the same OD pair for both routes. The roads and permitted directions come from the benchmark. The four [orthophoto crops](figure_sources/TA/ATTRIBUTION.md) provide context only. The [manifest](figure_sources/TA/layer/manifest.json) records each request, extent and digest.

In [Figure 7](figures/fig07_repairs.pdf), the first 40 of 100 columns in (a) refer to absorption. Of 23 such plans above the physical optimum, 21 miss at least one OD pair. Panel (b) compares a separate set of 30 pairs matched by input and initial cost. The nine bars show nonzero changes in final cost from S2 to uncapped S4. [Figure 9](figures/fig09_readings.pdf) separates six uncapped 95% designs certified within 180 s in S3 from the five-city Esc comparison in S4. Only (a) includes a Prox design.

## Scope of the experiments

| Records | Design | Sample |
|---|---|---|
| [S1](results/suite1_core) | Minimum cost, radius and budget | 90 primary cases, 120 radius cases with 30 repeats and 80 budget inputs under each of two weightings |
| [S2](results/suite2_spatial) | Junction groups and displaced observations | 99 initial prices certified in the timed study and the last one in a separate check. All 100 minimum additions verified |
| [S3](results/suite3_reliability) | Independent readings and shared site outcomes | 55 of 72 costs certified under the time limit. The [separate follow-up](verification/reliability/summary.json) certifies 11 more, giving 66 exact costs and six intervals. |
| [S4](results/suite4_detour) | Common distance allowances | 250 initial costs, 150 minimum additions and 40 independent-reading designs checked under shared outcomes |
| [S5](results/suite5_engine) | Computational performance | 180 ablation runs and 99 scaling runs |

Trips, costs, distance limits and detection probabilities are constructed inputs. The extracts preserve the road geometry and directions supplied with the benchmark. No vehicle trajectories or observed equipment failures enter the analysis. Timings refer to the original host. Some records retain only plan digests and aggregated values. A fresh run may select a different optimum or finish at a different time.

## Attribution

The [five GraphML extracts](data/cities) are © OpenStreetMap contributors, under the [Open Database License](https://www.openstreetmap.org/copyright), via the CoarseningFIP benchmark of [van Droffelaar and colleagues](https://doi.org/10.1007/s41109-024-00689-1). See [LICENSE](LICENSE) for the MIT terms for code and the data attribution.

Figures 1 and 2 include cropped 2024 orthophotos © Samenwerkingsverband Beeldmateriaal through [PDOK](https://www.pdok.nl/-/nu-hoge-resolutie-luchtfoto-2024-bij-pdok), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The vector overlays use the archived road networks. Figures 1, 2 and 5 use road data © OpenStreetMap contributors, [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/).
