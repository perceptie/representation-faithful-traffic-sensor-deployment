# Does rounding a road once affect the quotation?

The same 40 orders pass all 1,000 trip checks under both conventions. Each is optimal under both, at its archived price. The 40 cases use 32 distinct orders. We make no assertion that the entire set of tied optima is identical.

Run `python3 -B verification/check_snap_rounding.py` from the repository root with the Python dependencies and PROJ installed. The [verifier](../../../verification/check_snap_rounding.py) rebuilds the inputs, computes the ledger and checks the certificates using integer arithmetic for path lengths, prices and weights. [Optional Linux instructions](../../../RUNNING.md#recover-the-finite-snap-orders) reproduce the whole-road solves used to recover the lists.

## What varies

The [original matrix](../detour_matrix_v4.json) fixes five road networks, two heterogeneous-cost trip lists per city (Prox and Esc), 25 trips per list, seed 20261130 and a 20 m footprint radius. Each trip has four limits. Multiply the unmonitored physical shortest distance in millimeters by 115, 130, 150 or 200 and divide by 100, rounding down. A route exactly at its limit counts. The 1,000 checks reuse trips across limits.

For each purchase remove its snapped endpoints, even if they are trip terminals. The published rule rounds each road length once to millimeters. The alternative adds the rounded lengths of the physical pieces between successive cuts. Both use nearest-integer rounding with ties to even. Keep directions and minimize over parallel arcs separately for each rule. Recompute the shortest remaining distance without a cutoff. An unreachable destination or a distance above the fixed limit means coverage.

| Checks | Unreachable | Finite | Finite distance changed | Largest absolute change | Smallest piecewise margin above cap | Coverage changes |
|---|---:|---:|---:|---:|---:|---:|
| All 1,000 | 561 | 439 | 394 | 14 mm | 3,139 mm | 0 |
| Previously undecided 263 | 106 | 157 | 143 | 14 mm | 21,866 mm | 0 |

The closest case is Manhattan Prox, factor 1.15, trip 23 (index 22). The cap is 1,088,739 mm. The whole-road and piecewise residual distances are 1,091,879 and 1,091,878 mm. Returning the readings to their original ports gives 601 misses across the 1,000 checks before repair and none after the recorded additions.

## Audit trail

- [Previous classifications](previous.json) reproduce the [earlier program](https://github.com/perceptie/representation-faithful-traffic-sensor-deployment/blob/0d3d96514c4b664f8bde797aba3398560c742194/verification/check_snap_rounding.py). Its 251 search limits and 12 possible crossings were inconclusive. They now identify a subset of the direct replay. These classifications play no role in feasibility or bounds.
- [Trip ledger](replay.json) uses zero-based trip indices within each city and workload. Distances in `whole_mm` and `split_mm` use identical snapped vertices. The fields `physical_mm` and `repaired_mm` use the original ports before and after additions. A null distance means no surviving route. Terminal flags refer to snapping. The ledger includes digests of the matrix and the previous classifications.
- [Certificates](certificates.json) give zero-based purchases and additions in each case. Both lists must match the archived SHA-256 hashes. Each path starts with its zero-based trip index followed by a directed sequence of road vertices. Endpoints count. Repeated ownership on one path contributes only once per site. The 1,114 path records are counted by case.

## Why the initial prices cannot fall

The orders give upper bounds by direct replay. For the lower bounds we used the path constraints from the whole-road solves. For each such constraint, restrict the graph to vertices whose owners belong to its support. Search for a path using the larger of the two lengths on each directed arc. A qualifying path gives a constraint valid under both conventions. The verifier needs only the retained paths. It checks their endpoints, arcs and lengths under each rule independently and rebuilds their site sets.

A leaf is a list of pairs `[path index, integer weight]`, with weights in millionths of a price unit. For every available site the sum of weights on paths it can hit is at most its price times the scale. Every completion must hit every weighted path. Summing the charges proves a lower bound on additional cost. Round up to the next integer if necessary and add the cost of required purchases.

A branch splits on one site. The verifier checks both `buy` and `skip`, taking the smaller bound. A path hit by an already purchased site cannot receive weight. Excluded sites cannot be purchased in that branch. Thirty-eight cases need only a single leaf. Manhattan Prox at 1.50 and 2.00 require branching and give lower bounds 38 and 40. All 40 bounds equal the verified order prices. This argument certifies the initial snap prices. The physical repair prices come from the separate archived solves, repeated during list recovery.
