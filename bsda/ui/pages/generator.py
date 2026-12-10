import streamlit as st

from bsda.generator import BOUNDS, load_config
from bsda.provider import DEFAULT_CONFIG, unit
from bsda.schema import PROVINCES, TYPES
from bsda.ui.components import page_heading, data_table
from bsda.ui.components.workspace import records_table, download_rows
from bsda.ui.services.workspace import EDITABLE, preview
from bsda.validation import ValidationError


def reset():
    for k in tuple(st.session_state):
        if k.startswith("generator_"):
            del st.session_state[k]


page_heading("Synthetic Generator", "Generate and validate an in-memory preview. It never replaces the verified seed-42 analytics.",
             "BSDA / DATA WORKSPACE")
province = st.selectbox("Province assumptions", (None, *PROVINCES),
                        format_func=lambda p: PROVINCES[p] if p else "Keep all baseline profiles", key="generator_province")
with st.form("generator"):
    seed = st.number_input("Simulation seed", 0, 2**32-1, 42, step=1, key="generator_seed")
    rates = None
    if province:
        base = load_config(DEFAULT_CONFIG)["provinces"][province]
        rates = tuple(st.number_input(f"{f.replace('_', ' ').capitalize()} (%)", float(BOUNDS[f][0]),
                                      float(BOUNDS[f][1]), base[f], step=.1, key=f"generator_{province}_{f}")
                      for f in EDITABLE)
    apply = st.form_submit_button("Apply preview configuration")
st.button("Reset", on_click=reset, key="generator_reset")
if apply:
    try:
        with st.spinner("Generating and validating nine preview datasets…", show_time=True):
            st.session_state.generator_applied = preview(seed, province, rates)
    except ValidationError as exc:
        st.error("Preview rejected by validation. Previously applied preview, if any, is unchanged.")
        data_table("Validation findings", ("Rule", "Table", "Expected", "Actual"),
                   [(f.rule, f.table, f.expected, f.actual) for f in exc.findings[:20]])
    except (OSError, ValueError, ArithmeticError):
        st.error("Preview unavailable for these assumptions. No files were changed.")
if "generator_applied" not in st.session_state:
    st.info("Apply a configuration to generate a private session preview.")
    st.stop()
config, identity, tables, checks = st.session_state.generator_applied
st.success(f"Applied preview · seed {config['seed']} · {sum(map(len, tables.values())):,} rows · {len(checks)} validation checks passed.")
st.caption("Preview only; changes to draft controls are not applied until requested.")
table = st.selectbox("Preview dataset", tuple(tables), key="generator_table")
records_table("First 10 synthetic preview rows", tuple(TYPES[table]), tables[table][:10])
download_rows(f"preview-{table}", tuple(TYPES[table]), tables[table],
              {"dataset": table, "kind": "session preview, not published", "generation_run_id": identity,
               "simulation_seed": config["seed"], "units": {f: unit(f) for f in TYPES[table] if unit(f)}})
with st.expander("Applied configuration and validation"):
    st.code(identity, language=None, wrap_lines=True)
    st.write("Passed: " + ", ".join(checks))
    st.json(config, expanded=False)
