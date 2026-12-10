"""Shared data workspace controls and semantic tables."""
import streamlit as st

from ...schema import TYPES, KEYS, NULLABLE
from ...provider import unit
from ..services.downloads import csv_bytes, json_bytes, filename
from . import data_table

DESCRIPTIONS = dict(geography="Area identifiers and synthetic land areas", demographics="Population and households",
                    poverty="Poverty incidence and thresholds", income="Family income, spending and savings",
                    economy="GDP and deflator", economic_sectors="Annual output by sector",
                    employment="Labor force and employment", inflation="Monthly CPI and inflation",
                    socioeconomic_indicators="Consolidated annual indicators")


def schema_table(table):
    data_table("Dataset schema", ("Field", "Type", "Primary key", "Nullable", "Unit"),
               [(f, kind.__name__, "Yes" if f in KEYS[table] else "No",
                 "Yes" if f in NULLABLE[table] else "No", unit(f) or "—") for f, kind in TYPES[table].items()])


def records_table(caption, fields, rows):
    data_table(caption, fields, [["Unavailable" if row.get(f) is None else row[f] for f in fields] for row in rows])


def download_rows(stem, fields, rows, metadata):
    left, right = st.columns(2)
    left.download_button("Download CSV", csv_bytes(rows, fields, metadata), filename(stem, "csv"),
                         "text/csv", on_click="ignore", key=f"{stem}-csv")
    right.download_button("Download JSON", json_bytes(rows, metadata), filename(stem, "json"),
                          "application/json", on_click="ignore", key=f"{stem}-json")
