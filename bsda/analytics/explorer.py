"""Typed dataset exploration using the read-only provider."""

from dataclasses import dataclass
import operator

from ..schema import KEYS, NULLABLE, PROVENANCE, TYPES, key
from .contracts import coverage, finite, provenance, result, row_period


@dataclass(frozen=True)
class Filter:
    field: str
    op: str
    value: int | float | str | None


OPS = {"eq": operator.eq, "ne": operator.ne, "lt": operator.lt, "le": operator.le,
       "gt": operator.gt, "ge": operator.ge}


def _conditions(table, filters):
    for condition in filters:
        if not isinstance(condition, Filter) or condition.field not in TYPES[table]:
            raise ValueError("Unknown filter column")
        value = condition.value
        kind = TYPES[table][condition.field]
        if condition.op in ("is_null", "is_not_null"):
            if value is not None:
                raise ValueError("Null predicates take no value")
        elif (condition.op not in OPS or not (type(value) is kind or kind is float and type(value) is int)
              or kind in (float, int) and not finite(value)):
            raise ValueError("Invalid typed predicate")
        yield condition


def _matches(row, condition):
    value = row[condition.field]
    if condition.op == "is_null":
        return value is None
    if condition.op == "is_not_null":
        return value is not None
    return value is not None and OPS[condition.op](value, condition.value)


def explore(provider, table, *, scope, geo_ids=None, years=None, months=None, filters=(),
            columns=None, sort=(), limit=50, offset=0):
    provenance(provider)
    if scope not in ("regional", "provincial"):
        raise ValueError("Explicit scope required")
    if type(limit) is not int or not 1 <= limit <= 1624 or type(offset) is not int or offset < 0:
        raise ValueError("Invalid pagination")
    if table not in TYPES:
        return result(provider, "dataset exploration", [], requested={"table": table}, reasons=("unknown dataset",))
    if any(isinstance(v, (str, bytes, dict)) for v in (geo_ids, years, months, columns)):
        raise ValueError("Expected collections for selectors and columns")
    query = {f: tuple(v) if v is not None else None
             for f, v in (("geo_ids", geo_ids), ("years", years), ("months", months))}
    supplied = tuple(TYPES[table]) if columns is None else tuple(columns)
    if len(supplied) != len(set(supplied)) or any(f not in TYPES[table] for f in supplied):
        raise ValueError("Unknown or repeated selected column")
    selected = tuple(dict.fromkeys((*supplied, *PROVENANCE)))
    sorting = tuple(sort)
    for f, direction in sorting:
        if f not in TYPES[table] or direction not in ("asc", "desc"):
            raise ValueError("Invalid sort")
    conditions = tuple(_conditions(table, filters))
    # The provider binds geography/time values. Additional scalar predicates run over
    # its returned typed rows; they are never interpolated into SQL.
    source = provider.query(table, scope=scope, **query)
    req = {"table": table, "scope": scope, **query, "filters": [vars(c) for c in conditions],
           "columns": selected, "sort": sorting, "offset": offset, "limit": limit}
    reasons = []
    for arg, field in (("geo_ids", "geo_id"), ("years", "year"), ("months", "month")):
        if query[arg] is not None and set(query[arg]) - {r.get(field) for r in source.records}:
            reasons.append(f"some requested {arg} are unavailable")
    filtered = sorted((row for row in source.records if all(_matches(row, c) for c in conditions)),
                      key=lambda row: key(table, row))
    if source.records and query["years"] is not None and "year" in TYPES[table]:
        requested_dates = {(g, y, m) for g in (query["geo_ids"] if query["geo_ids"] is not None else
                                               {r["geo_id"] for r in source.records})
                           for y in query["years"] for m in (query["months"] or (None,))}
        returned_dates = {(r["geo_id"], r["year"], r.get("month") if query["months"] is not None else None)
                          for r in source.records}
        if requested_dates - returned_dates:
            reasons.append("some requested geography-period keys are unavailable")
    for f, direction in reversed(sorting):
        complete = sorted((r for r in filtered if r[f] is not None), key=lambda r: r[f], reverse=direction == "desc")
        filtered = complete + [r for r in filtered if r[f] is None]
    stop = offset + limit
    page = filtered[offset:stop]
    empty_reason = source.reason or ("offset beyond matching records" if filtered else "no matching records")
    return result(provider, "typed dataset exploration", [{f: row[f] for f in selected} for row in page],
                  requested=req, returned=coverage([{**row, "period": row_period(row)} for row in page]),
                  grain=KEYS[table], reasons=reasons if page else [*reasons, empty_reason],
                  details={"source_rows": len(source.records), "filtered_rows": len(filtered),
                           "next_offset": stop if stop < len(filtered) else None,
                           "missing_by_column": {f: sum(row[f] is None for row in filtered) for f in selected},
                           "nullable_columns": sorted(NULLABLE[table] & set(selected))})
