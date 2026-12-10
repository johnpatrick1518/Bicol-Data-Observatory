"""Seeded provincial simulation and derived regional aggregation."""

import json
import math
from pathlib import Path

import numpy as np

from .schema import (GENERATOR_VERSION, JOIN, LAYOUT, MONTHS, NAMES, PROVINCES,
                     REGION, SECTORS, VERSION, YEARS, canonical_json, sha)

ROOT = Path(__file__).resolve().parents[1]
STREAMS = dict(population=1, household=2, urban=3, working_age=4,
               macro_gdp=5, macro_price=6, cpi=7, food=8, deflator=9,
               sector=10, participation=11, unemployment=12, underemployment=13,
               income=14, expenditure=15, poverty=16)
BOUNDS = {
    "population": (10000, 10000000), "area": (100, 20000),
    "population_growth": (-2, 4), "gdp_growth": (-20, 20), "price_drift": (-5, 20),
    "income_growth": (-15, 25), "household_size": (2, 8),
    "poverty": (0, 100), "unemployment": (0, 100), "urban": (0, 100),
    "participation": (0, 100), "gdp_per_person": (0, math.inf), "income": (0, math.inf),
}


def normalize(config):
    if not isinstance(config, dict) or set(config) != {"seed", "years", "provinces"}:
        raise ValueError("Expected exactly seed, years and provinces")
    seed, years, profiles = (config[k] for k in ("seed", "years", "provinces"))
    if type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("Seed must be a uint32")
    if type(years) is not list or any(type(y) is not int for y in years) or years != [2015, 2025]:
        raise ValueError("V1.0 calendar must be [2015, 2025]")
    if not isinstance(profiles, dict) or set(profiles) != set(PROVINCES):
        raise ValueError("V1.0 requires the six specified provinces")
    normalized = {}
    for p in PROVINCES:
        profile = profiles[p]
        if not isinstance(profile, dict) or set(profile) != set(BOUNDS) | {"sectors"}:
            raise ValueError(f"{p}: invalid profile keys")
        out = {}
        for k, (lo, hi) in BOUNDS.items():
            v = profile[k]
            if (type(v) not in (int, float) or not lo <= v <= hi or
                    v == math.inf or (k == "population" and type(v) is not int)):
                raise ValueError(f"{p}.{k}: value outside domain")
            if (k in ("income", "gdp_per_person") and v == 0) or (k == "unemployment" and v == 100):
                raise ValueError(f"{p}.{k}: zero required denominator or nonpositive money")
            try:
                out[k] = v if k == "population" else float(v) + 0.0
            except OverflowError as exc:
                raise ValueError(f"{p}.{k}: value not representable") from exc
        weights = profile["sectors"]
        if (not isinstance(weights, list) or len(weights) != 3 or
                any(type(w) not in (int, float) or not 0 < w < math.inf for w in weights)):
            raise ValueError(f"{p}.sectors: three strictly positive finite weights required")
        try:
            weights = [float(w) for w in weights]
            fractions = [(w / max(weights)) / sum(x / max(weights) for x in weights) for w in weights]
        except OverflowError as exc:
            raise ValueError(f"{p}.sectors: weights not representable") from exc
        if not all(f > 0 for f in fractions):
            raise ValueError(f"{p}.sectors: zero normalized output")
        out["sectors"] = weights
        normalized[p] = out
    return {"seed": seed, "years": years.copy(), "provinces": normalized}


def load_config(path):
    def unique(pairs):
        result = {}
        for k, v in pairs:
            if k in result:
                raise ValueError(f"Duplicate JSON key: {k}")
            result[k] = v
        return result

    return normalize(json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique))


def fingerprint(config):
    return sha(canonical_json({"config": config, "dataset_version": VERSION,
                               "generator_version": GENERATOR_VERSION}))


def noise(seed, component, province, year, sigma, month=0, sector=0):
    child = np.random.SeedSequence(seed, spawn_key=(STREAMS[component], province, year - 2015, month, sector))
    return float(np.random.Generator(np.random.PCG64(child)).normal(0, sigma))


def clip(value, lo, hi):
    return min(max(value, lo), hi)


def average(values):
    values = list(values)
    return sum(values) / len(values)


def pct(n, d):
    if d <= 0:
        raise ValueError("Clean generation encountered a nonpositive denominator")
    return 100 * (n / d)


def growth(value, previous):
    if previous is None:
        return None
    if previous <= 0:
        raise ValueError("Clean generation encountered a nonpositive lag denominator")
    return 100 * (value / previous - 1)


def require_positive(*values):
    if not all(math.isfinite(v) and v > 0 for v in values):
        raise ValueError("Clean generation encountered a nonpositive or nonfinite monetary value")


