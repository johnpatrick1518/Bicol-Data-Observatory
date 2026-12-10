"""Approved V1.0 page paths and navigation groups."""

ROUTES = {
    "Overview": (("Executive Overview", "overview", "overview"),),
    "Indicators": (
        ("Demographics", "demographics", "demographics"),
        ("Poverty & Income", "poverty_income", "poverty-income"),
        ("Economic Intelligence", "economy", "economic-intelligence"),
        ("Labor Market", "labor", "labor-market"),
    ),
    "Compare & Explore": (
        ("Province Comparison", "comparison", "province-comparison"),
        ("Geographic Intelligence", "geography", "geographic-intelligence"),
        ("Statistical Explorer", "statistics", "statistical-explorer"),
        ("Dataset Explorer", "datasets", "dataset-explorer"),
    ),
    "Labs": (
        ("Forecasting Lab", "forecast", "forecasting-lab"),
        ("Scenario Simulator", "scenario", "scenario-simulator"),
        ("Synthetic Generator", "generator", "synthetic-generator"),
    ),
    "Resources": (
        ("Export Center", "export", "export-center"),
        ("Methodology & About", "about", "methodology"),
    ),
}
