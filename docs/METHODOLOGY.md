# BSDA V1.0 methodology and data dictionary

Socioeconomic inputs, results, rankings, forecasts and scenarios are synthetic demonstrations. Real geographic names and separately licensed boundaries do not make the socioeconomic values official.

| Dataset | Grain | Rows |
|---|---|---:|
| geography | area | 7 |
| demographics | area/year | 77 |
| poverty | area/year | 77 |
| income | area/year | 77 |
| economy | area/year | 77 |
| economic_sectors | area/year/sector | 231 |
| employment | area/year | 77 |
| inflation | area/year/month | 924 |
| socioeconomic_indicators | area/year | 77 |
| **Total** | | **1,624** |

The [schema specification](../DATASET_SCHEMA.md) and app dictionary specify fields, types and nullability. The canonical 45-indicator registry (`bsda/analytics/catalog.py`) resolves repeated measures to their original table. The [generation methodology](../GENERATION_METHODOLOGY.md) documents seeded streams and weighted regional aggregation. Published extracts are verified against the original canonical CSVs; runtime queries use read-only DuckDB. Never sum a stored BICOL aggregate with provinces. Percentages are stored as percent, money is labeled nominal or in synthetic constant-2018 PHP, and CPI has a 2018 annual mean of 100. Calendar-lag values can be unavailable.

**Statistics.** Dense ranks use unrounded values. Descriptive quartiles use linear interpolation; standard deviation is sample-based. Relationship models use one area through time or one provincial cross-section, match exact same-frequency keys, and require at least three complete nonconstant pairs. Pearson, average-rank Spearman and one-predictor OLS are descriptive only. Residuals are actual minus fitted.

**CPI evaluation.** Naive, Seasonal Naive, Ridge and Holt are evaluated separately on seven areas. Expanding chronological training uses only the prefix through each origin. The 2023 validation window has 12 targets per candidate and horizon. MAE, then RMSE and deterministic tie breaks choose the winner and family finalists before 2024–2025 holdout. Holdout counts are 24 and 13 at leads 1 and 12. January 2026–December 2027 is hypothetical; leads 13–24 go beyond the evaluated horizon. No intervals. [Evaluation summary](../reports/gate-f/GATE_F_COMPLETION.md).

**Scenarios.** Annual GDP / inflation / nominal family income rates: baseline `5/3/4`; optimistic `8/2/7`; slowdown `2/3/2`; inflation shock `5/10/4`; recession `−3/3/−2`. Custom ranges are `−5..12`, `0..15`, `−5..15` percent, applied for 1–10 years. Paths retain the stored 2025 anchor and compound constant rates; real income preserves stored real income, not a reconstructed regional ratio. No poverty or jobs response. [Specification](../FORECAST_SCENARIO_SPEC.md).

**Maps.** Attribution and coverage limits are in [third-party notices](THIRD_PARTY.md). Synthetic land-area figures are not inferred from map polygons. Any future official provider requires separately licensed, validated data and explicit disambiguation; none is enabled.