def prices(seed, pid, drift):
    series = []
    for component, offset, sigma in (("cpi", 0, .0025), ("food", .008, .004)):
        raw = {}
        value = 100.0
        for y in YEARS:
            common = noise(seed, "macro_price", 0, y, .005)
            for m in MONTHS:
                if (y, m) != (2015, 1):
                    value *= math.exp(math.log1p(drift + offset) / 12 +
                                      .0015 * math.sin(2 * math.pi * (m - 1) / 12) +
                                      noise(seed, component, pid, y, sigma, month=m) + common / 12)
                raw[y, m] = value
        base = average(raw[2018, m] for m in MONTHS)
        series.append({k: 100 * (v / base) for k, v in raw.items()})
    raw_d = {2015: 100.0}
    for y in list(YEARS)[1:]:
        delta = drift + noise(seed, "deflator", pid, y, .006) + noise(seed, "macro_price", 0, y, .005)
        raw_d[y] = raw_d[y - 1] * (1 + clip(delta, -.10, .25))
    return *series, {y: 100 * (v / raw_d[2018]) for y, v in raw_d.items()}


def simulate(seed, pid, profile):
    """Return count/monetary primitives prior to rate calculation."""
    drift = profile["price_drift"] / 100
    cpi, food, deflator = prices(seed, pid, drift)
    annual = {y: average(cpi[y, m] for m in MONTHS) for y in YEARS}
    pop = profile["population"]
    u0 = u = profile["unemployment"] / 100
    q = profile["poverty"] / 100
    income = profile["income"]
    weights = [w / max(profile["sectors"]) for w in profile["sectors"]]
    real = [pop * profile["gdp_per_person"] * (w / sum(weights)) for w in weights]
    require_positive(*real, sum(real))
    history = {}
    for y in YEARS:
        def n(component, sigma, sector=0):
            return noise(seed, component, pid, y, sigma, sector=sector)

        if y != 2015:
            pop = round(pop * (1 + clip(profile["population_growth"] / 100 + n("population", .002), -.03, .05)))
        hh_pop = round(.985 * pop)
        size = clip(profile["household_size"] - .025 * (y - 2015) + n("household", .04), 2, 8)
        families = max(1, round(hh_pop / size))
        urban = round(pop * clip(profile["urban"] / 100 + .003 * (y - 2015) + n("urban", .005), .05, .95))
        working = round(pop * clip(.67 + n("working_age", .006), .50, .80))
        lf = round(working * clip(profile["participation"] / 100 + n("participation", .008), .40, .85))
        if y != 2015:
            previous_gdp, previous_u = sum(real), u
            common = noise(seed, "macro_gdp", 0, y, .008)
            real = [v * (1 + clip(profile["gdp_growth"] / 100 + common + offset + n("sector", .012, i),
                                  -.25, .30))
                    for i, (v, offset) in enumerate(zip(real, (-.008, .002, .006)), 1)]
            require_positive(*real, sum(real))
            g = sum(real) / previous_gdp - 1
            u = clip(u - .15 * (g - .03) + n("unemployment", .004), .01, .30)
            delta = (profile["income_growth"] / 100 + .20 * (g - .04) +
                     .30 * (annual[y] / annual[y - 1] - 1 - drift) + n("income", .012))
            income *= 1 + clip(delta, -.20, .35)
        unemployed = round(lf * u)
        employed = lf - unemployed
        underemployed = round(employed * clip(.14 + .5 * (u - u0) + n("underemployment", .008), .02, .40))
        expenditure = income * clip(.82 + .25 * (u - u0) + n("expenditure", .015), .65, .97)
        real_income = 100 * (income / annual[y])
        nominal = [v * (deflator[y] / 100) for v in real]
        require_positive(income, expenditure, real_income, income - expenditure, *nominal, sum(nominal))
        if y != 2015:
            delta = real_income / history[y - 1]["real_family_income"] - 1
            q = clip(q - .30 * delta + .25 * (u - previous_u) + n("poverty", .007), .02, .65)
        k = round(families * q)
        poor = 0 if k == 0 else hh_pop if k == families else clip(
            round(k * 1.15 * hh_pop / families), k, hh_pop - (families - k))
        threshold = 25000 * (annual[y] / annual[2015])
        history[y] = dict(
            population=pop, household_population=hh_pop, household_count=families, urban_population=urban,
            working_age_population=working, labor_force=lf, unemployed_population=unemployed,
            employed_population=employed, underemployed_population=underemployed, poor_families=k,
            poor_population=poor, annual_per_capita_poverty_threshold=threshold, food_threshold=.70 * threshold,
            average_family_income=income, average_family_expenditure=expenditure,
            average_family_savings=income - expenditure, real_family_income=real_income,
            real=real.copy(), nominal=nominal,
        )
    return history, cpi, food


ADDITIVE = ("population household_population household_count urban_population working_age_population "
            "labor_force unemployed_population employed_population underemployed_population poor_families "
            "poor_population").split()
FAMILY_WEIGHTED = ("average_family_income average_family_expenditure average_family_savings "
                   "real_family_income").split()
