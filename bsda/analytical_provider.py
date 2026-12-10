"""Typed, read-only queries against a verified synthetic storage mirror."""

from contextlib import closing
from dataclasses import dataclass
from collections.abc import Iterable
import re

from .provider import unit
from .schema import KEYS, NOTICE, TYPES
from .storage import DATABASE, PUBLISHED, SCOPES, db_connect, fetch_records, identifier, inside, verify_storage


@dataclass
class Selection:
    status: str
    records: list[dict]
    reason: str | None = None


def values_of(values, kind, name, check):
    if isinstance(values, (str, bytes, dict)) or not isinstance(values, Iterable):
        raise ValueError(f"{name} must be a collection of {kind.__name__} values")
    result = set()
    for value in values:
        if type(value) is not kind or not check(value):
            raise ValueError(f"Invalid {name} filter: {value!r}")
        result.add(value)
    return sorted(result)


def price_basis(field):
    label = unit(field) or ""
    if label.startswith("synthetic 2018 PHP"):
        return "synthetic 2018 PHP"
    if label.startswith("nominal PHP"):
        return "nominal PHP"
    if label == "index (2018=100)":
        return "2018=100"
    if field == "annual_inflation_rate":
        return "CPI, same month of previous year"
    if field == "monthly_inflation_rate":
        return "CPI, previous month"
    if field == "annual_average_inflation_rate":
        return "annual mean CPI, previous year"
    return None


class AnalyticalProvider:
    def __init__(self, path=PUBLISHED):
        self._path = inside(path)
        self._manifest = verify_storage(self._path)

    @property
    def metadata(self):
        source = self._manifest["source"]
        return {
            **{f: source[f] for f in ("data_origin", "dataset_version", "generation_run_id",
                                      "simulation_seed", "scenario_id", "manifest_sha256")},
            "storage_schema_version": self._manifest["storage_schema_version"],
            "notice": NOTICE, "geography": ("province", "derived region"), "years": (2015, 2025),
            "scopes": SCOPES,
            "tables": {t: {
                "frequency": "monthly" if t == "inflation" else "static" if t == "geography" else "annual",
                "grain": KEYS[t],
                "units": {f: unit(f) for f in TYPES[t] if unit(f) is not None},
                "price_basis": {f: price_basis(f) for f in TYPES[t] if price_basis(f) is not None},
            } for t in TYPES},
        }

    def query(self, table, *, scope=None, geo_ids=None, years=None, months=None):
        """Return explicit availability; unscoped reads mirror the raw CSV tables."""
        if not isinstance(table, str) or not table:
            raise ValueError("table must be a nonempty string")
        if scope not in (None, *SCOPES):
            raise ValueError("scope must be regional or provincial")
        filters = (
            ("geo_id", geo_ids, str, lambda v: re.fullmatch(r"[A-Z][A-Z0-9_]{0,31}", v)),
            ("year", years, int, lambda v: 1 <= v <= 9999),
            ("month", months, int, lambda v: 1 <= v <= 12),
        )
        parsed = [(f, values_of(v, kind, f, check)) for f, v, kind, check in filters if v is not None]
        if table not in TYPES:
            return Selection("unavailable", [], "unknown table")
        where, parameters = [], []
        for field, values in parsed:
            if field not in TYPES[table]:
                return Selection("unavailable", [], f"{field} not supported at this table's grain")
            if not values:
                return Selection("unavailable", [], f"empty {field} selection")
            where.append(f"{identifier(field)} IN ({','.join('?' for _ in values)})")
            parameters.extend(values)
        with closing(db_connect(self._path / DATABASE, read_only=True)) as con:
            records = fetch_records(con, table, scope=scope, where=where, parameters=parameters)
        return Selection("ok", records) if records else Selection("unavailable", [], "no matching records")

    def records(self, table, **filters):
        return self.query(table, **filters).records
