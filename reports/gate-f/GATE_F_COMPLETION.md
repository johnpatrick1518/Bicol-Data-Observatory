# BSDA V1.0 — Gates F2–F8 completion

**Gate F complete.** All forecasts and scenarios are synthetic demonstrations, not official statistics or evidence of real-world accuracy. The read-only Gate D provider supplied the approved seed-42 series for all seven areas, evaluated separately.

## Environment, files and commands

Python **3.11.9 Windows x64**, pip **24.0**, NumPy **2.2.6**, pandas **2.3.3**, nbclient **0.10.2**, nbformat **5.10.4**, and ipykernel **6.30.1**. Imports passed, `pip check` found no broken requirements, and `pip freeze` matched all **44** prior pins. No packages were installed.

Added `bsda/forecasting/{__init__,models,evaluation,contracts}.py`, `bsda/scenarios/{__init__,engine,contracts}.py`, `tests/test_gate_f.py`, `notebooks/03_forecasting_and_scenarios.ipynb`, and this report, [`DECISIONS.md`](DECISIONS.md) and [`SCORES.json`](SCORES.json). Extended `notebooks/run_headless.py` to accept an allowlisted filename without changing its default Gate E behavior. Original specifications and dependency locks were unchanged.

Executed with `$p = '.\.venv\Scripts\python.exe'`:

```powershell
& $p -B -m pip check
& $p -B -m pip freeze
& $p -B -m pytest -q -p no:cacheprovider --basetemp=data/qa/pytest-f-cde tests/test_gate_c.py tests/test_gate_d.py tests/test_gate_e.py
& $p -B -m pytest -q -p no:cacheprovider --basetemp=data/qa/pytest-f-engine tests/test_gate_f.py
& $p -B -m pytest -q -p no:cacheprovider --basetemp=data/qa/pytest-f-final tests/test_gate_f.py
& $p -B notebooks/run_headless.py 03_forecasting_and_scenarios.ipynb
```

Inline `python -B -` invocations verified the dependency locks and protected data, evaluated all seven areas, recorded scores and projection rows, and removed Gate F test scratch directories. The first new test run found a fixture stub that did not accept the ridge `alpha` keyword; the corrected fixture passed on rerun. The first notebook invocation emitted a Windows ZeroMQ teardown diagnostic but returned matching outputs; a repeat completed cleanly with the same digest.

## Forecasting evidence

Validation tested **18 configurations** per area and lead: naive, seasonal naive, four ridge alphas, and 12 damped Holt configurations. The [decision log](DECISIONS.md) records exact grids, features, initialization, scaling, recursion, and the MAE → RMSE → simpler-family → grid-order selection rule. Both horizons were locked before holdout. Each holdout compared the four locked family finalists on identical origins for that lead.

Each configuration scored **12 validation targets per lead**. Each finalist scored **24 holdout targets at lead 1** and **13 at lead 12**; the latter start in December 2024 to avoid using selected parameters before the December 2023 freeze. Across seven areas: **3,024 validation scores, 1,036 holdout scores, zero failed predictions and zero missing evaluation actuals**. Final refits produced **168 hypothetical projection rows**, January 2026–December 2027. Leads 13–24 are flagged beyond the evaluated lead.

Below are the validation-selected models. Scores are **MAE / RMSE in CPI index points**. Ridge configurations show alpha; Holt shows `(alpha, beta, phi)`. [`SCORES.json`](SCORES.json) contains exact metrics for all candidates and finalists, per-model counts, failure counts, baseline comparisons, future projections and scenario results. SHA-256: `e0d8d8b052a374fccfe4c54ca09961d804f4cceb0916d9e09973167aa10596b4`.