POP_WEIGHTED = ("annual_per_capita_poverty_threshold food_threshold").split()


def combine(histories, cpis, foods):
    result = {}
    basket = {p: histories[p][2015]["household_count"] for p in PROVINCES}
    basket_total = sum(basket.values())
    for y in YEARS:
        rows = [histories[p][y] for p in PROVINCES]
        agg = {k: sum(row[k] for row in rows) for k in ADDITIVE}
        for fields, weight in ((FAMILY_WEIGHTED, "household_count"), (POP_WEIGHTED, "population")):
            for field in fields:
                agg[field] = sum(row[field] * (row[weight] / agg[weight]) for row in rows)
        for field in ("real", "nominal"):
            agg[field] = [sum(row[field][i] for row in rows) for i in range(len(SECTORS))]
        result[y] = agg

    def index(source):
        return {(y, m): sum(source[p][y, m] * (basket[p] / basket_total) for p in PROVINCES)
                for y in YEARS for m in MONTHS}
    return result, index(cpis), index(foods)


def generate(config):
    config = normalize(config)
    seed = config["seed"]
    provenance = dict(data_origin="synthetic", dataset_version=VERSION, simulation_seed=seed,
                      scenario_id="baseline", generation_run_id=fingerprint(config))
    tables = {table: [] for table in LAYOUT}
    histories, cpis, foods = {}, {}, {}
    areas = {p: config["provinces"][p]["area"] for p in PROVINCES}
    for pid, p in enumerate(PROVINCES, 1):
        histories[p], cpis[p], foods[p] = simulate(seed, pid, config["provinces"][p])
    histories[REGION], cpis[REGION], foods[REGION] = combine(histories, cpis, foods)
    areas[REGION] = sum(areas.values())
    for p in NAMES:
        def append(table, **fields):
            row = dict(geo_id=p, **fields, **provenance)
            tables[table].append(row)
            return row

        append("geography", geo_name=NAMES[p], geo_level="region" if p == REGION else "province",
               parent_geo_id=None if p == REGION else REGION, land_area_km2=areas[p], land_area_origin="synthetic",
               geo_name_origin="real_reference", boundary_source=None)
        annual = {y: average(cpis[p][y, m] for m in MONTHS) for y in YEARS}
        for y in YEARS:
            d, prior = histories[p][y], histories[p].get(y - 1)
            pop, f, lf, emp = (d[k] for k in ("population", "household_count", "labor_force", "employed_population"))
            real, nom = sum(d["real"]), sum(d["nominal"])
            source = {}
            source["demographics"] = append("demographics", year=y,
                **{k: d[k] for k in ("population", "household_population", "household_count", "urban_population")},
                population_growth_rate=growth(pop, prior["population"] if prior else None),
                population_density=pop / areas[p], average_household_size=d["household_population"] / f,
                urban_population_share=pct(d["urban_population"], pop))
            source["poverty"] = append("poverty", year=y, **{k: d[k] for k in POP_WEIGHTED + ["poor_families", "poor_population"]},
                poverty_incidence_families=pct(d["poor_families"], f), poverty_incidence_population=pct(d["poor_population"], pop))
            source["income"] = append("income", year=y, family_count=f, **{k: d[k] for k in FAMILY_WEIGHTED},
                savings_rate=pct(d["average_family_savings"], d["average_family_income"]))
            source["economy"] = append("economy", year=y, nominal_gdp=nom, real_gdp=real,
                economic_growth_rate=growth(real, sum(prior["real"]) if prior else None),
                gdp_per_capita=nom / pop, gdp_deflator=pct(nom, real))
            for i, sector in enumerate(SECTORS):
                append("economic_sectors", year=y, sector=sector, nominal_sector_output=d["nominal"][i],
                       real_sector_output=d["real"][i], sector_share=pct(d["nominal"][i], nom),
                       sector_growth_rate=growth(d["real"][i], prior["real"][i] if prior else None))
            source["employment"] = append("employment", year=y, **{k: d[k] for k in ADDITIVE[4:9]},
                employment_rate=pct(emp, lf), unemployment_rate=pct(d["unemployed_population"], lf),
                underemployment_rate=pct(d["underemployed_population"], emp),
                labor_force_participation_rate=pct(lf, d["working_age_population"]))
            for m in MONTHS:
                idx = cpis[p][y, m]
                append("inflation", year=y, month=m, consumer_price_index=idx, food_price_index=foods[p][y, m],
                       monthly_inflation_rate=growth(idx, cpis[p].get((y, m - 1) if m > 1 else (y - 1, 12))),
                       annual_inflation_rate=growth(idx, cpis[p].get((y - 1, m))))
            append("socioeconomic_indicators", year=y,
                   **{k: source[t][k] for t, fields in JOIN.items() for k in fields.split()},
                   annual_average_cpi=annual[y], annual_average_inflation_rate=growth(annual[y], annual.get(y - 1)))
    return tables
