# Bicol Data Observatory (BSDA) · V1.0.0

**Observe. Analyze. Understand.**

[![Python](https://img.shields.io/badge/Python-3.11-blue)](https://www.python.org/) ![Release](https://img.shields.io/badge/release-v1.0.0-0F766E)

[Live application](https://bicol-data-observatory.streamlit.app) · [Release](https://github.com/johnpatrick1518/Bicol-Data-Observatory/releases/tag/v1.0.0) · [Portfolio](https://johnpatrick1518-chi.vercel.app)

> Synthetic data only. This independent technical demonstration does not provide official statistics, empirical findings or evidence for policy decisions.

## Overview and capabilities

BSDA combines reproducible synthetic generation, validated analytical storage, interactive socioeconomic dashboards, statistical exploration, forecasting, scenarios and offline geography. Python 3.11, Pandas, NumPy, DuckDB, Plotly, Streamlit and Shapely form the core stack.

| Module | Purpose |
|---|---|
| Executive Overview | Regional indicators and trends |
| Demographics | Population and family measures |
| Poverty & Income | Poverty and nominal/real income |
| Economic Intelligence | Output, growth and sectors |
| Labor Market | Employment indicators |
| Province Comparison | Cross-province comparisons |
| Geographic Intelligence | Offline provincial maps |
| Statistical Explorer | Descriptive statistics and relationships |
| Forecasting Lab | CPI model evaluation |
| Scenario Simulator | Hypothetical economic paths |
| Dataset Explorer | Datasets and metadata |
| Synthetic Generator | Session-only alternatives |
| Export Center | CSV, JSON and offline HTML |
| Methodology & About | Assumptions and limitations |

## Architecture

```mermaid
flowchart LR
 A[Seeded generation] --> B[Validated CSVs]
 B --> C[Parquet and DuckDB]
 C --> D[Read-only provider]
 D --> E[Streamlit and Plotly]
 F[Licensed display geometry] --> E
 G[Session-only scenarios] --> E
 E --> H[Disclosed exports]
```

## Data and analytical methods

Coverage: 2015–2025, six provinces and derived BICOL aggregate, seed 42. Never sum the regional aggregate with provinces. The canonical registry contains 45 indicators.

| Dataset | Rows |
|---|---:|
| geography | 7 |
| demographics | 77 |
| poverty | 77 |
| income | 77 |
| economy | 77 |
| economic_sectors | 231 |
| employment | 77 |
| inflation | 924 |
| socioeconomic_indicators | 77 |
| **Total** | **1,624** |

CPI has a 2018 annual mean of 100; money distinguishes nominal PHP and synthetic constant-2018 PHP. Pearson, Spearman and one-predictor OLS use matching complete observations, at least three nonconstant pairs, one area through time or a provincial cross-section. Relationships are descriptive, not causal.

Naive, Seasonal Naive, Ridge and Holt are evaluated independently across seven CPI series. Selection uses 2023 validation MAE, RMSE and deterministic tie-breaking before 2024–2025 holdout. Holdout targets: 24 at lead one and 13 at lead twelve. Hypothetical projections cover January 2026–December 2027; leads 13–24 exceed evaluated horizons. No prediction intervals.

| Scenario | GDP % | Inflation % | Nominal income % |
|---|---:|---:|---:|
| Baseline | 5 | 3 | 4 |
| Optimistic | 8 | 2 | 7 |
| Slowdown | 2 | 3 | 2 |
| Inflation shock | 5 | 10 | 4 |
| Recession | -3 | 3 | -2 |

Custom ranges: GDP -5–12%, inflation 0–15%, nominal income -5–15%, duration 1–10 years. Paths compound from stored 2025 anchors; no poverty or jobs response modeled.

## Release evidence

Release commit e88b4a1329edb8b158955d883828e28412d4339d. [Linux CI](https://github.com/johnpatrick1518/Bicol-Data-Observatory/actions/runs/48555984729) passed clean installation, pip check, health and all 14 pages in both themes. The owner-reported 210-test suite passed locally, not in full on Linux. Production acceptance was completed by the owner. Reported 97.7% map payload reduction is a local optimization, not a production speed guarantee.

## Geographic provenance

Display geometry derives from geoBoundaries gbOpen Philippines ADM2, PHL-ADM2-2640588, vintage 2020, CC BY 3.0 IGO. Geometry is modified for display. Synthetic land areas are not calculated from polygons. No official socioeconomic provider is enabled.

## Installation

```bash
git clone https://github.com/johnpatrick1518/Bicol-Data-Observatory.git
cd Bicol-Data-Observatory
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
python -m streamlit run streamlit_app.py --server.address 127.0.0.1
```

On Windows use py -3.11 and the virtual environment's Scripts/python.exe. Preserve verified runtime inputs byte-for-byte.

## Original release notes and references


**Synthetic data only.** This independent technical demonstration does not provide official Bicol statistics, empirical findings, or evidence for policy decisions.

Original BSDA software is [MIT licensed](LICENSE). Original synthetic datasets, documentation, branding and wordmark are **all rights reserved**; the owner authorizes public inclusion and application downloads, not general redistribution. See the [distribution terms](docs/DATA_TERMS.md) and [third-party notices](docs/THIRD_PARTY.md).

## Local usage

Target: Python 3.11 on Linux x86-64. Use a clean virtual environment, install `requirements.txt`, run `python -m pip check`, then run `python -m streamlit run streamlit_app.py --server.address 127.0.0.1` from the repository root. Keep verified input files byte-for-byte unchanged.

The fourteen pages cover regional profiles, comparisons, offline geography, statistics, forecast evaluation, hypothetical scenarios, dataset exploration, safe exports and a session-only synthetic generator. See [methodology](docs/METHODOLOGY.md), [third-party notices](docs/THIRD_PARTY.md), [boundary attribution](data/boundaries/ATTRIBUTION.md), and [deployment instructions](docs/DEPLOYMENT.md).

[Overview](reports/gate-h/rc2-overview-dark.png) · [Light theme](reports/gate-h/rc2-overview-light.png) · [Geography](reports/gate-h/rc2-geographic-intelligence.png) · [Forecasts](reports/gate-h/rc2-forecasting-lab.png)
