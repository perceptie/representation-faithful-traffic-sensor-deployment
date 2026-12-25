# Recreating the figures

Both archives include the same eleven plates, scripts, frozen inputs, verification utilities and journal class. The article contains Figures 1--10; the [online file](../online.tex) contains Figure S1. The [manifest](manifest.json) maps each manuscript figure number to its PDF filename and SHA-256 digest. Drawing keys (`TA-01` through `TA-11`) identify source files only; in particular, `TA-07` is Figure S1 and `TA-08` is Figure 7.

| Figure | Subject | Drawing key | Primary source |
|---|---|---|---|
| [1](../figures/fig01_site.pdf) | Port spacing and road path on Spoorlaan | TA-01 | [geography.py](TA/geography.py) |
| [2](../figures/fig02_amsterdam.pdf) | Amsterdam OD pair 12 and two routes | TA-02 | [Fig02.tex](TA/Fig02.tex) · [data02.py](TA/data02.py) |
| [3](../figures/fig03_contraction.pdf) | Private paths and simultaneous merges | TA-03 | [logic.py](TA/logic.py) |
| [4](../figures/fig04_separation.pdf) | Site prices and retaining an installation | TA-04 | [logic.py](TA/logic.py) |
| [5](../figures/fig05_reductions.pdf) | Port reductions in five cities | TA-05 | [geography.py](TA/geography.py) |
| [6](../figures/fig06_costs.pdf) | Hub premiums before and after deletion | TA-06 | [portfolios.py](TA/portfolios.py) |
| [7](../figures/fig07_repairs.pdf) | Misses, prices and repairs | TA-08 | [Fig08.tex](TA/Fig08.tex) · [data08.py](TA/data08.py) |
| [8](../figures/fig08_limits.pdf) | Detour allowances and cost ratios | TA-09 | [limits.py](TA/limits.py) |
| [9](../figures/fig09_readings.pdf) | Shared readings under two targets | TA-10 | [limits.py](TA/limits.py) |
| [10](../figures/fig10_computation.pdf) | Certification times and open intervals | TA-11 | [limits.py](TA/limits.py) |
| [S1](../figures/figS1_budgets.pdf) | Coverage loss under a fixed budget | TA-07 | [portfolios.py](TA/portfolios.py) |

The [caption index](TA/captions.txt) is exported directly from `article.tex` and `online.tex`. Keep mathematical subscripts, physical units and geographic credits together with the corresponding artwork.

## Offline rebuild and checks

Run from this directory (`figure_sources/`) with Python assertions enabled, pdfLaTeX, TikZ, PGFPlots 1.18, PSNFSS, AMS, Latin Modern, PROJ and the packages listed in [requirements.txt](requirements.txt). The reference build used Python 3.12 and TeX Live 2026 on macOS arm64. No network access or optimization solver is required. Write outputs to a new directory outside this folder.

~~~sh
python3 -B build.py --out ../redrawn --trace
python3 -B checks/verify.py ../redrawn
python3 -B checks/measure.py ../redrawn > ../measure.json
python3 -B checks/contrast.py ../redrawn > ../contrast.json
~~~

To render a subset, pass manuscript figure identifiers with `--fig`, for example `python3 -B build.py --out ../selected --fig 1 2 --trace`.

- `inputs.sha256` verifies all 14 frozen drawing inputs (`TA/data/`, `TA/layer/` and `interact.cls`).
- `checks/verify.py` checks rendered PDFs and 300 dpi PNGs against `checks/reference.sha256`. Different TeX, font or PDF library versions may change raw bytes while preserving geometry and data.
- `checks/measure.py` reads back text, coordinates, counts and embedded JPEGs against `checks/edition.json` using the `--trace` output.
- `checks/contrast.py` evaluates local text contrast on the rendered plates.

## Inputs, attribution and compatibility

- [Source records](TA/data/source.json) document the archived records in `TA/data/records.zip` along with `plans.csv`, `ties.csv` and `witness.json`.
- Figures 1 and 2 use [2024 PDOK orthophotos and OpenStreetMap road data](TA/ATTRIBUTION.md), with crop bounds and original JPEG digests recorded in [layer/manifest.json](TA/layer/manifest.json). `TA/ortho.py` applies equivalent RGB `/Decode` endpoints without re-encoding the original JPEGs or introducing PDF transparency groups.
- All eleven plates are typeset at the article's 34-pica text width (143.41 mm) using `interact.cls`, `ptm` serif text and Latin Modern mathematics, and are included at `\linewidth` in single-column layout.
- Run the data-supplement verification scripts separately to validate optimization and replay claims.
