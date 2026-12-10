"""Same-indicator provincial comparisons, with dense ranks and explicit direction."""

from .contracts import indicator_result, observations


def rank_rows(rows, direction):
    if direction not in ("ascending", "descending"):
        raise ValueError("Specify ascending or descending")
    ranked = sorted((r for r in rows if r["value"] is not None), key=lambda r: r["geo_id"])
    ranked.sort(key=lambda r: r["value"], reverse=direction == "descending")
    levels = {value: i for i, value in enumerate(dict.fromkeys(r["value"] for r in ranked), 1)}
    return [{**r, "rank": levels.get(r["value"])} for r in
            [*ranked, *sorted((r for r in rows if r["value"] is None), key=lambda r: r["geo_id"])]]


def provincial_comparison(provider, indicator, *, period=None, direction, geo_ids=None, sector=None):
    if direction not in ("ascending", "descending"):
        raise ValueError("Specify ascending or descending")
    if geo_ids is not None and "BICOL" in (geo_ids := tuple(geo_ids)):
        raise ValueError("BICOL cannot participate in provincial rankings")
    spec, rows, request, reasons = observations(provider, indicator, scope="provincial", geo_ids=geo_ids,
                                                periods=None if period is None else (period,), sector=sector)
    if spec and ((spec.frequency != "static" and period is None) or ("sector" in spec.grain and sector is None)):
        raise ValueError("Select one reference period and, for sector indicators, one sector")
    return indicator_result(provider, "synthetic provincial comparison: dense rank", spec, rank_rows(rows, direction),
                            {**request, "direction": direction}, reasons)
