"""Calendar-aligned transformations over a single indicator."""

from math import fsum

from .catalog import INDICATORS
from .contracts import indicator_result, observations, ordinal, period_at, periods_of


def change_value(current, reference, kind):
    if current is None or reference is None:
        return None, "missing value or exact reference period"
    if kind in ("absolute", "percentage_point"):
        return current - reference, None
    if kind != "relative":
        raise ValueError("Unknown change method")
    if reference <= 0:
        return None, "nonpositive reference denominator"
    return 100 * (current / reference - 1), None


def cagr_value(start, end, years):
    if start is None or end is None:
        return None, "missing endpoint"
    if start <= 0 or end <= 0:
        return None, "CAGR requires positive endpoints"
    return 100 * ((end / start) ** (1 / years) - 1), None


def _options(provider, indicator, periods, scope, geo_ids, sector):
    spec, targets, request, reasons = observations(provider, indicator, scope=scope, geo_ids=geo_ids,
                                                    periods=periods, sector=sector)
    if spec and spec.frequency == "static":
        raise ValueError("Temporal operations require a temporal indicator")
    return spec, targets, request, list(reasons)


def _key(row):
    return row["geo_id"], row.get("sector"), row["period"]


def _history(provider, indicator, scope, request, periods, sector):
    _, loaded, _, _ = observations(provider, indicator, scope=scope, geo_ids=request["geo_ids"],
                                    periods=sorted(x for x in periods if x is not None), sector=sector)
    return {_key(r): r["value"] for r in loaded}


def change(provider, indicator, *, scope, geo_ids=None, periods=None, sector=None, kind=None, lag=1):
    """Exact year/month lag according to catalog frequency, even for disjoint requests."""
    if type(lag) is not int or lag < 1:
        raise ValueError("Lag must be a positive integer")
    spec, targets, request, reasons = _options(provider, indicator, periods, scope, geo_ids, sector)
    if spec is None:
        return indicator_result(provider, "change", spec, [], request, reasons)
    kind = kind or ("percentage_point" if spec.unit == "percent" else "absolute")
    if kind not in ("absolute", "relative", "percentage_point") or kind == "percentage_point" and spec.unit != "percent":
        raise ValueError("Change method is incompatible with the indicator")
    refs = {p: period_at(ordinal(p) - lag, spec.frequency) for p in request["periods"]}
    history = _history(provider, indicator, scope, request, set(refs.values()), sector) if targets else {}
    output = []
    for row in targets:
        g, s, p = _key(row)
        prior = refs[p]
        ref = history.get((g, s, prior))
        value, reason = change_value(row["value"], ref, kind)
        if reason:
            reasons.append(reason)
        output.append({**row, "value": value, "reference_period": prior, "reference_value": ref, "reason": reason})
    units = {"absolute": spec.unit, "relative": "percent", "percentage_point": "percentage points"}
    return indicator_result(provider, f"{kind} change (exact calendar lag)", spec, output,
                            {**request, "lag": lag}, reasons, unit=units[kind])


def growth(provider, indicator, **options):
    return change(provider, indicator, kind="relative", **options)


def moving_average(provider, indicator, *, scope, geo_ids=None, periods=None, sector=None, window=3):
    if type(window) is not int or not 1 <= window <= 132:
        raise ValueError("Window must be 1..132 periods")
    spec, targets, request, reasons = _options(provider, indicator, periods, scope, geo_ids, sector)
    if spec is None:
        return indicator_result(provider, "trailing moving average", spec, [], request, reasons)
    windows = {p: [period_at(ordinal(p) - i, spec.frequency) for i in range(window)]
               for p in request["periods"]}
    history = _history(provider, indicator, scope, request, {p for w in windows.values() for p in w},
                       sector) if targets else {}
    output = []
    for row in targets:
        g, s, p = _key(row)
        values = [history.get((g, s, date)) for date in windows[p]]
        used = [v for v in values if v is not None]
        reason = None if len(used) == window else "incomplete trailing calendar window"
        if reason:
            reasons.append(reason)
        output.append({**row, "value": None if reason else fsum(used) / window,
                       "window_observations": len(used), "reason": reason})
    return indicator_result(provider, "trailing moving average", spec, output, {**request, "window": window}, reasons)


def cagr(provider, indicator, *, scope, start, end, geo_ids=None, sector=None):
    spec = INDICATORS.get(indicator)
    if spec is None:
        return indicator_result(provider, "CAGR", None, [], {"indicator": indicator}, ("unknown indicator",))
    (first,), (last,) = periods_of(spec.frequency, [start]), periods_of(spec.frequency, [end])
    elapsed = (ordinal(last) - ordinal(first)) / (12 if spec.frequency == "monthly" else 1)
    if elapsed <= 0:
        raise ValueError("CAGR requires increasing temporal endpoints")
    spec, rows, request, reasons = _options(provider, indicator, (first, last), scope, geo_ids, sector)
    by_key = {_key(r): r["value"] for r in rows}
    output = []
    for g, s in dict.fromkeys((r["geo_id"], r.get("sector")) for r in rows):
        a, b = by_key.get((g, s, first)), by_key.get((g, s, last))
        value, reason = cagr_value(a, b, elapsed)
        if reason:
            reasons.append(reason)
        output.append({"geo_id": g, "period": last, "start_period": first, "indicator": indicator,
                       **({"sector": s} if s is not None else {}),
                       "start_value": a, "end_value": b, "value": value, "reason": reason})
    return indicator_result(provider, "compound annual growth at endpoints", spec, output, request, reasons,
                            unit="percent per year", details={"elapsed_years": elapsed})
