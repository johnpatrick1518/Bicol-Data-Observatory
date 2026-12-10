"""SQL identity checks against stored rows, without the generator or CSV calculations."""

from .schema import JOIN
from .validation import Finding, ValidationError


SUMS = {
    "geography": ("", "land_area_km2"),
    "demographics": ("year", "population household_population household_count urban_population"),
    "economy": ("year", "nominal_gdp real_gdp"),
    "economic_sectors": ("year sector", "nominal_sector_output real_sector_output"),
    "employment": ("year", "working_age_population labor_force employed_population unemployed_population "
                           "underemployed_population"),
    "income": ("year", "family_count"),
    "poverty": ("year", "poor_families poor_population"),
}
WEIGHTED = (
    ("income", "demographics", "household_count", "year",
     "average_family_income average_family_expenditure average_family_savings real_family_income"),
    ("poverty", "demographics", "population", "year", "annual_per_capita_poverty_threshold food_threshold"),
    ("inflation", "demographics", "household_count", "year month", "consumer_price_index food_price_index"),
)


def audit(con):
    findings = []

    def compare(table, label, sql, key_count):
        for row in con.execute(sql).fetchall():
            *key, expected, actual = row
            assert len(key) == key_count
            if type(expected) is float and type(actual) is float:
                matches = abs(expected - actual) <= 1e-8 + 1e-9 * max(abs(expected), abs(actual))
            else:
                matches = type(expected) is type(actual) and expected == actual
            if not matches:
                findings.append(Finding("V18", table, (*key, label), expected, actual))

    for table, (dimensions, measures) in SUMS.items():
        keys = dimensions.split()
        prefix = ", ".join(keys) + ", " if keys else ""
        suffix = "GROUP BY " + ", ".join(keys) if keys else ""
        join = f"USING ({', '.join(keys)})" if keys else "ON TRUE"
        for field in measures.split():
            compare(table, f"provincial sum: {field}", f"""
                WITH calc AS (SELECT {prefix} SUM({field}) AS expected FROM provincial.{table} {suffix})
                SELECT {prefix} expected, r.{field}
                FROM calc FULL OUTER JOIN regional.{table} r {join}
            """, len(keys))

    for table, weight_table, weight, dimensions, measures in WEIGHTED:
        keys = dimensions.split()
        group = ", ".join(keys)
        group_src = ", ".join(f"s.{k}" for k in keys)
        weight_period = "w.year = 2015" if table == "inflation" else "w.year = s.year"
        for field in measures.split():
            compare(table, f"provincial weighted: {field}", f"""
                WITH calc AS (
                    SELECT {group_src}, SUM(s.{field} * w.{weight}) / SUM(w.{weight}) AS expected
                    FROM provincial.{table} s JOIN provincial.{weight_table} w
                        ON s.geo_id = w.geo_id AND {weight_period}
                    GROUP BY {group_src}
                )
                SELECT {group}, expected, r.{field} FROM calc FULL OUTER JOIN regional.{table} r USING ({group})
            """, len(keys))

    ratio_fields = {
        "demographics": ("population_density:population / land_area_km2",
                         "average_household_size:household_population::DOUBLE / household_count",
                         "urban_population_share:100.0 * urban_population / population"),
        "economy": ("gdp_per_capita:nominal_gdp / population", "gdp_deflator:100.0 * nominal_gdp / real_gdp"),
        "employment": ("employment_rate:100.0 * employed_population / labor_force",
                       "unemployment_rate:100.0 * unemployed_population / labor_force",
                       "underemployment_rate:100.0 * underemployed_population / employed_population",
                       "labor_force_participation_rate:100.0 * labor_force / working_age_population"),
        "income": ("savings_rate:100.0 * average_family_savings / average_family_income",),
        "poverty": ("poverty_incidence_families:100.0 * poor_families / household_count",
                    "poverty_incidence_population:100.0 * poor_population / population"),
    }
    for table, ratios in ratio_fields.items():
        joins = ("JOIN regional.geography USING (geo_id)" if table == "demographics" else
                 "JOIN regional.demographics USING (geo_id, year)" if table in ("economy", "poverty") else "")
        for ratio in ratios:
            name, expr = ratio.split(":", 1)
            compare(table, name, f"SELECT geo_id, year, {expr}, {name} FROM regional.{table} {joins}", 2)
    compare("economic_sectors", "regional nominal share", """
        SELECT s.geo_id, s.year, s.sector, 100.0 * s.nominal_sector_output / e.nominal_gdp, s.sector_share
        FROM regional.economic_sectors s JOIN regional.economy e USING (geo_id, year)
    """, 3)
    for table, value, rate, sector in (
        ("demographics", "population", "population_growth_rate", False),
        ("economy", "real_gdp", "economic_growth_rate", False),
        ("economic_sectors", "real_sector_output", "sector_growth_rate", True),
    ):
        dim = ", sector" if sector else ""
        compare(table, rate, f"""
            SELECT geo_id, year{dim},
                100.0 * ({value}::DOUBLE / LAG({value}) OVER (PARTITION BY geo_id{dim} ORDER BY year) - 1), {rate}
            FROM regional.{table}
        """, 3 if sector else 2)

    for offset, rate in ((1, "monthly_inflation_rate"), (12, "annual_inflation_rate")):
        compare("inflation", rate, f"""
            SELECT geo_id, year, month,
                100.0 * (consumer_price_index / LAG(consumer_price_index, {offset}) OVER
                         (PARTITION BY geo_id ORDER BY year, month) - 1), {rate}
            FROM main.inflation
        """, 3)
    for table, fields in JOIN.items():
        for field in fields.split():
            bad = con.execute(f"""
                SELECT geo_id, year, b.{field}, a.{field}
                FROM main.socioeconomic_indicators a FULL OUTER JOIN main.{table} b USING (geo_id, year)
                WHERE a.geo_id IS NULL OR b.geo_id IS NULL OR a.{field} IS DISTINCT FROM b.{field}
            """).fetchall()
            findings.extend(Finding("V18", "socioeconomic_indicators", (g, y, field), expected, actual)
                            for g, y, expected, actual in bad)
    annual = """
        WITH c AS (SELECT geo_id, year, AVG(consumer_price_index) AS cpi FROM main.inflation GROUP BY geo_id, year),
        calc AS (SELECT *, 100.0 * (cpi / LAG(cpi) OVER (PARTITION BY geo_id ORDER BY year) - 1) AS inflation FROM c)
    """
    for field, expected in (("annual_average_cpi", "cpi"), ("annual_average_inflation_rate", "inflation")):
        compare("socioeconomic_indicators", field, annual + f"""
            SELECT geo_id, year, calc.{expected}, a.{field}
            FROM calc FULL OUTER JOIN main.socioeconomic_indicators a USING (geo_id, year)
        """, 2)
    if findings:
        raise ValidationError(findings)
