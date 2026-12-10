"""Fail-closed acceptance checks on typed records, independent of generation math."""

from dataclasses import dataclass
from math import fsum, isfinite

from .schema import COUNTS, JOIN, KEYS, MONTHS, NAMES, NULLABLE, PROVINCES, REGION, SECTORS, TYPES, VERSION, YEARS, key


@dataclass(frozen=True)
class Finding:
    rule: str
    table: str
    key: tuple
    expected: object
    actual: object
    severity: str = "critical"
    disposition: str = "reject"


class ValidationError(ValueError):
    def __init__(self, findings):
        self.findings = tuple(findings)
        super().__init__("\n".join(map(str, self.findings)))


def lag(value, previous):
    return None if previous is None else 100 * (value / previous - 1)


def validate(tables, *, seed, run_id):
    """Check V01–V13 and record provenance (V15); raise with diagnostics."""
    findings = []
    passed = [f"V{i:02}" for i in range(1, 14)] + ["V15"]

    def check(rule, table, k, expected, actual, *, tolerance=None):
        same = (abs(expected - actual) <= tolerance if tolerance is not None else
                abs(expected - actual) <= 1e-8 + 1e-9 * max(abs(expected), abs(actual))
                if type(expected) is float and type(actual) is float else expected == actual)
        if not same:
            findings.append(Finding(rule, table, k, expected, actual))

    def stop_if_invalid():
        if findings:
            raise ValidationError(findings)

    check("V01", "*", (), set(TYPES), set(tables))
    stop_if_invalid()
    for t, fields in TYPES.items():
        for i, row in enumerate(tables[t]):
            check("V01", t, (i,), set(fields), set(row))
            for field, kind in fields.items():
                if field in row and row[field] is not None:
                    check("V01", t, (i, field), kind, type(row[field]))
                elif field in row:
                    check("V05", t, (i, field), True, field in NULLABLE[t])
    stop_if_invalid()

    idx = {}
    annual_keys = {(p, y) for p in NAMES for y in YEARS}
    for t, fields in TYPES.items():
        idx[t] = {}
        wanted = ({(p,) for p in NAMES} if t == "geography" else
                  {(p, y, s) for p, y in annual_keys for s in SECTORS} if t == "economic_sectors" else
                  {(p, y, m) for p, y in annual_keys for m in MONTHS} if t == "inflation" else annual_keys)
        check("V03", t, (), COUNTS[t], len(tables[t]))
        for row in tables[t]:
            k = key(t, row)
            check("V02", t, k, False, k in idx[t])
            check("V02", t, k, True, row["geo_id"] in NAMES)
            idx[t][k] = row
            for f, expected in dict(data_origin="synthetic", dataset_version=VERSION,
                                    simulation_seed=seed, scenario_id="baseline", generation_run_id=run_id).items():
                check("V15", t, (*k, f), expected, row[f])
            for f, kind in fields.items():
                v = row[f]
                if f in NULLABLE[t]:
                    expected_null = (f == "boundary_source" or
                                     f == "parent_geo_id" and k[0] == REGION or
                                     len(k) > 1 and k[1] == 2015 and
                                     (f != "monthly_inflation_rate" or k[2] == 1))
                    check("V05", t, (*k, f), expected_null, v is None)
                if v is None:
                    continue
                if kind is int and f not in KEYS[t]:
                    check("V04", t, (*k, f), True, 0 <= v <= 2**63 - 1)
                if kind is float:
                    check("V04", t, (*k, f), True, isfinite(v))
                    if (f.endswith(("rate", "share")) or f.startswith("poverty_incidence")) and not any(
                        word in f for word in ("growth", "inflation")
                    ):
                        check("V04", t, (*k, f), True, 0 <= v <= 100)
                    elif not any(word in f for word in ("growth", "inflation")):
                        check("V04", t, (*k, f), True, v > 0)
            for f in ("population", "household_population", "household_count", "family_count",
                      "working_age_population", "labor_force", "employed_population"):
                if f in row:
                    check("V04", t, (*k, f), True, row[f] > 0)
            if t == "geography" and k[0] in NAMES:
                p = k[0]
                for f, expected in dict(geo_name=NAMES[p], geo_level="region" if p == REGION else "province",
                                        parent_geo_id=None if p == REGION else REGION).items():
                    check("V02", t, (*k, f), expected, row[f])
                for f, expected in dict(land_area_origin="synthetic", geo_name_origin="real_reference").items():
                    check("V15", t, (*k, f), expected, row[f])
        check("V03", t, (), (), tuple(sorted(wanted ^ idx[t].keys())))
    stop_if_invalid()

    geo, demo, poverty, income, econ, sector, jobs, prices, joined = (idx[t] for t in TYPES)
    cpi = {}

    def close(rule, t, k, row, **expected):
        for name, value in expected.items():
            check(rule, t, (*k, name), value, row[name])

    for p in NAMES:
        for f in ("consumer_price_index", "food_price_index"):
            check("V11", "inflation", (p, 2018, f), 100.0, fsum(prices[p, 2018, m][f] for m in MONTHS) / 12)
        check("V11", "economy", (p, 2018, "gdp_deflator"), 100.0, econ[p, 2018]["gdp_deflator"])
        for y in YEARS:
            k = p, y
            cpi[k] = fsum(prices[p, y, m]["consumer_price_index"] for m in MONTHS) / 12
            for m in MONTHS:
                mk = p, y, m
                cur = prices[mk]["consumer_price_index"]
                prev = prices.get((p, y, m - 1) if m != 1 else (p, y - 1, 12))
                yoy = prices.get((p, y - 1, m))
                close("V11", "inflation", mk, prices[mk],
                      monthly_inflation_rate=lag(cur, prev["consumer_price_index"] if prev else None),
                      annual_inflation_rate=lag(cur, yoy["consumer_price_index"] if yoy else None))
            d, q, i, e, j = demo[k], poverty[k], income[k], econ[k], jobs[k]
            pop, hh, f, urb = (d[x] for x in ("population", "household_population", "household_count", "urban_population"))
            w, lf, emp, ue, under = (j[x] for x in ("working_age_population", "labor_force",
                                                   "employed_population", "unemployed_population", "underemployed_population"))
            check("V06", "demographics", k, True, f <= hh <= pop and urb <= pop and w <= pop)
            close("V06", "demographics", k, d, population_density=pop / geo[p,]["land_area_km2"],
                  average_household_size=hh / f, urban_population_share=urb * 100 / pop,
                  population_growth_rate=lag(pop, demo[p, y - 1]["population"] if y > 2015 else None))
            check("V07", "employment", k, True, lf <= w and under <= emp)
            check("V07", "employment", (*k, "employed+unemployed"), lf, emp + ue)
            close("V07", "employment", k, j, employment_rate=emp * 100 / lf,
                  unemployment_rate=ue * 100 / lf, underemployment_rate=under * 100 / emp,
                  labor_force_participation_rate=lf * 100 / w)
            check("V07", "employment", (*k, "rate sum"), 100.0,
                  j["employment_rate"] + j["unemployment_rate"], tolerance=1e-8)
            poor_f, poor_p = q["poor_families"], q["poor_population"]
            check("V08", "poverty", k, True, poor_f <= f and poor_f <= poor_p <= hh - (f - poor_f)
                  and (poor_f != 0 or poor_p == 0) and (poor_f != f or poor_p == hh)
                  and q["food_threshold"] <= q["annual_per_capita_poverty_threshold"])
            close("V08", "poverty", k, q, poverty_incidence_families=poor_f * 100 / f,
                  poverty_incidence_population=poor_p * 100 / pop,
                  food_threshold=.70 * q["annual_per_capita_poverty_threshold"])
            if p != REGION:
                close("V08", "poverty", k, q, annual_per_capita_poverty_threshold=25000 * cpi[k] / cpi[p, 2015])
            a, expense = i["average_family_income"], i["average_family_expenditure"]
            close("V09", "income", k, i, family_count=f, average_family_savings=a - expense,
                  savings_rate=(a - expense) * 100 / a)
            if p != REGION:
                close("V09", "income", k, i, real_family_income=a * 100 / cpi[k])
            else:
                weighted_income = fsum(income[pv, y]["real_family_income"] * demo[pv, y]["household_count"] / f
                                       for pv in PROVINCES)
                close("V09", "income", k, i, real_family_income=weighted_income)
            real, nom = e["real_gdp"], e["nominal_gdp"]
            close("V10", "economy", k, e, real_gdp=fsum(sector[p, y, s]["real_sector_output"] for s in SECTORS),
                  nominal_gdp=fsum(sector[p, y, s]["nominal_sector_output"] for s in SECTORS),
                  gdp_per_capita=nom / pop, gdp_deflator=100 * nom / real,
                  economic_growth_rate=lag(real, econ[p, y - 1]["real_gdp"] if y > 2015 else None))
            for s in SECTORS:
                row = sector[p, y, s]
                close("V10", "economic_sectors", (p, y, s), row,
                      sector_share=row["nominal_sector_output"] * 100 / nom,
                      sector_growth_rate=lag(row["real_sector_output"],
                                             sector[p, y - 1, s]["real_sector_output"] if y > 2015 else None))
                if p != REGION:
                    close("V10", "economic_sectors", (p, y, s), row,
                          nominal_sector_output=row["real_sector_output"] * e["gdp_deflator"] / 100)
            check("V10", "economic_sectors", (*k, "share sum"), 100.0,
                  fsum(sector[p, y, s]["sector_share"] for s in SECTORS), tolerance=1e-8)
            for t, fields in JOIN.items():
                for f in fields.split():
                    check("V13", "socioeconomic_indicators", (*k, f), True, joined[k][f] == idx[t][k][f])
            close("V13", "socioeconomic_indicators", k, joined[k], annual_average_cpi=cpi[k],
                  annual_average_inflation_rate=lag(cpi[k], cpi.get((p, y - 1))))

    close("V12", "geography", (REGION,), geo[REGION,],
          land_area_km2=fsum(geo[p,]["land_area_km2"] for p in PROVINCES))
    for y in YEARS:
        k = REGION, y
        for t, fields in {
            "demographics": "population household_population household_count urban_population",
            "employment": "working_age_population labor_force employed_population unemployed_population underemployed_population",
            "poverty": "poor_families poor_population", "income": "family_count", "economy": "real_gdp nominal_gdp",
        }.items():
            close("V12", t, k, idx[t][k], **{
                f: (sum if TYPES[t][f] is int else fsum)(idx[t][p, y][f] for p in PROVINCES)
                for f in fields.split()})
        for s in SECTORS:
            close("V12", "economic_sectors", (*k, s), sector[*k, s], **{
                f: fsum(sector[p, y, s][f] for p in PROVINCES)
                for f in ("real_sector_output", "nominal_sector_output")})
        for t, fields, basis, weight_year in (
            ("income", "average_family_income average_family_expenditure average_family_savings real_family_income",
             "household_count", y),
            ("poverty", "annual_per_capita_poverty_threshold food_threshold", "population", y),
            ("inflation", "consumer_price_index food_price_index", "household_count", 2015),
        ):
            total = sum(demo[p, weight_year][basis] for p in PROVINCES)
            for suffix in ((m,) for m in MONTHS) if t == "inflation" else ((),):
                close("V12", t, (*k, *suffix), idx[t][*k, *suffix], **{
                    f: fsum(idx[t][p, y, *suffix][f] * demo[p, weight_year][basis] / total for p in PROVINCES)
                    for f in fields.split()})
    stop_if_invalid()
    return tuple(passed)


def review_outliers(tables):
    """Flag valid unusual observations separately; no mutation or rejection."""
    return tuple(Finding("V17", "inflation", key("inflation", row), "MoM change within ±5% review band",
                         row["monthly_inflation_rate"], "warning", "review")
                 for row in tables["inflation"] if row["monthly_inflation_rate"] is not None
                 and abs(row["monthly_inflation_rate"]) > 5)
