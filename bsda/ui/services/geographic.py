"""On-demand offline maps over verified boundaries and Gate G exact joins."""

import streamlit as st

from ...analytics.catalog import INDICATORS
from ...geography import display, maps
from ...geography.joins import join
from ...schema import file_hash
from .overview import verified_provider

DISPLAY_SHA256 = "664d8154e4430ee4a221b865f25367cad6909afc472e37583f27565c93e25f6a"
DISPLAY_NOTICE = ("Map uses simplified display boundaries. Province components and linked borders are preserved; "
                  "coastline detail is reduced. Not for legal or precise area measurement.")


def geometry_notice():
    return DISPLAY_NOTICE


def attribution():
    return display.ATTRIBUTION


def boundary_key():
    digest = file_hash(display.DIRECTORY / display.ASSET)
    if digest != DISPLAY_SHA256:
        raise ValueError("Unrecognized map boundary digest")
    return digest, file_hash(display.DIRECTORY / display.MANIFEST)


@st.cache_resource(max_entries=1, show_spinner=False)
def _geometry(key):
    collection, geometries, manifest = display.load(DISPLAY_SHA256)
    if manifest["derived_sha256"] != key[0]:
        raise ValueError("Boundary changed while loading")
    return collection, geometries, manifest


@st.cache_data(ttl=1800, max_entries=32, show_spinner=False)
def _joined(provider_hash, geometry_key, field, sector):
    _, geometries, manifest = _geometry(geometry_key)
    return join(verified_provider(provider_hash), geometries, manifest, field, sector=sector)


def symbol_compatible(field, records):
    return not ("growth" in field or "inflation_rate" in field
                or any(r["value"] is not None and r["value"] < 0 for r in records))


def map_figure(result, collection, mode, period, theme):
    if mode == "Temporal":
        steps = result.requested["periods"]
        if INDICATORS[result.indicator].frequency == "monthly":
            steps = tuple(p for p in steps if p[:4] == period[:4])
        fig = maps.temporal_map(result, collection, theme, initial=period, title_updates=False, steps_periods=steps)
        fig.layout.sliders[0].update(ticklen=0, minorticklen=0, font=dict(size=8), pad=dict(t=42))
    else:
        make = maps.proportional_symbols if mode == "Proportional symbols" else maps.choropleth
        fig = make(result, collection, period, theme)
    fg = maps.THEMES[theme][1]
    fig.layout.annotations = ()
    fig.update_layout(title=None, font=dict(color=fg, family="system-ui, sans-serif", size=11),
                      height=490, margin=dict(l=9, r=9, t=8, b=95 if mode == "Temporal" else 52))
    fig.update_xaxes(constrain="domain")
    fig.update_yaxes(constrain="domain")
    if mode != "Proportional symbols":
        fig.data[-1].marker.colorbar.update(orientation="h", x=0.5, xanchor="center",
                                            y=0, yanchor="top", thickness=8, len=0.86,
                                            title=None, tickfont=dict(size=10), nticks=4)
    return fig


def load_map(provider_hash, field, sector, mode, period, theme):
    key = boundary_key()
    collection, _, _ = _geometry(key)
    result = _joined(provider_hash, key, field, sector)
    return map_figure(result, collection, mode, period, theme), result