| Area | Lead | Validation winner | Validation | Holdout |
|---|---:|---|---:|---:|
| BICOL | 1 | Ridge 0.01 | .09678 / .13981 | .10175 / .12121 |
| BICOL | 12 | Ridge 0.1 | .67542 / .81589 | .22752 / .31971 |
| ALB | 1 | Holt (.8,.1,.98) | .15731 / .22486 | .27499 / .37618 |
| ALB | 12 | Holt (.8,.1,.98) | 1.75039 / 2.28698 | 1.62227 / 1.90452 |
| CAN | 1 | Ridge 0.01 | .23008 / .29933 | .25057 / .29500 |
| CAN | 12 | Ridge 0.01 | .26196 / .30882 | 1.45183 / 1.61426 |
| CAS | 1 | Ridge 1 | .16789 / .23892 | .36369 / .46533 |
| CAS | 12 | Holt (.2,.1,.98) | .40844 / .52005 | 2.67849 / 2.84090 |
| CAT | 1 | Ridge 1 | .17247 / .23132 | .35575 / .42991 |
| CAT | 12 | Ridge 1 | .49557 / .52443 | 1.50735 / 1.58559 |
| MAS | 1 | Ridge 0.01 | .28704 / .32533 | .22798 / .28219 |
| MAS | 12 | Ridge 0.1 | 1.62654 / 1.83219 | .79284 / .93297 |
| SOR | 1 | Holt (.2,.3,.98) | .24104 / .27266 | .28851 / .38373 |
| SOR | 12 | Ridge 0.01 | .63301 / .69538 | .39659 / .47529 |

For these synthetic holdouts, both fitted families had lower MAE than both baselines in **12 of 14** area/lead comparisons. At lead 1 for `CAT` only Holt did, and for `SOR` only ridge did; neither exception changed a frozen selection. The `BICOL` projection was **123.11** in January 2026, **126.74** in December 2026 and **130.71** in December 2027 (lead 24).

## Scenario evidence

The regional historical anchor preserved stored 2025 real family income **₱321,171.12 in synthetic 2018 PHP**, rather than replacing it with nominal income divided by regional CPI. The engine compounds GDP, nominal income and CPI separately and compounds `(1+w)/(1+i)` for real income and purchasing power. Scenario assumptions and IDs are isolated from the immutable parent run; the baseline reference is a scenario, not historical data.

| `BICOL` case, 2030 | CPI | Real family income (2018 PHP) | Purchasing power (2025 PHP) |
|---|---:|---:|---:|
| Baseline reference | 141.21 | 337,067.64 | 410,609.55 |
| Optimistic | 134.48 | 407,994.70 | 497,011.57 |
| Slowdown | 141.21 | 305,880.10 | 372,617.46 |
| Inflation shock | 196.17 | 242,627.35 | 295,564.14 |
| Recession | 141.21 | 250,426.76 | 305,065.24 |
| Custom (4% GDP, 6% inflation, 5% income) | 163.00 | 306,304.70 | 373,134.70 |

## Validation and integrity

- **121 tests passed:** 93 prior Gate C–E tests in 11.71s; 28 Gate F tests in 3.44s. Tests cover cutoff and model alignment, future-data perturbation and frozen choices, origin scaling, recursive lags, baseline and metric parity, failed/missing predictions, projection labels, scenario identities and invalid inputs, JSON, provenance, and read-only integrity.
- The notebook ran four code cells in **two fresh Python 3.11 kernels** with explicit shutdown and identical rendered results. Output SHA-256: `49389ab56cbd7bbc2a493c1fc1a61f6a041313d6daa754df584406709de3021d`. It includes the chronological comparisons, a text residual plot, future projections, and preset/custom scenarios.
- Before and after implementation, all **21 protected files** matched the Gate E SHA-256 and nanosecond-mtime snapshot. Snapshot SHA-256: `e824a0c6c1d54ce4f56a477833421b7f968e0fc171a5e2be009c18f29dc998ba`. Baseline run: `4187fcf33776f4f4daba5522fd81c1537ddffbb3c5d441e9deb339d2fb86b9b0`. Neither baseline nor published storage was changed.

**Limitations:** Evidence comes from one synthetic run, with short validation and holdout windows. CPI forecasts omit optional derived YoY inflation and prediction intervals. No cross-area pooling, poverty/employment scenario response, or real-world performance claim. The scenario presets use sustained rates rather than one-off shocks.

**Recommendation:** Accept Gate F and consider Gate G under separate authorization. No Gate G work was started.
