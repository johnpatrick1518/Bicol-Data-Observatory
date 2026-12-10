"""Canonical schema, serialization and typed CSV parsing."""

import csv
import hashlib
import json
import math

PROVINCES = {
    "ALB": "Albay", "CAN": "Camarines Norte", "CAS": "Camarines Sur",
    "CAT": "Catanduanes", "MAS": "Masbate", "SOR": "Sorsogon",
}
REGION = "BICOL"
NAMES = {**PROVINCES, REGION: "Region V"}
YEARS = range(2015, 2026)
MONTHS = range(1, 13)
SECTORS = ("Agriculture", "Industry", "Services")
VERSION = "1.0"
GENERATOR_VERSION = "1.0.0"
NOTICE = (
    "Bicol Data Observatory is an independent synthetic-data demonstration. "
    "Socioeconomic values, relationships, forecasts and scenarios are simulated, not official "
    "Bicol statistics. Not affiliated with or endorsed by any government agency; not for policy, "
    "financial or public planning decisions."
)
PROVENANCE = dict(data_origin=str, dataset_version=str, simulation_seed=int,
                  scenario_id=str, generation_run_id=str)
ANNUAL = "geo_id year"
LAYOUT = {
    "geography": ("geo_id", "geo_name:s geo_level:s parent_geo_id:s? land_area_km2:f "
                  "land_area_origin:s geo_name_origin:s boundary_source:s?"),
    "demographics": (ANNUAL, "population:i population_growth_rate:f? population_density:f "
                     "household_population:i household_count:i average_household_size:f "
                     "urban_population_share:f urban_population:i"),
    "poverty": (ANNUAL, "poverty_incidence_families:f poverty_incidence_population:f poor_families:i "
                "poor_population:i annual_per_capita_poverty_threshold:f food_threshold:f"),
    "income": (ANNUAL, "family_count:i average_family_income:f average_family_expenditure:f "
               "average_family_savings:f real_family_income:f savings_rate:f"),
    "economy": (ANNUAL, "nominal_gdp:f real_gdp:f economic_growth_rate:f? gdp_per_capita:f gdp_deflator:f"),
    "economic_sectors": (f"{ANNUAL} sector", "nominal_sector_output:f real_sector_output:f "
                         "sector_share:f sector_growth_rate:f?"),
    "employment": (ANNUAL, "working_age_population:i labor_force:i employed_population:i "
                   "unemployed_population:i underemployed_population:i employment_rate:f "
                   "unemployment_rate:f underemployment_rate:f labor_force_participation_rate:f"),
    "inflation": (f"{ANNUAL} month", "consumer_price_index:f monthly_inflation_rate:f? "
                  "annual_inflation_rate:f? food_price_index:f"),
}
JOIN = {
    "demographics": "population population_growth_rate population_density",
    "poverty": "poverty_incidence_families poverty_incidence_population annual_per_capita_poverty_threshold",
    "income": "average_family_income average_family_expenditure average_family_savings real_family_income",
    "economy": "nominal_gdp real_gdp economic_growth_rate gdp_per_capita",
    "employment": "employment_rate unemployment_rate underemployment_rate labor_force_participation_rate",
}
source_tokens = {token.split(":")[0]: token for _, fields in LAYOUT.values() for token in fields.split()}
LAYOUT["socioeconomic_indicators"] = (
    ANNUAL, " ".join(source_tokens[field] for fields in JOIN.values() for field in fields.split())
    + " annual_average_cpi:f annual_average_inflation_rate:f?"
)
KEYS = {table: tuple(keys.split()) for table, (keys, _) in LAYOUT.items()}
TYPES, NULLABLE = {}, {}
for table, (keys, fields) in LAYOUT.items():
    TYPES[table] = {k: int if k in ("year", "month") else str for k in keys.split()}
    NULLABLE[table] = set()
    for token in fields.split():
        name, kind = token.split(":")
        TYPES[table][name] = {"s": str, "i": int, "f": float}[kind[0]]
        if kind.endswith("?"):
            NULLABLE[table].add(name)
    TYPES[table].update(PROVENANCE)

COUNTS = dict(zip(LAYOUT, (7, 77, 77, 77, 77, 231, 77, 924, 77), strict=True))


def key(table, row):
    return tuple(row[k] for k in KEYS[table])


def canonical_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_hash(path):
    return sha(path.read_bytes())


def write_csv(path, table, rows):
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(TYPES[table])
        for row in sorted(rows, key=lambda row: key(table, row)):
            writer.writerow("" if v is None else repr(v) if type(v) is float else v
                            for v in (row[name] for name in TYPES[table]))


def read_csv(path, table):
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        if next(reader, None) != list(TYPES[table]):
            raise ValueError(f"{table}: incorrect CSV header")
        rows = []
        for line, fields in enumerate(reader, 2):
            try:
                row = {}
                for (name, kind), value in zip(TYPES[table].items(), fields, strict=True):
                    if not value:
                        if name not in NULLABLE[table]:
                            raise ValueError(f"empty required field {name}")
                        row[name] = None
                    else:
                        parsed = kind(value)
                        if kind is int and str(parsed) != value:
                            raise ValueError(f"noncanonical integer {name}")
                        if kind is float and (not math.isfinite(parsed) or repr(parsed) != value):
                            raise ValueError(f"noncanonical float {name}")
                        row[name] = parsed
                rows.append(row)
            except ValueError as exc:
                raise ValueError(f"{table}:{line}: {exc}") from exc
    if rows != sorted(rows, key=lambda row: key(table, row)):
        raise ValueError(f"{table}: noncanonical key order")
    return rows
