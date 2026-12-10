"""Exact provincial observations joined to the independently verified geometry."""

from ..analytics.catalog import INDICATORS
from ..analytics.contracts import periods_of, provenance
from ..analytics.profiles import series
from ..schema import PROVINCES, SECTORS
from .contracts import GeographicResult


def province_summary(provider, geo_id, indicator, **selectors):
    if geo_id not in PROVINCES:
        raise ValueError("Select one province; query regional summaries separately")
    return series(provider, indicator, scope="provincial", geo_ids=[geo_id], **selectors)


def join(provider, geometries, boundary_manifest, indicator, *, periods=None, sector=None):
    origin = provenance(provider)
    boundary = {k: boundary_manifest[k] for k in ("boundary_id", "boundary_vintage", "derived_sha256",
                                                   "source_sha256", "license_url", "attribution", "vintage_notice")}
    if set(geometries) - set(PROVINCES):
        raise ValueError("Provincial maps cannot include unknown features or BICOL")
    spec = INDICATORS.get(indicator)
    if spec is None:
        return GeographicResult("unavailable", ("unknown indicator",), {"periods": periods}, {},
                                indicator, None, None, origin, boundary, ())
    if "sector" in spec.grain and sector not in SECTORS:
        raise ValueError("Select exactly one sector for sector indicators")
    requested = periods_of(spec.frequency, periods)
    selection = series(provider, indicator, scope="provincial",
                       periods=None if spec.frequency == "static" else requested, sector=sector)
    if selection.unit != spec.unit or selection.price_basis != spec.price_basis or selection.grain != spec.grain:
        raise ValueError("Incompatible measurement metadata")
    index = {}
    for r in selection.records:
        key = r["geo_id"], r["period"]
        if key in index or r["geo_id"] not in PROVINCES or r["period"] not in requested or r.get("sector") != sector:
            raise ValueError("Duplicate or mismatched observation key")
        index[key] = r["value"]
    positions = {}
    for geo, shape in geometries.items():
        point = shape.representative_point()
        if not shape.contains(point):
            raise ValueError(f"{geo}: representative point not inside province")
        positions[geo] = [point.x, point.y]
    rows = tuple({"geo_id": geo, "name": name, "period": period, "sector": sector,
                  "value": index.get((geo, period)), "point": positions.get(geo),
                  "data_origin": origin["data_origin"], "generation_run_id": origin["generation_run_id"],
                  "dataset_version": origin["dataset_version"], "scenario_id": origin["scenario_id"],
                  "simulation_seed": origin["simulation_seed"]}
                 for period in requested for geo, name in PROVINCES.items())
    reasons = list(selection.reasons)
    if set(positions) != set(PROVINCES):
        reasons.append("provincial geometry missing; tabular values retained")
    if any(r["value"] is None for r in rows):
        reasons.append("some requested observations unavailable")
    available = sum(r["value"] is not None for r in rows)
    return GeographicResult(("partial" if reasons else "ok") if available else "unavailable",
                            tuple(dict.fromkeys(reasons)), {"periods": requested, "sector": sector},
                            {"values": available, "geometries": len(positions),
                             "periods": [p for p in requested if any(
                                 r["period"] == p and r["value"] is not None for r in rows)]},
                            indicator, spec.unit, spec.price_basis, origin, boundary, rows)
