# Bicol Data Observatory · BSDA V1.0

**Synthetic data only.** This independent technical demonstration does not provide official Bicol statistics, empirical findings, or evidence for policy decisions.

Original BSDA software is [MIT licensed](LICENSE). Original synthetic datasets, documentation, branding and wordmark are **all rights reserved**; the owner authorizes public inclusion and application downloads, not general redistribution. See the [distribution terms](docs/DATA_TERMS.md) and [third-party notices](docs/THIRD_PARTY.md).

## Local usage

Target: Python 3.11 on Linux x86-64. Use a clean virtual environment, install `requirements.txt`, run `python -m pip check`, then run `python -m streamlit run streamlit_app.py --server.address 127.0.0.1` from the repository root. Keep verified input files byte-for-byte unchanged.

The fourteen pages cover regional profiles, comparisons, offline geography, statistics, forecast evaluation, hypothetical scenarios, dataset exploration, safe exports and a session-only synthetic generator. See [methodology](docs/METHODOLOGY.md), [third-party notices](docs/THIRD_PARTY.md), [boundary attribution](data/boundaries/ATTRIBUTION.md), and [deployment instructions](docs/DEPLOYMENT.md).

[Overview](reports/gate-h/rc2-overview-dark.png) · [Light theme](reports/gate-h/rc2-overview-light.png) · [Geography](reports/gate-h/rc2-geographic-intelligence.png) · [Forecasts](reports/gate-h/rc2-forecasting-lab.png)
