"""Precomputed preprocessing and stability sensitivity page."""

from __future__ import annotations

import plotly.express as px
import streamlit as st

from pca_cooperativas.dashboard.data_loader import DashboardDataError, load_app_bundle

st.set_page_config(page_title="Sensibilidade", layout="wide")
st.title("Sensibilidade")
try:
    bundle = load_app_bundle()
except DashboardDataError as error:
    st.error(str(error))
    st.stop()

comparison = bundle["pca_scenario_comparison_2024Q4"]
variance = bundle["pca_explained_variance_2024Q4"]
st.plotly_chart(
    px.line(
        variance,
        x="component",
        y="cumulative_explained_variance",
        color="scenario",
        markers=True,
        title="Variância acumulada por cenário",
    ),
    use_container_width=True,
)
st.plotly_chart(
    px.bar(
        comparison,
        x="comparison_scenario",
        y="loading_congruence",
        color="reference_component",
        hover_data=[
            "matched_component",
            "score_correlation",
            "dominant_features_changed",
        ],
        barmode="group",
        title="Congruência após correspondência e alinhamento",
    ),
    use_container_width=True,
)
st.dataframe(comparison, use_container_width=True)
st.download_button(
    "Baixar comparação entre cenários",
    comparison.to_csv(index=False).encode(),
    "pca_scenario_comparison.csv",
    "text/csv",
)

bootstrap = bundle.get("pca_bootstrap_stability_2024Q4")
if bootstrap is not None:
    st.subheader("Estabilidade por bootstrap")
    st.dataframe(bootstrap, use_container_width=True)

st.warning(
    "O cenário sem patrimônio/ativo teve maior estabilidade. O RobustScaler "
    "reorganizou componentes de forma relevante. As interpretações são úteis, "
    "mas não invariantes ao pré-processamento; os percentis 5 do bootstrap "
    "recomendam cautela."
)
