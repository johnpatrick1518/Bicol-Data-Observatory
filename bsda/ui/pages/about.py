import streamlit as st
from bsda.analytics.catalog import INDICATORS
from bsda.geography import boundaries, display
from bsda.schema import COUNTS
from bsda.ui.components import page_heading, data_table
from bsda.ui.components.workspace import DESCRIPTIONS, schema_table

page_heading("Methodology & About", "A technical demonstration of data engineering and analytical interfaces, not an empirical study.",
             "BSDA / DOCUMENTATION")
st.write("A deterministic seed-42 generator produces provincial observations and derived regional aggregates. Validated CSV, "
         "Parquet and DuckDB assets back a read-only provider. Analytics and charts consume typed, scoped results; preview "
         "generation and scenarios do not replace the baseline. There is no official-data mode or government endorsement.")
data_table("Nine datasets", ("Dataset", "Description", "Rows"),
           [(table, DESCRIPTIONS[table], count) for table, count in COUNTS.items()])
with st.expander("Dataset field dictionary"):
    schema_table(st.selectbox("Dataset schema", tuple(COUNTS)))
with st.expander("45 indicators"):
    data_table("Consolidated indicator catalog", ("Indicator", "Dataset", "Frequency", "Unit", "Price or index basis", "Denominator"),
               [(i.label, i.table, i.frequency, i.unit, i.price_basis or "—", i.denominator or "—")
                for i in INDICATORS.values()])
st.subheader("Methods and interpretation", anchor=False)
st.write("Ranks use dense ties and exclude the stored regional aggregate. Paired statistics align exact frequency and keys, "
         "require at least three complete nonconstant pairs, and use Pearson, average-rank Spearman and exploratory OLS. "
         "Missing values are not zeros. No causal or inferential claim is supported.")
st.write("Synthetic CPI forecasts use expanding origins, 2023 validation targets and frozen configurations for 2024–2025 "
         "holdout scoring. Validation alone chooses models. Each configuration has 12 validation targets per lead; holdout "
         "has 24 at one month and 13 at twelve months. Later projection leads exceed the evaluated horizon.")
st.write("Scenarios compound constant GDP, inflation and nominal-income assumptions from stored 2025 anchors. "
         "Real income preserves the stored anchor; projected purchasing power uses a 2025 price basis. Poverty and employment "
         "effects are not inferred.")
st.subheader("Boundary license and limitations", anchor=False)
st.write(display.ATTRIBUTION)
st.write(boundaries.VINTAGE_NOTICE)
st.markdown("[CC BY 3.0 IGO](https://creativecommons.org/licenses/by/3.0/igo/) · "
            "Simplified display preserves 401 components; outlines do not establish legal boundaries or socioeconomic area estimates.")
st.write("One run, finite coverage, no survey microdata, no real-world forecast validation or uncertainty intervals. "
         "Any future official provider requires separate validation, licensing and explicit provenance; it is not enabled here.")
