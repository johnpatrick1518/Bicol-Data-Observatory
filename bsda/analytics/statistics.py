"""Descriptive statistics and explicitly non-inferential paired relationships."""

from math import sqrt

import numpy as np
from pandas import Series

from ..schema import PROVINCES
from .catalog import INDICATORS
from .contracts import coverage, observations, result

DISCLAIMER = "Exploratory demonstration of synthetic generation assumptions, not empirical evidence."


def _sample(provider, indicator, *, geo_id, periods, period, sector):
    spec = INDICATORS.get(indicator)
    if geo_id is None:
        if periods is not None or (period is None and spec and spec.frequency != "static"):
            raise ValueError("A provincial cross-section requires exactly one reference period")
        scope, ids = "provincial", tuple(PROVINCES)
        selected = None if period is None else (period,)
    else:
        if geo_id not in ("BICOL", *PROVINCES) or period is not None:
            raise ValueError("A time series requires one valid geography and a periods collection")
        scope, ids = ("regional" if geo_id == "BICOL" else "provincial"), (geo_id,)
        selected = periods
    if spec and "sector" in spec.grain and sector is None:
        raise ValueError("Select a single sector for statistical analysis")
    return observations(provider, indicator, scope=scope, geo_ids=ids, periods=selected, sector=sector)


def descriptive(provider, indicator, *, geo_id=None, periods=None, period=None, sector=None):
    spec, rows, request, reasons = _sample(provider, indicator, geo_id=geo_id, periods=periods,
                                           period=period, sector=sector)
    eligible = [r for r in rows if r["value"] is not None]
    counts = {"observed_rows": len(rows), "valid_count": len(eligible), "null_count": len(rows) - len(eligible)}
    if spec is None or not eligible:
        return result(provider, "descriptive statistics", [], requested=request, returned=coverage(rows),
                      unit=spec.unit if spec else None, price_basis=spec.price_basis if spec else None,
                      reasons=reasons, details=counts)
    values = np.array([r["value"] for r in eligible], dtype=np.float64)
    q1, median, q3 = np.quantile(values, [.25, .5, .75], method="linear")
    measures = dict(min=float(values.min()), q1=float(q1), median=float(median), q3=float(q3),
                    max=float(values.max()), mean=float(values.mean()),
                    sample_sd=float(values.std(ddof=1)) if len(values) > 1 else None)
    if len(values) == 1:
        reasons = (*reasons, "sample standard deviation needs two observations")
    return result(provider, "descriptive statistics: sample SD and linear quartiles",
                  [{"statistic": name, "value": value} for name, value in measures.items()],
                  requested=request, returned=coverage(rows), grain=("statistic",), unit=spec.unit,
                  price_basis=spec.price_basis, reasons=reasons, details=counts)


def _relationship(provider, x, y, *, method, geo_id, periods, period, x_sector, y_sector):
    specs = INDICATORS.get(x), INDICATORS.get(y)
    if any(s is None for s in specs) or specs[0].frequency != specs[1].frequency:
        return result(provider, method, [], requested={"x": x, "y": y, "geo_id": geo_id, "period": period},
                      reasons=("unavailable indicator or incompatible frequencies",),
                      details={"disclaimer": DISCLAIMER, "n_pairs": 0})
    if periods is not None and not isinstance(periods, str):
        periods = tuple(periods)
    xs, xr, xq, x_issues = _sample(provider, x, geo_id=geo_id, periods=periods, period=period, sector=x_sector)
    ys, yr, yq, y_issues = _sample(provider, y, geo_id=geo_id, periods=periods, period=period, sector=y_sector)
    request = {"x": xq, "y": yq}
    info = {
        "disclaimer": DISCLAIMER, "x_indicator": x, "y_indicator": y,
        "x_unit": xs.unit if xs else None, "y_unit": ys.unit if ys else None,
        "x_price_basis": xs.price_basis if xs else None, "y_price_basis": ys.price_basis if ys else None,
    }
    reasons = list(dict.fromkeys([*x_issues, *y_issues]))
    x_values = {(r["geo_id"], r["period"]): r["value"] for r in xr}
    y_values = {(r["geo_id"], r["period"]): r["value"] for r in yr}
    union = x_values.keys() | y_values.keys()
    pairs = sorted(k for k in x_values.keys() & y_values.keys()
                   if x_values[k] is not None and y_values[k] is not None)
    x_array, y_array = (np.array([v[k] for k in pairs], dtype=np.float64) for v in (x_values, y_values))
    rows = [{"geo_id": g, "period": p, "x": float(xv), "y": float(yv)}
            for (g, p), xv, yv in zip(pairs, x_array, y_array, strict=True)]
    info.update(n_pairs=len(pairs), excluded_keys=len(union) - len(pairs), x_rows=len(xr), y_rows=len(yr))
    if info["excluded_keys"]:
        reasons.append("unpaired or null keys excluded")
    output_options = dict(requested=request, returned=coverage(rows), grain=("geo_id", "period"),
                          unit=ys.unit if method == "OLS" else "dimensionless",
                          price_basis=ys.price_basis if method == "OLS" else None, details=info)
    if len(pairs) < 3 or np.ptp(x_array) == 0 or np.ptp(y_array) == 0:
        reasons.append("at least three complete pairs and two nonconstant variables are required")
        return result(provider, method, rows, reasons=reasons, usable=False, **output_options)
    if method == "Spearman":
        x_array, y_array = (Series(a).rank(method="average").to_numpy() for a in (x_array, y_array))
    xc, yc = x_array - x_array.mean(), y_array - y_array.mean()
    xx, yy, xy = (float(a @ b) for a, b in ((xc, xc), (yc, yc), (xc, yc)))
    if method == "OLS":
        slope = xy / xx
        intercept = float(y_array.mean() - slope * x_array.mean())
        fitted = y_array.mean() + slope * xc
        residual = y_array - fitted
        info.update(slope=slope, intercept=intercept, slope_units=f"({ys.unit}) / ({xs.unit})",
                    r_squared=min(1.0, max(0.0, 1 - float(residual @ residual) / yy)))
        rows = [{**row, "fitted": float(fit), "residual": float(resid)}
                for row, fit, resid in zip(rows, fitted, residual, strict=True)]
    else:
        info["coefficient"] = min(1.0, max(-1.0, xy / (sqrt(xx) * sqrt(yy))))
    return result(provider, method, rows, reasons=reasons, **output_options)


def correlation(provider, x, y, *, method="Pearson", geo_id=None, periods=None, period=None, x_sector=None, y_sector=None):
    if method not in ("Pearson", "Spearman"):
        raise ValueError("Use Pearson or Spearman")
    return _relationship(provider, x, y, method=method, geo_id=geo_id, periods=periods, period=period,
                         x_sector=x_sector, y_sector=y_sector)


def regression(provider, x, y, *, geo_id=None, periods=None, period=None, x_sector=None, y_sector=None):
    return _relationship(provider, x, y, method="OLS", geo_id=geo_id, periods=periods, period=period,
                         x_sector=x_sector, y_sector=y_sector)


def historical_summary(provider, indicator, *, geo_id, periods=None, sector=None):
    return descriptive(provider, indicator, geo_id=geo_id, periods=periods, sector=sector)
