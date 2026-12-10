"""Bounded data access and preview generation; no publication or path inputs."""

import streamlit as st

from ...analytics.explorer import explore
from ...generator import fingerprint, generate, load_config, normalize
from ...provider import DEFAULT_CONFIG
from ...schema import COUNTS
from ...validation import validate
from .overview import verified_provider

EDITABLE = ("gdp_growth", "price_drift", "income_growth")


@st.cache_data(ttl=900, max_entries=24, show_spinner=False)
def dataset(key, table, scope, geo_ids, years, months, filters, sort):
    return explore(verified_provider(key), table, scope=scope, geo_ids=geo_ids, years=years, months=months,
                   filters=filters, sort=sort, limit=COUNTS[table]).to_dict()


def preview(seed, province=None, rates=None):
    config = load_config(DEFAULT_CONFIG)
    config["seed"] = seed
    if province is not None:
        if province not in config["provinces"] or rates is None or len(rates) != len(EDITABLE):
            raise ValueError("Choose one approved province and three bounded assumptions.")
        config["provinces"][province].update(zip(EDITABLE, rates, strict=True))
    elif rates is not None:
        raise ValueError("Choose the province whose assumptions will change.")
    config = normalize(config)
    identity = fingerprint(config)
    tables = generate(config)
    validation = validate(tables, seed=seed, run_id=identity)
    return config, identity, tables, validation
