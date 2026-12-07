# Representation-Faithful Urban Traffic Sensor Deployment

Code, public road-network datasets, exact benchmark outputs (**Suites 1--5**), standalone finite-graph verification routines, deterministic LaTeX table generators, and editable figure sources accompanying the paper:

> **Zixi Wang and Weimin Wu**, *Representation-Faithful Urban Traffic Sensor Deployment: Exact Port-Level Quotients, Detour-Bounded Route Interception, and Correlated Reliability*, State Key Laboratory of Industrial Control Technology, Institute of Cyber-Systems and Control, Zhejiang University.

## Overview

In urban divided-carriageway street networks, a single roadside Automatic License Plate Recognition (ALPR) gantry can monitor two physically separated opposing carriageways under one installation purchase, while vehicles on one carriageway cannot cross through the installation onto the other. Collapsing multi-port sites into traversable bidirectional site-hubs or consolidating nearby intersections introduces systematic two-sided distortions across Boolean route interception, detour-bounded behavioral route sets, and probabilistic detection reliability.

This repository archives all code, data, and reproducible computational studies supporting the manuscript:

1. **Suite 1 — Five-city morphology, Min-Cost, Max-Cov, footprint radius, and recourse (`results/suite1_core/`)**: 370/370 jointly certified instances and 210 three-way recourse decompositions across Winterswijk, Manhattan, Amsterdam (regional arterial network), Utrecht, and Rotterdam (1,542 raw physical replays, zero discrepancies).
2. **Suite 2 — Spatial coarsening distortion, exact quotient compression, and Amsterdam witnesses (`results/suite2_spatial/`)**: 99/100 certified coarse optima, 100/100 certified exact physical repairs across `edge-drop`, `cluster-absorb`, `snap-nearest`, and `snap-both` (2,500 OD replays, zero discrepancies), exact $\Pi_{\mathrm{PSCC}}$ five-city compression across four footprint radii, and exhaustive 4- and 5-vertex directed-graph quotient audits.
3. **Suite 3 — Correlated reliability failure and cutting-plane vs. compact MILP comparison (`results/suite3_reliability/`)**: 72 unrestricted reliability benchmarks (55/72 certified within 180 s, 16/19 certified Model-I plans failing Model-II correlated replay) and 10/10 synchronized barrier-start comparisons of `PACE-Cut-Rel v2` against the compact vertex-potential MILP (`10/10` vs. `0/10`, $>133.10\times$ conservative median speedup lower bound).
4. **Suite 4 — Detour-bounded interception and detour-reliability audit (`results/suite4_detour/`)**: 250/250 certified detour-bounded core optima across $\theta \in \{1.15, 1.30, 1.50, 2.00, \infty\}$, 150/150 certified exact physical repairs, and 40/40 certified detour-bounded Model-I reliability optima replayed under correlated Model-II semantics.
5. **Suite 5 — `PACE-Opt v4` ablation, scaling frontier, and polyhedral screening (`results/suite5_engine/`)**: 279 dedicated-core solver runs (30-instance six-level ablation $V_0 \dots V_5$ plus 33-instance metropolitan and synthetic grid scaling frontier up to $|\mathcal{Q}|=200$ and $50\times 50$ grids, 279 raw physical replays with zero discrepancies), small-support polyhedral screening across 51 physical configurations, and root-LP fractional additive-pricing logs.

## Repository Structure

```text
.
├── data/cities/             # 5 public OSM GraphML street networks + checksum manifest.json
├── pace_opt/                # Core port-aware graph representation & C11 traversal kernel (traverse.c)
├── split_benchmark/         # Sequential Port-Split kernel (native.c, kernels.py)
├── shared_modules/          # Shared quotient and spatial-coarsening helpers
├── suites/                  # Production solver implementations & C11 kernels for Suites 1-5
│   ├── suite1_core/         # Min-Cost, Max-Cov, radius sensitivity, recourse, paired statistics
│   ├── suite2_spatial/      # Spatial coarsening operators, bilateral repair, C11 structural audits
│   ├── suite3_reliability/  # PACE-Cut-Rel v2 (rel_dijkstra.c), Compact-MILP-Env, barrier benchmarks
│   ├── suite4_detour/       # Detour-bounded optimization & length-resource separator (lengths.c)
│   └── suite5_engine/       # PACE-Opt v4 engine (fast_dijkstra.c, port_flow.c), ablation & scaling
├── results/                 # Archived experimental JSON datasets across Suites 1-5
├── verification/            # Standalone finite-graph theorem checks & live C11 solver smoke verifier
├── tables/                  # Pure-stdlib deterministic LaTeX table generator & generated tables
├── figure_sources/          # Deterministic Matplotlib, Blender 3D, python-pptx scripts & .pptx sources
├── figures/                 # Published 143.4 mm (406.49 bp) vector PDF figures (fig01-fig08)
├── requirements.txt         # Pinned Python dependencies (pulp==3.3.2)
├── SHA256SUMS               # End-to-end SHA-256 integrity manifest
├── LICENSE                  # MIT License (+ OpenStreetMap ODbL / CoarseningFIP attribution)
└── README.md
```

## Quickstart Verification

Run all commands from the repository root (`representation-faithful-traffic-sensor-deployment/`):

### 1. Verify archive integrity (SHA-256)
```bash
shasum -a 256 -c SHA256SUMS
```

### 2. Run exhaustive finite-graph theorem verification (Python 3.9+ standard library only)
```bash
python3 verification/check_theorem6.py
```

### 3. Regenerate all manuscript tables and quantitative macros (Python 3.9+ standard library only)
```bash
python3 -W error tables/generate_tables.py
```

### 4. Compile all five C11 kernels, verify 5-suite imports, and run live `PACE-Opt v4` verification
Requires a C11 compiler (`cc`/`gcc`/`clang`) and `requirements.txt` (`pulp==3.3.2`); install the system `proj` CLI to also execute the live OpenStreetMap Winterswijk UTM projection check:
```bash
python3 verification/smoke_production_solver.py
# or via uv:
uv run --with 'numpy>=1.26' --with 'networkx>=3.2' --with 'pulp==3.3.2' --with 'scipy>=1.11' --with 'psutil>=5.9' python verification/smoke_production_solver.py
```

> **Note on Suite 5 full-batch execution:** Single-instance `PACE-Opt v4` solves (`suites/suite5_engine/engine.py::optimize`) and all five suite imports run cross-platform on macOS and Linux. Full 16-core pinned batch execution via `suites/suite5_engine/batch.py` targets Linux (`os.sched_setaffinity`) and expects a working directory containing `cases/`, `scratch/`, and `verification.json` (copy `results/suite5_engine/verification.json` to the batch output directory before running `batch.py`).

### 5. Regenerate data figures and verify figure geometry and fonts
```bash
python3 figure_sources/build_fig01_amsterdam.py
python3 figure_sources/build_data_figures.py
python3 figure_sources/audit_pdf_figures.py
```

## Data Sources and License

- Source code, verification scripts, and figure/table generators are released under the **MIT License** (see `LICENSE`).
- The five OpenStreetMap street-network snapshots under `data/cities/` originate from OpenStreetMap (© OpenStreetMap contributors, **ODbL 1.0**) via the public `CoarseningFIP` benchmark of van Droffelaar et al. (2025).
- Public repository: https://github.com/perceptie/representation-faithful-traffic-sensor-deployment
