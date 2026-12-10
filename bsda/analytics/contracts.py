"""Typed contracts, exact reference periods, and a shared provider adapter."""

from dataclasses import asdict, dataclass
import json
import math
import re
from typing import Literal

from ..schema import MONTHS, PROVENANCE, PROVINCES, REGION, SECTORS, VERSION, YEARS
from ..storage import RUN_ID
from .catalog import INDICATORS

Status = Literal["ok", "partial", "unavailable"]


@dataclass(frozen=True)
class Result:
    status: Status
    reasons: tuple[str, ...]
    requested: dict
    returned: dict
    method: str
    unit: str | None
    grain: tuple[str, ...]
    price_basis: str | None
    provenance: dict
    records: tuple[dict, ...]
    details: dict

    def to_dict(self):
        # Reject non-native and nonfinite values at the serialization boundary.
        return json.loads(json.dumps(asdict(self), allow_nan=False))


def provenance(provider):
    metadata = provider.metadata
    if (metadata["data_origin"], metadata["dataset_version"], metadata["generation_run_id"],
            metadata["simulation_seed"], metadata["scenario_id"]) != ("synthetic", VERSION, RUN_ID, 42, "baseline"):
        raise ValueError("Analytics require the approved seed-42 synthetic run")
    return {**{f: metadata[f] for f in PROVENANCE}, "notice": metadata["notice"],
            "source_manifest_sha256": metadata["manifest_sha256"],
            "storage_schema_version": metadata["storage_schema_version"]}


def result(provider, method, records, *, requested=None, returned=None, unit=None, grain=(), price_basis=None,
           reasons=(), usable=None, details=None):
    origin = provenance(provider)
    if usable is None:
        usable = bool(records)
    reasons = tuple(dict.fromkeys(reasons))
    status = ("partial" if reasons else "ok") if usable else "unavailable"
    if not usable and not reasons:
        reasons = ("no usable observations",)
    tagged = tuple({**row, **{f: origin[f] for f in PROVENANCE}} for row in records)
    return Result(status, reasons, requested or {}, returned or {}, method, unit, tuple(grain), price_basis,
                  origin, tagged, details or {})


def catalog_periods(frequency):
    if frequency == "static":
        return (None,)
    if frequency == "annual":
        return tuple(f"{y:04}" for y in YEARS)
    return tuple(f"{y:04}-{m:02}" for y in YEARS for m in MONTHS)


def periods_of(frequency, periods):
    if periods is None:
        return catalog_periods(frequency)
    if isinstance(periods, str) or frequency == "static":
        raise ValueError("Provide a collection of periods for a temporal indicator")
    pattern = r"[0-9]{4}" if frequency == "annual" else r"[0-9]{4}-(0[1-9]|1[0-2])"
    found = set()
    for p in periods:
        if type(p) is int and frequency == "annual":
            p = f"{p:04}"
        if not isinstance(p, str) or not re.fullmatch(pattern, p) or p[:4] == "0000":
            raise ValueError(f"Invalid {frequency} period: {p!r}")
        found.add(p)
    return tuple(sorted(found))


def ordinal(period):
    y, _, m = period.partition("-")
    return int(y) * 12 + int(m) - 1 if m else int(y)


def period_at(value, frequency):
    if frequency == "annual":
        return f"{value:04}" if 1 <= value <= 9999 else None
    year, month = divmod(value, 12)
    return f"{year:04}-{month + 1:02}" if 1 <= year <= 9999 else None


def row_period(row):
    if "month" in row:
        return f"{row['year']:04}-{row['month']:02}"
    return f"{row['year']:04}" if "year" in row else None


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def observations(provider, indicator, *, scope, geo_ids=None, periods=None, sector=None):
    """Return typed rows via scoped provider queries and exact-period post-filtering."""
    provenance(provider)
    if scope not in ("regional", "provincial"):
        raise ValueError("Explicit regional or provincial scope is required")
    spec = INDICATORS.get(indicator)
    if spec is None:
        return None, [], {"indicator": indicator, "scope": scope}, ("unknown or unavailable indicator",)
    if sector is not None and (sector not in SECTORS or "sector" not in spec.grain):
        raise ValueError("Sector is invalid for this indicator")
    requested_periods = periods_of(spec.frequency, periods)
    if isinstance(geo_ids, (str, bytes, dict)):
        raise ValueError("Provide a collection of geographic IDs")
    geos = None if geo_ids is None else tuple(geo_ids)
    if geos is not None:
        if any(type(g) is not str for g in geos):
            raise ValueError("Expected string geographic IDs")
        geos = tuple(sorted(set(geos)))
    requested = {"indicator": indicator, "scope": scope, "geo_ids": geos,
                 "periods": requested_periods, "sector": sector}
    years = None if spec.frequency == "static" else {int(p[:4]) for p in requested_periods}
    months = {int(p[5:]) for p in requested_periods} if spec.frequency == "monthly" else None
    selection = provider.query(spec.table, scope=scope, geo_ids=geos, years=years, months=months)
    dates = set(requested_periods)
    rows = [{"geo_id": row["geo_id"], "period": row_period(row), "indicator": indicator,
             **({"sector": row["sector"]} if "sector" in row else {}),
             "value": row[spec.field] if finite(row[spec.field]) else None}
            for row in selection.records if row_period(row) in dates and (sector is None or row["sector"] == sector)]
    seen = set()
    for row in rows:
        k = row["geo_id"], row["period"], row.get("sector")
        if k in seen:
            raise ValueError(f"Duplicate observation key: {k}")
        seen.add(k)
    reasons = []
    if not rows:
        reasons.append(selection.reason or "no matching observations")
    if dates - {r["period"] for r in rows}:
        reasons.append("requested periods not available")
    expected_geos = set(geos) if geos is not None else {REGION} if scope == "regional" else set(PROVINCES)
    if expected_geos - {r["geo_id"] for r in rows}:
        reasons.append("requested geographies not available")
    expected_sectors = (sector,) if sector else SECTORS if "sector" in spec.grain else (None,)
    requested_keys = {(g, p, s) for g in expected_geos or {r["geo_id"] for r in rows}
                      for p in dates for s in expected_sectors}
    if requested_keys - seen and rows:
        reasons.append("some requested geography-period keys are missing")
    if any(r["value"] is None for r in rows):
        reasons.append("some reference values are null")
    return spec, rows, requested, reasons


def coverage(rows):
    return {"periods": sorted({r["period"] for r in rows if r.get("period") is not None}),
            "geo_ids": sorted({r["geo_id"] for r in rows if "geo_id" in r}),
            "observations": len(rows)}


def indicator_result(provider, method, spec, rows, requested, reasons, **options):
    return result(provider, method, rows, requested=requested, returned=options.pop("returned", coverage(rows)),
                  unit=options.pop("unit", spec.unit if spec else None),
                  price_basis=spec.price_basis if spec else None, grain=spec.grain if spec else (),
                  reasons=reasons, usable=options.pop("usable", any(r["value"] is not None for r in rows)), **options)
