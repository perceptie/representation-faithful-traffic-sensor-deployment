# Additional bounds for the detection targets

The original [reliability matrix](../../results/suite3_reliability/reliability_matrix_v4.json) has 24 settings with three models each. The 55 prices certified under the 180 s protocol include three certified by transfer. The files here concern the other 17 costs. The two bounds now coincide for 11 of those costs. The other six intervals refer to Prox at 20 m with a 95% target. Across all 24 settings the selected plans give 189 violations out of 600 after changing the reading rule on the physical graph and 506 out of 600 after moving a physical shared-outcome design to the hub graph. These totals combine the archived replay counts for 19 physical independent-reading plans and 18 physical shared-outcome plans with new checks of five and six plans, respectively. The timed matrix records plan digests and replay statistics. The 17 follow-up files supply the site lists themselves, including the six shared-outcome hub plans used for cost bounds. For an open interval the plan attains the upper bound. The original time-limited results remain unchanged.

## Recompute the claims

Work from the repository root with Python assertions enabled, the dependencies in [requirements.txt](../../requirements.txt) and the offline `proj` command. No optimisation software is called by the checks. The input builder imports the core solver module and therefore needs PuLP installed.

```sh
python3 -B verification/check_reliability.py
python3 -B verification/independent_tree.py
python3 -B verification/reliability_comparison.py
```

The [first program](../check_reliability.py) checks the four input digests in every case. It reconstructs every directed path, verifies all the weighted inequalities with integer arithmetic and replays the selected sites. It requires an exact match between the recomputed lower bound and the reported one. The [second program](../independent_tree.py) shares only the benchmark input construction. It derives the path inequalities separately, checks the mass of the binary tree and propagates reachability backwards through the original arcs. It compares the score test and rational miss products on the physical network and compares the explicit hub graph with its site quotient. The [third program](../reliability_comparison.py) performs the join used in Table 8. It verifies the hashes and joins by city, radius, trip pattern, target and model. It does not replace either proof checker.

## File conventions

- The order in [summary.json](summary.json) is the original row order, followed within a row by `P_port`, `P_site`, `Q_site`, omitting already certified entries. Thus `case10.json.gz` is the tenth outstanding cost. All site, trip, vertex, inequality, row and path indices inside files start at zero.
- `P_port` counts independent encounters on the physical map. `P_site` charges each selected site once on that map. `Q_site` charges each selected site once on the hub map. The terminals are unlabelled. Every physical port has exactly one owner. A path in the quotient can be lifted through the zero-length hub of each visited site. The set of sites on the path is unchanged. No such identification is used for independent readings.
- A compressed file contains `case`, `input`, `selected`, `lower`, `upper`, `scale`, `paths` and either direct `terms` or a list of `lines` and a `tree`. Each path is a trip index and its ordered vertices. The selection is feasible at the stated upper price on the **entire** model. The lower bound needs only the listed routes. Thus equality establishes the optimum. For an interval the selection is an incumbent, with no claim of optimality.
- `selected_sha256` in the summary hashes the sorted identifiers. `certificate_sha256` hashes the complete decompressed JSON with sorted keys and compact separators, including branches, choices and multipliers. [SHA256SUMS](../../SHA256SUMS) separately covers each compressed byte stream. The replay fields list failing trip indices for the plan held fixed. The worst miss fields are rational fractions, calculated for the physical independent-reading designs at the 95% target.

## How the evidence was obtained

The 20 m cases use seed 20261130, unit prices for Esc and heterogeneous prices for Prox. The scores are taken from the same hash assignment as the original experiment. Discovery used CPython 3.12.14, NumPy 2.5.5, HiGHS 1.16.1, PySCIPOpt 6.3.0 and OR-Tools 9.15.6755 on arm64 macOS. Individual searches ran with one solver thread. The aim was to bound each price, so the searches used separate limits and warm starts. These follow-ups are excluded from timing comparisons.

The search alternated between binary covers of a finite path collection and replay of candidate selections. Searches at fractional solutions, reduced finite problems and restricted sets of sites suggested additional paths or plans. For repeated sites we searched over the selected sites already seen. Only the original full-graph checks establish feasibility. Among the retained candidates the comparison uses the lowest feasible cost, keeping the first list in a fixed source order on ties. Cross-model failures were not a selection criterion. Algorithms and search order can return other optima. The files are proof objects for the retained bounds, not deterministic logs of the search trajectories. They reproduce the claims without regenerating those trajectories.

## Why the inequalities are valid

At target two, each site contributes its encounter count, capped at two, or one for a shared outcome. For 95% recognition the miss factors are 7/20, 1/5 and 1/10. The scores 3, 5 and 7 with threshold 9 have exactly the same passing combinations as scores 2, 3 and 4 with threshold 6. One reading never suffices. Of the pairs only two low readings or one low and one medium fail. Any three suffice. This transformation tests a binary threshold only. It does not compute the worst probability.

For each site aggregate its score on the path and cap at six. At a shared site use its score at most once. Group the resulting coefficients into A, B, C and E for 2, 3, 4 and 6. Each group symbol below denotes the sum of the associated binary site variables. The annotation A(2) means A with up to two chosen columns omitted, and similarly for B(1) and C(1). The indicated column indices accompany each recorded row.

| Row | Necessary inequality |
|---|---|
| 0 | A(2) + B + C + E ≥ 1 |
| 1 | A(1) + B + 2C + 2E ≥ 2 |
| 2 | A(1) + B(1) + C + E ≥ 1 |
| 3 | A + A(2) + 2B + 3C + 4E ≥ 4 |
| 4 | A + B + B(1) + 2C + 3E ≥ 3 |
| 5 | 2A + 3B + 4C + 6E ≥ 6 |
| 6 | A + 2B(1) + 2C + 2E ≥ 2 |
| 7 | A + B + C + 2E ≥ 2 |
| 8 | A + B + C(1) + E ≥ 1 |

A passing selection contains one of E, AC, BB, BC, CC, AAA or AAB. Substituting each type with the most adverse omissions proves all rows. Coefficients remain nonnegative on adding columns. Both checkers enumerate the short combinations. An empty row descriptor means the original demand row.

## How the lower bound works

At a binary split, `buy` fixes a site to one and `skip` fixes it to zero. Both children are necessary. Every feasible solution belongs to exactly one leaf. At an infeasibility leaf even buying all remaining sites would violate the indicated inequality. At a weighted leaf let D be the positive scale, m the vector of nonnegative integer multipliers, and A x ≥ b the referenced rows. Let X(a) be the singleton of the fixed value, or {0,1} if free. The integer lower bound there is the ceiling of

```text
[mᵀ b + Σ_a min{ (D c_a − (mᵀ A)_a) t  for t in X(a) }] / D.
```

Subtracting mᵀ(A x − b) from D times the cost cannot increase a feasible cost. Minimising the result coordinate by coordinate can only lower it. The minimum over the leaves is valid globally. Direct terms represent a single leaf. No floating-point lower bound or search termination flag is trusted.
